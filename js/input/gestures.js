/*
 * iOS Color Picker: input/gestures.js
 *
 * Every touch, pen and mouse gesture on the photo, through Pointer Events on the canvas container
 * with pointer capture. The lock button picks what they do:
 *   Locked (selecting)  one pointer drags the crosshair, rect or lasso (state.drag); extra fingers
 *                       are ignored.
 *   Unlocked (viewing)  one finger pans, two pinch-zoom, the wheel zooms. state.viewPointers plus
 *                       state.viewBaseline give incremental movement; the baseline is reset whenever
 *                       the finger count changes, so a pinch turns into a pan smoothly.
 *
 * Exposes App.gestures: init, cancelGestures.
 */
(function (App) {
    "use strict";

    const { WHEEL_ZOOM_SPEED, MODE_PIXEL, MODE_RECT } = App.config;
    const { clamp } = App.utils;
    const { container, zoomOutBtn } = App.dom;
    const { state } = App;

    /* ===================== View gestures (unlocked) ===================== */

    function pointerSpread() {
        const pts = [...state.viewPointers.values()];
        if (pts.length >= 2) {
            const [a, b] = pts;
            return { count: 2, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, dist: Math.hypot(a.x - b.x, a.y - b.y) };
        }
        return pts.length ? { count: 1, x: pts[0].x, y: pts[0].y, dist: 0 } : null;
    }

    function moveView() {
        const prev = state.viewBaseline;
        const cur = pointerSpread();
        state.viewBaseline = cur;
        if (!prev || !cur || prev.count !== cur.count) return;

        if (cur.count === 2) {
            const factor = prev.dist > 0 ? cur.dist / prev.dist : 1;
            App.viewport.zoomAbout(prev.x, prev.y, state.zoom * factor, cur.x, cur.y);
        } else {
            state.panX += cur.x - prev.x;
            state.panY += cur.y - prev.y;
            App.viewport.clampPan();
            App.frameLoop.markViewChanged();
        }
    }

    function onWheel(e) {
        if (!state.image || state.locked) return;
        e.preventDefault();
        state.zoomAnim = null;
        let delta = e.deltaY;
        if (e.deltaMode === 1) delta *= 16;
        else if (e.deltaMode === 2) delta *= state.layout.height;
        App.viewport.zoomAbout(e.clientX - state.layout.left, e.clientY - state.layout.top, state.zoom * Math.exp(-delta * WHEEL_ZOOM_SPEED));
    }

    /* ===================== Selection gestures (locked) ===================== */

    function startDrag(e, p) {
        const { toImage } = App.viewport;
        if (state.mode === MODE_PIXEL) {
            state.drag = { id: e.pointerId, kind: "reticle", last: p };
        } else if (state.mode === MODE_RECT) {
            const u = toImage(p);
            const action = App.marquee.marqueeHit(u);
            if (action === "new") {
                const x = clamp(Math.floor(u.x), 0, state.image.width - 1);
                const y = clamp(Math.floor(u.y), 0, state.image.height - 1);
                state.marquee = { x1: x, y1: y, x2: x, y2: y };
            }
            state.drag = {
                id: e.pointerId,
                kind: "rect",
                action,
                startPixel: { x: Math.floor(u.x), y: Math.floor(u.y) },
                startBox: App.marquee.normalizedMarquee(),
            };
            App.frameLoop.requestLiveAverage();
        } else {
            const u = toImage(p);
            if (App.lasso.pointInLasso(u)) {
                state.drag = { id: e.pointerId, kind: "lasso-move", start: u, startPoints: state.lasso, bounds: App.lasso.lassoBounds(state.lasso) };
            } else {
                state.lasso = [App.lasso.clampToImage(u)];
                App.resultCard.clearDisplay();
                state.drag = { id: e.pointerId, kind: "lasso-draw" };
            }
        }
        App.frameLoop.invalidate("selection");
    }

    function moveDrag(e, p) {
        const { drag, reticle } = state;
        switch (drag.kind) {
            case "reticle": {
                const dx = p.x - drag.last.x;
                const dy = p.y - drag.last.y;
                if (!dx && !dy) return;
                App.viewport.clearResizeAnchor();
                reticle.x += dx;
                reticle.y += dy;
                drag.last = p;
                App.reticle.clampReticle();
                App.frameLoop.invalidate("reticle");
                return;
            }

            case "rect":
                App.marquee.updateMarquee(App.viewport.toImage(p));
                break;

            case "lasso-draw": {
                const events = typeof e.getCoalescedEvents === "function" ? e.getCoalescedEvents() : [];
                if (events.length) for (const ce of events) App.lasso.addLassoPoint(ce.clientX, ce.clientY);
                else App.lasso.addLassoPoint(e.clientX, e.clientY);
                break;
            }

            case "lasso-move": {
                const u = App.viewport.toImage(p);
                const b = drag.bounds;
                const dx = clamp(u.x - drag.start.x, -b.minX, state.image.width - b.maxX);
                const dy = clamp(u.y - drag.start.y, -b.minY, state.image.height - b.maxY);
                state.lasso = drag.startPoints.map((q) => ({ x: q.x + dx, y: q.y + dy }));
                break;
            }
        }
        App.frameLoop.requestLiveAverage();
        App.frameLoop.invalidate("selection");
    }

    function finishDrag() {
        const kind = state.drag.kind;
        state.drag = null;
        App.frameLoop.cancelLiveAverage();

        if (kind === "rect") {
            const n = App.marquee.normalizedMarquee();
            state.marquee = { x1: n.minX, y1: n.minY, x2: n.maxX, y2: n.maxY };
            App.averaging.updateSelectionColor(true);
        } else if (kind === "lasso-draw" || kind === "lasso-move") {
            if (state.lasso.length < 3) {
                state.lasso = [];  // a tap, not a shape: deselect
                App.resultCard.clearDisplay();
            } else {
                App.averaging.updateSelectionColor(true);
            }
        }
        App.frameLoop.invalidate("selection");
    }

    /* ===================== Pointer routing ===================== */

    // Ends whatever gesture is in progress: a selection drag finishes where it is, a pan or pinch stops.
    function cancelGestures() {
        state.zoomAnim = null;
        if (state.drag) finishDrag();
        state.viewPointers.clear();
        state.viewBaseline = null;
    }

    function pointerPos(e) {
        return { x: e.clientX - state.layout.left, y: e.clientY - state.layout.top };
    }

    function onPointerDown(e) {
        if (!state.image) return;
        if (e.pointerType === "mouse" && e.button !== 0) return;

        state.zoomAnim = null;
        App.viewport.measureOrigin();
        try { container.setPointerCapture(e.pointerId); } catch (err) { /* synthetic or already gone */ }
        const p = pointerPos(e);

        if (state.locked) {
            if (!state.drag) startDrag(e, p);  // extra fingers are ignored while selecting
        } else {
            state.viewPointers.set(e.pointerId, p);
            state.viewBaseline = pointerSpread();
        }
    }

    function onPointerMove(e) {
        if (state.drag && e.pointerId === state.drag.id) {
            moveDrag(e, pointerPos(e));
        } else if (state.viewPointers.has(e.pointerId)) {
            state.viewPointers.set(e.pointerId, pointerPos(e));
            moveView();
        }
    }

    function endPointer(e) {
        // The last position can arrive only on release. Cancellation coordinates are unreliable.
        if (e.type === "pointerup") onPointerMove(e);
        if (state.drag && e.pointerId === state.drag.id) finishDrag();
        if (state.viewPointers.delete(e.pointerId)) state.viewBaseline = pointerSpread();  // pinch → pan carries on smoothly
    }

    function init() {
        container.addEventListener("wheel", onWheel, { passive: false });
        container.addEventListener("pointerdown", onPointerDown);
        container.addEventListener("pointermove", onPointerMove);
        container.addEventListener("pointerup", endPointer);
        container.addEventListener("pointercancel", endPointer);
        container.addEventListener("lostpointercapture", endPointer);

        // Stop iOS from turning touches on the photo into text selection, callouts or page zoom.
        container.addEventListener("touchstart", (e) => {
            if (state.image && !zoomOutBtn.contains(e.target)) e.preventDefault();
        }, { passive: false });
    }

    App.gestures = Object.freeze({ init, cancelGestures });
})(window.ColorPicker);
