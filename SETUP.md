# 環境構築・DB接続・起動ガイド（こころのめぇ～る便）

前半に**最短で動かせるクイックスタート（簡潔版）**、後半に**各コマンドの役割・全環境変数の説明・トラブルシューティング（詳細版）**をまとめています。

---

## ⚡ クイックスタート（簡潔版）

### 初回セットアップ（最短6ステップ・Windows PowerShell）

> 前提：**Python 3.13**・**MySQL 8.x（起動済み）**・**Git**・**VS Code（Live Server）** が入っていること。

```powershell
# 1. リポジトリ取得 & backend ブランチへ移動
git clone https://github.com/HEW-Tameshi/hew-sakuhin.git
cd hew-sakuhin
git checkout backend

# 2. 仮想環境を作成・有効化して依存パッケージを導入
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m pip install -r requirements-test.txt

# 3. 環境変数ファイルを作成（作成後、DB_USER / DB_PASSWORD / JWT_SECRET_KEY を記入）
Copy-Item backend/.env.example backend/.env
python -c "import secrets; print(secrets.token_hex(32))"
```

4. **MySQL でDBを2つ作成**（`mysql -u root -p` でログインして実行）
   ```sql
   CREATE DATABASE IF NOT EXISTS kokoro_mail CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE DATABASE IF NOT EXISTS kokoro_mail_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```
   - SQL ダンプがある場合：`Get-Content -Encoding UTF8 .\hew_1.sql | mysql -u root -p kokoro_mail`
   - テストも実行する場合は `backend/.env.test` も作成（`DB_NAME=kokoro_mail_test` と MySQL のユーザー/パスワードを記載）

5. **DB接続確認 & バックエンド起動**
   ```powershell
   cd backend
   python check_db.py
   uvicorn main:app --reload
   ```
   - 確認用 Swagger UI：`http://127.0.0.1:8000/docs`

6. **フロントエンド起動**
   - VS Code で `index.html` または `login.html` を開き、右下の **Go Live**（ポート `5501`）をクリック
   - URL：`http://127.0.0.1:5501/login.html` / `http://127.0.0.1:5501/index.html`

---

### 2回目以降の普段の起動＆テスト

```powershell
# バックエンド起動（プロジェクトルートから）
.\.venv\Scripts\Activate.ps1
cd backend
uvicorn main:app --reload

# フロントエンド（Live Server の代わりにコマンドで起動したい場合・別ターミナルで実行）
python -m http.server 5501

# 自動テスト全件実行（プロジェクトルートで実行）
pytest
```

### 実行コマンドまとめ（早見表）

| 場面 | 実行場所 | コマンド |
| :--- | :--- | :--- |
| リポジトリ取得 | 任意のフォルダ | `git clone https://github.com/HEW-Tameshi/hew-sakuhin.git` |
| ブランチ切替・最新化 | ルート | `git checkout backend` / `git pull origin backend` |
| 仮想環境の作成（初回） | ルート | `py -m venv .venv` |
| スクリプト実行許可（初回） | ルート | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| 仮想環境の有効化 | ルート | `.\.venv\Scripts\Activate.ps1` |
| 依存パッケージ導入・更新 | ルート | `python -m pip install -r backend/requirements.txt` |
| テスト互換パッケージ導入 | ルート | `python -m pip install -r requirements-test.txt` |
| `.env` 雛形コピー | ルート | `Copy-Item backend/.env.example backend/.env` |
| JWT 秘密鍵生成 | ルート | `python -c "import secrets; print(secrets.token_hex(32))"` |
| MySQL ログイン | どこでも | `mysql -u root -p` |
| SQL ダンプ投入 | ルート | `Get-Content -Encoding UTF8 .\hew_1.sql \| mysql -u root -p kokoro_mail` |
| DB 接続確認 | `backend/` | `python check_db.py` |
| バックエンド起動 | `backend/` | `uvicorn main:app --reload` |
| フロント簡易起動 | ルート | `python -m http.server 5501` |
| 自動テスト全件実行 | ルート | `pytest` |
| 単体テスト実行 | ルート | `pytest backend/tests/test_users_api.py` |
| HTML / CSS チェック | ルート | `npx --yes htmlhint "**/*.html"` / `npx --yes stylelint "css/**/*.css"` |
| JS 構文チェック | ルート | `Get-ChildItem js -Filter *.js \| ForEach-Object { node --check $_.FullName }` |
| Python 構文チェック | ルート | `python -m compileall -q backend/app backend/main.py` |

