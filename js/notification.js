
document.addEventListener("DOMContentLoaded", () => {

    /* 通知要素 */

    const notificationList = document.getElementById("notification-list");
    const notificationCards = document.querySelectorAll(".notification-card");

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


    /* 通知データ */

    const notificationData = [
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


    /* 通知件数の更新 */

    function updateCount() {

        const cards = notificationList.querySelectorAll(".notification-card");

        const unread = notificationList.querySelectorAll(
            ".notification-card.unread"
        );

        notificationCount.textContent = cards.length;
        unreadCount.textContent = unread.length;

        emptyMessage.hidden = cards.length !== 0;
    }


    /* 通知の絞り込み */

    function filterNotifications(filter) {

        notificationCards.forEach(card => {

            const isUnread = card.classList.contains("unread");

            if (filter === "all") {
                card.hidden = false;
            } else if (filter === "unread") {
                card.hidden = !isUnread;
            } else if (filter === "read") {
                card.hidden = isUnread;
            }

        });

    }


    /* タブの切り替え */

    tabs.forEach(tab => {

        tab.addEventListener("click", () => {

            tabs.forEach(item => item.classList.remove("active"));

            tab.classList.add("active");

            filterNotifications(tab.dataset.filter);

        });

    });


    /* 既読にする */

    function markAsRead(card) {

        card.classList.remove("unread");

        const newLabel = card.querySelector(".notification-new");

        if (newLabel) {
            newLabel.remove();
        }

        updateCount();

    }


    /* 通知をクリック */

    notificationCards.forEach(card => {

        card.addEventListener("click", event => {

            if (event.target.closest(".delete-notification")) {
                return;
            }

            const id = card.dataset.id;

            const data = notificationData.find(item => item.id === id);

            if (!data) return;

            dialogTitle.textContent = data.title;
            dialogDescription.textContent = data.description;
            dialogTime.textContent = data.time;

            markAsRead(card);

            dialog.showModal();

            const activeTab = document.querySelector(
                ".notification-tab.active"
            );

            if (activeTab) {
                filterNotifications(activeTab.dataset.filter);
            }

        });

    });


    /* すべて既読にする */

    readAllButton.addEventListener("click", () => {

        notificationCards.forEach(card => {
            markAsRead(card);
        });

        filterNotifications("all");

        tabs.forEach(tab => tab.classList.remove("active"));

        document.querySelector(
            '.notification-tab[data-filter="all"]'
        ).classList.add("active");

    });


    /* 通知を削除 */

    notificationCards.forEach(card => {

        const deleteButton = card.querySelector(".delete-notification");

        deleteButton.addEventListener("click", event => {

            event.stopPropagation();

            card.remove();

            updateCount();

        });

    });


    /* ダイアログを閉じる */

    dialogClose.addEventListener("click", () => {
        dialog.close();
    });

    dialogCloseButton.addEventListener("click", () => {
        dialog.close();
    });

    dialog.addEventListener("click", event => {

        if (event.target === dialog) {
            dialog.close();
        }

    });


    /* 初期表示 */

    updateCount();

});

