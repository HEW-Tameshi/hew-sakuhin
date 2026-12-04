"""
AI分析機能 ビジネスロジック（サービス層）モジュール（app/ai_analysis/service.py）

【このファイルの役割】
1. 感情レターのリスク分析（analyze_letter_risk）:
   - 出品者本人確認・ペナルティ確認を行い、最新内容の分析結果が t_ai_analysis に存在する場合は
     Gemini API を再呼び出しせずキャッシュを返す。
   - 新規分析時は「全体停止スイッチ・全体日次上限・無料枠/サブスク枠・枠超過時のポイント消費・短時間連打制限」
     を検証したうえで Gemini API を呼び出し、t_ai_analysis（および必要なら t_point_history）へ保存する。
2. レターAI分析履歴の取得（list_letter_analyses）:
   - 過去に t_ai_analysis に保存された分析結果を最新順で取得する。
3. 会話AIまとめ&コミュニケーション分析（analyze_matching_conversation）:
   - 取引当事者確認・ペナルティ確認を行い、最新メッセージIDに変化がなければキャッシュを返す。
   - トークン爆弾対策として「直近最大N件・合計最大M文字」に切り詰めたうえで Gemini API を呼び出す。
4. AI利用状況の確認（get_user_ai_usage_status）:
   - ログイン中ユーザーの現在プラン（free / premium）・本日の使用回数・残り回数・ポイント残高・ペナルティ状態を返す。
"""

import secrets
import string

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_analysis.models import AiAnalysis
from app.ai_analysis.rate_limit import (
    AIRateLimitError,
    AIServiceDisabledError,
    ai_rate_limiter,
)
from app.chats.models import Chat, Message
from app.core.config import settings
from app.core.gemini_client import generate_json_with_gemini
from app.core.openai_client import generate_json_with_openai
from app.penalties.service import (
    ensure_user_not_penalized_for_ai,
    get_active_ai_penalty,
)
from app.points.service import (
    InsufficientPointsError,
    add_point_history_record,
    get_active_subscription,
    get_user_point_balance,
)
from app.post.models import EmotionLetter
from app.purchases.models import LetterPurchase, Matching
from app.users.models import User


SUPPORTED_AI_PROVIDERS = ("gemini", "openai")


def resolve_ai_provider(provider: str | None = None) -> str:
    """
    使用するAIプロバイダー（'gemini' または 'openai'）を解決・検証する。
    クエリ指定（provider）があればそれを優先し、未指定時は settings.ai_provider を使う。
    """
    resolved = (provider or settings.ai_provider or "gemini").strip().lower()
    if resolved not in SUPPORTED_AI_PROVIDERS:
        raise ValueError("AIプロバイダーは 'gemini' または 'openai' を指定してください")
    return resolved


def _call_ai_json(
    prompt: str,
    system_instruction: str,
    provider: str,
) -> dict:
    """指定されたプロバイダー（gemini / openai）のクライアントを呼び出してJSON辞書を返す。"""
    if provider == "openai":
        return generate_json_with_openai(
            prompt=prompt,
            system_instruction=system_instruction,
        )
    return generate_json_with_gemini(
        prompt=prompt,
        system_instruction=system_instruction,
    )


def generate_ai_analysis_code() -> str:
    """t_ai_analysis.ai_analysis_code 用の10文字の一意コード（'AI' + 英大文字・数字8文字）を生成する。"""
    characters = string.ascii_uppercase + string.digits
    return "AI" + "".join(secrets.choice(characters) for _ in range(8))


def _clamp_int(value, minimum: int, maximum: int, default: int) -> int:
    """AIから返却された数値を指定範囲（minimum〜maximum）の整数に安全に収めるヘルパー関数。"""
    try:
        num = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, num))


