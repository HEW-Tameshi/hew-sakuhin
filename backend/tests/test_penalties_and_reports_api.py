"""
通報・ペナルティ・品性値・自動利用制限＆BAN テストモジュール
（tests/test_penalties_and_reports_api.py）

【このファイルの役割】
1. ユーザー通報API（POST /api/penalties/reports）で t_penalty へ通報結果が保存され、品性値が減少すること
2. 自己通報（400）・同一通報者の24時間以内重複通報（409）・未存在ユーザー（404）を拒否すること
3. 品性値低下に伴う3段階の自動エスカレーションを検証すること：
   - <= 70: AI分析利用制限（penalty_type=2）→ AI分析のみ 403、出品は可能
   - <= 40: 主要機能利用制限（penalty_type=3）→ 出品・購入・チャット送信・AI分析すべて 403
   - <=  0: 自動BAN（penalty_type=4 & account_status=3）→ 出品停止・取引キャンセル・サブスク解約・
            既存JWTおよび再ログインすべて HTTP 403 遮断
4. 自分の品性値確認（GET /api/penalties/me）および公開品性値確認（GET /api/penalties/users/{user_code}/trust）
"""

import uuid
from unittest.mock import patch

from sqlalchemy import select

from app.core.account_status import is_user_banned
from app.penalties.models import Penalty
from app.points.models import Subscription
from app.post.models import EmotionCategory, EmotionLetter
from app.purchases.models import Matching
from app.users.models import User


