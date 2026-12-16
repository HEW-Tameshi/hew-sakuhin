"""
運営管理コンソール専用 入出力スキーマ定義モジュール（app/admin/schemas.py）

【このファイルの役割】
- ユーザー向け機能と完全隔離された `/api/admin/*` エンドポイント用の
  リクエスト・レスポンススキーマを定義する（DBテーブル追加はゼロ）。
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

# ユーザー一覧 GET /api/admin/users のクエリで受け付ける値（これ以外は 422）
AdminUserStatusFilter = Literal[
    "all",
    "restricted",
    "good",
    "ai_restricted",
    "feature_restricted",
    "ban_review_pending",
    "banned",
    "deleted",
]
AdminUserSubscriptionFilter = Literal["all", "premium", "free"]
AdminUserSort = Literal["trust_asc", "reports_desc", "points_desc", "newest"]

LETTER_STATUS_LABELS: dict[int, str] = {
    1: "出品中",
    2: "取引中",
    3: "完了",
    4: "停止・取り下げ",
}


class AdminPenaltyLogItemResponse(BaseModel):
    """通報・ペナルティ横断ログ 1件分"""

    penalty_code: str
    user_code: str
    nickname: str
    penalty_type: int
    penalty_type_label: str
    reason: str
    status: int
    status_label: str
    start_at: datetime
    end_at: datetime | None = None
    created_at: datetime


class AdminSummaryResponse(BaseModel):
    """ダッシュボード概要（KPIカード＋直近アラート）"""

    total_users: int
    active_users: int
    deleted_users: int
    ban_review_pending_count: int
    restricted_users_count: int
    banned_users_count: int
    active_subscriptions_count: int
    active_letters_count: int
    total_reports_count: int
    ai_analysis_enabled: bool
    ai_global_daily_used: int
    ai_global_daily_limit: int
    recent_penalties: list[AdminPenaltyLogItemResponse]


class AdminUserSummaryResponse(BaseModel):
    """ユーザー一覧テーブル 1行分"""

    user_code: str
    nickname: str
    email: str
    user_point: int
    rank_name: str | None = None
    has_active_subscription: bool
    trust_score: int
    trust_level: str
    is_ai_restricted: bool
    is_feature_restricted: bool
    is_banned: bool
    has_ban_review_pending: bool
    is_deleted: bool
    report_count: int
    active_letter_count: int
    created_at: datetime


class AdminLetterItemResponse(BaseModel):
    """出品監視テーブル・ユーザー詳細内レター 1件分"""

    letter_id: int
    seller_code: str
    seller_nickname: str
    category_code: str
    category_name: str
    title: str
    content: str
    desired_duration: int
    point: int
    status: int
    status_label: str
    created_at: datetime


class AdminUserDetailResponse(AdminUserSummaryResponse):
    """ユーザー詳細パネル（基本情報＋評価・取引集計＋全ペナルティ＋出品履歴）"""

    introduction: str | None = None
    profile_image: str | None = None
    matching_count: int = 0
    review_count: int = 0
    average_rating: float | None = None
    penalty_history: list[AdminPenaltyLogItemResponse] = Field(default_factory=list)
    letters: list[AdminLetterItemResponse] = Field(default_factory=list)


class AdminBanCandidateDetailResponse(BaseModel):
    """BAN審査キュー（2ペイン審査画面用）1件分"""

    user_code: str
    nickname: str
    email: str
    trust_score: int
    report_count: int
    active_letter_count: int
    review_penalty_code: str
    review_requested_at: datetime
    latest_report_reason: str | None = None


class AdminDismissReviewRequest(BaseModel):
    """BAN審査を見送り（却下）する際のリクエスト"""

    note: str | None = Field(
        default=None,
        max_length=300,
        description="運営メモ（任意）",
    )


class AdminActionResponse(BaseModel):
    """運営アクション（審査却下・ペナルティ解除・出品停止）の共通レスポンス"""

    message: str
    target_id: str
    trust_score_after: int | None = None


class AdminStopLetterRequest(BaseModel):
    """出品強制停止のリクエスト"""

    reason: str = Field(
        default="利用規約・安全基準に基づき運営が掲載を停止しました。",
        min_length=3,
        max_length=500,
        description="強制停止の理由（3〜500文字）",
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("停止理由は3文字以上で入力してください")
        return value


class AdminSystemStatusResponse(BaseModel):
    """システム管理ビュー用ステータス"""

    ai_analysis_enabled: bool
    gemini_configured: bool
    gemini_model: str
    ai_global_daily_used: int
    ai_global_daily_limit: int
    ai_free_daily_limit: int
    ai_sub_daily_limit: int
    ai_sub_extra_point_cost: int
    ai_rate_limit_max_requests: int
    ai_rate_limit_window_seconds: int
    trust_score_initial: int
    trust_score_ai_restrict_threshold: int
    trust_score_feature_restrict_threshold: int
    trust_score_ban_threshold: int
    admin_user_codes: list[str]


class AdminAiToggleRequest(BaseModel):
    """AI分析緊急停止スイッチ切り替えリクエスト"""

    ai_analysis_enabled: bool
