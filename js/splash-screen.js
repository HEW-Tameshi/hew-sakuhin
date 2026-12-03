(function () {
    const splash = document.getElementById('splashOverlay');

    if (!splash) {
        return;
    }

    const image = splash.querySelector('img');
    let loadTimeout;

    function removeSplash() {
        window.clearTimeout(loadTimeout);
        splash.remove();
    }

    function startAnimation() {
        if (!splash.isConnected) {
            return;
        }

        window.clearTimeout(loadTimeout);
        splash.classList.remove('is-loading');
        splash.classList.add('is-animating');
    }

    splash.addEventListener('animationend', function (event) {
        if (event.target === splash) {
            removeSplash();
        }
    });

    image.addEventListener('load', startAnimation, { once: true });
    image.addEventListener('error', removeSplash, { once: true });
    loadTimeout = window.setTimeout(removeSplash, 10000);

    if (image.complete) {
        if (image.naturalWidth > 0) {
            startAnimation();
        } else {
            removeSplash();
        }
    }
})();
