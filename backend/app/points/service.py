"""
ポイント・決済・サブスクリプション機能 ビジネスロジック（サービス層）モジュール（app/points/service.py）

【このファイルの役割】
- 新DB仕様（m_user.user_point 直接保持＋t_point_history 履歴記録、payment_id / point_history_id）に準拠し、
  ポイント残高取得・チャージ・サブスク契約/解約・履歴取得を担当する。
"""

from datetime import date, datetime, timezone
import secrets
import string

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.points.models import Payment, PointHistory, Subscription
from app.points.schemas import (
    POINT_CHARGE_PLANS,
    PREMIUM_SUBSCRIPTION_GRANT_POINTS,
    PREMIUM_SUBSCRIPTION_PLAN_NAME,
    PREMIUM_SUBSCRIPTION_PRICE,
)
from app.users.models import User


class InsufficientPointsError(ValueError):
    """ポイント残高が不足している場合の例外"""
    pass


class SubscriptionAlreadyActiveError(ValueError):
    """既に有効なプレミアムサブスクに加入済みの場合の例外"""
    pass


def generate_subscription_code() -> str:
    """t_subscription.subscription_code 用の11文字コード（'SUB' + 英大文字・数字8文字）を生成する。"""
    characters = string.ascii_uppercase + string.digits
    return "SUB" + "".join(secrets.choice(characters) for _ in range(8))


def get_user_point_balance(db: Session, user_id: int) -> int:
    """指定ユーザーの現在の所持ポイント残高（m_user.user_point）を返す。"""
    val = db.scalar(select(User.user_point).where(User.user_id == user_id))
    return int(val or 0)


def add_point_history_record(
    db: Session,
    user_id: int,
    point: int,
    point_type: int,
    related_purchase_id: int | None = None,
    related_matching_id: int | None = None,
    related_payment_id: int | None = None,
    related_tip_id: int | None = None,
) -> PointHistory:
    """
    トランザクション内で m_user.user_point を加減算し、同時に t_point_history へ1件追加する共通ヘルパー。
    ※コミットは呼び出し元のトランザクションで行う。
    """
    user = db.get(User, user_id)
    if user is not None:
        user.user_point = int(user.user_point or 0) + point

    record = PointHistory(
        user_id=user_id,
        point=point,
        point_type=point_type,
        related_purchase_id=related_purchase_id,
        related_matching_id=related_matching_id,
        related_payment_id=related_payment_id,
        related_tip_id=related_tip_id,
    )
    db.add(record)
    return record


def list_point_histories(db: Session, user: User) -> list[PointHistory]:
    """ログイン中ユーザーのポイント履歴一覧を新しい順で取得する。"""
    return list(
        db.scalars(
            select(PointHistory)
            .where(PointHistory.user_id == user.user_id)
            .order_by(PointHistory.point_history_id.desc())
        ).all()
    )


def charge_points(
    db: Session,
    user: User,
    points: int,
    payment_method: int = 1,
) -> tuple[Payment, PointHistory, int]:
    """
    ポイントチャージ決済（t_payment: payment_type=3, payment_status=2）と
    ポイント付与（m_user.user_point 加算 + t_point_history: point_type=5）を1トランザクションで登録する。
    """
    try:
        price_yen = POINT_CHARGE_PLANS.get(points)
        if price_yen is None:
            raise ValueError("不正なポイントプランが指定されました")

        now = datetime.now(timezone.utc).replace(tzinfo=None)

        payment = Payment(
            user_id=user.user_id,
            payment_type=3,  # 3: ポイントチャージ
            purchase_id=None,
            subscription_id=None,
            payment_method=payment_method,
            amount=price_yen,
            payment_status=2,  # 2: 決済完了（新ダンプ準拠）
            paid_at=now,
        )
        db.add(payment)
        db.flush()

        history = add_point_history_record(
            db=db,
            user_id=user.user_id,
            point=points,
            point_type=5,  # 5: ポイントチャージ
            related_payment_id=payment.payment_id,
        )

        db.commit()
        db.refresh(payment)
        db.refresh(history)

        balance_after = get_user_point_balance(db=db, user_id=user.user_id)
        return payment, history, balance_after

    except Exception:
        db.rollback()
        raise


def get_active_subscription(db: Session, user_id: int) -> Subscription | None:
    """指定ユーザーの現在有効（status == 1）なサブスクリプション契約を取得する。"""
    return db.scalar(
        select(Subscription)
        .where(
            Subscription.user_id == user_id,
            Subscription.status == 1,
        )
        .order_by(Subscription.subscription_id.desc())
    )


def create_subscription(
    db: Session,
    user: User,
    payment_method: int = 1,
) -> tuple[Subscription, Payment, PointHistory, int]:
    """プレミアムポイントサブスク（月額700円・700pt付与）を1トランザクションで契約する。"""
    try:
        existing = get_active_subscription(db=db, user_id=user.user_id)
        if existing is not None:
            raise SubscriptionAlreadyActiveError("既にプレミアムポイントサブスクに加入しています")

        sub_code = generate_subscription_code()
        if db.scalar(
            select(Subscription.subscription_id).where(
                Subscription.subscription_code == sub_code
            )
        ):
            sub_code = generate_subscription_code()

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        today = date.today()

        subscription = Subscription(
            subscription_code=sub_code,
            user_id=user.user_id,
            plan_name=PREMIUM_SUBSCRIPTION_PLAN_NAME,
            price=PREMIUM_SUBSCRIPTION_PRICE,
            start_date=today,
            end_date=None,
            status=1,
        )
        db.add(subscription)
        db.flush()

        payment = Payment(
            user_id=user.user_id,
            payment_type=2,  # 2: サブスク決済
            purchase_id=None,
            subscription_id=subscription.subscription_id,
            payment_method=payment_method,
            amount=PREMIUM_SUBSCRIPTION_PRICE,
            payment_status=2,  # 2: 決済完了
            paid_at=now,
        )
        db.add(payment)
        db.flush()

        history = add_point_history_record(
            db=db,
            user_id=user.user_id,
            point=PREMIUM_SUBSCRIPTION_GRANT_POINTS,
            point_type=6,  # 6: プレミアムサブスク付与
            related_payment_id=payment.payment_id,
        )

        db.commit()
        db.refresh(subscription)
        db.refresh(payment)
        db.refresh(history)

        balance_after = get_user_point_balance(db=db, user_id=user.user_id)
        return subscription, payment, history, balance_after

    except Exception:
        db.rollback()
        raise


def cancel_subscription(
    db: Session,
    user: User,
) -> Subscription | None:
    """有効なサブスク契約を解約（status = 2, end_date = 本日）にする。"""
    try:
        sub = get_active_subscription(db=db, user_id=user.user_id)
        if sub is None:
            return None

        sub.status = 2
        sub.end_date = date.today()

        db.commit()
        db.refresh(sub)
        return sub

    except Exception:
        db.rollback()
        raise
