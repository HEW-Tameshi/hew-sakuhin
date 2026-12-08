const authTitle = document.getElementById('authTitle');
const authContainer = document.querySelector('.login-container');
const authDivider = document.getElementById('authDivider');
const googleAuthBtn = document.getElementById('googleAuthBtn');
const stepDescription = document.getElementById('stepDescription');
const usernameGroup = document.getElementById('usernameGroup');
const regUsername = document.getElementById('regUsername');
const emailGroup = document.getElementById('emailGroup');
const email = document.getElementById('email');
const passwordGroup = document.getElementById('passwordGroup');
const passwordConfirmGroup = document.getElementById('passwordConfirmGroup');
const passwordConfirm = document.getElementById('passwordConfirm');

const emailForm = document.getElementById('emailForm');
const password = document.getElementById('password');
const togglePassword = document.getElementById('togglePassword');
const eyeClosed = togglePassword.querySelector('.eye-closed');
const eyeOpen = togglePassword.querySelector('.eye-open');

const authError = document.getElementById('authError');
const submitBtn = document.getElementById('submitBtn');
const forgotArea = document.getElementById('forgotArea');
const forgotPwd = document.getElementById('forgotPwd');
const backStepBtn = document.getElementById('backStepBtn');

const navText = document.getElementById('navText');
const toggleModeBtn = document.getElementById('toggleModeBtn');
const googleBtnText = document.getElementById('googleBtnText');

// バックエンドAPIのベースURL（既定はFastAPIのローカル開発ポート8000）
const API_BASE_URL = (
    window.API_BASE_URL ||
    localStorage.getItem('api_base_url') ||
    (window.location.hostname === 'localhost' ? 'http://localhost:8000' : 'http://127.0.0.1:8000')
).replace(/\/+$/, '');

let authMode = 'login';
let isSubmitting = false;

// エラーメッセージの表示・クリア
function showError(message) {
    if (!authError) return;
    authError.textContent = message;
    authError.classList.remove('hidden');
}

function clearError() {
    if (!authError) return;
    authError.textContent = '';
    authError.classList.add('hidden');
}

// 通信中のボタン制御
function setSubmitting(submitting) {
    isSubmitting = submitting;
    submitBtn.disabled = submitting;
    toggleModeBtn.disabled = submitting;
    backStepBtn.disabled = submitting;
    googleAuthBtn.disabled = submitting;

    if (submitting) {
        submitBtn.textContent = authMode === 'login' ? 'ログイン中...' : '登録中...';
    } else {
        submitBtn.textContent = authMode === 'login'
            ? 'ログイン'
            : authMode === 'register-step1'
                ? '次へ'
                : 'アカウントを作成';
    }
}

// FastAPI のエラーレスポンスから日本語メッセージを抽出
function extractErrorMessage(data, fallbackMessage) {
    if (!data) return fallbackMessage;

    if (typeof data.detail === 'string' && data.detail.trim() !== '') {
        return data.detail;
    }

    if (Array.isArray(data.detail) && data.detail.length > 0) {
        const first = data.detail[0];
        if (first && typeof first.msg === 'string') {
            return first.msg.replace(/^Value error,\s*/i, '');
        }
    }

    return fallbackMessage;
}

// ログイン成功時にトークンとユーザー情報を保存
function saveAuthSession(authData) {
    localStorage.setItem('access_token', authData.access_token);
    localStorage.setItem('token_type', authData.token_type || 'bearer');
    localStorage.setItem(
        'current_user',
        JSON.stringify({
            user_code: authData.user_code,
            profile_id: authData.profile_id,
            email: authData.email,
            nickname: authData.nickname,
            profile_image: authData.profile_image || null,
            user_point: authData.user_point ?? 0,
        })
    );
}

