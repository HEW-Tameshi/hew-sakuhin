"""
ペナルティ・通報・品性値機能 入出力スキーマ定義モジュール（app/penalties/schemas.py）

【このファイルの役割】
- ユーザー通報API（POST /api/penalties/reports）のリクエスト検証とレスポンス定義
- 自分の品性値・ペナルティ・利用制限確認API（GET /api/penalties/me）のレスポンス定義
- 他ユーザーの公開品性値確認API（GET /api/penalties/users/{user_code}/trust）のレスポンス定義
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

# 通報カテゴリごとの品性値減点テーブル
REPORT_CATEGORY_DEDUCTIONS: dict[str, int] = {
    "spam": 15,           # スパム・宣伝行為
    "inappropriate": 20,  # 不適切な言動・暴言
    "harassment": 30,     # 誹謗中傷・ハラスメント
    "fraud": 40,          # 詐欺・悪質取引・個人情報要求
    "severe": 50,         # 重大な規約違反・危険行為
    "other": 15,          # その他の迷惑行為
}

REPORT_CATEGORY_LABELS: dict[str, str] = {
    "spam": "スパム・宣伝行為",
    "inappropriate": "不適切な言動・暴言",
    "harassment": "誹謗中傷・ハラスメント",
    "fraud": "詐欺・悪質取引・個人情報要求",
    "severe": "重大な規約違反・危険行為",
    "other": "その他の迷惑行為",
}

PENALTY_TYPE_LABELS: dict[int, str] = {
    1: "通報記録・警告",
    2: "AI分析利用制限",
    3: "主要機能利用制限（出品・購入・チャット・AI停止）",
    4: "アカウントBAN（運営手動・永久利用停止）",
    5: "運営BAN審査待ち（運営へ通知済み）",
}


class ReportCreateRequest(BaseModel):
    """ユーザー通報API（POST /api/penalties/reports）のリクエストスキーマ"""

    target_user_code: str = Field(
        ...,
        min_length=1,
        max_length=7,
        description="通報対象ユーザーの会員コード（例: U123456）",
    )
    category: str = Field(
        ...,
        description="通報カテゴリ（spam / inappropriate / harassment / fraud / severe / other）",
    )
    reason: str = Field(
        ...,
        min_length=5,
        max_length=500,
        description="具体的な通報理由（5〜500文字）",
    )
    matching_id: int | None = Field(
        default=None,
        ge=1,
        description="関連する取引マッチングID（任意）",
    )
    letter_id: int | None = Field(
        default=None,
        ge=1,
        description="関連する出品レターID（任意）",
    )

    @field_validator("target_user_code")
    @classmethod
    def validate_target_user_code(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("通報対象の会員コードを指定してください")
        return value

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in REPORT_CATEGORY_DEDUCTIONS:
            allowed = ", ".join(REPORT_CATEGORY_DEDUCTIONS.keys())
            raise ValueError(f"通報カテゴリは {allowed} のいずれかを指定してください")
        return normalized

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("通報理由は5文字以上で入力してください")
        return value


class ReportResultResponse(BaseModel):
    """ユーザー通報API（POST /api/penalties/reports）のレスポンススキーマ"""

    penalty_code: str
    target_user_code: str
    category: str
    category_label: str
    deducted_points: int = Field(..., ge=0, description="今回の通報で減少した品性値")
    target_trust_score_after: int = Field(..., ge=0, le=100, description="通報後の対象ユーザーの品性値（0〜100）")
    applied_action: str = Field(
        ...,
        description="'warning' / 'ai_restricted' / 'feature_restricted' / 'ban_review_requested'",
    )
    escalation_penalty_code: str | None = Field(
        default=None,
        description="品性値低下により追加発動した制限・審査要請のペナルティコード",
    )
    ban_review_notified: bool = Field(
        default=False,
        description="品性値0以下により運営へBAN審査通知を送った場合はTrue",
    )
    target_banned: bool = Field(
        default=False,
        description="自動BANは行わないため通常False（運営の手動BAN後にTrue）",
    )
    message: str

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "penalty_code": "PNAB12CD34",
                    "target_user_code": "U000002",
                    "category": "harassment",
                    "category_label": "誹謗中傷・ハラスメント",
                    "deducted_points": 30,
                    "target_trust_score_after": 70,
                    "applied_action": "ai_restricted",
                    "escalation_penalty_code": "PNEF56GH78",
                    "target_banned": False,
                    "message": "通報を受け付けました。対象ユーザーの品性値が70へ低下し、AI分析利用制限が適用されました。",
                }
            ]
        }
    )


class PenaltyItemResponse(BaseModel):
    """ペナルティ履歴1件分のレスポンススキーマ"""

    penalty_code: str
    penalty_type: int
    penalty_type_label: str
    reason: str
    status: int
    start_at: datetime
    end_at: datetime | None = None
    created_at: datetime


class TrustThresholdsResponse(BaseModel):
    """品性値による自動制限・BANの閾値情報"""

    initial: int
    ai_restrict: int
    feature_restrict: int
    ban: int


class MyTrustStatusResponse(BaseModel):
    """ログイン中ユーザーの品性値・利用制限・ペナルティ履歴レスポンス（GET /api/penalties/me）"""

    user_code: str
    trust_score: int = Field(..., ge=0, le=100, description="現在の品性値（初期100・0〜100）")
    trust_level: str = Field(
        ...,
        description="'good' / 'ai_restricted' / 'feature_restricted' / 'banned'",
    )
    is_ai_restricted: bool
    is_feature_restricted: bool
    is_banned: bool
    thresholds: TrustThresholdsResponse
    active_penalties: list[PenaltyItemResponse]
    penalty_history: list[PenaltyItemResponse]


class PublicTrustStatusResponse(BaseModel):
    """指定ユーザーの公開品性値ステータスレスポンス（GET /api/penalties/users/{user_code}/trust）"""

    user_code: str
    trust_score: int = Field(..., ge=0, le=100)
    trust_level: str
    is_banned: bool


class AdminBanCandidateResponse(BaseModel):
    """運営向け：BAN審査待ちユーザー1件分のレスポンススキーマ"""

    user_code: str
    nickname: str
    trust_score: int
    report_count: int
    review_penalty_code: str
    review_requested_at: datetime
    latest_report_reason: str | None = None


class AdminBanRequest(BaseModel):
    """運営向け：手動BAN実行API（POST /api/penalties/admin/ban/{user_code}）のリクエストスキーマ"""

    reason: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="運営によるBAN判断理由（3〜500文字）",
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("BAN理由は3文字以上で入力してください")
        return value


class AdminBanResponse(BaseModel):
    """運営向け：手動BAN実行／解除APIのレスポンススキーマ"""

    user_code: str
    penalty_code: str | None = None
    is_banned: bool
    message: str
