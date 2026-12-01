"""
通話機能 API・WebSocketルーター定義モジュール（app/calls/router.py）

【このファイルの役割】
- /api/calls 配下のREST APIとWebRTC通話シグナリング用WebSocketを受け付ける（新DB仕様：call_id / matching_id）。
"""

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.calls.models import Call
from app.calls.schemas import CallResponse, CallStartRequest
from app.calls.service import (
    CallAlreadyActiveError,
    CallAlreadyEndedError,
    CallNotAllowedError,
    end_call,
    get_call_by_id,
    list_calls_by_matching,
    start_call,
)
from app.calls.ws_manager import call_ws_manager
from app.core.auth import authenticate_jwt_token, get_current_user
from app.core.database import get_db
from app.purchases.models import Matching
from app.users.models import User

router = APIRouter(
    prefix="/api/calls",
    tags=["Calls"],
)

ALLOWED_SIGNAL_TYPES = (
    "call_request",
    "call_accept",
    "call_reject",
    "offer",
    "answer",
    "ice_candidate",
    "call_end",
)


def _to_call_response(call: Call, matching: Matching) -> CallResponse:
    return CallResponse(
        call_id=call.call_id,
        matching_id=matching.matching_id,
        communication_type=call.communication_type,
        started_at=call.started_at,
        ended_at=call.ended_at,
        duration=call.duration,
        is_active=(call.ended_at is None),
    )


@router.post(
    "/start",
    response_model=CallResponse,
    status_code=status.HTTP_201_CREATED,
    summary="通話開始API",
)
async def start_call_endpoint(
    request: CallStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """通話を開始し、t_call テーブルへ記録する（HTTP 201 Created）。"""
    try:
        result = start_call(
            db=db,
            matching_id=request.matching_id,
            current_user=current_user,
            communication_type=request.communication_type,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたマッチングが見つかりません",
            )

        call, matching = result
        response_data = _to_call_response(call, matching)

        await call_ws_manager.broadcast_event(
            matching_id=matching.matching_id,
            payload={
                "type": "call_started",
                "call_id": call.call_id,
                "matching_id": matching.matching_id,
                "communication_type": call.communication_type,
                "started_by": current_user.user_code,
                "started_at": call.started_at.isoformat(),
            },
        )
        return response_data

    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except (CallNotAllowedError, CallAlreadyActiveError) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post(
    "/{call_id}/end",
    response_model=CallResponse,
    status_code=status.HTTP_200_OK,
    summary="通話終了API",
)
async def end_call_endpoint(
    call_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """進行中の通話を終了し、終了時刻と通話時間（秒）を保存する（HTTP 200 OK）。"""
    try:
        result = end_call(
            db=db,
            call_id=call_id,
            current_user=current_user,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定された通話が見つかりません",
            )

        call, matching = result
        response_data = _to_call_response(call, matching)

        await call_ws_manager.broadcast_event(
            matching_id=matching.matching_id,
            payload={
                "type": "call_ended",
                "call_id": call.call_id,
                "matching_id": matching.matching_id,
                "ended_by": current_user.user_code,
                "ended_at": call.ended_at.isoformat() if call.ended_at else None,
                "duration": call.duration,
            },
        )
        return response_data

    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except CallAlreadyEndedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/matching/{matching_id}",
    response_model=list[CallResponse],
    status_code=status.HTTP_200_OK,
    summary="マッチング別通話履歴一覧取得API",
)
def get_calls_by_matching(
    matching_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """指定されたマッチングで行われた通話履歴一覧を新しい順で取得する。"""
    try:
        result = list_calls_by_matching(
            db=db,
            matching_id=matching_id,
            current_user=current_user,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたマッチングが見つかりません",
            )
        calls, matching = result
        return [_to_call_response(call, matching) for call in calls]
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get(
    "/{call_id}",
    response_model=CallResponse,
    status_code=status.HTTP_200_OK,
    summary="通話詳細取得API",
)
def get_call_detail(
    call_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """指定された通話ID（call_id）の通話詳細を取得する。"""
    try:
        result = get_call_by_id(
            db=db,
            call_id=call_id,
            current_user=current_user,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定された通話が見つかりません",
            )
        call, matching = result
        return _to_call_response(call, matching)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.websocket("/ws/{matching_id}")
async def call_signaling_websocket(
    websocket: WebSocket,
    matching_id: int,
    token: str = Query(..., description="ログイン時に発行されたJWTアクセストークン"),
    db: Session = Depends(get_db),
):
    """通話申請・応答およびWebRTCシグナリング中継用 WebSocket"""
    current_user = authenticate_jwt_token(token=token, db=db)
    if current_user is None:
        await websocket.close(code=4401, reason="認証に失敗しました")
        return

    matching = db.scalar(select(Matching).where(Matching.matching_id == matching_id))
    if matching is None:
        await websocket.close(code=4404, reason="マッチングが見つかりません")
        return

    if current_user.user_id not in (matching.seller_id, matching.buyer_id):
        await websocket.close(code=4403, reason="アクセス権限がありません")
        return

    await call_ws_manager.connect(
        matching_id=matching_id,
        websocket=websocket,
        user_code=current_user.user_code,
    )

    try:
        while True:
            data = await websocket.receive_json()
            signal_type = data.get("type")

            if signal_type not in ALLOWED_SIGNAL_TYPES:
                await websocket.send_json({
                    "type": "error",
                    "detail": "サポートされていないシグナリング種別です",
                })
                continue

            await call_ws_manager.relay_to_peer(
                matching_id=matching_id,
                sender_websocket=websocket,
                payload={
                    **data,
                    "from_user_code": current_user.user_code,
                    "matching_id": matching_id,
                },
            )
    except WebSocketDisconnect:
        call_ws_manager.disconnect(matching_id=matching_id, websocket=websocket)
