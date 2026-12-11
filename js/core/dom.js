/*
 * iOS Color Picker: core/dom.js
 *
 * Every element the app's scripts use, looked up once: an id or class used here must stay in the
 * markup. The one exception is the Interface Layout rows (.layout-row[data-part], .layout-label),
 * which settings/layout-editor.js finds itself because it reorders them.
 *
 * Exposes App.dom.
 */
(function (App) {
    "use strict";

    const { $ } = App.utils;
    const { SETTING_CHOICES, LAYOUT_PARTS } = App.config;

    const settingsLayer = $("settings");
    const layoutScreen = settingsLayer.querySelector(".layout-preview .thumb-screen");
    const gridBtn = $("grid-toggle");

    App.dom = Object.freeze({
        /* ----- Photo area ----- */

        container: document.querySelector(".canvas-container"),
        imageCanvas: $("imageCanvas"),
        selectionCanvas: $("selectionCanvas"),
        placeholder: $("placeholderContent"),
        placeholderText: document.querySelector(".placeholder-text"),
        zoomOutBtn: $("zoom-out-btn"),
        crosshair: $("crosshair"),
        selectionPointer: $("selection-pointer"),

        /* ----- Toolbar ----- */

        lockBtn: $("mode-toggle"),
        gridBtn,
        gridIcon: gridBtn.querySelector("use"),
        modeButtons: [$("mode-crosshair"), $("mode-rect"), $("mode-lasso")],   // in MODE_* order

        /* ----- Result card ----- */

        resultCard: $("result-card"),
        copyButton: $("copy-color"),
        copyStatus: $("copy-status"),
        hexValue: $("hexValue"),
        rgbValue: $("rgbValue"),
        swatch: $("color-swatch"),
        colorInput: $("color-input"),

        /* ----- Paste Photo and Select Photo ----- */

        photoButtons: document.querySelector(".upload-btn-wrapper"),
        pasteBtn: $("pasteBtn"),
        pasteLabel: $("paste-label"),
        selectBtn: $("btnText"),
        selectLabel: $("select-label"),
        fileInput: $("imageLoader"),
        photoStatus: $("photo-status"),

        /* ----- Page chrome ----- */

        statusBand: document.querySelector(".status-band"),
        bottomBand: document.querySelector(".bottom-band"),
        themeColorMeta: document.querySelector('meta[name="theme-color"]'),   // added by the <head> script; absent on iPhone/iPad
        appRegions: document.querySelectorAll(".toolbar, .canvas-container, #result-card, .upload-btn-wrapper"),

        /* ----- Settings sheet ----- */

        settingsBtn: $("settings-btn"),
        settingsLayer,
        settingsSheet: settingsLayer.querySelector(".settings-sheet"),
        settingsHeader: settingsLayer.querySelector(".settings-header"),
        settingsBackdrop: settingsLayer.querySelector(".settings-backdrop"),
        settingsDone: $("settings-done"),
        settingsBack: $("settings-back"),
        settingsPages: {
            main: settingsLayer.querySelector('.settings-body[data-page="main"]'),
            layout: settingsLayer.querySelector('.settings-body[data-page="layout"]'),
        },
        pageTitles: { main: $("settings-title"), layout: $("layout-title") },
        settingInputs: Array.from(settingsLayer.querySelectorAll('input[type="radio"]'))
            .filter((input) => input.name in SETTING_CHOICES),
        appVersion: $("app-version"),

        /* ----- Interface Layout page ----- */

        openLayoutBtn: $("open-layout"),
        layoutList: $("layout-list"),
        layoutReset: $("layout-reset"),
        layoutStatus: $("layout-status"),
        layoutScreen,
        previewParts: LAYOUT_PARTS.map((part) => layoutScreen.querySelector(`[data-part="${part}"]`)),   // in LAYOUT_PARTS order
    });
})(window.ColorPicker);
