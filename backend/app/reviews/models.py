"""
レビュー＆チップ機能 DBテーブル定義（ORMモデル）モジュール（app/reviews/models.py）

【このファイルの役割】
- 新DB仕様（SQLダンプ完全準拠）に合わせ、レビュー（t_review）と投げ銭（t_tip）を定義する（*_code なし）。
"""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    text,
)

from app.users.models import Base


class Review(Base):
    """レビューテーブル（t_review）"""

    __tablename__ = "t_review"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="t_review_chk_1"),
    )

    review_id = Column(Integer, primary_key=True, autoincrement=True)
    matching_id = Column(
        Integer,
        ForeignKey("t_matching.matching_id"),
        nullable=False,
    )
    reviewer_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
    reviewee_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
    rating = Column(Integer, nullable=False)
    comment = Column(Text, nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class Tip(Base):
    """投げ銭・チップテーブル（t_tip）"""

    __tablename__ = "t_tip"

    tip_id = Column(Integer, primary_key=True, autoincrement=True)
    sender_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
    receiver_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
    amount = Column(Integer, nullable=False)
    message = Column(Text, nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
