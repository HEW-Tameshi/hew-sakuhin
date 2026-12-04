"""
AI分析機能（Gemini API）テストモジュール（tests/test_ai_analysis_api.py）

【このファイルの役割】
- Gemini API 呼び出し（generate_json_with_gemini）をモックし、以下を検証する：
  1. レターリスク分析API（POST /api/ai/letters/{letter_code}/analyze）による t_ai_analysis 保存
  2. レターAI分析履歴取得API（GET /api/ai/letters/{letter_code}）
  3. 会話AIまとめ＆コミュニケーション分析API（POST /api/ai/matchings/{matching_code}/analyze）
  4. 第三者の会話分析拒否（403）、GEMINI_API_KEY 未設定時（503）、Gemini通信エラー時（502）
"""

import uuid
from unittest.mock import patch

from sqlalchemy import select

from app.ai_analysis.models import AiAnalysis
from app.core.gemini_client import GeminiAPIError, GeminiConfigError
from app.post.models import EmotionCategory


def _setup_chat_scenario(client, test_session_factory):
    """出品者・購入者・第三者を登録し、出品→購入→チャット作成→メッセージ送信まで準備する。"""
    suffix = uuid.uuid4().hex
    password = "Test1234"
    users = {}

    for role, nickname in (
        ("seller", "AIテスト出品者"),
        ("buyer", "AIテスト購入者"),
        ("third", "AIテスト第三者"),
    ):
        email = f"ai_{role}_{suffix}@example.com"
        reg = client.post(
            "/api/users/register",
            json={"email": email, "password": password, "nickname": nickname},
        )
        assert reg.status_code == 201
        login = client.post(
            "/api/users/login",
            json={"email": email, "password": password},
        )
        token = login.json()["access_token"]
        users[role] = {
            "user_code": reg.json()["user_code"],
            "headers": {"Authorization": f"Bearer {token}"},
        }

    with test_session_factory() as db:
        cat = db.scalar(
            select(EmotionCategory).where(EmotionCategory.category_code == "E01")
        )
        if cat is None:
            db.add(EmotionCategory(category_code="E01", category_name="喜"))
            db.commit()

    post_res = client.post(
        "/api/posts",
        headers=users["seller"]["headers"],
        json={
            "title": "仕事の悩みを聞いてほしい",
            "content": "最近少し気持ちが落ち込んでいて、誰かに話を聞いてほしいです。",
            "category": "愚痴・ストレス",
            "time": 25,
            "point": 135,
            "emotion": "joy",
            "call": "yes",
            "express": "no",
        },
    )
    letter_id = post_res.json()["letter_id"]

    # 購入前にポイントをチャージ
    assert client.post(
        "/api/points/charge",
        headers=users["buyer"]["headers"],
        json={"points": 500},
    ).status_code == 201

    buy_res = client.post(
        "/api/purchases",
        headers=users["buyer"]["headers"],
        json={"letter_id": letter_id},
    )
    matching_id = buy_res.json()["matching_id"]

    chat_res = client.post(
        "/api/chats",
        headers=users["buyer"]["headers"],
        json={"matching_id": matching_id},
    )
    chat_code = chat_res.json()["chat_code"]

    client.post(
        f"/api/chats/{chat_code}/messages",
        headers=users["seller"]["headers"],
        json={"message": "最近、会社でうまくいっていなくて落ち込んでいます。"},
    )
    client.post(
        f"/api/chats/{chat_code}/messages",
        headers=users["buyer"]["headers"],
        json={"message": "それは大変でしたね。ゆっくりで大丈夫なので教えてください。"},
    )

    return users, letter_id, matching_id


