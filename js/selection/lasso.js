/*
 * iOS Color Picker: selection/lasso.js
 *
 * Lasso mode's shape. The path follows the recorded pointer positions in image coordinates.
 * The finished polygon is clipped to the photo. Hit tests and source-pixel spans use the
 * non-zero winding rule, with half-open edges for points exactly on the boundary.
 *
 * Exposes App.lasso: clipToImage, lassoBounds, pixelBounds, forEachSpan, pointInLasso, addLassoPoint.
 */
(function (App) {
    "use strict";

    const { clamp, snapPixelBoundary } = App.utils;
    const { state } = App;

    // Clip the polygon's segments at each photo edge, keeping their actual intersections.
    function clipToImage(points) {
        if (points.length < 3) return [];
        const { width, height } = state.image;
        const bounds = lassoBounds(points);
        if (bounds.minX >= 0 && bounds.maxX <= width && bounds.minY >= 0 && bounds.maxY <= height) return points;

        for (const [axis, edge, direction] of [["x", 0, 1], ["x", width, -1], ["y", 0, 1], ["y", height, -1]]) {
            if (!points.length) break;
            const clipped = [];
            let prev = points[points.length - 1];
            let prevInside = (prev[axis] - edge) * direction >= 0;
            for (const point of points) {
                const inside = (point[axis] - edge) * direction >= 0;
                if (inside !== prevInside && prev[axis] !== edge && point[axis] !== edge) {
                    const t = (edge - prev[axis]) / (point[axis] - prev[axis]);
                    const cross = { x: prev.x + (point.x - prev.x) * t, y: prev.y + (point.y - prev.y) * t };
                    cross[axis] = edge;
                    clipped.push(cross);
                }
                if (inside) clipped.push(point);
                prev = point;
                prevInside = inside;
            }
            points = clipped;
        }
        return points;
    }

    function lassoBounds(points) {
        let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
        for (const p of points) {
            if (p.x < minX) minX = p.x;
            if (p.x > maxX) maxX = p.x;
            if (p.y < minY) minY = p.y;
            if (p.y > maxY) maxY = p.y;
        }
        return { minX, maxX, minY, maxY };
    }

    // Use the same intersection for hit tests and pixel centres. Dividing first can push
    // an exact boundary just past a centre (e.g. 12.5 * (7 / 25) > 3.5).
    function crossingX(top, bottom, y) {
        return top.x + (Math.max(top.y, y) - top.y) * (bottom.x - top.x) / (bottom.y - top.y);
    }

    // The first source pixel with its centre at or after a polygon edge.
    function firstCenterAt(edge) {
        return Math.ceil(snapPixelBoundary(edge - 0.5));
    }

    function pixelBounds(points) {
        const { minX, maxX, minY, maxY } = lassoBounds(points);
        const { width, height } = state.image;
        return {
            left: clamp(firstCenterAt(minX), 0, width),
            right: clamp(firstCenterAt(maxX), 0, width),
            top: clamp(firstCenterAt(minY), 0, height),
            bottom: clamp(firstCenterAt(maxY), 0, height),
        };
    }

    // Emits the half-open intervals of selected source pixels, in row order.
    function forEachSpan(points, bounds, visit) {
        const { left, right, top, bottom } = bounds;
        if (points.length < 3 || left >= right || top >= bottom) return;

        const edges = [];
        for (let i = 0; i < points.length; i++) {
            const a = points[i];
            const b = points[(i + 1) % points.length];
            const down = a.y < b.y;
            const start = down ? a : b;
            const end = down ? b : a;
            const first = Math.max(top, firstCenterAt(start.y));
            const last = Math.min(bottom, firstCenterAt(end.y));
            if (first < last) edges.push({ start, end, first, last, dir: down ? 1 : -1 });
        }
        edges.sort((a, b) => a.first - b.first);

        const active = [];
        const xs = [];
        const dirs = [];
        let next = 0;
        for (let y = top; y < bottom; y++) {
            while (next < edges.length && edges[next].first <= y) active.push(edges[next++]);

            let count = 0;
            for (const edge of active) {
                if (edge.last <= y) continue;
                active[count] = edge;
                const x = firstCenterAt(crossingX(edge.start, edge.end, y + 0.5));
                let j = count++;
                while (j > 0 && xs[j - 1] > x) {
                    xs[j] = xs[j - 1];
                    dirs[j] = dirs[j - 1];
                    j--;
                }
                xs[j] = x;
                dirs[j] = edge.dir;
            }
            active.length = count;

            let winding = 0;
            let start = 0;
            for (let i = 0; i < count; i++) {
                const before = winding;
                winding += dirs[i];
                if (before === 0 && winding !== 0) {
                    start = Math.max(left, xs[i]);
                } else if (before !== 0 && winding === 0) {
                    const end = Math.min(right, xs[i]);
                    if (start < end) visit(y, start, end);
                }
            }
        }
    }

    // Non-zero winding test: matches how the lasso's tint is filled on screen.
    function pointInLasso(u) {
        const { lasso } = state;
        if (lasso.length < 3) return false;
        let winding = 0;
        for (let i = 0, n = lasso.length; i < n; i++) {
            const a = lasso[i];
            const b = lasso[(i + 1) % n];
            const down = a.y < b.y;
            const start = down ? a : b;
            const end = down ? b : a;
            if (snapPixelBoundary(u.y - start.y) >= 0 && snapPixelBoundary(u.y - end.y) < 0 &&
                snapPixelBoundary(crossingX(start, end, u.y) - u.x) > 0) {
                winding += down ? 1 : -1;
            }
        }
        return winding !== 0;
    }

    // Keep every distinct pointer sample, including short edges and the release position.
    function addLassoPoint(clientX, clientY) {
        const { lasso, layout } = state;
        const u = App.viewport.toImage({ x: clientX - layout.left, y: clientY - layout.top });
        const last = lasso[lasso.length - 1];
        if (u.x !== last.x || u.y !== last.y) lasso.push(u);
    }

    App.lasso = Object.freeze({ clipToImage, lassoBounds, pixelBounds, forEachSpan, pointInLasso, addLassoPoint });
})(window.ColorPicker);
