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

const submitBtn = document.getElementById('submitBtn');
const forgotArea = document.getElementById('forgotArea');
const forgotPwd = document.getElementById('forgotPwd');
const backStepBtn = document.getElementById('backStepBtn');

const navText = document.getElementById('navText');
const toggleModeBtn = document.getElementById('toggleModeBtn');
const googleBtnText = document.getElementById('googleBtnText');

let authMode = 'login';

// 入力欄の表示・非表示
function setField(group, input, visible) {
    group.classList.toggle('hidden', !visible);
    input.disabled = !visible;
    input.required = visible;
}

// ログイン・新規登録の状態を切り替える
function setAuthMode(mode) {
    authMode = mode;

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

    passwordConfirm.setCustomValidity('');
    password.type = 'password';
    eyeClosed.classList.remove('hidden');
    eyeOpen.classList.add('hidden');
    togglePassword.setAttribute('aria-label', 'パスワードを表示');
}

// 下部の切り替え
toggleModeBtn.addEventListener('click', function () {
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
});

password.addEventListener('input', function () {
    passwordConfirm.setCustomValidity('');
});

passwordConfirm.addEventListener('input', function () {
    passwordConfirm.setCustomValidity('');
});

// フォーム送信（プロトタイプ用）
emailForm.addEventListener('submit', function (e) {
    e.preventDefault();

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

        if (!passwordConfirm.checkValidity()) {
            passwordConfirm.reportValidity();
            return;
        }

        if (password.value !== passwordConfirm.value) {
            passwordConfirm.setCustomValidity('パスワードが一致しません。');
            passwordConfirm.reportValidity();
            return;
        }
    } else {
        if (!email.checkValidity()) {
            email.reportValidity();
            return;
        }

        if (!password.checkValidity()) {
            password.reportValidity();
            return;
        }
    }

    // プロトタイプ用
    window.location.href = './index.html';
});

// パスワード再設定（未実装）
forgotPwd.addEventListener('click', function (e) {
    e.preventDefault();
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