def test_letter_risk_analysis_and_history(client, test_session_factory):
    """Geminiによるレターリスク分析が t_ai_analysis へ保存され、履歴取得できること"""
    users, letter_id, _ = _setup_chat_scenario(client, test_session_factory)

    mock_risk_json = {
        "risk_level": 1,
        "risk_reason": "一般的な悩み相談であり、不適切な表現や個人情報の露出はありません。",
    }

    with patch(
        "app.ai_analysis.service.generate_json_with_gemini",
        return_value=mock_risk_json,
    ):
        res = client.post(
            f"/api/ai/letters/{letter_id}/analyze",
            headers=users["seller"]["headers"],
        )
        assert res.status_code == 201
        data = res.json()
        assert data["ai_analysis_code"].startswith("AI")
        assert len(data["ai_analysis_code"]) == 10
        assert data["letter_id"] == letter_id
        assert data["risk_level"] == 1
        assert "不適切な表現" in data["risk_reason"]

    with test_session_factory() as db:
        saved = db.scalar(
            select(AiAnalysis).where(
                AiAnalysis.ai_analysis_code == data["ai_analysis_code"]
            )
        )
        assert saved is not None
        assert saved.risk_level == 1

    history_res = client.get(
        f"/api/ai/letters/{letter_id}",
        headers=users["seller"]["headers"],
    )
    assert history_res.status_code == 200
    assert len(history_res.json()) == 1
    assert history_res.json()[0]["ai_analysis_code"] == data["ai_analysis_code"]


def test_matching_conversation_analysis(client, test_session_factory):
    """Geminiによる会話AIまとめ＆コミュニケーション分析（review1/review2用）が返ること"""
    users, _, matching_id = _setup_chat_scenario(client, test_session_factory)

    mock_conv_json = {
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
    }

    with patch(
        "app.ai_analysis.service.generate_json_with_gemini",
        return_value=mock_conv_json,
    ):
        res = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["buyer"]["headers"],
        )
        assert res.status_code == 200
        data = res.json()
        assert data["matching_id"] == matching_id
        assert len(data["summary_points"]) == 3
        assert data["overall_evaluation"] == "とても良い"
        assert data["embrace_score"] == 95
        assert data["empathy_score"] == 88
        assert data["logic_score"] == 72
        assert data["personality_type"] == "相手を安心させるタイプ"
        assert data["title_badge"] == "言語化の神"

        forbidden_res = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["third"]["headers"],
        )
        assert forbidden_res.status_code == 403


def test_ai_analysis_config_and_api_errors(client, test_session_factory):
    """GEMINI_API_KEY未設定時は503、Gemini通信失敗時は502を返すこと"""
    users, letter_id, _ = _setup_chat_scenario(client, test_session_factory)

    with patch(
        "app.ai_analysis.service.generate_json_with_gemini",
        side_effect=GeminiConfigError("GEMINI_API_KEYが未設定です"),
    ):
        res_503 = client.post(
            f"/api/ai/letters/{letter_id}/analyze",
            headers=users["seller"]["headers"],
        )
        assert res_503.status_code == 503

    with patch(
        "app.ai_analysis.service.generate_json_with_gemini",
        side_effect=GeminiAPIError("Gemini APIとの通信に失敗しました"),
    ):
        res_502 = client.post(
            f"/api/ai/letters/{letter_id}/analyze",
            headers=users["seller"]["headers"],
        )
        assert res_502.status_code == 502


def test_gemini_client_uses_gemini_4_hydrogen_and_interactions_api():
    """既定モデルが gemini-4-hydrogen であり、Interactions API の応答形式を正しく解析できること"""
    from unittest.mock import MagicMock

    from app.core.config import settings
    from app.core.gemini_client import GEMINI_INTERACTIONS_URL, generate_json_with_gemini

    assert settings.gemini_model == "gemini-4-hydrogen"

    mock_http_response = MagicMock()
    mock_http_response.raise_for_status.return_value = None
    mock_http_response.json.return_value = {
        "id": "v1_test_interaction",
        "model": "gemini-4-hydrogen",
        "status": "completed",
        "steps": [
            {
                "type": "model_output",
                "content": [
                    {
                        "type": "text",
                        "text": '{"risk_level": 1, "risk_reason": "問題ありません"}',
                    }
                ],
            }
        ],
    }

    with (
        patch.object(settings, "gemini_api_key", "dummy-api-key"),
        patch("app.core.gemini_client.httpx.post", return_value=mock_http_response) as mock_post,
    ):
        result = generate_json_with_gemini(
            prompt="テストプロンプト",
            system_instruction="テスト指示",
        )

    assert result == {"risk_level": 1, "risk_reason": "問題ありません"}
    call_args = mock_post.call_args
    assert call_args.args[0] == GEMINI_INTERACTIONS_URL
    assert call_args.kwargs["json"]["model"] == "gemini-4-hydrogen"
    assert call_args.kwargs["json"]["store"] is False
    assert call_args.kwargs["json"]["response_format"]["mime_type"] == "application/json"


