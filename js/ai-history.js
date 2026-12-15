$(document).ready(async function () {
    const api = window.KokoroApi || null;

    // デモ用データです（未ログイン時・取引履歴0件時のフォールバック）
    let historyItems = [
        {
            id: 'demo-2026-12-14',
            date: '2026-12-14',
            title: '最近の学校生活について',
            summary: '前向きな気持ちが多く見られました。',
            emotion: 'fun',
            emotionLabel: '楽',
            image: 'images/fun.png',
            demo: true
        },
        {
            id: 'demo-2026-12-10',
            date: '2026-12-10',
            title: '将来についての不安',
            summary: '将来に対する不安や悩みが見られました。',
            emotion: 'sad',
            emotionLabel: '悲',
            image: 'images/sad.png',
            demo: true
        },
        {
            id: 'demo-2026-12-05',
            date: '2026-12-05',
            title: 'アルバイトでの出来事',
            summary: 'ストレスを感じている傾向が見られました。',
            emotion: 'angry',
            emotionLabel: '怒',
            image: 'images/angry.jpg',
            demo: true
        }
    ];

    const goatHoverMap = {
        'images/joy.png': { hoverSrc: 'images/joy_hover.png', intervalMs: 240 },
        'images/fun.png': { hoverSrc: 'images/fun_hover.png', intervalMs: 260 },
        'images/sad.png': { hoverSrc: 'images/sad_hover.png', intervalMs: 360 },
        'images/angry.jpg': { hoverSrc: 'images/angry_hover.png', intervalMs: 300 }
    };
    const loadedHoverImages = {};
    const reducedMotion = window.matchMedia(
        '(prefers-reduced-motion: reduce)'
    ).matches;
    const $historyList = $('#history-list');

    if (!reducedMotion) {
        Object.keys(goatHoverMap).forEach(function (baseSrc) {
            const hoverSrc = goatHoverMap[baseSrc].hoverSrc;
            const image = new Image();
            image.onload = function () {
                loadedHoverImages[hoverSrc] = true;
            };
            image.src = hoverSrc;
        });
    }

    function formatDate(date) {
        const parts = date.split('-');
        return parts[0] + '年' + Number(parts[1]) + '月' + Number(parts[2]) + '日';
    }

    function formatMonth(date) {
        const parts = date.split('-');
        return parts[0] + '年' + Number(parts[1]) + '月';
    }

    function createCard(item, number) {
        const $card = $('<article>')
            .addClass('history-card ' + item.emotion)
            .attr('data-analysis-id', item.id)
            .attr('data-demo', item.demo ? 'true' : 'false');
        const $envelopeTop = $('<div>').addClass('envelope-top');
        const $emotionRow = $('<div>').addClass('history-top');
        const $emotion = $('<div>').addClass('history-emotion');
        const $emotionBar = $('<span>').addClass('emotion-color');
        const $emotionLabel = $('<span>')
            .addClass('emotion-label')
            .text(item.emotionLabel);
        const $date = $('<time>')
            .attr('datetime', item.date)
            .text(formatDate(item.date));
        const $button = $('<button>')
            .attr('type', 'button')
            .addClass('detail-button')
            .attr('data-analysis-id', item.id)
            .attr('data-matching-id', item.matchingId ? String(item.matchingId) : '')
            .text('分析結果を見る 〉');
        const $mascot = $('<img>')
            .addClass('history-goat')
            .attr('src', item.image)
            .attr('alt', item.emotionLabel);

        $envelopeTop.append(
            $('<span>').text('ANALYSIS No.' + String(number).padStart(3, '0')),
            $('<span>').addClass('postmark').text('AI RECORD')
        );
        $emotion.append($emotionBar, $emotionLabel);
        $emotionRow.append($emotion, $date);
        $card.append($envelopeTop);
        $card.append($emotionRow);
        $card.append($('<h3>').addClass('history-title').text(item.title));
        $card.append($('<p>').addClass('history-description').text(item.summary));
        $card.append($('<div>').addClass('history-footer').append($button, $mascot));

        return $card;
    }

    function stopGoatAnimations() {
        $historyList.find('.history-card').each(function () {
            const $card = $(this);
            const timer = $card.data('goatHoverTimer');
            if (timer) {
                clearInterval(timer);
                $card.removeData('goatHoverTimer');
            }

            const $goat = $card.find('.history-goat');
            const baseSrc = $goat.data('baseSrc');
            if (baseSrc) {
                $goat.attr('src', baseSrc);
            }
        });
    }

    function renderHistory(filter) {
        stopGoatAnimations();

        const sortedItems = historyItems.slice().sort(function (first, second) {
            return second.date.localeCompare(first.date);
        });
        const analysisNumbers = {};
        sortedItems.forEach(function (item, index) {
            analysisNumbers[item.id] = index + 1;
        });
        const filteredItems = sortedItems.filter(function (item) {
            return filter === 'all' || item.emotion === filter;
        });
        const $emptyMessage = $('#history-empty');

        $historyList.empty();
        if (filteredItems.length === 0) {
            $emptyMessage.prop('hidden', false);
            return;
        }

        $emptyMessage.prop('hidden', true);
        const monthGroups = {};

        filteredItems.forEach(function (item) {
            const month = formatMonth(item.date);
            if (!monthGroups[month]) {
                monthGroups[month] = $('<section>')
                    .addClass('history-month')
                    .append($('<h3>').addClass('month-title').text(month))
                    .append($('<div>').addClass('month-cards'));
                $historyList.append(monthGroups[month]);
            }

            monthGroups[month].find('.month-cards').append(
                createCard(item, analysisNumbers[item.id])
            );
        });
    }

    function animateCount(total) {
        const $count = $('#analysis-count');
        if (reducedMotion) {
            $count.text(total);
            return;
        }

        const startTime = performance.now();
        const duration = 850;

        function updateCount(currentTime) {
            const progress = Math.min((currentTime - startTime) / duration, 1);
            $count.text(Math.round(total * progress));
            if (progress < 1) {
                requestAnimationFrame(updateCount);
            }
        }

        requestAnimationFrame(updateCount);
    }

    $('#emotion-filter').on('click', '.filter-button', function () {
        const $button = $(this);
        $('#emotion-filter .filter-button').removeClass('active');
        $button.addClass('active');
        renderHistory($button.attr('data-filter'));
    });

    $historyList.on('click', '.detail-button', function () {
        const matchingId = $(this).attr('data-matching-id');
        if (matchingId) {
            window.location.href = `review2.html?matching_id=${encodeURIComponent(matchingId)}`;
            return;
        }
        window.location.href = 'review2.html';
    });

    if (!reducedMotion) {
        $historyList.on('mouseenter', '.history-card', function () {
            const $card = $(this);
            const $goat = $card.find('.history-goat');
            const baseSrc = $goat.data('baseSrc') || $goat.attr('src');
            const config = goatHoverMap[baseSrc];

            if (!config) {
                return;
            }

            $goat.data('baseSrc', baseSrc);
            const oldTimer = $card.data('goatHoverTimer');
            if (oldTimer) {
                clearInterval(oldTimer);
            }

            let showingHover = true;
            if (loadedHoverImages[config.hoverSrc]) {
                $goat.attr('src', config.hoverSrc);
            }

            const timer = setInterval(function () {
                showingHover = !showingHover;
                if (showingHover && loadedHoverImages[config.hoverSrc]) {
                    $goat.attr('src', config.hoverSrc);
                } else {
                    $goat.attr('src', baseSrc);
                }
            }, config.intervalMs);

            $card.data('goatHoverTimer', timer);
        });

        $historyList.on('mouseleave', '.history-card', function () {
            const $card = $(this);
            const timer = $card.data('goatHoverTimer');
            if (timer) {
                clearInterval(timer);
                $card.removeData('goatHoverTimer');
            }

            const $goat = $card.find('.history-goat');
            const baseSrc = $goat.data('baseSrc');
            if (baseSrc) {
                $goat.attr('src', baseSrc);
            }
        });
    }

    // ログイン中はバックエンドのマッチング履歴からAI分析対象一覧を取得
    if (api && api.isLoggedIn()) {
        try {
            const matchings = await api.request('/api/purchases/matchings');
            if (Array.isArray(matchings) && matchings.length > 0) {
                historyItems = matchings.map(function (m) {
                    const meta = api.emotionCodeToMeta(m.category_code);
                    const dateStr = (m.created_at || '').slice(0, 10) || '2026-12-01';
                    const contentSnippet = (m.content || '').length > 55
                        ? m.content.slice(0, 55) + '…'
                        : (m.content || '会話のAI分析結果を確認できます。');
                    return {
                        id: 'matching-' + m.matching_id,
                        matchingId: m.matching_id,
                        date: dateStr,
                        title: m.title,
                        summary: contentSnippet,
                        emotion: meta.key,
                        emotionLabel: meta.label,
                        image: meta.image,
                        demo: false,
                    };
                });
                $('.demo-note').hide();
            }
        } catch (_err) {
            // バックエンド未起動時はデモデータを維持
        }
    }

    renderHistory('all');
    animateCount(historyItems.length);
});
