"""
購入・取引（マッチング）機能 APIルーター定義モジュール（app/purchases/router.py）

【このファイルの役割】
- /api/purchases 配下のエンドポイントを受け付ける（新DB仕様：purchase_id / matching_id 整数パス）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.penalties.service import UserPenalizedError, ensure_user_not_feature_restricted
from app.points.service import InsufficientPointsError
from app.purchases.schemas import (
    MatchingDetailResponse,
    MatchingStatusUpdateRequest,
    PurchaseCreateRequest,
    PurchaseCreateResponse,
    PurchaseDetailResponse,
)
from app.purchases.service import (
    LetterNotAvailableError,
    MatchingStateError,
    SelfPurchaseError,
    get_matching_by_id,
    get_purchase_by_id,
    list_user_matchings,
    list_user_purchases,
    purchase_emotion_letter,
    update_matching_status,
)
from app.users.models import User

router = APIRouter(
    prefix="/api/purchases",
    tags=["Purchases & Matchings"],
)


def _to_matching_response(row: tuple, current_user: User) -> MatchingDetailResponse:
    matching, purchase, letter, seller, seller_profile, buyer, buyer_profile, category = row
    user_role = "seller" if current_user.user_id == matching.seller_id else "buyer"
    return MatchingDetailResponse(
        matching_id=matching.matching_id,
        purchase_id=purchase.purchase_id,
        letter_id=letter.letter_id,
        seller_code=seller.user_code,
        seller_nickname=seller_profile.nickname,
        buyer_code=buyer.user_code,
        buyer_nickname=buyer_profile.nickname,
        category_code=category.category_code,
        category_name=category.category_name,
        title=letter.title,
        content=letter.content,
        desired_duration=letter.desired_duration,
        purchase_point=purchase.purchase_point,
        matching_status=matching.status,
        user_role=user_role,
        created_at=matching.created_at,
        completed_at=matching.completed_at,
    )


@router.post(
    "",
    response_model=PurchaseCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="レター購入・マッチング成立API",
)
def create_purchase(
    request: PurchaseCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """レター購入API（POST /api/purchases）"""
    try:
        ensure_user_not_feature_restricted(
            db=db,
            user_id=current_user.user_id,
            feature_name="購入機能",
        )
        result = purchase_emotion_letter(
            db=db,
            buyer=current_user,
            letter_id=request.letter_id,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定された出品が見つかりません",
            )

        purchase, matching, letter, seller = result
        return PurchaseCreateResponse(
            purchase_id=purchase.purchase_id,
            matching_id=matching.matching_id,
            letter_id=letter.letter_id,
            seller_code=seller.user_code,
            buyer_code=current_user.user_code,
            title=letter.title,
            purchase_point=purchase.purchase_point,
            matching_status=matching.status,
            purchased_at=purchase.purchased_at,
        )

    except UserPenalizedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except (SelfPurchaseError, InsufficientPointsError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LetterNotAvailableError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="この出品は既に購入されているか、データベース制約に違反しています。",
        ) from exc


@router.get(
    "",
    response_model=list[PurchaseDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="購入履歴一覧取得API",
)
def get_my_purchases(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """購入履歴一覧取得API（GET /api/purchases）"""
    rows = list_user_purchases(db=db, buyer=current_user)
    return [
        PurchaseDetailResponse(
            purchase_id=purchase.purchase_id,
            matching_id=matching.matching_id,
            letter_id=letter.letter_id,
            seller_code=seller.user_code,
            seller_nickname=seller_profile.nickname,
            buyer_code=current_user.user_code,
            category_code=category.category_code,
            category_name=category.category_name,
            title=letter.title,
            content=letter.content,
            desired_duration=letter.desired_duration,
            purchase_point=purchase.purchase_point,
            matching_status=matching.status,
            purchased_at=purchase.purchased_at,
            completed_at=matching.completed_at,
        )
        for purchase, matching, letter, seller, seller_profile, category in rows
    ]


@router.get(
    "/matchings",
    response_model=list[MatchingDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="マッチング（取引）一覧取得API",
)
def get_my_matchings(
    role: str | None = Query(default=None, description="役割フィルタ（seller / buyer）"),
    status_filter: str | None = Query(default=None, alias="status", description="状態フィルタ（active / completed / canceled）"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """マッチング一覧取得API（GET /api/purchases/matchings）"""
    if role is not None and role not in ("seller", "buyer"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="role には 'seller' または 'buyer' を指定してください",
        )
    if status_filter is not None and status_filter not in ("active", "completed", "canceled"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="status には 'active'、'completed'、'canceled' のいずれかを指定してください",
        )

    rows = list_user_matchings(
        db=db,
        current_user=current_user,
        role=role,
        status_filter=status_filter,
    )
    return [_to_matching_response(row, current_user) for row in rows]


@router.get(
    "/matchings/{matching_id}",
    response_model=MatchingDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="マッチング（取引）詳細取得API",
)
def get_matching_detail(
    matching_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """マッチング詳細取得API（GET /api/purchases/matchings/{matching_id}）"""
    try:
        row = get_matching_by_id(
            db=db,
            matching_id=matching_id,
            current_user=current_user,
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたマッチングが見つかりません",
            )
        return _to_matching_response(row, current_user)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.patch(
    "/matchings/{matching_id}/status",
    response_model=MatchingDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="マッチング（取引）状態更新API",
)
def patch_matching_status(
    matching_id: int,
    request: MatchingStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """マッチング状態更新API（PATCH /api/purchases/matchings/{matching_id}/status）"""
    try:
        row = update_matching_status(
            db=db,
            matching_id=matching_id,
            current_user=current_user,
            new_status=request.status,
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたマッチングが見つかりません",
            )
        return _to_matching_response(row, current_user)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except MatchingStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/{purchase_id}",
    response_model=PurchaseDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="購入詳細取得API",
)
def get_purchase_detail(
    purchase_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """購入詳細取得API（GET /api/purchases/{purchase_id}）"""
    try:
        row = get_purchase_by_id(
            db=db,
            purchase_id=purchase_id,
            current_user=current_user,
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定された購入履歴が見つかりません",
            )

        purchase, matching, letter, seller, seller_profile, category = row
        buyer_user = db.get(User, purchase.buyer_id)
        return PurchaseDetailResponse(
            purchase_id=purchase.purchase_id,
            matching_id=matching.matching_id,
            letter_id=letter.letter_id,
            seller_code=seller.user_code,
            seller_nickname=seller_profile.nickname,
            buyer_code=buyer_user.user_code if buyer_user else "",
            category_code=category.category_code,
            category_name=category.category_name,
            title=letter.title,
            content=letter.content,
            desired_duration=letter.desired_duration,
            purchase_point=purchase.purchase_point,
            matching_status=matching.status,
            purchased_at=purchase.purchased_at,
            completed_at=matching.completed_at,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
