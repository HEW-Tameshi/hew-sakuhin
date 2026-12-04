"""
会員機能 APIルーター定義モジュール（app/users/router.py）

【このファイルの役割】
- /api/users 配下のエンドポイントを受け付ける（新DB仕様完全準拠：profile_id / user_point / インメモリトークン失効）。
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import get_current_token_payload, get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.google_auth import (
    GoogleAuthConfigError,
    GoogleTokenVerificationError,
    verify_google_id_token,
)
from app.core.rate_limit import (
    AuthRateLimitError,
    extract_client_ip,
    login_failure_rate_limiter,
    register_rate_limiter,
)
from app.core.security import create_access_token
from app.core.token_store import revoked_token_store
from app.users.models import MemberRank, Profile, User
from app.users.schemas import (
    GoogleAuthResponse,
    GoogleLoginRequest,
    GooglePasswordSetRequest,
    GoogleRegisterRequest,
    MessageResponse,
    PasswordChangeRequest,
    PublicUserProfileResponse,
    UserLoginRequest,
    UserLoginResponse,
    UserMeResponse,
    UserProfileUpdateRequest,
    UserRegisterRequest,
    UserRegisterResponse,
)
from app.users.service import (
    AvatarUploadError,
    PasswordChangeError,
    UserBannedError,
    authenticate_user,
    authenticate_user_with_google,
    change_user_password,
    delete_user_account,
    get_public_user_profile,
    register_user,
    register_user_with_google,
    save_user_avatar,
    set_password_with_google,
    update_user_profile,
)

router = APIRouter(
    prefix="/api/users",
    tags=["Users"],
)


@router.post(
    "/register",
    response_model=UserRegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user(
    request: UserRegisterRequest,
    http_request: Request,
    db: Session = Depends(get_db),
):
    """新規会員登録API（POST /api/users/register：IP別レート制限付き）"""
    client_ip = extract_client_ip(http_request)
    try:
        register_rate_limiter.check_and_record(
            key=client_ip,
            max_requests=settings.auth_register_rate_limit_max_requests,
            window_seconds=settings.auth_register_rate_limit_window_seconds,
            error_message="短時間に新規会員登録が集中しています。しばらく待ってから再度お試しください。",
        )
    except AuthRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

    try:
        user, profile = register_user(
            db=db,
            email=str(request.email),
            password=request.password,
            nickname=request.nickname,
        )

        return UserRegisterResponse(
            user_code=user.user_code,
            profile_id=profile.profile_id,
            email=user.email,
            nickname=profile.nickname,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="登録情報が重複しているか、データベース制約に違反しています。",
        ) from exc


@router.post(
    "/login",
    response_model=UserLoginResponse,
    status_code=status.HTTP_200_OK,
    summary="ログインAPI",
)
def login_user(
    request: UserLoginRequest,
    http_request: Request,
    db: Session = Depends(get_db),
):
    """ログインAPI（POST /api/users/login：IP別ログイン失敗回数制限付き）"""
    client_ip = extract_client_ip(http_request)
    try:
        login_failure_rate_limiter.check_only(
            key=client_ip,
            max_requests=settings.auth_login_rate_limit_max_requests,
            window_seconds=settings.auth_login_rate_limit_window_seconds,
            error_message="ログイン試行回数が上限を超えました。しばらく待ってから再度お試しください。",
        )
    except AuthRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

    try:
        result = authenticate_user(
            db=db,
            email=str(request.email),
            password=request.password,
        )
    except UserBannedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    if result is None:
        login_failure_rate_limiter.record(
            key=client_ip,
            window_seconds=settings.auth_login_rate_limit_window_seconds,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="メールアドレスまたはパスワードが正しくありません",
        )

    user, profile = result
    access_token = create_access_token(user.user_code)

    return UserLoginResponse(
        user_code=user.user_code,
        profile_id=profile.profile_id,
        email=user.email,
        nickname=profile.nickname,
        user_point=int(user.user_point or 0),
        access_token=access_token,
        token_type="bearer",
    )


@router.post(
    "/google/register",
    response_model=GoogleAuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Google認証による新規会員登録API",
)
def register_with_google(
    request: GoogleRegisterRequest,
    http_request: Request,
    db: Session = Depends(get_db),
):
    """Google認証による新規会員登録API（POST /api/users/google/register：IP別レート制限付き）"""
    client_ip = extract_client_ip(http_request)
    try:
        register_rate_limiter.check_and_record(
            key=client_ip,
            max_requests=settings.auth_register_rate_limit_max_requests,
            window_seconds=settings.auth_register_rate_limit_window_seconds,
            error_message="短時間に新規会員登録が集中しています。しばらく待ってから再度お試しください。",
        )
    except AuthRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

    try:
        google_user = verify_google_id_token(request.id_token)
    except GoogleAuthConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except GoogleTokenVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    try:
        user, profile = register_user_with_google(
            db=db,
            email=google_user.email,
            nickname=request.nickname,
            google_name=google_user.name,
            profile_image=google_user.picture,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="登録情報が重複しているか、データベース制約に違反しています。",
        ) from exc

    access_token = create_access_token(user.user_code)

    return GoogleAuthResponse(
        user_code=user.user_code,
        profile_id=profile.profile_id,
        email=user.email,
        nickname=profile.nickname,
        profile_image=profile.profile_image,
        user_point=int(user.user_point or 0),
        access_token=access_token,
        token_type="bearer",
    )


@router.post(
    "/google/login",
    response_model=GoogleAuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Google認証によるログインAPI",
)
def login_with_google(
    request: GoogleLoginRequest,
    http_request: Request,
    db: Session = Depends(get_db),
):
    """Google認証によるログインAPI（POST /api/users/google/login：IP別ログイン失敗回数制限付き）"""
    client_ip = extract_client_ip(http_request)
    try:
        login_failure_rate_limiter.check_only(
            key=client_ip,
            max_requests=settings.auth_login_rate_limit_max_requests,
            window_seconds=settings.auth_login_rate_limit_window_seconds,
            error_message="ログイン試行回数が上限を超えました。しばらく待ってから再度お試しください。",
        )
    except AuthRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

    try:
        google_user = verify_google_id_token(request.id_token)
    except GoogleAuthConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except GoogleTokenVerificationError as exc:
        login_failure_rate_limiter.record(
            key=client_ip,
            window_seconds=settings.auth_login_rate_limit_window_seconds,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    try:
        result = authenticate_user_with_google(
            db=db,
            email=google_user.email,
        )
    except UserBannedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    if result is None:
        login_failure_rate_limiter.record(
            key=client_ip,
            window_seconds=settings.auth_login_rate_limit_window_seconds,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="このGoogleアカウントは登録されていないか、退会済みです",
        )

    user, profile = result
    access_token = create_access_token(user.user_code)

    return GoogleAuthResponse(
        user_code=user.user_code,
        profile_id=profile.profile_id,
        email=user.email,
        nickname=profile.nickname,
        profile_image=profile.profile_image,
        user_point=int(user.user_point or 0),
        access_token=access_token,
        token_type="bearer",
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="ログアウトAPI",
)
def logout_user(
    payload: dict = Depends(get_current_token_payload),
):
    """ログアウトAPI（POST /api/users/logout：インメモリ失効ストアへ登録）"""
    jti = payload["jti"]
    expires_at = datetime.fromtimestamp(
        payload["exp"],
        tz=timezone.utc,
    ).replace(tzinfo=None)
    revoked_token_store.revoke(jti=jti, expires_at=expires_at)
    return MessageResponse(message="ログアウトしました")


@router.get(
    "/me",
    response_model=UserMeResponse,
    status_code=status.HTTP_200_OK,
    summary="ログイン中のユーザー・プロフィール情報取得API",
)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """ログイン中ユーザーの会員情報とプロフィール詳細を取得する。"""
    profile = db.scalar(
        select(Profile).where(Profile.user_id == current_user.user_id)
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="プロフィールが見つかりません",
        )

    rank = (
        db.get(MemberRank, profile.delivery_rank_id)
        if profile.delivery_rank_id is not None
        else None
    )

    return UserMeResponse(
        user_code=current_user.user_code,
        profile_id=profile.profile_id,
        email=current_user.email,
        nickname=profile.nickname,
        profile_image=profile.profile_image,
        introduction=profile.introduction,
        user_point=int(current_user.user_point or 0),
        delivery_rank_id=profile.delivery_rank_id,
        delivery_rank_name=rank.rank_name if rank is not None else None,
    )


@router.patch(
    "/me",
    response_model=UserMeResponse,
    status_code=status.HTTP_200_OK,
    summary="プロフィール・アカウント編集API",
)
def update_me(
    request: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """ログイン中会員のプロフィール・メールアドレスを部分更新する（HTTP 200）。"""
    fields_to_update = request.model_dump(include=request.model_fields_set)

    try:
        result = update_user_profile(
            db=db,
            user=current_user,
            fields_to_update=fields_to_update,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="メールアドレスが既に登録されているか、データベース制約に違反しています。",
        ) from exc

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="プロフィールが見つかりません",
        )

    user, profile = result
    rank = (
        db.get(MemberRank, profile.delivery_rank_id)
        if profile.delivery_rank_id is not None
        else None
    )

    return UserMeResponse(
        user_code=user.user_code,
        profile_id=profile.profile_id,
        email=user.email,
        nickname=profile.nickname,
        profile_image=profile.profile_image,
        introduction=profile.introduction,
        user_point=int(user.user_point or 0),
        delivery_rank_id=profile.delivery_rank_id,
        delivery_rank_name=rank.rank_name if rank is not None else None,
    )


@router.put(
    "/me/password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="パスワード変更API",
)
def update_my_password(
    request: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """現在のパスワードを照合したうえで新しいパスワードへ変更する（HTTP 200）。"""
    try:
        change_user_password(
            db=db,
            user=current_user,
            current_password=request.current_password,
            new_password=request.new_password,
        )
    except PasswordChangeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return MessageResponse(message="パスワードを変更しました")


@router.put(
    "/me/password/google",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Google登録会員向けパスワード設定API",
)
def set_my_password_with_google(
    request: GooglePasswordSetRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Google登録会員が後からメール＆パスワードログイン用パスワードを設定するAPI（HTTP 200）。"""
    try:
        google_user = verify_google_id_token(request.id_token)
    except GoogleAuthConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except GoogleTokenVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    try:
        set_password_with_google(
            db=db,
            user=current_user,
            verified_google_email=google_user.email,
            new_password=request.new_password,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    return MessageResponse(message="パスワードを設定しました")


@router.delete(
    "/me",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="アカウント退会（論理削除）API",
)
def delete_me(
    current_user: User = Depends(get_current_user),
    payload: dict = Depends(get_current_token_payload),
    db: Session = Depends(get_db),
):
    """退会（アカウント論理削除・匿名化・トークン失効）API（DELETE /api/users/me）"""
    jti = payload["jti"]
    expires_at = datetime.fromtimestamp(
        payload["exp"],
        tz=timezone.utc,
    ).replace(tzinfo=None)

    try:
        delete_user_account(db=db, user=current_user)
        db.commit()
    except Exception:
        db.rollback()
        raise

    revoked_token_store.revoke(jti=jti, expires_at=expires_at)
    return MessageResponse(message="アカウントを削除しました")


@router.post(
    "/me/avatar",
    response_model=UserMeResponse,
    status_code=status.HTTP_200_OK,
    summary="プロフィール画像アップロードAPI",
)
async def upload_my_avatar(
    file: UploadFile = File(..., description="プロフィール画像（PNG / JPEG / GIF / WebP・2MB以下）"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    プロフィール画像をアップロードしてサーバーへ保存し、m_profile.profile_image を更新する（HTTP 200）。
    アップロードされた画像は /uploads/avatars/<filename> で取得できる。
    """
    content = await file.read()
    try:
        result = save_user_avatar(
            db=db,
            user=current_user,
            content=content,
        )
    except AvatarUploadError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="プロフィールが見つかりません",
        )

    user, profile = result
    rank = (
        db.get(MemberRank, profile.delivery_rank_id)
        if profile.delivery_rank_id is not None
        else None
    )

    return UserMeResponse(
        user_code=user.user_code,
        profile_id=profile.profile_id,
        email=user.email,
        nickname=profile.nickname,
        profile_image=profile.profile_image,
        introduction=profile.introduction,
        user_point=int(user.user_point or 0),
        delivery_rank_id=profile.delivery_rank_id,
        delivery_rank_name=rank.rank_name if rank is not None else None,
    )


@router.get(
    "/{user_code}",
    response_model=PublicUserProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="他ユーザーの公開プロフィール取得API",
)
def get_public_profile(
    user_code: str,
    db: Session = Depends(get_db),
):
    """
    指定された会員コード（user_code）の公開プロフィールを取得する（認証不要）。
    ※メールアドレスや所持ポイント等の非公開情報は返さず、ニックネーム・画像・自己紹介・ランク・
      レビュー評価・出品中件数・品性値のみを返す。
    """
    data = get_public_user_profile(db=db, target_user_code=user_code)
    if data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定されたユーザーが見つかりません",
        )
    return PublicUserProfileResponse(**data)
