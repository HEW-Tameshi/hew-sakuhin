"""
購入・取引（マッチング）機能 入出力スキーマ定義モジュール（app/purchases/schemas.py）

【このファイルの役割】
- 新DB仕様（purchase_id / matching_id / letter_id 整数ID）に準拠した
  レター購入・マッチング管理APIのリクエスト・レスポンスを定義する。
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PurchaseCreateRequest(BaseModel):
    """レター購入API（POST /api/purchases）のリクエストスキーマ"""

    letter_id: int = Field(
        ...,
        ge=1,
        description="購入対象の感情レターID",
    )


class PurchaseCreateResponse(BaseModel):
    """レター購入API（POST /api/purchases）のレスポンススキーマ"""

    purchase_id: int
    matching_id: int
    letter_id: int
    seller_code: str
    buyer_code: str
    title: str
    purchase_point: int
    matching_status: int
    purchased_at: datetime

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "purchase_id": 1,
                    "matching_id": 1,
                    "letter_id": 1,
                    "seller_code": "M000001",
                    "buyer_code": "M000002",
                    "title": "嬉しい出来事を聞いてほしい",
                    "purchase_point": 150,
                    "matching_status": 1,
                    "purchased_at": "2026-11-18T16:30:00",
                }
            ]
        }
    )


class PurchaseDetailResponse(BaseModel):
    """購入履歴一覧・詳細APIのレスポンススキーマ"""

    purchase_id: int
    matching_id: int
    letter_id: int
    seller_code: str
    seller_nickname: str
    buyer_code: str
    category_code: str
    category_name: str
    title: str
    content: str
    desired_duration: int
    purchase_point: int
    matching_status: int
    purchased_at: datetime
    completed_at: datetime | None = None


class MatchingDetailResponse(BaseModel):
    """マッチング一覧・詳細APIのレスポンススキーマ"""

    matching_id: int
    purchase_id: int
    letter_id: int
    seller_code: str
    seller_nickname: str
    buyer_code: str
    buyer_nickname: str
    category_code: str
    category_name: str
    title: str
    content: str
    desired_duration: int
    purchase_point: int
    matching_status: int
    user_role: str  # "seller" または "buyer"
    created_at: datetime
    completed_at: datetime | None = None


class MatchingStatusUpdateRequest(BaseModel):
    """マッチング状態更新API（PATCH /api/purchases/matchings/{matching_id}/status）のリクエストスキーマ"""

    status: int = Field(
        ...,
        description="更新後のマッチングステータス（2: 準備中, 3: 対話中, 4: 取引完了, 5: キャンセル）",
    )

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: int) -> int:
        if value not in (2, 3, 4, 5):
            raise ValueError("ステータスには 2（準備中）、3（対話中）、4（取引完了）、5（キャンセル）のいずれかを指定してください")
        return value
