/*
 * iOS Color Picker: settings/settings-sheet.js
 *
 * The Settings bottom sheet over a dimmed app, opened by the gear (#settings-btn). Done, a tap on
 * the backdrop, Escape, or dragging the title bar down closes it; a pointercancel (iOS taking the
 * touch) settles it back open. While it is open the app regions are inert and any gesture on the
 * photo has been cancelled.
 *
 * Two pages share the sheet: "main" (Settings) and "layout" (Interface Layout, see
 * settings/layout-editor.js). showSettingsPage() pushes the inner page in from the right, as on iOS.
 *
 * Choice settings (radio groups named after a SETTING_CHOICES entry, e.g. Appearance) save,
 * apply and re-measure on change, inside a color fade (App.systemBars.switchTheme).
 *
 * Every change to the status band's dim (opening, closing, dragging) goes through ui/system-bars.js
 * as well, so iOS's status bar follows it.
 *
 * Exposes App.settingsSheet: init, syncSettingsControls, showSettingsPage.
 */
(function (App) {
    "use strict";

    const { SHEET_DISMISS_FRACTION, SHEET_DISMISS_VELOCITY, SHEET_DIM_FADE_MS } = App.config;
    const {
        statusBand, appRegions, settingsBtn, settingsLayer, settingsSheet, settingsHeader, settingsBackdrop,
        settingsDone, settingsBack, settingsPages, pageTitles, settingInputs, openLayoutBtn,
    } = App.dom;

    let settingsOpen = false;
    let settingsPage = "main";
    let sheetDrag = null;   // { id, startY, lastY, lastT, velocity, offset, height } while the title bar is dragged

    /* ===================== Choice settings ===================== */

    function syncSettingsControls() {
        settingInputs.forEach((input) => { input.checked = input.value === App.settingsStore.settingValue(input.name); });
        App.layoutEditor.syncLayoutControls();
    }

    function onChoiceChange(input) {
        if (!input.checked) return;
        App.settingsStore.settings[input.name] = input.value;
        App.settingsStore.saveSettings();
        const update = () => {
            App.settingsStore.applySettings();
            App.viewport.handleResize();
        };
        // Fade every color at once (not a View Transition: it would freeze iOS's status bar).
        App.systemBars.switchTheme(update);
    }

    /* ===================== Pages ===================== */

    // Shows a page ("main" or "layout"). Pushing slides it in from the right, as on iOS.
    function showSettingsPage(name, animate) {
        App.layoutEditor.finishRowDrag(false);
        settingsPage = name;
        const inner = name === "layout";
        if (!animate) settingsSheet.classList.add("instant");
        else App.systemBars.noteSheetMotion();
        settingsSheet.classList.toggle("on-layout", inner);
        settingsPages.main.inert = inner;
        settingsPages.layout.inert = !inner;
        pageTitles.main.setAttribute("aria-hidden", String(inner));
        pageTitles.layout.setAttribute("aria-hidden", String(!inner));
        settingsSheet.setAttribute("aria-labelledby", pageTitles[name].id);
        updateHairline();
        if (!animate) {
            void settingsSheet.offsetWidth;
            settingsSheet.classList.remove("instant");
        }
    }

    // A hairline under the title bar once the visible page has scrolled.
    function updateHairline() {
        settingsSheet.classList.toggle("scrolled", settingsPages[settingsPage].scrollTop > 0);
    }

    /* ===================== The sheet ===================== */

    function openSettings() {
        if (settingsOpen) return;
        settingsOpen = true;
        App.gestures.cancelGestures();
        syncSettingsControls();
        settingsPages.main.scrollTop = 0;
        settingsPages.layout.scrollTop = 0;
        showSettingsPage("main", false);
        appRegions.forEach((el) => { el.inert = true; });
        settingsLayer.classList.add("open");
        document.documentElement.classList.add("settings-open");
        App.systemBars.setSheetBars(true);
        settingsBtn.setAttribute("aria-expanded", "true");
        settingsSheet.focus({ preventScroll: true });
    }

    function closeSettings() {
        if (!settingsOpen) return;
        settingsOpen = false;
        App.layoutEditor.finishRowDrag(false);
        releaseSheetDrag();
        appRegions.forEach((el) => { el.inert = false; });
        settingsLayer.classList.remove("open");
        document.documentElement.classList.remove("settings-open");
        App.systemBars.setSheetBars(false);
        settingsBtn.setAttribute("aria-expanded", "false");
        settingsBtn.focus({ preventScroll: true });
    }

    // Ends a title-bar drag and hands the sheet, backdrop and status band back to their CSS
    // transitions, which animate them from where the finger left them to open (or, if
    // closeSettings follows, to closed).
    function releaseSheetDrag() {
        const d = sheetDrag;
        sheetDrag = null;
        settingsLayer.classList.remove("dragging");
        settingsSheet.style.transform = "";
        settingsBackdrop.style.opacity = "";
        statusBand.style.transition = "";
        statusBand.style.removeProperty("--sheet-dim");
        if (d) {
            App.systemBars.noteSheetMotion();
            App.systemBars.refresh(SHEET_DIM_FADE_MS);
        }
        return d;
    }

    function onHeaderPointerDown(e) {
        if (!settingsOpen || sheetDrag || e.button !== 0 || e.target.closest("button")) return;
        sheetDrag = {
            id: e.pointerId, startY: e.clientY, lastY: e.clientY, lastT: e.timeStamp, velocity: 0, offset: 0,
            height: Math.max(1, settingsSheet.offsetHeight),
        };
        try { settingsHeader.setPointerCapture(e.pointerId); } catch (err) { /* synthetic pointer: nothing to capture */ }
        App.systemBars.endThemeFade();
        settingsLayer.classList.add("dragging");
        statusBand.style.transition = "none";
    }

    function onHeaderPointerMove(e) {
        if (!sheetDrag || e.pointerId !== sheetDrag.id) return;
        const dt = e.timeStamp - sheetDrag.lastT;
        if (dt > 0) sheetDrag.velocity = (e.clientY - sheetDrag.lastY) / dt;
        sheetDrag.lastY = e.clientY;
        sheetDrag.lastT = e.timeStamp;
        // Down follows the finger; up only gives a little, as the sheet is already fully open.
        const dy = e.clientY - sheetDrag.startY;
        sheetDrag.offset = dy > 0 ? dy : dy / 6;
        settingsSheet.style.transform = `translateY(${sheetDrag.offset}px)`;
        // The backdrop lightens as the sheet goes down; the status band (over the backdrop) keeps
        // in step, or a darker strip would show behind the status bar in light mode.
        const dim = 1 - Math.min(1, Math.max(0, sheetDrag.offset) / sheetDrag.height);
        settingsBackdrop.style.opacity = String(dim);
        statusBand.style.setProperty("--sheet-dim", `${dim * 100}%`);
        App.systemBars.refresh();
    }

    function endSheetDrag(e) {
        if (!sheetDrag || e.pointerId !== sheetDrag.id) return;
        const d = releaseSheetDrag();
        if (e.type !== "pointerup") return;  // cancelled (e.g. iOS took the touch): settle back open
        const flick = e.timeStamp - d.lastT < 100 ? d.velocity : 0;
        const farEnough = d.offset > d.height * SHEET_DISMISS_FRACTION;
        if (flick > SHEET_DISMISS_VELOCITY || (farEnough && flick > -SHEET_DISMISS_VELOCITY)) closeSettings();
    }

    function init() {
        settingInputs.forEach((input) => input.addEventListener("change", () => onChoiceChange(input)));

        Object.values(settingsPages).forEach((page) => page.addEventListener("scroll", updateHairline, { passive: true }));

        openLayoutBtn.addEventListener("click", () => {
            showSettingsPage("layout", true);
            settingsPages.layout.focus({ preventScroll: true });
        });

        settingsBack.addEventListener("click", () => {
            showSettingsPage("main", true);
            openLayoutBtn.focus({ preventScroll: true });
        });

        settingsHeader.addEventListener("pointerdown", onHeaderPointerDown);
        settingsHeader.addEventListener("pointermove", onHeaderPointerMove);
        settingsHeader.addEventListener("pointerup", endSheetDrag);
        settingsHeader.addEventListener("pointercancel", endSheetDrag);

        settingsBtn.addEventListener("click", openSettings);
        settingsDone.addEventListener("click", closeSettings);
        settingsBackdrop.addEventListener("click", closeSettings);
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape" && settingsOpen) closeSettings();
        });
    }

    App.settingsSheet = Object.freeze({ init, syncSettingsControls, showSettingsPage });
})(window.ColorPicker);
