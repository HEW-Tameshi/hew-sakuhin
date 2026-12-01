"""
レビュー＆チップ機能 入出力スキーマ定義モジュール（app/reviews/schemas.py）

【このファイルの役割】
- 新DB仕様（review_id / matching_id / tip_id 整数ID）に準拠したリクエスト・レスポンスを定義する。
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ReviewCreateRequest(BaseModel):
    """レビュー投稿API（POST /api/reviews）のリクエストスキーマ"""

    matching_id: int = Field(..., ge=1, description="レビュー対象のマッチングID")
    rating: int = Field(..., ge=1, le=5, description="星評価（1〜5の整数）")
    comment: str | None = Field(default=None, max_length=1000, description="レビューコメント（任意）")
    tip_amount: int = Field(default=0, ge=0, le=100000, description="感謝のチップポイント")

    @field_validator("comment")
    @classmethod
    def validate_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value if value else None


class ReviewResponse(BaseModel):
    """レビュー1件分のレスポンススキーマ"""

    review_id: int
    matching_id: int
    reviewer_code: str
    reviewer_nickname: str
    reviewee_code: str
    reviewee_nickname: str
    rating: int
    comment: str | None = None
    tip_id: int | None = None
    tip_amount: int = 0
    created_at: datetime

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "review_id": 1,
                    "matching_id": 1,
                    "reviewer_code": "M000002",
                    "reviewer_nickname": "購入者ユーザー",
                    "reviewee_code": "M000001",
                    "reviewee_nickname": "出品者ユーザー",
                    "rating": 5,
                    "comment": "親身になって寄り添って話を聞いてくれた。",
                    "tip_id": 1,
                    "tip_amount": 100,
                    "created_at": "2026-11-20T11:30:00",
                }
            ]
        }
    )


class UserReviewSummaryResponse(BaseModel):
    """ユーザー別評価サマリーAPI（GET /api/reviews/user/{user_code}）のレスポンススキーマ"""

    user_code: str
    nickname: str
    review_count: int
    average_rating: float | None = None
    reviews: list[ReviewResponse]
