/**
 * プロフィール画面 API連携スクリプト（js/profile.js）
 * - ログイン中は GET /api/users/me および GET /api/ranks/me から
 *   ユーザー名・アイコン・会員ランク・所持ポイントを同期する。
 * - アイコンをクリックすると画像アップロード（POST /api/users/me/avatar）が可能。
 */
(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', async function () {
        const api = window.KokoroApi;
        if (!api) return;

        const usernameEl = document.querySelector('.user-info .username');
        const rankEl = document.querySelector('.user-info .rank');
        const pointEl = document.querySelector('.profile-info .point');
        const iconContainer = document.querySelector('.profile-icon');
        const iconImg = document.querySelector('.profile-icon img');

        if (!api.isLoggedIn()) {
            // 未ログイン時はプロトタイプ表示を維持しつつ、ログイン導線を案内できるようにする
            if (usernameEl) {
                usernameEl.title = 'クリックしてログイン画面へ';
                usernameEl.style.cursor = 'pointer';
                usernameEl.addEventListener('click', function () {
                    window.location.href = 'login.html';
                });
            }
            return;
        }

        // プロフィール基本情報・ポイントの同期
        try {
            const me = await api.request('/api/users/me');
            if (me) {
                api.setCurrentUser(me);
                if (usernameEl && me.nickname) {
                    usernameEl.textContent = me.nickname;
                }
                if (pointEl && typeof me.user_point === 'number') {
                    pointEl.textContent = `${me.user_point}pt`;
                }
                if (iconImg && me.profile_image) {
                    iconImg.src = api.resolveAssetUrl(me.profile_image, 'images/goat.png');
                }
            }
        } catch (err) {
            if (err && err.status === 401) {
                api.clearAuth();
                return;
            }
        }

        // 会員ランク情報の同期
        try {
            const rank = await api.request('/api/ranks/me');
            if (rank && rankEl) {
                const label = rank.current_rank_name || 'Lv1';
                rankEl.textContent = `ランク：${label}`;
            }
        } catch (_rankErr) {
            // ランク未設定時はそのまま維持
        }

        // プロフィール画像アップロード（アイコンクリックでファイル選択）
        if (iconContainer && iconImg) {
            const fileInput = document.createElement('input');
            fileInput.type = 'file';
            fileInput.accept = 'image/png,image/jpeg,image/webp,image/gif';
            fileInput.hidden = true;
            document.body.appendChild(fileInput);

            iconContainer.style.cursor = 'pointer';
            iconContainer.title = 'クリックしてプロフィール画像を変更';

            iconContainer.addEventListener('click', function () {
                fileInput.click();
            });

            fileInput.addEventListener('change', async function () {
                const file = fileInput.files && fileInput.files[0];
                if (!file) return;

                const formData = new FormData();
                formData.append('file', file);

                try {
                    const updated = await api.request('/api/users/me/avatar', {
                        method: 'POST',
                        body: formData,
                    });
                    if (updated && updated.profile_image) {
                        api.setCurrentUser(updated);
                        iconImg.src = `${api.resolveAssetUrl(updated.profile_image, 'images/goat.png')}?t=${Date.now()}`;
                    }
                    alert('プロフィール画像を更新しました！');
                } catch (err) {
                    alert(err.message || 'プロフィール画像の更新に失敗しました。');
                } finally {
                    fileInput.value = '';
                }
            });
        }
    });
})();

