/*
 * iOS Color Picker: ui/toolbar.js
 *
 * The mode buttons (pixel / rect / lasso), the grid toggle and the lock. Switching modes clears the
 * selection and the result card; pixel mode re-centres the crosshair on the visible photo. Locking
 * re-reads the pixel now under the crosshair.
 *
 * Exposes App.toolbar: init, syncControls.
 */
(function (App) {
    "use strict";

    const { MODE_PIXEL } = App.config;
    const { lockBtn, gridBtn, gridIcon, modeButtons } = App.dom;
    const { state } = App;

    // Brings the buttons in line with state.mode / gridOn / locked, and redraws what depends on them.
    function syncControls() {
        const { mode, gridOn, locked } = state;
        modeButtons.forEach((btn, i) => {
            btn.classList.toggle("active", i === mode);
            btn.setAttribute("aria-pressed", String(i === mode));
        });
        gridIcon.setAttribute("href", gridOn ? "#icon-grid" : "#icon-grid-slash");
        gridBtn.setAttribute("aria-pressed", String(gridOn));
        lockBtn.classList.toggle("locked", locked);
        lockBtn.classList.toggle("unlocked", !locked);
        lockBtn.setAttribute("aria-pressed", String(locked));
        lockBtn.setAttribute("aria-label", locked ? "Unlock to pan and zoom" : "Lock to select colors");
        App.frameLoop.invalidate("reticle", "selection", "zoomBtn");
    }

    function setMode(next) {
        if (next === state.mode) return;
        App.gestures.cancelGestures();
        state.mode = next;
        state.marquee = null;
        state.lasso = [];
        App.resultCard.clearDisplay();
        if (state.mode === MODE_PIXEL && state.image) App.reticle.centerReticle();
        syncControls();
    }

    function init() {
        modeButtons.forEach((btn, i) => btn.addEventListener("click", () => setMode(i)));

        lockBtn.addEventListener("click", () => {
            App.gestures.cancelGestures();
            state.locked = !state.locked;
            syncControls();  // locking re-reads the pixel now under the crosshair
        });

        gridBtn.addEventListener("click", () => {
            state.gridOn = !state.gridOn;
            syncControls();
            App.frameLoop.invalidate("image");
        });
    }

    App.toolbar = Object.freeze({ init, syncControls });
})(window.ColorPicker);
