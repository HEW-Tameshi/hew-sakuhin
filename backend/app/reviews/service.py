"""
レビュー＆チップ機能 ビジネスロジック（サービス層）モジュール（app/reviews/service.py）

【このファイルの役割】
- 新DB仕様（review_id / tip_id / matching_id 整数ID、point_type=3/4、m_user.user_point 更新）に準拠し、
  レビューとチップの登録・一覧・評価集計を担当する。
"""

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.core.account_status import is_user_active
from app.notifications.service import add_notification_record
from app.points.service import (
    InsufficientPointsError,
    add_point_history_record,
    get_user_point_balance,
)
from app.purchases.models import Matching
from app.ranks.service import sync_user_rank_in_tx
from app.reviews.models import Review, Tip
from app.users.models import Profile, User


class ReviewAlreadyExistsError(ValueError):
    pass


class ReviewNotAllowedError(ValueError):
    pass


def create_review(
    db: Session,
    matching_id: int,
    reviewer: User,
    rating: int,
    comment: str | None = None,
    tip_amount: int = 0,
) -> tuple[Review, Tip | None, Matching, Profile, User, Profile] | None:
    """レビュー（t_review）および任意チップ（t_tip）を1トランザクションで登録する。"""
    try:
        matching = db.scalar(
            select(Matching).where(Matching.matching_id == matching_id)
        )
        if matching is None:
            return None

        if reviewer.user_id not in (matching.seller_id, matching.buyer_id):
            raise PermissionError("この取引の当事者ではないためレビューを投稿できません")

        if matching.status == 5:
            raise ReviewNotAllowedError("キャンセルされた取引にはレビューを投稿できません")

        existing = db.scalar(
            select(Review.review_id).where(
                Review.matching_id == matching.matching_id,
                Review.reviewer_id == reviewer.user_id,
            )
        )
        if existing is not None:
            raise ReviewAlreadyExistsError("この取引は既にレビュー済みです")

        reviewee_id = (
            matching.buyer_id
            if reviewer.user_id == matching.seller_id
            else matching.seller_id
        )
        reviewee = db.get(User, reviewee_id)
        if reviewee is None:
            raise ValueError("レビュー対象のユーザーが見つかりません")

        reviewer_profile = db.scalar(
            select(Profile).where(Profile.user_id == reviewer.user_id)
        )
        reviewee_profile = db.scalar(
            select(Profile).where(Profile.user_id == reviewee.user_id)
        )
        if reviewer_profile is None or reviewee_profile is None:
            raise ValueError("プロフィール情報が見つかりません")

        review = Review(
            matching_id=matching.matching_id,
            reviewer_id=reviewer.user_id,
            reviewee_id=reviewee.user_id,
            rating=rating,
            comment=comment,
        )
        db.add(review)

        tip = None
        if tip_amount > 0:
            sender_balance = get_user_point_balance(db=db, user_id=reviewer.user_id)
            if sender_balance < tip_amount:
                raise InsufficientPointsError("ポイント残高が不足しています")

            tip = Tip(
                sender_id=reviewer.user_id,
                receiver_id=reviewee.user_id,
                amount=tip_amount,
                message=comment,
            )
            db.add(tip)
            db.flush()

            # 新ダンプ準拠：point_type 3=チップ送付消費 / 4=チップ受取獲得
            add_point_history_record(
                db=db,
                user_id=reviewer.user_id,
                point=-tip_amount,
                point_type=3,
                related_matching_id=matching.matching_id,
                related_tip_id=tip.tip_id,
            )
            add_point_history_record(
                db=db,
                user_id=reviewee.user_id,
                point=tip_amount,
                point_type=4,
                related_matching_id=matching.matching_id,
                related_tip_id=tip.tip_id,
            )

        tip_note = f"（チップ +{tip_amount}pt 付き）" if tip_amount > 0 else ""
        add_notification_record(
            db=db,
            user_id=reviewee.user_id,
            notification_type=3,
            title="レビューが届きました",
            message=f"{reviewer_profile.nickname}さんから星{rating}の評価が届きました{tip_note}。",
        )
        if tip_amount > 0:
            db.flush()
            sync_user_rank_in_tx(db=db, user_id=reviewee.user_id)

        db.commit()
        db.refresh(review)
        if tip is not None:
            db.refresh(tip)

        return review, tip, matching, reviewer_profile, reviewee, reviewee_profile

    except Exception:
        db.rollback()
        raise


def list_reviews_by_matching(
    db: Session,
    matching_id: int,
    current_user: User,
) -> list[tuple[Review, Matching, User, Profile, User, Profile]] | None:
    """指定されたマッチングIDのレビュー一覧を取得する（当事者以外は PermissionError）。"""
    matching = db.scalar(
        select(Matching).where(Matching.matching_id == matching_id)
    )
    if matching is None:
        return None

    if current_user.user_id not in (matching.seller_id, matching.buyer_id):
        raise PermissionError("この取引の当事者ではないためレビューを閲覧できません")

    ReviewerUser = aliased(User)
    ReviewerProfile = aliased(Profile)
    RevieweeUser = aliased(User)
    RevieweeProfile = aliased(Profile)

    stmt = (
        select(
            Review,
            Matching,
            ReviewerUser,
            ReviewerProfile,
            RevieweeUser,
            RevieweeProfile,
        )
        .join(Matching, Review.matching_id == Matching.matching_id)
        .join(ReviewerUser, Review.reviewer_id == ReviewerUser.user_id)
        .join(ReviewerProfile, ReviewerUser.user_id == ReviewerProfile.user_id)
        .join(RevieweeUser, Review.reviewee_id == RevieweeUser.user_id)
        .join(RevieweeProfile, RevieweeUser.user_id == RevieweeProfile.user_id)
        .where(Review.matching_id == matching.matching_id)
        .order_by(Review.review_id.desc())
    )
    return [tuple(r) for r in db.execute(stmt).all()]


def get_user_review_summary(
    db: Session,
    user_code: str,
) -> tuple[User, Profile, list[tuple[Review, Matching, User, Profile, User, Profile]], float | None] | None:
    """指定された会員コードが受け取ったレビュー一覧と平均評価を取得する。"""
    target_user = db.scalar(select(User).where(User.user_code == user_code))
    if target_user is None or not is_user_active(db=db, user=target_user):
        return None

    target_profile = db.scalar(
        select(Profile).where(Profile.user_id == target_user.user_id)
    )
    if target_profile is None:
        return None

    ReviewerUser = aliased(User)
    ReviewerProfile = aliased(Profile)
    RevieweeUser = aliased(User)
    RevieweeProfile = aliased(Profile)

    stmt = (
        select(
            Review,
            Matching,
            ReviewerUser,
            ReviewerProfile,
            RevieweeUser,
            RevieweeProfile,
        )
        .join(Matching, Review.matching_id == Matching.matching_id)
        .join(ReviewerUser, Review.reviewer_id == ReviewerUser.user_id)
        .join(ReviewerProfile, ReviewerUser.user_id == ReviewerProfile.user_id)
        .join(RevieweeUser, Review.reviewee_id == RevieweeUser.user_id)
        .join(RevieweeProfile, RevieweeUser.user_id == RevieweeProfile.user_id)
        .where(Review.reviewee_id == target_user.user_id)
        .order_by(Review.review_id.desc())
    )

    rows = [tuple(r) for r in db.execute(stmt).all()]
    avg_rating = round(sum(r[0].rating for r in rows) / len(rows), 1) if rows else None

    return target_user, target_profile, rows, avg_rating
