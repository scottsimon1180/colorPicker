/*
 * iOS Color Picker: selection/reticle.js
 *
 * Pixel mode's crosshair. state.reticle is stored in container coords and moved by relative drag
 * deltas, like a trackpad (input/gestures.js). The crosshair itself is the DOM element #crosshair
 * (a CSS ring), position: fixed and moved by a transform in viewport coords, not drawn on a canvas.
 *
 * Exposes App.reticle: reticleActive, clampReticle, centerReticle, updateReticle.
 */
(function (App) {
    "use strict";

    const { MODE_PIXEL } = App.config;
    const { clamp, luminance } = App.utils;
    const { crosshair } = App.dom;
    const { state } = App;

    // The crosshair shows only with a photo, while selecting (locked), in pixel mode.
    const reticleActive = () => !!state.image && state.locked && state.mode === MODE_PIXEL;

    function clampReticle() {
        const b = App.viewport.visibleImageBounds();
        const { reticle } = state;
        reticle.x = clamp(reticle.x, b.left, b.right);
        reticle.y = clamp(reticle.y, b.top, b.bottom);
    }

    function centerReticle() {
        const b = App.viewport.visibleImageBounds();
        const { reticle } = state;
        reticle.x = (b.left + b.right) / 2;
        reticle.y = (b.top + b.bottom) / 2;
    }

    // Positions the crosshair and reads the pixel under it.
    function updateReticle() {
        if (!reticleActive()) {
            crosshair.classList.remove("visible");
            return;
        }

        const { reticle, layout, image } = state;
        clampReticle();
        const u = App.viewport.toImage(reticle);
        const x = clamp(Math.floor(u.x), 0, image.width - 1);
        const y = clamp(Math.floor(u.y), 0, image.height - 1);
        const [r, g, b] = App.photo.pixelAt(x, y);

        crosshair.classList.toggle("invert-dark", luminance(r, g, b) >= 128);
        crosshair.style.transform =
            `translate3d(${layout.left + reticle.x}px, ${layout.top + reticle.y}px, 0) translate(-50%, -50%)`;
        crosshair.classList.add("visible");

        App.resultCard.showColor(r, g, b);
    }

    App.reticle = Object.freeze({ reticleActive, clampReticle, centerReticle, updateReticle });
})(window.ColorPicker);
