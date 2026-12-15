{
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const heartColors = ['#e879a2', '#f49cba', '#f6b5cb'];
    let lastPosition = null;

    function showHeart(x, y, moveX, moveY, isSparkle = false) {
        const heart = document.createElement('span');
        heart.className = 'cursor-heart';
        heart.textContent = isSparkle ? '✦' : '♥';
        heart.setAttribute('aria-hidden', 'true');

        heart.style.left = `${x}px`;
        heart.style.top = `${y}px`;
        heart.style.fontSize = isSparkle
            ? `${10 + Math.random() * 6}px`
            : `${14 + Math.random() * 8}px`;
        heart.style.color = isSparkle
            ? '#edb84c'
            : heartColors[Math.floor(Math.random() * heartColors.length)];

        if (isSparkle) {
            heart.style.textShadow = '0 0 5px #ffe4a0';
        }

        heart.style.setProperty('--heart-x', `${moveX}px`);
        heart.style.setProperty('--heart-y', `${moveY}px`);
        heart.style.setProperty('--heart-angle', `${Math.random() * 50 - 25}deg`);

        heart.addEventListener('animationend', () => heart.remove(), { once: true });
        document.body.appendChild(heart);
    }

    document.addEventListener('pointermove', (event) => {
        if (reduceMotion.matches || event.pointerType !== 'mouse') return;

        const x = event.clientX;
        const y = event.clientY;

        if (lastPosition && Math.hypot(x - lastPosition.x, y - lastPosition.y) < 14) {
            return;
        }

        lastPosition = { x, y };
        showHeart(x, y, -10 - Math.random() * 22, -18 - Math.random() * 24);
        showHeart(x, y, 10 + Math.random() * 22, -18 - Math.random() * 24);
    });

    let navigationPending = false;

    document.addEventListener('click', (event) => {
        const button = event.target.closest('button[data-heart-button]');
        const destination = button?.dataset.heartHref;

        if (destination && navigationPending) return;

        if (reduceMotion.matches) {
            if (destination) window.location.href = destination;
            return;
        }

        // マウスやタッチパッドで押した位置を中心にする
        let x = event.clientX;
        let y = event.clientY;

        // EnterやSpaceでボタンを押したときは、ボタンの中央を使う
        if (event.detail === 0) {
            if (!button) return;

            const rect = button.getBoundingClientRect();
            x = rect.left + rect.width / 2;
            y = rect.top + rect.height / 2;
        }

        for (let i = 0; i < 8; i++) {
            const angle = i * Math.PI / 4;
            const distance = 40 + Math.random() * 30;

            showHeart(x, y, Math.cos(angle) * distance, Math.sin(angle) * distance);
        }

        if (destination) {
            navigationPending = true;
            window.setTimeout(() => {
                navigationPending = false;
                window.location.href = destination;
            }, 350);
        }
    }, { capture: true });
}