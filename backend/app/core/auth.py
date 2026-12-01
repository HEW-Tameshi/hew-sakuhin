"""
認証・認可（ログイン状態チェック）モジュール（app/core/auth.py）

【このファイルの役割】
- HTTPリクエストの Authorization ヘッダー（Bearer トークン）から JWT を取り出す。
- トークンが有効か、インメモリ失効ストア（revoked_token_store）に登録されていないか、
  退会済み（@deleted.invalid）またはBAN済み（t_penalty.penalty_type==4）でないかを検証する。
"""

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.account_status import is_user_active, is_user_banned, is_user_deleted
from app.core.database import get_db
from app.core.security import decode_access_token
from app.core.token_store import revoked_token_store
from app.users.models import User

bearer_scheme = HTTPBearer(auto_error=False)


def unauthorized(detail: str) -> HTTPException:
    """HTTP 401 Unauthorized エラーを生成するヘルパー関数。"""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    【ログイン必須API用】JWTを検証し、現在ログイン中の有効な会員（Userモデル）を取得する。
    """
    if credentials is None:
        raise unauthorized("認証が必要です")

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise unauthorized("無効または期限切れのアクセストークンです")

    user_code = payload.get("sub")
    jti = payload.get("jti")

    if not user_code or not jti:
        raise unauthorized("無効なアクセストークンです")

    if revoked_token_store.is_revoked(jti):
        raise unauthorized("このアクセストークンは失効しています")

    user = db.scalar(select(User).where(User.user_code == user_code))
    if user is None:
        raise unauthorized("ユーザーが見つかりません")

    if is_user_deleted(user):
        raise unauthorized("退会済みのアカウントです")

    if is_user_banned(db=db, user_id=user.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このアカウントは規約違反によりBAN（利用停止）されています",
        )

    return user


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """【任意ログインAPI用】有効なJWTがあれば User、それ以外は None を返す。"""
    if credentials is None:
        return None

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        return None

    user_code = payload.get("sub")
    jti = payload.get("jti")

    if not user_code or not jti or revoked_token_store.is_revoked(jti):
        return None

    user = db.scalar(select(User).where(User.user_code == user_code))
    if user is None or not is_user_active(db=db, user=user):
        return None

    return user


def get_current_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    """ログアウト・退会処理用にJWTペイロード（sub, jti, exp 等）を取得する。"""
    if credentials is None:
        raise unauthorized("認証が必要です")

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise unauthorized("無効または期限切れのアクセストークンです")

    if not payload.get("sub") or not payload.get("jti"):
        raise unauthorized("無効なアクセストークンです")

    return payload


def authenticate_jwt_token(token: str, db: Session) -> User | None:
    """【WebSocket認証用】生のJWT文字列を検証し、有効（未退会かつ未BAN）な会員を返す。"""
    if not token:
        return None

    try:
        payload = decode_access_token(token)
    except jwt.InvalidTokenError:
        return None

    user_code = payload.get("sub")
    jti = payload.get("jti")
    if not user_code or not jti or revoked_token_store.is_revoked(jti):
        return None

    user = db.scalar(select(User).where(User.user_code == user_code))
    if user is None or not is_user_active(db=db, user=user):
        return None

    return user
