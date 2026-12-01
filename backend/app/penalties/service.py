"""
ペナルティ・通報・品性値・自動BAN機能 ビジネスロジックモジュール（app/penalties/service.py）

【このファイルの役割】
1. 品性値（マナースコア: 初期値100 / 0〜100）の算出：
   - t_penalty に登録された有効なペナルティ履歴からユーザーの現在品性値を計算する。
2. ユーザー通報処理（submit_user_report）：
   - 自己通報・重複通報（同一通報者→同一対象）を防止する。
   - 通報結果を t_penalty（penalty_type=1）に記録し、対象ユーザーの品性値を減少させる。
   - 品性値が閾値を下回った場合、段階的にペナルティを自動発動する：
     - <= 70 : AI分析利用制限（penalty_type=2、7日間）
     - <= 40 : 主要機能利用制限（penalty_type=3、14日間：出品・購入・チャット送信・AI停止）
     - <=  0 : アカウントBAN（penalty_type=4、無期限・m_user.account_status=3・関連取引/出品/通話/サブスク停止）
   - 対象ユーザーへ通知（t_notification: notification_type=5）を送信する。
3. 各機能向けの利用制限ガード：
   - ensure_user_not_penalized_for_ai（AI分析向け：penalty_type 2, 3, 4 でブロック）
   - ensure_user_not_feature_restricted（出品・購入・チャット送信向け：penalty_type 3, 4 でブロック）
"""

from datetime import date, datetime, timedelta, timezone
import re
import secrets
import string

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.calls.models import Call
from app.core.account_status import is_user_banned, is_user_deleted
from app.core.config import settings
from app.notifications.service import add_notification_record
from app.penalties.models import Penalty
from app.penalties.schemas import (
    PENALTY_TYPE_LABELS,
    REPORT_CATEGORY_DEDUCTIONS,
    REPORT_CATEGORY_LABELS,
)
from app.points.models import Subscription
from app.post.models import EmotionLetter
from app.purchases.models import Matching
from app.users.models import Profile, User

# AI分析を遮断対象とするペナルティ種別（2: AI利用制限 / 3: 主要機能制限 / 4: BAN）
AI_BLOCKING_PENALTY_TYPES = (2, 3, 4)

# 出品・購入・チャット送信を遮断対象とするペナルティ種別（3: 主要機能制限 / 4: BAN）
FEATURE_BLOCKING_PENALTY_TYPES = (3, 4)

# 手動作成ペナルティ（reason に |-XXpt| タグがない場合）の既定減点
DEFAULT_DEDUCTION_BY_TYPE: dict[int, int] = {
    1: 10,
    2: 30,
    3: 60,
    4: 100,
    5: 0,  # 5: 運営BAN審査通知（減点なし）
}

# reason 内の減点タグ（例: |-30pt| や |0pt]）を抽出する正規表現
_DEDUCTION_TAG_PATTERN = re.compile(r"\|(-?\d+)pt[\]|]")

# reason 内の通報者識別タグ（例: |by:U123456]）を抽出する正規表現
_REPORTER_TAG_PATTERN = re.compile(r"\|by:([A-Za-z0-9]+)[\]|]")


class UserPenalizedError(PermissionError):
    """有効なペナルティ（利用制限・BAN）により操作が禁止されている場合の例外"""
    pass


class SelfReportError(ValueError):
    """自分自身を通報しようとした場合の例外"""
    pass


class DuplicateReportError(ValueError):
    """同一ユーザーに対して短期間に重複通報しようとした場合の例外"""
    pass


class TargetAlreadyBannedError(ValueError):
    """通報対象ユーザーが既にBAN済み・退会済みの場合の例外"""
    pass


class TargetNotBannedError(ValueError):
    """BAN解除対象ユーザーが現在BANされていない場合の例外"""
    pass


