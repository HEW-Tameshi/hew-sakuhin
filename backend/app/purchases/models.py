"""
購入・取引（マッチング）機能 DBテーブル定義（ORMモデル）モジュール（app/purchases/models.py）

【このファイルの役割】
- 新DB仕様（SQLダンプ完全準拠）に合わせ、以下2テーブルを定義する（*_code 列なし）：
  1. t_letter_purchase （感情レター購入履歴）
  2. t_matching        （取引・マッチング）
"""

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    text,
)

from app.users.models import Base


class LetterPurchase(Base):
    """感情レター購入履歴テーブル（t_letter_purchase）"""

    __tablename__ = "t_letter_purchase"

    purchase_id = Column(Integer, primary_key=True, autoincrement=True)
    letter_id = Column(
        Integer,
        ForeignKey("t_emotion_letter.letter_id"),
        nullable=False,
        unique=True,
    )
    buyer_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
    purchase_point = Column(Integer, nullable=False)
    purchased_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class Matching(Base):
    """
    取引（マッチング）テーブル（t_matching）
    status: 1=成立 / 2=対話準備中 / 3=対話中 / 4=取引完了 / 5=キャンセル
    """

    __tablename__ = "t_matching"

    matching_id = Column(Integer, primary_key=True, autoincrement=True)
    purchase_id = Column(
        Integer,
        ForeignKey("t_letter_purchase.purchase_id"),
        nullable=False,
    )
    seller_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
    buyer_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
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
    completed_at = Column(DateTime, nullable=True)