> 詳しいコマンドの役割・テーブル自動生成・`.env` の全設定項目・エラー対処法は下の詳細ガイドを参照してください。

---

## 📖 詳細ガイド

- [1. 事前に必要なツール](#1-事前に必要なツール)
- [2. リポジトリの取得とフォルダ構成](#2-リポジトリの取得とフォルダ構成)
- [3. Python 仮想環境の作成と依存パッケージのインストール](#3-python-仮想環境の作成と依存パッケージのインストール)
- [4. MySQL データベース構築](#4-mysql-データベース構築)
- [5. 環境変数ファイル（.env / .env.test）の設定](#5-環境変数ファイルenv--envtestの設定)
- [6. DB接続の疎通確認](#6-db接続の疎通確認)
- [7. アプリケーションの起動方法](#7-アプリケーションの起動方法)
- [8. 自動テスト（pytest）と静的チェック](#8-自動テストpytestと静的チェック)
- [9. よくあるエラーと対処法](#9-よくあるエラーと対処法)

---

## 1. 事前に必要なツール

| ツール | 推奨バージョン | 用途 |
| :--- | :--- | :--- |
| **Python** | 3.13.x | FastAPI バックエンド実行・pytest テスト実行 |
| **MySQL** | 8.x（MariaDB / XAMPP 同梱 MySQL でも可） | 開発用DB（`kokoro_mail`）・テスト用DB（`kokoro_mail_test`） |
| **Git** | 最新版 | リポジトリ取得・ブランチ管理 |
| **VS Code + Live Server** | 拡張機能「Live Server (Ritwick Dey)」 | フロントエンド HTML/CSS/JS のローカル配信（ポート `5501`） |
| **Node.js**（任意） | 22.x | `node --check`・`htmlhint`・`stylelint` による静的チェック |

### インストール済みバージョンの確認コマンド（PowerShell）

```powershell
py --version
git --version
mysql --version
node --version
```

| コマンド | 役割 |
| :--- | :--- |
| `py --version` | Windows に導入されている Python のバージョンを確認する |
| `git --version` | Git がコマンドラインから利用できるか確認する |
| `mysql --version` | MySQL クライアントに PATH が通っているか確認する（※XAMPP の場合は `C:\xampp\mysql\bin\mysql.exe` を使用） |
| `node --version` | Node.js（構文チェック・Lint 用）の導入状況を確認する |

---

## 2. リポジトリの取得とフォルダ構成

### リポジトリのクローンとブランチ切り替え

```powershell
git clone https://github.com/HEW-Tameshi/hew-sakuhin.git
cd hew-sakuhin
git checkout backend
git pull origin backend
```

| コマンド | 役割 |
| :--- | :--- |
| `git clone ...` | GitHub からプロジェクト一式をローカルPCへ複製する |
| `cd hew-sakuhin` | クローンしたプロジェクトのルートディレクトリへ移動する |
| `git checkout backend` | バックエンド実装と最新フロントエンドが揃った `backend` ブランチへ切り替える |
| `git pull origin backend` | リモートの最新コミットを取り込む |

### 主なディレクトリ構成

```text
プロジェクトルート/
├── index.html, login.html, post.html, chat-room.html ...  # フロントエンド各画面
├── css/                    # 画面別スタイルシート
├── js/                     # 画面別スクリプト（login.js 等）
├── images/                 # UI・キャラクター画像
├── .vscode/settings.json   # Live Server ポート設定（5501）
├── pytest.ini              # ルートから pytest を実行するための設定
├── requirements.txt        # CI チェック用（Flask / ruff / pytest）
├── requirements-test.txt   # TestClient 互換用（httpx2）
├── .venv/                  # Python 仮想環境（※Git管理外・自分で作成）
└── backend/
    ├── main.py             # FastAPI アプリ本体（エントリーポイント）
    ├── check_db.py         # 開発用DBの接続確認スクリプト
    ├── requirements.txt    # バックエンド本体の依存パッケージ一覧
    ├── .env.example        # 環境変数のテンプレート
    ├── .env                # 開発用の秘密設定（※Git管理外・自分で作成）
    ├── .env.test           # テストDB用の秘密設定（※Git管理外・自分で作成）
    ├── uploads/            # アップロードされたプロフィール画像保存先（※Git管理外）
    ├── app/                # 各機能モジュール（users, post, purchases, chats, calls, reviews, ai_analysis, points, notifications, ranks, penalties, core）
    └── tests/              # pytest 自動テスト一式
```

---

## 3. Python 仮想環境の作成と依存パッケージのインストール

プロジェクト専用の Python 環境（`.venv`）を作り、PC本体の Python 環境を汚さずに必要なライブラリをインストールします。

### 実行コマンド（プロジェクトルートで実行）

```powershell
# 1. Python 仮想環境（.venv）を作成
py -m venv .venv

# 2. PowerShell で仮想環境を有効化（初回のみ実行ポリシー許可が必要な場合あり）
.\.venv\Scripts\Activate.ps1

# 3. バックエンド本体の依存パッケージをインストール
python -m pip install -r backend/requirements.txt

# 4. 自動テスト用（Starlette TestClient 互換）のパッケージをインストール
python -m pip install -r requirements-test.txt
```

> **初回に `Activate.ps1` が「スクリプトの実行が無効」エラーになる場合**
> 以下のコマンドを1回だけ実行してから、再度 `.\.venv\Scripts\Activate.ps1` を実行してください。
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```

| コマンド | 役割 |
| :--- | :--- |
| `py -m venv .venv` | プロジェクト直下に独立した Python 仮想環境 `.venv` フォルダを作成する |
| `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` | 現在の Windows ユーザーに対してローカル PowerShell スクリプトの実行を許可する |
| `.\.venv\Scripts\Activate.ps1` | 仮想環境を有効化し、以降の `python` / `pip` / `uvicorn` / `pytest` が `.venv` 内のものを使うように切り替える（プロンプト先頭に `(.venv)` が表示される） |
| `python -m pip install -r backend/requirements.txt` | FastAPI・Uvicorn・SQLAlchemy・PyMySQL・PyJWT・argon2・httpx・python-multipart・pytest 等、バックエンド動作に必要なパッケージを一括導入する |
| `python -m pip install -r requirements-test.txt` | テスト実行時の Starlette `TestClient` 互換パッケージ（`httpx2`）を導入する |

> **注意：`requirements.txt` が2つあります**
> - `backend/requirements.txt` … **バックエンド開発・起動に必須**のパッケージ一覧
> - ルートの `requirements.txt` … GitHub Actions の CI チェック用（`Flask`, `ruff`, `pytest`）
>
> `git pull` で新しいパッケージが追加された場合も、`python -m pip install -r backend/requirements.txt` を再実行すれば最新化できます。

---

## 4. MySQL データベース構築

このプロジェクトでは誤操作によるデータ消失を防ぐため、以下の **2つのデータベース** を分けて使用します。

- **開発用DB**: `kokoro_mail`（アプリ起動・画面確認用）
- **テスト用DB**: `kokoro_mail_test`（`pytest` 専用・コード側で名前を厳密チェック）

### 4-1. MySQL サーバーの起動確認

- **MySQL Installer 版**: Windows の「サービス」から `MySQL80`（または `MySQL`）が「実行中」になっていることを確認（PowerShell 管理者権限なら `Start-Service MySQL80`）
- **XAMPP 版**: XAMPP Control Panel で **MySQL** の `Start` をクリック

### 4-2. データベース作成（MySQL へログインして実行）

```powershell
mysql -u root -p
```

パスワード入力後、`mysql>` プロンプトで以下を実行します。

```sql
CREATE DATABASE IF NOT EXISTS kokoro_mail
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE DATABASE IF NOT EXISTS kokoro_mail_test
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

SHOW DATABASES;
EXIT;
```

| コマンド / SQL | 役割 |
| :--- | :--- |
| `mysql -u root -p` | MySQL に `root` ユーザー（パスワード入力あり）でログインする |
| `CREATE DATABASE IF NOT EXISTS ...` | 絵文字や日本語を正しく扱える `utf8mb4` 文字コードで開発用・テスト用の2つのDBを作成する |
| `SHOW DATABASES;` | `kokoro_mail` と `kokoro_mail_test` が作成されたか確認する |

### 4-3. テーブル作成と初期マスタ投入（全18テーブル）

#### 方法A：チーム共有の SQL ダンプ（例：`hew_1.sql`）をインポートする場合（推奨）

SQL ダンプファイルが手元にある場合は、PowerShell から以下を実行して開発用DBへテーブルと初期データを一括投入します。

```powershell
# 開発用DB（kokoro_mail）へ SQL ダンプをインポート
Get-Content -Encoding UTF8 .\hew_1.sql | mysql -u root -p kokoro_mail
```

> **補足**: Windows PowerShell 5.1 では `<` リダイレクトが使えないため、`Get-Content ... | mysql ...` を使います（コマンドプロンプト `cmd.exe` の場合は `mysql -u root -p kokoro_mail < hew_1.sql` が使えます）。

#### 方法B：SQLAlchemy モデルから全18テーブルを自動生成する場合

SQL ダンプが手元にない場合は、バックエンドの ORM モデルから開発用DB・テスト用DBへ全18テーブルを作成できます（手順5の `.env` 作成後に実行）。

```powershell
# backend/ ディレクトリ内で実行（仮想環境有効化済み）
cd backend
python -c "from app.core.database import engine; import app.users.models, app.post.models, app.purchases.models, app.chats.models, app.calls.models, app.reviews.models, app.ai_analysis.models, app.points.models, app.notifications.models, app.penalties.models; app.users.models.Base.metadata.create_all(bind=engine); print('全18テーブル作成完了')"
```

続けて、感情カテゴリマスタ（`m_emotion_category`）の必須4件を MySQL で投入します。

```sql
USE kokoro_mail;
INSERT IGNORE INTO m_emotion_category (category_code, category_name) VALUES
  ('E01', '喜'),
  ('E02', '怒'),
  ('E03', '哀'),
  ('E04', '楽');

USE kokoro_mail_test;
INSERT IGNORE INTO m_emotion_category (category_code, category_name) VALUES
  ('E01', '喜'),
  ('E02', '怒'),
  ('E03', '哀'),
  ('E04', '楽');
```

| コマンド / 処理 | 役割 |
| :--- | :--- |
| `Base.metadata.create_all(bind=engine)` | SQLAlchemy に定義されている全18テーブルを MySQL 上に自動作成する（既存テーブルはスキップ） |
| `INSERT IGNORE INTO m_emotion_category ...` | 出品APIで参照する感情マスタ（喜・怒・哀・楽）を重複エラーなしで登録する |

#### 参考：現行DBの全18テーブル構成

| 分類 | テーブル名 |
| :--- | :--- |
| マスタ（4） | `m_user`, `m_profile`, `m_member_rank`, `m_emotion_category` |
| 出品・取引（3） | `t_emotion_letter`, `t_letter_purchase`, `t_matching` |
| チャット・通話（3） | `t_chat`, `t_message`, `t_call` |
| レビュー・AI（3） | `t_review`, `t_tip`, `t_ai_analysis` |
| ポイント・決済（3） | `t_payment`, `t_point_history`, `t_subscription` |
| 通知・通報/制裁（2） | `t_notification`, `t_penalty` |

---

## 5. 環境変数ファイル（`.env` / `.env.test`）の設定

接続パスワードや API キーなどの機密情報は Git には含めず、各自のローカル環境に `.env` と `.env.test` を作成します。
※ バックエンドは `backend/.env` を優先し、無ければルート直下の `.env` を自動で読み込みます（`.env.test` も同様）。

### 5-1. 開発用 `.env` の作成

```powershell
# テンプレートをコピーして backend/.env を作成
Copy-Item backend/.env.example backend/.env

# JWT署名用のランダム秘密鍵（64文字の16進文字列）を生成
python -c "import secrets; print(secrets.token_hex(32))"
```

| コマンド | 役割 |
| :--- | :--- |
| `Copy-Item backend/.env.example backend/.env` | サンプル設定をコピーしてローカル専用の設定ファイルを作成する |
| `python -c "import secrets; print(secrets.token_hex(32))"` | 推測困難な JWT 署名用秘密鍵を生成する（出力された文字列を `JWT_SECRET_KEY=` に貼り付ける） |

### 5-2. `backend/.env` の設定項目一覧

#### 必須項目（起動に必ず必要）

| 変数名 | 設定例 | 役割 |
| :--- | :--- | :--- |
| `DB_HOST` | `localhost` | MySQL サーバーのホスト名 |
| `DB_PORT` | `3306` | MySQL サーバーのポート番号 |
| `DB_NAME` | `kokoro_mail` | 開発用データベース名 |
| `DB_USER` | `root` | MySQL 接続ユーザー名 |
| `DB_PASSWORD` | `（自分のMySQLパスワード）` | MySQL 接続パスワード（空パスワード環境なら空欄） |
| `JWT_SECRET_KEY` | `（上記コマンドで生成した文字列）` | ログイン認証トークン（JWT）の署名秘密鍵 |

#### 任意・機能別項目（使う機能に合わせて設定）

| 変数名 | 既定値 / 例 | 役割 |
| :--- | :--- | :--- |
| `JWT_EXPIRE_MINUTES` | `30` | JWT アクセストークンの有効期限（分） |
| `GOOGLE_CLIENT_ID` | 空欄 | Google ログイン/登録を使う場合の Google OAuth クライアントID |
| `AI_PROVIDER` | `gemini` | AI感情分析の既定プロバイダー（`gemini` または `openai`） |
| `GEMINI_API_KEY` | 空欄 | Gemini API で AI 分析を行う場合の API キー |
| `GEMINI_MODEL` | `gemini-4-hydrogen` | 使用する Gemini モデル名 |
| `OPENAI_API_KEY` | 空欄 | OpenAI API で AI 分析を行う場合の API キー |
| `OPENAI_MODEL` | `gpt-4o-mini` | 使用する OpenAI モデル名 |
| `AI_ANALYSIS_ENABLED` | `true` | `false` にすると AI 分析 API を緊急停止できるスイッチ |
| `AI_FREE_DAILY_LIMIT` / `AI_SUB_DAILY_LIMIT` | `3` / `30` | 無料会員／プレミアムサブスク会員の1日あたり AI 分析無料枠 |
| `AI_SUB_EXTRA_POINT_COST` | `10` | サブスク会員が無料枠超過後に追加分析するときの消費ポイント |
| `AI_RATE_LIMIT_MAX_REQUESTS` / `WINDOW_SECONDS` | `5` / `60` | AI 分析の短時間連打制限（60秒に5回まで） |
| `AI_GLOBAL_DAILY_LIMIT` | `1000` | サーバー全体の1日あたり AI 分析上限（コスト暴走防止） |
| `AUTH_REGISTER_RATE_LIMIT_*` / `AUTH_LOGIN_RATE_LIMIT_*` | `10回/3600秒` など | IP別の新規登録・ログイン失敗回数制限（ボット・総当たり対策） |
| `TRUST_SCORE_*` | `100` / `70` / `40` / `0` | 品性値の初期値・AI制限・機能制限・運営BAN審査通知の閾値 |
| `ADMIN_API_KEY` | 空欄 | 運営手動 BAN/解除 API（`X-Admin-Key` ヘッダー）の認証キー |
| `ADMIN_USER_CODES` | 空欄（例：`M000001`） | BAN 審査通知を受け取る運営アカウントの会員コード（カンマ区切り） |
| `CORS_ORIGINS` | `http://127.0.0.1:5501,...` | フロントエンドから API 呼び出しを許可するオリジン一覧（カンマ区切り） |

### 5-3. テスト用 `backend/.env.test` の作成

`backend/.env.test` を新規作成し、以下を記入します（`DB_NAME` は必ず `kokoro_mail_test` にしてください）。

```env
DB_HOST=localhost
DB_PORT=3306
DB_NAME=kokoro_mail_test
DB_USER=root
DB_PASSWORD=（自分のMySQLパスワード）
```

> **セキュリティ注意**
> `.env` と `.env.test` にはパスワードや API キーが入るため、**絶対に `git add` / コミット・プッシュしないでください**。コミット前に必ず `git status` で `.env` がステージに含まれていないことを確認してください。

---

## 6. DB接続の疎通確認

アプリを起動する前に、Python から MySQL へ正しく接続できるか確認します。

```powershell
# backend/ ディレクトリへ移動して実行（仮想環境有効化済み）
cd backend
python check_db.py
```

### 正常時の出力例

```text
接続成功: kokoro_mail
m_user: 存在
m_profile: 存在
m_member_rank: 存在
```

### テスト用DBの接続確認（任意）

```powershell
python -c "from app.core.database_test import verify_test_database; verify_test_database()"
```

| コマンド | 役割 |
| :--- | :--- |
| `python check_db.py` | `.env` の設定で `kokoro_mail` に接続し、基本テーブル（`m_user`, `m_profile`, `m_member_rank`）の存在を確認する |
| `verify_test_database()` | `.env.test` の接続先が確実に `kokoro_mail_test` であることを検証する |

---

## 7. アプリケーションの起動方法

開発時は **バックエンド（FastAPI: ポート 8000）** と **フロントエンド（Live Server 等: ポート 5501）** の2つを起動します。

### 7-1. バックエンド（FastAPI）の起動

```powershell
# 仮想環境を有効化していない場合は先にルートで有効化
.\.venv\Scripts\Activate.ps1

# backend/ へ移動して開発サーバーを起動
cd backend
uvicorn main:app --reload
```

※ 仮想環境を有効化せずに1行で起動したい場合（`backend/` 内で実行）：
```powershell
..\.venv\Scripts\uvicorn.exe main:app --reload
```

| コマンド / オプション | 役割 |
| :--- | :--- |
| `uvicorn main:app` | `backend/main.py` 内の FastAPI インスタンス `app` を `http://127.0.0.1:8000` で起動する |
| `--reload` | Python コードを保存するたびにサーバーを自動で再起動する（開発用） |

#### バックエンド起動確認 URL
- **稼働確認**: `http://127.0.0.1:8000/`（`{"message": "CtoC Backend API is running"}` が返る）
- **ヘルスチェック**: `http://127.0.0.1:8000/health`（`{"status": "ok"}` が返る）
- **API仕様書（Swagger UI）**: `http://127.0.0.1:8000/docs`（ブラウザ上から全 API の一覧確認・実行テストが可能）
- **プロフィール画像配信**: `http://127.0.0.1:8000/uploads/avatars/<ファイル名>`

### 7-2. フロントエンドの起動

> **重要**: HTML をエクスプローラーからダブルクリック（`file://`）で開くと、ブラウザのセキュリティ制限により API 通信（`fetch` / CORS）が失敗します。必ずローカル Web サーバー経由で開いてください。

#### 方法A：VS Code Live Server（推奨）
1. VS Code でプロジェクトルートを開く（`.vscode/settings.json` によりポート `5501` が自動設定済み）
2. `index.html` または `login.html` を開き、画面右下の **Go Live** をクリック
3. ブラウザで以下を開く
   - ホーム画面：`http://127.0.0.1:5501/index.html`
   - ログイン・新規登録画面：`http://127.0.0.1:5501/login.html`
   - チャット画面：`http://127.0.0.1:5501/chat-room.html`（残り時間指定例：`?minutes=15`）

#### 方法B：Python の簡易 HTTP サーバーを使う場合（Live Server が無い環境）

別ターミナルを開き、プロジェクトルートで実行します。

```powershell
python -m http.server 5501
```

| コマンド | 役割 |
| :--- | :--- |
| `python -m http.server 5501` | 現在のフォルダを `http://127.0.0.1:5501` で静的配信する簡易 Web サーバーを起動する（終了は `Ctrl + C`） |

#### フロント ⇔ バックエンド接続確認（ログイン画面）
1. バックエンド（`8000`）とフロントエンド（`5501`）の両方を起動する
2. `http://127.0.0.1:5501/login.html` を開く
3. 「新規登録」からアカウント作成（パスワードは8文字以上・半角英字と数字を各1文字以上）すると、自動でログインして `index.html` へ遷移し、ブラウザの `localStorage` に `access_token` と `current_user` が保存されます

---

## 8. 自動テスト（pytest）と静的チェック

### 8-1. バックエンド自動テスト（pytest）

テストは必ずテスト専用DB（`kokoro_mail_test`）に対して実行され、各テスト終了後にそのテストで作成した行だけを自動削除するため、開発用DB（`kokoro_mail`）のデータには影響しません。

```powershell
# プロジェクトルートで全テストを実行（仮想環境有効化済み）
pytest

# 詳細ログ付きで実行したい場合
pytest -v

# 特定のテストファイルだけ実行したい場合（例：会員設定・プロフ画像・公開プロフ）
pytest backend/tests/test_user_settings_api.py
```

| コマンド | 役割 |
| :--- | :--- |
| `pytest` | ルートの `pytest.ini` に従い `backend/tests/` 配下の全テスト（全54件）を実行する |
| `pytest -v` | テスト関数名ごとの成否（PASSED / FAILED）を1件ずつ詳細表示する |
| `pytest backend/tests/test_xxx.py` | 修正した機能に関するテストファイルだけ素早く実行する |

### 8-2. コード品質チェック（GitHub Actions CI 相当）

プッシュ前のセルフチェックとして、プロジェクトルートで以下を実行できます。

```powershell
# HTML 構文チェック
npx --yes htmlhint "**/*.html"

# CSS Lint チェック（.stylelintrc.json 準拠）
npx --yes stylelint "css/**/*.css"

# JavaScript 構文チェック（全ファイル）
Get-ChildItem js -Filter *.js | ForEach-Object { node --check $_.FullName }

# Python 構文コンパイルチェック
python -m compileall -q backend/app backend/main.py
```

| コマンド | 役割 |
| :--- | :--- |
| `npx --yes htmlhint "**/*.html"` | HTML の閉じタグ漏れや属性ミスを検出する |
| `npx --yes stylelint "css/**/*.css"` | CSS の空ブロック・不正カラーコード・プロパティ重複を検出する |
| `node --check <file>` | JavaScript ファイルの構文エラーを実行せずに検査する |
| `python -m compileall -q ...` | Python ファイルの構文エラー（SyntaxError）を一括検査する |

---

## 9. よくあるエラーと対処法

| 症状・エラーメッセージ | 主な原因 | 対処法 |
| :--- | :--- | :--- |
| `Activate.ps1` 実行時に「このシステムではスクリプトの実行が無効になっているため…」 | PowerShell の既定の実行ポリシー制限 | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を1回実行する |
| `Can't connect to MySQL server on 'localhost'` | MySQL サービスが停止している、またはポート番号が異なる | MySQL（または XAMPP の MySQL）を起動し、`.env` の `DB_HOST` / `DB_PORT` を確認する |
| `Access denied for user '...'@'localhost'` | `.env` / `.env.test` の `DB_USER` または `DB_PASSWORD` が誤っている | MySQL の実際のユーザー名・パスワードに合わせて修正する |
| `ModuleNotFoundError` / `Form data requires "python-multipart"` | 仮想環境が有効化されていない、または新規追加パッケージが未導入 | `.\.venv\Scripts\Activate.ps1` 後に `python -m pip install -r backend/requirements.txt` を実行する |
| `ValidationError: jwt_secret_key Field required` | `.env` が未作成、または `JWT_SECRET_KEY` が空欄 | `backend/.env` を作成し、`JWT_SECRET_KEY` にランダム文字列を設定する |
| ブラウザで「サーバーに接続できませんでした」または CORS エラー | `uvicorn` 未起動、`file://` で直接開いた、または許可外ポートを使用 | `uvicorn main:app --reload` を起動し、`http://127.0.0.1:5501/...` で開く。別ポートを使う場合は `.env` の `CORS_ORIGINS` に追加する |
| `RuntimeError: テスト専用DB以外への接続は禁止されています` | `.env.test` の `DB_NAME` が `kokoro_mail_test` になっていない | `backend/.env.test` に `DB_NAME=kokoro_mail_test` を正しく設定する |
| 画面を変更したのに古い画像やJSが表示される | ブラウザキャッシュが残っている | ブラウザで `Ctrl + Shift + R`（スーパーリロード）を実行する |