def generate_penalty_code() -> str:
    """t_penalty.penalty_code 用の10文字の一意コード（'PN' + 英大文字・数字8文字）を生成する。"""
    characters = string.ascii_uppercase + string.digits
    return "PN" + "".join(secrets.choice(characters) for _ in range(8))


def _unique_penalty_code(db: Session) -> str:
    """重複しない penalty_code を生成する。"""
    code = generate_penalty_code()
    if db.scalar(select(Penalty.penalty_id).where(Penalty.penalty_code == code)):
        code = generate_penalty_code()
    return code


def _extract_deduction_points(penalty: Penalty) -> int:
    """
    t_penalty 1件あたりの品性値減点（正の整数）を取得する。
    - 通報レコード: reason 内の `|-30pt|` から 30 を取得
    - 自動エスカレーションレコード: `|0pt|` から 0 を取得（二重減点防止）
    - 手動登録レコード: penalty_type ごとの既定減点を返す
    """
    reason_text = penalty.reason or ""
    match = _DEDUCTION_TAG_PATTERN.search(reason_text)
    if match:
        return abs(int(match.group(1)))
    return DEFAULT_DEDUCTION_BY_TYPE.get(penalty.penalty_type, 10)


def list_active_penalties(
    db: Session,
    user_id: int,
    now: datetime | None = None,
    penalty_types: tuple[int, ...] | None = None,
) -> list[Penalty]:
    """指定ユーザーに対して現在有効（適用中）なペナルティ一覧を新しい順で返す。"""
    current_time = now or datetime.now(timezone.utc).replace(tzinfo=None)
    stmt = select(Penalty).where(
        Penalty.user_id == user_id,
        Penalty.status == 1,
        Penalty.start_at <= current_time,
        or_(Penalty.end_at.is_(None), Penalty.end_at > current_time),
    )
    if penalty_types is not None:
        stmt = stmt.where(Penalty.penalty_type.in_(penalty_types))
    stmt = stmt.order_by(Penalty.penalty_id.desc())
    return list(db.scalars(stmt).all())


def calculate_user_trust_score(
    db: Session,
    user_id: int,
    now: datetime | None = None,
) -> int:
    """
    指定ユーザーの現在の品性値（0〜100、初期値100）を t_penalty の有効レコードから算出する。
    """
    active_penalties = list_active_penalties(db=db, user_id=user_id, now=now)
    total_deduction = sum(_extract_deduction_points(p) for p in active_penalties)
    score = settings.trust_score_initial - total_deduction
    return max(0, min(settings.trust_score_initial, score))


def get_active_ai_penalty(
    db: Session,
    user_id: int,
    now: datetime | None = None,
) -> Penalty | None:
    """指定ユーザーに対して現在有効なAI利用制限ペナルティ（type 2, 3, 4）を取得する。"""
    penalties = list_active_penalties(
        db=db,
        user_id=user_id,
        now=now,
        penalty_types=AI_BLOCKING_PENALTY_TYPES,
    )
    return penalties[0] if penalties else None


def get_active_feature_penalty(
    db: Session,
    user_id: int,
    now: datetime | None = None,
) -> Penalty | None:
    """指定ユーザーに対して現在有効な主要機能制限ペナルティ（type 3, 4）を取得する。"""
    penalties = list_active_penalties(
        db=db,
        user_id=user_id,
        now=now,
        penalty_types=FEATURE_BLOCKING_PENALTY_TYPES,
    )
    return penalties[0] if penalties else None


def ensure_user_not_penalized_for_ai(db: Session, user_id: int) -> None:
    """有効なAI利用制限ペナルティ（type 2, 3, 4）が存在する場合、UserPenalizedError を送出する。"""
    active_penalty = get_active_ai_penalty(db=db, user_id=user_id)
    if active_penalty is not None:
        raise UserPenalizedError(
            f"利用制限（ペナルティ）中のためAI分析を実行できません。理由: {active_penalty.reason}"
        )


