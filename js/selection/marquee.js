/*
 * iOS Color Picker: selection/marquee.js
 *
 * Rect mode. state.marquee holds inclusive, unordered pixel corners { x1, y1, x2, y2 };
 * normalizedMarquee() gives min and max. A press either starts a new box, moves the box, or grabs
 * an edge or corner to resize it (marqueeHit); updateMarquee() applies the drag in progress.
 *
 * Exposes App.marquee: normalizedMarquee, marqueeHit, updateMarquee.
 */
(function (App) {
    "use strict";

    const { HANDLE_HIT_RADIUS } = App.config;
    const { clamp } = App.utils;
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
    function marqueeHit(u) {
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

        // On a box too small to have separate edge zones, a press inside it moves it.
        let v = "";
        if (!insideY || bottom - top > 2 * t) {
            const dTop = Math.abs(u.y - top);
            const dBottom = Math.abs(u.y - bottom);
            if (Math.min(dTop, dBottom) <= t) v = dTop <= dBottom ? "n" : "s";
        }
        let h = "";
        if (!insideX || right - left > 2 * t) {
            const dLeft = Math.abs(u.x - left);
            const dRight = Math.abs(u.x - right);
            if (Math.min(dLeft, dRight) <= t) h = dLeft <= dRight ? "w" : "e";
        }

        if (v || h) return v + h;
        return insideX && insideY ? "move" : "new";
    }

    // Applies the rect drag in progress (state.drag) with the finger at image point u.
    function updateMarquee(u) {
        const W = state.image.width;
        const H = state.image.height;
        const px = Math.floor(u.x);
        const py = Math.floor(u.y);
        const cx = (v) => clamp(v, 0, W - 1);
        const cy = (v) => clamp(v, 0, H - 1);
        const { drag } = state;
        const action = drag.action;

        if (action === "new") {
            state.marquee.x2 = cx(px);
            state.marquee.y2 = cy(py);
            return;
        }

        const b = drag.startBox;
        const dx = px - drag.startPixel.x;
        const dy = py - drag.startPixel.y;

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

    App.marquee = Object.freeze({ normalizedMarquee, marqueeHit, updateMarquee });
})(window.ColorPicker);
