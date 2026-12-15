/**
 * 設定画面 API連携スクリプト（js/settings.js）
 * - ログイン中は GET /api/users/me で現在のニックネーム・メールアドレスを取得。
 * - 「変更を保存する」で PATCH /api/users/me を実行。
 * - パスワード変更（PUT /api/users/me/password）およびログアウト（POST /api/users/logout）に対応。
 */
(function (global) {
    'use strict';

    const api = global.KokoroApi || null;

    function showMessage(text) {
        const message = document.getElementById('save-message');
        if (message) {
            message.textContent = text;
        }
    }

    async function loadUserSettings() {
        if (!api || !api.isLoggedIn()) return;
        const usernameInput = document.getElementById('username');
        const emailInput = document.getElementById('email');

        try {
            const me = await api.request('/api/users/me');
            if (!me) return;
            api.setCurrentUser(me);
            if (usernameInput && me.nickname) {
                usernameInput.value = me.nickname;
            }
            if (emailInput && me.email) {
                emailInput.value = me.email;
            }
        } catch (err) {
            if (err && err.status === 401) {
                api.clearAuth();
            }
        }
    }

    async function saveSettings() {
        const usernameInput = document.getElementById('username');
        const emailInput = document.getElementById('email');
        const name = usernameInput ? usernameInput.value.trim() : '';
        const email = emailInput ? emailInput.value.trim() : '';

        if (!name) {
            showMessage('ユーザー名を入力してください。');
            if (usernameInput) usernameInput.focus();
            return;
        }

        if (!api || !api.isLoggedIn()) {
            showMessage('設定を保存しました ♡（デモ表示）');
            return;
        }

        const payload = { nickname: name };
        if (email) {
            payload.email = email;
        }

        const saveBtn = document.querySelector('.save-button');
        if (saveBtn) saveBtn.disabled = true;
        try {
            const updated = await api.request('/api/users/me', {
                method: 'PATCH',
                body: payload,
            });
            if (updated) {
                api.setCurrentUser(updated);
            }
            showMessage('設定を保存しました ♡');
        } catch (err) {
            showMessage(err.message || '設定の保存に失敗しました。');
        } finally {
            if (saveBtn) saveBtn.disabled = false;
        }
    }

    async function handlePasswordChange() {
        if (!api || !api.isLoggedIn()) {
            showMessage('パスワードを変更するにはログインが必要です。');
            return false;
        }
        const currentPassword = window.prompt('現在のパスワードを入力してください');
        if (!currentPassword) return false;
        const newPassword = window.prompt('新しいパスワード（8文字以上）を入力してください');
        if (!newPassword) return false;

        try {
            const res = await api.request('/api/users/me/password', {
                method: 'PUT',
                body: {
                    current_password: currentPassword,
                    new_password: newPassword,
                },
            });
            showMessage((res && res.message) || 'パスワードを変更しました ♡');
        } catch (err) {
            showMessage(err.message || 'パスワードの変更に失敗しました。');
        }
        return false;
    }

    async function handleLogout() {
        if (!api || !api.isLoggedIn()) {
            window.location.href = 'login.html';
            return false;
        }
        try {
            await api.request('/api/users/logout', { method: 'POST' });
        } catch (_err) {
            // トークン期限切れ等でもローカル認証情報を破棄
        }
        api.clearAuth();
        showMessage('ログアウトしました。ログイン画面へ移動します。');
        window.location.href = 'login.html';
        return false;
    }

    global.saveSettings = saveSettings;
    global.showMessage = showMessage;
    global.handlePasswordChange = handlePasswordChange;
    global.handleLogout = handleLogout;

    document.addEventListener('DOMContentLoaded', loadUserSettings);
})(window);