def ensure_user_not_feature_restricted(
    db: Session,
    user_id: int,
    feature_name: str = "この機能",
) -> None:
    """
    有効な主要機能利用制限ペナルティ（type 3: 主要機能停止 / type 4: BAN）が存在する場合、
    UserPenalizedError を送出する（出品・購入・チャット送信などで呼び出す）。
    """
    active_penalty = get_active_feature_penalty(db=db, user_id=user_id)
    if active_penalty is not None:
        raise UserPenalizedError(
            f"品性値低下による利用制限（ペナルティ）中のため{feature_name}を利用できません。"
            f"理由: {active_penalty.reason}"
        )


def _apply_ban_side_effects_in_tx(
    db: Session,
    target_user: User,
    now: datetime,
) -> None:
    """
    アカウントBAN（t_penalty.penalty_type == 4 登録済み）時に同一トランザクション内で以下を実行する：
    1. 出品中レター（status == 1）をすべて停止（status = 4）
    2. 進行中マッチング（status in (1, 2, 3)）をキャンセル（status = 5）し、未終了通話を終了
    3. 有効なサブスクリプション（status == 1）を自動解約（status = 2）
    """
    # 出品中レターを停止
    db.execute(
        update(EmotionLetter)
        .where(
            EmotionLetter.seller_id == target_user.user_id,
            EmotionLetter.status == 1,
        )
        .values(status=4)
    )

    # 進行中マッチングをキャンセル＆関連レター停止・未終了通話クローズ
    active_matchings = list(
        db.scalars(
            select(Matching).where(
                or_(
                    Matching.seller_id == target_user.user_id,
                    Matching.buyer_id == target_user.user_id,
                ),
                Matching.status.in_([1, 2, 3]),
            )
        ).all()
    )
    active_matching_ids = [m.matching_id for m in active_matchings]
    for m in active_matchings:
        m.status = 5  # 5: キャンセル

    if active_matching_ids:
        open_calls = list(
            db.scalars(
                select(Call).where(
                    Call.matching_id.in_(active_matching_ids),
                    Call.ended_at.is_(None),
                )
            ).all()
        )
        for call in open_calls:
            call.ended_at = now
            elapsed = int((now - call.started_at).total_seconds())
            call.duration = max(0, elapsed)

    # 有効なサブスクリプションを自動解約
    active_subs = list(
        db.scalars(
            select(Subscription).where(
                Subscription.user_id == target_user.user_id,
                Subscription.status == 1,
            )
        ).all()
    )
    today = date.today()
    for sub in active_subs:
        sub.status = 2
        sub.end_date = today


