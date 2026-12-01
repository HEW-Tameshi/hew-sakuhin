"""
ペナルティ・通報・品性値・運営手動BAN機能 APIルーター定義モジュール（app/penalties/router.py）

【このファイルの役割】
- /api/penalties 配下のエンドポイントを受け付ける：
  1. POST /api/penalties/reports                : ユーザー通報（t_penalty追記・品性値減少・段階的制限・0以下で運営通知）
  2. GET  /api/penalties/me                     : ログイン中ユーザーの現在品性値・制限状況・ペナルティ履歴取得
  3. GET  /api/penalties/users/{user_code}/trust: 指定ユーザーの公開品性値・BAN有無取得
  4. GET  /api/penalties/admin/ban-candidates   : 【運営専用】BAN審査待ちユーザー一覧取得（X-Admin-Key認証）
  5. POST /api/penalties/admin/ban/{user_code}  : 【運営専用】手動BAN実行（X-Admin-Key認証）
  6. POST /api/penalties/admin/unban/{user_code}: 【運営専用】手動BAN解除（X-Admin-Key認証）
"""

import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.penalties.schemas import (
    AdminBanCandidateResponse,
    AdminBanRequest,
    AdminBanResponse,
    MyTrustStatusResponse,
    PublicTrustStatusResponse,
    ReportCreateRequest,
    ReportResultResponse,
)
from app.penalties.service import (
    DuplicateReportError,
    SelfReportError,
    TargetAlreadyBannedError,
    TargetNotBannedError,
    ban_user_manually,
    get_my_trust_and_penalty_status,
    get_public_user_trust_status,
    list_ban_review_candidates,
    submit_user_report,
    unban_user_manually,
)
from app.users.models import User

router = APIRouter(
    prefix="/api/penalties",
    tags=["Reports & Penalties"],
)


def verify_admin_api_key(
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> None:
    """運営専用エンドポイントの X-Admin-Key ヘッダーを検証する。"""
    if not settings.admin_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="運営APIキー（ADMIN_API_KEY）が設定されていません。.envファイルを確認してください。",
        )
    if not x_admin_key or not secrets.compare_digest(x_admin_key, settings.admin_api_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="運営権限（有効な X-Admin-Key ヘッダー）が必要です",
        )


@router.post(
    "/reports",
    response_model=ReportResultResponse,
    status_code=status.HTTP_201_CREATED,
    summary="ユーザー通報API（品性値減少・段階的制限・運営BAN審査通知）",
)
def report_user(
    request: ReportCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    悪質ユーザーを通報し、t_penalty へ通報結果を記録して対象ユーザーの品性値を減少させる。
    - 品性値 <= 70：AI分析利用制限（7日間）を自動適用
    - 品性値 <= 40：主要機能利用制限（14日間）を自動適用
    - 品性値 <=  0：自動BANは行わず、運営へBAN審査通知を送信（運営確認後に手動BAN）
    """
    try:
        result = submit_user_report(
            db=db,
            reporter=current_user,
            target_user_code=request.target_user_code,
            category=request.category,
            reason=request.reason,
            matching_id=request.matching_id,
            letter_id=request.letter_id,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="通報対象のユーザーが見つかりません",
            )
        return ReportResultResponse(**result)

    except SelfReportError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (DuplicateReportError, TargetAlreadyBannedError) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/me",
    response_model=MyTrustStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="自分の品性値・ペナルティ・利用制限確認API",
)
def get_my_trust_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """ログイン中ユーザーの現在品性値（0〜100）、利用制限の有無、ペナルティ履歴を返す。"""
    status_data = get_my_trust_and_penalty_status(db=db, user=current_user)
    return MyTrustStatusResponse(**status_data)


@router.get(
    "/users/{user_code}/trust",
    response_model=PublicTrustStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="指定ユーザーの公開品性値確認API",
)
def get_user_trust_status(
    user_code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """指定ユーザーの公開品性値・レベル・BAN有無を返す（通報理由の詳細は非公開）。"""
    status_data = get_public_user_trust_status(db=db, target_user_code=user_code)
    if status_data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定されたユーザーが見つかりません",
        )
    return PublicTrustStatusResponse(**status_data)


@router.get(
    "/admin/ban-candidates",
    response_model=list[AdminBanCandidateResponse],
    status_code=status.HTTP_200_OK,
    summary="【運営専用】BAN審査待ちユーザー一覧取得API",
    dependencies=[Depends(verify_admin_api_key)],
)
def get_admin_ban_candidates(
    db: Session = Depends(get_db),
):
    """品性値が0以下になり運営へのBAN審査通知が送信された未BANユーザー一覧を返す。"""
    candidates = list_ban_review_candidates(db=db)
    return [AdminBanCandidateResponse(**c) for c in candidates]


@router.post(
    "/admin/ban/{user_code}",
    response_model=AdminBanResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営専用】手動BAN実行API",
    dependencies=[Depends(verify_admin_api_key)],
)
def admin_ban_user(
    user_code: str,
    request: AdminBanRequest,
    db: Session = Depends(get_db),
):
    """運営が審査後に指定ユーザーを手動でBAN（永久利用停止）する。"""
    try:
        result = ban_user_manually(
            db=db,
            target_user_code=user_code,
            reason=request.reason,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたユーザーが見つかりません",
            )
        return AdminBanResponse(**result)
    except TargetAlreadyBannedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post(
    "/admin/unban/{user_code}",
    response_model=AdminBanResponse,
    status_code=status.HTTP_200_OK,
    summary="【運営専用】手動BAN解除API",
    dependencies=[Depends(verify_admin_api_key)],
)
def admin_unban_user(
    user_code: str,
    db: Session = Depends(get_db),
):
    """運営が指定ユーザーのBAN（永久利用停止）を手動で解除する。"""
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
