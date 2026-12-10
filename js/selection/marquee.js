/*
 * iOS Color Picker: selection/marquee.js
 *
 * Rect mode. state.marquee holds inclusive, unordered pixel corners { x1, y1, x2, y2 };
 * normalizedMarquee() gives min and max. A press either starts a new box, moves the box, or grabs
 * an edge or corner to resize it (marqueeHit); updateMarquee() applies the drag in progress.
 *
 * Exposes App.marquee: normalizedMarquee, marqueeHit, toPixel, updateMarquee.
 */
(function (App) {
    "use strict";

    const { HANDLE_HIT_RADIUS } = App.config;
    const { clamp, snapPixelBoundary } = App.utils;
    const { state } = App;

    function normalizedMarquee() {
        const { marquee } = state;
        return {
            minX: Math.min(marquee.x1, marquee.x2),
            maxX: Math.max(marquee.x1, marquee.x2),
            minY: Math.min(marquee.y1, marquee.y2),
            maxY: Math.max(marquee.y1, marquee.y2),
        };
    }

    // What a press at image point u grabs: "move", "new", or an edge / corner ("n", "se", …).
    function marqueeHit(u, precise = false) {
        if (!state.marquee) return "new";
        const n = normalizedMarquee();
        const left = n.minX;
        const right = n.maxX + 1;
        const top = n.minY;
        const bottom = n.maxY + 1;
        const t = HANDLE_HIT_RADIUS / App.viewport.pixelSize();

        if (u.x < left - t || u.x > right + t || u.y < top - t || u.y > bottom + t) return "new";

        const insideX = u.x >= left && u.x <= right;
        const insideY = u.y >= top && u.y <= bottom;

        // Keep the centre of small boxes available for moving. The mouse can also grab their edges.
        const tx = precise && insideX ? Math.min(t, (right - left) / 3) : t;
        const ty = precise && insideY ? Math.min(t, (bottom - top) / 3) : t;
        let v = "";
        if (precise || !insideY || bottom - top > 2 * t) {
            const dTop = Math.abs(u.y - top);
            const dBottom = Math.abs(u.y - bottom);
            if (Math.min(dTop, dBottom) <= ty) v = dTop <= dBottom ? "n" : "s";
        }
        let h = "";
        if (precise || !insideX || right - left > 2 * t) {
            const dLeft = Math.abs(u.x - left);
            const dRight = Math.abs(u.x - right);
            if (Math.min(dLeft, dRight) <= tx) h = dLeft <= dRight ? "w" : "e";
        }

        if (v || h) return v + h;
        return insideX && insideY ? "move" : "new";
    }

    function toPixel(u) {
        return { x: Math.floor(snapPixelBoundary(u.x)), y: Math.floor(snapPixelBoundary(u.y)) };
    }

    // Applies the rect drag in progress with the finger at an integer image pixel.
    function updateMarquee({ x: px, y: py }) {
        const W = state.image.width;
        const H = state.image.height;
        const { action, startPixel, startBox: b } = state.drag;
        if (action === "new") {
            const x1 = Math.max(0, Math.min(startPixel.x, px));
            const x2 = Math.min(W - 1, Math.max(startPixel.x, px));
            const y1 = Math.max(0, Math.min(startPixel.y, py));
            const y2 = Math.min(H - 1, Math.max(startPixel.y, py));
            state.marquee = x1 <= x2 && y1 <= y2 ? { x1, y1, x2, y2 } : null;
            return;
        }

        const cx = (v) => clamp(v, 0, W - 1);
        const cy = (v) => clamp(v, 0, H - 1);
        const dx = px - startPixel.x;
        const dy = py - startPixel.y;

        if (action === "move") {
            const w = b.maxX - b.minX;
            const h = b.maxY - b.minY;
            const x = clamp(b.minX + dx, 0, W - 1 - w);
            const y = clamp(b.minY + dy, 0, H - 1 - h);
            state.marquee = { x1: x, y1: y, x2: x + w, y2: y + h };
            return;
        }

        const marquee = { x1: b.minX, y1: b.minY, x2: b.maxX, y2: b.maxY };
        if (action.includes("n")) marquee.y1 = cy(b.minY + dy);
        if (action.includes("s")) marquee.y2 = cy(b.maxY + dy);
        if (action.includes("w")) marquee.x1 = cx(b.minX + dx);
        if (action.includes("e")) marquee.x2 = cx(b.maxX + dx);
        state.marquee = marquee;
    }

    App.marquee = Object.freeze({ normalizedMarquee, marqueeHit, toPixel, updateMarquee });
})(window.ColorPicker);