def submit_user_report(
    db: Session,
    reporter: User,
    target_user_code: str,
    category: str,
    reason: str,
    matching_id: int | None = None,
    letter_id: int | None = None,
) -> dict | None:
    """
    悪質ユーザーの通報を受け付け、以下を1トランザクションで実行する：
    1. 対象ユーザーの存在確認（未存在なら None → 404）。
    2. 自己通報チェック（SelfReportError → 400）、対象が退会/BAN済みチェック（TargetAlreadyBannedError → 409）。
    3. 同一通報者による同一対象への24時間以内の重複通報チェック（DuplicateReportError → 409）。
    4. 通報結果を t_penalty（penalty_type=1）に追加する（reasonにカテゴリ・減点・通報者コードを記録）。
    5. 減点後の品性値（0〜100）を算出し、閾値に応じて自動的に制限・BANを発動する：
       - <= ban_threshold (0)              : penalty_type=4（BAN・無期限）＋ 取引/出品/サブスク整理
       - <= feature_restrict_threshold (40): penalty_type=3（主要機能制限・14日間）
       - <= ai_restrict_threshold (70)     : penalty_type=2（AI分析利用制限・7日間）
    6. 対象ユーザーへ通知（t_notification: notification_type=5）を記録してコミットする。
    """
    try:
        # 1. 通報対象ユーザーの検索
        target_user = db.scalar(
            select(User).where(User.user_code == target_user_code)
        )
        if target_user is None:
            return None

        # 2. 自己通報および対象アカウント状態チェック
        if target_user.user_id == reporter.user_id:
            raise SelfReportError("自分自身を通報することはできません")

        if is_user_banned(db=db, user_id=target_user.user_id):
            raise TargetAlreadyBannedError("このユーザーは既にBAN（利用停止）されています")
        if is_user_deleted(target_user):
            raise TargetAlreadyBannedError("退会済みのユーザーは通報できません")

        # MySQL DATETIME は 0.5秒以上を繰り上げるため、start_at が未来にならないよう microsecond=0 に揃える
        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)

        # 3. 同一通報者から同一対象への24時間以内の重複通報を防止
        recent_reports = list(
            db.scalars(
                select(Penalty).where(
                    Penalty.user_id == target_user.user_id,
                    Penalty.penalty_type == 1,
                    Penalty.status == 1,
                    Penalty.start_at >= now - timedelta(hours=24),
                )
            ).all()
        )
        for existing in recent_reports:
            match = _REPORTER_TAG_PATTERN.search(existing.reason or "")
            if match and match.group(1) == reporter.user_code:
                raise DuplicateReportError(
                    "このユーザーに対して24時間以内に既に通報済みです"
                )

        # 4. 通報レコードを t_penalty（penalty_type=1）に追加
        deduction = REPORT_CATEGORY_DEDUCTIONS[category]
        category_label = REPORT_CATEGORY_LABELS[category]
        context_parts: list[str] = []
        if matching_id is not None:
            context_parts.append(f"matching:{matching_id}")
        if letter_id is not None:
            context_parts.append(f"letter:{letter_id}")
        context_str = f" ({', '.join(context_parts)})" if context_parts else ""

        report_code = _unique_penalty_code(db)
        report_penalty = Penalty(
            penalty_code=report_code,
            user_id=target_user.user_id,
            penalty_type=1,  # 1: 通報記録・警告
            reason=(
                f"[通報:{category}|-{deduction}pt|by:{reporter.user_code}] "
                f"{category_label}{context_str}: {reason}"
            ),
            status=1,
            start_at=now,
            end_at=None,  # 通報履歴による品性値減点は解除されるまで有効
        )
        db.add(report_penalty)
        db.flush()

        # 5. 通報反映後の品性値を算出し、段階的に制限・BANを自動発動
        new_trust_score = calculate_user_trust_score(
            db=db,
            user_id=target_user.user_id,
            now=now,
        )

        applied_action = "warning"
        escalation_penalty_code: str | None = None
        ban_review_notified = False
        target_banned = False

        if new_trust_score <= settings.trust_score_ban_threshold:
            # レベル3：品性値が0以下 → 自動BANはせず、主要機能制限を維持したうえで運営へBAN審査を通知
            applied_action = "ban_review_requested"
            ban_review_notified = True

            # 審査中の二次被害を防ぐため、主要機能利用制限（type=3）が未適用なら付与
            if get_active_feature_penalty(db=db, user_id=target_user.user_id, now=now) is None:
                db.add(
                    Penalty(
                        penalty_code=_unique_penalty_code(db),
                        user_id=target_user.user_id,
                        penalty_type=3,
                        reason=(
                            f"[自動制限|0pt] 品性値が{settings.trust_score_ban_threshold}以下"
                            f"（現在{new_trust_score}）に低下したため、運営審査完了まで主要機能を制限しました。"
                        ),
                        status=1,
                        start_at=now,
                        end_at=now + timedelta(days=14),
                    )
                )

            # 運営BAN審査待ちレコード（penalty_type=5）が未作成なら記録
            existing_review = list_active_penalties(
                db=db,
                user_id=target_user.user_id,
                now=now,
                penalty_types=(5,),
            )
            if existing_review:
                escalation_penalty_code = existing_review[0].penalty_code
            else:
                escalation_penalty_code = _unique_penalty_code(db)
                db.add(
                    Penalty(
                        penalty_code=escalation_penalty_code,
                        user_id=target_user.user_id,
                        penalty_type=5,  # 5: 運営BAN審査待ち
                        reason=(
                            f"[運営通知|0pt] 品性値が{settings.trust_score_ban_threshold}以下"
                            f"（現在{new_trust_score}）に低下したため、運営へBAN審査を通知しました。"
                        ),
                        status=1,
                        start_at=now,
                        end_at=None,
                    )
                )

            # 設定された運営アカウント（ADMIN_USER_CODES）全員へ BAN審査要請通知（type=6）を送信
            admin_codes = settings.admin_user_codes_list
            if admin_codes:
                admin_users = list(
                    db.scalars(
                        select(User).where(User.user_code.in_(admin_codes))
                    ).all()
                )
                for admin_user in admin_users:
                    add_notification_record(
                        db=db,
                        user_id=admin_user.user_id,
                        notification_type=6,  # 6: 運営アラート（BAN審査要請）
                        title=f"【BAN審査要請】会員 {target_user.user_code} の品性値が {new_trust_score} に低下",
                        message=(
                            f"会員 {target_user.user_code} への通報（{category_label}）により品性値が {new_trust_score} に低下しました。"
                            f"内容を確認のうえ、必要に応じて手動BAN（POST /api/penalties/admin/ban/{target_user.user_code}）を実行してください。"
                        ),
                    )

            # 対象ユーザー自身へも通知
            add_notification_record(
                db=db,
                user_id=target_user.user_id,
                notification_type=5,
                title="アカウント停止審査のお知らせ",
                message=(
                    f"通報により品性値が{new_trust_score}まで低下したため、"
                    "運営によるアカウント利用停止（BAN）審査の対象となりました。審査完了まで主要機能は制限されます。"
                ),
            )
            result_message = (
                f"通報を受け付けました。対象ユーザーの品性値が{new_trust_score}へ低下したため、"
                "運営へBAN審査通知を送信しました（運営確認後に手動でBANが判断されます）。"
            )

        elif new_trust_score <= settings.trust_score_feature_restrict_threshold:
            # レベル2：品性値が40以下 → 主要機能（出品・購入・チャット・AI）利用制限（14日間）
            applied_action = "feature_restricted"
            if get_active_feature_penalty(db=db, user_id=target_user.user_id, now=now) is None:
                escalation_penalty_code = _unique_penalty_code(db)
                db.add(
                    Penalty(
                        penalty_code=escalation_penalty_code,
                        user_id=target_user.user_id,
                        penalty_type=3,  # 3: 主要機能利用制限
                        reason=(
                            f"[自動制限|0pt] 品性値が{settings.trust_score_feature_restrict_threshold}以下"
                            f"（現在{new_trust_score}）に低下したため、出品・購入・チャット送信・AI分析を14日間制限しました。"
                        ),
                        status=1,
                        start_at=now,
                        end_at=now + timedelta(days=14),
                    )
                )
            add_notification_record(
                db=db,
                user_id=target_user.user_id,
                notification_type=5,
                title="主要機能の利用制限のお知らせ",
                message=(
                    f"通報により品性値が{new_trust_score}へ低下したため、"
                    "出品・購入・チャット送信・AI分析機能が制限されました。"
                ),
            )
            result_message = (
                f"通報を受け付けました。対象ユーザーの品性値が{new_trust_score}へ低下し、"
                "主要機能（出品・購入・チャット・AI分析）の利用制限が適用されました。"
            )

        elif new_trust_score <= settings.trust_score_ai_restrict_threshold:
            # レベル1：品性値が70以下 → AI分析利用制限（7日間）
            applied_action = "ai_restricted"
            if get_active_ai_penalty(db=db, user_id=target_user.user_id, now=now) is None:
                escalation_penalty_code = _unique_penalty_code(db)
                db.add(
                    Penalty(
                        penalty_code=escalation_penalty_code,
                        user_id=target_user.user_id,
                        penalty_type=2,  # 2: AI分析利用制限
                        reason=(
                            f"[自動制限|0pt] 品性値が{settings.trust_score_ai_restrict_threshold}以下"
                            f"（現在{new_trust_score}）に低下したため、AI分析機能を7日間制限しました。"
                        ),
                        status=1,
                        start_at=now,
                        end_at=now + timedelta(days=7),
                    )
                )
            add_notification_record(
                db=db,
                user_id=target_user.user_id,
                notification_type=5,
                title="AI分析機能の利用制限のお知らせ",
                message=(
                    f"通報により品性値が{new_trust_score}へ低下したため、"
                    "AI分析機能が7日間制限されました。"
                ),
            )
            result_message = (
                f"通報を受け付けました。対象ユーザーの品性値が{new_trust_score}へ低下し、"
                "AI分析機能の利用制限が適用されました。"
            )

        else:
            add_notification_record(
                db=db,
                user_id=target_user.user_id,
                notification_type=5,
                title="マナー・規約に関するご注意",
                message=(
                    f"他のユーザーから通報が寄せられ、品性値が{new_trust_score}へ低下しました。"
                    "品性値がさらに低下すると機能制限やアカウント停止審査の対象となります。"
                ),
            )
            result_message = (
                f"通報を受け付けました。対象ユーザーの品性値が{new_trust_score}へ低下しました。"
            )

        db.commit()

        return {
            "penalty_code": report_code,
            "target_user_code": target_user.user_code,
            "category": category,
            "category_label": category_label,
            "deducted_points": deduction,
            "target_trust_score_after": new_trust_score,
            "applied_action": applied_action,
            "escalation_penalty_code": escalation_penalty_code,
            "ban_review_notified": ban_review_notified,
            "target_banned": target_banned,
            "message": result_message,
        }

    except Exception:
        db.rollback()
        raise


