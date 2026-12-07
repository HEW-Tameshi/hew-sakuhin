"""
出品機能 APIルーター定義モジュール（app/post/router.py）

【このファイルの役割】
- /api/posts 配下のエンドポイントを受け付ける（新DB仕様：letter_id 整数パス）：
  1. POST   /api/posts             : 出品登録
  2. GET    /api/posts             : 出品一覧取得（検索・絞り込み・並び替え対応）
  3. GET    /api/posts/me          : 自分の出品履歴一覧取得
  4. GET    /api/posts/{letter_id} : 出品詳細取得
  5. PUT    /api/posts/{letter_id} : 出品編集
  6. DELETE /api/posts/{letter_id} : 出品取り下げ
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, get_optional_current_user
from app.core.database import get_db
from app.penalties.service import UserPenalizedError, ensure_user_not_feature_restricted
from app.post.schemas import (
    EMOTION_CODE_MAP,
    PostCreateRequest,
    PostCreateResponse,
    PostDeleteResponse,
    PostDetailResponse,
    PostUpdateRequest,
)
from app.post.service import (
    cancel_emotion_letter,
    create_emotion_letter,
    get_emotion_letter_by_id,
    list_emotion_letters,
    list_my_emotion_letters,
    update_emotion_letter,
)
from app.users.models import User

router = APIRouter(
    prefix="/api/posts",
    tags=["Posts"],
)


def _to_post_detail_response(
    row: tuple,
    current_user: User | None,
) -> PostDetailResponse:
    letter, seller, profile, category = row
    return PostDetailResponse(
        letter_id=letter.letter_id,
        seller_code=seller.user_code,
        seller_nickname=profile.nickname,
        category_code=category.category_code,
        category_name=category.category_name,
        title=letter.title,
        content=letter.content,
        desired_duration=letter.desired_duration,
        start_at=letter.start_at,
        delete_at=letter.delete_at,
        point=letter.point,
        status=letter.status,
        created_at=letter.created_at,
        is_owner=(
            current_user is not None
            and letter.seller_id == current_user.user_id
        ),
    )


@router.post(
    "",
    response_model=PostCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="出品登録API",
)
def create_post(
    request: PostCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """新規出品登録API（POST /api/posts）"""
    try:
        ensure_user_not_feature_restricted(
            db=db,
            user_id=current_user.user_id,
            feature_name="出品機能",
        )
        letter, emotion_category = create_emotion_letter(
            db=db,
            seller=current_user,
            category_code=request.emotion,
            title=request.title,
            content=request.content,
            desired_duration=request.time,
            point=request.point,
            start_at=request.start_at,
            delete_at=request.delete_at,
        )

        return PostCreateResponse(
            letter_id=letter.letter_id,
            seller_code=current_user.user_code,
            category_code=emotion_category.category_code,
            title=letter.title,
            content=letter.content,
            desired_duration=letter.desired_duration,
            start_at=letter.start_at,
            delete_at=letter.delete_at,
            point=letter.point,
            status=letter.status,
        )

    except UserPenalizedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="出品情報が重複しているか、データベース制約に違反しています。",
        ) from exc


@router.get(
    "",
    response_model=list[PostDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="出品一覧取得API（検索・絞り込み・並び替え対応）",
)
def get_posts(
    q: str | None = Query(default=None, max_length=100, description="キーワード検索"),
    emotion: str | None = Query(default=None, description="感情絞り込み（joy/angry/sad/fun または E01〜E04）"),
    min_point: int | None = Query(default=None, ge=0, description="下限ポイント"),
    max_point: int | None = Query(default=None, ge=0, description="上限ポイント"),
    min_duration: int | None = Query(default=None, ge=1, description="下限希望時間（分）"),
    max_duration: int | None = Query(default=None, ge=1, description="上限希望時間（分）"),
    sort: str = Query(default="newest", description="並び替え（newest / point_asc / point_desc）"),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """出品一覧取得API（GET /api/posts）"""
    category_code = None
    if emotion is not None and emotion.strip():
        category_code = EMOTION_CODE_MAP.get(emotion.strip())
        if category_code is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="emotion には joy, angry, sad, fun または E01〜E04 を指定してください",
            )

    if sort not in ("newest", "point_asc", "point_desc"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="sort には newest, point_asc, point_desc のいずれかを指定してください",
        )

    keyword = q.strip() if q else None

    rows = list_emotion_letters(
        db=db,
        keyword=keyword,
        category_code=category_code,
        min_point=min_point,
        max_point=max_point,
        min_duration=min_duration,
        max_duration=max_duration,
        sort=sort,
    )
    return [_to_post_detail_response(row, current_user) for row in rows]


@router.get(
    "/me",
    response_model=list[PostDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="自分の出品履歴一覧取得API",
)
def get_my_posts(
    letter_status: int | None = Query(default=None, alias="status", ge=1, le=4, description="ステータス絞り込み（1〜4）"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """自分の出品履歴一覧取得API（GET /api/posts/me）"""
    rows = list_my_emotion_letters(
        db=db,
        seller=current_user,
        letter_status=letter_status,
    )
    return [_to_post_detail_response(row, current_user) for row in rows]


@router.get(
    "/{letter_id}",
    response_model=PostDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="出品詳細取得API",
)
def get_post_detail(
    letter_id: int,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """出品詳細取得API（GET /api/posts/{letter_id}）"""
    row = get_emotion_letter_by_id(db=db, letter_id=letter_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された出品が見つかりません",
        )
    return _to_post_detail_response(row, current_user)


@router.put(
    "/{letter_id}",
    response_model=PostCreateResponse,
    status_code=status.HTTP_200_OK,
    summary="出品編集API",
)
def update_post(
    letter_id: int,
    request: PostUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """出品編集API（PUT /api/posts/{letter_id}）"""
    try:
        result = update_emotion_letter(
            db=db,
            letter_id=letter_id,
            current_user=current_user,
            category_code=request.emotion,
            title=request.title,
            content=request.content,
            desired_duration=request.time,
            point=request.point,
            start_at=request.start_at,
            delete_at=request.delete_at,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定された出品が見つかりません",
            )

        letter, emotion_category = result
        return PostCreateResponse(
            letter_id=letter.letter_id,
            seller_code=current_user.user_code,
            category_code=emotion_category.category_code,
            title=letter.title,
            content=letter.content,
            desired_duration=letter.desired_duration,
            start_at=letter.start_at,
            delete_at=letter.delete_at,
            point=letter.point,
            status=letter.status,
        )

    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.delete(
    "/{letter_id}",
    response_model=PostDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="出品取り下げAPI",
)
def delete_post(
    letter_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """出品取り下げAPI（DELETE /api/posts/{letter_id}）"""
    try:
        letter = cancel_emotion_letter(
            db=db,
            letter_id=letter_id,
            current_user=current_user,
        )
        if letter is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定された出品が見つかりません",
            )

        return PostDeleteResponse(
            message="出品を取り下げました",
            letter_id=letter.letter_id,
        )

    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
