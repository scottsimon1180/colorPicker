/*
 * iOS Color Picker: core/utils.js
 *
 * Small helpers with no app state of their own.
 *
 * Exposes App.utils: $, clamp, luminance, toHex, reducedMotion.
 */
(function (App) {
    "use strict";

    const $ = (id) => document.getElementById(id);

    const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
    const luminance = (r, g, b) => 0.2126 * r + 0.7152 * g + 0.0722 * b;
    const toHex = (r, g, b) => "#" + ((1 << 24) | (r << 16) | (g << 8) | b).toString(16).slice(1).toUpperCase();

    // The reduced-motion preference, read live (`.matches`); a stand-in where matchMedia is missing.
    const reducedMotion = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };

    App.utils = Object.freeze({ $, clamp, luminance, toHex, reducedMotion });
})(window.ColorPicker);