def test_ai_analysis_owner_only_cache_and_rate_limit(client, test_session_factory):
    """
    AI分析の3層制限を検証する：
    1. レターリスク分析は出品者本人のみ実行可能（他人は 403）
    2. 同じ内容のレターに対する2回目の分析はキャッシュ（200）が返り Gemini API を再呼び出ししない
    3. 同一ユーザーの連打が上限を超えると HTTP 429 Too Many Requests を返す
    """
    from app.core.config import settings

    users, letter_id, matching_id = _setup_chat_scenario(client, test_session_factory)

    mock_risk_json = {
        "risk_level": 1,
        "risk_reason": "安全な内容です。",
    }

    with patch(
        "app.ai_analysis.service.generate_json_with_gemini",
        return_value=mock_risk_json,
    ) as mock_gemini:
        forbidden_letter = client.post(
            f"/api/ai/letters/{letter_id}/analyze",
            headers=users["third"]["headers"],
        )
        assert forbidden_letter.status_code == 403
        assert mock_gemini.call_count == 0

        first_res = client.post(
            f"/api/ai/letters/{letter_id}/analyze",
            headers=users["seller"]["headers"],
        )
        assert first_res.status_code == 201
        assert mock_gemini.call_count == 1

        cached_res = client.post(
            f"/api/ai/letters/{letter_id}/analyze",
            headers=users["seller"]["headers"],
        )
        assert cached_res.status_code == 200
        assert cached_res.json()["ai_analysis_code"] == first_res.json()["ai_analysis_code"]
        assert mock_gemini.call_count == 1

    mock_conv_json = {
        "summary_points": ["丁寧な対話でした"],
        "overall_evaluation": "良い",
        "embrace_score": 85,
        "empathy_score": 85,
        "logic_score": 80,
        "personality_type": "寄り添いタイプ",
        "personality_description": "安心感のある会話です。",
        "title_badge": "共感の達人",
    }

    chat_res = client.post(
        "/api/chats",
        headers=users["buyer"]["headers"],
        json={"matching_id": matching_id},
    )
    chat_code = chat_res.json()["chat_code"]

    with (
        patch.object(settings, "ai_rate_limit_max_requests", 2),
        patch.object(settings, "ai_free_daily_limit", 10),
        patch(
            "app.ai_analysis.service.generate_json_with_gemini",
            return_value=mock_conv_json,
        ) as mock_conv_gemini,
    ):
        res1 = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["buyer"]["headers"],
        )
        assert res1.status_code == 200
        assert res1.json()["cached"] is False
        assert mock_conv_gemini.call_count == 1

        res1_cached = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["buyer"]["headers"],
        )
        assert res1_cached.status_code == 200
        assert res1_cached.json()["cached"] is True
        assert mock_conv_gemini.call_count == 1

        client.post(
            f"/api/chats/{chat_code}/messages",
            headers=users["buyer"]["headers"],
            json={"message": "追加メッセージ1です。"},
        )
        res2 = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["buyer"]["headers"],
        )
        assert res2.status_code == 200
        assert res2.json()["cached"] is False
        assert mock_conv_gemini.call_count == 2

        client.post(
            f"/api/chats/{chat_code}/messages",
            headers=users["buyer"]["headers"],
            json={"message": "追加メッセージ2です。"},
        )
        res3 = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["buyer"]["headers"],
        )
        assert res3.status_code == 429
        assert mock_conv_gemini.call_count == 2


