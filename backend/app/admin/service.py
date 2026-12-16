"""
運営管理コンソール専用 ビジネスロジックモジュール（app/admin/service.py）

【このファイルの役割】
- 既存18テーブルのみを参照・更新し、運営コンソール向けの集計・一覧・詳細・処置ロジックを提供する。
"""

from datetime import datetime, timezone

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.admin.schemas import LETTER_STATUS_LABELS
from app.ai_analysis.rate_limit import ai_rate_limiter
from app.core.account_status import is_user_deleted
from app.core.config import settings
from app.notifications.service import add_notification_record
from app.penalties.models import Penalty
from app.penalties.schemas import PENALTY_TYPE_LABELS
from app.penalties.service import (
    AI_BLOCKING_PENALTY_TYPES,
    FEATURE_BLOCKING_PENALTY_TYPES,
    _extract_deduction_points,
    _resolve_trust_level,
    calculate_user_trust_score,
    list_ban_review_candidates,
    unban_user_manually,
)
from app.points.models import Subscription
from app.post.models import EmotionCategory, EmotionLetter
from app.purchases.models import Matching
from app.reviews.models import Review
from app.users.models import MemberRank, Profile, User


def _is_penalty_currently_active(penalty: Penalty, now: datetime) -> bool:
    """ペナルティ1件が現在時刻で有効（適用中）か判定する。"""
    if penalty.status != 1:
        return False
    if penalty.start_at > now:
        return False
    if penalty.end_at is not None and penalty.end_at <= now:
        return False
    return True


def _serialize_penalty(penalty: Penalty, user_code: str, nickname: str) -> dict:
    return {
        "penalty_code": penalty.penalty_code,
        "user_code": user_code,
        "nickname": nickname,
        "penalty_type": penalty.penalty_type,
        "penalty_type_label": PENALTY_TYPE_LABELS.get(penalty.penalty_type, "その他"),
        "reason": penalty.reason,
        "status": penalty.status,
        "status_label": "有効" if penalty.status == 1 else "解除済",
        "start_at": penalty.start_at,
        "end_at": penalty.end_at,
        "created_at": penalty.created_at,
    }


def _serialize_letter(
    letter: EmotionLetter,
    seller: User,
    profile: Profile | None,
    category: EmotionCategory | None,
) -> dict:
    return {
        "letter_id": letter.letter_id,
        "seller_code": seller.user_code,
        "seller_nickname": profile.nickname if profile else seller.user_code,
        "category_code": category.category_code if category else "",
        "category_name": category.category_name if category else "その他",
        "title": letter.title,
        "content": letter.content,
        "desired_duration": letter.desired_duration,
        "point": letter.point,
        "status": letter.status,
        "status_label": LETTER_STATUS_LABELS.get(letter.status, "その他"),
        "created_at": letter.created_at,
    }


def _build_all_user_summaries(db: Session, now: datetime) -> list[dict]:
    """全ユーザーの品性値・制限状況・通報件数・サブスク有無を一括集計して返す。"""
    user_rows = db.execute(
        select(User, Profile, MemberRank)
        .outerjoin(Profile, User.user_id == Profile.user_id)
        .outerjoin(MemberRank, Profile.delivery_rank_id == MemberRank.rank_id)
        .order_by(User.user_id.desc())
    ).all()

    all_penalties = list(
        db.scalars(select(Penalty).order_by(Penalty.penalty_id.desc())).all()
    )
    penalties_by_user: dict[int, list[Penalty]] = {}
    for p in all_penalties:
        penalties_by_user.setdefault(p.user_id, []).append(p)

    active_sub_user_ids = set(
        db.scalars(
            select(Subscription.user_id).where(Subscription.status == 1)
        ).all()
    )

    active_letter_counts = dict(
        db.execute(
            select(EmotionLetter.seller_id, func.count(EmotionLetter.letter_id))
            .where(EmotionLetter.status == 1)
            .group_by(EmotionLetter.seller_id)
        ).all()
    )

    summaries: list[dict] = []
    for user, profile, rank in user_rows:
        deleted = is_user_deleted(user)
        user_penalties = penalties_by_user.get(user.user_id, [])
        active_penalties = [
            p for p in user_penalties if _is_penalty_currently_active(p, now)
        ]

        total_deduction = sum(_extract_deduction_points(p) for p in active_penalties)
        trust_score = max(
            0, min(settings.trust_score_initial, settings.trust_score_initial - total_deduction)
        )

        is_banned = any(p.penalty_type == 4 for p in active_penalties)
        is_feature_restricted = any(
            p.penalty_type in FEATURE_BLOCKING_PENALTY_TYPES for p in active_penalties
        )
        is_ai_restricted = any(
            p.penalty_type in AI_BLOCKING_PENALTY_TYPES for p in active_penalties
        )
        has_ban_review_pending = (not deleted) and (not is_banned) and any(
            p.penalty_type == 5 for p in active_penalties
        )
        report_count = sum(1 for p in active_penalties if p.penalty_type == 1)

        if deleted:
            trust_level = "deleted"
        else:
            trust_level = _resolve_trust_level(
                trust_score=trust_score,
                is_banned=is_banned,
                is_feature_restricted=is_feature_restricted,
                is_ai_restricted=is_ai_restricted,
                has_ban_review_pending=has_ban_review_pending,
            )

        summaries.append(
            {
                "user_code": user.user_code,
                "nickname": profile.nickname if profile else user.user_code,
                "email": user.email,
                "user_point": int(user.user_point or 0),
                "rank_name": rank.rank_name if rank else None,
                "has_active_subscription": user.user_id in active_sub_user_ids,
                "trust_score": trust_score,
                "trust_level": trust_level,
                "is_ai_restricted": is_ai_restricted,
                "is_feature_restricted": is_feature_restricted,
                "is_banned": is_banned,
                "has_ban_review_pending": has_ban_review_pending,
                "is_deleted": deleted,
                "report_count": report_count,
                "active_letter_count": int(active_letter_counts.get(user.user_id, 0)),
                "created_at": user.created_at,
            }
        )

    return summaries


