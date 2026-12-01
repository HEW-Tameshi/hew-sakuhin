"""
出品機能 DBテーブル定義（ORMモデル）モジュール（app/post/models.py）

【このファイルの役割】
- 新DB仕様（SQLダンプ完全準拠）に合わせ、以下2つのDBテーブルを定義する：
  1. m_emotion_category （感情カテゴリマスタ：喜・怒・哀・楽）
  2. t_emotion_letter   （感情レター：letter_code 削除、start_at / delete_at 追加）
"""

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    text,
)

from app.users.models import Base


class EmotionCategory(Base):
    """感情カテゴリテーブル（m_emotion_category）"""

    __tablename__ = "m_emotion_category"

    category_id = Column(Integer, primary_key=True, autoincrement=True)
    category_code = Column(String(5), nullable=False, unique=True)
    category_name = Column(String(10), nullable=False, unique=True)
    created_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class EmotionLetter(Base):
    """感情レターテーブル（t_emotion_letter）"""

    __tablename__ = "t_emotion_letter"

    letter_id = Column(Integer, primary_key=True, autoincrement=True)
    seller_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )
    category_id = Column(
        Integer,
        ForeignKey("m_emotion_category.category_id"),
        nullable=False,
    )
    title = Column(String(100), nullable=False)
    content = Column(Text, nullable=False)
    desired_duration = Column(Integer, nullable=False)
    start_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    point = Column(Integer, nullable=False)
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
    delete_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
