"""
通話機能 DBテーブル定義（ORMモデル）モジュール（app/calls/models.py）

【このファイルの役割】
- 新DB仕様（SQLダンプ完全準拠）に合わせ、通話履歴テーブル（t_call：call_code なし）を定義する。
"""

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
)

from app.users.models import Base


class Call(Base):
    """
    通話履歴テーブル（t_call）
    communication_type: 1=音声通話 / 2=ビデオ通話
    """

    __tablename__ = "t_call"

    call_id = Column(Integer, primary_key=True, autoincrement=True)
    matching_id = Column(
        Integer,
        ForeignKey("t_matching.matching_id"),
        nullable=False,
    )
    communication_type = Column(Integer, nullable=False)
    started_at = Column(DateTime, nullable=False)
    ended_at = Column(DateTime, nullable=True)
    duration = Column(Integer, nullable=True)
