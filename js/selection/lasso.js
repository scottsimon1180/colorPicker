/*
 * iOS Color Picker: selection/lasso.js
 *
 * Lasso mode's shape. state.lasso holds image-coord points clamped to [0, W] × [0, H], recorded
 * every LASSO_POINT_SPACING CSS px. Its fill (view/renderer.js), hit test (pointInLasso) and
 * average (selection/averaging.js) all use the non-zero winding rule: keep them consistent.
 *
 * Exposes App.lasso: clampToImage, lassoBounds, crossingX, pointInLasso, addLassoPoint.
 */
(function (App) {
    "use strict";

    const { LASSO_POINT_SPACING } = App.config;
    const { clamp } = App.utils;
    const { state } = App;

    function clampToImage(u) {
        return { x: clamp(u.x, 0, state.image.width), y: clamp(u.y, 0, state.image.height) };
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
        return top.x + (y - top.y) * (bottom.x - top.x) / (bottom.y - top.y);
    }

    // Non-zero winding test: matches how the lasso's tint is filled on screen.
    function pointInLasso(u) {
        const { lasso } = state;
        if (lasso.length < 3) return false;
        let winding = 0;
        for (let i = 0, n = lasso.length; i < n; i++) {
            const a = lasso[i];
            const b = lasso[(i + 1) % n];
            if (a.y <= u.y) {
                if (b.y > u.y && crossingX(a, b, u.y) > u.x) winding++;
            } else if (b.y <= u.y && crossingX(b, a, u.y) > u.x) {
                winding--;
            }
        }
        return winding !== 0;
    }

    // Records the finger at (clientX, clientY) once it is far enough from the last point.
    function addLassoPoint(clientX, clientY) {
        const { lasso, layout } = state;
        const u = clampToImage(App.viewport.toImage({ x: clientX - layout.left, y: clientY - layout.top }));
        const last = lasso[lasso.length - 1];
        if (Math.hypot(u.x - last.x, u.y - last.y) * App.viewport.pixelSize() >= LASSO_POINT_SPACING) lasso.push(u);
    }

    App.lasso = Object.freeze({ clampToImage, lassoBounds, crossingX, pointInLasso, addLassoPoint });
})(window.ColorPicker);
