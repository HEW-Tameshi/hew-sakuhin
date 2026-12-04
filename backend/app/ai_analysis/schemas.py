"""
AI分析機能 入出力スキーマ定義モジュール（app/ai_analysis/schemas.py）

【このファイルの役割】
- Pydantic を用いて、以下3つのAPIのレスポンス構造を定義する：
  1. レターリスク分析API / 履歴取得API（LetterRiskAnalysisResponse）
  2. 会話AIまとめ＆コミュニケーション分析API（ConversationAnalysisResponse）
  3. AI利用状況・残り回数確認API（AIUsageStatusResponse）
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LetterRiskAnalysisResponse(BaseModel):
    """
    レターリスク分析API（POST /api/ai/letters/{letter_code}/analyze）および
    分析履歴取得API（GET /api/ai/letters/{letter_code}）のレスポンススキーマ
    """

    ai_analysis_code: str
    letter_id: int
    risk_level: int = Field(..., ge=1, le=3, description="1:低リスク / 2:中リスク / 3:高リスク")
    risk_reason: str | None = None
    analyzed_at: datetime
    provider: str = Field(default="gemini", description="分析に使用したAIプロバイダー（gemini / openai）")
    points_consumed: int = Field(default=0, ge=0, description="サブスク枠超過時に消費したポイント数")
    cached: bool = Field(default=False, description="キャッシュから返却された場合はTrue")

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "ai_analysis_code": "AI00000001",
                    "letter_id": 1,
                    "risk_level": 1,
                    "risk_reason": "日常的な相談内容であり、不適切な表現や個人情報の記載は見られません。",
                    "analyzed_at": "2026-11-20T11:30:00",
                    "points_consumed": 0,
                    "cached": False,
                }
            ]
        }
    )


class ConversationAnalysisResponse(BaseModel):
    """
    会話AIまとめ＆コミュニケーション分析API（POST /api/ai/matchings/{matching_id}/analyze）のレスポンススキーマ
    """

    matching_id: int
    summary_points: list[str]
    overall_evaluation: str
    embrace_score: int = Field(..., ge=0, le=100, description="包容力スコア（0〜100）")
    empathy_score: int = Field(..., ge=0, le=100, description="共感力スコア（0〜100）")
    logic_score: int = Field(..., ge=0, le=100, description="論理性スコア（0〜100）")
    personality_type: str
    personality_description: str
    title_badge: str
    provider: str = Field(default="gemini", description="分析に使用したAIプロバイダー（gemini / openai）")
    points_consumed: int = Field(default=0, ge=0, description="サブスク枠超過時に消費したポイント数")
    cached: bool = Field(default=False, description="キャッシュから返却された場合はTrue")

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "matching_id": 1,
                    "summary_points": [
                        "相談内容を最後まで丁寧に聞いていました",
                        "相手の気持ちに共感する言葉が多く見られました",
                        "落ち着いた雰囲気で会話を進めていました",
                    ],
                    "overall_evaluation": "とても良い",
                    "embrace_score": 95,
                    "empathy_score": 88,
                    "logic_score": 72,
                    "personality_type": "相手を安心させるタイプ",
                    "personality_description": "相手の気持ちに寄り添い、安心感を与えることができるタイプです。",
                    "title_badge": "言語化の神",
                    "points_consumed": 0,
                    "cached": False,
                }
            ]
        }
    )


class AIUsageStatusResponse(BaseModel):
    """
    AI利用状況・残り回数確認API（GET /api/ai/usage）のレスポンススキーマ
    フロントエンドで「今日の残り回数」「プレミアム枠」「追加ポイント消費可否」を表示するために使用する。
    """

    ai_enabled: bool
    default_provider: str = Field(default="gemini", description="既定のAIプロバイダー（gemini / openai）")
    configured_providers: list[str] = Field(
        default_factory=list,
        description="APIキーが設定済みのプロバイダー一覧",
    )
    plan: str = Field(..., description="'premium'（サブスク加入中）または 'free'（無料会員）")
    is_penalized: bool = Field(..., description="ペナルティによりAI分析が制限されている場合はTrue")
    penalty_reason: str | None = Field(default=None, description="制限中のペナルティ理由")
    daily_limit: int = Field(..., ge=0, description="1日あたりの無料枠上限（無料:3 / プレミアム:30）")
    daily_used: int = Field(..., ge=0, description="本日のAI分析利用回数")
    daily_remaining: int = Field(..., ge=0, description="本日の無料枠の残り回数")
    can_use_points_on_overage: bool = Field(
        ...,
        description="日次枠超過時にポイント消費で追加実行できるか（プレミアム会員のみTrue）",
    )
    extra_point_cost: int = Field(..., ge=0, description="プレミアム会員が枠超過時に必要な1回あたりポイント数")
    current_point_balance: int = Field(..., description="現在の所持ポイント残高")
    burst_limit_max_requests: int = Field(..., ge=1, description="短時間連打の許可回数")
    burst_limit_window_seconds: int = Field(..., ge=1, description="短時間連打の集計秒数")

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "ai_enabled": True,
                    "plan": "free",
                    "is_penalized": False,
                    "penalty_reason": None,
                    "daily_limit": 3,
                    "daily_used": 1,
                    "daily_remaining": 2,
                    "can_use_points_on_overage": False,
                    "extra_point_cost": 10,
                    "current_point_balance": 0,
                    "burst_limit_max_requests": 5,
                    "burst_limit_window_seconds": 60,
                }
            ]
        }
    )