def _resolve_trust_level(
    trust_score: int,
    is_banned: bool,
    is_feature_restricted: bool,
    is_ai_restricted: bool,
    has_ban_review_pending: bool = False,
) -> str:
    """アカウント状態・制限状況から表示用の品性レベル文字列を決定する。"""
    if is_banned:
        return "banned"
    if has_ban_review_pending or trust_score <= settings.trust_score_ban_threshold:
        return "ban_review_pending"
    if is_feature_restricted or trust_score <= settings.trust_score_feature_restrict_threshold:
        return "feature_restricted"
    if is_ai_restricted or trust_score <= settings.trust_score_ai_restrict_threshold:
        return "ai_restricted"
    return "good"


def get_my_trust_and_penalty_status(
    db: Session,
    user: User,
) -> dict:
    """ログイン中ユーザーの品性値・制限状態・有効ペナルティ・全履歴を返す。"""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    trust_score = calculate_user_trust_score(db=db, user_id=user.user_id, now=now)
    active_penalties = list_active_penalties(db=db, user_id=user.user_id, now=now)
    all_penalties = list(
        db.scalars(
            select(Penalty)
            .where(Penalty.user_id == user.user_id)
            .order_by(Penalty.penalty_id.desc())
        ).all()
    )

    is_ai_restricted = any(p.penalty_type in AI_BLOCKING_PENALTY_TYPES for p in active_penalties)
    is_feature_restricted = any(
        p.penalty_type in FEATURE_BLOCKING_PENALTY_TYPES for p in active_penalties
    )
    is_banned = any(p.penalty_type == 4 for p in active_penalties)
    trust_level = _resolve_trust_level(
        trust_score=trust_score,
        is_banned=is_banned,
        is_feature_restricted=is_feature_restricted,
        is_ai_restricted=is_ai_restricted,
    )

    def _serialize(p: Penalty) -> dict:
        return {
            "penalty_code": p.penalty_code,
            "penalty_type": p.penalty_type,
            "penalty_type_label": PENALTY_TYPE_LABELS.get(p.penalty_type, "その他"),
            "reason": p.reason,
            "status": p.status,
            "start_at": p.start_at,
            "end_at": p.end_at,
            "created_at": p.created_at,
        }

    return {
        "user_code": user.user_code,
        "trust_score": trust_score,
        "trust_level": trust_level,
        "is_ai_restricted": is_ai_restricted,
        "is_feature_restricted": is_feature_restricted,
        "is_banned": is_banned,
        "thresholds": {
            "initial": settings.trust_score_initial,
            "ai_restrict": settings.trust_score_ai_restrict_threshold,
            "feature_restrict": settings.trust_score_feature_restrict_threshold,
            "ban": settings.trust_score_ban_threshold,
        },
        "active_penalties": [_serialize(p) for p in active_penalties],
        "penalty_history": [_serialize(p) for p in all_penalties],
    }


