document.addEventListener("DOMContentLoaded", () => {
    const api = window.KokoroApi || null;

    /* 通知要素 */
    const notificationList = document.getElementById("notification-list");
    const notificationCount = document.getElementById("notification-count");
    const unreadCount = document.getElementById("unread-count");

    const tabs = document.querySelectorAll(".notification-tab");
    const readAllButton = document.getElementById("read-all");
    const emptyMessage = document.getElementById("notification-empty");

    /* ダイアログ要素 */
    const dialog = document.getElementById("notification-dialog");
    const dialogTitle = document.getElementById("dialog-title");
    const dialogDescription = document.getElementById("dialog-description");
    const dialogTime = document.getElementById("dialog-time");
    const dialogClose = document.getElementById("dialog-close");
    const dialogCloseButton = document.getElementById("dialog-close-button");

    /* 通知データ（未ログイン・未起動時のフォールバック用） */
    let isBackendMode = false;
    let notificationData = [
        {
            id: "1",
            title: "新しいお返事が届きました！",
            description: "あなたのお手紙にお返事が届いています。\nさっそく確認してみましょう！",
            time: "2026/12/14 16:30"
        },
        {
            id: "2",
            title: "ポイントを獲得しました！",
            description: "お手紙の取引が完了しました。\nポイントが追加されています。",
            time: "2026/12/14 14:20"
        },
        {
            id: "3",
            title: "こころのめぇ～る便へようこそ！",
            description: "こころのめぇ～る便をご利用いただきありがとうございます。",
            time: "2026/12/13 10:00"
        }
    ];

    function escapeHtml(str) {
        return String(str == null ? "" : str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function getCardStyleByType(notificationType) {
        if (notificationType === 1 || notificationType === 2) {
            return { typeKey: "letter", iconClass: "letter-icon", iconChar: "✉" };
        }
        if (notificationType === 3) {
            return { typeKey: "point", iconClass: "point-icon", iconChar: "♡" };
        }
        return { typeKey: "system", iconClass: "system-icon", iconChar: "♡" };
    }

    function getActiveFilter() {
        const activeTab = document.querySelector(".notification-tab.active");
        return activeTab ? activeTab.dataset.filter : "all";
    }

    function getCards() {
        return notificationList
            ? [...notificationList.querySelectorAll(".notification-card")]
            : [];
    }

    /* 通知件数の更新 */
    function updateCount() {
        const cards = getCards();
        const unread = cards.filter(card => card.classList.contains("unread"));

        if (notificationCount) notificationCount.textContent = cards.length;
        if (unreadCount) unreadCount.textContent = unread.length;

        const visibleCards = cards.filter(card => !card.hidden);
        if (emptyMessage) {
            emptyMessage.hidden = visibleCards.length !== 0;
        }
    }

    /* 通知の絞り込み */
    function filterNotifications(filter) {
        getCards().forEach(card => {
            const isUnread = card.classList.contains("unread");

            if (filter === "all") {
                card.hidden = false;
            } else if (filter === "unread") {
                card.hidden = !isUnread;
            } else if (filter === "read") {
                card.hidden = isUnread;
            }
        });
        updateCount();
    }

    /* 既読にする */
    function markAsRead(card) {
        card.classList.remove("unread");
        const newLabel = card.querySelector(".notification-new");
        if (newLabel) {
            newLabel.remove();
        }
        updateCount();
    }

    function renderBackendNotifications(items) {
        isBackendMode = true;
        notificationData = items.map(item => ({
            id: item.notification_code,
            title: item.title,
            description: item.message,
            time: api ? api.formatDateTime(item.created_at) : String(item.created_at || "")
        }));

        if (!notificationList) return;
        notificationList.innerHTML = items.map(item => {
            const style = getCardStyleByType(item.notification_type);
            const unreadClass = item.is_read ? "" : " unread";
            const newBadge = item.is_read ? "" : '<span class="notification-new">NEW</span>';
            const timeText = api ? api.formatDateTime(item.created_at) : "";
            const categoryLabel = item.notification_type_label || "お知らせ";

            return [
                `<article class="notification-card${unreadClass}" data-id="${escapeHtml(item.notification_code)}" data-type="${style.typeKey}">`,
                `    <div class="notification-card-icon ${style.iconClass}">${style.iconChar}</div>`,
                '    <div class="notification-content">',
                '        <div class="notification-card-top">',
                `            <span class="notification-category">${escapeHtml(categoryLabel)}</span>`,
                `            ${newBadge}`,
                '        </div>',
                `        <h3>${escapeHtml(item.title)}</h3>`,
                `        <p>${escapeHtml(item.message)}</p>`,
                `        <span class="notification-time">${escapeHtml(timeText)}</span>`,
                '    </div>',
                '    <button class="delete-notification" type="button" aria-label="通知を削除">×</button>',
                '</article>'
            ].join("\n");
        }).join("\n");

        filterNotifications(getActiveFilter());
    }

    async function loadNotificationsFromApi() {
        if (!api || !api.isLoggedIn()) return;
        try {
            const res = await api.request("/api/notifications");
            if (res && Array.isArray(res.notifications)) {
                renderBackendNotifications(res.notifications);
            }
        } catch (_err) {
            // バックエンド未起動時は既存サンプルを維持
        }
    }

    /* タブの切り替え */
    tabs.forEach(tab => {
        tab.addEventListener("click", () => {
            tabs.forEach(item => item.classList.remove("active"));
            tab.classList.add("active");
            filterNotifications(tab.dataset.filter);
        });
    });

    /* 通知クリック＆削除（イベント委譲で動的カードにも対応） */
    if (notificationList) {
        notificationList.addEventListener("click", async event => {
            const deleteBtn = event.target.closest(".delete-notification");
            if (deleteBtn) {
                event.stopPropagation();
                const card = deleteBtn.closest(".notification-card");
                if (card) {
                    card.remove();
                    updateCount();
                }
                return;
            }

            const card = event.target.closest(".notification-card");
            if (!card) return;

            const id = card.dataset.id;
            const data = notificationData.find(item => item.id === id);
            if (!data) return;

            dialogTitle.textContent = data.title;
            dialogDescription.textContent = data.description;
            dialogTime.textContent = data.time;

            const wasUnread = card.classList.contains("unread");
            markAsRead(card);

            if (isBackendMode && wasUnread && api && api.isLoggedIn()) {
                try {
                    await api.request(`/api/notifications/${encodeURIComponent(id)}/read`, {
                        method: "PATCH"
                    });
                } catch (_err) {
                    // 既読API失敗時も閲覧ダイアログは維持
                }
            }

            dialog.showModal();
            filterNotifications(getActiveFilter());
        });
    }

    /* すべて既読にする */
    if (readAllButton) {
        readAllButton.addEventListener("click", async () => {
            if (isBackendMode && api && api.isLoggedIn()) {
                try {
                    await api.request("/api/notifications/read-all", {
                        method: "PATCH"
                    });
                } catch (_err) {
                    // エラー時もUI側を同期
                }
            }

            getCards().forEach(card => {
                markAsRead(card);
            });

            tabs.forEach(tab => tab.classList.remove("active"));
            const allTab = document.querySelector('.notification-tab[data-filter="all"]');
            if (allTab) allTab.classList.add("active");
            filterNotifications("all");
        });
    }

    /* ダイアログを閉じる */
    if (dialogClose) {
        dialogClose.addEventListener("click", () => dialog.close());
    }
    if (dialogCloseButton) {
        dialogCloseButton.addEventListener("click", () => dialog.close());
    }
    if (dialog) {
        dialog.addEventListener("click", event => {
            if (event.target === dialog) {
                dialog.close();
            }
        });
    }

    /* 初期表示 */
    updateCount();
    loadNotificationsFromApi();
});
