"""
運営管理コンソール専用 APIルーター定義モジュール（app/admin/router.py）

【このファイルの役割】
- ユーザー向け機能と完全隔離された `/api/admin` 配下のエンドポイントを提供する。
- 全エンドポイントで `X-Admin-Key` ヘッダー（settings.admin_api_key）を必須検証する。
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.admin.schemas import (
    AdminActionResponse,
    AdminAiToggleRequest,
    AdminBanCandidateDetailResponse,
    AdminDismissReviewRequest,
    AdminLetterItemResponse,
    AdminPenaltyLogItemResponse,
    AdminStopLetterRequest,
    AdminSummaryResponse,
    AdminSystemStatusResponse,
    AdminUserDetailResponse,
    AdminUserSort,
    AdminUserStatusFilter,
    AdminUserSubscriptionFilter,
    AdminUserSummaryResponse,
)
from app.admin.service import (
    dismiss_ban_review,
    get_admin_summary,
    get_admin_system_status,
    get_admin_user_detail,
    lift_penalty_manually,
    list_admin_ban_candidates,
    list_admin_letters,
    list_admin_penalties,
    list_admin_users,
    stop_letter_as_admin,
    toggle_ai_analysis_enabled,
)
from app.core.database import get_db
from app.penalties.router import verify_admin_api_key
from app.penalties.schemas import AdminBanRequest, AdminBanResponse
from app.penalties.service import (
    TargetAlreadyBannedError,
    TargetNotBannedError,
    ban_user_manually,
    unban_user_manually,
)

router = APIRouter(
    prefix="/api/admin",
    tags=["Admin Console"],
    dependencies=[Depends(verify_admin_api_key)],
)


@router.get(
    "/summary",
    response_model=AdminSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営】ダッシュボード概要・KPI取得API",
)
def read_admin_summary(db: Session = Depends(get_db)):
    return AdminSummaryResponse(**get_admin_summary(db=db))


@router.get(
    "/ban-candidates",
    response_model=list[AdminBanCandidateDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="【運営】BAN審査キュー一覧取得API",
)
def read_admin_ban_candidates(db: Session = Depends(get_db)):
    return [AdminBanCandidateDetailResponse(**c) for c in list_admin_ban_candidates(db=db)]


@router.get(
    "/users",
    response_model=list[AdminUserSummaryResponse],
    status_code=status.HTTP_200_OK,
    summary="【運営】全ユーザー検索・絞り込み一覧取得API",
)
def read_admin_users(
    q: str | None = Query(default=None, max_length=100),
    status_filter: AdminUserStatusFilter = Query(default="all", alias="status"),
    subscription: AdminUserSubscriptionFilter = Query(default="all"),
    sort: AdminUserSort = Query(default="trust_asc"),
    db: Session = Depends(get_db),
):
    rows = list_admin_users(
        db=db,
        q=q,
        status_filter=status_filter,
        subscription_filter=subscription,
        sort=sort,
    )
    return [AdminUserSummaryResponse(**u) for u in rows]


@router.get(
    "/users/{user_code}",
    response_model=AdminUserDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営】ユーザー詳細取得API",
)
def read_admin_user_detail(user_code: str, db: Session = Depends(get_db)):
    detail = get_admin_user_detail(db=db, target_user_code=user_code)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定されたユーザーが見つかりません",
        )
    return AdminUserDetailResponse(**detail)


@router.post(
    "/users/{user_code}/ban",
    response_model=AdminBanResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営】手動BAN実行API",
)
def admin_ban(
    user_code: str,
    request: AdminBanRequest,
    db: Session = Depends(get_db),
):
    try:
        result = ban_user_manually(db=db, target_user_code=user_code, reason=request.reason)
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたユーザーが見つかりません",
            )
        return AdminBanResponse(**result)
    except TargetAlreadyBannedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post(
    "/users/{user_code}/unban",
    response_model=AdminBanResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営】手動BAN解除API",
)
def admin_unban(user_code: str, db: Session = Depends(get_db)):
    try:
        result = unban_user_manually(db=db, target_user_code=user_code)
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたユーザーが見つかりません",
            )
        return AdminBanResponse(**result)
    except TargetNotBannedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post(
    "/users/{user_code}/dismiss-ban-review",
    response_model=AdminActionResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営】BAN審査の見送り（解除）API",
)
def admin_dismiss_ban_review(
    user_code: str,
    request: AdminDismissReviewRequest,
    db: Session = Depends(get_db),
):
    try:
        result = dismiss_ban_review(
            db=db,
            target_user_code=user_code,
            note=request.note,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたユーザーが見つかりません",
            )
        return AdminActionResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/penalties",
    response_model=list[AdminPenaltyLogItemResponse],
    status_code=status.HTTP_200_OK,
    summary="【運営】通報・ペナルティ横断ログ一覧API",
)
def read_admin_penalties(
    q: str | None = Query(default=None, max_length=100),
    penalty_type: int | None = Query(default=None, ge=1, le=5),
    status_value: int | None = Query(default=None, alias="status", ge=1, le=2),
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
):
    rows = list_admin_penalties(
        db=db,
        q=q,
        penalty_type=penalty_type,
        status_value=status_value,
        limit=limit,
    )
    return [AdminPenaltyLogItemResponse(**r) for r in rows]


@router.post(
    "/penalties/{penalty_code}/lift",
    response_model=AdminActionResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営】個別ペナルティ手動解除API",
)
def admin_lift_penalty(penalty_code: str, db: Session = Depends(get_db)):
    try:
        result = lift_penalty_manually(db=db, penalty_code=penalty_code)
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたペナルティが見つかりません",
            )
        return AdminActionResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/letters",
    response_model=list[AdminLetterItemResponse],
    status_code=status.HTTP_200_OK,
    summary="【運営】出品監視一覧API",
)
def read_admin_letters(
    q: str | None = Query(default=None, max_length=100),
    letter_status: int | None = Query(default=None, alias="status", ge=1, le=4),
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
):
    rows = list_admin_letters(
        db=db,
        q=q,
        letter_status=letter_status,
        limit=limit,
    )
    return [AdminLetterItemResponse(**r) for r in rows]


@router.post(
    "/letters/{letter_id}/stop",
    response_model=AdminActionResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営】出品の強制停止API",
)
def admin_stop_letter(
    letter_id: int,
    request: AdminStopLetterRequest,
    db: Session = Depends(get_db),
):
    try:
        result = stop_letter_as_admin(
            db=db,
            letter_id=letter_id,
            reason=request.reason,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定された出品が見つかりません",
            )
        return AdminActionResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/system",
    response_model=AdminSystemStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営】システム・AI稼働状態取得API",
)
def read_admin_system():
    return AdminSystemStatusResponse(**get_admin_system_status())


@router.patch(
    "/system/ai",
    response_model=AdminSystemStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営】AI分析緊急停止スイッチ切替API",
)
def update_admin_ai_toggle(request: AdminAiToggleRequest):
    return AdminSystemStatusResponse(
        **toggle_ai_analysis_enabled(enabled=request.ai_analysis_enabled)
    )
