$(document).ready(async function () {
    const api = window.KokoroApi || null;
    const urlParams = new URLSearchParams(window.location.search);
    let matchingId = Number(urlParams.get('matching_id')) || null;
    let selectedRating = 0;

    const DEFAULT_SUMMARY =
        '・相談内容を最後まで丁寧に聞いていました\n' +
        '・相手の気持ちに共感する言葉が多く見られました\n' +
        '・落ち着いた雰囲気で会話を進めていました\n' +
        '・相手が安心して話せる対応ができていました';

    let typingTimer = null;

    function typeSummary(text) {
        if (typingTimer) {
            clearInterval(typingTimer);
            typingTimer = null;
        }
        $('#summarytext').text('');
        let count = 0;
        typingTimer = setInterval(function () {
            $('#summarytext').text($('#summarytext').text() + text.charAt(count));
            count++;
            if (count >= text.length) {
                clearInterval(typingTimer);
                typingTimer = null;
            }
        }, 20);
    }

    // ポイント追加購入リンク
    $('#pointbuy').css('cursor', 'pointer').on('click', function () {
        window.location.href = 'point.html';
    });

    // ログイン中の同期：所持ポイント・マッチング解決・AIまとめ生成
    let summaryText = DEFAULT_SUMMARY;
    if (api && api.isLoggedIn()) {
        api.syncUserPoints();

        if (!matchingId) {
            try {
                const matchings = await api.request('/api/purchases/matchings');
                if (Array.isArray(matchings) && matchings.length > 0) {
                    matchingId = matchings[0].matching_id;
                }
            } catch (_err) {
                // 取得失敗時はデモまとめへフォールバック
            }
        }

        if (matchingId) {
            $('#summarytext').text('AIが今回の会話をまとめています...');
            try {
                const analysis = await api.request(`/api/ai/matchings/${matchingId}/analyze`, {
                    method: 'POST',
                });
                if (analysis) {
                    sessionStorage.setItem('latest_ai_analysis', JSON.stringify(analysis));
                    if (Array.isArray(analysis.summary_points) && analysis.summary_points.length > 0) {
                        summaryText = analysis.summary_points.map(function (line) {
                            return line.startsWith('・') ? line : '・' + line;
                        }).join('\n');
                    }
                }
            } catch (_aiErr) {
                // AI分析API利用不可・制限時はデフォルトまとめを使用
            }
        }
    }

    typeSummary(summaryText);

    // 星をクリックした時
    $('.star').click(function () {
        let starNumber = $(this).index();
        selectedRating = starNumber + 1;

        $('.star').text('☆');
        $('.star').removeClass('active');

        $('.star').each(function (index) {
            if (index <= starNumber) {
                $(this).text('★');
                $(this).addClass('active');
            }
        });

        $('#ratingtext').text(selectedRating + ' / 5');
    });

    // チップを選択した時
    $('.tipbutton').click(function () {
        $('.tipbutton').removeClass('active');
        $(this).addClass('active');
        let point = $(this).attr('data-point');
        $('#point').text(point);
    });

    let pointAfterSending = 0;

    // 「送信」を押したとき
    $('#sendbutton').click(function () {
        if (api && api.isLoggedIn() && matchingId && selectedRating === 0) {
            alert('星評価（1〜5）を選択してください。');
            return;
        }

        const tipPoint = Number($('#point').text()) || 0;
        const currentPoint = Number(
            $('#userpoint').text().replace(/[^0-9]/g, '')
        ) || 0;

        pointAfterSending = currentPoint - tipPoint;

        $('#confirmTipPoint').text(tipPoint);
        $('#sendBeforePoint').text(currentPoint + 'pt');
        $('#sendAfterPoint').text(pointAfterSending + 'pt');

        if (pointAfterSending < 0) {
            $('#sendAfterPoint').text('不足');
            $('#sendConfirmMessage').text(
                'ポイントが不足しています。チップを変更してください。'
            );
            $('#sendConfirmButton').prop('disabled', true);
        } else {
            $('#sendConfirmMessage').text(
                'レビューとチップを相手に送信します。'
            );
            $('#sendConfirmButton').prop('disabled', false);
        }

        $('#sendconfirmmodal').css('display', 'flex');
    });

    // キャンセル
    $('#sendCancelButton, #sendconfirmclose').click(function () {
        $('#sendconfirmmodal').hide();
    });

    // モーダルの黒い背景を押したとき
    $('#sendconfirmmodal').click(function (event) {
        if (event.target === this) {
            $('#sendconfirmmodal').hide();
        }
    });

    // 送信を確定
    $('#sendConfirmButton').click(async function () {
        if (pointAfterSending < 0) {
            return;
        }

        const tipPoint = Number($('#point').text()) || 0;
        const comment = ($('#comment').val() || '').trim();

        if (api && api.isLoggedIn() && matchingId) {
            const $btn = $(this);
            $btn.prop('disabled', true).text('送信中...');
            try {
                await api.request('/api/reviews', {
                    method: 'POST',
                    body: {
                        matching_id: matchingId,
                        rating: selectedRating || 5,
                        comment: comment || null,
                        tip_amount: tipPoint,
                    },
                });
                await api.syncUserPoints();
                window.location.href = `review2.html?matching_id=${encodeURIComponent(matchingId)}`;
                return;
            } catch (err) {
                // 既にレビュー済み（409）の場合は結果画面へ進める
                if (err && err.status === 409) {
                    window.location.href = `review2.html?matching_id=${encodeURIComponent(matchingId)}`;
                    return;
                }
                alert(err.message || 'レビューの送信に失敗しました。');
                $btn.prop('disabled', false).text('送信を確定する');
                return;
            }
        }

        $('#userpoint').text(pointAfterSending + 'pt');
        window.location.href = 'review2.html';
    });

    $('#closebutton').click(function () {
        window.location.href = 'index.html';
    });
});