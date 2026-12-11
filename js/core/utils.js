/*
 * iOS Color Picker: core/utils.js
 *
 * Small helpers with no app state of their own.
 *
 * Exposes App.utils: $, clamp, snapPixelBoundary, luminance, relativeLuminance, toHex, sizeCanvas,
 * reducedMotion.
 */
(function (App) {
    "use strict";

    const { PIXEL_BOUNDARY_EPSILON } = App.config;
    const $ = (id) => document.getElementById(id);

    const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);

    function snapPixelBoundary(value) {
        const nearest = Math.round(value);
        return Math.abs(value - nearest) <= PIXEL_BOUNDARY_EPSILON ? nearest : value;
    }

    const luminance = (r, g, b) => 0.2126 * r + 0.7152 * g + 0.0722 * b;
    // Perceived brightness from 0 to 1 (WCAG relative luminance): the sRGB channels made linear first,
    // so strong reds, greens and teals count as bright as they look.
    const linear = (v) => (v /= 255) <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    const relativeLuminance = (r, g, b) => 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
    const toHex = (r, g, b) => "#" + ((1 << 24) | (r << 16) | (g << 8) | b).toString(16).slice(1).toUpperCase();

    // Shrink the old height before widening so rotation never allocates a long-by-long bitmap.
    function sizeCanvas(canvas, width, height) {
        if (height < canvas.height) canvas.height = height;
        if (width !== canvas.width) canvas.width = width;
        if (height !== canvas.height) canvas.height = height;
    }

    // The reduced-motion preference, read live (`.matches`); a stand-in where matchMedia is missing.
    const reducedMotion = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };

    App.utils = Object.freeze({ $, clamp, snapPixelBoundary, luminance, relativeLuminance, toHex, sizeCanvas, reducedMotion });
})(window.ColorPicker);
