"""
アカウント状態判定ヘルパーモジュール（app/core/account_status.py）

【このファイルの役割】
- 新DB仕様（m_user に account_status / deleted_at 列なし）に完全準拠しつつ、
  「有効」「退会済み」「BAN済み」を統一的に判定するヘルパー関数を提供する。
  - 退会済み判定: m_user.email が "@deleted.invalid" で終わる（論理削除・匿名化済み）
  - BAN済み判定 : t_penalty に有効な BAN レコード（penalty_type == 4, status == 1, 期間内）が存在する
"""

from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.penalties.models import Penalty
from app.users.models import User

DELETED_EMAIL_SUFFIX = "@deleted.invalid"


def is_user_deleted(user: User) -> bool:
    """対象会員が退会（匿名化済み）かどうかを返す。"""
    return bool(user.email and user.email.endswith(DELETED_EMAIL_SUFFIX))


def is_user_banned(
    db: Session,
    user_id: int,
    now: datetime | None = None,
) -> bool:
    """対象会員に現在有効なBANペナルティ（t_penalty.penalty_type == 4）が存在するかを返す。"""
    current_time = now or datetime.now(timezone.utc).replace(tzinfo=None)
    ban_id = db.scalar(
        select(Penalty.penalty_id)
        .where(
            Penalty.user_id == user_id,
            Penalty.penalty_type == 4,
            Penalty.status == 1,
            Penalty.start_at <= current_time,
            or_(Penalty.end_at.is_(None), Penalty.end_at > current_time),
        )
        .limit(1)
    )
    return ban_id is not None


def is_user_active(db: Session, user: User) -> bool:
    """対象会員が有効（未退会かつ未BAN）かどうかを返す。"""
    return (not is_user_deleted(user)) and (not is_user_banned(db, user.user_id))