def _prepare_ai_execution(db: Session, current_user: User) -> int:
    """
    Gemini API を実際に呼び出す直前の共通ガードチェックを行う。
    正常に通過した場合は、今回の実行で消費すべきポイント数（0 または ai_sub_extra_point_cost）を返す。

    【チェック順序】
    1. AI分析の緊急停止スイッチ（AI_ANALYSIS_ENABLED）
    2. ペナルティ（t_penalty）によるAI利用制限チェック → 違反時は UserPenalizedError (403)
    3. サーバー全体の日次上限（緊急ブレーカー） → 超過時は AIRateLimitError (429)
    4. 無料枠 / サブスク枠の日次上限判定：
       - 無料会員：上限（デフォルト3回/日）到達時はサブスク案内付きで AIRateLimitError (429)
       - サブスク会員：上限（デフォルト30回/日）以内なら 0pt、超過時は所持ポイント残高を確認し
         不足していれば InsufficientPointsError (400)、足りていれば消費ポイント数（デフォルト10pt）を返す
    5. 短時間連打制限（デフォルト60秒5回）のチェック＆記録 → 超過時は AIRateLimitError (429)
    """
    # 1. 緊急停止スイッチ
    if not settings.ai_analysis_enabled:
        raise AIServiceDisabledError(
            "現在AI分析機能はメンテナンスのため一時停止しています。しばらくお待ちください。"
        )

    # 2. ペナルティ（悪質ユーザー遮断）
    ensure_user_not_penalized_for_ai(db=db, user_id=current_user.user_id)

    # 3. サーバー全体の日次上限（分散ボット攻撃時の緊急ブレーカー）
    ai_rate_limiter.check_global_daily_limit()

    # 4. 無料枠 / サブスク枠の日次判定
    is_premium = get_active_subscription(db=db, user_id=current_user.user_id) is not None
    daily_used = ai_rate_limiter.get_daily_usage(current_user.user_id)
    points_to_consume = 0

    if is_premium:
        if daily_used >= settings.ai_sub_daily_limit:
            extra_cost = settings.ai_sub_extra_point_cost
            balance = get_user_point_balance(db=db, user_id=current_user.user_id)
            if balance < extra_cost:
                raise InsufficientPointsError(
                    f"本日のサブスクAI分析無料枠（{settings.ai_sub_daily_limit}回/日）を使い切りました。"
                    f"追加利用には{extra_cost}pt必要です（現在残高: {balance}pt）。ポイントをチャージしてください。"
                )
            points_to_consume = extra_cost
    else:
        if daily_used >= settings.ai_free_daily_limit:
            raise AIRateLimitError(
                f"本日の無料AI分析回数上限（{settings.ai_free_daily_limit}回/日）に達しました。"
                f"プレミアムサブスクに加入すると1日{settings.ai_sub_daily_limit}回まで利用でき、"
                f"上限超過後も{settings.ai_sub_extra_point_cost}pt/回で追加利用できます。"
            )

    # 5. 短時間連打制限チェック＆記録（ポイント追加実行時でもボット連打を遮断）
    ai_rate_limiter.check_and_record_burst(current_user.user_id)

    return points_to_consume


def _build_truncated_conversation_text(
    messages: list[Message],
    current_user_id: int,
) -> str:
    """
    トークン爆弾対策として、チャットメッセージを「直近最大N件・合計最大M文字」に収めて整形する。
    古いメッセージから優先的に省略し、直近の文脈を保持する。
    """
    if not messages:
        return "（チャットメッセージはまだありません）"

    max_messages = max(1, settings.ai_max_conversation_messages)
    max_chars = max(100, settings.ai_max_conversation_chars)

    # 直近 max_messages 件のみを対象にする
    recent_messages = messages[-max_messages:]
    formatted_lines = [
        f"{'自分' if msg.sender_id == current_user_id else '相手'}: {msg.message}"
        for msg in recent_messages
    ]

    # 後ろ（最新メッセージ）から max_chars 文字以内に収まる分だけ採用する
    selected_reversed: list[str] = []
    total_chars = 0
    for line in reversed(formatted_lines):
        # 1件が極端に長い場合でも先頭側を切り詰めて必ず上限内に収める
        remaining_budget = max_chars - total_chars - (1 if selected_reversed else 0)
        if remaining_budget <= 0:
            break
        if len(line) > remaining_budget:
            selected_reversed.append(line[:remaining_budget])
            total_chars = max_chars
            break
        selected_reversed.append(line)
        total_chars += len(line) + (1 if len(selected_reversed) > 1 else 0)

    selected_reversed.reverse()
    return "\n".join(selected_reversed)


