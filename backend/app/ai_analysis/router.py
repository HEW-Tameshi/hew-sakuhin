"""
AI分析機能 APIルーター定義モジュール（app/ai_analysis/router.py）

【このファイルの役割】
- /api/ai 配下のエンドポイントを受け付け、Gemini / OpenAI 双方に対応した分析処理を提供する：
  1. GET  /api/ai/usage                           : 自分のプラン・残り回数・対応プロバイダー・ペナルティ確認
  2. POST /api/ai/letters/{letter_id}/analyze     : レターのリスク分析（?provider=gemini|openai 指定可能）
  3. GET  /api/ai/letters/{letter_id}             : レターのAI分析履歴一覧を取得
  4. POST /api/ai/matchings/{matching_id}/analyze : チャット会話のAIまとめ・コミュニケーション分析（?provider=gemini|openai 指定可能）
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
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
from app.core.config import settings
from app.core.database import get_db
from app.core.gemini_client import GeminiAPIError, GeminiConfigError
from app.core.openai_client import OpenAIAPIError, OpenAIConfigError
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
    """ログイン中ユーザーの現在プラン・残り回数・利用可能AIプロバイダー・ペナルティ状態を返す。"""
    usage = get_user_ai_usage_status(db=db, current_user=current_user)
    return AIUsageStatusResponse(**usage)


@router.post(
    "/letters/{letter_id}/analyze",
    response_model=LetterRiskAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
    summary="感情レターAIリスク分析API（Gemini / OpenAI 対応）",
)
def run_letter_risk_analysis(
    letter_id: int,
    response: Response,
    provider: str | None = Query(
        default=None,
        description="使用するAIプロバイダー（gemini または openai。未指定時は .env の AI_PROVIDER を使用）",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """指定された感情レター（letter_id）を Gemini または OpenAI でリスク分析し保存する。"""
    try:
        result = analyze_letter_risk(
            db=db,
            letter_id=letter_id,
            current_user=current_user,
            provider=provider,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定された出品が見つかりません",
            )

        analysis, letter, created, points_consumed, used_provider = result
        if not created:
            response.status_code = status.HTTP_200_OK

        return LetterRiskAnalysisResponse(
            ai_analysis_code=analysis.ai_analysis_code,
            letter_id=letter.letter_id,
            risk_level=analysis.risk_level,
            risk_reason=analysis.risk_reason,
            analyzed_at=analysis.analyzed_at,
            provider=used_provider,
            points_consumed=points_consumed,
            cached=(not created),
        )

    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except (InsufficientPointsError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except AIRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except (AIServiceDisabledError, GeminiConfigError, OpenAIConfigError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except (GeminiAPIError, OpenAIAPIError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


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
    default_provider = (settings.ai_provider or "gemini").strip().lower()
    return [
        LetterRiskAnalysisResponse(
            ai_analysis_code=a.ai_analysis_code,
            letter_id=letter.letter_id,
            risk_level=a.risk_level,
            risk_reason=a.risk_reason,
            analyzed_at=a.analyzed_at,
            provider=default_provider,
            points_consumed=0,
            cached=True,
        )
        for a in analyses
    ]


@router.post(
    "/matchings/{matching_id}/analyze",
    response_model=ConversationAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="チャット会話AIまとめ＆コミュニケーション分析API（Gemini / OpenAI 対応）",
)
def run_conversation_analysis(
    matching_id: int,
    provider: str | None = Query(
        default=None,
        description="使用するAIプロバイダー（gemini または openai。未指定時は .env の AI_PROVIDER を使用）",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """取引のチャット会話履歴を Gemini または OpenAI で分析する。"""
    try:
        result = analyze_matching_conversation(
            db=db,
            matching_id=matching_id,
            current_user=current_user,
            provider=provider,
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたマッチングが見つかりません",
            )

        return ConversationAnalysisResponse(**result)

    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except (InsufficientPointsError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except AIRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except (AIServiceDisabledError, GeminiConfigError, OpenAIConfigError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except (GeminiAPIError, OpenAIAPIError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
