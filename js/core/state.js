/*
 * iOS Color Picker: core/state.js
 *
 * The state that several files read and change. State that only one file uses stays private to
 * that file (the frame loop's dirty flags, the result card's shown color, the settings drags…).
 *
 * Coordinates: "container" = CSS px from the top-left of the canvas container's content box;
 * "image" = source pixels (floats; pixel (x, y) covers [x, x+1) × [y, y+1)).
 *
 * Exposes App.state. It is sealed: assigning a field that isn't listed here throws.
 */
(function (App) {
    "use strict";

    const { MODE_PIXEL, MIN_MAX_ZOOM } = App.config;

    App.state = Object.seal({
        // The loaded photo, with a native-size pixel buffer or on-demand source tiles.
        image: null,

        mode: MODE_PIXEL,
        locked: true,
        gridOn: false,

        // View: the photo is fitted into the container (fitScale), then zoomed and panned.
        fitScale: 1,
        zoom: 1,
        maxZoom: MIN_MAX_ZOOM,
        panX: 0,
        panY: 0,

        // Container content box in viewport coordinates, plus device pixel ratio.
        layout: { left: 0, top: 0, width: 0, height: 0, dpr: 1 },
        zoomBtnCenter: { x: 0, y: 0 },

        // Selections.
        reticle: { x: 0, y: 0 },  // continuous crosshair drag position, container coords
        marquee: null,            // { x1, y1, x2, y2 } inclusive pixel corners (unordered)
        lasso: [],                // [{ x, y }] image coords

        // Gestures.
        drag: null,               // locked-mode drag: { id, kind, ... }
        viewPointers: new Map(),  // unlocked-mode pointers: id -> { x, y }
        viewBaseline: null,       // last centroid / spread of viewPointers
        zoomAnim: null,           // zoom-out animation: { start, zoom, panX, panY }
    });
})(window.ColorPicker);