def get_user_ai_usage_status(
    db: Session,
    current_user: User,
) -> dict:
    """
    ログイン中ユーザーのAI分析利用状況（プラン・日次上限・使用数・残り回数・ペナルティ・残高）を返す。
    """
    is_premium = get_active_subscription(db=db, user_id=current_user.user_id) is not None
    daily_limit = (
        settings.ai_sub_daily_limit if is_premium else settings.ai_free_daily_limit
    )
    daily_used = ai_rate_limiter.get_daily_usage(current_user.user_id)
    daily_remaining = max(0, daily_limit - daily_used)
    active_penalty = get_active_ai_penalty(db=db, user_id=current_user.user_id)
    balance = get_user_point_balance(db=db, user_id=current_user.user_id)

    configured_providers: list[str] = []
    if settings.gemini_api_key:
        configured_providers.append("gemini")
    if settings.openai_api_key:
        configured_providers.append("openai")

    default_provider = (settings.ai_provider or "gemini").strip().lower()
    if default_provider not in SUPPORTED_AI_PROVIDERS:
        default_provider = "gemini"

    return {
        "ai_enabled": settings.ai_analysis_enabled,
        "default_provider": default_provider,
        "configured_providers": configured_providers,
        "plan": "premium" if is_premium else "free",
        "is_penalized": active_penalty is not None,
        "penalty_reason": active_penalty.reason if active_penalty is not None else None,
        "daily_limit": daily_limit,
        "daily_used": daily_used,
        "daily_remaining": daily_remaining,
        "can_use_points_on_overage": is_premium,
        "extra_point_cost": settings.ai_sub_extra_point_cost,
        "current_point_balance": balance,
        "burst_limit_max_requests": settings.ai_rate_limit_max_requests,
        "burst_limit_window_seconds": settings.ai_rate_limit_window_seconds,
    }


