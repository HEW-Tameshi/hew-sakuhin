"""
会員機能 ビジネスロジック（サービス層）モジュール（app/users/service.py）

【このファイルの役割】
- 会員登録、ログイン認証、Google認証、プロフィール編集、パスワード変更/設定、
  退会（論理削除・匿名化・関連取引/出品/通話/サブスク整理）の業務処理とDB操作を担当する。
- 新DB仕様（m_profile.profile_code なし、m_user.user_point 追加、account_status/deleted_at なし）に完全準拠。
"""

from datetime import date, datetime, timezone
from pathlib import Path
import secrets
import string

from pwdlib import PasswordHash
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.calls.models import Call
from app.core.account_status import is_user_banned, is_user_deleted
from app.penalties.service import get_public_user_trust_status
from app.points.models import Subscription
from app.post.models import EmotionLetter
from app.purchases.models import LetterPurchase, Matching
from app.reviews.models import Review
from app.users.models import MemberRank, Profile, User

password_hash = PasswordHash.recommended()

# プロフィール画像の保存先とアップロード制限（最大2MB）
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
AVATARS_DIR = BACKEND_DIR / "uploads" / "avatars"
AVATAR_URL_PREFIX = "/uploads/avatars/"
MAX_AVATAR_BYTES = 2 * 1024 * 1024  # 2MB


class PasswordChangeError(ValueError):
    """パスワード変更時の業務エラー（現在パスワード不一致・同一パスワード指定など）"""
    pass


class UserBannedError(PermissionError):
    """BAN済み（t_penalty.penalty_type == 4）アカウントによるログイン試行時の例外"""
    pass


class AvatarUploadError(ValueError):
    """プロフィール画像の形式不正・サイズ超過などの業務エラー"""
    pass


def generate_code(prefix: str = "M") -> str:
    """
    指定されたプレフィックス（既定 'M'）+ ランダム英大文字・数字6文字の
    計7文字の一意コードを生成する。
    """
    characters = string.ascii_uppercase + string.digits
    return prefix + "".join(secrets.choice(characters) for _ in range(6))


def register_user(
    db: Session,
    email: str,
    password: str,
    nickname: str,
) -> tuple[User, Profile]:
    """会員（m_user）とプロフィール（m_profile）を1トランザクションで登録する。"""
    try:
        existing_user = db.scalar(select(User).where(User.email == email))
        if existing_user:
            raise ValueError("このメールアドレスは既に登録されています")

        hashed_password = password_hash.hash(password)

        user_code = generate_code("M")
        if db.scalar(select(User.user_id).where(User.user_code == user_code)):
            user_code = generate_code("M")

        user = User(
            user_code=user_code,
            email=email,
            password=hashed_password,
            user_point=0,
        )
        db.add(user)
        db.flush()

        profile = Profile(
            user_id=user.user_id,
            nickname=nickname,
            delivery_rank_id=None,
        )
        db.add(profile)

        db.commit()
        db.refresh(user)
        db.refresh(profile)

        return user, profile

    except Exception:
        db.rollback()
        raise


def authenticate_user(
    db: Session,
    email: str,
    password: str,
) -> tuple[User, Profile] | None:
    """有効な会員のメールアドレスとパスワードを検証する（BAN済みは UserBannedError）。"""
    user = db.scalar(select(User).where(User.email == email))

    if user is None or is_user_deleted(user):
        return None

    if not password_hash.verify(password, user.password):
        return None

    if is_user_banned(db=db, user_id=user.user_id):
        raise UserBannedError("このアカウントは規約違反によりBAN（利用停止）されています")

    profile = db.scalar(select(Profile).where(Profile.user_id == user.user_id))
    if profile is None:
        return None

    return user, profile


def register_user_with_google(
    db: Session,
    email: str,
    nickname: str | None = None,
    google_name: str | None = None,
    profile_image: str | None = None,
) -> tuple[User, Profile]:
    """Google認証で検証済みのメールアドレスを使用して、会員とプロフィールを1トランザクションで登録する。"""
    try:
        existing_user = db.scalar(select(User).where(User.email == email))
        if existing_user:
            raise ValueError("このメールアドレスは既に登録されています")

        resolved_nickname = (
            (nickname or "").strip()
            or (google_name or "").strip()
            or email.split("@", 1)[0]
        )[:50]

        resolved_image = (
            profile_image
            if profile_image and len(profile_image) <= 255
            else None
        )

        hashed_password = password_hash.hash(secrets.token_urlsafe(48))

        user_code = generate_code("M")
        if db.scalar(select(User.user_id).where(User.user_code == user_code)):
            user_code = generate_code("M")

        user = User(
            user_code=user_code,
            email=email,
            password=hashed_password,
            user_point=0,
        )
        db.add(user)
        db.flush()

        profile = Profile(
            user_id=user.user_id,
            nickname=resolved_nickname,
            profile_image=resolved_image,
            delivery_rank_id=None,
        )
        db.add(profile)
        db.commit()

        db.refresh(user)
        db.refresh(profile)

        return user, profile

    except Exception:
        db.rollback()
        raise


