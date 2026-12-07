"""
ポイント・決済・サブスクリプション機能 入出力スキーマ定義モジュール（app/points/schemas.py）

【このファイルの役割】
- 新DB仕様（payment_id / point_history_id、m_user.user_point、point_type 1〜7）に準拠した
  リクエスト・レスポンスを定義する。
"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

POINT_CHARGE_PLANS: dict[int, int] = {
    100: 100,
    500: 500,
    1000: 950,
    5000: 4800,
}

PREMIUM_SUBSCRIPTION_PLAN_NAME = "プレミアムポイントサブスク"
PREMIUM_SUBSCRIPTION_PRICE = 700
PREMIUM_SUBSCRIPTION_GRANT_POINTS = 700

# point_type の日本語ラベル（新DBダンプ準拠）
POINT_TYPE_LABELS: dict[int, str] = {
    1: "レター購入",
    2: "レター売上",
    3: "チップ送付",
    4: "チップ受取",
    5: "ポイントチャージ",
    6: "プレミアムサブスク付与",
    7: "AI分析追加利用",
}


class PointPlanItem(BaseModel):
    points: int
    price_yen: int


class SubscriptionPlanInfo(BaseModel):
    plan_name: str
    price_yen: int
    monthly_points: int


class PointPlansResponse(BaseModel):
    charge_plans: list[PointPlanItem]
    subscription_plan: SubscriptionPlanInfo


class PointBalanceResponse(BaseModel):
    user_code: str
    balance: int
    has_active_subscription: bool


class PointHistoryItemResponse(BaseModel):
    point_history_id: int
    point: int
    point_type: int
    point_type_label: str
    created_at: datetime


class PointChargeRequest(BaseModel):
    points: int = Field(
        ...,
        description="購入するポイント数（100, 500, 1000, 5000 のいずれか）",
    )
    payment_method: int = Field(
        default=1,
        description="決済手段（1: クレジットカード / 2: コンビニ決済 / 3: キャリア決済）",
    )

    @field_validator("points")
    @classmethod
    def validate_points(cls, value: int) -> int:
        if value not in POINT_CHARGE_PLANS:
            allowed = ", ".join(str(p) for p in POINT_CHARGE_PLANS)
            raise ValueError(f"購入ポイントは {allowed} のいずれかを指定してください")
        return value

    @field_validator("payment_method")
    @classmethod
    def validate_payment_method(cls, value: int) -> int:
        if value not in (1, 2, 3):
            raise ValueError("決済手段は 1〜3 の整数を指定してください")
        return value


class PointChargeResponse(BaseModel):
    payment_id: int
    point_history_id: int
    charged_points: int
    paid_amount_yen: int
    balance_after: int
    paid_at: datetime

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "payment_id": 1,
                    "point_history_id": 1,
                    "charged_points": 1000,
                    "paid_amount_yen": 950,
                    "balance_after": 1130,
                    "paid_at": "2026-11-20T12:20:00",
                }
            ]
        }
    )


class SubscriptionCreateRequest(BaseModel):
    payment_method: int = Field(
        default=1,
        description="決済手段（1: クレジットカード / 2: コンビニ決済 / 3: キャリア決済）",
    )

    @field_validator("payment_method")
    @classmethod
    def validate_payment_method(cls, value: int) -> int:
        if value not in (1, 2, 3):
            raise ValueError("決済手段は 1〜3 の整数を指定してください")
        return value


class SubscriptionResponse(BaseModel):
    subscription_code: str
    plan_name: str
    price: int
    start_date: date
    end_date: date | None = None
    status: int
    granted_points: int = 0
    balance_after: int | None = None
