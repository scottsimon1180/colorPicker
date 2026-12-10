/*
 * iOS Color Picker: selection/reticle.js
 *
 * Pixel mode's crosshair. Touch layouts move an unsnapped point with relative drags.
 * On desktop, a click or primary-button drag picks a photo pixel directly.
 * The CSS ring sits at the centre of the part of the selected source pixel that's visible.
 *
 * Exposes App.reticle: reticleActive, clampReticle, centerReticle, samplePoint,
 * pickDesktopPixel, drawPlus, updateReticle.
 */
(function (App) {
    "use strict";

    const { DESKTOP, MODE_PIXEL, DARK_CROSSHAIR_LUMINANCE } = App.config;
    const { clamp, luminance } = App.utils;
    const { container, crosshair } = App.dom;
    const { state } = App;
    let desktopPixel = null;

    // The desktop stays in selection mode. On touch layouts the lock controls it.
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
        if (DESKTOP) pickDesktopPixel(reticle);
    }

    function sampleAxis(value, first, end) {
        // Ignore floating-point noise at exact pixel boundaries. A pixel touching the far edge
        // of the viewport without crossing it is outside the viewport.
        const margin = 1e-8;
        const pixel = clamp(Math.floor(value + margin), Math.floor(first + margin), Math.ceil(end - margin) - 1);
        return { pixel, center: (Math.max(pixel, first) + Math.min(pixel + 1, end)) / 2 };
    }

    function samplePoint() {
        const { reticle, image, layout } = state;
        const { toImage } = App.viewport;
        const point = toImage(reticle);
        const start = toImage({ x: 0, y: 0 });
        const end = toImage({ x: layout.width, y: layout.height });
        const x = sampleAxis(point.x, Math.max(0, start.x), Math.min(image.width, end.x));
        const y = sampleAxis(point.y, Math.max(0, start.y), Math.min(image.height, end.y));
        return { x: x.pixel, y: y.pixel, center: { x: x.center, y: y.center } };
    }

    function pickDesktopPixel(point) {
        Object.assign(state.reticle, point);
        clampReticle();
        const { x, y } = samplePoint();
        desktopPixel = { x, y, rgba: null };
        App.frameLoop.invalidate("reticle");
    }

    // Keep the selected pixel through navigation, even when the photo moves it offscreen.
    function desktopSamplePoint() {
        const { x, y } = desktopPixel;
        const { toImage } = App.viewport;
        const start = toImage({ x: 0, y: 0 });
        const end = toImage({ x: state.layout.width, y: state.layout.height });
        const left = Math.max(x, start.x), right = Math.min(x + 1, end.x);
        const top = Math.max(y, start.y), bottom = Math.min(y + 1, end.y);
        const center = left < right && top < bottom ? { x: (left + right) / 2, y: (top + bottom) / 2 } : null;
        return { x, y, center };
    }

    // Both desktop plus signs use the visible backdrop for transparent pixels.
    function drawPlus(element, point, [r, g, b, alpha]) {
        let brightness = luminance(r, g, b);
        if (DESKTOP && alpha < 255) {
            const opacity = alpha / 255;
            const background = getComputedStyle(container).backgroundColor.match(/[\d.]+/g)?.map(Number) ?? [255, 255, 255];
            brightness = brightness * opacity + luminance(...background) * (1 - opacity);
        }
        element.classList.toggle("invert-dark", brightness >= DARK_CROSSHAIR_LUMINANCE);
        element.style.transform = `translate3d(${point.x}px, ${point.y}px, 0) translate(-50%, -50%)`;
    }

    // Positions the crosshair and reads the pixel under it.
    function updateReticle() {
        if (!reticleActive()) {
            crosshair.classList.remove("visible");
            return;
        }

        if (!DESKTOP) clampReticle();
        const { x, y, center } = DESKTOP ? desktopSamplePoint() : samplePoint();
        const cached = DESKTOP && desktopPixel.rgba;
        const rgba = cached || App.photo.pixelAt(x, y);
        if (DESKTOP) desktopPixel.rgba = rgba;

        crosshair.classList.toggle("visible", !!center);
        if (center) drawPlus(crosshair, App.viewport.toContainer(center), rgba);

        // Navigation only repositions the existing desktop pick. A fresh pick updates the card.
        if (cached) return;
        const [r, g, b, a] = rgba;
        if (a === 0) App.resultCard.clearDisplay();
        else App.resultCard.showColor(r, g, b);
    }

    App.reticle = Object.freeze({ reticleActive, clampReticle, centerReticle, samplePoint, pickDesktopPixel, drawPlus, updateReticle });
})(window.ColorPicker);
