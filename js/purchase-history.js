// 購入履歴

document.addEventListener("DOMContentLoaded", () => {

    const filterButtons = document.querySelectorAll(".filter-button");
    const cards = [...document.querySelectorAll(".purchase-card")];
    const emptyMessage = document.getElementById("empty-message");
    const dialog = document.getElementById("detail-dialog");

    const countElement = document.getElementById("purchase-count");
    const pointsElement = document.getElementById("points-total");
    const list = document.getElementById("purchase-list");

    if (!list || !dialog) return;


    // 購入数とポイント合計をアニメーションで表示
    const totalPoints = cards.reduce((sum, card) => {
        return sum + Number(card.dataset.points || 0);
    }, 0);

    animateNumber(countElement, cards.length);
    animateNumber(pointsElement, totalPoints);

    function animateNumber(element, target) {
        if (!element) return;

        const duration = 850;
        const startTime = performance.now();

        function update(now) {
            const progress = Math.min((now - startTime) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);

            element.textContent = Math.floor(
                target * eased
            ).toLocaleString("ja-JP");

            if (progress < 1) {
                requestAnimationFrame(update);
            } else {
                element.textContent = target.toLocaleString("ja-JP");
            }
        }

        requestAnimationFrame(update);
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
        filterTabs.parentNode.insertBefore(
            searchArea,
            filterTabs
        );
    }

    const searchInput = document.getElementById(
        "history-search-input"
    );

    let currentFilter = "all";

    function updateCards() {

        const keyword = searchInput
            ? searchInput.value.trim().toLowerCase()
            : "";

        let visibleCount = 0;

        cards.forEach(card => {

            const statusMatches =
                currentFilter === "all" ||
                card.dataset.status === currentFilter;

            const searchableText = card.textContent.toLowerCase();
            const keywordMatches = searchableText.includes(keyword);

            const visible = statusMatches && keywordMatches;

            card.hidden = !visible;

            if (visible) {
                visibleCount++;
            }
        });

        if (emptyMessage) {

            emptyMessage.hidden = visibleCount !== 0;

            emptyMessage.innerHTML = keyword
                ? "検索に合うお手紙が見つからなかったよ。<br>別の言葉でも探してみてね ♡"
                : "このお手紙はまだないみたい。<br>ほかのお手紙ものぞいてみよう ♡";
        }
    }


    // ステータスのフィルターボタンのクリックイベントを設定
    filterButtons.forEach(button => {

        button.addEventListener("click", () => {

            filterButtons.forEach(item => {
                item.classList.remove("active");
                item.setAttribute("aria-pressed", "false");
            });

            button.classList.add("active");
            button.setAttribute("aria-pressed", "true");

            currentFilter = button.dataset.filter || "all";

            updateCards();

            button.animate(
                [
                    { transform: "scale(1)" },
                    { transform: "scale(1.07)" },
                    { transform: "scale(1)" }
                ],
                {
                    duration: 260,
                    easing: "ease-out"
                }
            );
        });
    });

    if (searchInput) {
        searchInput.addEventListener("input", updateCards);
    }

    // お手紙の詳細を表示するダイアログの設定
    document.querySelectorAll(".detail-button").forEach(button => {

        button.addEventListener("click", () => {

            setText("dialog-name", button.dataset.name);
            setText("dialog-date", button.dataset.date);
            setText("dialog-points", button.dataset.points);
            setText("dialog-status", button.dataset.status);
            setText("dialog-description", button.dataset.description);

            if (!dialog.open) {
                dialog.showModal();
            }
        });
    });

    function setText(id, value) {

        const element = document.getElementById(id);

        if (element) {
            element.textContent = value || "";
        }
    }

    const closeButton = document.getElementById("dialog-close");
    const doneButton = document.getElementById("dialog-done");

    closeButton?.addEventListener("click", () => {
        dialog.close();
    });

    doneButton?.addEventListener("click", () => {
        dialog.close();
    });

    dialog.addEventListener("click", event => {

        if (event.target === dialog) {
            dialog.close();
        }
    });


    // 背景に封筒のアニメーションを追加
    createPostalBackground();

    function createPostalBackground() {

        if (window.matchMedia(
            "(prefers-reduced-motion: reduce)"
        ).matches) {
            return;
        }

        const background = document.createElement("div");

        background.className = "postal-background";
        background.setAttribute("aria-hidden", "true");

        document.body.prepend(background);

        const symbols = ["✉", "♡", "封"];

        let timerId;

        function addEnvelope() {

            if (background.childElementCount >= 9) {
                return;
            }

            const envelope = document.createElement("span");

            envelope.className = "floating-envelope";

            envelope.textContent = symbols[
                Math.floor(Math.random() * symbols.length)
            ];

            envelope.style.left = `${Math.random() * 100}%`;

            envelope.style.fontSize =
                `${17 + Math.random() * 15}px`;

            const duration = 12 + Math.random() * 9;

            envelope.style.animationDuration = `${duration}s`;

            background.appendChild(envelope);

            envelope.addEventListener(
                "animationend",
                () => envelope.remove(),
                { once: true }
            );
        }

        addEnvelope();

        timerId = window.setInterval(addEnvelope, 2400);

        document.addEventListener("visibilitychange", () => {

            if (document.hidden) {

                window.clearInterval(timerId);

            } else {

                timerId = window.setInterval(
                    addEnvelope,
                    2400
                );
            }
        });
    }


    // ボタンのホバー時に文字間を広げるアニメーション
    document.querySelectorAll(".detail-button").forEach(button => {

        button.addEventListener("mouseenter", () => {
            button.style.letterSpacing = ".04em";
        });

        button.addEventListener("mouseleave", () => {
            button.style.letterSpacing = "";
        });
    });


    // 初期状態のボタンのaria-pressed属性を設定
    filterButtons.forEach(button => {

        button.setAttribute(
            "aria-pressed",
            button.classList.contains("active") ? "true" : "false"
        );
    });

});



    // スクロールでお手紙が登場
    const observer = new IntersectionObserver((entries) => {

        entries.forEach(entry => {

            if (entry.isIntersecting) {

                entry.target.classList.add("letter-visible");

                observer.unobserve(entry.target);
            }

        });

    }, {
        threshold: 0.15
    });

    cards.forEach(card => {
        card.classList.add("letter-hidden");
        observer.observe(card);
    });

    // お手紙をクリックしたときの反応
    cards.forEach(card => {

        card.addEventListener("click", event => {

            if (event.target.closest(".detail-button")) {
                return;
            }

            card.animate(
                [
                    { transform: "scale(1)" },
                    { transform: "scale(1.015)" },
                    { transform: "scale(1)" }
                ],
                {
                    duration: 350,
                    easing: "ease-out"
                }
            );

        });

    });

