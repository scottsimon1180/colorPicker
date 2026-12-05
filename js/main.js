/*
 * iOS Color Picker: main.js
 *
 * Three ways to pick a color from a photo:
 *   Pixel  (crosshair) — drag anywhere to nudge the crosshair; it reads the pixel under its centre.
 *   Rect   (marquee)   — drag to draw a box; drag inside to move it, near an edge/corner to resize it.
 *   Lasso              — draw a free-form shape; drag inside it to move it.
 * The lock button switches between selecting (locked) and pan / pinch-zoom (unlocked).
 *
 * This file loads last and starts the app: it connects every module's event listeners, adds the
 * page-wide iOS behaviors, and brings the page in line with the saved settings. Loading the other
 * files only defines their modules; nothing runs until here.
 */
(function (App) {
    "use strict";

    const { reducedMotion } = App.utils;
    const { container, appVersion } = App.dom;

    /* ===================== Event listeners ===================== */

    App.resultCard.init();
    App.zoomButton.init();
    App.gestures.init();
    App.toolbar.init();
    App.photoPicker.init();
    App.settingsStore.init();
    App.settingsSheet.init();
    App.layoutEditor.init();
    App.systemBars.init();

    /* ===================== iOS behaviors ===================== */

    // iOS only shows :active styles when a touch listener exists; this enables the button press states.
    document.addEventListener("touchstart", () => {}, { passive: true });

    // Block Safari's page-level pinch zoom (it ignores user-scalable=no); the photo has its own zoom.
    for (const type of ["gesturestart", "gesturechange", "gestureend"]) {
        document.addEventListener(type, (e) => e.preventDefault(), { passive: false });
    }

    /* ===================== Resize and motion ===================== */

    if (typeof ResizeObserver === "function") new ResizeObserver(App.viewport.handleResize).observe(container);
    window.addEventListener("resize", App.viewport.handleResize);

    if (typeof reducedMotion.addEventListener === "function") {
        reducedMotion.addEventListener("change", () => App.frameLoop.invalidate("selection"));
    }

    /* ===================== Startup ===================== */

    // The app version comes from js/version.js, the one place to change it.
    if (typeof OPSIN_VERSION === "string" && OPSIN_VERSION) appVersion.textContent = "Version " + OPSIN_VERSION;

    App.settingsStore.applySettings();
    App.settingsSheet.syncSettingsControls();
    App.settingsSheet.showSettingsPage("main", false);
    App.viewport.measureLayout();
    App.toolbar.syncControls();
})(window.ColorPicker);