// バックエンドAPIへJSONをPOST送信
async function postJson(path, payload) {
    let response;
    try {
        response = await fetch(`${API_BASE_URL}${path}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(payload),
        });
    } catch (_networkError) {
        throw new Error('サーバーに接続できませんでした。バックエンド（FastAPI）が起動しているか確認してください。');
    }

    let data = null;
    try {
        data = await response.json();
    } catch (_parseError) {
        data = null;
    }

    if (!response.ok) {
        const fallback = response.status === 401
            ? 'メールアドレスまたはパスワードが正しくありません。'
            : response.status === 403
                ? 'このアカウントは現在ご利用いただけません。'
                : response.status === 409
                    ? 'このメールアドレスはすでに登録されています。'
                    : response.status === 429
                        ? '短時間にアクセスが集中しています。しばらく待ってから再度お試しください。'
                        : '処理に失敗しました。入力内容を確認してください。';
        throw new Error(extractErrorMessage(data, fallback));
    }

    return data;
}

// 入力欄の表示・非表示
function setField(group, input, visible) {
    group.classList.toggle('hidden', !visible);
    input.disabled = !visible;
    input.required = visible;
}

// ログイン・新規登録の状態を切り替える
function setAuthMode(mode) {
    authMode = mode;
    clearError();

    const isLogin = mode === 'login';
    const isStep1 = mode === 'register-step1';
    const isStep2 = mode === 'register-step2';

    authContainer.dataset.mode = mode;
    authTitle.textContent = isLogin ? 'ログイン' : '新規登録';

    setField(usernameGroup, regUsername, isStep1);
    setField(emailGroup, email, isLogin || isStep1);
    setField(passwordGroup, password, isLogin || isStep2);
    setField(passwordConfirmGroup, passwordConfirm, isStep2);

    googleAuthBtn.classList.toggle('hidden', isStep2);
    authDivider.classList.toggle('hidden', isStep2);
    forgotArea.classList.toggle('hidden', !isLogin);
    stepDescription.classList.toggle('hidden', !isStep2);
    backStepBtn.classList.toggle('hidden', !isStep2);

    googleBtnText.textContent = isLogin
        ? 'Googleで続ける'
        : 'Googleで登録';
    submitBtn.textContent = isLogin
        ? 'ログイン'
        : isStep1
            ? '次へ'
            : 'アカウントを作成';
    navText.textContent = isLogin
        ? 'アカウントをお持ちでない方は'
        : 'すでにアカウントをお持ちの方は';
    toggleModeBtn.textContent = isLogin ? '新規登録' : 'ログイン';
    password.autocomplete = isLogin ? 'current-password' : 'new-password';

    password.setCustomValidity('');
    passwordConfirm.setCustomValidity('');
    password.type = 'password';
    eyeClosed.classList.remove('hidden');
    eyeOpen.classList.add('hidden');
    togglePassword.setAttribute('aria-label', 'パスワードを表示');
}

// 下部の切り替え
toggleModeBtn.addEventListener('click', function () {
    if (isSubmitting) return;
    password.value = '';
    passwordConfirm.value = '';

    if (authMode === 'login') {
        setAuthMode('register-step1');
    } else {
        setAuthMode('login');
    }
});

// 新規登録の入力画面に戻る
backStepBtn.addEventListener('click', function () {
    if (isSubmitting) return;
    setAuthMode('register-step1');
});

// パスワードの表示・非表示
togglePassword.addEventListener('click', function () {
    if (password.type === 'password') {
        password.type = 'text';
        eyeClosed.classList.add('hidden');
        eyeOpen.classList.remove('hidden');
        togglePassword.setAttribute('aria-label', 'パスワードを隠す');
    } else {
        password.type = 'password';
        eyeClosed.classList.remove('hidden');
        eyeOpen.classList.add('hidden');
        togglePassword.setAttribute('aria-label', 'パスワードを表示');
    }
});

regUsername.addEventListener('input', function () {
    regUsername.setCustomValidity('');
    clearError();
});

email.addEventListener('input', function () {
    clearError();
});

password.addEventListener('input', function () {
    password.setCustomValidity('');
    passwordConfirm.setCustomValidity('');
    clearError();
});

passwordConfirm.addEventListener('input', function () {
    passwordConfirm.setCustomValidity('');
    clearError();
});

// パスワード強度チェック（バックエンド規約：8〜128文字・半角英字と数字を各1文字以上）
function validateRegistrationPassword(value) {
    if (value.length < 8 || value.length > 128) {
        return 'パスワードは8文字以上128文字以内で入力してください。';
    }
    if (!/^[\x20-\x7E]+$/.test(value)) {
        return 'パスワードは半角英数字・記号で入力してください。';
    }
    if (!/[A-Za-z]/.test(value)) {
        return 'パスワードには半角英字を含めてください。';
    }
    if (!/\d/.test(value)) {
        return 'パスワードには半角数字を含めてください。';
    }
    return '';
}

// フォーム送信（ログイン / 新規登録 API連携）
emailForm.addEventListener('submit', async function (e) {
    e.preventDefault();
    if (isSubmitting) return;
    clearError();

    if (authMode === 'register-step1') {
        if (regUsername.value.trim() === '') {
            regUsername.setCustomValidity('ニックネームを入力してください。');
            regUsername.reportValidity();
            return;
        }

        regUsername.setCustomValidity('');
        if (!email.checkValidity()) {
            email.reportValidity();
            return;
        }

        setAuthMode('register-step2');
        password.focus();
        return;
    }

    if (authMode === 'register-step2') {
        if (!password.checkValidity()) {
            password.reportValidity();
            return;
        }

        const pwdError = validateRegistrationPassword(password.value);
        if (pwdError) {
            password.setCustomValidity(pwdError);
            password.reportValidity();
            return;
        }

        if (!passwordConfirm.checkValidity()) {
            passwordConfirm.reportValidity();
            return;
        }

        if (password.value !== passwordConfirm.value) {
            passwordConfirm.setCustomValidity('パスワードが一致しません。');
            passwordConfirm.reportValidity();
            return;
        }

        setSubmitting(true);
        try {
            const trimmedEmail = email.value.trim();
            const trimmedNickname = regUsername.value.trim();

            await postJson('/api/users/register', {
                email: trimmedEmail,
                password: password.value,
                nickname: trimmedNickname,
            });

            const loginData = await postJson('/api/users/login', {
                email: trimmedEmail,
                password: password.value,
            });

            saveAuthSession(loginData);
            window.location.href = './index.html';
        } catch (err) {
            showError(err instanceof Error ? err.message : '新規登録に失敗しました。');
            setSubmitting(false);
        }
        return;
    }

    // ログインモード
    if (!email.checkValidity()) {
        email.reportValidity();
        return;
    }

    if (!password.checkValidity()) {
        password.reportValidity();
        return;
    }

    setSubmitting(true);
    try {
        const loginData = await postJson('/api/users/login', {
            email: email.value.trim(),
            password: password.value,
        });

        saveAuthSession(loginData);
        window.location.href = './index.html';
    } catch (err) {
        showError(err instanceof Error ? err.message : 'ログインに失敗しました。');
        setSubmitting(false);
    }
});

// Googleボタン（フロント側Google Identity Services未設定時の案内）
googleAuthBtn.addEventListener('click', function () {
    if (isSubmitting) return;
    showError('GoogleログインはクライアントID設定後に利用できます。メールアドレスとパスワードをご利用ください。');
});

// パスワード再設定（未実装）
forgotPwd.addEventListener('click', function (e) {
    e.preventDefault();
    showError('パスワード再設定機能は現在準備中です。');
});

// 初期表示
setAuthMode('login');


// 背景のお手紙を生成するエリア
const effectsArea = document.querySelector('.ambient-effects');

// お手紙を生成する関数
function createFallingLetter() {

    if (!effectsArea) return;

    // お手紙の画像を作成
    const letter = document.createElement('img');

    letter.className = 'falling-letter';

    // お手紙の画像を指定
    letter.src = 'images/letter.png';

    // 装飾用画像として設定
    letter.alt = '';
    letter.setAttribute('aria-hidden', 'true');

    // 画面の横幅からランダムな位置を決める
    const x = Math.random() * Math.max(0, window.innerWidth - 60);
    letter.style.left = x + 'px';

    // 大きさをランダムにする
    const size = 35 + Math.random() * 30;
    letter.style.width = size + 'px';

    // 落ちる時間をランダムにする
    const duration = 6 + Math.random() * 5;
    letter.style.animationDuration = duration + 's';

    // 背景にお手紙を追加
    effectsArea.appendChild(letter);

    // アニメーション終了後に削除
    letter.addEventListener('animationend', function() {
        letter.remove();
    });
}

// 1.5秒ごとにお手紙を生成
setInterval(createFallingLetter, 1500);