"""
AI分析機能 APIルーター定義モジュール（app/ai_analysis/router.py）

【このファイルの役割】
- /api/ai 配下のエンドポイントを受け付け、Gemini API による分析処理および利用状況確認を提供する：
  1. GET  /api/ai/usage                             : 自分のプラン・本日のAI分析残り回数・ペナルティ状態確認
  2. POST /api/ai/letters/{letter_code}/analyze     : レターのリスク分析（出品者本人のみ・キャッシュ・枠＆ポイント対応）
  3. GET  /api/ai/letters/{letter_code}             : レターのAI分析履歴一覧を取得
  4. POST /api/ai/matchings/{matching_code}/analyze : チャット会話のAIまとめ・コミュニケーション分析（当事者のみ・キャッシュ・枠＆ポイント対応）
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.ai_analysis.rate_limit import AIRateLimitError, AIServiceDisabledError
from app.ai_analysis.schemas import (
    AIUsageStatusResponse,
    ConversationAnalysisResponse,
    LetterRiskAnalysisResponse,
)
from app.ai_analysis.service import (
    analyze_letter_risk,
    analyze_matching_conversation,
    get_user_ai_usage_status,
    list_letter_analyses,
)
from app.core.auth import get_current_user
from app.core.database import get_db
from app.core.gemini_client import GeminiAPIError, GeminiConfigError
from app.points.service import InsufficientPointsError
from app.users.models import User

router = APIRouter(
    prefix="/api/ai",
    tags=["AI Analysis"],
)


@router.get(
    "/usage",
    response_model=AIUsageStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="AI分析利用状況・残り回数確認API",
)
def get_my_ai_usage(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    ログイン中ユーザーの現在プラン（free / premium）、本日のAI分析使用回数・残り回数、
    枠超過時のポイント追加利用可否、およびペナルティ状態を返す。
    """
    usage = get_user_ai_usage_status(db=db, current_user=current_user)
    return AIUsageStatusResponse(**usage)


@router.post(
    "/letters/{letter_id}/analyze",
    response_model=LetterRiskAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
    summary="感情レターAIリスク分析API（Gemini）",
)
def run_letter_risk_analysis(
    letter_id: int,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """指定された感情レター（letter_id）を Gemini API でリスク分析し保存する。"""
    try:
        result = analyze_letter_risk(
            db=db,
            letter_id=letter_id,
            current_user=current_user,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定された出品が見つかりません",
            )

        analysis, letter, created, points_consumed = result
        if not created:
            response.status_code = status.HTTP_200_OK

        return LetterRiskAnalysisResponse(
            ai_analysis_code=analysis.ai_analysis_code,
            letter_id=letter.letter_id,
            risk_level=analysis.risk_level,
            risk_reason=analysis.risk_reason,
            analyzed_at=analysis.analyzed_at,
            points_consumed=points_consumed,
            cached=(not created),
        )

    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    except InsufficientPointsError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except AIRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

    except (AIServiceDisabledError, GeminiConfigError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    except GeminiAPIError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.get(
    "/letters/{letter_id}",
    response_model=list[LetterRiskAnalysisResponse],
    status_code=status.HTTP_200_OK,
    summary="感情レターAI分析履歴取得API",
)
def get_letter_analyses(
    letter_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """指定された感情レターに対する過去のAI分析結果一覧を新しい順で取得する。"""
    result = list_letter_analyses(db=db, letter_id=letter_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された出品が見つかりません",
        )

    analyses, letter = result
    return [
        LetterRiskAnalysisResponse(
            ai_analysis_code=a.ai_analysis_code,
            letter_id=letter.letter_id,
            risk_level=a.risk_level,
            risk_reason=a.risk_reason,
            analyzed_at=a.analyzed_at,
            points_consumed=0,
            cached=True,
        )
        for a in analyses
    ]


@router.post(
    "/matchings/{matching_id}/analyze",
    response_model=ConversationAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="チャット会話AIまとめ＆コミュニケーション分析API（Gemini）",
)
def run_conversation_analysis(
    matching_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """取引のチャット会話履歴を Gemini API で分析する。"""
    try:
        result = analyze_matching_conversation(
            db=db,
            matching_id=matching_id,
            current_user=current_user,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたマッチングが見つかりません",
            )

        return ConversationAnalysisResponse(**result)

    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    except InsufficientPointsError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except AIRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

    except (AIServiceDisabledError, GeminiConfigError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    except GeminiAPIError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