def get_admin_summary(db: Session) -> dict:
    """運営ダッシュボード概要（KPI＋直近ペナルティログ）を取得する。"""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    summaries = _build_all_user_summaries(db=db, now=now)

    total_users = len(summaries)
    deleted_users = sum(1 for u in summaries if u["is_deleted"])
    active_users = total_users - deleted_users
    ban_review_pending_count = sum(1 for u in summaries if u["has_ban_review_pending"])
    banned_users_count = sum(1 for u in summaries if u["is_banned"] and not u["is_deleted"])
    restricted_users_count = sum(
        1
        for u in summaries
        if (not u["is_deleted"])
        and (not u["is_banned"])
        and (u["is_ai_restricted"] or u["is_feature_restricted"])
    )
    active_subscriptions_count = sum(1 for u in summaries if u["has_active_subscription"])
    active_letters_count = int(
        db.scalar(
            select(func.count(EmotionLetter.letter_id)).where(EmotionLetter.status == 1)
        )
        or 0
    )
    total_reports_count = int(
        db.scalar(
            select(func.count(Penalty.penalty_id)).where(Penalty.penalty_type == 1)
        )
        or 0
    )

    recent_penalties = list_admin_penalties(db=db, limit=10)

    return {
        "total_users": total_users,
        "active_users": active_users,
        "deleted_users": deleted_users,
        "ban_review_pending_count": ban_review_pending_count,
        "restricted_users_count": restricted_users_count,
        "banned_users_count": banned_users_count,
        "active_subscriptions_count": active_subscriptions_count,
        "active_letters_count": active_letters_count,
        "total_reports_count": total_reports_count,
        "ai_analysis_enabled": settings.ai_analysis_enabled,
        "ai_global_daily_used": ai_rate_limiter.get_global_daily_usage(),
        "ai_global_daily_limit": settings.ai_global_daily_limit,
        "recent_penalties": recent_penalties,
    }


def list_admin_users(
    db: Session,
    q: str | None = None,
    status_filter: str = "all",
    subscription_filter: str = "all",
    sort: str = "trust_asc",
) -> list[dict]:
    """全ユーザーを検索・絞り込み・並び替え付きで取得する。"""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    items = _build_all_user_summaries(db=db, now=now)

    if q and q.strip():
        kw = q.strip().lower()
        items = [
            u
            for u in items
            if kw in u["user_code"].lower()
            or kw in u["nickname"].lower()
            or kw in u["email"].lower()
        ]

    if status_filter and status_filter != "all":
        if status_filter == "restricted":
            items = [
                u
                for u in items
                if (not u["is_deleted"])
                and (u["is_ai_restricted"] or u["is_feature_restricted"] or u["is_banned"])
            ]
        else:
            items = [u for u in items if u["trust_level"] == status_filter]

    if subscription_filter == "premium":
        items = [u for u in items if u["has_active_subscription"]]
    elif subscription_filter == "free":
        items = [u for u in items if not u["has_active_subscription"]]

    if sort == "trust_asc":
        items.sort(key=lambda u: (u["is_deleted"], u["trust_score"], -u["report_count"]))
    elif sort == "reports_desc":
        items.sort(key=lambda u: (-u["report_count"], u["trust_score"]))
    elif sort == "points_desc":
        items.sort(key=lambda u: -u["user_point"])
    else:
        items.sort(key=lambda u: u["created_at"], reverse=True)

    return items


