/*
 * iOS Color Picker: view/photo.js
 *
 * The loaded photo (state.image): reading its pixels, its reduced preview copy, and freeing it.
 * Loading a new photo is ui/photo-picker.js.
 *
 * Exposes App.photo: pixelAt, buildPreview, releaseImage.
 */
(function (App) {
    "use strict";

    const { sizeCanvas } = App.utils;
    const { state } = App;

    // [r, g, b] of source pixel (x, y); x and y must be whole and inside the photo.
    function pixelAt(x, y) {
        const { image } = state;
        const i = (y * image.width + x) * 4;
        const d = image.data;
        return [d[i], d[i + 1], d[i + 2]];
    }

    // A reduced copy of the photo used while it is shown smaller than its own resolution, so
    // zoomed-out drawing never has to shrink a 12-megapixel source more than ~2× per frame.
    function buildPreview() {
        const { image } = state;
        if (!image) return;
        const target = Math.min(1, state.fitScale * state.layout.dpr * 2);
        if (target > 0.75) {
            if (image.preview) {
                image.preview.canvas.width = image.preview.canvas.height = 0;
                image.preview = null;
            }
            return;
        }
        if (image.preview && Math.abs(image.preview.scale / target - 1) < 0.25) return;

        const width = Math.max(1, Math.round(image.width * target));
        const height = Math.max(1, Math.round(image.height * target));
        // The preview is optional. Under memory pressure the renderer can use the source directly.
        let canvas;
        try {
            canvas = image.preview ? image.preview.canvas : document.createElement("canvas");
            sizeCanvas(canvas, width, height);
            const ctx = canvas.getContext("2d");
            if (!ctx) throw new Error("Unable to allocate the preview.");
            ctx.imageSmoothingEnabled = true;
            ctx.imageSmoothingQuality = "high";
            ctx.drawImage(image.canvas, 0, 0, width, height);
            if (ctx.isContextLost?.()) throw new Error("Preview canvas lost.");
            image.preview = { canvas, scale: target, sx: width / image.width, sy: height / image.height };
        } catch (err) {
            if (canvas) canvas.width = canvas.height = 0;
            image.preview = null;
        }
    }

    function releaseImage() {
        const { image } = state;
        if (!image) return;
        // Shrinking the canvases frees their memory right away (Safari is slow to reclaim it otherwise).
        image.canvas.width = image.canvas.height = 0;
        if (image.preview) image.preview.canvas.width = image.preview.canvas.height = 0;
        state.image = null;
    }

    App.photo = Object.freeze({ pixelAt, buildPreview, releaseImage });
})(window.ColorPicker);
