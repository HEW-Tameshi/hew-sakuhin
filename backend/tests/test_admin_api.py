"""
運営管理コンソール専用API 自動テスト（tests/test_admin_api.py）

【検証内容】
1. X-Admin-Key 認証ガード（未設定 503 / 不正・未指定 403）
2. ダッシュボード概要（GET /api/admin/summary）
3. 全ユーザー検索・絞り込み・詳細（GET /api/admin/users, /users/{code}）
4. BAN審査キュー・見送り・手動BAN・BAN解除
5. ペナルティ横断ログ・個別ペナルティ手動解除と品性値回復
6. 出品監視一覧・運営権限での出品強制停止
7. システム状態取得・AI分析緊急停止スイッチ切替
"""

from unittest.mock import patch
import uuid

from app.core.config import settings


def _register_and_login(client, prefix: str) -> dict:
    suffix = uuid.uuid4().hex[:8]
    email = f"{prefix}_{suffix}@example.com"
    password = "Password123"
    nickname = f"{prefix}_{suffix}"

    reg = client.post(
        "/api/users/register",
        json={"email": email, "password": password, "nickname": nickname},
    )
    assert reg.status_code == 201

    login = client.post(
        "/api/users/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    data = login.json()
    return {
        "user_code": data["user_code"],
        "nickname": data["nickname"],
        "email": data["email"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }


def test_admin_auth_guard(client):
    """運営APIキー未設定は 503、キー未指定・不一致は 403 になること"""
    with patch.object(settings, "admin_api_key", None):
        res_503 = client.get("/api/admin/summary")
        assert res_503.status_code == 503

    with patch.object(settings, "admin_api_key", "secret-admin-key-test"):
        res_no_hdr = client.get("/api/admin/summary")
        assert res_no_hdr.status_code == 403

        res_wrong = client.get(
            "/api/admin/summary",
            headers={"X-Admin-Key": "wrong-key"},
        )
        assert res_wrong.status_code == 403


def test_admin_console_full_workflow(client):
    """
    運営コンソールの主要フロー全体（概要→ユーザー一覧/詳細→BAN審査キュー→見送り/BAN/解除
    →個別ペナルティ解除→出品強制停止→AI緊急停止切替）が一貫して動作すること
    """
    target = _register_and_login(client, "adm_target")
    rep1 = _register_and_login(client, "adm_rep1")
    rep2 = _register_and_login(client, "adm_rep2")

    # 対象ユーザーがレターを1件出品
    post_res = client.post(
        "/api/posts",
        headers=target["headers"],
        json={
            "title": "監視対象のテスト出品",
            "content": "出品監視テストの本文です。",
            "category": "日常・雑談",
            "time": 15,
            "point": 100,
            "emotion": "fun",
            "call": "yes",
            "express": "no",
        },
    )
    assert post_res.status_code == 201
    letter_id = post_res.json()["letter_id"]

    # 2名から重大通報（-50pt × 2 = -100pt）→ 品性値0で BAN審査待ち になる
    r1 = client.post(
        "/api/penalties/reports",
        headers=rep1["headers"],
        json={
            "target_user_code": target["user_code"],
            "category": "severe",
            "reason": "重大な規約違反のテスト通報1",
        },
    )
    assert r1.status_code == 201
    report1_code = r1.json()["penalty_code"]

    r2 = client.post(
        "/api/penalties/reports",
        headers=rep2["headers"],
        json={
            "target_user_code": target["user_code"],
            "category": "severe",
            "reason": "重大な規約違反のテスト通報2",
        },
    )
    assert r2.status_code == 201
    assert r2.json()["applied_action"] == "ban_review_requested"

    admin_headers = {"X-Admin-Key": "secret-admin-key-test"}

    with patch.object(settings, "admin_api_key", "secret-admin-key-test"):
        # 1. ダッシュボード概要
        summary = client.get("/api/admin/summary", headers=admin_headers)
        assert summary.status_code == 200
        s_data = summary.json()
        assert s_data["ban_review_pending_count"] >= 1
        assert s_data["active_letters_count"] >= 1
        assert isinstance(s_data["recent_penalties"], list)

        # 2. BAN審査キューに target が含まれること
        candidates = client.get("/api/admin/ban-candidates", headers=admin_headers)
        assert candidates.status_code == 200
        cand_codes = [c["user_code"] for c in candidates.json()]
        assert target["user_code"] in cand_codes

        # 3. ユーザー一覧（検索＆ステータス絞り込み）＆詳細
        users_res = client.get(
            f"/api/admin/users?q={target['user_code']}&status=ban_review_pending",
            headers=admin_headers,
        )
        assert users_res.status_code == 200
        assert len(users_res.json()) == 1
        assert users_res.json()[0]["trust_score"] == 0

        detail_res = client.get(
            f"/api/admin/users/{target['user_code']}",
            headers=admin_headers,
        )
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert detail["user_code"] == target["user_code"]
        assert detail["has_ban_review_pending"] is True
        assert len(detail["penalty_history"]) >= 3
        assert any(lt["letter_id"] == letter_id for lt in detail["letters"])

        # 4. 出品監視一覧＆強制停止
        letters_res = client.get(
            f"/api/admin/letters?q={target['user_code']}&status=1",
            headers=admin_headers,
        )
        assert letters_res.status_code == 200
        assert any(lt["letter_id"] == letter_id for lt in letters_res.json())

        stop_res = client.post(
            f"/api/admin/letters/{letter_id}/stop",
            headers=admin_headers,
            json={"reason": "運営テストによる強制停止"},
        )
        assert stop_res.status_code == 200

        # 5. BAN審査の見送り（dismiss-ban-review）
        dismiss_res = client.post(
            f"/api/admin/users/{target['user_code']}/dismiss-ban-review",
            headers=admin_headers,
            json={"note": "精査の結果、今回は見送り"},
        )
        assert dismiss_res.status_code == 200
        cand_after_dismiss = client.get("/api/admin/ban-candidates", headers=admin_headers)
        assert target["user_code"] not in [c["user_code"] for c in cand_after_dismiss.json()]

        # 6. 通報横断ログ＆個別ペナルティ手動解除で品性値が回復すること
        penalties_res = client.get(
            f"/api/admin/penalties?q={target['user_code']}&penalty_type=1",
            headers=admin_headers,
        )
        assert penalties_res.status_code == 200
        assert len(penalties_res.json()) >= 2

        lift_res = client.post(
            f"/api/admin/penalties/{report1_code}/lift",
            headers=admin_headers,
        )
        assert lift_res.status_code == 200
        assert lift_res.json()["trust_score_after"] == 50

        # 7. 手動BAN＆BAN解除
        ban_res = client.post(
            f"/api/admin/users/{target['user_code']}/ban",
            headers=admin_headers,
            json={"reason": "再確認の結果、規約違反が確定"},
        )
        assert ban_res.status_code == 200
        assert ban_res.json()["is_banned"] is True

        unban_res = client.post(
            f"/api/admin/users/{target['user_code']}/unban",
            headers=admin_headers,
        )
        assert unban_res.status_code == 200
        assert unban_res.json()["is_banned"] is False

        # 8. システム状態取得＆AI緊急停止スイッチ切替（終了後に必ず元へ戻す）
        orig_ai_enabled = settings.ai_analysis_enabled
        try:
            sys_res = client.get("/api/admin/system", headers=admin_headers)
            assert sys_res.status_code == 200

            off_res = client.patch(
                "/api/admin/system/ai",
                headers=admin_headers,
                json={"ai_analysis_enabled": False},
            )
            assert off_res.status_code == 200
            assert off_res.json()["ai_analysis_enabled"] is False

            on_res = client.patch(
                "/api/admin/system/ai",
                headers=admin_headers,
                json={"ai_analysis_enabled": True},
            )
            assert on_res.status_code == 200
            assert on_res.json()["ai_analysis_enabled"] is True
        finally:
            settings.ai_analysis_enabled = orig_ai_enabled
