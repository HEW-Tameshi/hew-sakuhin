"""
レビュー＆チップ機能 APIルーター定義モジュール（app/reviews/router.py）

【このファイルの役割】
- /api/reviews 配下のエンドポイントを受け付ける（新DB仕様：review_id / matching_id / tip_id）。
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.points.service import InsufficientPointsError
from app.reviews.schemas import (
    ReviewCreateRequest,
    ReviewResponse,
    UserReviewSummaryResponse,
)
from app.reviews.service import (
    ReviewAlreadyExistsError,
    ReviewNotAllowedError,
    create_review,
    get_user_review_summary,
    list_reviews_by_matching,
)
from app.users.models import User

router = APIRouter(
    prefix="/api/reviews",
    tags=["Reviews"],
)


def _row_to_review_response(row: tuple) -> ReviewResponse:
    review, matching, reviewer, reviewer_profile, reviewee, reviewee_profile = row
    return ReviewResponse(
        review_id=review.review_id,
        matching_id=matching.matching_id,
        reviewer_code=reviewer.user_code,
        reviewer_nickname=reviewer_profile.nickname,
        reviewee_code=reviewee.user_code,
        reviewee_nickname=reviewee_profile.nickname,
        rating=review.rating,
        comment=review.comment,
        tip_id=None,
        tip_amount=0,
        created_at=review.created_at,
    )


@router.post(
    "",
    response_model=ReviewResponse,
    status_code=status.HTTP_201_CREATED,
    summary="レビュー＆チップ投稿API",
)
def post_review(
    request: ReviewCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """取引に対するレビューおよび任意のチップポイントを投稿する（HTTP 201 Created）。"""
    try:
        result = create_review(
            db=db,
            matching_id=request.matching_id,
            reviewer=current_user,
            rating=request.rating,
            comment=request.comment,
            tip_amount=request.tip_amount,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたマッチングが見つかりません",
            )

        review, tip, matching, reviewer_profile, reviewee, reviewee_profile = result
        return ReviewResponse(
            review_id=review.review_id,
            matching_id=matching.matching_id,
            reviewer_code=current_user.user_code,
            reviewer_nickname=reviewer_profile.nickname,
            reviewee_code=reviewee.user_code,
            reviewee_nickname=reviewee_profile.nickname,
            rating=review.rating,
            comment=review.comment,
            tip_id=tip.tip_id if tip is not None else None,
            tip_amount=tip.amount if tip is not None else 0,
            created_at=review.created_at,
        )

    except InsufficientPointsError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except (ReviewAlreadyExistsError, ReviewNotAllowedError) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/matching/{matching_id}",
    response_model=list[ReviewResponse],
    status_code=status.HTTP_200_OK,
    summary="マッチング別レビュー一覧取得API",
)
def get_matching_reviews(
    matching_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """指定された取引マッチングに投稿されたレビュー一覧を取得する（当事者のみ閲覧可）。"""
    try:
        rows = list_reviews_by_matching(
            db=db,
            matching_id=matching_id,
            current_user=current_user,
        )
        if rows is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたマッチングが見つかりません",
            )
        return [_row_to_review_response(r) for r in rows]
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get(
    "/user/{user_code}",
    response_model=UserReviewSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="ユーザー別評価サマリー・レビュー一覧取得API",
)
def get_user_reviews(
    user_code: str,
    db: Session = Depends(get_db),
):
    """指定ユーザーが受け取ったレビュー一覧と平均星評価を取得する。"""
    result = get_user_review_summary(db=db, user_code=user_code)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定されたユーザーが見つかりません",
        )

    target_user, target_profile, rows, avg_rating = result
    return UserReviewSummaryResponse(
        user_code=target_user.user_code,
        nickname=target_profile.nickname,
        review_count=len(rows),
        average_rating=avg_rating,
        reviews=[_row_to_review_response(r) for r in rows],
    )