def authenticate_user_with_google(
    db: Session,
    email: str,
) -> tuple[User, Profile] | None:
    """Google認証で検証済みのメールアドレスを使って、有効な会員を検索する（BAN済みは UserBannedError）。"""
    user = db.scalar(select(User).where(User.email == email))

    if user is None or is_user_deleted(user):
        return None

    if is_user_banned(db=db, user_id=user.user_id):
        raise UserBannedError("このアカウントは規約違反によりBAN（利用停止）されています")

    profile = db.scalar(select(Profile).where(Profile.user_id == user.user_id))
    if profile is None:
        return None

    return user, profile


def update_user_profile(
    db: Session,
    user: User,
    fields_to_update: dict,
) -> tuple[User, Profile] | None:
    """ログイン中会員のプロフィール（m_profile）およびメールアドレス（m_user.email）を部分更新する。"""
    try:
        profile = db.scalar(select(Profile).where(Profile.user_id == user.user_id))
        if profile is None:
            return None

        if "email" in fields_to_update and fields_to_update["email"] is not None:
            new_email = str(fields_to_update["email"])
            if new_email != user.email:
                duplicate = db.scalar(
                    select(User.user_id).where(
                        User.email == new_email,
                        User.user_id != user.user_id,
                    )
                )
                if duplicate is not None:
                    raise ValueError("このメールアドレスは既に使用されています")
                user.email = new_email

        if "nickname" in fields_to_update and fields_to_update["nickname"] is not None:
            profile.nickname = fields_to_update["nickname"]

        if "profile_image" in fields_to_update:
            profile.profile_image = fields_to_update["profile_image"]

        if "introduction" in fields_to_update:
            profile.introduction = fields_to_update["introduction"]

        db.commit()
        db.refresh(user)
        db.refresh(profile)

        return user, profile

    except Exception:
        db.rollback()
        raise


def change_user_password(
    db: Session,
    user: User,
    current_password: str,
    new_password: str,
) -> None:
    """現在のパスワードを照合したうえで、新しいパスワードへ更新する。"""
    try:
        if not password_hash.verify(current_password, user.password):
            raise PasswordChangeError("現在のパスワードが正しくありません")

        if current_password == new_password:
            raise PasswordChangeError("現在と同じパスワードは設定できません")

        user.password = password_hash.hash(new_password)
        db.commit()
        db.refresh(user)

    except Exception:
        db.rollback()
        raise


def set_password_with_google(
    db: Session,
    user: User,
    verified_google_email: str,
    new_password: str,
) -> None:
    """Google IDトークンで再認証し、ログイン用の新パスワードを設定する。"""
    try:
        if verified_google_email.lower() != user.email.lower():
            raise PermissionError("ログイン中のアカウントと異なるGoogleアカウントです")

        user.password = password_hash.hash(new_password)
        db.commit()
        db.refresh(user)

    except Exception:
        db.rollback()
        raise


def delete_user_account(
    db: Session,
    user: User,
) -> None:
    """
    会員を退会（論理削除・匿名化）し、出品停止・進行中取引のキャンセル・未終了通話の終了・
    有効サブスクの自動解約を行う。
    ※新DB仕様（account_status/deleted_at なし）のため、email を
      `deleted_<user_code>_<rand>@deleted.invalid` へ置換することで退会状態を表す。
    """
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    today = date.today()
    active_statuses = [1, 2, 3]

    affected_matching_ids = db.scalars(
        select(Matching.matching_id).where(
            (
                (Matching.seller_id == user.user_id)
                | (Matching.buyer_id == user.user_id)
            ),
            Matching.status.in_(active_statuses),
        )
    ).all()

    affected_letter_ids = []
    if affected_matching_ids:
        affected_letter_ids = db.scalars(
            select(LetterPurchase.letter_id)
            .join(
                Matching,
                Matching.purchase_id == LetterPurchase.purchase_id,
            )
            .where(Matching.matching_id.in_(affected_matching_ids))
        ).all()

        db.execute(
            update(Matching)
            .where(Matching.matching_id.in_(affected_matching_ids))
            .values(status=5)
        )

        active_calls = db.scalars(
            select(Call).where(
                Call.matching_id.in_(affected_matching_ids),
                Call.ended_at.is_(None),
            )
        ).all()
        for active_call in active_calls:
            active_call.ended_at = now
            active_call.duration = max(
                0, int((now - active_call.started_at).total_seconds())
            )

    db.execute(
        update(EmotionLetter)
        .where(
            EmotionLetter.seller_id == user.user_id,
            EmotionLetter.status == 1,
        )
        .values(status=4)
    )

    if affected_letter_ids:
        db.execute(
            update(EmotionLetter)
            .where(EmotionLetter.letter_id.in_(affected_letter_ids))
            .values(status=4)
        )

    db.execute(
        update(Subscription)
        .where(
            Subscription.user_id == user.user_id,
            Subscription.status == 1,
        )
        .values(status=2, end_date=today)
    )

    # 会員情報・プロフィールを匿名化（@deleted.invalid で退会済み判定）
    user.email = f"deleted_{user.user_code}_{secrets.token_hex(4)}@deleted.invalid"
    user.password = password_hash.hash(secrets.token_urlsafe(48))

    profile = db.scalar(select(Profile).where(Profile.user_id == user.user_id))
    if profile is not None:
        profile.nickname = "退会済みユーザー"
        profile.profile_image = None
        profile.introduction = None


