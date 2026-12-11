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

    const { DESKTOP, MODE_PIXEL } = App.config;
    const { settingsBtn, lockBtn, gridBtn, gridIcon, modeButtons } = App.dom;
    const { state } = App;

    function syncGrid() {
        gridIcon.setAttribute("href", state.gridOn ? "#icon-grid" : "#icon-grid-slash");
        gridBtn.setAttribute("aria-pressed", String(state.gridOn));
    }

    // Brings the buttons in line with state.mode / gridOn / locked, and redraws what depends on them.
    function syncControls() {
        const { mode, locked } = state;
        modeButtons.forEach((btn, i) => {
            btn.classList.toggle("active", i === mode);
            btn.setAttribute("aria-pressed", String(i === mode));
        });
        syncGrid();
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

        if (DESKTOP) {
            const viewGroup = gridBtn.parentElement;
            settingsBtn.before(gridBtn);
            viewGroup.prepend(settingsBtn);
        } else {
            lockBtn.addEventListener("click", () => {
                App.gestures.cancelGestures();
                App.viewport.clearResizeAnchor();
                state.locked = !state.locked;
                syncControls();  // locking re-reads the pixel now under the crosshair
            });
        }

        gridBtn.addEventListener("click", () => {
            state.gridOn = !state.gridOn;
            syncGrid();
            App.frameLoop.invalidate("image");
        });
    }

    App.toolbar = Object.freeze({ init, syncControls });
})(window.ColorPicker);
