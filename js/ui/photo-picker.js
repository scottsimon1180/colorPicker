/*
 * iOS Color Picker: ui/photo-picker.js
 *
 * Getting a photo in: the Paste Photo and Select Photo buttons, the placeholder in the empty photo
 * box, the hidden file input (visually hidden but not display: none, and opened with
 * fileInput.click(), for iOS), and ⌘V / Ctrl+V.
 *
 * Pasting: the button reads the clipboard with navigator.clipboard.read(), which exists only in a
 * secure context (HTTPS, localhost) and must start inside the tap (iOS then shows its own Paste
 * prompt). The paste event (⌘V / Ctrl+V) needs neither, so it also works over plain HTTP.
 * Either way a photo on the clipboard wins; failing that, a link to one (text/uri-list or a
 * text/plain that is a single http(s) or data:image link) is loaded from the web as the original
 * file, so nothing is re-compressed. Reading its pixels needs the site's permission (CORS): a site
 * that serves the photo without it gets "That site blocks this photo".
 *
 * loadImage → object URL → Image → setImage (loadImageUrl: the link → Image → setImage). setImage copies the photo into a source canvas capped
 * at MAX_SOURCE_PIXELS (iOS Safari's canvas area limit; larger photos fail silently) and reads its
 * pixels once. The new photo is fully built before the old one is released, so a failed load keeps
 * the current photo. loadToken drops stale loads and pastes.
 *
 * Messages (no photo on the clipboard, a photo that can't be opened) show on the button that was
 * used, which takes the whole row for LOAD_ERROR_MS (data-message on the row; css/style.css).
 *
 * Exposes App.photoPicker: init.
 */
