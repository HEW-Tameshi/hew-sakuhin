"""
購入・取引（マッチング）機能 ビジネスロジック（サービス層）モジュール（app/purchases/service.py）

【このファイルの役割】
- 新DB仕様（letter_id / purchase_id / matching_id 整数ID、m_user.user_point 直接更新、
  t_point_history point_type=1/2）に準拠した購入・マッチング管理を担当する。
"""

from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, aliased

from app.core.account_status import is_user_active
from app.notifications.service import add_notification_record
from app.points.service import (
    InsufficientPointsError,
    add_point_history_record,
    get_user_point_balance,
)
from app.post.models import EmotionCategory, EmotionLetter
from app.purchases.models import LetterPurchase, Matching
from app.ranks.service import sync_user_rank_in_tx
from app.users.models import Profile, User


class SelfPurchaseError(ValueError):
    """自分の出品を自分で購入しようとした場合の例外"""
    pass


class LetterNotAvailableError(ValueError):
    """既に取り下げ済み・または購入済みの出品を購入しようとした場合の例外"""
    pass


class MatchingStateError(ValueError):
    """既に完了またはキャンセル済みのマッチング状態を変更しようとした場合の例外"""
    pass


def purchase_emotion_letter(
    db: Session,
    buyer: User,
    letter_id: int,
) -> tuple[LetterPurchase, Matching, EmotionLetter, User] | None:
    """
    感情レターを購入し、購入履歴（t_letter_purchase）・取引マッチング（t_matching）・
    ポイント増減（m_user.user_point + t_point_history）・通知・ランク同期を1トランザクションで実行する。
    """
    try:
        row = db.execute(
            select(EmotionLetter, User)
            .join(User, EmotionLetter.seller_id == User.user_id)
            .where(EmotionLetter.letter_id == letter_id)
        ).first()

        if row is None:
            return None

        letter, seller = row

        if (not is_user_active(db=db, user=seller)) or letter.status != 1:
            raise LetterNotAvailableError("この出品は現在購入できません")

        if letter.seller_id == buyer.user_id:
            raise SelfPurchaseError("自分の出品を購入することはできません")

        buyer_balance = get_user_point_balance(db=db, user_id=buyer.user_id)
        if buyer_balance < letter.point:
            raise InsufficientPointsError("ポイント残高が不足しています")

        letter.status = 2

        purchase = LetterPurchase(
            letter_id=letter.letter_id,
            buyer_id=buyer.user_id,
            purchase_point=letter.point,
        )
        db.add(purchase)
        db.flush()

        matching = Matching(
            purchase_id=purchase.purchase_id,
            seller_id=seller.user_id,
            buyer_id=buyer.user_id,
            status=1,
        )
        db.add(matching)
        db.flush()

        # ポイント履歴＆m_user.user_point更新（新ダンプ準拠：1=購入消費 / 2=売上獲得）
        add_point_history_record(
            db=db,
            user_id=buyer.user_id,
            point=-letter.point,
            point_type=1,
            related_purchase_id=purchase.purchase_id,
            related_matching_id=matching.matching_id,
        )
        add_point_history_record(
            db=db,
            user_id=seller.user_id,
            point=letter.point,
            point_type=2,
            related_purchase_id=purchase.purchase_id,
            related_matching_id=matching.matching_id,
        )

        add_notification_record(
            db=db,
            user_id=seller.user_id,
            notification_type=1,
            title="出品した手紙が購入されました",
            message=f"「{letter.title}」が購入され、マッチングが成立しました（+{letter.point}pt）。",
        )
        db.flush()
        sync_user_rank_in_tx(db=db, user_id=seller.user_id)

        db.commit()

        db.refresh(purchase)
        db.refresh(matching)
        db.refresh(letter)

        return purchase, matching, letter, seller

    except Exception:
        db.rollback()
        raise


def list_user_purchases(
    db: Session,
    buyer: User,
) -> list[tuple[LetterPurchase, Matching, EmotionLetter, User, Profile, EmotionCategory]]:
    """ログイン中購入者の購入履歴一覧を新しい順で取得する。"""
    stmt = (
        select(
            LetterPurchase,
            Matching,
            EmotionLetter,
            User,
            Profile,
            EmotionCategory,
        )
        .join(Matching, Matching.purchase_id == LetterPurchase.purchase_id)
        .join(EmotionLetter, EmotionLetter.letter_id == LetterPurchase.letter_id)
        .join(User, EmotionLetter.seller_id == User.user_id)
        .join(Profile, User.user_id == Profile.user_id)
        .join(
            EmotionCategory,
            EmotionLetter.category_id == EmotionCategory.category_id,
        )
        .where(LetterPurchase.buyer_id == buyer.user_id)
        .order_by(LetterPurchase.purchase_id.desc())
    )
    return [tuple(r) for r in db.execute(stmt).all()]


def get_purchase_by_id(
    db: Session,
    purchase_id: int,
    current_user: User,
) -> tuple[LetterPurchase, Matching, EmotionLetter, User, Profile, EmotionCategory] | None:
    """指定された購入ID（purchase_id）の購入詳細を1件取得する。"""
    stmt = (
        select(
            LetterPurchase,
            Matching,
            EmotionLetter,
            User,
            Profile,
            EmotionCategory,
        )
        .join(Matching, Matching.purchase_id == LetterPurchase.purchase_id)
        .join(EmotionLetter, EmotionLetter.letter_id == LetterPurchase.letter_id)
        .join(User, EmotionLetter.seller_id == User.user_id)
        .join(Profile, User.user_id == Profile.user_id)
        .join(
            EmotionCategory,
            EmotionLetter.category_id == EmotionCategory.category_id,
        )
        .where(LetterPurchase.purchase_id == purchase_id)
    )

    row = db.execute(stmt).first()
    if row is None:
        return None

    purchase, matching, letter, seller, seller_profile, category = row
    if current_user.user_id not in (purchase.buyer_id, seller.user_id):
        raise PermissionError("他のユーザーの購入履歴は閲覧できません")

    return purchase, matching, letter, seller, seller_profile, category


