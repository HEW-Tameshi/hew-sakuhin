"""
会員機能 DBテーブル定義（ORMモデル）モジュール（app/users/models.py）

【このファイルの役割】
- 新DB仕様（SQLダンプ完全準拠）に合わせ、以下3つのDBテーブルを定義する：
  1. m_member_rank （会員ランクマスタ：rank_name UNIQUE）
  2. m_user        （ユーザーマスタ：user_point を保持、account_status/deleted_at なし）
  3. m_profile     （プロフィールマスタ：profile_code なし）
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
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """全SQLAlchemyモデルが継承する基底クラス"""
    pass


class MemberRank(Base):
    """
    会員ランクテーブル（m_member_rank）
    配達ランク（会員ランク）の名称と必要ポイントを管理するマスタテーブル。
    """

    __tablename__ = "m_member_rank"

    rank_id = Column(Integer, primary_key=True, autoincrement=True)
    rank_name = Column(String(20), nullable=False, unique=True)
    required_point = Column(
        Integer,
        nullable=False,
        server_default=text("0"),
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


class User(Base):
    """
    会員情報テーブル（m_user）
    ログイン認証情報と現在の所持ポイント残高（user_point）を管理する。
    ※退会済み判定は匿名化メールアドレス（@deleted.invalid）、BAN判定は t_penalty(penalty_type=4) で行う。
    """

    __tablename__ = "m_user"

    user_id = Column(Integer, primary_key=True, autoincrement=True)
    user_code = Column(String(7), nullable=False, unique=True)
    email = Column(String(254), nullable=False, unique=True)
    password = Column(String(255), nullable=False)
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
    user_point = Column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    profile = relationship(
        "Profile",
        back_populates="user",
        uselist=False,
    )


class Profile(Base):
    """
    プロフィールテーブル（m_profile）
    画面に表示するニックネーム、アイコン画像、自己紹介文、配達ランクを管理する。
    """

    __tablename__ = "m_profile"

    profile_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
        unique=True,
    )
    nickname = Column(String(50), nullable=False)
    profile_image = Column(String(255), nullable=True)
    introduction = Column(Text, nullable=True)
    delivery_rank_id = Column(
        Integer,
        ForeignKey("m_member_rank.rank_id"),
        nullable=True,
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

    user = relationship(
        "User",
        back_populates="profile",
    )
