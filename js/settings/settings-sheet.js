/*
 * iOS Color Picker: settings/settings-sheet.js
 *
 * The Settings bottom sheet over a dimmed app, opened by the gear (#settings-btn). Done, a tap on
 * the backdrop, Escape, or swiping the sheet down closes it. A swipe on a page scrolls it toward
 * the top first. While the sheet is open the app regions are inert and any gesture on the photo
 * has been cancelled.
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

    const {
        SHEET_SWIPE_SLOP, SHEET_DISMISS_FRACTION, SHEET_DISMISS_VELOCITY, SHEET_FLICK_MAX_AGE_MS,
        SHEET_SCROLL_PROJECTION_MS, SHEET_UP_RESISTANCE, SHEET_DIM_FADE_MS,
    } = App.config;
    const { reducedMotion } = App.utils;
    const {
        statusBand, appRegions, settingsBtn, settingsLayer, settingsSheet, settingsBackdrop,
        settingsDone, settingsBack, settingsPages, pageTitles, settingInputs, openLayoutBtn,
    } = App.dom;

    let settingsOpen = false;
    let settingsPage = "main";
    let sheetDrag = null;
    let suppressPointerClick = false;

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
        releaseSheetDrag();
        App.layoutEditor.finishRowDrag(false);
        settingsPage = name;
        const inner = name === "layout";
        settingsBack.inert = !inner;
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
        settingsSheet.inert = false;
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
        settingsSheet.inert = true;
        settingsLayer.classList.remove("open");
        document.documentElement.classList.remove("settings-open");
        App.systemBars.setSheetBars(false);
        settingsBtn.setAttribute("aria-expanded", "false");
        settingsBtn.focus({ preventScroll: true });
    }

    // Ends a drag and hands the sheet, backdrop and status band back to their CSS
    // transitions, which animate them from where the finger left them to open (or, if
    // closeSettings follows, to closed).
    function releaseSheetDrag() {
        const d = sheetDrag;
        sheetDrag = null;
        if (!d?.pulling) return;
        settingsLayer.classList.remove("dragging");
        settingsSheet.style.transform = "";
        settingsBackdrop.style.opacity = "";
        statusBand.style.transition = "";
        statusBand.style.removeProperty("--sheet-dim");
        App.systemBars.noteSheetMotion();
        App.systemBars.refresh(SHEET_DIM_FADE_MS);
    }

    function onSheetPointerDown(e) {
        if (!settingsOpen || sheetDrag || !e.isPrimary || e.button !== 0 || e.target.closest(".layout-grip")) return;
        const page = settingsPages[settingsPage];
        sheetDrag = {
            id: e.pointerId, startX: e.clientX, startY: e.clientY, lastY: e.clientY, lastT: e.timeStamp,
            page: page.contains(e.target) ? page : null,
            axis: null, velocity: 0, offset: 0, height: Math.max(1, settingsSheet.offsetHeight), pulling: false,
        };
    }

    function setSheetOffset(d, offset) {
        if (offset === d.offset) return;
        if (!d.pulling) {
            d.pulling = true;
            App.systemBars.endThemeFade();
            settingsLayer.classList.add("dragging");
            statusBand.style.transition = "none";
        }
        d.offset = offset;
        settingsSheet.style.transform = `translateY(${offset}px)`;
        // The backdrop lightens as the sheet goes down; the status band (over the backdrop) keeps
        // in step, or a darker strip would show behind the status bar in light mode.
        const dim = 1 - Math.min(1, Math.max(0, offset) / d.height);
        settingsBackdrop.style.opacity = String(dim);
        statusBand.style.setProperty("--sheet-dim", `${dim * 100}%`);
        App.systemBars.refresh();
    }

    function onSheetPointerMove(e) {
        const d = sheetDrag;
        if (!d || e.pointerId !== d.id) return;
        if (!d.axis) {
            const dx = Math.abs(e.clientX - d.startX);
            const dy = Math.abs(e.clientY - d.startY);
            if (Math.max(dx, dy) < SHEET_SWIPE_SLOP) return;
            d.axis = dy > dx ? "vertical" : "horizontal";
            suppressPointerClick = true;
            if (e.type === "pointermove") {
                try { settingsSheet.setPointerCapture(e.pointerId); } catch (err) { /* synthetic pointer */ }
            }
        }
        if (d.axis !== "vertical" || e.clientY === d.lastY) return;

        const delta = e.clientY - d.lastY;
        const dt = e.timeStamp - d.lastT;
        if (dt > 0) d.velocity = delta / dt;
        d.lastY = e.clientY;
        d.lastT = e.timeStamp;

        if (d.page) {
            // Consume the pull in the scroll view first. Any distance past the top moves the
            // sheet, and reversing the gesture brings the sheet back before scrolling again.
            const position = d.offset + delta - d.page.scrollTop;
            d.page.scrollTop = Math.max(0, -position);
            setSheetOffset(d, Math.max(0, position));
        } else {
            const dy = e.clientY - d.startY;
            setSheetOffset(d, dy >= 0 ? dy : dy / SHEET_UP_RESISTANCE);
        }
    }

    function endSheetDrag(e) {
        const d = sheetDrag;
        if (!d || e.pointerId !== d.id) return;
        if (e.type === "pointerup") onSheetPointerMove(e);
        releaseSheetDrag();
        if (e.type !== "pointerup") return;  // cancelled (e.g. iOS took the touch): settle back open
        const flick = e.timeStamp - d.lastT < SHEET_FLICK_MAX_AGE_MS ? d.velocity : 0;
        const farEnough = d.offset > d.height * SHEET_DISMISS_FRACTION;
        if (d.offset > 0 && (flick > SHEET_DISMISS_VELOCITY || (farEnough && flick > -SHEET_DISMISS_VELOCITY))) {
            closeSettings();
        } else if (d.offset === 0 && d.page && e.pointerType === "touch" && flick && !reducedMotion.matches) {
            d.page.scrollBy({ top: -flick * SHEET_SCROLL_PROJECTION_MS, behavior: "smooth" });
        }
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

        settingsSheet.addEventListener("pointerdown", onSheetPointerDown);
        window.addEventListener("pointermove", onSheetPointerMove);
        window.addEventListener("pointerup", endSheetDrag);
        window.addEventListener("pointercancel", endSheetDrag);
        window.addEventListener("blur", releaseSheetDrag);
        settingsSheet.addEventListener("lostpointercapture", (e) => {
            if (e.target === settingsSheet) endSheetDrag(e);
        });
        settingsSheet.addEventListener("dragstart", (e) => e.preventDefault());

        // A pointer drag can still generate a click, including on labels that forward the click
        // to a setting, or on the backdrop during dismissal. A new press or a keyboard click works normally.
        settingsLayer.addEventListener("pointerdown", (e) => {
            if (!sheetDrag && e.isPrimary && e.button === 0) suppressPointerClick = false;
        }, true);
        settingsLayer.addEventListener("click", (e) => {
            if (suppressPointerClick && e.detail > 0) {
                e.preventDefault();
                e.stopImmediatePropagation();
            }
        }, true);

        settingsBtn.addEventListener("click", openSettings);
        settingsDone.addEventListener("click", closeSettings);
        settingsBackdrop.addEventListener("click", closeSettings);
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape" && settingsOpen) closeSettings();
        });
    }

    App.settingsSheet = Object.freeze({ init, syncSettingsControls, showSettingsPage, closeSettings });
})(window.ColorPicker);