def list_user_matchings(
    db: Session,
    current_user: User,
    role: str | None = None,
    status_filter: str | None = None,
) -> list[tuple[Matching, LetterPurchase, EmotionLetter, User, Profile, User, Profile, EmotionCategory]]:
    """ログイン中ユーザーが関わるマッチング一覧を新しい順で取得する。"""
    SellerUser = aliased(User)
    SellerProfile = aliased(Profile)
    BuyerUser = aliased(User)
    BuyerProfile = aliased(Profile)

    stmt = (
        select(
            Matching,
            LetterPurchase,
            EmotionLetter,
            SellerUser,
            SellerProfile,
            BuyerUser,
            BuyerProfile,
            EmotionCategory,
        )
        .join(LetterPurchase, Matching.purchase_id == LetterPurchase.purchase_id)
        .join(EmotionLetter, LetterPurchase.letter_id == EmotionLetter.letter_id)
        .join(SellerUser, Matching.seller_id == SellerUser.user_id)
        .join(SellerProfile, SellerUser.user_id == SellerProfile.user_id)
        .join(BuyerUser, Matching.buyer_id == BuyerUser.user_id)
        .join(BuyerProfile, BuyerUser.user_id == BuyerProfile.user_id)
        .join(
            EmotionCategory,
            EmotionLetter.category_id == EmotionCategory.category_id,
        )
    )

    if role == "seller":
        stmt = stmt.where(Matching.seller_id == current_user.user_id)
    elif role == "buyer":
        stmt = stmt.where(Matching.buyer_id == current_user.user_id)
    else:
        stmt = stmt.where(
            or_(
                Matching.seller_id == current_user.user_id,
                Matching.buyer_id == current_user.user_id,
            )
        )

    if status_filter == "active":
        stmt = stmt.where(Matching.status.in_([1, 2, 3]))
    elif status_filter == "completed":
        stmt = stmt.where(Matching.status == 4)
    elif status_filter == "canceled":
        stmt = stmt.where(Matching.status == 5)

    stmt = stmt.order_by(Matching.matching_id.desc())
    return [tuple(r) for r in db.execute(stmt).all()]


def get_matching_by_id(
    db: Session,
    matching_id: int,
    current_user: User,
) -> tuple[Matching, LetterPurchase, EmotionLetter, User, Profile, User, Profile, EmotionCategory] | None:
    """指定されたマッチングID（matching_id）の詳細を1件取得する。"""
    SellerUser = aliased(User)
    SellerProfile = aliased(Profile)
    BuyerUser = aliased(User)
    BuyerProfile = aliased(Profile)

    stmt = (
        select(
            Matching,
            LetterPurchase,
            EmotionLetter,
            SellerUser,
            SellerProfile,
            BuyerUser,
            BuyerProfile,
            EmotionCategory,
        )
        .join(LetterPurchase, Matching.purchase_id == LetterPurchase.purchase_id)
        .join(EmotionLetter, LetterPurchase.letter_id == EmotionLetter.letter_id)
        .join(SellerUser, Matching.seller_id == SellerUser.user_id)
        .join(SellerProfile, SellerUser.user_id == SellerProfile.user_id)
        .join(BuyerUser, Matching.buyer_id == BuyerUser.user_id)
        .join(BuyerProfile, BuyerUser.user_id == BuyerProfile.user_id)
        .join(
            EmotionCategory,
            EmotionLetter.category_id == EmotionCategory.category_id,
        )
        .where(Matching.matching_id == matching_id)
    )

    row = db.execute(stmt).first()
    if row is None:
        return None

    matching, purchase, letter, seller, seller_profile, buyer, buyer_profile, category = row
    if current_user.user_id not in (matching.seller_id, matching.buyer_id):
        raise PermissionError("このマッチングの当事者ではないため閲覧できません")

    return matching, purchase, letter, seller, seller_profile, buyer, buyer_profile, category


def update_matching_status(
    db: Session,
    matching_id: int,
    current_user: User,
    new_status: int,
) -> tuple[Matching, LetterPurchase, EmotionLetter, User, Profile, User, Profile, EmotionCategory] | None:
    """進行中のマッチング（status 1〜3）の状態を更新する。"""
    try:
        result = get_matching_by_id(
            db=db,
            matching_id=matching_id,
            current_user=current_user,
        )
        if result is None:
            return None

        matching, purchase, letter, seller, seller_profile, buyer, buyer_profile, category = result

        if matching.status in (4, 5):
            raise MatchingStateError("既に完了またはキャンセルされた取引の状態は変更できません")

        now = datetime.now(timezone.utc).replace(tzinfo=None)

        if new_status == 4:
            matching.status = 4
            matching.completed_at = now
            letter.status = 3
        elif new_status == 5:
            matching.status = 5
            letter.status = 4
        else:
            matching.status = new_status

        db.commit()
        db.refresh(matching)
        db.refresh(letter)

        return matching, purchase, letter, seller, seller_profile, buyer, buyer_profile, category

    except Exception:
        db.rollback()
        raise
