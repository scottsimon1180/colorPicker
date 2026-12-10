/*
 * iOS Color Picker: selection/averaging.js
 *
 * The exact average color of the rect or lasso, using all included source pixels. During a drag,
 * the frame loop requests the result for small selections. Larger selections wait for release.
 * RGB channels use alpha weights and are rounded once, after summing the selection.
 *
 * Exposes App.averaging: updateSelectionColor.
 */
(function (App) {
    "use strict";

    const { LIVE_AVERAGE_PIXELS, MODE_RECT, MODE_LASSO } = App.config;
    const { state } = App;

    function newSum() {
        return { r: 0, g: 0, b: 0, weight: 0 };
    }

    // Adds the pixels in [start, end) of source row y, crossing tile boundaries as needed.
    function sumRow(sum, y, start, end) {
        const { image } = state;
        let r = 0, g = 0, b = 0, weight = 0;

        for (let x = start; x < end;) {
            const { left, top, width, data } = App.photo.blockAt(x, y);
            const count = Math.min(end, left + width) - x;
            let i = ((y - top) * width + x - left) * 4;
            const limit = i + count * 4;
            if (image.hasAlpha) {
                for (; i < limit; i += 4) {
                    const a = data[i + 3];
                    r += data[i] * a; g += data[i + 1] * a; b += data[i + 2] * a; weight += a;
                }
            } else {
                for (; i < limit; i += 4) {
                    r += data[i]; g += data[i + 1]; b += data[i + 2]; weight++;
                }
            }
            x += count;
        }
        sum.r += r; sum.g += g; sum.b += b; sum.weight += weight;
    }

    // Transparent pixels are weighted by their alpha so they don't drag the average toward black.
    function sumToColor(sum) {
        if (!sum.weight) return null;  // empty or entirely transparent
        return [Math.round(sum.r / sum.weight), Math.round(sum.g / sum.weight), Math.round(sum.b / sum.weight)];
    }

    function averageRect(finished) {
        const { minX, maxX, minY, maxY } = App.marquee.normalizedMarquee();
        if (!finished && (maxX - minX + 1) * (maxY - minY + 1) > LIVE_AVERAGE_PIXELS) return null;

        const sum = newSum();
        for (let y = minY; y <= maxY; y++) {
            sumRow(sum, y, minX, maxX + 1);
        }
        return sumToColor(sum);
    }

    function averageLasso(finished) {
        const { lasso } = state;
        const bounds = App.lasso.pixelBounds(lasso);
        if (!finished && (bounds.right - bounds.left) * (bounds.bottom - bounds.top) > LIVE_AVERAGE_PIXELS) return null;

        const sum = newSum();
        App.lasso.forEachSpan(lasso, bounds, (y, start, end) => sumRow(sum, y, start, end));
        return sumToColor(sum);
    }

    function updateSelectionColor(finished) {
        let color = null;
        if (state.mode === MODE_RECT && state.marquee) color = averageRect(finished);
        else if (state.mode === MODE_LASSO && state.lasso.length >= 3) color = averageLasso(finished);

        if (color) App.resultCard.showColor(color[0], color[1], color[2]);
        else App.resultCard.clearDisplay();
    }

    App.averaging = Object.freeze({ updateSelectionColor });
})(window.ColorPicker);
