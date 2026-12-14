$(document).ready(function () {
    // デモ用データです。実際のAI分析結果ではありません。
    const historyItems = [
        {
            date: '2026-12-14',
            title: '最近の学校生活について',
            summary: '前向きな気持ちが多く見られました。',
            emotion: 'fun',
            emotionLabel: '楽',
            image: 'images/fun.png',
            demo: true
        },
        {
            date: '2026-12-10',
            title: '将来についての不安',
            summary: '将来に対する不安や悩みが見られました。',
            emotion: 'sad',
            emotionLabel: '悲',
            image: 'images/sad.png',
            demo: true
        },
        {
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

    Object.keys(goatHoverMap).forEach(function (baseSrc) {
        const hoverSrc = goatHoverMap[baseSrc].hoverSrc;
        const image = new Image();
        image.onload = function () {
            loadedHoverImages[hoverSrc] = true;
        };
        image.src = hoverSrc;
    });

    function formatDate(date) {
        const parts = date.split('-');
        return parts[0] + '年' + Number(parts[1]) + '月' + Number(parts[2]) + '日';
    }

    function formatMonth(date) {
        const parts = date.split('-');
        return parts[0] + '年' + Number(parts[1]) + '月';
    }

    function createCard(item) {
        const $card = $('<article>')
            .addClass('history-card ' + item.emotion)
            .attr('data-emotion', item.emotion)
            .attr('data-demo', item.demo ? 'true' : 'false');
        const $top = $('<div>').addClass('history-top');
        const $emotion = $('<div>').addClass('history-emotion');
        const $date = $('<time>')
            .attr('datetime', item.date)
            .text(formatDate(item.date));
        const $label = $('<span>').addClass('emotion-label').text(item.emotionLabel);

        $emotion.append($('<div>').addClass('emotion-color'), $label);
        $top.append($emotion, $date);
        $card.append($top);
        $card.append($('<h3>').addClass('history-title').text(item.title));
        $card.append($('<p>').addClass('history-description').text(item.summary));

        const $button = $('<button>')
            .attr('type', 'button')
            .addClass('detail-button')
            .text('分析結果を見る 〉');
        $card.append($('<div>').addClass('history-footer').append($button));
        $card.append(
            $('<img>')
                .addClass('history-goat')
                .attr('src', item.image)
                .attr('alt', item.emotionLabel)
        );

        return $card;
    }

    function renderHistory() {
        $('#history-list .history-card').each(function () {
            const timer = $(this).data('goatHoverTimer');
            if (timer) {
                clearInterval(timer);
            }
        });

        const keyword = $('#history-search').val().trim().toLocaleLowerCase();
        const emotion = $('#emotion-filter').val();
        const filteredItems = historyItems
            .filter(function (item) {
                const matchesKeyword = (item.title + ' ' + item.summary)
                    .toLocaleLowerCase()
                    .includes(keyword);
                const matchesEmotion = emotion === 'all' || item.emotion === emotion;
                return matchesKeyword && matchesEmotion;
            })
            .sort(function (first, second) {
                return second.date.localeCompare(first.date);
            });

        const $list = $('#history-list').empty();
        const $empty = $('#history-empty');

        if (historyItems.length === 0) {
            $empty.text('まだ分析履歴がありません。').prop('hidden', false);
            return;
        }

        if (filteredItems.length === 0) {
            $empty.text('該当する分析履歴がありません。').prop('hidden', false);
            return;
        }

        $empty.prop('hidden', true);
        const months = {};

        filteredItems.forEach(function (item) {
            const month = formatMonth(item.date);
            if (!months[month]) {
                months[month] = $('<section>').addClass('history-month')
                    .append($('<h2>').addClass('month-title').text(month))
                    .append($('<div>').addClass('month-cards'));
                $list.append(months[month]);
            }
            months[month].find('.month-cards').append(createCard(item));
        });
    }

    $('#history-search, #emotion-filter').on('input change', renderHistory);

    $(document).on('mouseenter', '.history-card', function () {
        const $card = $(this);
        const $goat = $card.find('.history-goat');
        const baseSrc = $goat.attr('src');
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

    $(document).on('mouseleave', '.history-card', function () {
        const $card = $(this);
        const timer = $card.data('goatHoverTimer');
        if (timer) {
            clearInterval(timer);
            $card.removeData('goatHoverTimer');
        }
        $card.find('.history-goat').each(function () {
            const baseSrc = $(this).data('baseSrc');
            if (baseSrc) {
                $(this).attr('src', baseSrc);
            }
        });
    });

    $(document).on('click', '.detail-button', function () {
        // TODO: 履歴IDに対応したら、選んだ結果を review2.html に渡します。
        window.location.href = 'review2.html';
    });

    renderHistory();
});