def test_ai_free_and_premium_daily_quota_with_point_overage(client, test_session_factory):
    """無料枠・サブスク枠・超過時ポイント消費・利用状況API（GET /api/ai/usage）を検証する"""
    from app.core.config import settings
    from app.users.models import User

    users, _, matching_id = _setup_chat_scenario(client, test_session_factory)
    chat_code = client.post(
        "/api/chats",
        headers=users["buyer"]["headers"],
        json={"matching_id": matching_id},
    ).json()["chat_code"]

    mock_conv_json = {
        "summary_points": ["良い対話でした"],
        "overall_evaluation": "とても良い",
        "embrace_score": 90,
        "empathy_score": 90,
        "logic_score": 85,
        "personality_type": "共感タイプ",
        "personality_description": "優しい対話です。",
        "title_badge": "共感マスター",
    }

    with (
        patch.object(settings, "ai_rate_limit_max_requests", 20),
        patch.object(settings, "ai_free_daily_limit", 2),
        patch.object(settings, "ai_sub_daily_limit", 3),
        patch.object(settings, "ai_sub_extra_point_cost", 10),
        patch(
            "app.ai_analysis.service.generate_json_with_gemini",
            return_value=mock_conv_json,
        ),
    ):
        usage0 = client.get("/api/ai/usage", headers=users["buyer"]["headers"])
        assert usage0.status_code == 200
        assert usage0.json()["plan"] == "free"
        assert usage0.json()["daily_limit"] == 2
        assert usage0.json()["daily_used"] == 0
        assert usage0.json()["daily_remaining"] == 2
        assert usage0.json()["can_use_points_on_overage"] is False

        for idx in range(2):
            client.post(
                f"/api/chats/{chat_code}/messages",
                headers=users["buyer"]["headers"],
                json={"message": f"無料枠テスト{idx}"},
            )
            r = client.post(
                f"/api/ai/matchings/{matching_id}/analyze",
                headers=users["buyer"]["headers"],
            )
            assert r.status_code == 200
            assert r.json()["points_consumed"] == 0

        client.post(
            f"/api/chats/{chat_code}/messages",
            headers=users["buyer"]["headers"],
            json={"message": "無料枠超過テスト"},
        )
        over_free = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["buyer"]["headers"],
        )
        assert over_free.status_code == 429
        assert "プレミアムサブスク" in over_free.json()["detail"]

        sub_res = client.post(
            "/api/points/subscription",
            headers=users["buyer"]["headers"],
            json={"payment_method": 1},
        )
        assert sub_res.status_code == 201
        balance_before_extra = sub_res.json()["balance_after"]

        usage_sub = client.get("/api/ai/usage", headers=users["buyer"]["headers"])
        assert usage_sub.status_code == 200
        assert usage_sub.json()["plan"] == "premium"
        assert usage_sub.json()["daily_limit"] == 3
        assert usage_sub.json()["daily_used"] == 2
        assert usage_sub.json()["daily_remaining"] == 1
        assert usage_sub.json()["can_use_points_on_overage"] is True

        r3 = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["buyer"]["headers"],
        )
        assert r3.status_code == 200
        assert r3.json()["points_consumed"] == 0

        client.post(
            f"/api/chats/{chat_code}/messages",
            headers=users["buyer"]["headers"],
            json={"message": "サブスク超過ポイント利用テスト"},
        )
        r4 = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["buyer"]["headers"],
        )
        assert r4.status_code == 200
        assert r4.json()["points_consumed"] == 10

        balance_after_extra = client.get(
            "/api/points/balance",
            headers=users["buyer"]["headers"],
        ).json()["balance"]
        assert balance_after_extra == balance_before_extra - 10

        # m_user.user_point を 0 にして5回目（サブスク超過＆残高不足）→ HTTP 400
        with test_session_factory() as db:
            buyer_user = db.scalar(
                select(User).where(User.user_code == users["buyer"]["user_code"])
            )
            buyer_user.user_point = 0
            db.commit()

        client.post(
            f"/api/chats/{chat_code}/messages",
            headers=users["buyer"]["headers"],
            json={"message": "残高不足テスト"},
        )
        r5 = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["buyer"]["headers"],
        )
        assert r5.status_code == 400
        assert "10pt" in r5.json()["detail"]


