"""
認証系エンドポイント用 IPベース レート制限モジュール（app/core/rate_limit.py）

【このファイルの役割】
- ボットによるアカウント大量作成（複垢によるAI制限回避）や、
  ログインのパスワード総当たり攻撃（ブルートフォース）を防ぐため、
  クライアントIP単位のスライディングウィンドウ方式レートリミッターを提供する。
- 上限超過時は AuthRateLimitError を送出し、ルーター側で HTTP 429 Too Many Requests を返す。
"""

from collections import defaultdict, deque
from threading import Lock
import time

from fastapi import Request


class AuthRateLimitError(RuntimeError):
    """認証APIのIP別レート制限を超過した場合の例外"""
    pass


def extract_client_ip(request: Request) -> str:
    """
    FastAPI の Request からクライアントIPアドレスを取得する。
    リバースプロキシ経由の場合は X-Forwarded-For の先頭IPを優先し、
    それ以外は request.client.host を返す。
    """
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        first_ip = forwarded_for.split(",")[0].strip()
        if first_ip:
            return first_ip

    if request.client and request.client.host:
        return request.client.host

    return "unknown"


class IPSlidingWindowRateLimiter:
    """IPアドレス（または任意の文字列キー）単位のスライディングウィンドウ方式レートリミッター"""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _prune(self, timestamps: deque[float], now: float, window_seconds: int) -> None:
        while timestamps and (now - timestamps[0]) >= window_seconds:
            timestamps.popleft()

    def check_and_record(
        self,
        key: str,
        max_requests: int,
        window_seconds: int,
        error_message: str,
    ) -> None:
        """
        直近ウィンドウ内の実行回数を確認し、上限未満なら今回の実行を記録する。
        上限に達している場合は AuthRateLimitError を送出する（新規会員登録API向け）。
        """
        now = time.monotonic()
        with self._lock:
            timestamps = self._hits[key]
            self._prune(timestamps, now, window_seconds)

            if len(timestamps) >= max_requests:
                raise AuthRateLimitError(error_message)

            timestamps.append(now)

    def check_only(
        self,
        key: str,
        max_requests: int,
        window_seconds: int,
        error_message: str,
    ) -> None:
        """
        直近ウィンドウ内の失敗回数のみを確認する（ログインAPIの認証前チェック向け）。
        上限に達している場合は AuthRateLimitError を送出する。
        """
        now = time.monotonic()
        with self._lock:
            timestamps = self._hits[key]
            self._prune(timestamps, now, window_seconds)

            if len(timestamps) >= max_requests:
                raise AuthRateLimitError(error_message)

    def record(self, key: str, window_seconds: int) -> None:
        """失敗イベントを1件記録する（ログイン認証失敗時向け）。"""
        now = time.monotonic()
        with self._lock:
            timestamps = self._hits[key]
            self._prune(timestamps, now, window_seconds)
            timestamps.append(now)

    def reset(self) -> None:
        """記録されている全履歴をクリアする（主にテスト用）。"""
        with self._lock:
            self._hits.clear()


# アプリ全体で共有する認証レートリミッター（新規登録用 / ログイン失敗用）
register_rate_limiter = IPSlidingWindowRateLimiter()
login_failure_rate_limiter = IPSlidingWindowRateLimiter()
