"""
出品機能 入出力スキーマ定義モジュール（app/post/schemas.py）

【このファイルの役割】
- 新DB仕様（t_emotion_letter: letter_id主キー、start_at・delete_at追加）に準拠した
  出品APIのリクエスト・レスポンスを定義する。
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMOTION_CODE_MAP = {
    "joy": "E01",    # 喜
    "angry": "E02",  # 怒
    "sad": "E03",    # 哀（画面表記：悲）
    "fun": "E04",    # 楽
    "E01": "E01",
    "E02": "E02",
    "E03": "E03",
    "E04": "E04",
}


class PostCreateRequest(BaseModel):
    """新規出品登録API（POST /api/posts）のリクエストスキーマ"""

    title: str = Field(..., min_length=1, max_length=50, description="見出し（1〜50文字）")
    content: str = Field(..., min_length=1, max_length=1000, description="話したい内容（1〜1000文字）")
    category: str = Field(..., min_length=1, max_length=50, description="カテゴリー")
    time: int = Field(..., ge=1, description="希望時間（1分以上）")
    point: int = Field(..., ge=1, description="ポイント（1pt以上）")
    emotion: str = Field(..., min_length=1, description="感情（joy, angry, sad, fun または E01〜E04）")
    call: str = Field(..., min_length=1, description="通話の有無（yes / no）")
    express: str = Field(..., min_length=1, description="速達の有無（yes / no）")
    start_at: datetime | None = Field(default=None, description="開始希望日時（未指定時は現在時刻）")
    delete_at: datetime | None = Field(default=None, description="掲載終了日時（未指定時は開始日時から30日後）")

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("見出しを入力してください")
        return value

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("内容を入力してください")
        return value

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("カテゴリーを選択してください")
        return value

    @field_validator("emotion")
    @classmethod
    def validate_emotion(cls, value: str) -> str:
        value = value.strip()
        category_code = EMOTION_CODE_MAP.get(value)
        if category_code is None:
            raise ValueError("正しい感情を選択してください")
        return category_code

    @field_validator("call")
    @classmethod
    def validate_call(cls, value: str) -> str:
        value = value.strip()
        if value not in ("yes", "no"):
            raise ValueError("通話の有無を選択してください")
        return value

    @field_validator("express")
    @classmethod
    def validate_express(cls, value: str) -> str:
        value = value.strip()
        if value not in ("yes", "no"):
            raise ValueError("速達の有無を選択してください")
        return value


class PostUpdateRequest(PostCreateRequest):
    """出品編集API（PUT /api/posts/{letter_id}）のリクエストスキーマ"""
    pass


class PostCreateResponse(BaseModel):
    """新規出品登録API・出品編集APIのレスポンススキーマ"""

    letter_id: int
    seller_code: str
    category_code: str
    title: str
    content: str
    desired_duration: int
    start_at: datetime
    delete_at: datetime
    point: int
    status: int

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "letter_id": 1,
                    "seller_code": "M000001",
                    "category_code": "E01",
                    "title": "テスト見出し",
                    "content": "話したい内容のサンプルです。",
                    "desired_duration": 30,
                    "start_at": "2026-11-28T18:00:00",
                    "delete_at": "2026-12-25T15:00:00",
                    "point": 100,
                    "status": 1,
                }
            ]
        }
    )


class PostDetailResponse(BaseModel):
    """出品一覧取得API・出品詳細取得APIのレスポンススキーマ"""

    letter_id: int
    seller_code: str
    seller_nickname: str
    category_code: str
    category_name: str
    title: str
    content: str
    desired_duration: int
    start_at: datetime
    delete_at: datetime
    point: int
    status: int
    created_at: datetime
    is_owner: bool = False


class PostDeleteResponse(BaseModel):
    """出品取り下げAPI（DELETE /api/posts/{letter_id}）のレスポンススキーマ"""

    message: str
    letter_id: int
