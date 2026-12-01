"""
通話機能 ビジネスロジック（サービス層）モジュール（app/calls/service.py）

【このファイルの役割】
- 新DB仕様（call_id / matching_id 整数ID）に準拠し、通話の開始・終了・履歴取得を担当する。
"""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.calls.models import Call
from app.purchases.models import Matching
from app.users.models import User


class CallNotAllowedError(ValueError):
    pass


class CallAlreadyActiveError(ValueError):
    pass


class CallAlreadyEndedError(ValueError):
    pass


def start_call(
    db: Session,
    matching_id: int,
    current_user: User,
    communication_type: int = 1,
) -> tuple[Call, Matching] | None:
    """通話を開始し、t_call テーブルへ記録する。"""
    try:
        matching = db.scalar(
            select(Matching).where(Matching.matching_id == matching_id)
        )
        if matching is None:
            return None

        if current_user.user_id not in (matching.seller_id, matching.buyer_id):
            raise PermissionError("この取引の当事者ではないため通話を開始できません")

        if matching.status not in (1, 2, 3):
            raise CallNotAllowedError("完了またはキャンセルされた取引では通話を開始できません")

        active_call = db.scalar(
            select(Call).where(
                Call.matching_id == matching.matching_id,
                Call.ended_at.is_(None),
            )
        )
        if active_call is not None:
            raise CallAlreadyActiveError("この取引では既に通話が進行中です")

        now = datetime.now(timezone.utc).replace(tzinfo=None)

        call = Call(
            matching_id=matching.matching_id,
            communication_type=communication_type,
            started_at=now,
            ended_at=None,
            duration=None,
        )
        db.add(call)

        if matching.status in (1, 2):
            matching.status = 3

        db.commit()
        db.refresh(call)
        db.refresh(matching)

        return call, matching

    except Exception:
        db.rollback()
        raise


def end_call(
    db: Session,
    call_id: int,
    current_user: User,
) -> tuple[Call, Matching] | None:
    """進行中の通話を終了し、終了日時と通話時間（秒）を保存する。"""
    try:
        row = db.execute(
            select(Call, Matching)
            .join(Matching, Call.matching_id == Matching.matching_id)
            .where(Call.call_id == call_id)
        ).first()
        if row is None:
            return None

        call, matching = row
        if current_user.user_id not in (matching.seller_id, matching.buyer_id):
            raise PermissionError("この通話の当事者ではないため操作できません")

        if call.ended_at is not None:
            raise CallAlreadyEndedError("この通話は既に終了しています")

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        elapsed_seconds = max(0, int((now - call.started_at).total_seconds()))

        call.ended_at = now
        call.duration = elapsed_seconds

        db.commit()
        db.refresh(call)

        return call, matching

    except Exception:
        db.rollback()
        raise


def list_calls_by_matching(
    db: Session,
    matching_id: int,
    current_user: User,
) -> tuple[list[Call], Matching] | None:
    """指定されたマッチングの通話履歴一覧を新しい順で取得する。"""
    matching = db.scalar(
        select(Matching).where(Matching.matching_id == matching_id)
    )
    if matching is None:
        return None

    if current_user.user_id not in (matching.seller_id, matching.buyer_id):
        raise PermissionError("この取引の当事者ではないため通話履歴を閲覧できません")

    calls = list(
        db.scalars(
            select(Call)
            .where(Call.matching_id == matching.matching_id)
            .order_by(Call.call_id.desc())
        ).all()
    )
    return calls, matching


def get_call_by_id(
    db: Session,
    call_id: int,
    current_user: User,
) -> tuple[Call, Matching] | None:
    """指定された call_id の通話詳細を1件取得する。"""
    row = db.execute(
        select(Call, Matching)
        .join(Matching, Call.matching_id == Matching.matching_id)
        .where(Call.call_id == call_id)
    ).first()
    if row is None:
        return None

    call, matching = row
    if current_user.user_id not in (matching.seller_id, matching.buyer_id):
        raise PermissionError("この通話の当事者ではないため閲覧できません")

    return call, matching