(function (App) {
    "use strict";

    const { MAX_SOURCE_PIXELS, MAX_SOURCE_SIDE, LOAD_ERROR_MS, PLACEHOLDER_RELEASE_MS } = App.config;
    const { placeholder, imageCanvas, fileInput, photoButtons, pasteBtn, pasteLabel, selectBtn, photoStatus } = App.dom;
    const { state } = App;

    const NO_PHOTO_COPIED = "No photo on the clipboard";
    const CANT_OPEN = "Couldn't open that photo";

    let loadToken = 0;
    let linkToken = -1;  // loadToken of the link being downloaded; Paste shows "Loading…" meanwhile
    let placeholderTimer = 0;
    let messageTimer = 0;

    /* ===================== Button labels and messages ===================== */

    function setPasteLabel(text, showText) {
        pasteLabel.textContent = text;
        pasteBtn.classList.toggle("btn-paste-icon", !showText);
    }

    function syncButtonLabels() {
        const loading = linkToken === loadToken;
        setPasteLabel(loading ? "Loading…" : state.image ? "Paste New" : "Paste Photo", loading);
        selectBtn.textContent = state.image ? "Select New" : "Select Photo";
    }

    function showMessage(button, text) {
        clearTimeout(messageTimer);
        syncButtonLabels();
        if (button === pasteBtn) setPasteLabel(text, true);
        else button.textContent = text;
        photoButtons.dataset.message = button === pasteBtn ? "paste" : "select";
        photoStatus.textContent = text;
        messageTimer = setTimeout(clearMessage, LOAD_ERROR_MS);
    }

    function clearMessage() {
        clearTimeout(messageTimer);
        messageTimer = 0;
        delete photoButtons.dataset.message;
        photoStatus.textContent = "";
        syncButtonLabels();
    }

    // Starts a paste or pick, superseding any load still running (and its "Loading…").
    function nextLoad() {
        loadToken++;
        if (linkToken !== -1 || messageTimer) {
            linkToken = -1;
            clearMessage();
        }
        return loadToken;
    }

    /* ===================== Select ===================== */

    function openPicker() {
        fileInput.click();
    }

    /* ===================== Paste ===================== */

    // Prefers a bitmap: Chrome can offer an SVG next to it.
    function preferredImage(items) {
        return items.find(({ type }) => type.startsWith("image/") && type !== "image/svg+xml") ||
            items.find(({ type }) => type.startsWith("image/"));
    }

    // The button: everything before the first await runs inside the tap, as iOS requires.
    async function pasteFromClipboard() {
        const token = nextLoad();
        const clipboard = navigator.clipboard;
        if (!clipboard || typeof clipboard.read !== "function") {
            showMessage(pasteBtn, pasteUnavailableMessage());
            return;
        }

        let blob = null;
        let link = null;
        try {
            const items = await clipboard.read();
            if (token !== loadToken) return;
            const image = preferredImage(items.flatMap((item) => Array.from(item.types, (type) => ({ item, type }))));
            if (image) blob = await image.item.getType(image.type);
            if (!blob) link = await linkFromItems(items);
        } catch (err) {
            if (token !== loadToken) return;
            if (err && err.name === "NotAllowedError") {
                explainRefusal(token);
            } else {
                console.error(err);
                showMessage(pasteBtn, "Couldn't read the clipboard");
            }
            return;
        }

        if (token !== loadToken) return;  // a newer paste or pick superseded this one
        if (blob) loadImage(blob, pasteBtn, token);
        else if (link) loadImageUrl(link, token);
        else showMessage(pasteBtn, NO_PHOTO_COPIED);
    }

    // The first photo link among the clipboard's text, or null.
    async function linkFromItems(items) {
        for (const type of ["text/uri-list", "text/plain"]) {
            for (const item of items) {
                if (!item.types.includes(type)) continue;
                const link = photoLink(await (await item.getType(type)).text());
                if (link) return link;
            }
        }
        return null;
    }

    // The link in copied text: its first line that isn't a text/uri-list "#" comment, if that is one
    // http(s) or data:image URL with no spaces. Whether it really is a photo shows when it loads.
    function photoLink(text) {
        if (typeof text !== "string") return null;
        const trimmed = text.trim();
        if (/^data:image\/[^,]*;base64,/i.test(trimmed)) return trimmed.replace(/\s+/g, "");
        const line = trimmed.split(/[\r\n]+/).map((l) => l.trim()).find((l) => l && l[0] !== "#");
        if (/^data:image\//i.test(line)) return line;  // keep spaces in SVG markup
        if (!line || /\s/.test(line)) return null;
        try {
            const url = new URL(line);
            return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
        } catch (err) {
            return null;
        }
    }

    // Without the Clipboard API (plain HTTP, older browsers) only a keyboard paste can work.
    function pasteUnavailableMessage() {
        if (!window.matchMedia || !window.matchMedia("(pointer: fine)").matches) return "Paste isn't available here";
        return /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent) ? "Press ⌘V to paste" : "Press Ctrl+V to paste";
    }

    // NotAllowedError: on iOS the user dismissed the Paste prompt, which needs no message. Chrome
    // also uses it once clipboard access is blocked for the site, which does.
    function explainRefusal(token) {
        if (!navigator.permissions || typeof navigator.permissions.query !== "function") return;
        navigator.permissions.query({ name: "clipboard-read" }).then((status) => {
            if (status.state === "denied" && token === loadToken) showMessage(pasteBtn, "Clipboard access is blocked");
        }, () => {});  // Safari and Firefox don't name this permission
    }

    // ⌘V / Ctrl+V anywhere in the app.
    function onPaste(e) {
        if (photoButtons.inert) return;  // the settings sheet is open
        const data = e.clipboardData;
        if (!data) return;
        e.preventDefault();

        const token = nextLoad();
        const file = preferredImage(Array.from(data.files || [])) ||
            preferredImage(Array.from(data.items || []).filter((item) => item.kind === "file")
                .map((item) => item.getAsFile()).filter(Boolean));
        const link = file ? null : photoLink(data.getData("text/uri-list")) || photoLink(data.getData("text/plain"));
        if (file) loadImage(file, pasteBtn, token);
        else if (link) loadImageUrl(link, token);
        else showMessage(pasteBtn, NO_PHOTO_COPIED);
    }

    /* ===================== Loading ===================== */

    // Keep the object URL alive through decoding and revoke it on every exit, including stale loads.
    async function loadImage(blob, button, token) {
        let url;
        try {
            url = URL.createObjectURL(blob);
            const img = await readImageUrl(url, false);
            if (token !== loadToken) return;  // a newer paste or pick superseded this one
            setImage(img);
        } catch (err) {
            if (token !== loadToken) return;
            console.error(err);
            showMessage(button, CANT_OPEN);
        } finally {
            if (url) URL.revokeObjectURL(url);
        }
    }

    // A photo from the web, as the original file. With crossOrigin the site must allow reading its
    // pixels (CORS); without, the photo would show but getImageData would throw. no-referrer gets
    // past most hotlink checks and doesn't tell the site where the app lives.
    function readImageUrl(link, cors) {
        return new Promise((resolve, reject) => {
            const img = new Image();
            if (cors) img.crossOrigin = "anonymous";
            img.referrerPolicy = "no-referrer";
            img.onload = () => resolve(img);
            img.onerror = () => reject(new Error("The photo could not be decoded or downloaded."));
            img.src = link;
        });
    }

    async function loadImageUrl(link, token) {
        linkToken = token;
        clearMessage();  // shows "Loading…"
        photoStatus.textContent = "Loading photo";
        let img;
        try {
            img = await readImageUrl(link, true);
        } catch (err) {
            if (token !== loadToken) return;
            // Loading it without CORS tells a site that blocks reading its photos from a link
            // that isn't a photo at all (or no connection).
            const blocked = !link.startsWith("data:") && await readImageUrl(link, false).then(() => true, () => false);
            if (token !== loadToken) return;
            linkToken = -1;
            console.error(err);
            showMessage(pasteBtn, blocked ? "That site blocks this photo"
                : navigator.onLine === false ? "You're offline" : "No photo at that link");
            return;
        }

        if (token !== loadToken) return;  // a newer paste or pick superseded this one
        linkToken = -1;
        try {
            setImage(img);
        } catch (err) {
            console.error(err);
            showMessage(pasteBtn, CANT_OPEN);
        }
    }

    function setImage(img) {
        let width = img.naturalWidth;
        let height = img.naturalHeight;
        if (!width || !height) throw new Error("The photo has no size.");

        const shrink = Math.min(1, Math.sqrt(MAX_SOURCE_PIXELS / (width * height)), MAX_SOURCE_SIDE / Math.max(width, height));
        if (shrink < 1) {
            width = Math.max(1, Math.floor(width * shrink));
            height = Math.max(1, Math.floor(height * shrink));
        }

        const canvas = document.createElement("canvas");
        let data;
        try {
            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext("2d");
            if (!ctx) throw new Error("Unable to allocate the photo canvas.");
            ctx.imageSmoothingEnabled = true;
            ctx.imageSmoothingQuality = "high";
            ctx.drawImage(img, 0, 0, width, height);
            if (ctx.isContextLost?.()) throw new Error("Photo canvas lost.");
            data = ctx.getImageData(0, 0, width, height).data;
        } catch (err) {
            canvas.width = canvas.height = 0;
            throw err;  // the current photo (if any) stays loaded
        }

        let hasAlpha = false;
        for (let i = 3; i < data.length; i += 4) {
            if (data[i] !== 255) { hasAlpha = true; break; }
        }

        // Drop any gesture on the old photo without finishing it (its coordinates no longer apply).
        state.drag = null;
        state.viewPointers.clear();
        state.viewBaseline = null;
        App.frameLoop.cancelLiveAverage();
        state.zoomAnim = null;

        App.photo.releaseImage();
        state.image = { width, height, data, hasAlpha, canvas, preview: null };

        state.zoom = 1;
        state.panX = 0;
        state.panY = 0;
        App.viewport.updateFit();
        App.photo.buildPreview();

        state.marquee = null;
        state.lasso = [];
        App.resultCard.clearDisplay();
        state.reticle.x = state.layout.width / 2;
        state.reticle.y = state.layout.height / 2;

        placeholder.style.display = "none";
        imageCanvas.classList.add("loaded");
        clearMessage();

        state.locked = true;
        App.toolbar.syncControls();
        App.frameLoop.markViewChanged();
    }

    function init() {
        placeholder.addEventListener("pointerdown", () => {
            clearTimeout(placeholderTimer);
            placeholder.classList.add("pressed");
        });
        for (const type of ["pointerup", "pointercancel", "pointerleave"]) {
            placeholder.addEventListener(type, () => {
                clearTimeout(placeholderTimer);
                placeholderTimer = setTimeout(() => placeholder.classList.remove("pressed"), PLACEHOLDER_RELEASE_MS);
            });
        }
        placeholder.addEventListener("click", openPicker);
        selectBtn.addEventListener("click", openPicker);
        pasteBtn.addEventListener("click", pasteFromClipboard);
        document.addEventListener("paste", onPaste);

        fileInput.addEventListener("change", () => {
            const file = fileInput.files && fileInput.files[0];
            fileInput.value = "";  // so picking the same photo again still fires "change"
            if (file) loadImage(file, selectBtn, nextLoad());
        });
    }

    App.photoPicker = Object.freeze({ init });
})(window.ColorPicker);
