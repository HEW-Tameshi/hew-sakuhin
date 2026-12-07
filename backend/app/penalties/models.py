"""
ペナルティ（通報・利用制限・BAN）機能 DBテーブル定義（ORMモデル）モジュール（app/penalties/models.py）

【このファイルの役割】
- SQLAlchemy を用いて、ペナルティテーブル（t_penalty）をPythonクラスとして定義する。
  DB定義書（DB作成SQL.txt）の t_penalty DDL と完全一致する構成。

【penalty_type の値】
- 1: 通報記録・警告（通報結果の記録、品性値の減点対象）
- 2: AI分析利用制限（品性値 <= 70 で自動発動、期間中はAI分析APIを403ブロック）
- 3: 主要機能利用制限（品性値 <= 40 で自動発動、出品・購入・チャット送信・AI分析を403ブロック）
- 4: アカウントBAN（運営が手動BAN APIで実行、永久利用停止）
- 5: 運営BAN審査待ち（品性値 <= 0 で自動記録、運営へのBAN審査通知済み状態）

【status の値】
- 1: 有効（適用中）
- 2: 解除済み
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


class Penalty(Base):
    """ペナルティテーブル（t_penalty）"""

    __tablename__ = "t_penalty"

    # 主キー（自動採番）
    penalty_id = Column(Integer, primary_key=True, autoincrement=True)

    # ペナルティコード（PN + 英大文字・数字8文字 = 10文字、ユニーク）
    penalty_code = Column(String(10), nullable=False, unique=True)

    # 対象会員ID（m_user.user_id への外部キー）
    user_id = Column(
        Integer,
        ForeignKey("m_user.user_id"),
        nullable=False,
    )

    # ペナルティ種別（1: 通報・警告 / 2: AI利用制限 / 3: 主要機能制限 / 4: アカウントBAN）
    penalty_type = Column(Integer, nullable=False)

    # ペナルティ理由（通報時はカテゴリ・減点・通報者メタ情報＋理由本文を格納）
    reason = Column(Text, nullable=False)

    # 適用ステータス（1: 有効 / 2: 解除済み、初期値 1）
    status = Column(
        Integer,
        nullable=False,
        server_default=text("1"),
    )

    # 適用開始日時
    start_at = Column(DateTime, nullable=False)

    # 適用終了日時（NULLの場合は無期限）
    end_at = Column(DateTime, nullable=True)

    # レコード作成日時
    created_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
