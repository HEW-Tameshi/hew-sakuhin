/**
 * こころのめぇ～る便 共通フロントエンドAPIクライアント（js/api.js）
 *
 * 【役割】
 * - FastAPI バックエンド（既定 http://127.0.0.1:8000）との通信（fetch / WebSocket）を共通化する。
 * - localStorage の JWT トークン・ログインユーザー情報・所持ポイント表示（#userpoint 等）を同期する。
 * - 未ログイン時やバックエンド未起動時は画面が壊れないようエラーを安全に扱う。
 */
(function (global) {
    'use strict';

    const API_BASE_URL = (
        global.API_BASE_URL ||
        localStorage.getItem('api_base_url') ||
        (global.location.hostname === 'localhost'
            ? 'http://localhost:8000'
            : 'http://127.0.0.1:8000')
    ).replace(/\/+$/, '');

    function getWsBaseUrl() {
        return API_BASE_URL.replace(/^http/i, 'ws');
    }

    function getToken() {
        return localStorage.getItem('access_token') || '';
    }

    function isLoggedIn() {
        return Boolean(getToken());
    }

    function getCurrentUser() {
        try {
            const raw = localStorage.getItem('current_user');
            return raw ? JSON.parse(raw) : null;
        } catch (_err) {
            return null;
        }
    }

    function setCurrentUser(userObj) {
        if (!userObj) return;
        const prev = getCurrentUser() || {};
        localStorage.setItem('current_user', JSON.stringify(Object.assign({}, prev, userObj)));
    }

    function clearAuth() {
        localStorage.removeItem('access_token');
        localStorage.removeItem('token_type');
        localStorage.removeItem('current_user');
    }

    function resolveAssetUrl(path, fallback) {
        if (!path) return fallback || 'images/goat.png';
        if (/^https?:\/\//i.test(path)) return path;
        if (path.startsWith('/uploads/')) return `${API_BASE_URL}${path}`;
        return path;
    }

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

    async function request(path, options) {
        const opts = options || {};
        const method = opts.method || 'GET';
        const headers = Object.assign({}, opts.headers || {});
        const token = getToken();

        if (token && opts.auth !== false) {
            headers.Authorization = `Bearer ${token}`;
        }

        let body = opts.body;
        if (body !== undefined && body !== null && !(body instanceof FormData)) {
            if (!headers['Content-Type']) {
                headers['Content-Type'] = 'application/json';
            }
            if (typeof body !== 'string') {
                body = JSON.stringify(body);
            }
        }

        let response;
        try {
            response = await fetch(`${API_BASE_URL}${path}`, {
                method,
                headers,
                body,
            });
        } catch (_networkErr) {
            const err = new Error('サーバーに接続できませんでした。FastAPI が起動しているか確認してください。');
            err.isNetworkError = true;
            throw err;
        }

        let data = null;
        try {
            data = await response.json();
        } catch (_parseErr) {
            data = null;
        }

        if (!response.ok) {
            const err = new Error(
                extractErrorMessage(data, `APIエラーが発生しました（HTTP ${response.status}）`)
            );
            err.status = response.status;
            err.data = data;
            throw err;
        }

        return data;
    }

    function updatePointBadges(balance) {
        if (!Number.isFinite(Number(balance))) return;
        const num = Number(balance);
        const text = `${num}pt`;
        const formattedText = `${num.toLocaleString('ja-JP')}pt`;

        const userPointEl = document.getElementById('userpoint');
        if (userPointEl) {
            userPointEl.textContent = text;
        }

        const currentPointEl = document.getElementById('current-point');
        if (currentPointEl) {
            currentPointEl.textContent = formattedText;
        }

        const profilePointEl = document.querySelector('.profile-info .point');
        if (profilePointEl) {
            profilePointEl.textContent = text;
        }
    }

    async function syncUserPoints() {
        if (!isLoggedIn()) return null;
        try {
            const res = await request('/api/points/balance');
            if (res && typeof res.balance === 'number') {
                setCurrentUser({ user_point: res.balance });
                updatePointBadges(res.balance);
            }
            return res;
        } catch (_err) {
            return null;
        }
    }

    function emotionCodeToMeta(codeOrName) {
        const keyMap = {
            E01: { key: 'joy', label: '喜', image: 'images/joy.png', color: '#e5bc78' },
            E02: { key: 'angry', label: '怒', image: 'images/angry.jpg', color: '#dfa0a5' },
            E03: { key: 'sad', label: '悲', image: 'images/sad.png', color: '#a6a0d4' },
            E04: { key: 'fun', label: '楽', image: 'images/fun.png', color: '#91be96' },
            joy: { key: 'joy', label: '喜', image: 'images/joy.png', color: '#e5bc78' },
            angry: { key: 'angry', label: '怒', image: 'images/angry.jpg', color: '#dfa0a5' },
            sad: { key: 'sad', label: '悲', image: 'images/sad.png', color: '#a6a0d4' },
            fun: { key: 'fun', label: '楽', image: 'images/fun.png', color: '#91be96' },
        };
        return keyMap[codeOrName] || keyMap.fun;
    }

    function formatDateTime(isoStr) {
        if (!isoStr) return '';
        const date = new Date(isoStr);
        if (Number.isNaN(date.getTime())) return String(isoStr);
        const y = date.getFullYear();
        const m = String(date.getMonth() + 1).padStart(2, '0');
        const d = String(date.getDate()).padStart(2, '0');
        const hh = String(date.getHours()).padStart(2, '0');
        const mm = String(date.getMinutes()).padStart(2, '0');
        return `${y}/${m}/${d} ${hh}:${mm}`;
    }

    function formatDateOnly(isoStr) {
        if (!isoStr) return '';
        const date = new Date(isoStr);
        if (Number.isNaN(date.getTime())) return String(isoStr).slice(0, 10);
        const y = date.getFullYear();
        const m = String(date.getMonth() + 1).padStart(2, '0');
        const d = String(date.getDate()).padStart(2, '0');
        return `${y}/${m}/${d}`;
    }

    global.KokoroApi = {
        API_BASE_URL,
        getWsBaseUrl,
        getToken,
        isLoggedIn,
        getCurrentUser,
        setCurrentUser,
        clearAuth,
        resolveAssetUrl,
        extractErrorMessage,
        request,
        updatePointBadges,
        syncUserPoints,
        emotionCodeToMeta,
        formatDateTime,
        formatDateOnly,
    };
})(window);