def get_public_user_trust_status(
    db: Session,
    target_user_code: str,
) -> dict | None:
    """指定ユーザーの公開品性値（スコア・レベル・BAN有無）を返す（通報詳細理由は非公開）。"""
    target_user = db.scalar(
        select(User).where(User.user_code == target_user_code)
    )
    if target_user is None:
        return None

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    trust_score = calculate_user_trust_score(db=db, user_id=target_user.user_id, now=now)
    active_penalties = list_active_penalties(db=db, user_id=target_user.user_id, now=now)
    is_ai_restricted = any(p.penalty_type in AI_BLOCKING_PENALTY_TYPES for p in active_penalties)
    is_feature_restricted = any(
        p.penalty_type in FEATURE_BLOCKING_PENALTY_TYPES for p in active_penalties
    )
    is_banned = any(p.penalty_type == 4 for p in active_penalties)
    trust_level = _resolve_trust_level(
        trust_score=trust_score,
        is_banned=is_banned,
        is_feature_restricted=is_feature_restricted,
        is_ai_restricted=is_ai_restricted,
    )

    return {
        "user_code": target_user.user_code,
        "trust_score": trust_score,
        "trust_level": trust_level,
        "is_banned": is_banned,
    }


def list_ban_review_candidates(db: Session) -> list[dict]:
    """
    運営向け：BAN審査待ち（t_penalty.penalty_type == 5, status == 1）で
    まだBANされていない有効ユーザー一覧を新しい順で返す。
    """
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    rows = db.execute(
        select(Penalty, User, Profile)
        .join(User, Penalty.user_id == User.user_id)
        .join(Profile, User.user_id == Profile.user_id)
        .where(
            Penalty.penalty_type == 5,
            Penalty.status == 1,
        )
        .order_by(Penalty.penalty_id.desc())
    ).all()

    candidates: list[dict] = []
    seen_user_ids: set[int] = set()
    for review_penalty, user, profile in rows:
        if user.user_id in seen_user_ids:
            continue
        if is_user_deleted(user) or is_user_banned(db=db, user_id=user.user_id, now=now):
            continue

        seen_user_ids.add(user.user_id)
        reports = list_active_penalties(
            db=db,
            user_id=user.user_id,
            now=now,
            penalty_types=(1,),
        )
        candidates.append(
            {
                "user_code": user.user_code,
                "nickname": profile.nickname,
                "trust_score": calculate_user_trust_score(db=db, user_id=user.user_id, now=now),
                "report_count": len(reports),
                "review_penalty_code": review_penalty.penalty_code,
                "review_requested_at": review_penalty.created_at,
                "latest_report_reason": reports[0].reason if reports else None,
            }
        )

    return candidates


