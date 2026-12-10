/*
 * iOS Color Picker: ui/zoom-button.js
 *
 * The zoom-out button over the photo: shown while unlocked and zoomed in, black or white to stand
 * out against the photo behind it. Pressing it animates back to the fitted view; the frame loop
 * runs stepZoomReset() each frame until state.zoomAnim ends. It acts on pointerdown and stops
 * propagation, so the container does not start a pan.
 *
 * Exposes App.zoomButton: init, updateZoomButton, stepZoomReset.
 */
(function (App) {
    "use strict";

    const { DESKTOP, ZOOM_RESET_MS } = App.config;
    const { luminance, reducedMotion } = App.utils;
    const { zoomOutBtn } = App.dom;
    const { state } = App;

    function updateZoomButton() {
        const { image } = state;
        const show = !!image && (DESKTOP || !state.locked) && state.zoom > 1.01;
        zoomOutBtn.classList.toggle("visible", show);
        zoomOutBtn.disabled = !show;
        if (!show) return;

        // Black or white, whichever stands out against the photo pixel behind the button.
        const u = App.viewport.toImage(state.zoomBtnCenter);
        if (u.x >= 0 && u.y >= 0 && u.x < image.width && u.y < image.height) {
            const [r, g, b] = App.photo.pixelAt(Math.floor(u.x), Math.floor(u.y));
            zoomOutBtn.style.color = luminance(r, g, b) >= 128 ? "#000000" : "#ffffff";
        } else {
            zoomOutBtn.style.color = "";
        }
    }

    function startZoomReset() {
        if (!state.image || (!DESKTOP && state.locked)) return;
        App.viewport.clearResizeAnchor();
        App.gestures.cancelGestures();
        state.zoomAnim = { start: null, zoom: state.zoom, panX: state.panX, panY: state.panY };
        App.frameLoop.requestFrame();
    }

    // One step of the animation, at frame time `now`; the frame loop then redraws the view.
    function stepZoomReset(now) {
        const anim = state.zoomAnim;
        if (anim.start === null) anim.start = now;
        const t = reducedMotion.matches ? 1 : Math.min(1, (now - anim.start) / ZOOM_RESET_MS);
        const e = 1 - Math.pow(1 - t, 3);  // ease-out cubic
        state.zoom = anim.zoom + (1 - anim.zoom) * e;
        state.panX = anim.panX * (1 - e);
        state.panY = anim.panY * (1 - e);
        App.viewport.clampPan();
        if (t >= 1) state.zoomAnim = null;
    }

    function init() {
        zoomOutBtn.addEventListener("pointerdown", (e) => {
            if (DESKTOP && e.button !== 0) return;
            e.preventDefault();
            e.stopPropagation();  // don't start a pan underneath
            startZoomReset();
        });
        zoomOutBtn.addEventListener("click", (e) => {
            if (e.detail === 0) startZoomReset();  // keyboard activation
        });
    }

    App.zoomButton = Object.freeze({ init, updateZoomButton, stepZoomReset });
})(window.ColorPicker);
