$(document).ready(async function () {
    const api = window.KokoroApi || null;
    const urlParams = new URLSearchParams(window.location.search);
    let matchingId = Number(urlParams.get('matching_id')) || null;

    // デフォルト（未ログイン・未接続時フォールバック）
    let analysisData = {
        overall_evaluation: 'とても良い',
        embrace_score: 95,
        empathy_score: 88,
        logic_score: 72,
        personality_type: '相手を安心させるタイプ',
        personality_description: '相手の気持ちに寄り添い、安心感を与えることができるタイプです。',
        title_badge: '言語化の神',
    };

    let rankProgressPercent = 35;

    if (api && api.isLoggedIn()) {
        api.syncUserPoints();

        // セッションに直前の分析結果があれば優先利用
        let cachedAnalysis = null;
        try {
            const raw = sessionStorage.getItem('latest_ai_analysis');
            if (raw) {
                const parsed = JSON.parse(raw);
                if (!matchingId || parsed.matching_id === matchingId) {
                    cachedAnalysis = parsed;
                }
            }
        } catch (_parseErr) {
            cachedAnalysis = null;
        }

        if (cachedAnalysis) {
            analysisData = Object.assign({}, analysisData, cachedAnalysis);
        } else {
            try {
                if (!matchingId) {
                    const matchings = await api.request('/api/purchases/matchings');
                    if (Array.isArray(matchings) && matchings.length > 0) {
                        matchingId = matchings[0].matching_id;
                    }
                }
                if (matchingId) {
                    const fetched = await api.request(`/api/ai/matchings/${matchingId}/analyze`, {
                        method: 'POST',
                    });
                    if (fetched) {
                        analysisData = Object.assign({}, analysisData, fetched);
                        sessionStorage.setItem('latest_ai_analysis', JSON.stringify(fetched));
                    }
                }
            } catch (_aiErr) {
                // バックエンド未起動・AI枠超過時はデフォルト表示を維持
            }
        }

        // ランク進捗をバックエンドから取得
        try {
            const rank = await api.request('/api/ranks/me');
            if (rank) {
                const currentLabel = rank.current_rank_name || 'Lv1';
                const nextLabel = rank.next_rank_name || 'MAX';
                const $rankSpans = $('#rankline > span');
                if ($rankSpans.length >= 2) {
                    $rankSpans.eq(0).text(currentLabel);
                    $rankSpans.eq(1).text(nextLabel);
                }
                if (typeof rank.progress_percent === 'number') {
                    rankProgressPercent = Math.max(0, Math.min(100, rank.progress_percent));
                }
                if (rank.points_to_next_rank != null && rank.next_rank_name) {
                    $('#ranktext').text(`あと${rank.points_to_next_rank}ptで${rank.next_rank_name}`);
                } else {
                    $('#ranktext').text(`現在のランク：${currentLabel}（最高ランク達成！）`);
                }
            }
        } catch (_rankErr) {
            // ランク取得失敗時はデフォルト表示
        }
    }

    // 総合評価・タイプ・説明・肩書きを反映
    $('#todayresult h2').text(analysisData.overall_evaluation || 'とても良い');
    $('#personalitytext').text(analysisData.personality_type || '相手を安心させるタイプ');
    $('#personality-description').text(
        analysisData.personality_description ||
        '相手の気持ちに寄り添い、安心感を与えることができるタイプです。'
    );
    $('#titlename').text(analysisData.title_badge || '言語化の神');

    // 分析の点数
    const score1 = Math.max(0, Math.min(100, Number(analysisData.embrace_score) || 0));
    const score2 = Math.max(0, Math.min(100, Number(analysisData.empathy_score) || 0));
    const score3 = Math.max(0, Math.min(100, Number(analysisData.logic_score) || 0));

    // スコアバーアニメーション
    $('#bar1').animate({ width: score1 + '%' }, 1000);
    $('#bar2').animate({ width: score2 + '%' }, 1200);
    $('#bar3').animate({ width: score3 + '%' }, 1400);

    // 点数カウントアップ
    let number1 = 0;
    let number2 = 0;
    let number3 = 0;

    const timer = setInterval(function () {
        if (number1 < score1) {
            number1++;
            $('#score1').text(number1);
        }
        if (number2 < score2) {
            number2++;
            $('#score2').text(number2);
        }
        if (number3 < score3) {
            number3++;
            $('#score3').text(number3);
        }
        if (number1 >= score1 && number2 >= score2 && number3 >= score3) {
            $('#score1').text(score1);
            $('#score2').text(score2);
            $('#score3').text(score3);
            clearInterval(timer);
        }
    }, 15);

    // ランクバーを動かす
    $('#rankpoint').animate({ left: rankProgressPercent + '%' }, 1500);

    // プロフィールに追加（ログイン時は PATCH /api/users/me の自己紹介へ反映）
    $('#profilebutton').click(async function () {
        const $btn = $(this);
        if (api && api.isLoggedIn()) {
            $btn.prop('disabled', true).text('追加中...');
            try {
                const intro = `【肩書き】${analysisData.title_badge} / ${analysisData.personality_type}`;
                const updated = await api.request('/api/users/me', {
                    method: 'PATCH',
                    body: { introduction: intro },
                });
                if (updated) {
                    api.setCurrentUser(updated);
                }
                $btn.text('追加しました！');
            } catch (err) {
                alert(err.message || 'プロフィールへの追加に失敗しました。');
                $btn.prop('disabled', false).text('プロフィールに追加');
            }
            return;
        }
        $btn.text('追加しました！');
    });

    // 閉じる
    $('#closebutton').click(function () {
        window.location.href = 'index.html';
    });
});