def ban_user_manually(
    db: Session,
    target_user_code: str,
    reason: str,
) -> dict | None:
    """
    運営向け：指定ユーザーを手動でBAN（永久利用停止）する。
    1. t_penalty に penalty_type=4（アカウントBAN・無期限）を登録
    2. 未対応のBAN審査待ちレコード（penalty_type=5, status=1）を status=2（対応済み）へ更新
    3. 出品停止・進行中取引キャンセル・未終了通話クローズ・有効サブスク自動解約を実行
    4. 対象ユーザーへBAN通知（notification_type=5）を記録してコミットする
    """
    try:
        target_user = db.scalar(
            select(User).where(User.user_code == target_user_code)
        )
        if target_user is None:
            return None

        if is_user_deleted(target_user):
            raise TargetAlreadyBannedError("退会済みのユーザーはBANできません")
        if is_user_banned(db=db, user_id=target_user.user_id):
            raise TargetAlreadyBannedError("このユーザーは既にBAN（利用停止）されています")

        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        ban_code = _unique_penalty_code(db)

        db.add(
            Penalty(
                penalty_code=ban_code,
                user_id=target_user.user_id,
                penalty_type=4,  # 4: アカウントBAN
                reason=f"[運営手動BAN|0pt] {reason}",
                status=1,
                start_at=now,
                end_at=None,
            )
        )

        # 未処理のBAN審査待ち（penalty_type=5）を対応済み（status=2）に更新
        db.execute(
            update(Penalty)
            .where(
                Penalty.user_id == target_user.user_id,
                Penalty.penalty_type == 5,
                Penalty.status == 1,
            )
            .values(status=2, end_at=now)
        )

        _apply_ban_side_effects_in_tx(db=db, target_user=target_user, now=now)

        add_notification_record(
            db=db,
            user_id=target_user.user_id,
            notification_type=5,
            title="アカウント利用停止（BAN）のお知らせ",
            message=f"運営による審査の結果、規約違反としてアカウントを永久利用停止（BAN）しました。理由: {reason}",
        )

        db.commit()

        return {
            "user_code": target_user.user_code,
            "penalty_code": ban_code,
            "is_banned": True,
            "message": f"会員 {target_user.user_code} を手動でBAN（永久利用停止）しました。",
        }

    except Exception:
        db.rollback()
        raise


