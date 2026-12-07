"""
OpenAI API クライアントモジュール（app/core/openai_client.py）

【このファイルの役割】
- OpenAI Chat Completions API（POST https://api.openai.com/v1/chat/completions）を
  JSONモード（response_format: {"type": "json_object"}）で呼び出し、構造化された分析結果（dict）を取得する。
- 追加ライブラリ不要で、インストール済みの httpx をそのまま利用して動作する。
- .env に OPENAI_API_KEY が未設定の場合は OpenAIConfigError を、通信失敗や応答不正時は OpenAIAPIError を送出する。
"""

import json

import httpx

from app.core.config import settings

OPENAI_CHAT_COMPLETIONS_URL = "https://api.openai.com/v1/chat/completions"


class OpenAIConfigError(RuntimeError):
    """サーバー側に OPENAI_API_KEY が設定されていない場合の例外"""
    pass


class OpenAIAPIError(RuntimeError):
    """OpenAI API の呼び出しやJSONレスポンスの解析に失敗した場合の例外"""
    pass


def generate_json_with_openai(
    prompt: str,
    system_instruction: str | None = None,
    timeout_seconds: float = 30.0,
) -> dict:
    """
    OpenAI Chat Completions API（デフォルトモデル: gpt-4o-mini）へプロンプトを送信し、
    JSONオブジェクト（dict）として分析結果を受け取る。

    【処理の実行順序】
    1. settings.openai_api_key が設定されているか確認する（未設定時は OpenAIConfigError）。
    2. system / user メッセージ配列と response_format={"type": "json_object"} を構築する。
    3. httpx.post で OpenAI API へ送信し、HTTPステータスと JSON 応答を確認する。
    4. choices[0].message.content から生成テキストを取り出し、json.loads() で辞書に変換して返す。
    """
    if not settings.openai_api_key:
        raise OpenAIConfigError(
            "OpenAI APIキー（OPENAI_API_KEY）が設定されていません。.envファイルを確認してください。"
        )

    messages: list[dict[str, str]] = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    messages.append({"role": "user", "content": prompt})

    payload: dict = {
        "model": settings.openai_model,
        "messages": messages,
        "response_format": {"type": "json_object"},
    }

    try:
        response = httpx.post(
            OPENAI_CHAT_COMPLETIONS_URL,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {settings.openai_api_key}",
            },
            json=payload,
            timeout=timeout_seconds,
        )
        response.raise_for_status()
        body = response.json()
    except httpx.HTTPError as exc:
        raise OpenAIAPIError("OpenAI APIとの通信に失敗しました") from exc
    except ValueError as exc:
        raise OpenAIAPIError("OpenAI APIのレスポンスJSON解析に失敗しました") from exc

    try:
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ValueError("choicesフィールドが空です")
        content = choices[0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("message.contentが空です")
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ValueError("JSONオブジェクトではありません")
        return parsed
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise OpenAIAPIError("OpenAI APIの出力形式が想定と異なります") from exc
