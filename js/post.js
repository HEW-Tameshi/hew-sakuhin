$(document).ready(function () {

    // 感情の切り替え
    const EMOTION_MAP = {
        joy: {
            color: '#e5bc78',
            detailColor: '#e6a23c',
            image: 'images/joy.png'
        },
        fun: {
            color: '#91be96',
            detailColor: '#65a765',
            image: 'images/fun.png'
        },
        sad: {
            color: '#a6a0d4',
            detailColor: '#7772c9',
            image: 'images/sad.png'
        },
        angry: {
            color: '#dfa0a5',
            detailColor: '#d85c5c',
            image: 'images/angry.jpg'
        }
    };

    const PREVIEW_GOAT_HOVER_MAP = {
        'images/joy.png': { hoverSrc: 'images/joy_hover.png', intervalMs: 240 },
        'images/happy.jpg': { hoverSrc: 'images/joy_hover.png', intervalMs: 240 },
        'images/fun.png': { hoverSrc: 'images/fun_hover.png', intervalMs: 260 },
        'images/normal.png': { hoverSrc: 'images/normal_hover.png', intervalMs: 280 },
        'images/sad.png': { hoverSrc: 'images/sad_hover.png', intervalMs: 360 },
        'images/angry.jpg': { hoverSrc: 'images/angry_hover.png', intervalMs: 300 }
    };

    let selectedEmotion = '';
    let previewGoatTimer = null;
    let previewBaseSrc = 'images/normal.png';
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

    Object.values(PREVIEW_GOAT_HOVER_MAP).forEach(function (item) {
        const hoverImage = new Image();
        hoverImage.src = item.hoverSrc;
    });

    function stopPreviewGoatHover() {
        clearInterval(previewGoatTimer);
        previewGoatTimer = null;
        $('#goat').attr('src', previewBaseSrc);
    }

    function startPreviewGoatHover() {
        stopPreviewGoatHover();
        if (reducedMotion.matches) return;

        const hoverData = PREVIEW_GOAT_HOVER_MAP[previewBaseSrc];
        if (!hoverData) return;

        const hoverImage = new Image();
        hoverImage.onload = function () {
            let showingHover = false;
            previewGoatTimer = setInterval(function () {
                showingHover = !showingHover;
                $('#goat').attr('src', showingHover ? hoverData.hoverSrc : previewBaseSrc);
            }, hoverData.intervalMs);
        };
        hoverImage.src = hoverData.hoverSrc;
    }

    function updateEmotion(emotion) {
        stopPreviewGoatHover();
        $('#home-preview').removeClass('joy fun sad angry');
        $('#detail-preview').removeClass('joy fun sad angry');

        if (!emotion || !EMOTION_MAP[emotion]) {
            previewBaseSrc = 'images/normal.png';
            $('#goat').attr('src', previewBaseSrc);
            return;
        }

        $('#home-preview').addClass(emotion);
        $('#detail-preview').addClass(emotion);
        previewBaseSrc = EMOTION_MAP[emotion].image;
        $('#goat').attr('src', previewBaseSrc);
    }

    $('#home-preview').on('mouseenter', function () {
        startPreviewGoatHover();
    }).on('mouseleave', function () {
        stopPreviewGoatHover();
    });

    $('#emotion-options button').on('mouseenter', function () {
        const emotion = $(this).attr('id');
        updateEmotion(emotion);
    }).on('mouseleave', function () {
        updateEmotion(selectedEmotion);
    }).on('click', function () {
        $('#emotion-options button').removeClass('selected');
        $(this).addClass('selected');
        selectedEmotion = $(this).attr('id');
        updateEmotion(selectedEmotion);
    });

    // 見出しのプレビュー
    $('#post-title').on('input', function () {
        let title = $(this).val();
        if (title.trim() === '') {
            title = '見出し';
        }
        $('#home-title').text(title);
        $('#detail-title').text(title);
    });

    // 内容のプレビュー
    $('#post-description').on('input', function () {
        let text = $(this).val();
        if (text.trim() === '') {
            text = '内容がここに表示されます。';
        }
        $('#home-description').text(text);
        $('#detail-text').text(text);
    });

    // カテゴリーのプレビュー
    $('#post-category').on('change', function () {
        let category = $(this).val();
        if (category === '') {
            category = 'カテゴリー';
        }
        $('#home-category').text(category);
    });

    // 希望時間
    $('#post-time').on('input', function () {
        let time = $(this).val();
        let displayTime = time === '' ? '--分' : time + '分';
        $('#home-time').text(displayTime);
        $('#detail-time').text(displayTime);
    });

    // ポイント
    $('#post-point').on('input', function () {
        let point = $(this).val();
        let displayPoint = point === '' ? '---pt' : point + 'pt';
        $('#home-point').text(displayPoint);
        $('#detail-point').text(displayPoint);
    });

    // 通話の有無
    $('input[name="call"]').on('change', function () {
        let call = $(this).val();
        $('input[name="call"]').parent().removeClass('selected');
        $(this).parent().addClass('selected');
        $('#home-preview').attr('data-call', call);
        $('#phone-option').toggleClass('selected', call === 'yes');
        $('#detail-phone-option').toggleClass('selected', call === 'yes');
    });

    // 速達の切り替え
    $('input[name="express"]').on('change', function () {
        let express = $(this).val();
        $('input[name="express"]').parent().removeClass('selected');
        $(this).parent().addClass('selected');
        $('#home-preview').toggleClass('express', express === 'yes');
        $('#home-express').prop('hidden', express !== 'yes');
    });

    const api = window.KokoroApi || null;
    if (api) {
        api.syncUserPoints();
    }

    $('#point-note').css('cursor', 'pointer').on('click', function () {
        location.href = 'point.html';
    });

    // 出品データの送信
    $('#post-button').on('click', async function (event) {
        event.preventDefault();

        let title = $('#post-title').val();
        let text = $('#post-description').val();
        let category = $('#post-category').val();
        let time = $('#post-time').val();
        let point = $('#post-point').val();
        let call = $('input[name="call"]:checked').val();
        let express = $('input[name="express"]:checked').val();
        let agreement = $('#agreement').is(':checked');
        let timeNumber = Number(time);
        let pointNumber = Number(point);

        if (title.trim() === '') {
            alert('見出しを入力してください。');
        } else if (text.trim() === '') {
            alert('内容を入力してください。');
        } else if (time === '') {
            alert('希望時間を入力してください。');
        } else if (!Number.isInteger(timeNumber) || timeNumber < 1 || timeNumber > 60) {
            alert('希望時間は1から60の整数で入力してください。');
        } else if (point === '') {
            alert('ポイントを入力してください。');
        } else if (!Number.isInteger(pointNumber) || pointNumber < 1 || pointNumber > 9999) {
            alert('ポイントは1から9999の整数で入力してください。');
        } else if (call === undefined) {
            alert('通話の有無を選択してください。');
        } else if (express === undefined) {
            alert('速達の有無を選択してください。');
        } else if (selectedEmotion === '') {
            alert('感情を選択してください。');
        } else if (category === '') {
            alert('カテゴリーを選択してください。');
        } else if (agreement === false) {
            alert('注意事項に同意してください。');
        } else {
            if (!api || !api.isLoggedIn()) {
                alert('出品するにはログインが必要です。ログイン画面へ移動します。');
                location.href = 'login.html';
                return;
            }

            const $btn = $('#post-button');
            $btn.prop('disabled', true).text('出品中...');
            try {
                await api.request('/api/posts', {
                    method: 'POST',
                    body: {
                        title: title.trim(),
                        content: text.trim(),
                        category: category,
                        time: timeNumber,
                        point: pointNumber,
                        emotion: selectedEmotion,
                        call: call,
                        express: express
                    }
                });
                alert('出品が完了しました！');
                location.href = 'index.html';
            } catch (err) {
                alert(err.message || '通信エラーが発生しました。');
            } finally {
                $btn.prop('disabled', false).text('出品');
            }
        }
    });
});
