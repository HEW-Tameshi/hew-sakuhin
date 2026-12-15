// 出品履歴のAPI連携・絞り込み・集計・詳細ダイアログ
document.addEventListener("DOMContentLoaded", () => {
    const api = window.KokoroApi || null;
    const filterButtons = document.querySelectorAll(".filter-button");
    const list = document.getElementById("listing-list");
    const countEl = document.getElementById("listing-count");
    const pointsTotalEl = document.getElementById("points-total");
    const emptyMessage = document.getElementById("empty-message");
    const dialog = document.getElementById("detail-dialog");

    if (!list || !dialog) return;

    let currentFilter = "all";

    function escapeHtml(str) {
        return String(str == null ? "" : str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function getCards() {
        return [...list.querySelectorAll(".letter-card")];
    }

    function mapStatus(statusCode) {
        if (statusCode === 1) {
            return { key: "waiting", label: "お返事待ち", className: "status-waiting" };
        }
        if (statusCode === 2) {
            return { key: "chatting", label: "お話し中", className: "status-chatting" };
        }
        if (statusCode === 4) {
            return { key: "done", label: "取り下げ済", className: "status-done" };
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

    function updateSummaryAndFilter() {
        const cards = getCards();
        if (countEl) countEl.textContent = String(cards.length);

        const totalPoints = cards.reduce((sum, card) => {
            return sum + (Number(card.dataset.points) || 0);
        }, 0);
        if (pointsTotalEl) pointsTotalEl.textContent = String(totalPoints);

        let visibleCount = 0;
        cards.forEach(card => {
            const visible =
                currentFilter === "all" ||
                card.dataset.status === currentFilter;
            card.hidden = !visible;
            if (visible) visibleCount++;
        });

        if (emptyMessage) {
            emptyMessage.hidden = visibleCount !== 0;
        }
    }

    function renderPosts(posts) {
        list.innerHTML = posts.map((post, idx) => {
            const st = mapStatus(post.status);
            const vis = mapCategoryVisual(post.category_code);
            const dateStr = api ? api.formatDateOnly(post.created_at) : "";
            const letterNo = String(post.letter_id || idx + 1).padStart(3, "0");

            return [
                `<article class="letter-card" data-points="${post.point}" data-status="${st.key}" data-letter-id="${post.letter_id}">`,
                '    <div class="envelope-top">',
                `        <span>LETTER No.${escapeHtml(letterNo)}</span>`,
                '        <span class="postmark">POSTAL</span>',
                '    </div>',
                '    <div class="letter-inner">',
                `        <div class="letter-seal ${vis.sealClass}">${vis.sealChar}</div>`,
                '        <div class="letter-content">',
                '            <div class="letter-topline">',
                `                <span class="category ${vis.categoryClass}">${escapeHtml(post.category_name || "お手紙")}</span>`,
                `                <span class="status ${st.className}">${st.label}</span>`,
                '            </div>',
                `            <h3>${escapeHtml(post.title)}</h3>`,
                `            <p class="description">${escapeHtml(post.content)}</p>`,
                '            <div class="letter-bottom">',
                '                <div class="letter-info">',
                `                    <strong>${post.point} pt</strong>`,
                `                    <span>／${post.desired_duration}分</span>`,
                '                </div>',
                `                <span class="history-date">出品日：${escapeHtml(dateStr)}</span>`,
                '            </div>',
                '            <button class="detail-button" type="button"',
                `                data-date="${escapeHtml(dateStr)}"`,
                `                data-description="${escapeHtml(post.content)}"`,
                `                data-name="${escapeHtml(post.title)}"`,
                `                data-points="${post.point} pt"`,
                `                data-status="${st.label}">`,
                '                お手紙を開く <span>›</span>',
                '            </button>',
                '        </div>',
                '    </div>',
                '    <div class="envelope-bottom">♡ WITH LOVE ♡</div>',
                '</article>'
            ].join("\n");
        }).join("\n");

        updateSummaryAndFilter();
    }

    async function loadMyListings() {
        if (!api || !api.isLoggedIn()) return;
        try {
            const posts = await api.request("/api/posts/me");
            if (Array.isArray(posts)) {
                renderPosts(posts);
            }
        } catch (_err) {
            // バックエンド未起動時は既存サンプルを維持
        }
    }

    // 絞り込み
    filterButtons.forEach(button => {
        button.addEventListener("click", () => {
            filterButtons.forEach(item => item.classList.remove("active"));
            button.classList.add("active");
            currentFilter = button.dataset.filter || "all";
            updateSummaryAndFilter();
        });
    });

    // お手紙を開く（イベント委譲）
    list.addEventListener("click", event => {
        const button = event.target.closest(".detail-button");
        if (!button) return;

        document.getElementById("dialog-name").textContent = button.dataset.name || "";
        document.getElementById("dialog-date").textContent = button.dataset.date || "";
        document.getElementById("dialog-points").textContent = button.dataset.points || "";
        document.getElementById("dialog-status").textContent = button.dataset.status || "";
        document.getElementById("dialog-description").textContent = button.dataset.description || "";

        if (!dialog.open) {
            dialog.showModal();
        }
    });

    // 閉じる
    const closeBtn = document.getElementById("dialog-close");
    const doneBtn = document.getElementById("dialog-done");
    if (closeBtn) closeBtn.addEventListener("click", () => dialog.close());
    if (doneBtn) doneBtn.addEventListener("click", () => dialog.close());
    dialog.addEventListener("click", event => {
        if (event.target === dialog) dialog.close();
    });

    updateSummaryAndFilter();
    loadMyListings();
});
