/*
 * iOS Color Picker: ui/result-card.js
 *
 * The result card: HEX and RGB text, the swatch, and its active state. Tapping the card copies the
 * six hex digits (flashing COPIED! or ERROR). The swatch holds an invisible native <input type="color"> for
 * setting a color by hand; its click stops propagation so it doesn't also copy.
 *
 * Copying: navigator.clipboard exists only in a secure context (HTTPS, localhost). Over plain HTTP,
 * such as an iPhone loading the PC's LAN address, copyText falls back to a textarea and
 * execCommand("copy"). Keep both paths.
 *
 * Exposes App.resultCard: init, showColor, clearDisplay.
 */
(function (App) {
    "use strict";

    const { COPY_FLASH_MS } = App.config;
    const { toHex } = App.utils;
    const { resultCard, copyButton, copyStatus, hexValue, rgbValue, swatch, colorInput } = App.dom;

    let shownHex = "";
    let shownRGB = null;
    let hexFlashTimer = 0;
    let copyToken = 0;

    /* ===================== Display ===================== */

    function showColor(r, g, b) {
        if (shownRGB && shownRGB[0] === r && shownRGB[1] === g && shownRGB[2] === b) return;
        shownRGB = [r, g, b];
        shownHex = toHex(r, g, b);
        stopHexFlash();
        hexValue.textContent = shownHex;
        rgbValue.textContent = `${r}, ${g}, ${b}`;
        swatch.style.backgroundColor = `rgb(${r}, ${g}, ${b})`;
        colorInput.value = shownHex.toLowerCase();
        copyButton.disabled = false;
        copyButton.setAttribute("aria-label", `Copy ${shownHex}, RGB ${rgbValue.textContent}`);
        resultCard.classList.add("active");
    }

    function clearDisplay() {
        shownRGB = null;
        shownHex = "";
        stopHexFlash();
        hexValue.textContent = "#------";
        rgbValue.textContent = "---, ---, ---";
        swatch.style.backgroundColor = "transparent";
        colorInput.value = "#000000";
        copyButton.disabled = true;
        copyButton.setAttribute("aria-label", "Copy HEX color");
        resultCard.classList.remove("active");
    }

    function stopHexFlash() {
        copyToken++;
        copyStatus.textContent = "";
        if (!hexFlashTimer) return;
        clearTimeout(hexFlashTimer);
        hexFlashTimer = 0;
    }

    function flashHex(text) {
        stopHexFlash();
        hexValue.textContent = text;
        copyStatus.textContent = text;
        hexFlashTimer = setTimeout(() => {
            hexFlashTimer = 0;
            hexValue.textContent = shownHex || "#------";
        }, COPY_FLASH_MS);
    }

    /* ===================== Copying ===================== */

    // navigator.clipboard only exists on HTTPS / localhost; plain-HTTP (e.g. a LAN address) needs the fallback.
    async function copyText(text, token) {
        if (window.isSecureContext && typeof navigator.clipboard?.writeText === "function") {
            try {
                await navigator.clipboard.writeText(text);
                return true;
            } catch (err) {
                if (token !== copyToken) return false;
            }
        }
        return legacyCopy(text);
    }

    function legacyCopy(text) {
        const focused = document.activeElement;
        const area = document.createElement("textarea");
        area.value = text;
        area.setAttribute("readonly", "");
        area.style.cssText =
            "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;font-size:16px;" +
            "-webkit-user-select:text;user-select:text;";
        document.body.appendChild(area);
        area.select();
        area.setSelectionRange(0, text.length);  // iOS needs an explicit range
        let ok = false;
        try {
            ok = document.execCommand("copy");
        } catch (err) {
            ok = false;
        }
        area.remove();
        if (focused) focused.focus({ preventScroll: true });
        return ok;
    }

    function init() {
        resultCard.addEventListener("click", () => {
            if (!shownHex) return;
            const token = ++copyToken;
            copyText(shownHex.slice(1), token).then((ok) => {
                if (token === copyToken) flashHex(ok ? "COPIED!" : "ERROR");
            });
        });

        // The swatch hides a native color input: picking there sets the displayed color by hand.
        colorInput.addEventListener("click", (e) => e.stopPropagation());
        colorInput.addEventListener("input", () => {
            const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(colorInput.value);
            if (m) showColor(parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16));
        });
    }

    App.resultCard = Object.freeze({ init, showColor, clearDisplay });
})(window.ColorPicker);
