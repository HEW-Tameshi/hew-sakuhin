// 購入履歴（API連携・検索・絞り込み・詳細ダイアログ）
document.addEventListener("DOMContentLoaded", () => {
    const api = window.KokoroApi || null;
    const filterButtons = document.querySelectorAll(".filter-button");
    const emptyMessage = document.getElementById("empty-message");
    const dialog = document.getElementById("detail-dialog");
    const countElement = document.getElementById("purchase-count");
    const pointsElement = document.getElementById("points-total");
    const list = document.getElementById("purchase-list");

    if (!list || !dialog) return;

    function escapeHtml(str) {
        return String(str == null ? "" : str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function getCards() {
        return [...list.querySelectorAll(".purchase-card")];
    }

    function mapMatchingStatus(statusCode) {
        if (statusCode === 1 || statusCode === 2) {
            return { key: "waiting", label: "お返事待ち", className: "status-waiting" };
        }
        if (statusCode === 3) {
            return { key: "chatting", label: "お話し中", className: "status-chatting" };
        }
        if (statusCode === 5) {
            return { key: "done", label: "キャンセル", className: "status-done" };
        }
        return { key: "done", label: "取引完了", className: "status-done" };
    }

    function mapCategoryVisual(categoryCode) {
        if (categoryCode === "E02") {
            return { sealClass: "seal-blue", sealChar: "♡", categoryClass: "category-stress" };
        }
        if (categoryCode === "E03") {
            return { sealClass: "seal-lilac", sealChar: "✉", categoryClass: "category-worry" };
        }
        return { sealClass: "seal-peach", sealChar: "♡", categoryClass: "category-fun" };
    }

    function animateNumber(element, target) {
        if (!element) return;
        const duration = 650;
        const startTime = performance.now();

        function update(now) {
            const progress = Math.min((now - startTime) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            element.textContent = Math.floor(target * eased).toLocaleString("ja-JP");
            if (progress < 1) {
                requestAnimationFrame(update);
            } else {
                element.textContent = target.toLocaleString("ja-JP");
            }
        }
        requestAnimationFrame(update);
    }

    function refreshSummary() {
        const cards = getCards();
        const totalPoints = cards.reduce((sum, card) => sum + (Number(card.dataset.points) || 0), 0);
        animateNumber(countElement, cards.length);
        animateNumber(pointsElement, totalPoints);
    }

    // 検索エリアを作成してフィルターボタンの上に挿入
    const searchArea = document.createElement("div");
    searchArea.className = "history-search";
    searchArea.innerHTML = `
        <input
            type="search"
            id="history-search-input"
            placeholder="お手紙のタイトルや内容を検索..."
            aria-label="購入したお手紙を検索"
        >
    `;

    const filterTabs = document.querySelector(".filter-tabs");
    if (filterTabs) {
        filterTabs.parentNode.insertBefore(searchArea, filterTabs);
    }

    const searchInput = document.getElementById("history-search-input");
    let currentFilter = "all";

    function updateCards() {
        const cards = getCards();
        const keyword = searchInput ? searchInput.value.trim().toLowerCase() : "";
        let visibleCount = 0;

        cards.forEach(card => {
            const statusMatches =
                currentFilter === "all" || card.dataset.status === currentFilter;
            const searchableText = card.textContent.toLowerCase();
            const keywordMatches = searchableText.includes(keyword);
            const visible = statusMatches && keywordMatches;

            card.hidden = !visible;
            if (visible) visibleCount++;
        });

        if (emptyMessage) {
            emptyMessage.hidden = visibleCount !== 0;
            emptyMessage.innerHTML = keyword
                ? "検索に合うお手紙が見つからなかったよ。<br>別の言葉でも探してみてね ♡"
                : "このお手紙はまだないみたい。<br>ほかのお手紙ものぞいてみよう ♡";
        }
    }

    function renderPurchases(purchases) {
        list.innerHTML = purchases.map((item, idx) => {
            const st = mapMatchingStatus(item.matching_status);
            const vis = mapCategoryVisual(item.category_code);
            const dateStr = api ? api.formatDateOnly(item.purchased_at) : "";
            const letterNo = String(item.purchase_id || idx + 1).padStart(3, "0");

            return [
                `<article class="purchase-card" data-points="${item.purchase_point}" data-status="${st.key}" data-matching-id="${item.matching_id}">`,
                '    <div class="envelope-top">',
                `        <span>LETTER No.${escapeHtml(letterNo)}</span>`,
                '        <span class="postmark">POSTAL</span>',
                '    </div>',
                '    <div class="letter-inner">',
                `        <div class="letter-seal ${vis.sealClass}">${vis.sealChar}</div>`,
                '        <div class="letter-content">',
                '            <div class="letter-topline">',
                `                <span class="category ${vis.categoryClass}">${escapeHtml(item.category_name || "お手紙")}</span>`,
                `                <span class="status ${st.className}">${st.label}</span>`,
                '            </div>',
                `            <h3>${escapeHtml(item.title)}</h3>`,
                `            <p class="description">${escapeHtml(item.content)}</p>`,
                '            <div class="letter-bottom">',
                '                <div class="letter-info">',
                `                    <strong>${item.purchase_point} pt</strong>`,
                `                    <span>／${item.desired_duration}分</span>`,
                '                </div>',
                `                <span class="purchase-date">購入日：${escapeHtml(dateStr)}</span>`,
                '            </div>',
                '            <button class="detail-button" type="button"',
                `                data-date="${escapeHtml(dateStr)}"`,
                `                data-description="${escapeHtml(item.content)}"`,
                `                data-name="${escapeHtml(item.title)}"`,
                `                data-points="${item.purchase_point} pt"`,
                `                data-status="${st.label}">`,
                '                お手紙を開く <span>›</span>',
                '            </button>',
                '        </div>',
                '    </div>',
                '    <div class="envelope-bottom">♡ WITH LOVE ♡</div>',
                '</article>'
            ].join("\n");
        }).join("\n");

        refreshSummary();
        updateCards();
    }

    async function loadPurchasesFromApi() {
        if (!api || !api.isLoggedIn()) return;
        try {
            const purchases = await api.request("/api/purchases");
            if (Array.isArray(purchases)) {
                renderPurchases(purchases);
            }
        } catch (_err) {
            // バックエンド未起動時は既存サンプルを維持
        }
    }

    // フィルターボタン
    filterButtons.forEach(button => {
        button.setAttribute("aria-pressed", button.classList.contains("active") ? "true" : "false");
        button.addEventListener("click", () => {
            filterButtons.forEach(item => {
                item.classList.remove("active");
                item.setAttribute("aria-pressed", "false");
            });

            button.classList.add("active");
            button.setAttribute("aria-pressed", "true");
            currentFilter = button.dataset.filter || "all";
            updateCards();
        });
    });

    if (searchInput) {
        searchInput.addEventListener("input", updateCards);
    }

    // 詳細ダイアログ（イベント委譲）
    function setText(id, value) {
        const element = document.getElementById(id);
        if (element) element.textContent = value || "";
    }

    list.addEventListener("click", event => {
        const button = event.target.closest(".detail-button");
        if (button) {
            setText("dialog-name", button.dataset.name);
            setText("dialog-date", button.dataset.date);
            setText("dialog-points", button.dataset.points);
            setText("dialog-status", button.dataset.status);
            setText("dialog-description", button.dataset.description);
            if (!dialog.open) dialog.showModal();
            return;
        }

        const card = event.target.closest(".purchase-card");
        if (card && typeof card.animate === "function") {
            card.animate(
                [
                    { transform: "scale(1)" },
                    { transform: "scale(1.015)" },
                    { transform: "scale(1)" }
                ],
                { duration: 350, easing: "ease-out" }
            );
        }
    });

    const closeButton = document.getElementById("dialog-close");
    const doneButton = document.getElementById("dialog-done");
    if (closeButton) closeButton.addEventListener("click", () => dialog.close());
    if (doneButton) doneButton.addEventListener("click", () => dialog.close());
    dialog.addEventListener("click", event => {
        if (event.target === dialog) dialog.close();
    });

    // 初期表示
    refreshSummary();
    updateCards();
    loadPurchasesFromApi();
});
