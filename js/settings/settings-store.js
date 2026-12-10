/*
 * iOS Color Picker: settings/settings-store.js
 *
 * The saved settings: one JSON object in localStorage[SETTINGS_KEY] (see core/config.js for its
 * shape). Storage errors are swallowed; the choice then lasts only for the visit.
 * applySettings() puts every non-default choice on <html> as data-<name>, which the CSS styles,
 * and the layout order on <html> as --order-<part>.
 *
 * The <head> script in index.html applies the same settings before first paint, from its own lists
 * of each setting's non-default values and of the layout parts. Keep those lists and the storage
 * key in step with SETTING_CHOICES, LAYOUT_PARTS and SETTINGS_KEY.
 *
 * Exposes App.settingsStore: init, settings, saveSettings, settingValue, layoutOrder,
 * setOrderVars, applySettings.
 */
(function (App) {
    "use strict";

    const { DESKTOP, SETTINGS_KEY, SETTING_CHOICES, LAYOUT_PARTS } = App.config;
    const { themeColorMeta } = App.dom;

    function loadSettings() {
        let saved = null;
        try { saved = JSON.parse(localStorage.getItem(SETTINGS_KEY)); } catch (e) { /* storage blocked or unreadable */ }
        return saved && typeof saved === "object" && !Array.isArray(saved) ? saved : {};
    }

    // The settings object itself: change a field, then call saveSettings().
    const settings = loadSettings();

    function saveSettings() {
        try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch (e) { /* storage blocked: lasts until the app closes */ }
    }

    // The saved value, or the default when it is missing or not one of the choices.
    function settingValue(name) {
        const choices = SETTING_CHOICES[name];
        return choices.includes(settings[name]) ? settings[name] : choices[0];
    }

    // The saved layout, or the default unless it lists each part exactly once.
    function layoutOrder() {
        const saved = settings.layout;
        const valid = Array.isArray(saved) && saved.length === LAYOUT_PARTS.length
            && LAYOUT_PARTS.every((part) => saved.includes(part));
        return valid ? saved.slice() : LAYOUT_PARTS.slice();
    }

    function setOrderVars(el, order) {
        order.forEach((part, i) => el.style.setProperty(`--order-${part}`, String(i)));
    }

    // e.g. <html data-theme="dark" style="--order-values: 0; ...">; a default choice leaves no attribute.
    function applySettings() {
        const root = document.documentElement;
        for (const name of Object.keys(SETTING_CHOICES)) {
            const value = settingValue(name);
            if (value === SETTING_CHOICES[name][0]) delete root.dataset[name];
            else root.dataset[name] = value;
        }
        setOrderVars(root, layoutOrder());
        syncThemeColor();
    }

    // The <meta name="theme-color"> the <head> script adds (not on iPhone/iPad) colors an installed
    // Chrome/Edge app's title bar; keep it on the current --app-bg, for the theme setting and,
    // under Auto, the device's light/dark switch.
    function syncThemeColor() {
        if (!themeColorMeta) return;
        const color = getComputedStyle(document.documentElement).getPropertyValue("--app-bg").trim();
        if (color) themeColorMeta.content = color;
        if (DESKTOP) App.frameLoop.invalidate("cursor", "reticle");
    }

    function init() {
        if (themeColorMeta && window.matchMedia) {
            const darkScheme = window.matchMedia("(prefers-color-scheme: dark)");
            if (darkScheme.addEventListener) darkScheme.addEventListener("change", syncThemeColor);
            else if (darkScheme.addListener) darkScheme.addListener(syncThemeColor);
        }
    }

    App.settingsStore = Object.freeze({
        init, settings, saveSettings, settingValue, layoutOrder, setOrderVars, applySettings,
    });
})(window.ColorPicker);
