/*
 * iOS Color Picker: ui/system-bars.js
 *
 * Keeps iOS's bars in step with the page. From iOS 26 the status bar (and, in Safari, the area
 * round the bottom toolbar) takes its color from .status-band (and .bottom-band), but iOS reads
 * those colors only when the page loads and when a fixed element appears or disappears, never when
 * a color changes. So every change to the bands' colors calls refresh(), which switches a hidden,
 * empty probe between fixed and absolute in an animation frame; given a fade's length in ms, it
 * does so on every frame of the fade, so iOS follows the whole fade. Every color change goes
 * through here: the theme switch, the system's light/dark switch, the settings sheet opening,
 * closing and being dragged, and a return from the background.
 *
 * The theme switch fades every color with html.theme-fade (css/style.css) rather than a View
 * Transition, which would freeze the bars: while one runs, iOS sees only its full-screen layer.
 *
 * Exposes App.systemBars: init, refresh, setSheetBars, noteSheetMotion, switchTheme, endThemeFade.
 */
(function (App) {
    "use strict";

    const { DESKTOP, SHEET_SLIDE_MS, SHEET_DIM_FADE_MS, THEME_FADE_MS } = App.config;
    const { reducedMotion } = App.utils;
    const { bottomBand } = App.dom;

    let probe = null;
    let barFrame = 0;
    let barUntil = 0;
    let bottomBandTimer = 0;
    let themeFadeTimer = 0;
    let lastSheetMotion = -Infinity;   // when the sheet last started a slide (open, close, page push, drag release)

    /* ===================== Re-reading the bars ===================== */

    // Makes iOS read both bands now, and on every frame for `ms` more (a fade's length).
    function refresh(ms = 0) {
        if (!probe) return;
        barUntil = Math.max(barUntil, performance.now() + (ms ? ms + 50 : 0));   // 50ms margin past the fade
        if (!barFrame) barFrame = requestAnimationFrame(tick);
    }

    // At most one switch a frame: two in one frame would cancel out.
    function tick(now) {
        barFrame = 0;
        probe.style.position = probe.style.position === "fixed" ? "absolute" : "fixed";
        if (now < barUntil) barFrame = requestAnimationFrame(tick);
    }

    /* ===================== The settings sheet ===================== */

    // The sheet opened or closed. The status band's dim comes from .settings-open (css/style.css);
    // the bottom band takes the sheet's color while the sheet covers the foot of the screen, and
    // gives it back once the sheet has slid away.
    function setSheetBars(open) {
        endThemeFade();
        noteSheetMotion();
        clearTimeout(bottomBandTimer);
        if (open) {
            bottomBand.classList.add("is-sheet");
        } else {
            bottomBandTimer = setTimeout(() => {
                bottomBand.classList.remove("is-sheet");
                refresh();
            }, SHEET_SLIDE_MS);
        }
        refresh(SHEET_DIM_FADE_MS);
    }

    // The sheet or one of its pages started to slide. A theme fade overrides every transition, so
    // switchTheme() skips the fade until the slide is over.
    function noteSheetMotion() {
        lastSheetMotion = performance.now();
    }

    /* ===================== Theme ===================== */

    // Wraps the theme switch: `apply` sets the new theme. Every color fades at once, and iOS reads
    // the bars on each frame of the fade.
    function switchTheme(apply) {
        const fade = !reducedMotion.matches && performance.now() - lastSheetMotion > SHEET_SLIDE_MS;
        if (fade) {
            clearTimeout(themeFadeTimer);
            document.documentElement.classList.add("theme-fade");
            themeFadeTimer = setTimeout(endThemeFade, THEME_FADE_MS + 50);
        }
        apply();
        refresh(fade ? THEME_FADE_MS : 0);
    }

    // html.theme-fade replaces every other transition (the sheet's slide among them), so it comes
    // off before the sheet moves.
    function endThemeFade() {
        clearTimeout(themeFadeTimer);
        themeFadeTimer = 0;
        const classes = document.documentElement.classList;
        const refreshContrast = DESKTOP && classes.contains("theme-fade");
        classes.remove("theme-fade");
        if (refreshContrast) App.frameLoop.invalidate("cursor", "reticle");
    }

    function init() {
        probe = document.createElement("div");
        probe.setAttribute("aria-hidden", "true");
        probe.style.cssText = "position:absolute;top:0;left:0;width:0;height:0;visibility:hidden;pointer-events:none;";
        document.body.appendChild(probe);

        // Back from the background or the back-forward cache, or the device went light or dark
        // (under Auto the CSS follows it on its own).
        window.addEventListener("pageshow", () => refresh());
        document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
        if (window.matchMedia) {
            const darkScheme = window.matchMedia("(prefers-color-scheme: dark)");
            if (darkScheme.addEventListener) darkScheme.addEventListener("change", () => refresh());
            else if (darkScheme.addListener) darkScheme.addListener(() => refresh());
        }
    }

    App.systemBars = Object.freeze({ init, refresh, setSheetBars, noteSheetMotion, switchTheme, endThemeFade });
})(window.ColorPicker);