def analyze_letter_risk(
    db: Session,
    letter_id: int,
    current_user: User,
    provider: str | None = None,
) -> tuple[AiAnalysis, EmotionLetter, bool, int, str] | None:
    """指定された感情レター（letter_id）を指定AIプロバイダー（gemini / openai）でリスク分析し保存する。"""
    try:
        resolved_provider = resolve_ai_provider(provider)

        # 1. 対象レターの検索
        letter = db.scalar(
            select(EmotionLetter).where(EmotionLetter.letter_id == letter_id)
        )
        if letter is None:
            return None

        # 2. 出品者本人確認（他人のレターでAPIを消費されないように保護）
        if letter.seller_id != current_user.user_id:
            raise PermissionError("他のユーザーの出品に対してAI分析は実行できません")

        # 2-2. ペナルティ確認（制限中の悪質ユーザーはキャッシュ含め利用不可）
        ensure_user_not_penalized_for_ai(db=db, user_id=current_user.user_id)

        # 3. プロバイダー明示指定がない場合のみ既存DBキャッシュを返す（明示指定時は比較テスト用に実行）
        if provider is None:
            latest_analysis = db.scalar(
                select(AiAnalysis)
                .where(AiAnalysis.letter_id == letter.letter_id)
                .order_by(AiAnalysis.ai_analysis_id.desc())
            )
            if (
                latest_analysis is not None
                and letter.updated_at is not None
                and latest_analysis.analyzed_at is not None
                and latest_analysis.analyzed_at >= letter.updated_at
            ):
                return latest_analysis, letter, False, 0, resolved_provider

        # 4. 利用制限・日次枠・サブスク超過ポイント残高・短時間連打チェック
        points_to_consume = _prepare_ai_execution(db=db, current_user=current_user)

        # 5. 選択されたAIプロバイダーによるリスク分析実行（長文入力は安全上限で切り詰め）
        safe_title = letter.title[:200]
        safe_content = letter.content[: settings.ai_max_conversation_chars]

        system_instruction = (
            "あなたは感情をテーマにしたCtoCプラットフォーム『こころのメェ～る便』の安全管理AIです。"
            "出品された手紙の内容を確認し、以下のJSON形式のみで回答してください：\n"
            '{"risk_level": 1〜3の整数, "risk_reason": "日本語での簡潔な分析理由"}'
        )
        prompt = (
            "次の出品レターについて、不適切な表現・誹謗中傷・個人情報の露出・深刻な医療/自傷リスクがないか分析してください。\n"
            "risk_level の基準:\n"
            "- 1: 低リスク（通常の相談・雑談・感情共有で安全）\n"
            "- 2: 中リスク（強いストレス表現や医療専門家ではない点への配慮が必要）\n"
            "- 3: 高リスク（誹謗中傷、個人情報、危険行為や緊急支援が必要な内容）\n\n"
            f"【見出し】\n{safe_title}\n\n"
            f"【内容】\n{safe_content}"
        )

        ai_result = _call_ai_json(
            prompt=prompt,
            system_instruction=system_instruction,
            provider=resolved_provider,
        )

        risk_level = _clamp_int(ai_result.get("risk_level"), 1, 3, 1)
        risk_reason = str(
            ai_result.get("risk_reason") or "AIによる分析を完了しました。"
        ).strip()

        analysis_code = generate_ai_analysis_code()
        if db.scalar(
            select(AiAnalysis.ai_analysis_id).where(
                AiAnalysis.ai_analysis_code == analysis_code
            )
        ):
            analysis_code = generate_ai_analysis_code()

        analysis = AiAnalysis(
            ai_analysis_code=analysis_code,
            letter_id=letter.letter_id,
            risk_level=risk_level,
            risk_reason=risk_reason,
        )
        db.add(analysis)

        if points_to_consume > 0:
            add_point_history_record(
                db=db,
                user_id=current_user.user_id,
                point=-points_to_consume,
                point_type=7,
            )

        db.commit()
        db.refresh(analysis)

        ai_rate_limiter.record_daily_usage(current_user.user_id)

        return analysis, letter, True, points_to_consume, resolved_provider

    except Exception:
        db.rollback()
        raise


def list_letter_analyses(
    db: Session,
    letter_id: int,
) -> tuple[list[AiAnalysis], EmotionLetter] | None:
    """指定されたレターのAI分析履歴一覧を新しい順で取得する。"""
    letter = db.scalar(
        select(EmotionLetter).where(EmotionLetter.letter_id == letter_id)
    )
    if letter is None:
        return None

    analyses = list(
        db.scalars(
            select(AiAnalysis)
            .where(AiAnalysis.letter_id == letter.letter_id)
            .order_by(AiAnalysis.ai_analysis_id.desc())
        ).all()
    )
    return analyses, letter