def get_admin_user_detail(db: Session, target_user_code: str) -> dict | None:
    """指定ユーザーの詳細情報（全ペナルティ履歴・出品一覧・取引/レビュー集計）を取得する。"""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    row = db.execute(
        select(User, Profile, MemberRank)
        .outerjoin(Profile, User.user_id == Profile.user_id)
        .outerjoin(MemberRank, Profile.delivery_rank_id == MemberRank.rank_id)
        .where(User.user_code == target_user_code)
    ).first()
    if row is None:
        return None

    user, profile, rank = row
    deleted = is_user_deleted(user)
    nickname = profile.nickname if profile else user.user_code

    all_penalties = list(
        db.scalars(
            select(Penalty)
            .where(Penalty.user_id == user.user_id)
            .order_by(Penalty.penalty_id.desc())
        ).all()
    )
    active_penalties = [p for p in all_penalties if _is_penalty_currently_active(p, now)]
    total_deduction = sum(_extract_deduction_points(p) for p in active_penalties)
    trust_score = max(
        0, min(settings.trust_score_initial, settings.trust_score_initial - total_deduction)
    )
    is_banned = any(p.penalty_type == 4 for p in active_penalties)
    is_feature_restricted = any(
        p.penalty_type in FEATURE_BLOCKING_PENALTY_TYPES for p in active_penalties
    )
    is_ai_restricted = any(
        p.penalty_type in AI_BLOCKING_PENALTY_TYPES for p in active_penalties
    )
    has_ban_review_pending = (not deleted) and (not is_banned) and any(
        p.penalty_type == 5 for p in active_penalties
    )
    report_count = sum(1 for p in active_penalties if p.penalty_type == 1)

    trust_level = (
        "deleted"
        if deleted
        else _resolve_trust_level(
            trust_score=trust_score,
            is_banned=is_banned,
            is_feature_restricted=is_feature_restricted,
            is_ai_restricted=is_ai_restricted,
            has_ban_review_pending=has_ban_review_pending,
        )
    )

    has_sub = (
        db.scalar(
            select(Subscription.subscription_id).where(
                Subscription.user_id == user.user_id,
                Subscription.status == 1,
            )
        )
        is not None
    )

    letter_rows = db.execute(
        select(EmotionLetter, EmotionCategory)
        .outerjoin(EmotionCategory, EmotionLetter.category_id == EmotionCategory.category_id)
        .where(EmotionLetter.seller_id == user.user_id)
        .order_by(EmotionLetter.letter_id.desc())
        .limit(20)
    ).all()
    active_letter_count = sum(1 for letter, _ in letter_rows if letter.status == 1)

    matching_count = int(
        db.scalar(
            select(func.count(Matching.matching_id)).where(
                or_(
                    Matching.seller_id == user.user_id,
                    Matching.buyer_id == user.user_id,
                )
            )
        )
        or 0
    )

    review_agg = db.execute(
        select(func.count(Review.review_id), func.avg(Review.rating)).where(
            Review.reviewee_id == user.user_id
        )
    ).first()
    review_count = int(review_agg[0] or 0) if review_agg else 0
    avg_rating = (
        round(float(review_agg[1]), 2)
        if review_agg and review_agg[1] is not None
        else None
    )

    return {
        "user_code": user.user_code,
        "nickname": nickname,
        "email": user.email,
        "user_point": int(user.user_point or 0),
        "rank_name": rank.rank_name if rank else None,
        "has_active_subscription": has_sub,
        "trust_score": trust_score,
        "trust_level": trust_level,
        "is_ai_restricted": is_ai_restricted,
        "is_feature_restricted": is_feature_restricted,
        "is_banned": is_banned,
        "has_ban_review_pending": has_ban_review_pending,
        "is_deleted": deleted,
        "report_count": report_count,
        "active_letter_count": active_letter_count,
        "created_at": user.created_at,
        "introduction": profile.introduction if profile else None,
        "profile_image": profile.profile_image if profile else None,
        "matching_count": matching_count,
        "review_count": review_count,
        "average_rating": avg_rating,
        "penalty_history": [
            _serialize_penalty(p, user.user_code, nickname) for p in all_penalties
        ],
        "letters": [
            _serialize_letter(letter, user, profile, category)
            for letter, category in letter_rows
        ],
    }