def test_ai_token_bomb_truncation_global_limit_kill_switch_and_penalty(
    client,
    test_session_factory,
):
    """Bot・悪質ユーザー向け防御層をまとめて検証する"""
    from datetime import datetime, timedelta, timezone

    from app.core.config import settings
    from app.penalties.service import create_penalty_record
    from app.users.models import User

    users, letter_id, matching_id = _setup_chat_scenario(client, test_session_factory)
    chat_code = client.post(
        "/api/chats",
        headers=users["buyer"]["headers"],
        json={"matching_id": matching_id},
    ).json()["chat_code"]

    for i in range(6):
        client.post(
            f"/api/chats/{chat_code}/messages",
            headers=users["buyer"]["headers"],
            json={"message": f"MSG{i}_" + ("あ" * 120)},
        )

    mock_conv_json = {
        "summary_points": ["要約テスト"],
        "overall_evaluation": "良い",
        "embrace_score": 80,
        "empathy_score": 80,
        "logic_score": 80,
        "personality_type": "安定タイプ",
        "personality_description": "安定した対話です。",
        "title_badge": "聞き上手",
    }

    with (
        patch.object(settings, "ai_max_conversation_messages", 3),
        patch.object(settings, "ai_max_conversation_chars", 200),
        patch(
            "app.ai_analysis.service.generate_json_with_gemini",
            return_value=mock_conv_json,
        ) as mock_gemini,
    ):
        res = client.post(
            f"/api/ai/matchings/{matching_id}/analyze",
            headers=users["buyer"]["headers"],
        )
        assert res.status_code == 200
        sent_prompt = mock_gemini.call_args.kwargs["prompt"]
        assert "MSG5_" in sent_prompt
        assert "MSG0_" not in sent_prompt

    with (
        patch.object(settings, "ai_global_daily_limit", 1),
        patch(
            "app.ai_analysis.service.generate_json_with_gemini",
            return_value={"risk_level": 1, "risk_reason": "OK"},
        ),
    ):
        global_over = client.post(
            f"/api/ai/letters/{letter_id}/analyze",
            headers=users["seller"]["headers"],
        )
        assert global_over.status_code == 429

    with patch.object(settings, "ai_analysis_enabled", False):
        disabled_res = client.post(
            f"/api/ai/letters/{letter_id}/analyze",
            headers=users["seller"]["headers"],
        )
        assert disabled_res.status_code == 503

    with test_session_factory() as db:
        seller_user = db.scalar(
            select(User).where(User.user_code == users["seller"]["user_code"])
        )
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        create_penalty_record(
            db=db,
            user_id=seller_user.user_id,
            penalty_type=2,
            reason="不適切なAI分析の連続利用",
            start_at=now - timedelta(minutes=5),
            end_at=now + timedelta(days=7),
        )

    usage_pen = client.get("/api/ai/usage", headers=users["seller"]["headers"])
    assert usage_pen.status_code == 200
    assert usage_pen.json()["is_penalized"] is True
    assert "不適切なAI分析" in usage_pen.json()["penalty_reason"]

    penalized_res = client.post(
        f"/api/ai/letters/{letter_id}/analyze",
        headers=users["seller"]["headers"],
    )
    assert penalized_res.status_code == 403
    assert "ペナルティ" in penalized_res.json()["detail"]


def test_auth_ip_rate_limits_for_register_and_login(client):
    """
    ボット入口対策（IP別レート制限）を検証する：
    1. 新規登録（POST /api/users/register）が上限超過で HTTP 429
    2. ログイン失敗（POST /api/users/login）が上限超過で HTTP 429
    """
    from app.core.config import settings

    suffix = uuid.uuid4().hex
    ip_headers = {"X-Forwarded-For": f"203.0.113.{uuid.uuid4().int % 200 + 1}"}

    # 1. 新規登録のIP制限（上限2回 → 3回目で 429）
    with patch.object(settings, "auth_register_rate_limit_max_requests", 2):
        for idx in range(2):
            r = client.post(
                "/api/users/register",
                headers=ip_headers,
                json={
                    "email": f"bot_reg_{idx}_{suffix}@example.com",
                    "password": "Password123",
                    "nickname": f"登録テスト{idx}",
                },
            )
            assert r.status_code == 201

        r_blocked = client.post(
            "/api/users/register",
            headers=ip_headers,
            json={
                "email": f"bot_reg_blocked_{suffix}@example.com",
                "password": "Password123",
                "nickname": "ブロック対象",
            },
        )
        assert r_blocked.status_code == 429

    # 2. ログイン失敗のIP制限（上限2回 → 3回目で 429）
    with patch.object(settings, "auth_login_rate_limit_max_requests", 2):
        for _ in range(2):
            fail = client.post(
                "/api/users/login",
                headers=ip_headers,
                json={
                    "email": f"bot_reg_0_{suffix}@example.com",
                    "password": "WrongPassword999",
                },
            )
            assert fail.status_code == 401

        locked = client.post(
            "/api/users/login",
            headers=ip_headers,
            json={
                "email": f"bot_reg_0_{suffix}@example.com",
                "password": "Password123",
            },
        )
        assert locked.status_code == 429


