/*
 * iOS Color Picker: view/frame-loop.js
 *
 * Drawing and live color reads happen in frame(), at most once per animation frame. Event handlers
 * call invalidate(...) with the parts that need redoing, or markViewChanged() after any zoom or pan
 * (which redoes them all). Frames repeat only while the
 * marching ants or a zoom animation are running.
 *
 * Dirty parts: "image" (photo + grid), "selection" (outline), "reticle" (crosshair + its pixel),
 * "zoomBtn" (the zoom-out button), "cursor" (desktop mouse cursor).
 *
 * Exposes App.frameLoop: requestFrame, markViewChanged, invalidate, renderViewNow,
 * requestLiveAverage, cancelLiveAverage.
 */
(function (App) {
    "use strict";

    const { reducedMotion } = App.utils;
    const { DESKTOP } = App.config;
    const { state } = App;

    let frameId = 0;
    let viewChanged = false;
    let liveAveragePending = false;
    const dirty = { image: false, selection: false, reticle: false, zoomBtn: false, cursor: false };

    function requestFrame() {
        if (!frameId) frameId = requestAnimationFrame(frame);
    }

    function markViewChanged() {
        App.viewport.clearResizeAnchor();
        viewChanged = true;
        requestFrame();
    }

    function invalidate(...parts) {
        for (const part of parts) dirty[part] = true;
        requestFrame();
    }

    // Runs the frame now instead of waiting for the next one (after a resize has cleared the canvases).
    function renderViewNow() {
        viewChanged = true;
        if (frameId) cancelAnimationFrame(frameId);
        frame(performance.now());
    }

    // The next frame updates the live average when the selection is small enough.
    function requestLiveAverage() {
        liveAveragePending = true;
        requestFrame();
    }

    function cancelLiveAverage() {
        liveAveragePending = false;
    }

    function antsAnimating() {
        return App.renderer.hasSelection() && !reducedMotion.matches;
    }

    function frame(now) {
        frameId = 0;
        const wheelZooming = DESKTOP && App.gestures.stepWheelZoom(now);

        if (state.zoomAnim) {
            App.zoomButton.stepZoomReset(now);
            viewChanged = true;
        }

        if (viewChanged) {
            viewChanged = false;
            dirty.image = dirty.selection = dirty.zoomBtn = dirty.reticle = true;
        }

        if (liveAveragePending) {
            liveAveragePending = false;
            App.averaging.updateSelectionColor(false);
        }

        const cursorDirty = DESKTOP && (dirty.reticle || dirty.selection || dirty.cursor);
        if (dirty.reticle) { dirty.reticle = false; App.reticle.updateReticle(); }
        if (dirty.image) { dirty.image = false; App.renderer.drawImageLayer(); }

        const ants = antsAnimating();
        if (ants || dirty.selection) { dirty.selection = false; App.renderer.drawSelectionLayer(now); }
        if (dirty.zoomBtn) { dirty.zoomBtn = false; App.zoomButton.updateZoomButton(); }
        if (cursorDirty) { dirty.cursor = false; App.gestures.updateDesktopCursor(); }

        if (ants || state.zoomAnim || wheelZooming) requestFrame();
    }

    App.frameLoop = Object.freeze({
        requestFrame, markViewChanged, invalidate, renderViewNow, requestLiveAverage, cancelLiveAverage,
    });
})(window.ColorPicker);