def unban_user_manually(
    db: Session,
    target_user_code: str,
) -> dict | None:
    """運営向け：BAN中のユーザーのアカウント利用停止を解除する（penalty_type=4 の status=2 化）。"""
    try:
        target_user = db.scalar(
            select(User).where(User.user_code == target_user_code)
        )
        if target_user is None:
            return None

        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        active_bans = list_active_penalties(
            db=db,
            user_id=target_user.user_id,
            now=now,
            penalty_types=(4,),
        )
        if not active_bans:
            raise TargetNotBannedError("このユーザーは現在BANされていません")

        for ban_row in active_bans:
            ban_row.status = 2
            ban_row.end_at = now

        add_notification_record(
            db=db,
            user_id=target_user.user_id,
            notification_type=5,
            title="アカウント利用停止（BAN）解除のお知らせ",
            message="運営によりアカウントの利用停止（BAN）が解除されました。",
        )

        db.commit()

        return {
            "user_code": target_user.user_code,
            "penalty_code": None,
            "is_banned": False,
            "message": f"会員 {target_user.user_code} のBANを解除しました。",
        }

    except Exception:
        db.rollback()
        raise


def create_penalty_record(
    db: Session,
    user_id: int,
    penalty_type: int,
    reason: str,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> Penalty:
    """ペナルティレコード（t_penalty）を作成してコミットするヘルパー関数。"""
    code = _unique_penalty_code(db)
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    resolved_start = (start_at or now).replace(microsecond=0)
    resolved_end = end_at.replace(microsecond=0) if end_at is not None else None
    penalty = Penalty(
        penalty_code=code,
        user_id=user_id,
        penalty_type=penalty_type,
        reason=reason,
        status=1,
        start_at=resolved_start,
        end_at=resolved_end,
    )
    db.add(penalty)
    db.commit()
    db.refresh(penalty)
    return penalty