def list_admin_ban_candidates(db: Session) -> list[dict]:
    """BAN審査キュー用の候補一覧（メール・出品中件数付き）を返す。"""
    base = list_ban_review_candidates(db=db)
    if not base:
        return []

    codes = [item["user_code"] for item in base]
    users = list(db.scalars(select(User).where(User.user_code.in_(codes))).all())
    user_by_code = {u.user_code: u for u in users}
    user_ids = [u.user_id for u in users]

    active_letter_counts = dict(
        db.execute(
            select(EmotionLetter.seller_id, func.count(EmotionLetter.letter_id))
            .where(
                EmotionLetter.seller_id.in_(user_ids),
                EmotionLetter.status == 1,
            )
            .group_by(EmotionLetter.seller_id)
        ).all()
    )

    enriched: list[dict] = []
    for item in base:
        u = user_by_code.get(item["user_code"])
        enriched.append(
            {
                **item,
                "email": u.email if u else "",
                "active_letter_count": int(active_letter_counts.get(u.user_id, 0)) if u else 0,
            }
        )
    return enriched


def dismiss_ban_review(
    db: Session,
    target_user_code: str,
    note: str | None = None,
) -> dict | None:
    """BAN審査待ち（penalty_type=5, status=1）を「見送り（解除済み）」にする。"""
    try:
        user = db.scalar(select(User).where(User.user_code == target_user_code))
        if user is None:
            return None

        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        pending = list(
            db.scalars(
                select(Penalty).where(
                    Penalty.user_id == user.user_id,
                    Penalty.penalty_type == 5,
                    Penalty.status == 1,
                )
            ).all()
        )
        if not pending:
            raise ValueError("このユーザーに未処理のBAN審査待ちレコードはありません")

        for p in pending:
            p.status = 2
            p.end_at = now
            if note and note.strip():
                p.reason = f"{p.reason} [運営見送りメモ: {note.strip()}]"

        add_notification_record(
            db=db,
            user_id=user.user_id,
            notification_type=5,
            title="アカウント審査完了のお知らせ",
            message="運営による審査の結果、今回のアカウント永久停止は見送られました。引き続きマナーを守ってご利用ください。",
        )

        db.commit()
        trust_after = calculate_user_trust_score(db=db, user_id=user.user_id, now=now)
        return {
            "message": f"会員 {user.user_code} のBAN審査を見送り（完了）にしました。",
            "target_id": user.user_code,
            "trust_score_after": trust_after,
        }
    except Exception:
        db.rollback()
        raise


def lift_penalty_manually(db: Session, penalty_code: str) -> dict | None:
    """個別のペナルティレコード（通報減点・AI制限・機能制限・BAN・審査待ち）を手動解除する。"""
    try:
        penalty = db.scalar(
            select(Penalty).where(Penalty.penalty_code == penalty_code)
        )
        if penalty is None:
            return None

        user = db.get(User, penalty.user_id)
        if user is None:
            return None

        if penalty.status != 1:
            raise ValueError("このペナルティは既に解除済みです")

        # BAN（type=4）の場合は既存の unban_user_manually へ委譲
        if penalty.penalty_type == 4:
            res = unban_user_manually(db=db, target_user_code=user.user_code)
            now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
            trust_after = calculate_user_trust_score(db=db, user_id=user.user_id, now=now)
            return {
                "message": res["message"] if res else "BANを解除しました。",
                "target_id": penalty_code,
                "trust_score_after": trust_after,
            }

        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        penalty.status = 2
        penalty.end_at = now
        db.flush()

        trust_after = calculate_user_trust_score(db=db, user_id=user.user_id, now=now)
        db.commit()

        return {
            "message": f"ペナルティ {penalty_code} を解除しました（現在の品性値: {trust_after}）。",
            "target_id": penalty_code,
            "trust_score_after": trust_after,
        }
    except Exception:
        db.rollback()
        raise