def _detect_image_extension(content: bytes) -> str | None:
    """
    アップロードされたバイナリ先頭のマジックバイトから安全な画像拡張子を判定する。
    拡張子偽装（HTMLやスクリプトのアップロード）を防ぐため、実際のバイナリヘッダーを確認する。
    """
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    return None


def _remove_local_avatar_if_exists(profile_image_path: str | None) -> None:
    """以前アップロードされたローカル画像（/uploads/avatars/...）が存在すれば安全に削除する。"""
    if not profile_image_path or not profile_image_path.startswith(AVATAR_URL_PREFIX):
        return
    filename = profile_image_path[len(AVATAR_URL_PREFIX):]
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        return
    target_path = (AVATARS_DIR / filename).resolve()
    try:
        target_path.relative_to(AVATARS_DIR.resolve())
        if target_path.is_file():
            target_path.unlink()
    except (ValueError, OSError):
        pass


def save_user_avatar(
    db: Session,
    user: User,
    content: bytes,
) -> tuple[User, Profile] | None:
    """
    プロフィール画像ファイルを検証して backend/uploads/avatars/ へ保存し、
    m_profile.profile_image に公開パス（/uploads/avatars/...）を記録する。
    """
    if not content:
        raise AvatarUploadError("画像ファイルが空です")
    if len(content) > MAX_AVATAR_BYTES:
        raise AvatarUploadError("画像サイズは2MB以下にしてください")

    ext = _detect_image_extension(content)
    if ext is None:
        raise AvatarUploadError(
            "対応している画像形式は PNG / JPEG / GIF / WebP のみです"
        )

    profile = db.scalar(select(Profile).where(Profile.user_id == user.user_id))
    if profile is None:
        return None

    AVATARS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{user.user_code}_{secrets.token_hex(8)}{ext}"
    file_path = AVATARS_DIR / filename
    old_image = profile.profile_image

    try:
        file_path.write_bytes(content)
        profile.profile_image = f"{AVATAR_URL_PREFIX}{filename}"
        db.commit()
        db.refresh(user)
        db.refresh(profile)
    except Exception:
        db.rollback()
        if file_path.is_file():
            try:
                file_path.unlink()
            except OSError:
                pass
        raise

    # DB更新成功後に古いローカル画像ファイルを削除
    _remove_local_avatar_if_exists(old_image)
    return user, profile


def get_public_user_profile(
    db: Session,
    target_user_code: str,
) -> dict | None:
    """
    指定ユーザー（user_code）の公開プロフィール情報を取得する。
    ※メールアドレス・所持ポイントなどの非公開情報は返さない。退会済み・未存在は None。
    """
    row = db.execute(
        select(User, Profile)
        .join(Profile, User.user_id == Profile.user_id)
        .where(User.user_code == target_user_code)
    ).first()
    if row is None:
        return None

    target_user, profile = row
    if is_user_deleted(target_user):
        return None

    rank = (
        db.get(MemberRank, profile.delivery_rank_id)
        if profile.delivery_rank_id is not None
        else None
    )

    review_ratings = list(
        db.scalars(
            select(Review.rating).where(Review.reviewee_id == target_user.user_id)
        ).all()
    )
    review_count = len(review_ratings)
    average_rating = (
        round(sum(review_ratings) / review_count, 1) if review_count > 0 else None
    )

    active_letter_count = int(
        db.scalar(
            select(func.count(EmotionLetter.letter_id)).where(
                EmotionLetter.seller_id == target_user.user_id,
                EmotionLetter.status == 1,
            )
        )
        or 0
    )

    trust_info = get_public_user_trust_status(
        db=db,
        target_user_code=target_user.user_code,
    ) or {
        "trust_score": 100,
        "trust_level": "good",
        "is_banned": False,
    }

    return {
        "user_code": target_user.user_code,
        "profile_id": profile.profile_id,
        "nickname": profile.nickname,
        "profile_image": profile.profile_image,
        "introduction": profile.introduction,
        "delivery_rank_id": profile.delivery_rank_id,
        "delivery_rank_name": rank.rank_name if rank is not None else None,
        "review_count": review_count,
        "average_rating": average_rating,
        "active_letter_count": active_letter_count,
        "trust_score": trust_info["trust_score"],
        "trust_level": trust_info["trust_level"],
        "is_banned": trust_info["is_banned"],
    }