def test_openai_client_uses_chat_completions_json_mode():
    """OpenAIクライアントが Chat Completions JSONモードで正しく解析でき、未設定時にエラーを返すこと"""
    from unittest.mock import MagicMock

    import pytest

    from app.core.config import settings
    from app.core.openai_client import (
        OPENAI_CHAT_COMPLETIONS_URL,
        OpenAIConfigError,
        generate_json_with_openai,
    )

    assert settings.openai_model == "gpt-4o-mini"

    with patch.object(settings, "openai_api_key", None):
        with pytest.raises(OpenAIConfigError):
            generate_json_with_openai(prompt="テスト")

    mock_http_response = MagicMock()
    mock_http_response.raise_for_status.return_value = None
    mock_http_response.json.return_value = {
        "id": "chatcmpl-test",
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": '{"risk_level": 2, "risk_reason": "強いストレス表現があります"}',
                }
            }
        ],
    }

    with (
        patch.object(settings, "openai_api_key", "sk-dummy-openai-key"),
        patch(
            "app.core.openai_client.httpx.post",
            return_value=mock_http_response,
        ) as mock_post,
    ):
        result = generate_json_with_openai(
            prompt="テストプロンプト",
            system_instruction="システム指示",
        )

    assert result == {"risk_level": 2, "risk_reason": "強いストレス表現があります"}
    call_args = mock_post.call_args
    assert call_args.args[0] == OPENAI_CHAT_COMPLETIONS_URL
    assert call_args.kwargs["headers"]["Authorization"] == "Bearer sk-dummy-openai-key"
    assert call_args.kwargs["json"]["model"] == "gpt-4o-mini"
    assert call_args.kwargs["json"]["response_format"] == {"type": "json_object"}


