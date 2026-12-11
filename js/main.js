/*
 * iOS Color Picker: main.js
 *
 * Three ways to pick a color from a photo:
 *   Pixel  (crosshair) — drag anywhere to nudge the crosshair; it reads the pixel under its centre.
 *   Rect   (marquee)   — drag to draw a box; drag inside to move it, near an edge/corner to resize it.
 *   Lasso              — draw a free-form shape; drag inside it to move it.
 * On touch layouts, the lock button switches between selecting and pan / pinch-zoom.
 * On desktop, the mouse wheel zooms and the middle button pans.
 *
 * This file loads last and starts the app: it connects every module's event listeners, adds the
 * page-wide iOS behaviors, and brings the page in line with the saved settings. Loading the other
 * files only defines their modules; nothing runs until here.
 */
(function (App) {
    "use strict";

    const { DESKTOP } = App.config;
    const { reducedMotion } = App.utils;
    const { container, appVersion, placeholderText } = App.dom;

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

    if (DESKTOP) {
        placeholderText.textContent = "Select photo or drop an image";
    } else {
        // iOS only shows :active styles when a touch listener exists.
        document.addEventListener("touchstart", () => {}, { passive: true });

        // Block Safari's page-level pinch zoom; the photo has its own zoom.
        for (const type of ["gesturestart", "gesturechange", "gestureend"]) {
            document.addEventListener(type, (e) => e.preventDefault(), { passive: false });
        }
    }

    /* ===================== Resize and motion ===================== */

    const visualViewport = window.visualViewport;
    let viewportFrame = 0;

    function syncViewport() {
        viewportFrame = 0;
        // Safari can update the visible area on a later frame than the window resize.
        // Use CSS viewport units when the visual viewport is unavailable or magnified.
        const height = visualViewport?.scale === 1 && visualViewport.height > 0
            ? `${visualViewport.height}px`
            : "";
        const style = document.body.style;
        if (height !== style.getPropertyValue("--visible-height")) style.setProperty("--visible-height", height);
        App.viewport.handleResize();
    }

    function queueViewportSync() {
        if (!viewportFrame) viewportFrame = requestAnimationFrame(syncViewport);
    }

    if (typeof ResizeObserver === "function") new ResizeObserver(App.viewport.handleResize).observe(container);
    window.addEventListener("resize", queueViewportSync);
    window.addEventListener("orientationchange", queueViewportSync);
    window.addEventListener("pageshow", queueViewportSync);
    visualViewport?.addEventListener("resize", queueViewportSync);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) queueViewportSync(); });

    if (typeof reducedMotion.addEventListener === "function") {
        reducedMotion.addEventListener("change", () => App.frameLoop.invalidate("selection"));
    }

    /* ===================== Startup ===================== */

    // The app version comes from js/version.js, the one place to change it.
    if (typeof OPSIN_VERSION === "string" && OPSIN_VERSION) appVersion.textContent = "Version " + OPSIN_VERSION;

    App.settingsStore.applySettings();
    App.settingsSheet.syncSettingsControls();
    App.settingsSheet.showSettingsPage("main", false);
    syncViewport();
    App.toolbar.syncControls();
})(window.ColorPicker);
