/*
 * iOS Color Picker: view/photo.js
 *
 * The loaded photo (state.image): reading native-resolution pixels, keeping an optional reduced
 * display preview, and freeing its canvases. The picker supplies the browser-decoded image.
 *
 * Exposes App.photo: createImage, blockAt, pixelAt, buildPreview, releaseImage.
 */
(function (App) {
    "use strict";

    const { sizeCanvas } = App.utils;
    const { MAX_SOURCE_PIXELS, MAX_SOURCE_SIDE, SOURCE_TILE_SIDE, SOURCE_BAND_PIXELS } = App.config;
    const { state } = App;

    function readBlock(ctx, source, left, top, width, height) {
        ctx.clearRect(0, 0, width, height);
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(source, left, top, width, height, 0, 0, width, height);
        const data = ctx.getImageData(0, 0, width, height, { colorSpace: "srgb" }).data;
        if (ctx.isContextLost?.()) throw new Error("Photo canvas lost.");
        return { left, top, width, data };
    }

    function pixelContext(canvas) {
        const ctx = canvas.getContext("2d", { colorSpace: "srgb", willReadFrequently: true });
        if (!ctx) throw new Error("Unable to allocate the photo canvas.");
        return ctx;
    }

    function createImage(source) {
        const { naturalWidth: width, naturalHeight: height } = source;
        if (!width || !height) throw new Error("The photo has no size.");

        if (width * height <= MAX_SOURCE_PIXELS && Math.max(width, height) <= MAX_SOURCE_SIDE) {
            const canvas = document.createElement("canvas");
            try {
                sizeCanvas(canvas, width, height);
                const block = readBlock(pixelContext(canvas), source, 0, 0, width, height);
                let hasAlpha = false;
                for (let i = 3; i < block.data.length; i += 4) {
                    if (block.data[i] !== 255) { hasAlpha = true; break; }
                }
                return { width, height, source: canvas, canvas, block, hasAlpha, preview: null };
            } catch (err) {
                canvas.width = canvas.height = 0;
                if (err.name === "SecurityError") throw err;
                // Try a bounded canvas if the browser could not allocate the full bitmap.
            }
        }

        const tileHeight = Math.max(1, Math.min(SOURCE_TILE_SIDE, height, Math.floor(SOURCE_BAND_PIXELS / width)));
        const canvas = document.createElement("canvas");
        try {
            sizeCanvas(canvas, Math.min(width, SOURCE_TILE_SIDE), tileHeight);
            const ctx = pixelContext(canvas);
            const image = { width, height, source, canvas, ctx, tileHeight, bandTop: -1, tiles: new Map(), hasAlpha: true, preview: null };
            readTile(image, Math.floor(width / 2), Math.floor(height / 2));
            return image;
        } catch (err) {
            canvas.width = canvas.height = 0;
            throw err;
        }
    }

    // Cache one horizontal band at a time. Area selections scan top to bottom, so each tile
    // can serve multiple rows without retaining a full-resolution copy of a large photo.
    function readTile(image, x, y) {
        const { width, height, source, ctx, tileHeight, tiles } = image;
        const top = y - y % tileHeight;
        const left = x - x % SOURCE_TILE_SIDE;
        if (top !== image.bandTop) {
            tiles.clear();
            image.bandTop = top;
        }
        if (!tiles.has(left)) {
            const tileWidth = Math.min(SOURCE_TILE_SIDE, width - left);
            const rows = Math.min(tileHeight, height - top);
            tiles.set(left, readBlock(ctx, source, left, top, tileWidth, rows));
        }
        return tiles.get(left);
    }

    function blockAt(x, y) {
        const { image } = state;
        return image.block || readTile(image, x, y);
    }

    // RGBA of an integer source pixel inside the photo, in the result card's sRGB space.
    function pixelAt(x, y) {
        const { left, top, width, data } = blockAt(x, y);
        const i = ((y - top) * width + x - left) * 4;
        return [data[i], data[i + 1], data[i + 2], data[i + 3]];
    }

    // A reduced copy for the fitted view so zoomed-out redraws can avoid resampling the source.
    function buildPreview() {
        const { image } = state;
        if (!image) return;
        const target = Math.min(1, state.fitScale * state.layout.dpr * 2,
            MAX_SOURCE_SIDE / Math.max(image.width, image.height));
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
            ctx.drawImage(image.source, 0, 0, width, height);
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

    App.photo = Object.freeze({ createImage, blockAt, pixelAt, buildPreview, releaseImage });
})(window.ColorPicker);