def _register_and_login(client, prefix: str, suffix: str) -> dict:
    """テスト用ユーザーを新規登録・ログインして user_code / email / password / headers を返す。"""
    email = f"{prefix}_{suffix}@example.com"
    password = "Password123"
    reg = client.post(
        "/api/users/register",
        json={"email": email, "password": password, "nickname": f"{prefix}_user"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/users/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    return {
        "user_code": reg.json()["user_code"],
        "email": email,
        "password": password,
        "headers": {"Authorization": f"Bearer {token}"},
    }


def _ensure_emotion_category(test_session_factory) -> None:
    with test_session_factory() as db:
        cat = db.scalar(
            select(EmotionCategory).where(EmotionCategory.category_code == "E01")
        )
        if cat is None:
            db.add(EmotionCategory(category_code="E01", category_name="喜"))
            db.commit()


def test_report_validation_and_duplicate_guards(client):
    """自己通報（400）・重複通報（409）・存在しないユーザー通報（404）を正しく拒否すること"""
    suffix = uuid.uuid4().hex
    reporter = _register_and_login(client, "rep_guard", suffix)
    target = _register_and_login(client, "tgt_guard", suffix)

    # 1. 自己通報 → 400
    self_res = client.post(
        "/api/penalties/reports",
        headers=reporter["headers"],
        json={
            "target_user_code": reporter["user_code"],
            "category": "spam",
            "reason": "自分自身を通報してみるテスト",
        },
    )
    assert self_res.status_code == 400

    # 2. 存在しないユーザー通報 → 404
    not_found = client.post(
        "/api/penalties/reports",
        headers=reporter["headers"],
        json={
            "target_user_code": "U000000",
            "category": "spam",
            "reason": "存在しない会員コードへの通報",
        },
    )
    assert not_found.status_code == 404

    # 3. 1回目の通報 → 201（spam = -15pt → 品性値 85）
    first = client.post(
        "/api/penalties/reports",
        headers=reporter["headers"],
        json={
            "target_user_code": target["user_code"],
            "category": "spam",
            "reason": "無関係な宣伝メッセージを繰り返しています。",
        },
    )
    assert first.status_code == 201
    assert first.json()["deducted_points"] == 15
    assert first.json()["target_trust_score_after"] == 85
    assert first.json()["applied_action"] == "warning"

    # 4. 同じ通報者が24時間以内に再度通報 → 409 Conflict
    dup = client.post(
        "/api/penalties/reports",
        headers=reporter["headers"],
        json={
            "target_user_code": target["user_code"],
            "category": "harassment",
            "reason": "同じ通報者による連続通報テストです。",
        },
    )
    assert dup.status_code == 409


def test_report_trust_score_escalation_to_restrictions_and_auto_ban(
    client,
    test_session_factory,
):
    """
    通報の蓄積によって品性値が低下し、段階的に機能制限→自動BANまで連動することを検証する：
    - 初期品性値 100
    - 通報1（spam -15）       → 85（warning：制限なし）
    - 通報2（inappropriate -20）→ 65（<=70：AI分析利用制限発動・出品はまだ可能）
    - 通報3（harassment -30）  → 35（<=40：出品・購入・チャット送信・AI分析すべて403ブロック）
    - 通報4（fraud -40）       →  0（<=0：自動BAN・account_status=3・取引キャンセル・出品停止・
                                      サブスク解約・既存JWTおよび再ログインが403遮断）
    """
    _ensure_emotion_category(test_session_factory)
    suffix = uuid.uuid4().hex

    target = _register_and_login(client, "target", suffix)
    rep1 = _register_and_login(client, "rep1", suffix)
    rep2 = _register_and_login(client, "rep2", suffix)
    rep3 = _register_and_login(client, "rep3", suffix)
    rep4 = _register_and_login(client, "rep4", suffix)

    # 対象ユーザーにサブスク契約・出品・取引・チャットを用意しておく
    assert client.post(
        "/api/points/subscription",
        headers=target["headers"],
        json={"payment_method": 1},
    ).status_code == 201

    # target の出品1（購入されて進行中取引になるもの）
    post1 = client.post(
        "/api/posts",
        headers=target["headers"],
        json={
            "title": "相談テスト1",
            "content": "相談テストの本文です。",
            "category": "日常・雑談",
            "time": 15,
            "point": 100,
            "emotion": "joy",
            "call": "no",
            "express": "no",
        },
    )
    assert post1.status_code == 201
    letter1_id = post1.json()["letter_id"]

    assert client.post(
        "/api/points/charge",
        headers=rep1["headers"],
        json={"points": 500},
    ).status_code == 201
    buy_res = client.post(
        "/api/purchases",
        headers=rep1["headers"],
        json={"letter_id": letter1_id},
    )
    assert buy_res.status_code == 201
    matching_id = buy_res.json()["matching_id"]

    chat_res = client.post(
        "/api/chats",
        headers=rep1["headers"],
        json={"matching_id": matching_id},
    )
    assert chat_res.status_code == 201
    chat_code = chat_res.json()["chat_code"]

    rep2_post = client.post(
        "/api/posts",
        headers=rep2["headers"],
        json={
            "title": "購入制限確認用の出品",
            "content": "購入テスト用です。",
            "category": "日常・雑談",
            "time": 15,
            "point": 100,
            "emotion": "joy",
            "call": "no",
            "express": "no",
        },
    )
    assert rep2_post.status_code == 201
    rep2_letter_id = rep2_post.json()["letter_id"]

    me0 = client.get("/api/penalties/me", headers=target["headers"])
    assert me0.status_code == 200
    assert me0.json()["trust_score"] == 100
    assert me0.json()["trust_level"] == "good"
    assert me0.json()["is_ai_restricted"] is False
    assert me0.json()["is_feature_restricted"] is False
    assert me0.json()["is_banned"] is False

    r1 = client.post(
        "/api/penalties/reports",
        headers=rep1["headers"],
        json={
            "target_user_code": target["user_code"],
            "category": "spam",
            "reason": "宣伝リンクを送りつけてきました。",
            "matching_id": matching_id,
        },
    )
    assert r1.status_code == 201
    assert r1.json()["target_trust_score_after"] == 85
    assert r1.json()["applied_action"] == "warning"
    assert r1.json()["escalation_penalty_code"] is None

    r2 = client.post(
        "/api/penalties/reports",
        headers=rep2["headers"],
        json={
            "target_user_code": target["user_code"],
            "category": "inappropriate",
            "reason": "不適切な暴言を繰り返しています。",
        },
    )
    assert r2.status_code == 201
    assert r2.json()["target_trust_score_after"] == 65
    assert r2.json()["applied_action"] == "ai_restricted"
    assert r2.json()["escalation_penalty_code"] is not None

    ai_blocked = client.post(
        f"/api/ai/letters/{letter1_id}/analyze",
        headers=target["headers"],
    )
    assert ai_blocked.status_code == 403

    post2 = client.post(
        "/api/posts",
        headers=target["headers"],
        json={
            "title": "まだ出品できる確認テスト",
            "content": "AI制限段階では出品はまだ可能です。",
            "category": "日常・雑談",
            "time": 15,
            "point": 100,
            "emotion": "joy",
            "call": "no",
            "express": "no",
        },
    )
    assert post2.status_code == 201
    active_letter_id = post2.json()["letter_id"]

    r3 = client.post(
        "/api/penalties/reports",
        headers=rep3["headers"],
        json={
            "target_user_code": target["user_code"],
            "category": "harassment",
            "reason": "悪質な誹謗中傷を執拗に行っています。",
        },
    )
    assert r3.status_code == 201
    assert r3.json()["target_trust_score_after"] == 35
    assert r3.json()["applied_action"] == "feature_restricted"
    assert r3.json()["escalation_penalty_code"] is not None

    post_blocked = client.post(
        "/api/posts",
        headers=target["headers"],
        json={
            "title": "制限中の出品試行",
            "content": "制限中なので拒否されるはずです。",
            "category": "日常・雑談",
            "time": 15,
            "point": 100,
            "emotion": "joy",
            "call": "no",
            "express": "no",
        },
    )
    assert post_blocked.status_code == 403

    buy_blocked = client.post(
        "/api/purchases",
        headers=target["headers"],
        json={"letter_id": rep2_letter_id},
    )
    assert buy_blocked.status_code == 403

    chat_blocked = client.post(
        f"/api/chats/{chat_code}/messages",
        headers=target["headers"],
        json={"message": "制限中にチャット送信を試行"},
    )
    assert chat_blocked.status_code == 403

    me3 = client.get("/api/penalties/me", headers=target["headers"])
    assert me3.status_code == 200
    assert me3.json()["trust_score"] == 35
    assert me3.json()["trust_level"] == "feature_restricted"
    assert me3.json()["is_ai_restricted"] is True
    assert me3.json()["is_feature_restricted"] is True
    assert me3.json()["is_banned"] is False

    notif_res = client.get("/api/notifications", headers=target["headers"])
    assert notif_res.status_code == 200
    assert any(n["notification_type"] == 5 for n in notif_res.json()["notifications"])

    # 4. 通報4（fraud -40 → 品性値 0 <= 0：自動BANせず運営へBAN審査通知を送信）
    from app.core.config import settings

    admin_user = _register_and_login(client, "admin", suffix)
    admin_key = "test-super-secret-admin-key"

    with (
        patch.object(settings, "admin_api_key", admin_key),
        patch.object(settings, "admin_user_codes", admin_user["user_code"]),
    ):
        r4 = client.post(
            "/api/penalties/reports",
            headers=rep4["headers"],
            json={
                "target_user_code": target["user_code"],
                "category": "fraud",
                "reason": "外部口座への不正送金と個人情報を執拗に要求しています。",
            },
        )
        assert r4.status_code == 201
        assert r4.json()["target_trust_score_after"] == 0
        assert r4.json()["applied_action"] == "ban_review_requested"
        assert r4.json()["ban_review_notified"] is True
        assert r4.json()["target_banned"] is False
        assert r4.json()["escalation_penalty_code"] is not None

        # この時点ではまだ自動BANされていないため、/api/users/me や再ログインは通る
        assert client.get("/api/users/me", headers=target["headers"]).status_code == 200
        assert client.post(
            "/api/users/login",
            json={"email": target["email"], "password": target["password"]},
        ).status_code == 200

        # 運営アカウント（ADMIN_USER_CODES）に notification_type=6（BAN審査要請）が届いていること
        admin_notifs = client.get(
            "/api/notifications",
            headers=admin_user["headers"],
        ).json()["notifications"]
        assert any(
            n["notification_type"] == 6 and target["user_code"] in n["title"]
            for n in admin_notifs
        )

        # 運営キーなし／不正キーでは運営APIが HTTP 403
        assert client.get("/api/penalties/admin/ban-candidates").status_code == 403
        assert client.get(
            "/api/penalties/admin/ban-candidates",
            headers={"X-Admin-Key": "wrong-key"},
        ).status_code == 403

        # 正しい運営キーでBAN審査待ち一覧に対象ユーザーが表示されること
        candidates_res = client.get(
            "/api/penalties/admin/ban-candidates",
            headers={"X-Admin-Key": admin_key},
        )
        assert candidates_res.status_code == 200
        matched_candidates = [
            c for c in candidates_res.json() if c["user_code"] == target["user_code"]
        ]
        assert len(matched_candidates) == 1
        assert matched_candidates[0]["trust_score"] == 0
        assert matched_candidates[0]["report_count"] == 4

        # 5. 運営が手動BAN API（POST /api/penalties/admin/ban/{user_code}）を実行
        ban_res = client.post(
            f"/api/penalties/admin/ban/{target['user_code']}",
            headers={"X-Admin-Key": admin_key},
            json={"reason": "複数の悪質通報を確認し規約違反と認定したためBAN"},
        )
        assert ban_res.status_code == 200
        assert ban_res.json()["is_banned"] is True
        assert ban_res.json()["penalty_code"].startswith("PN")

        # 手動BAN後は審査待ち一覧から除外されていること
        after_candidates = client.get(
            "/api/penalties/admin/ban-candidates",
            headers={"X-Admin-Key": admin_key},
        ).json()
        assert all(c["user_code"] != target["user_code"] for c in after_candidates)

        # 手動BAN後：既存JWTでも全APIが HTTP 403、再ログインも HTTP 403
        me_after_ban = client.get("/api/users/me", headers=target["headers"])
        assert me_after_ban.status_code == 403
        assert "BAN" in me_after_ban.json()["detail"]

        relogin = client.post(
            "/api/users/login",
            json={"email": target["email"], "password": target["password"]},
        )
        assert relogin.status_code == 403
        assert "BAN" in relogin.json()["detail"]

        pub_trust = client.get(
            f"/api/penalties/users/{target['user_code']}/trust",
            headers=rep1["headers"],
        )
        assert pub_trust.status_code == 200
        assert pub_trust.json()["trust_score"] == 0
        assert pub_trust.json()["trust_level"] == "banned"
        assert pub_trust.json()["is_banned"] is True

        # BAN済みユーザーをさらに通報しようとすると 409
        rep5 = _register_and_login(client, "rep5", suffix)
        already_banned = client.post(
            "/api/penalties/reports",
            headers=rep5["headers"],
            json={
                "target_user_code": target["user_code"],
                "category": "spam",
                "reason": "BAN済みユーザーへの追加通報テスト",
            },
        )
        assert already_banned.status_code == 409

        # DB整合性確認：t_penalty(type=4)あり、審査待ち(type=5)はstatus=2、出品停止(4)・取引キャンセル(5)・サブスク解約(2)
        with test_session_factory() as db:
            db_user = db.scalar(
                select(User).where(User.user_code == target["user_code"])
            )
            assert is_user_banned(db, db_user.user_id) is True

            db_letter = db.scalar(
                select(EmotionLetter).where(EmotionLetter.letter_id == active_letter_id)
            )
            assert db_letter.status == 4

            db_matching = db.scalar(
                select(Matching).where(Matching.matching_id == matching_id)
            )
            assert db_matching.status == 5

            db_sub = db.scalar(
                select(Subscription).where(Subscription.user_id == db_user.user_id)
            )
            assert db_sub.status == 2

            ban_penalty = db.scalar(
                select(Penalty).where(
                    Penalty.user_id == db_user.user_id,
                    Penalty.penalty_type == 4,
                    Penalty.status == 1,
                )
            )
            assert ban_penalty is not None

            review_penalty = db.scalar(
                select(Penalty).where(
                    Penalty.user_id == db_user.user_id,
                    Penalty.penalty_type == 5,
                )
            )
            assert review_penalty is not None
            assert review_penalty.status == 2

        # 6. 運営が手動BAN解除 API を実行すると再びログイン可能になること
        unban_res = client.post(
            f"/api/penalties/admin/unban/{target['user_code']}",
            headers={"X-Admin-Key": admin_key},
        )
        assert unban_res.status_code == 200
        assert unban_res.json()["is_banned"] is False

        assert client.post(
            "/api/users/login",
            json={"email": target["email"], "password": target["password"]},
        ).status_code == 200
