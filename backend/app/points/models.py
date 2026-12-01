"""
ポイント・決済・サブスクリプション機能 DBテーブル定義（ORMモデル）モジュール（app/points/models.py）

【このファイルの役割】
- 新DB仕様（SQLダンプ完全準拠）に合わせ、以下3テーブルを定義する：
  1. t_subscription  （サブスクリプション契約：subscription_code 維持）
  2. t_payment       （決済トランザクション：payment_code 削除）
  3. t_point_history （ポイント増減履歴：point_history_code 削除）
"""

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    text,
)

from app.users.models import Base


class Subscription(Base):
    """サブスクリプションテーブル（t_subscription）"""

    __tablename__ = "t_subscription"

    subscription_id = Column(Integer, primary_key=True, autoincrement=True)
    subscription_code = Column(String(11), nullable=False, unique=True)
    user_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
    plan_name = Column(String(50), nullable=False)
    price = Column(Integer, nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=True)
    status = Column(
        Integer,
        nullable=False,
        server_default=text("1"),
    )
    created_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        server_onupdate=text("CURRENT_TIMESTAMP"),
    )


class Payment(Base):
    """
    決済テーブル（t_payment）
    payment_type: 1=レター購入 / 2=サブスク / 3=ポイントチャージ
    payment_status: 1=未決済 / 2=決済完了
    """

    __tablename__ = "t_payment"
    __table_args__ = (
        CheckConstraint(
            "(payment_type = 1 AND purchase_id IS NOT NULL AND subscription_id IS NULL) OR "
            "(payment_type = 2 AND purchase_id IS NULL AND subscription_id IS NOT NULL) OR "
            "(payment_type = 3 AND purchase_id IS NULL AND subscription_id IS NULL)",
            name="t_payment_chk_1",
        ),
    )

    payment_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
    payment_type = Column(Integer, nullable=False)
    purchase_id = Column(
        Integer,
        ForeignKey("t_letter_purchase.purchase_id"),
        nullable=True,
    )
    subscription_id = Column(
        Integer,
        ForeignKey("t_subscription.subscription_id"),
        nullable=True,
    )
    payment_method = Column(Integer, nullable=False)
    amount = Column(Integer, nullable=False)
    payment_status = Column(
        Integer,
        nullable=False,
        server_default=text("1"),
    )
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class PointHistory(Base):
    """
    ポイント履歴テーブル（t_point_history）
    point_type（新ダンプ準拠）:
    - 1: レター購入消費（減算）
    - 2: レター売上獲得（加算）
    - 3: チップ送付消費（減算）
    - 4: チップ受取獲得（加算）
    - 5: ポイントチャージ（加算）
    - 6: サブスクリプション付与（加算）
    - 7: AI分析追加利用（減算）
    """

    __tablename__ = "t_point_history"

    point_history_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
    point = Column(Integer, nullable=False)
    point_type = Column(Integer, nullable=False)
    related_purchase_id = Column(
        Integer,
        ForeignKey("t_letter_purchase.purchase_id"),
        nullable=True,
    )
    related_matching_id = Column(
        Integer,
        ForeignKey("t_matching.matching_id"),
        nullable=True,
    )
    related_payment_id = Column(
        Integer,
        ForeignKey("t_payment.payment_id"),
        nullable=True,
    )
    related_tip_id = Column(
        Integer,
        ForeignKey("t_tip.tip_id"),
        nullable=True,
    )
    created_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