def list_admin_penalties(
    db: Session,
    q: str | None = None,
    penalty_type: int | None = None,
    status_value: int | None = None,
    limit: int = 100,
) -> list[dict]:
    """全ユーザーの通報・ペナルティ履歴を新しい順で横断取得する。"""
    stmt = (
        select(Penalty, User, Profile)
        .join(User, Penalty.user_id == User.user_id)
        .outerjoin(Profile, User.user_id == Profile.user_id)
        .order_by(Penalty.penalty_id.desc())
    )
    if penalty_type is not None:
        stmt = stmt.where(Penalty.penalty_type == penalty_type)
    if status_value is not None:
        stmt = stmt.where(Penalty.status == status_value)

    rows = db.execute(stmt.limit(max(1, min(limit, 300)))).all()
    result = [
        _serialize_penalty(
            p,
            user.user_code,
            profile.nickname if profile else user.user_code,
        )
        for p, user, profile in rows
    ]

    if q and q.strip():
        kw = q.strip().lower()
        result = [
            r
            for r in result
            if kw in r["penalty_code"].lower()
            or kw in r["user_code"].lower()
            or kw in r["nickname"].lower()
            or kw in r["reason"].lower()
        ]

    return result


def list_admin_letters(
    db: Session,
    q: str | None = None,
    letter_status: int | None = None,
    limit: int = 100,
) -> list[dict]:
    """出品監視用：全感情レターを新しい順で取得する。"""
    stmt = (
        select(EmotionLetter, User, Profile, EmotionCategory)
        .join(User, EmotionLetter.seller_id == User.user_id)
        .outerjoin(Profile, User.user_id == Profile.user_id)
        .outerjoin(EmotionCategory, EmotionLetter.category_id == EmotionCategory.category_id)
        .order_by(EmotionLetter.letter_id.desc())
    )
    if letter_status is not None:
        stmt = stmt.where(EmotionLetter.status == letter_status)

    rows = db.execute(stmt.limit(max(1, min(limit, 300)))).all()
    items = [
        _serialize_letter(letter, seller, profile, category)
        for letter, seller, profile, category in rows
    ]

    if q and q.strip():
        kw = q.strip().lower()
        items = [
            it
            for it in items
            if kw in it["title"].lower()
            or kw in it["content"].lower()
            or kw in it["seller_code"].lower()
            or kw in it["seller_nickname"].lower()
        ]

    return items


def stop_letter_as_admin(
    db: Session,
    letter_id: int,
    reason: str,
) -> dict | None:
    """運営権限で指定レターを強制停止（status=4）し、出品者へ通知する。"""
    try:
        letter = db.scalar(
            select(EmotionLetter).where(EmotionLetter.letter_id == letter_id)
        )
        if letter is None:
            return None

        if letter.status == 4:
            raise ValueError("この出品は既に停止・取り下げ済みです")

        db.execute(
            update(EmotionLetter)
            .where(EmotionLetter.letter_id == letter.letter_id)
            .values(status=4)
        )
        add_notification_record(
            db=db,
            user_id=letter.seller_id,
            notification_type=5,
            title="出品の掲載停止のお知らせ",
            message=f"出品「{letter.title}」は運営により掲載が停止されました。理由: {reason}",
        )
        db.commit()
        return {
            "message": f"出品 ID:{letter.letter_id}（「{letter.title}」）を強制停止しました。",
            "target_id": str(letter.letter_id),
        }
    except Exception:
        db.rollback()
        raise


def get_admin_system_status() -> dict:
    """システム管理ビュー用のAI設定・稼働状況・品性値閾値を返す。"""
    return {
        "ai_analysis_enabled": settings.ai_analysis_enabled,
        "gemini_configured": bool(settings.gemini_api_key),
        "gemini_model": settings.gemini_model,
        "ai_global_daily_used": ai_rate_limiter.get_global_daily_usage(),
        "ai_global_daily_limit": settings.ai_global_daily_limit,
        "ai_free_daily_limit": settings.ai_free_daily_limit,
        "ai_sub_daily_limit": settings.ai_sub_daily_limit,
        "ai_sub_extra_point_cost": settings.ai_sub_extra_point_cost,
        "ai_rate_limit_max_requests": settings.ai_rate_limit_max_requests,
        "ai_rate_limit_window_seconds": settings.ai_rate_limit_window_seconds,
        "trust_score_initial": settings.trust_score_initial,
        "trust_score_ai_restrict_threshold": settings.trust_score_ai_restrict_threshold,
        "trust_score_feature_restrict_threshold": settings.trust_score_feature_restrict_threshold,
        "trust_score_ban_threshold": settings.trust_score_ban_threshold,
        "admin_user_codes": settings.admin_user_codes_list,
    }


def toggle_ai_analysis_enabled(enabled: bool) -> dict:
    """AI分析の緊急停止スイッチ（settings.ai_analysis_enabled）をランタイム切替する。"""
    settings.ai_analysis_enabled = enabled
    return get_admin_system_status()
