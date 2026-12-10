/*
 * iOS Color Picker: selection/reticle.js
 *
 * Pixel mode's crosshair. state.reticle is stored in container coords and moved by relative drag
 * deltas, like a trackpad (input/gestures.js). The CSS ring sits inside the photo box and moves
 * by a transform in the same coordinates.
 *
 * Exposes App.reticle: reticleActive, clampReticle, centerReticle, positionReticle, updateReticle.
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
        App.viewport.clearResizeAnchor();
        const b = App.viewport.visibleImageBounds();
        const { reticle } = state;
        reticle.x = (b.left + b.right) / 2;
        reticle.y = (b.top + b.bottom) / 2;
    }

    function positionReticle() {
        const { reticle } = state;
        crosshair.style.transform =
            `translate3d(${reticle.x}px, ${reticle.y}px, 0) translate(-50%, -50%)`;
    }

    // Positions the crosshair and reads the pixel under it.
    function updateReticle() {
        if (!reticleActive()) {
            crosshair.classList.remove("visible");
            return;
        }

        const { reticle, image } = state;
        clampReticle();
        const u = App.viewport.toImage(reticle);
        // A point on a pixel boundary can round just below it after reprojecting the view.
        const roundingMargin = 1e-8;
        const x = clamp(Math.floor(u.x + roundingMargin), 0, image.width - 1);
        const y = clamp(Math.floor(u.y + roundingMargin), 0, image.height - 1);
        const [r, g, b] = App.photo.pixelAt(x, y);

        crosshair.classList.toggle("invert-dark", luminance(r, g, b) >= 128);
        positionReticle();
        crosshair.classList.add("visible");

        if (image.hasAlpha && image.data[(y * image.width + x) * 4 + 3] === 0) App.resultCard.clearDisplay();
        else App.resultCard.showColor(r, g, b);
    }

    App.reticle = Object.freeze({ reticleActive, clampReticle, centerReticle, positionReticle, updateReticle });
})(window.ColorPicker);
