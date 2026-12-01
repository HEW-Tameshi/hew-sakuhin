"""
AI分析用 レート制限・日次枠管理・会話分析キャッシュモジュール（app/ai_analysis/rate_limit.py）

【このファイルの役割】
1. 短時間連打制限（スライディングウィンドウ）：
   - 1ユーザーあたりの短時間内（デフォルト60秒5回）の連打を遮断する。
2. 日次利用回数カウント（ユーザー別／サーバー全体）：
   - 無料枠（デフォルト3回/日）・サブスク枠（デフォルト30回/日）および
     サーバー全体の日次緊急ブレーカー（デフォルト1000回/日）を管理する。
3. 会話AI分析結果のキャッシュ：
   - 同一取引・同一ユーザーで新しいチャットメッセージが増えていない場合、
     Gemini API を再呼び出しせず前回結果を返す（リロード連打対策）。
"""

from collections import defaultdict, deque
from copy import deepcopy
from datetime import date
from threading import Lock
import time

from app.core.config import settings


class AIServiceDisabledError(RuntimeError):
    """AI分析機能が設定（AI_ANALYSIS_ENABLED=false）により停止されている場合の例外"""
    pass


class AIRateLimitError(RuntimeError):
    """AI分析のレート制限（短時間連打・日次上限・サーバー全体上限）を超過した場合の例外"""
    pass


class SlidingWindowRateLimiter:
    """
    AI分析用の複合ガード（短時間連打制限・日次使用数管理・全体日次上限・会話分析キャッシュ）
    """

    def __init__(self) -> None:
        # 短時間連打制限: user_id -> 実行時刻（monotonic秒）キュー
        self._requests: dict[int, deque[float]] = defaultdict(deque)
        # ユーザー別の日次利用回数: (YYYY-MM-DD, user_id) -> 回数
        self._daily_user_counts: dict[tuple[str, int], int] = defaultdict(int)
        # サーバー全体の日次利用回数: YYYY-MM-DD -> 回数
        self._daily_global_counts: dict[str, int] = defaultdict(int)
        # 会話分析キャッシュ: (matching_id, user_id, provider) -> (latest_message_id, 結果dict)
        self._conversation_cache: dict[tuple[int, int, str], tuple[int, dict]] = {}
        self._lock = Lock()

    @staticmethod
    def _today_key() -> str:
        """日次集計用の日付キー（YYYY-MM-DD）を返す。"""
        return date.today().isoformat()

    def check_and_record_burst(self, user_id: int) -> None:
        """
        指定ユーザーの直近ウィンドウ内の利用回数を確認し、上限未満なら今回の実行を記録する。
        上限に達している場合は AIRateLimitError を送出する。
        """
        max_requests = settings.ai_rate_limit_max_requests
        window_seconds = settings.ai_rate_limit_window_seconds
        now = time.monotonic()

        with self._lock:
            timestamps = self._requests[user_id]
            # ウィンドウ期間外の古い実行履歴を削除
            while timestamps and (now - timestamps[0]) >= window_seconds:
                timestamps.popleft()

            if len(timestamps) >= max_requests:
                raise AIRateLimitError(
                    f"AI分析の利用回数上限（{window_seconds}秒あたり{max_requests}回）に達しました。"
                    "しばらく待ってから再度お試しください。"
                )

            timestamps.append(now)

    def check_and_record(self, user_id: int) -> None:
        """後方互換エイリアス（check_and_record_burst と同一）。"""
        self.check_and_record_burst(user_id)

    def check_global_daily_limit(self) -> None:
        """サーバー全体の日次上限（緊急ブレーカー）を超過していないか確認する。"""
        today = self._today_key()
        global_limit = settings.ai_global_daily_limit
        with self._lock:
            if self._daily_global_counts[today] >= global_limit:
                raise AIRateLimitError(
                    "現在AI分析の利用が集中しているため、本日の全体利用上限に達しました。"
                    "明日以降に再度お試しください。"
                )

    def get_daily_usage(self, user_id: int) -> int:
        """指定ユーザーの本日のAI分析利用回数を返す。"""
        today = self._today_key()
        with self._lock:
            return self._daily_user_counts[(today, user_id)]

    def get_global_daily_usage(self) -> int:
        """サーバー全体の本日のAI分析利用回数を返す。"""
        today = self._today_key()
        with self._lock:
            return self._daily_global_counts[today]

    def record_daily_usage(self, user_id: int) -> None:
        """指定ユーザーおよびサーバー全体の本日のAI分析利用回数を1加算する。"""
        today = self._today_key()
        with self._lock:
            self._daily_user_counts[(today, user_id)] += 1
            self._daily_global_counts[today] += 1

    def get_cached_conversation(
        self,
        matching_id: int,
        user_id: int,
        latest_message_id: int,
        provider: str = "gemini",
    ) -> dict | None:
        """
        同一マッチング・同一ユーザー・同一プロバイダー・同一最新メッセージIDに対するキャッシュがあれば複製して返す。
        """
        with self._lock:
            cached = self._conversation_cache.get((matching_id, user_id, provider))
            if cached is None:
                return None
            cached_msg_id, payload = cached
            if cached_msg_id != latest_message_id:
                return None
            return deepcopy(payload)

    def set_cached_conversation(
        self,
        matching_id: int,
        user_id: int,
        latest_message_id: int,
        payload: dict,
        provider: str = "gemini",
    ) -> None:
        """会話分析結果をプロバイダー別にキャッシュへ保存する。"""
        with self._lock:
            self._conversation_cache[(matching_id, user_id, provider)] = (
                latest_message_id,
                deepcopy(payload),
            )

    def reset(self) -> None:
        """記録されている全履歴・日次カウンタ・会話キャッシュをクリアする（主にテスト用）。"""
        with self._lock:
            self._requests.clear()
            self._daily_user_counts.clear()
            self._daily_global_counts.clear()
            self._conversation_cache.clear()


# アプリ全体で共有するAI分析レートリミッター
ai_rate_limiter = SlidingWindowRateLimiter()
