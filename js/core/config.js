/*
 * iOS Color Picker: core/config.js
 *
 * Every tunable and fixed value the app uses, in one place.
 *
 * Also creates window.ColorPicker, the app's only global. Each file under js/ adds one module to
 * it (ColorPicker.viewport, ColorPicker.renderer, …). The files are plain scripts, not ES modules,
 * so the app still runs from file:// and over plain HTTP. index.html loads core/ first (this file,
 * then utils.js before dom.js, which uses it), then the feature files, then main.js, which starts
 * the app.
 */
(function () {
    "use strict";

    const App = (window.ColorPicker = {});

    App.config = Object.freeze({
        DESKTOP: document.documentElement.dataset.input === "desktop",

        /* ----- Photo and view ----- */

        MAX_SOURCE_PIXELS: 16777216,   // canvas area limit on iOS, independent of photo resolution
        MAX_SOURCE_SIDE: 4096,         // maximum side for the full-size source canvas or preview
        SOURCE_TILE_SIDE: 512,         // maximum side for on-demand source reads
        SOURCE_BAND_PIXELS: 4194304,   // maximum cached row-band area for large photos
        MIN_MAX_ZOOM: 40,              // pinch-zoom always reaches at least 40× the fitted size…
        MAX_PIXEL_SIZE: 40,            // …and far enough that one photo pixel spans this many CSS px
        GRID_MIN_PIXEL_SIZE: 4,        // the pixel grid appears once a photo pixel is this many CSS px
        GRID_COLOR: "rgba(128, 128, 128, 0.5)",
        ZOOM_RESET_MS: 250,
        WHEEL_ZOOM_SPEED: 0.005,
        DESKTOP_WHEEL_ZOOM_SPEED: 0.0025,
        DESKTOP_PINCH_ZOOM_SPEED: 0.01, // touchpad pinch (a ctrl+wheel with small deltas), so the photo follows the fingers
        DESKTOP_WHEEL_ZOOM_MS: 65,     // time constant for easing desktop wheel input
        DESKTOP_FREE_PAN_ZOOM: 2,      // desktop panning past the frame is fully free from this zoom

        /* ----- Selections ----- */

        DARK_CROSSHAIR_LUMINANCE: 0.179, // relative luminance (0-1) above which a black plus stands out more than white
        RETICLE_SIZE: 45,              // the crosshair ring's diameter, CSS px (--circle-size in style.css)…
        RETICLE_BAND: 6,               // …its rainbow's width (--ring-band)…
        RETICLE_FRAME_GAP: 1,          // …and the space it leaves around a framed pixel
        RETICLE_FRAME_RADIUS: 6,       // corner radius once the ring has become a pixel frame
        RETICLE_MORPH_FROM: 12,        // the ring starts turning into a frame at this pixel size (CSS px)
        RETICLE_PLUS_MIN_OPACITY: 1,   // how far the plus fades as the ring becomes a frame (1: not at all)
        HANDLE_HIT_RADIUS: 15,         // CSS px around a marquee edge that grabs it for resizing
        HANDLE_SIZE: 8,                // CSS px
        PIXEL_BOUNDARY_EPSILON: 1e-8, // source-pixel tolerance for coordinate round-off
        LIVE_AVERAGE_PIXELS: 250000,   // larger selections are averaged on release
        SELECTION_FILL: "rgba(255, 255, 255, 0.15)",
        SELECTION_LINE_WIDTH: 1.5,
        ANTS_DASH: 6,                  // marching-ants dash length, CSS px
        ANTS_SPEED: 30,                // marching-ants speed, CSS px per second

        /* ----- Feedback timings ----- */

        COPY_FLASH_MS: 800,
        LOAD_ERROR_MS: 2500,
        PLACEHOLDER_RELEASE_MS: 200,

        /* ----- Selection modes (also the order of the toolbar's mode buttons) ----- */

        MODE_PIXEL: 0,
        MODE_RECT: 1,
        MODE_LASSO: 2,

        /* ----- Settings ----- */

        // All settings are saved as one JSON object.
        // - A choice setting is listed in SETTING_CHOICES (its first choice is the default) and edited
        //   by the sheet's radio group with the same name. A non-default value goes on <html> as data-<name>.
        // - `layout` is the order of LAYOUT_PARTS, top to bottom, set on <html> as --order-<part> (0-2).
        // The <head> script in index.html applies both before first paint, so keep it in step.
        SETTINGS_KEY: "iosColorPicker.settings",
        SETTING_CHOICES: Object.freeze({
            theme: Object.freeze(["auto", "light", "dark"]),
            canvas: Object.freeze(["checkerboard", "solid"]),   // the photo box backdrop (desktop only)
        }),
        LAYOUT_PARTS: Object.freeze(["toolbar", "photo", "values"]),   // the default order, top to bottom
        SHEET_SWIPE_SLOP: 8,           // movement in CSS px allowed while a press is still a tap
        SHEET_DISMISS_FRACTION: 0.25,  // dragging the sheet down this share of its height closes it…
        SHEET_DISMISS_VELOCITY: 0.5,   // …and so does a flick faster than this (CSS px per ms)
        SHEET_FLICK_MAX_AGE_MS: 100,   // a pause before release cancels the flick
        SHEET_SCROLL_PROJECTION_MS: 120, // projects the release velocity for touch scrolling
        SHEET_UP_RESISTANCE: 6,        // the header only gives a little when pulled upward
        ROW_LIFT_SCALE: 1.02,          // a layout row grows this much while dragged

        /* ----- System bars (ui/system-bars.js); each matches its transition in css/style.css ----- */

        SHEET_SLIDE_MS: 500,           // the settings sheet's slide (.settings-sheet transform)
        SHEET_DIM_FADE_MS: 400,        // the backdrop's fade, which the status band's dim follows
        THEME_FADE_MS: 250,            // html.theme-fade
    });
})();
