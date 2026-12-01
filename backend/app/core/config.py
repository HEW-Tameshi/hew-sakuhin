"""
アプリケーション設定管理モジュール（app/core/config.py）

【このファイルの役割】
- .env ファイルから JWT（アクセストークン）設定、Google OAuth クライアントID、
  Gemini API キー・モデル名、および CORS 許可オリジン一覧を読み込む。
- pydantic-settings を使用して、環境変数の型チェックや初期値設定を自動で行う。
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ フォルダとプロジェクトルート（c2c-backend/）のパスを取得
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """アプリケーション全体で使用する設定クラス"""

    # JWTの署名に使う秘密鍵（.envのJWT_SECRET_KEYから読み込む必須項目）
    jwt_secret_key: str

    # JWTアクセストークンの有効期限（分単位、デフォルトは30分）
    jwt_expire_minutes: int = 30

    # Google認証（Google Identity Services）のクライアントID（任意）
    google_client_id: str | None = None

    # AI分析で使用する既定プロバイダー（"gemini" または "openai"）
    ai_provider: str = "gemini"

    # AI分析機能で使用する Gemini API キー（.envのGEMINI_API_KEYから読み込む）
    gemini_api_key: str | None = None

    # 使用する Gemini モデル名（デフォルト: gemini-4-hydrogen）
    gemini_model: str = "gemini-4-hydrogen"

    # AI分析機能で使用する OpenAI API キー（.envのOPENAI_API_KEYから読み込む）
    openai_api_key: str | None = None

    # 使用する OpenAI モデル名（デフォルト: gpt-4o-mini）
    openai_model: str = "gpt-4o-mini"

    # AI分析の緊急停止スイッチ（False にすると全AI分析APIが 503 で停止）
    ai_analysis_enabled: bool = True

    # AI分析の短時間連打制限（1ユーザーあたりの許可回数と集計ウィンドウ秒数）
    ai_rate_limit_max_requests: int = 5
    ai_rate_limit_window_seconds: int = 60

    # AI分析の1日あたり利用枠（無料会員 / プレミアムサブスク会員）
    ai_free_daily_limit: int = 3
    ai_sub_daily_limit: int = 30

    # サブスク会員が1日無料枠を超過した際の追加1回あたり消費ポイント
    ai_sub_extra_point_cost: int = 10

    # サーバー全体での1日あたりAI分析上限（分散ボット攻撃時の緊急ブレーカー）
    ai_global_daily_limit: int = 1000

    # トークン爆弾対策：会話分析でGeminiへ送信する最大メッセージ件数と最大文字数
    ai_max_conversation_messages: int = 50
    ai_max_conversation_chars: int = 4000

    # 認証エンドポイントのIP別レート制限（ボットによる複垢量産・パスワード総当たり対策）
    auth_register_rate_limit_max_requests: int = 10
    auth_register_rate_limit_window_seconds: int = 3600
    auth_login_rate_limit_max_requests: int = 10
    auth_login_rate_limit_window_seconds: int = 300

    # 品性値（マナースコア）と自動制限・運営BAN審査通知の閾値設定
    trust_score_initial: int = 100
    trust_score_ai_restrict_threshold: int = 70
    trust_score_feature_restrict_threshold: int = 40
    trust_score_ban_threshold: int = 0

    # 運営（管理者）専用APIの認証キー（X-Admin-Key ヘッダーで検証）
    admin_api_key: str | None = None

    # BAN審査通知を受け取る運営アカウントの user_code 一覧（カンマ区切り、例: M000001）
    admin_user_codes: str = ""

    @property
    def admin_user_codes_list(self) -> list[str]:
        """カンマ区切りの admin_user_codes を配列に変換して返す。"""
        return [code.strip() for code in self.admin_user_codes.split(",") if code.strip()]

    # CORS で許可するフロントエンドのオリジン一覧（カンマ区切り、VS Code Live Server 5501/5500 等を標準許可）
    cors_origins: str = (
        "http://127.0.0.1:5501,"
        "http://localhost:5501,"
        "http://127.0.0.1:5500,"
        "http://localhost:5500,"
        "http://127.0.0.1:3000,"
        "http://localhost:3000"
    )

    @property
    def cors_origins_list(self) -> list[str]:
        """カンマ区切りの cors_origins を配列に変換して返す。"""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    # .envファイルの読み込み設定（backend/.env または c2c-backend/.env を参照）
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env", ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",  # DB接続設定など、このクラスに定義されていない変数は無視する
    )


# 設定インスタンスを生成（他ファイルから settings.xxx として参照する）
settings = Settings()
