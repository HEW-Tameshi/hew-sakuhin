$(document).ready(function () {

    // API 連携状態管理
    const api = window.KokoroApi || null;
    const staticFallbackHtml = $('#letter-list').html();
    let selectedLetter = null;
    let createdChatInfo = null;
    let currentTabMode = 'new';

    function escapeHtml(str) {
        return String(str == null ? '' : str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    // 投稿日時の表示
    function formatPostedTime(minutes) {
        if (minutes < 1) {
            return 'たった今';
        }
        else if (minutes < 60) {
            return minutes + '分前';
        }
        else if (minutes < 1440) {
            return Math.floor(minutes / 60) + '時間前';
        }
        else {
            return Math.floor(minutes / 1440) + '日前';
        }
    }

    function initPostedTimes() {
        $('.posted-time').each(function () {
            if ($(this).attr('data-posted-at')) return;
            let minutes = Number($(this).attr('data-minutes-ago')) || 0;
            let postedAt = Date.now() - minutes * 60000;
            $(this).attr('data-posted-at', postedAt);
        });
    }

    function updatePostedTimes() {
        $('.posted-time').each(function () {
            let postedAt = Number($(this).attr('data-posted-at'));
            if (!Number.isFinite(postedAt)) return;
            let minutes = Math.max(
                0,
                Math.floor((Date.now() - postedAt) / 60000)
            );
            $(this).text(formatPostedTime(minutes));
        });
    }

    function initLetterCallIcons() {
        $('.letter').each(function () {
            let call = $(this).attr('data-call');
            $(this).find('.chat-option').addClass('selected');
            $(this).find('.phone-option')
                .toggleClass('selected', call === 'yes');
        });
    }

    function applyActiveTabFilter() {
        if (currentTabMode === 'express') {
            $('.letter').hide();
            $('.letter.express').show();
        } else {
            $('.letter').show();
        }
    }

    function buildLetterCardHtml(post) {
        const meta = api ? api.emotionCodeToMeta(post.category_code) : { key: 'fun', image: 'images/fun.png' };
        const createdMs = post.created_at ? new Date(post.created_at).getTime() : Date.now();
        const safeCreatedMs = Number.isFinite(createdMs) ? createdMs : Date.now();
        const minutesAgo = Math.max(0, Math.floor((Date.now() - safeCreatedMs) / 60000));
        const safeContent = escapeHtml(post.content || '').replace(/\r?\n/g, '<br>');

        return [
            `<div class="letter ${meta.key}" data-call="yes" data-letter-id="${post.letter_id}" data-seller-code="${escapeHtml(post.seller_code)}" data-seller-name="${escapeHtml(post.seller_nickname || '')}" data-is-owner="${post.is_owner ? 'true' : 'false'}" data-point="${post.point}" data-duration="${post.desired_duration}">`,
            '    <div class="emotion-color"></div>',
            '    <div class="letter-top">',
            '        <div class="category-group">',
            `            <p class="category">${escapeHtml(post.category_name || meta.label)}</p>`,
            '        </div>',
            `        <span class="posted-time" data-posted-at="${safeCreatedMs}">${formatPostedTime(minutesAgo)}</span>`,
            '    </div>',
            '    <div class="letter-title">',
            `        <h2>${escapeHtml(post.title)}</h2>`,
            '    </div>',
            '    <div class="letter-content">',
            `        <p class="description">${safeContent}</p>`,
            '    </div>',
            '    <div class="letter-footer">',
            '        <div class="letter-info">',
            `            <span>${post.point}pt</span>`,
            '            <span>/</span>',
            `            <span>${post.desired_duration}分</span>`,
            '        </div>',
            '        <div class="talk-icons">',
            '            <img class="chat-option selected chat-icon" src="images/chat.png" alt="チャット">',
            '            <img class="phone-option selected call-icon" src="images/telefone.png" alt="通話">',
            '        </div>',
            '    </div>',
            `    <img class="goat" src="${meta.image}" alt="感情">`,
            '</div>'
        ].join('\n');
    }

    async function loadPostsFromApi(keyword) {
        if (!api) return;
        const trimmed = (keyword || '').trim();
        const query = trimmed ? `?q=${encodeURIComponent(trimmed)}` : '';
        try {
            const posts = await api.request(`/api/posts${query}`);
            if (!Array.isArray(posts)) return;

            if (posts.length > 0) {
                $('#letter-list').html(posts.map(buildLetterCardHtml).join('\n'));
                initPostedTimes();
                updatePostedTimes();
                initLetterCallIcons();
                applyActiveTabFilter();
            } else if (trimmed) {
                $('#letter-list').html(
                    '<p style="grid-column:1/-1;text-align:center;color:#7a656a;padding:32px 16px;">該当する手紙が見つかりませんでした。</p>'
                );
            } else {
                // DBに出品がまだ無い場合は既存サンプルを維持
                $('#letter-list').html(staticFallbackHtml);
                initPostedTimes();
                updatePostedTimes();
                initLetterCallIcons();
                applyActiveTabFilter();
            }
        } catch (_err) {
            // バックエンド未起動時は静的カードを表示したままにする
        }
    }

    initPostedTimes();
    updatePostedTimes();
    setInterval(updatePostedTimes, 60000);
    initLetterCallIcons();

    // 検索入力のバックエンド連動（デバウンス）
    let searchTimer = null;
    $('.search input').on('input', function () {
        const keyword = $(this).val();
        if (searchTimer) clearTimeout(searchTimer);
        searchTimer = setTimeout(function () {
            loadPostsFromApi(keyword);
        }, 300);
    });

    // 初期同期：ポイント・通知アイコン・プロフィールアイコン・出品一覧
    if (api) {
        api.syncUserPoints();
        if (api.isLoggedIn()) {
            api.request('/api/notifications').then(function (res) {
                if (res && typeof res.unread_count === 'number') {
                    updateNotice(res.unread_count > 0);
                }
            }).catch(function () {});

            api.request('/api/users/me').then(function (me) {
                if (me && me.profile_image) {
                    $('.top-menu .user img').attr('src', api.resolveAssetUrl(me.profile_image, 'images/goat.png'));
                }
            }).catch(function () {});
        }
        loadPostsFromApi('');
    }

    $('#newtab').on('click', function () {
        currentTabMode = 'new';
        applyActiveTabFilter();
        $('#newtab').addClass('active');
        $('#expresstab').removeClass('active');
    });

    $('#expresstab').on('click', function () {
        currentTabMode = 'express';
        applyActiveTabFilter();
        $('#expresstab').addClass('active');
        $('#newtab').removeClass('active');
    });

    // 出品カード右下のヤギ：ホバー時に耳や感情エフェクトをコマ送りアニメーション
    const CARD_GOAT_HOVER_MAP = {
        'images/joy.png': { hoverSrc: 'images/joy_hover.png', intervalMs: 240 },
        'images/happy.jpg': { hoverSrc: 'images/joy_hover.png', intervalMs: 240 },
        'images/fun.png': { hoverSrc: 'images/fun_hover.png', intervalMs: 260 },
        'images/normal.png': { hoverSrc: 'images/normal_hover.png', intervalMs: 280 },
        'images/sad.png': { hoverSrc: 'images/sad_hover.png', intervalMs: 360 },
        'images/angry.jpg': { hoverSrc: 'images/angry_hover.png', intervalMs: 300 },
    };

    const cardGoatLoaded = {};
    Object.keys(CARD_GOAT_HOVER_MAP).forEach(function (baseSrc) {
        const hoverSrc = CARD_GOAT_HOVER_MAP[baseSrc].hoverSrc;
        const preImg = new Image();
        preImg.onload = function () {
            cardGoatLoaded[hoverSrc] = true;
        };
        preImg.src = hoverSrc;
    });

    $(document).on('mouseenter', '.letter', function () {
        const $card = $(this);
        const $goat = $card.find('.goat');
        if ($goat.length === 0) return;

        const baseSrc = $goat.data('baseSrc') || $goat.attr('src');
        const config = CARD_GOAT_HOVER_MAP[baseSrc];
        if (!config) return;

        $goat.data('baseSrc', baseSrc);

        const prevTimer = $card.data('goatHoverTimer');
        if (prevTimer) {
            clearInterval(prevTimer);
        }

        let showingHover = true;
        if (cardGoatLoaded[config.hoverSrc]) {
            $goat.attr('src', config.hoverSrc);
        }

        const timerId = setInterval(function () {
            showingHover = !showingHover;
            if (showingHover && cardGoatLoaded[config.hoverSrc]) {
                $goat.attr('src', config.hoverSrc);
            } else {
                $goat.attr('src', baseSrc);
            }
        }, config.intervalMs);

        $card.data('goatHoverTimer', timerId);
    });

    $(document).on('mouseleave', '.letter', function () {
        const $card = $(this);
        const timerId = $card.data('goatHoverTimer');
        if (timerId) {
            clearInterval(timerId);
            $card.removeData('goatHoverTimer');
        }
        const $goat = $card.find('.goat');
        const baseSrc = $goat.data('baseSrc');
        if (baseSrc) {
            $goat.attr('src', baseSrc);
        }
    });

    // 購入ステップを切り替える
    function showPurchaseStep(step) {
        $('.purchase-step').removeClass('is-active');
        $(step).addClass('is-active');
    }

    // 出品カードをクリック
    $(document).on('click', '.letter', function () {
        let title = $(this).find('.letter-title h2').text();
        let description = $(this).find('.description').text();
        let category = $(this).find('.category').text();
        let point = $(this).find('.letter-info span').eq(0).text();
        let time = $(this).find('.letter-info span').eq(2).text();
        let letterId = Number($(this).attr('data-letter-id')) || null;
        let isOwner = $(this).attr('data-is-owner') === 'true';
        let durationNum = Number($(this).attr('data-duration')) || parseInt(time.replace('分', ''), 10) || 15;
        let pointNum = Number($(this).attr('data-point')) || parseInt(point.replace('pt', ''), 10) || 0;

        selectedLetter = {
            letterId: letterId,
            title: title,
            point: pointNum,
            duration: durationNum,
            isOwner: isOwner,
            sellerCode: $(this).attr('data-seller-code') || '',
        };
        createdChatInfo = null;

        $('#modal-title').text(title);
        $('#modal-description').text(description);
        $('#modal-category').text(category);
        $('#modal-point').text(point);
        $('#modal-time').text(time);

        if (isOwner) {
            $('#buybutton').prop('disabled', true).text('自分の出品です');
        } else {
            $('#buybutton').prop('disabled', false).text('購入する');
        }

        // 感情
        if ($(this).hasClass('joy')) {
            $('#modalemotion').css('background-color', '#e5bc78');
        } else if ($(this).hasClass('fun')) {
            $('#modalemotion').css('background-color', '#91be96');
        } else if ($(this).hasClass('sad')) {
            $('#modalemotion').css('background-color', '#a6a0d4');
        } else if ($(this).hasClass('angry')) {
            $('#modalemotion').css('background-color', '#dfa0a5');
        }

        // 速達
        if ($(this).hasClass('express')) {
            $('#modalexpress').show();
        } else {
            $('#modalexpress').hide();
        }

        // チャット・通話
        $('#modal-chat-icon').addClass('selected');
        if ($(this).attr('data-call') === 'yes') {
            $('#modal-call-icon').addClass('selected');
            $('#modal-call-icon').attr('alt', '通話可能');
        } else {
            $('#modal-call-icon').removeClass('selected');
            $('#modal-call-icon').attr('alt', '通話不可');
        }

        // 新しいカードを開く時は詳細画面に戻す
        showPurchaseStep('#detailStep');
        $('#detailmodal').fadeIn();
    });

    $('#detailclose').on('click', function () {
        $('#detailmodal').fadeOut();
        showPurchaseStep('#detailStep');
    });

    $('#detailmodal').on('click', function (event) {
        if (event.target === this) {
            $(this).fadeOut();
            showPurchaseStep('#detailStep');
        }
    });

    /* 詳細 → 購入確認 */
    $('#buybutton').on('click', function () {
        let point = $('#modal-point').text();
        let pointNumber = parseInt(point.replace('pt', ''), 10);
        let userPoint = parseInt($('#userpoint').text().replace('pt', ''), 10);
        let afterPoint = userPoint - pointNumber;

        if (afterPoint < 0) {
            afterPoint = 0;
        }

        $('#confirmTitle').text($('#modal-title').text());
        $('#confirmPoint').text(pointNumber);
        $('#beforePoint').text(userPoint + 'pt');
        $('#afterPoint').text(afterPoint + 'pt');
        showPurchaseStep('#confirmStep');
    });

    /* 購入確認 → 詳細 */
    $('#cancelBuyBtn').on('click', function () {
        showPurchaseStep('#detailStep');
    });

    /* 購入確認 → 購入完了 */
    $('#confirmBuyBtn').on('click', async function () {
        let pointNumber = parseInt($('#confirmPoint').text(), 10) || 0;
        let userPoint = parseInt($('#userpoint').text().replace(/[^0-9]/g, ''), 10) || 0;

        // バックエンドの出品カードを購入する場合は実APIを呼び出す
        if (api && selectedLetter && selectedLetter.letterId) {
            if (!api.isLoggedIn()) {
                alert('手紙を購入するにはログインが必要です。ログイン画面へ移動します。');
                location.href = 'login.html';
                return;
            }

            const $btn = $(this);
            $btn.prop('disabled', true).text('購入処理中...');
            try {
                const purchase = await api.request('/api/purchases', {
                    method: 'POST',
                    body: { letter_id: selectedLetter.letterId },
                });

                const balanceRes = await api.syncUserPoints();
                const remainingPoint = balanceRes && typeof balanceRes.balance === 'number'
                    ? balanceRes.balance
                    : Math.max(0, userPoint - pointNumber);
                $('#remainingPoint').text(remainingPoint + 'pt');

                // チャットルームを自動作成して遷移パラメータを保持
                try {
                    const chat = await api.request('/api/chats', {
                        method: 'POST',
                        body: { matching_id: purchase.matching_id },
                    });
                    createdChatInfo = {
                        chatCode: chat.chat_code,
                        matchingId: purchase.matching_id,
                        minutes: selectedLetter.duration || 15,
                    };
                } catch (_chatErr) {
                    createdChatInfo = {
                        chatCode: '',
                        matchingId: purchase.matching_id,
                        minutes: selectedLetter.duration || 15,
                    };
                }

                showPurchaseStep('#completeStep');
                loadPostsFromApi($('.search input').val());
            } catch (err) {
                alert(err.message || '購入処理に失敗しました。');
            } finally {
                $btn.prop('disabled', false).text('購入を確定する');
            }
            return;
        }

        // サンプルカード用デモフォールバック
        let remainingPoint = Math.max(0, userPoint - pointNumber);
        $('#remainingPoint').text(remainingPoint + 'pt');
        showPurchaseStep('#completeStep');
    });

    /* 購入完了 → チャット画面 */
    $('#startChatBtn').on('click', function () {
        if (createdChatInfo && createdChatInfo.chatCode) {
            const params = new URLSearchParams({
                chat_code: createdChatInfo.chatCode,
                matching_id: String(createdChatInfo.matchingId || ''),
                minutes: String(createdChatInfo.minutes || 15),
            });
            location.href = `chat-room.html?${params.toString()}`;
            return;
        }
        location.href = 'chat-room.html';
    });
});

/* 通知の有無でポストを切り替える */
function updateNotice(hasNotice) {

    const mailbox = document.getElementById("notice-mailbox");
    const notice = document.querySelector(".notice");

    if (!mailbox || !notice) return;

    if (hasNotice) {
        mailbox.src = "images/correio-full.png";
        notice.classList.add("has-notice");
    } else {
        mailbox.src = "images/correio.png";
        notice.classList.remove("has-notice");
    }

}

/* 動作確認 */
updateNotice(false);//trueにすると通知あり、falseにすると通知なし