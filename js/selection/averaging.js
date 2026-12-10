/*
 * iOS Color Picker: selection/averaging.js
 *
 * The average color of the rect or lasso. While dragging, the frame loop calls
 * updateSelectionColor(false), which samples big areas on a grid capped at LIVE_SAMPLE_BUDGET
 * pixels; on release, input/gestures.js calls updateSelectionColor(true) for the exact average.
 * When the photo has any non-opaque pixel (image.hasAlpha), averages are alpha-weighted.
 *
 * Exposes App.averaging: updateSelectionColor.
 */
(function (App) {
    "use strict";

    const { LIVE_SAMPLE_BUDGET, MODE_RECT, MODE_LASSO } = App.config;
    const { state } = App;

    function newSum() {
        return { r: 0, g: 0, b: 0, weight: 0 };
    }

    // Adds pixels x0..x1 (inclusive, every `step`) of row y.
    function sumRow(sum, y, x0, x1, step) {
        const { image } = state;
        const d = image.data;
        const inc = step * 4;
        let i = (y * image.width + x0) * 4;
        const end = (y * image.width + x1) * 4;
        let r = 0, g = 0, b = 0, weight = 0;

        if (image.hasAlpha) {
            for (; i <= end; i += inc) {
                const a = d[i + 3];
                r += d[i] * a; g += d[i + 1] * a; b += d[i + 2] * a; weight += a;
            }
        } else {
            for (; i <= end; i += inc) {
                r += d[i]; g += d[i + 1]; b += d[i + 2]; weight++;
            }
        }
        sum.r += r; sum.g += g; sum.b += b; sum.weight += weight;
    }

    // Transparent pixels are weighted by their alpha so they don't drag the average toward black.
    function sumToColor(sum) {
        if (!sum.weight) return null;  // empty or entirely transparent
        return [Math.round(sum.r / sum.weight), Math.round(sum.g / sum.weight), Math.round(sum.b / sum.weight)];
    }

    // While dragging, big areas are sampled on a grid so every frame stays fast.
    function sampleStep(area, exact) {
        return exact ? 1 : Math.max(1, Math.ceil(Math.sqrt(area / LIVE_SAMPLE_BUDGET)));
    }

    const alignUp = (v, step) => (step > 1 ? Math.ceil(v / step) * step : v);

    function averageRect(exact) {
        const n = App.marquee.normalizedMarquee();
        const step = sampleStep((n.maxX - n.minX + 1) * (n.maxY - n.minY + 1), exact);
        const sum = newSum();
        const x0 = Math.min(alignUp(n.minX, step), n.maxX);
        for (let y = Math.min(alignUp(n.minY, step), n.maxY); y <= n.maxY; y += step) {
            sumRow(sum, y, x0, n.maxX, step);
        }
        return sumToColor(sum);
    }

    // Scanline fill of the lasso polygon (non-zero winding); a pixel counts when its centre is inside.
    function averageLasso(exact) {
        const { lasso } = state;
        const W = state.image.width;
        const H = state.image.height;
        const bounds = App.lasso.lassoBounds(lasso);
        const rowStart = Math.max(0, Math.ceil(bounds.minY - 0.5));
        const rowEnd = Math.min(H - 1, Math.ceil(bounds.maxY - 0.5) - 1);
        if (rowEnd < rowStart) return null;

        const step = sampleStep((bounds.maxX - bounds.minX) * (bounds.maxY - bounds.minY), exact);

        const edges = [];
        for (let i = 0, n = lasso.length; i < n; i++) {
            const a = lasso[i];
            const b = lasso[(i + 1) % n];
            if (a.y === b.y) continue;
            const down = b.y > a.y;
            const top = down ? a : b;
            const bottom = down ? b : a;
            edges.push({ top, bottom, dir: down ? 1 : -1 });
        }
        edges.sort((e1, e2) => e1.top.y - e2.top.y);

        const sum = newSum();
        const active = [];
        const xs = [];
        const dirs = [];
        let next = 0;

        for (let y = alignUp(rowStart, step); y <= rowEnd; y += step) {
            const yc = y + 0.5;
            while (next < edges.length && edges[next].top.y <= yc) active.push(edges[next++]);

            let count = 0;
            for (let k = 0; k < active.length; k++) {
                const e = active[k];
                if (e.bottom.y <= yc) continue;  // finished
                active[count] = e;
                // Insertion-sort the crossing into place.
                const x = App.lasso.crossingX(e.top, e.bottom, yc);
                let j = count;
                while (j > 0 && xs[j - 1] > x) { xs[j] = xs[j - 1]; dirs[j] = dirs[j - 1]; j--; }
                xs[j] = x;
                dirs[j] = e.dir;
                count++;
            }
            active.length = count;

            let winding = 0;
            let spanStart = 0;
            for (let k = 0; k < count; k++) {
                const before = winding;
                winding += dirs[k];
                if (before === 0 && winding !== 0) {
                    spanStart = xs[k];
                } else if (before !== 0 && winding === 0) {
                    const c0 = alignUp(Math.max(0, Math.ceil(spanStart - 0.5)), step);
                    const c1 = Math.min(W - 1, Math.ceil(xs[k] - 0.5) - 1);
                    if (c0 <= c1) sumRow(sum, y, c0, c1, step);
                }
            }
        }
        return sumToColor(sum);
    }

    // Recomputes the rect / lasso average. Live (dragging) results may be sampled; exact ones are not.
    function updateSelectionColor(exact) {
        let color = null;
        if (state.mode === MODE_RECT && state.marquee) color = averageRect(exact);
        else if (state.mode === MODE_LASSO && state.lasso.length >= 3) color = averageLasso(exact);

        if (color) App.resultCard.showColor(color[0], color[1], color[2]);
        else App.resultCard.clearDisplay();
    }

    App.averaging = Object.freeze({ updateSelectionColor });
})(window.ColorPicker);