def analyze_matching_conversation(
    db: Session,
    matching_id: int,
    current_user: User,
    provider: str | None = None,
) -> dict | None:
    """指定された取引（matching_id）のチャット会話履歴を指定AIプロバイダー（gemini / openai）で分析する。"""
    try:
        resolved_provider = resolve_ai_provider(provider)

        row = db.execute(
            select(Matching, EmotionLetter)
            .join(LetterPurchase, Matching.purchase_id == LetterPurchase.purchase_id)
            .join(EmotionLetter, LetterPurchase.letter_id == EmotionLetter.letter_id)
            .where(Matching.matching_id == matching_id)
        ).first()

        if row is None:
            return None

        matching, letter = row

        if current_user.user_id not in (matching.seller_id, matching.buyer_id):
            raise PermissionError("この取引の当事者ではないためAI分析を実行できません")

        ensure_user_not_penalized_for_ai(db=db, user_id=current_user.user_id)

        chat = db.scalar(
            select(Chat).where(Chat.matching_id == matching.matching_id)
        )
        messages: list[Message] = []
        if chat is not None:
            messages = list(
                db.scalars(
                    select(Message)
                    .where(Message.chat_id == chat.chat_id)
                    .order_by(Message.sent_at.asc(), Message.message_id.asc())
                ).all()
            )

        latest_message_id = messages[-1].message_id if messages else 0

        # 会話キャッシュ確認（プロバイダー別に保持するため Gemini と OpenAI を並べて比較可能）
        cached_result = ai_rate_limiter.get_cached_conversation(
            matching_id=matching.matching_id,
            user_id=current_user.user_id,
            latest_message_id=latest_message_id,
            provider=resolved_provider,
        )
        if cached_result is not None:
            cached_result["cached"] = True
            cached_result["points_consumed"] = 0
            cached_result["provider"] = resolved_provider
            return cached_result

        points_to_consume = _prepare_ai_execution(db=db, current_user=current_user)

        conversation_text = _build_truncated_conversation_text(
            messages=messages,
            current_user_id=current_user.user_id,
        )
        safe_title = letter.title[:200]
        safe_content = letter.content[:1000]

        system_instruction = (
            "あなたは感情CtoCプラットフォーム『こころのメェ～る便』のコミュニケーション分析AIです。"
            "会話内容をもとに、温かく前向きなフィードバックを以下のJSON形式のみで返してください：\n"
            "{\n"
            '  "summary_points": ["箇条書き1", "箇条書き2", "箇条書き3"],\n'
            '  "overall_evaluation": "とても良い",\n'
            '  "embrace_score": 0〜100の整数,\n'
            '  "empathy_score": 0〜100の整数,\n'
            '  "logic_score": 0〜100の整数,\n'
            '  "personality_type": "今日のあなたのタイプ（例：相手を安心させるタイプ）",\n'
            '  "personality_description": "タイプの説明文（1〜2文）",\n'
            '  "title_badge": "肩書き（例：共感マスター、言語化の神 など10文字以内）"\n'
            "}"
        )

        prompt = (
            f"【テーマ見出し】{safe_title}\n"
            f"【テーマ内容】{safe_content}\n\n"
            f"【チャット会話履歴】\n{conversation_text}\n\n"
            "上記のやり取りから、『自分』のコミュニケーション傾向を分析してください。"
        )

        ai_result = _call_ai_json(
            prompt=prompt,
            system_instruction=system_instruction,
            provider=resolved_provider,
        )

        raw_points = ai_result.get("summary_points")
        if isinstance(raw_points, list) and raw_points:
            summary_points = [str(p).strip() for p in raw_points if str(p).strip()][:5]
        else:
            summary_points = ["丁寧なコミュニケーションで会話を進めていました"]

        if points_to_consume > 0:
            add_point_history_record(
                db=db,
                user_id=current_user.user_id,
                point=-points_to_consume,
                point_type=7,
                related_matching_id=matching.matching_id,
            )
            db.commit()

        ai_rate_limiter.record_daily_usage(current_user.user_id)

        result_payload = {
            "matching_id": matching.matching_id,
            "summary_points": summary_points,
            "overall_evaluation": str(
                ai_result.get("overall_evaluation") or "良い"
            ).strip(),
            "embrace_score": _clamp_int(ai_result.get("embrace_score"), 0, 100, 80),
            "empathy_score": _clamp_int(ai_result.get("empathy_score"), 0, 100, 80),
            "logic_score": _clamp_int(ai_result.get("logic_score"), 0, 100, 75),
            "personality_type": str(
                ai_result.get("personality_type") or "相手を安心させるタイプ"
            ).strip(),
            "personality_description": str(
                ai_result.get("personality_description")
                or "相手の気持ちに寄り添いながら、丁寧に対話を進めることができます。"
            ).strip(),
            "title_badge": str(
                ai_result.get("title_badge") or "寄り添いの達人"
            ).strip(),
            "provider": resolved_provider,
            "points_consumed": points_to_consume,
            "cached": False,
        }

        ai_rate_limiter.set_cached_conversation(
            matching_id=matching.matching_id,
            user_id=current_user.user_id,
            latest_message_id=latest_message_id,
            payload=result_payload,
            provider=resolved_provider,
        )

        return result_payload

    except Exception:
        db.rollback()
        raise
