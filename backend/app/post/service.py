"""
出品機能 ビジネスロジック（サービス層）モジュール（app/post/service.py）

【このファイルの役割】
- 新DB仕様（t_emotion_letter: letter_id主キー、start_at・delete_at追加、account_statusなし）に準拠した
  感情レターの出品登録・検索一覧・自分の履歴・詳細・編集・取り下げを担当する。
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import not_, or_, select
from sqlalchemy.orm import Session

from app.core.account_status import DELETED_EMAIL_SUFFIX
from app.post.models import EmotionCategory, EmotionLetter
from app.users.models import Profile, User


def create_emotion_letter(
    db: Session,
    seller: User,
    category_code: str,
    title: str,
    content: str,
    desired_duration: int,
    point: int,
    start_at: datetime | None = None,
    delete_at: datetime | None = None,
) -> tuple[EmotionLetter, EmotionCategory]:
    """感情レター（t_emotion_letter）を1トランザクションで登録する。"""
    try:
        emotion_category = db.scalar(
            select(EmotionCategory).where(
                EmotionCategory.category_code == category_code
            )
        )
        if emotion_category is None:
            raise ValueError("指定された感情カテゴリが存在しません")

        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        resolved_start = (start_at or now).replace(tzinfo=None, microsecond=0)
        resolved_delete = (
            delete_at.replace(tzinfo=None, microsecond=0)
            if delete_at is not None
            else resolved_start + timedelta(days=30)
        )

        letter = EmotionLetter(
            seller_id=seller.user_id,
            category_id=emotion_category.category_id,
            title=title,
            content=content,
            desired_duration=desired_duration,
            start_at=resolved_start,
            point=point,
            status=1,
            delete_at=resolved_delete,
        )
        db.add(letter)
        db.commit()
        db.refresh(letter)

        return letter, emotion_category

    except Exception:
        db.rollback()
        raise


def list_emotion_letters(
    db: Session,
    keyword: str | None = None,
    category_code: str | None = None,
    min_point: int | None = None,
    max_point: int | None = None,
    min_duration: int | None = None,
    max_duration: int | None = None,
    sort: str = "newest",
) -> list[tuple[EmotionLetter, User, Profile, EmotionCategory]]:
    """出品中（status == 1）の感情レター一覧を検索・絞り込み・並び替え付きで取得する。"""
    stmt = (
        select(EmotionLetter, User, Profile, EmotionCategory)
        .join(User, EmotionLetter.seller_id == User.user_id)
        .join(Profile, User.user_id == Profile.user_id)
        .join(
            EmotionCategory,
            EmotionLetter.category_id == EmotionCategory.category_id,
        )
        .where(
            EmotionLetter.status == 1,
            not_(User.email.like(f"%{DELETED_EMAIL_SUFFIX}")),
        )
    )

    if keyword:
        like_pattern = f"%{keyword}%"
        stmt = stmt.where(
            or_(
                EmotionLetter.title.like(like_pattern),
                EmotionLetter.content.like(like_pattern),
            )
        )

    if category_code:
        stmt = stmt.where(EmotionCategory.category_code == category_code)

    if min_point is not None:
        stmt = stmt.where(EmotionLetter.point >= min_point)

    if max_point is not None:
        stmt = stmt.where(EmotionLetter.point <= max_point)

    if min_duration is not None:
        stmt = stmt.where(EmotionLetter.desired_duration >= min_duration)

    if max_duration is not None:
        stmt = stmt.where(EmotionLetter.desired_duration <= max_duration)

    if sort == "point_asc":
        stmt = stmt.order_by(EmotionLetter.point.asc(), EmotionLetter.letter_id.desc())
    elif sort == "point_desc":
        stmt = stmt.order_by(EmotionLetter.point.desc(), EmotionLetter.letter_id.desc())
    else:
        stmt = stmt.order_by(EmotionLetter.letter_id.desc())

    return [tuple(row) for row in db.execute(stmt).all()]


def list_my_emotion_letters(
    db: Session,
    seller: User,
    letter_status: int | None = None,
) -> list[tuple[EmotionLetter, User, Profile, EmotionCategory]]:
    """ログイン中ユーザー自身の出品履歴一覧を新着順で取得する。"""
    stmt = (
        select(EmotionLetter, User, Profile, EmotionCategory)
        .join(User, EmotionLetter.seller_id == User.user_id)
        .join(Profile, User.user_id == Profile.user_id)
        .join(
            EmotionCategory,
            EmotionLetter.category_id == EmotionCategory.category_id,
        )
        .where(EmotionLetter.seller_id == seller.user_id)
    )

    if letter_status is not None:
        stmt = stmt.where(EmotionLetter.status == letter_status)

    stmt = stmt.order_by(EmotionLetter.letter_id.desc())
    return [tuple(row) for row in db.execute(stmt).all()]


def get_emotion_letter_by_id(
    db: Session,
    letter_id: int,
) -> tuple[EmotionLetter, User, Profile, EmotionCategory] | None:
    """指定されたレターID（letter_id）の出品中レター詳細を1件取得する。"""
    stmt = (
        select(EmotionLetter, User, Profile, EmotionCategory)
        .join(User, EmotionLetter.seller_id == User.user_id)
        .join(Profile, User.user_id == Profile.user_id)
        .join(
            EmotionCategory,
            EmotionLetter.category_id == EmotionCategory.category_id,
        )
        .where(
            EmotionLetter.letter_id == letter_id,
            EmotionLetter.status == 1,
            not_(User.email.like(f"%{DELETED_EMAIL_SUFFIX}")),
        )
    )

    row = db.execute(stmt).first()
    if row is None:
        return None

    letter, seller, profile, category = row
    return letter, seller, profile, category


def update_emotion_letter(
    db: Session,
    letter_id: int,
    current_user: User,
    category_code: str,
    title: str,
    content: str,
    desired_duration: int,
    point: int,
    start_at: datetime | None = None,
    delete_at: datetime | None = None,
) -> tuple[EmotionLetter, EmotionCategory] | None:
    """出品中（status == 1）の感情レターを編集・更新する。"""
    try:
        letter = db.scalar(
            select(EmotionLetter).where(
                EmotionLetter.letter_id == letter_id,
                EmotionLetter.status == 1,
            )
        )
        if letter is None:
            return None

        if letter.seller_id != current_user.user_id:
            raise PermissionError("他のユーザーの出品は編集できません")

        emotion_category = db.scalar(
            select(EmotionCategory).where(
                EmotionCategory.category_code == category_code
            )
        )
        if emotion_category is None:
            raise ValueError("指定された感情カテゴリが存在しません")

        letter.category_id = emotion_category.category_id
        letter.title = title
        letter.content = content
        letter.desired_duration = desired_duration
        letter.point = point
        if start_at is not None:
            letter.start_at = start_at.replace(tzinfo=None, microsecond=0)
        if delete_at is not None:
            letter.delete_at = delete_at.replace(tzinfo=None, microsecond=0)

        db.commit()
        db.refresh(letter)

        return letter, emotion_category

    except Exception:
        db.rollback()
        raise


def cancel_emotion_letter(
    db: Session,
    letter_id: int,
    current_user: User,
) -> EmotionLetter | None:
    """出品中（status == 1）の感情レターを取り下げる（status = 4）。"""
    try:
        letter = db.scalar(
            select(EmotionLetter).where(
                EmotionLetter.letter_id == letter_id,
                EmotionLetter.status == 1,
            )
        )
        if letter is None:
            return None

        if letter.seller_id != current_user.user_id:
            raise PermissionError("他のユーザーの出品は取り下げできません")

        letter.status = 4
        db.commit()
        db.refresh(letter)

        return letter

    except Exception:
        db.rollback()
        raise
