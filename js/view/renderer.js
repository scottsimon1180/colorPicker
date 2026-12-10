/*
 * iOS Color Picker: view/renderer.js
 *
 * Draws the two canvases, both sized to the container at device resolution:
 *   #imageCanvas      only the on-screen part of the photo, plus the pixel grid.
 *   #selectionCanvas  the marquee or lasso: tint, black frame, white marching ants, resize handles.
 * Enlarged photos use nearest-neighbor; reduced ones are smoothed, from image.preview when it can.
 * Called only from the frame loop.
 *
 * Exposes App.renderer: drawImageLayer, drawSelectionLayer, hasSelection.
 */
(function (App) {
    "use strict";

    const {
        GRID_MIN_PIXEL_SIZE, GRID_COLOR, HANDLE_SIZE, SELECTION_FILL, SELECTION_LINE_WIDTH,
        ANTS_DASH, ANTS_SPEED, MODE_RECT, MODE_LASSO,
    } = App.config;
    const { clamp, reducedMotion } = App.utils;
    const { imageCanvas, selectionCanvas } = App.dom;
    const { state } = App;

    const imageCtx = imageCanvas.getContext("2d", { colorSpace: "srgb" });
    const selectionCtx = selectionCanvas.getContext("2d");

    /* ===================== Photo layer ===================== */

    function drawImageLayer() {
        const ctx = imageCtx;
        const { layout, image } = state;
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.clearRect(0, 0, imageCanvas.width, imageCanvas.height);
        if (!image) return;

        const s = App.viewport.pixelSize();
        const o = App.viewport.imageOrigin();
        const W = image.width;
        const H = image.height;

        // Only the source pixels that are on screen.
        const x0 = clamp(Math.floor(-o.x / s), 0, W);
        const x1 = clamp(Math.ceil((layout.width - o.x) / s), 0, W);
        const y0 = clamp(Math.floor(-o.y / s), 0, H);
        const y1 = clamp(Math.ceil((layout.height - o.y) / s), 0, H);
        if (x1 <= x0 || y1 <= y0) return;

        // The bitmap dimensions are rounded individually, so the two scales can differ from DPR.
        const scaleX = imageCanvas.width / layout.width;
        const scaleY = imageCanvas.height / layout.height;
        const dx = (o.x + x0 * s) * scaleX;
        const dy = (o.y + y0 * s) * scaleY;
        const dw = (x1 - x0) * s * scaleX;
        const dh = (y1 - y0) * s * scaleY;
        const devicePixelSize = s * Math.min(scaleX, scaleY);

        if (devicePixelSize >= 1) {
            // Enlarged: hard pixel edges.
            ctx.imageSmoothingEnabled = false;
            ctx.drawImage(image.source, x0, y0, x1 - x0, y1 - y0, dx, dy, dw, dh);
        } else {
            // Reduced: smooth, from the preview when it is detailed enough.
            ctx.imageSmoothingEnabled = true;
            ctx.imageSmoothingQuality = "medium";
            const p = image.preview;
            if (p && s * Math.max(scaleX, scaleY) <= Math.min(p.sx, p.sy)) {
                const pw = p.canvas.width;
                const ph = p.canvas.height;
                const sx = Math.min(x0 * p.sx, pw);
                const sy = Math.min(y0 * p.sy, ph);
                ctx.drawImage(p.canvas, sx, sy, Math.min((x1 - x0) * p.sx, pw - sx), Math.min((y1 - y0) * p.sy, ph - sy), dx, dy, dw, dh);
            } else {
                ctx.drawImage(image.source, x0, y0, x1 - x0, y1 - y0, dx, dy, dw, dh);
            }
        }

        if (state.gridOn && s >= GRID_MIN_PIXEL_SIZE) drawGrid(o, s, x0, x1, y0, y1, scaleX, scaleY);
    }

    function drawGrid(o, s, x0, x1, y0, y1, scaleX, scaleY) {
        const ctx = imageCtx;
        const lineX = Math.max(1, Math.round(scaleX));  // 1 CSS px, snapped to whole bitmap pixels
        const lineY = Math.max(1, Math.round(scaleY));
        const b = App.viewport.visibleImageBounds();
        const left = Math.round(b.left * scaleX);
        const right = Math.round(b.right * scaleX);
        const top = Math.round(b.top * scaleY);
        const bottom = Math.round(b.bottom * scaleY);

        // One path, one fill: crossings are not darkened twice.
        ctx.beginPath();
        for (let i = x0; i <= x1; i++) {
            ctx.rect(Math.round((o.x + i * s) * scaleX) - Math.floor(lineX / 2), top, lineX, bottom - top);
        }
        for (let j = y0; j <= y1; j++) {
            ctx.rect(left, Math.round((o.y + j * s) * scaleY) - Math.floor(lineY / 2), right - left, lineY);
        }
        ctx.fillStyle = GRID_COLOR;
        ctx.fill();
    }

    /* ===================== Selection layer ===================== */

    function hasSelection() {
        if (!state.image) return false;
        if (state.mode === MODE_RECT) return !!state.marquee;
        if (state.mode === MODE_LASSO) return state.lasso.length >= 2;
        return false;
    }

    function drawSelectionLayer(now) {
        const ctx = selectionCtx;
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.clearRect(0, 0, selectionCanvas.width, selectionCanvas.height);
        if (!hasSelection()) return;

        const { layout, image, lasso } = state;
        ctx.setTransform(selectionCanvas.width / layout.width, 0, 0, selectionCanvas.height / layout.height, 0, 0);
        const s = App.viewport.pixelSize();
        const o = App.viewport.imageOrigin();
        let box = null;
        const isLasso = state.mode === MODE_LASSO;
        const showSelectedPixels = isLasso && s >= GRID_MIN_PIXEL_SIZE;
        ctx.fillStyle = SELECTION_FILL;

        if (isLasso) {
            ctx.save();
            ctx.beginPath();
            ctx.rect(o.x, o.y, image.width * s, image.height * s);
            ctx.clip();
            if (showSelectedPixels) drawLassoPixels(ctx, lasso, o, s, layout);
        }

        ctx.beginPath();
        if (state.mode === MODE_RECT) {
            const n = App.marquee.normalizedMarquee();
            box = {
                x: o.x + n.minX * s,
                y: o.y + n.minY * s,
                w: (n.maxX - n.minX + 1) * s,
                h: (n.maxY - n.minY + 1) * s,
            };
            ctx.rect(box.x, box.y, box.w, box.h);
        } else {
            traceLasso(ctx, o, s);
        }
        ctx.closePath();
        if (!showSelectedPixels) ctx.fill();

        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        ctx.lineWidth = SELECTION_LINE_WIDTH;

        // Solid black frame under white marching ants.
        ctx.setLineDash([]);
        ctx.strokeStyle = "#000000";
        ctx.stroke();

        ctx.setLineDash([ANTS_DASH, ANTS_DASH]);
        ctx.lineDashOffset = reducedMotion.matches ? 0 : -((now / 1000) * ANTS_SPEED) % (ANTS_DASH * 2);
        ctx.strokeStyle = "#ffffff";
        ctx.stroke();

        // Resize handles, while selecting and not mid-drag.
        if (box && state.locked && !state.drag) {
            ctx.setLineDash([]);
            ctx.fillStyle = "#ffffff";
            ctx.strokeStyle = "#000000";
            ctx.lineWidth = 1;
            const hs = HANDLE_SIZE;
            for (const [hx, hy] of [
                [box.x, box.y], [box.x + box.w / 2, box.y], [box.x + box.w, box.y],
                [box.x, box.y + box.h / 2], [box.x + box.w, box.y + box.h / 2],
                [box.x, box.y + box.h], [box.x + box.w / 2, box.y + box.h], [box.x + box.w, box.y + box.h],
            ]) {
                ctx.fillRect(hx - hs / 2, hy - hs / 2, hs, hs);
                ctx.strokeRect(hx - hs / 2, hy - hs / 2, hs, hs);
            }
        }
        if (isLasso) ctx.restore();
    }

    // At pixel zoom, tint the same source pixels the average reads. The outline still traces the gesture.
    function drawLassoPixels(ctx, lasso, o, s, layout) {
        const bounds = App.lasso.pixelBounds(lasso);
        bounds.left = Math.max(bounds.left, Math.floor(-o.x / s));
        bounds.right = Math.min(bounds.right, Math.ceil((layout.width - o.x) / s));
        bounds.top = Math.max(bounds.top, Math.floor(-o.y / s));
        bounds.bottom = Math.min(bounds.bottom, Math.ceil((layout.height - o.y) / s));
        ctx.beginPath();
        App.lasso.forEachSpan(lasso, bounds, (y, start, end) => {
            ctx.rect(o.x + start * s, o.y + y * s, (end - start) * s, s);
        });
        ctx.fill();
    }

    function traceLasso(ctx, o, s) {
        const { lasso } = state;
        ctx.moveTo(o.x + lasso[0].x * s, o.y + lasso[0].y * s);
        for (let i = 1; i < lasso.length; i++) ctx.lineTo(o.x + lasso[i].x * s, o.y + lasso[i].y * s);
    }

    App.renderer = Object.freeze({ drawImageLayer, drawSelectionLayer, hasSelection });
})(window.ColorPicker);