def test_ai_analysis_provider_switching_gemini_and_openai(client, test_session_factory):
    """
    Gemini と OpenAI の両プロバイダーをクエリ指定（?provider=）および
    環境設定（AI_PROVIDER）で自由に切り替え・比較テストできることを検証する。
    """
    from app.core.config import settings
    from app.core.openai_client import OpenAIAPIError, OpenAIConfigError

    users, letter_id, matching_id = _setup_chat_scenario(client, test_session_factory)

    # 1. /api/ai/usage で default_provider と configured_providers が返ること
    with (
        patch.object(settings, "ai_provider", "openai"),
        patch.object(settings, "gemini_api_key", "dummy-gem"),
        patch.object(settings, "openai_api_key", "dummy-oai"),
    ):
        usage = client.get("/api/ai/usage", headers=users["seller"]["headers"])
        assert usage.status_code == 200
        assert usage.json()["default_provider"] == "openai"
        assert set(usage.json()["configured_providers"]) == {"gemini", "openai"}

    # 2. 同じレターに対して ?provider=gemini と ?provider=openai を両方比較実行できること
    with (
        patch.object(settings, "ai_free_daily_limit", 10),
        patch.object(settings, "ai_rate_limit_max_requests", 10),
        patch(
            "app.ai_analysis.service.generate_json_with_gemini",
            return_value={"risk_level": 1, "risk_reason": "Geminiによる判定"},
        ) as mock_gem,
        patch(
            "app.ai_analysis.service.generate_json_with_openai",
            return_value={"risk_level": 2, "risk_reason": "OpenAIによる判定"},
        ) as mock_oai,
    ):
        res_gem = client.post(
            f"/api/ai/letters/{letter_id}/analyze?provider=gemini",
            headers=users["seller"]["headers"],
        )
        assert res_gem.status_code == 201
        assert res_gem.json()["provider"] == "gemini"
        assert res_gem.json()["risk_reason"] == "Geminiによる判定"

        res_oai = client.post(
            f"/api/ai/letters/{letter_id}/analyze?provider=openai",
            headers=users["seller"]["headers"],
        )
        assert res_oai.status_code == 201
        assert res_oai.json()["provider"] == "openai"
        assert res_oai.json()["risk_reason"] == "OpenAIによる判定"

        assert mock_gem.call_count == 1
        assert mock_oai.call_count == 1

    # 3. 同じ会話に対して Gemini / OpenAI それぞれ独立して分析＆プロバイダー別キャッシュされること
    with (
        patch.object(settings, "ai_free_daily_limit", 10),
        patch.object(settings, "ai_rate_limit_max_requests", 10),
        patch(
            "app.ai_analysis.service.generate_json_with_gemini",
            return_value={
                "summary_points": ["Gemini要約"],
                "overall_evaluation": "良い",
                "embrace_score": 82,
                "empathy_score": 85,
                "logic_score": 78,
                "personality_type": "Geminiタイプ",
                "personality_description": "説明G",
                "title_badge": "共感G",
            },
        ) as mock_gem_conv,
        patch(
            "app.ai_analysis.service.generate_json_with_openai",
            return_value={
                "summary_points": ["OpenAI要約"],
                "overall_evaluation": "とても良い",
                "embrace_score": 91,
                "empathy_score": 93,
                "logic_score": 88,
                "personality_type": "OpenAIタイプ",
                "personality_description": "説明O",
                "title_badge": "共感O",
            },
        ) as mock_oai_conv,
    ):
        conv_g = client.post(
            f"/api/ai/matchings/{matching_id}/analyze?provider=gemini",
            headers=users["buyer"]["headers"],
        )
        assert conv_g.status_code == 200
        assert conv_g.json()["provider"] == "gemini"
        assert conv_g.json()["title_badge"] == "共感G"

        # 同じ会話でも ?provider=openai を指定すれば Gemini キャッシュを返さず OpenAI を実行する
        conv_o = client.post(
            f"/api/ai/matchings/{matching_id}/analyze?provider=openai",
            headers=users["buyer"]["headers"],
        )
        assert conv_o.status_code == 200
        assert conv_o.json()["provider"] == "openai"
        assert conv_o.json()["title_badge"] == "共感O"

        # もう一度 ?provider=openai を呼ぶと OpenAI キャッシュが返る
        conv_o_cached = client.post(
            f"/api/ai/matchings/{matching_id}/analyze?provider=openai",
            headers=users["buyer"]["headers"],
        )
        assert conv_o_cached.status_code == 200
        assert conv_o_cached.json()["cached"] is True
        assert mock_gem_conv.call_count == 1
        assert mock_oai_conv.call_count == 1

    # 4. 不正なプロバイダー指定は HTTP 400、OpenAI未設定は 503、OpenAI通信失敗は 502
    bad_provider = client.post(
        f"/api/ai/letters/{letter_id}/analyze?provider=unknown",
        headers=users["seller"]["headers"],
    )
    assert bad_provider.status_code == 400

    with patch(
        "app.ai_analysis.service.generate_json_with_openai",
        side_effect=OpenAIConfigError("OPENAI_API_KEY未設定"),
    ):
        res_503 = client.post(
            f"/api/ai/letters/{letter_id}/analyze?provider=openai",
            headers=users["seller"]["headers"],
        )
        assert res_503.status_code == 503

    with patch(
        "app.ai_analysis.service.generate_json_with_openai",
        side_effect=OpenAIAPIError("OpenAI通信エラー"),
    ):
        res_502 = client.post(
            f"/api/ai/letters/{letter_id}/analyze?provider=openai",
            headers=users["seller"]["headers"],
        )
        assert res_502.status_code == 502
