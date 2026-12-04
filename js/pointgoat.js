/**
 * 右下のポイント表示ヤギ（#pointgoat）コマ送りアニメーション＆インタラクション制御
 *
 * 機能：
 * 1. 普段は右下の定位置で待機ぷかぷか＆まばたき ＋ ホバーでぴょんっ
 * 2. クリックで「今○ポイントあります！追加しますか？」吹き出し＆ point.html へのショートカット表示
 * 3. ドラッグでつまみ上げ（2枚交互ジタバタ）＆離すとお尻から落下→プルンと着地
 * 4. つまんで動かしたときだけ定位置（右下）へ歩いて戻り、着いたら元の向きに戻って待機
 */
(function () {
    'use strict';

    function initPointGoat() {
        const goat = document.getElementById('pointgoat');
        if (!goat || goat.dataset.pointgoatInitialized === 'true') {
            return;
        }
        goat.dataset.pointgoatInitialized = 'true';

        // 既存の img と #userpoint を .pointgoat-body に包む（アニメーション競合を防ぐ）
        const body = document.createElement('div');
        body.className = 'pointgoat-body';
        while (goat.firstChild) {
            body.appendChild(goat.firstChild);
        }
        goat.appendChild(body);

        const goatImg = body.querySelector('img');
        if (goatImg) {
            goatImg.setAttribute('draggable', 'false');
        }

        // コマ送り用フレーム定義＆プリロード（切替時のチラつき防止）
        const FRAMES = {
            idle: 'images/pointsgoat.png',
            blink: 'images/pointsgoat_blink.png',
            walk1: 'images/pointsgoat_walk1.png',
            walk2: 'images/pointsgoat_walk2.png',
            drag1: 'images/pointsgoat_drag.png',
            drag2: 'images/pointsgoat_drag2.png',
            fall: 'images/pointsgoat_fall.png',
        };
        // 歩行は左足前・右足前の2枚を交互切替、つまみ上げはジタバタ2枚を交互切替
        const WALK_SEQUENCE = [FRAMES.walk1, FRAMES.walk2];
        const DRAG_SEQUENCE = [FRAMES.drag1, FRAMES.drag2];

        const loadedFrames = {};
        Object.keys(FRAMES).forEach(function (key) {
            const preImg = new Image();
            preImg.onload = function () {
                loadedFrames[FRAMES[key]] = true;
            };
            preImg.src = FRAMES[key];
        });
        loadedFrames[FRAMES.idle] = true;

        let currentFrameSrc = FRAMES.idle;
        function setGoatFrame(frameSrc) {
            if (!goatImg || currentFrameSrc === frameSrc) return;
            if (!loadedFrames[frameSrc]) return;
            currentFrameSrc = frameSrc;
            goatImg.src = frameSrc;
        }

        // ミニ吹き出しを生成
        const bubble = document.createElement('div');
        bubble.className = 'pointgoat-bubble';
        bubble.setAttribute('role', 'status');
        bubble.setAttribute('aria-live', 'polite');

        const bubbleText = document.createElement('p');
        bubbleText.className = 'pointgoat-bubble-text';

        const bubbleLink = document.createElement('a');
        bubbleLink.className = 'pointgoat-bubble-link';
        bubbleLink.href = 'point.html';
        bubbleLink.textContent = 'ポイント画面へ ▶';

        bubble.appendChild(bubbleText);
        bubble.appendChild(bubbleLink);
        goat.appendChild(bubble);

        const prefersReducedMotion =
            window.matchMedia &&
            window.matchMedia('(prefers-reduced-motion: reduce)').matches;

        // レイアウト基準値（各ページのCSSで指定された bottom をそのまま尊重）
        const EDGE_MARGIN = 12;
        const WALK_SPEED_PX_PER_SEC = 145;
        const WALK_FRAME_INTERVAL_MS = 160;
        const DRAG_FRAME_INTERVAL_MS = 130;
        const GRAVITY_PX_PER_SEC2 = 2200;
        const DRAG_THRESHOLD_PX = 6;
        const RETURN_HOME_DELAY_MS = 500;

        let baseBottom = parseFloat(window.getComputedStyle(goat).bottom);
        if (!Number.isFinite(baseBottom)) {
            baseBottom = 65;
        }

        function getBounds() {
            const rect = goat.getBoundingClientRect();
            const width = rect.width || 160;
            const height = rect.height || 130;
            const minX = EDGE_MARGIN;
            const maxX = Math.max(minX, window.innerWidth - width - EDGE_MARGIN);
            const maxBottom = Math.max(baseBottom, window.innerHeight - height - 10);
            return { width, height, minX, maxX, maxBottom };
        }

        function randomBlinkIntervalMs() {
            // 待機中のまばたき間隔（2.6〜5.0秒）
            return 2600 + Math.random() * 2400;
        }

        function clamp(value, min, max) {
            return Math.min(max, Math.max(min, value));
        }

        // 状態管理：'idle' | 'walking' | 'dragging' | 'falling'
        const initialBounds = getBounds();
        let x = initialBounds.maxX;
        let yBottom = baseBottom;
        let direction = -1; // -1: 元の向き（左向き）, 1: 定位置へ戻る向き（右向き）
        let state = 'idle';
        let needsReturnHome = false;
        let returnDelayMs = 0;
        let fallVelocity = 0;

        // フレームアニメーション用タイマー
        let walkFrameElapsedMs = 0;
        let walkFrameIndex = 0;
        let dragFrameElapsedMs = 0;
        let dragFrameIndex = 0;
        let blinkCooldownMs = randomBlinkIntervalMs();
        let blinkRemainingMs = 0;
        let smileOverrideMs = 0;

        let isHovered = false;
        let isBubbleHovered = false;
        let hopTimerId = null;
        let landTimerId = null;
        let bubbleTimerId = null;
        let quoteIndex = 0;

        // ドラッグ管理
        let pointerDown = false;
        let activePointerId = null;
        let dragStarted = false;
        let pointerStartClientX = 0;
        let pointerStartClientY = 0;
        let dragStartX = 0;
        let dragStartBottom = 0;

        // right指定からleft指定へスムーズに移行
        goat.style.right = 'auto';
        goat.style.left = `${Math.round(x)}px`;
        goat.style.bottom = `${Math.round(yBottom)}px`;

        function applyPosition() {
            goat.style.left = `${x.toFixed(1)}px`;
            goat.style.bottom = `${yBottom.toFixed(1)}px`;
            updateBubbleHorizontalShift();
        }

        function updateFacing() {
            goat.classList.toggle('is-facing-right', direction > 0);
        }

        function syncMotionClasses() {
            const walkingNow =
                state === 'walking' && !isHovered && !prefersReducedMotion;
            const idleNow =
                (state === 'idle' || (state === 'walking' && isHovered)) &&
                !prefersReducedMotion;

            goat.classList.toggle('is-walking', walkingNow);
            goat.classList.toggle('is-idle', idleNow);
            goat.classList.toggle('is-dragging', state === 'dragging');
        }

        function triggerHop(withSmile) {
            if (state === 'dragging' || state === 'falling') return;
            if (withSmile) {
                smileOverrideMs = 460;
                setGoatFrame(FRAMES.blink);
            }
            goat.classList.remove('is-hopping');
            void body.offsetWidth;
            goat.classList.add('is-hopping');
            clearTimeout(hopTimerId);
            hopTimerId = window.setTimeout(function () {
                goat.classList.remove('is-hopping');
            }, 500);
        }

        function triggerLandSquish() {
            smileOverrideMs = 420;
            setGoatFrame(FRAMES.blink);
            goat.classList.remove('is-landing');
            void body.offsetWidth;
            goat.classList.add('is-landing');
            clearTimeout(landTimerId);
            landTimerId = window.setTimeout(function () {
                goat.classList.remove('is-landing');
            }, 480);
        }

        function updateBubbleHorizontalShift() {
            if (!bubble.classList.contains('is-visible')) return;
            const bounds = getBounds();
            const centerX = x + bounds.width / 2;
            const halfBubble = (bubble.offsetWidth || 180) / 2;
            const margin = 10;
            let shiftX = 0;

            if (centerX - halfBubble < margin) {
                shiftX = margin - (centerX - halfBubble);
            } else if (centerX + halfBubble > window.innerWidth - margin) {
                shiftX = window.innerWidth - margin - (centerX + halfBubble);
            }
            bubble.style.setProperty('--bubble-shift-x', `${Math.round(shiftX)}px`);
        }

        function showBubble(message, options) {
            const opts = options || {};
            const showLink = opts.showLink !== false;
            const durationMs = opts.durationMs || 4200;

            bubbleText.textContent = message;
            bubbleLink.style.display = showLink ? 'inline-block' : 'none';
            bubble.classList.add('is-visible');
            updateBubbleHorizontalShift();

            clearTimeout(bubbleTimerId);
            if (durationMs > 0) {
                bubbleTimerId = window.setTimeout(function () {
                    if (!isBubbleHovered && state !== 'dragging') {
                        hideBubble();
                    }
                }, durationMs);
            }
        }

        function hideBubble() {
            clearTimeout(bubbleTimerId);
            bubble.classList.remove('is-visible');
        }

        function getNextGoatQuote() {
            const ptEl = document.getElementById('userpoint');
            const rawPoint = ptEl ? ptEl.textContent.trim() : '0';
            const pointNumber = rawPoint.replace(/\s*pt$/i, '') || '0';
            return `今${pointNumber}ポイントあります！追加しますか？`;
        }

        // ホバーでピタッと止まって嬉しそうにぴょんっ
        goat.addEventListener('pointerenter', function (event) {
            if (event.pointerType === 'touch') return;
            isHovered = true;
            syncMotionClasses();
            if (state === 'idle' || state === 'walking') {
                triggerHop(true);
            }
        });

        goat.addEventListener('pointerleave', function (event) {
            if (event.pointerType === 'touch') return;
            isHovered = false;
            syncMotionClasses();
        });

        bubble.addEventListener('pointerenter', function () {
            isBubbleHovered = true;
            clearTimeout(bubbleTimerId);
        });

        bubble.addEventListener('pointerleave', function () {
            isBubbleHovered = false;
            bubbleTimerId = window.setTimeout(function () {
                if (!isBubbleHovered && state !== 'dragging') {
                    hideBubble();
                }
            }, 1800);
        });

        // 吹き出し内のリンククリックはドラッグ扱いにしない
        bubble.addEventListener('pointerdown', function (event) {
            event.stopPropagation();
        });

        // ドラッグ＆クリック制御（マウス・タッチ両対応）
        goat.addEventListener('pointerdown', function (event) {
            if (event.button !== undefined && event.button !== 0) return;
            if (event.target.closest('.pointgoat-bubble')) return;

            pointerDown = true;
            dragStarted = false;
            activePointerId = event.pointerId;
            pointerStartClientX = event.clientX;
            pointerStartClientY = event.clientY;
            dragStartX = x;
            dragStartBottom = yBottom;

            if (goat.setPointerCapture) {
                try {
                    goat.setPointerCapture(event.pointerId);
                } catch (_err) {
                    // 一部ブラウザでは無視して続行
                }
            }
        });

        goat.addEventListener('pointermove', function (event) {
            if (!pointerDown || event.pointerId !== activePointerId) return;

            const dx = event.clientX - pointerStartClientX;
            const dy = event.clientY - pointerStartClientY;

            if (!dragStarted && Math.hypot(dx, dy) >= DRAG_THRESHOLD_PX) {
                dragStarted = true;
                state = 'dragging';
                fallVelocity = 0;
                smileOverrideMs = 0;
                dragFrameElapsedMs = 0;
                dragFrameIndex = 0;
                setGoatFrame(DRAG_SEQUENCE[0]);
                syncMotionClasses();
                hideBubble();
            }

            if (dragStarted) {
                const bounds = getBounds();
                x = clamp(dragStartX + dx, EDGE_MARGIN, bounds.maxX);
                yBottom = clamp(dragStartBottom - dy, baseBottom, bounds.maxBottom);
                applyPosition();
            }
        });

        function finishPointerInteraction(event) {
            if (!pointerDown || event.pointerId !== activePointerId) return;

            pointerDown = false;
            activePointerId = null;

            if (goat.releasePointerCapture) {
                try {
                    goat.releasePointerCapture(event.pointerId);
                } catch (_err) {
                    // すでに解放済みの場合は無視
                }
            }

            if (dragStarted) {
                dragStarted = false;
                if (yBottom > baseBottom + 2) {
                    // 持ち上げた高さからお尻からドスンと落下着地
                    state = 'falling';
                    fallVelocity = 0;
                    setGoatFrame(FRAMES.fall);
                    syncMotionClasses();
                    hideBubble();
                } else {
                    const bounds = getBounds();
                    yBottom = baseBottom;
                    state = 'idle';
                    if (x < bounds.maxX - 2) {
                        needsReturnHome = true;
                        returnDelayMs = RETURN_HOME_DELAY_MS;
                    } else {
                        x = bounds.maxX;
                        direction = -1;
                        needsReturnHome = false;
                        updateFacing();
                    }
                    applyPosition();
                    syncMotionClasses();
                    triggerLandSquish();
                    hideBubble();
                }
                return;
            }

            // ドラッグしていなければクリック扱い（笑顔でぴょんっ＋吹き出し）
            triggerHop(true);
            showBubble(getNextGoatQuote(), { showLink: true, durationMs: 4500 });
        }

        goat.addEventListener('pointerup', finishPointerInteraction);
        goat.addEventListener('pointercancel', finishPointerInteraction);

        // 画面リサイズ時に定位置（右下）または画面内へ補正
        window.addEventListener('resize', function () {
            const bounds = getBounds();
            if (state === 'idle' && !needsReturnHome) {
                x = bounds.maxX;
            } else {
                x = clamp(x, bounds.minX, bounds.maxX);
            }
            if (state !== 'dragging' && state !== 'falling') {
                yBottom = baseBottom;
            } else {
                yBottom = clamp(yBottom, baseBottom, bounds.maxBottom);
            }
            applyPosition();
        });

        // 状態に応じたコマ送りフレームを更新
        function updateSpriteFrame(dtMs) {
            if (state === 'dragging') {
                dragFrameElapsedMs += dtMs;
                if (dragFrameElapsedMs >= DRAG_FRAME_INTERVAL_MS) {
                    dragFrameElapsedMs %= DRAG_FRAME_INTERVAL_MS;
                    dragFrameIndex = (dragFrameIndex + 1) % DRAG_SEQUENCE.length;
                }
                setGoatFrame(DRAG_SEQUENCE[dragFrameIndex]);
                return;
            }

            if (state === 'falling') {
                setGoatFrame(FRAMES.fall);
                return;
            }

            if (smileOverrideMs > 0) {
                smileOverrideMs -= dtMs;
                setGoatFrame(FRAMES.blink);
                return;
            }

            const walkingNow =
                state === 'walking' && !isHovered && !prefersReducedMotion;

            if (walkingNow) {
                walkFrameElapsedMs += dtMs;
                if (walkFrameElapsedMs >= WALK_FRAME_INTERVAL_MS) {
                    walkFrameElapsedMs %= WALK_FRAME_INTERVAL_MS;
                    walkFrameIndex = (walkFrameIndex + 1) % WALK_SEQUENCE.length;
                }
                setGoatFrame(WALK_SEQUENCE[walkFrameIndex]);
                return;
            }

            // 待機中・ホバー停止中のまばたきアニメ
            if (blinkRemainingMs > 0) {
                blinkRemainingMs -= dtMs;
                setGoatFrame(FRAMES.blink);
                if (blinkRemainingMs <= 0) {
                    setGoatFrame(FRAMES.idle);
                    blinkCooldownMs = randomBlinkIntervalMs();
                }
            } else {
                setGoatFrame(FRAMES.idle);
                blinkCooldownMs -= dtMs;
                if (blinkCooldownMs <= 0) {
                    blinkRemainingMs = 180;
                    setGoatFrame(FRAMES.blink);
                }
            }
        }

        // メインのアニメーションループ
        let lastTimestamp = performance.now();

        function tick(now) {
            const dtMs = Math.min(now - lastTimestamp, 100);
            const dtSec = dtMs / 1000;
            lastTimestamp = now;

            if (!prefersReducedMotion) {
                const bounds = getBounds();

                if (state === 'idle') {
                    // つまんで動かされた後だけ、少し間を置いてから右下の定位置へ歩いて戻る
                    if (needsReturnHome && !isHovered) {
                        returnDelayMs -= dtMs;
                        if (returnDelayMs <= 0) {
                            if (x < bounds.maxX - 2) {
                                direction = 1;
                                updateFacing();
                                walkFrameElapsedMs = 0;
                                walkFrameIndex = 0;
                                state = 'walking';
                                syncMotionClasses();
                            } else {
                                x = bounds.maxX;
                                direction = -1;
                                needsReturnHome = false;
                                updateFacing();
                                applyPosition();
                            }
                        }
                    }
                } else if (state === 'walking') {
                    if (!isHovered) {
                        x += WALK_SPEED_PX_PER_SEC * dtSec;

                        if (x >= bounds.maxX) {
                            // 元の位置に到着したら向きも元の左向きへ戻して待機
                            x = bounds.maxX;
                            direction = -1;
                            needsReturnHome = false;
                            state = 'idle';
                            updateFacing();
                            syncMotionClasses();
                        }

                        applyPosition();
                    }
                } else if (state === 'falling') {
                    fallVelocity += GRAVITY_PX_PER_SEC2 * dtSec;
                    yBottom -= fallVelocity * dtSec;

                    if (yBottom <= baseBottom) {
                        yBottom = baseBottom;
                        fallVelocity = 0;
                        state = 'idle';
                        if (x < bounds.maxX - 2) {
                            needsReturnHome = true;
                            returnDelayMs = RETURN_HOME_DELAY_MS;
                        } else {
                            x = bounds.maxX;
                            direction = -1;
                            needsReturnHome = false;
                            updateFacing();
                        }
                        syncMotionClasses();
                        triggerLandSquish();
                        hideBubble();
                    }

                    applyPosition();
                }

                updateSpriteFrame(dtMs);
            }

            window.requestAnimationFrame(tick);
        }

        updateFacing();
        syncMotionClasses();
        applyPosition();
        window.requestAnimationFrame(tick);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initPointGoat);
    } else {
        initPointGoat();
    }
})();
