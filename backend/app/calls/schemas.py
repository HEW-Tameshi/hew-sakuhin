"""
通話機能 入出力スキーマ定義モジュール（app/calls/schemas.py）

【このファイルの役割】
- 新DB仕様（call_id / matching_id 整数ID）に準拠した通話APIのリクエスト・レスポンスを定義する。
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CallStartRequest(BaseModel):
    """通話開始API（POST /api/calls/start）のリクエストスキーマ"""

    matching_id: int = Field(
        ...,
        ge=1,
        description="通話を行うマッチングID",
    )
    communication_type: int = Field(
        default=1,
        description="通話種別（1: 音声通話 / 2: ビデオ通話）",
    )

    @field_validator("communication_type")
    @classmethod
    def validate_communication_type(cls, value: int) -> int:
        if value not in (1, 2):
            raise ValueError("通話種別は 1（音声通話）または 2（ビデオ通話）を指定してください")
        return value


class CallResponse(BaseModel):
    """通話情報（開始・終了・詳細・履歴一覧）のレスポンススキーマ"""

    call_id: int
    matching_id: int
    communication_type: int
    started_at: datetime
    ended_at: datetime | None = None
    duration: int | None = None
    is_active: bool

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "call_id": 1,
                    "matching_id": 1,
                    "communication_type": 1,
                    "started_at": "2026-11-19T15:30:00",
                    "ended_at": "2026-11-19T15:45:00",
                    "duration": 900,
                    "is_active": False,
                }
            ]
        }
    )
