"""
インメモリ失効JWTトークン管理モジュール（app/core/token_store.py）

【このファイルの役割】
- 新DB仕様（t_revoked_token テーブルなし）に完全準拠するため、
  ログアウト・退会時に無効化されたJWTの jti（固有ID）をスレッドセーフなインメモリストアで管理する。
- 有効期限（expires_at）が過ぎたエントリは自動的にクリーンアップする。
"""

from datetime import datetime, timezone
from threading import Lock


class RevokedTokenStore:
    """ログアウト・退会済みJWTの jti を管理するスレッドセーフなインメモリストア"""

    def __init__(self) -> None:
        self._tokens: dict[str, datetime] = {}
        self._lock = Lock()

    def _prune_expired(self, now: datetime) -> None:
        expired = [jti for jti, exp in self._tokens.items() if exp <= now]
        for jti in expired:
            del self._tokens[jti]

    def revoke(self, jti: str, expires_at: datetime) -> None:
        """指定された jti を有効期限まで失効済みとして登録する。"""
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with self._lock:
            self._prune_expired(now)
            self._tokens[jti] = expires_at

    def is_revoked(self, jti: str) -> bool:
        """指定された jti が失効済みかどうかを返す。"""
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with self._lock:
            self._prune_expired(now)
            return jti in self._tokens

    def reset(self) -> None:
        """登録済みの失効トークンを全消去する（主にテスト用）。"""
        with self._lock:
            self._tokens.clear()


# アプリ全体で共有する失効トークンストア
revoked_token_store = RevokedTokenStore()
