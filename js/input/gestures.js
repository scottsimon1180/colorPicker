/*
 * iOS Color Picker: input/gestures.js
 *
 * Every touch, pen and mouse gesture on the photo, through Pointer Events on the canvas container
 * with pointer capture. On touch layouts the lock button picks what they do:
 *   Locked (selecting)  one pointer drags the crosshair, rect or lasso (state.drag); extra fingers
 *                       are ignored.
 *   Unlocked (viewing)  one finger pans, two pinch-zoom, the wheel zooms. state.viewPointers plus
 *                       state.viewBaseline give incremental movement; the baseline is reset whenever
 *                       the finger count changes, so a pinch turns into a pan smoothly.
 * Desktop uses the primary button to select, the wheel to zoom, and a middle-button drag to pan.
 *
 * Exposes App.gestures: init, cancelGestures, stepWheelZoom, updateDesktopCursor.
 */
(function (App) {
    "use strict";

    const {
        DESKTOP, WHEEL_ZOOM_SPEED, DESKTOP_WHEEL_ZOOM_SPEED, DESKTOP_PINCH_ZOOM_SPEED, DESKTOP_WHEEL_ZOOM_MS,
        MODE_PIXEL, MODE_RECT, MODE_LASSO,
    } = App.config;
    const { clamp, reducedMotion } = App.utils;
    const { container, crosshair, selectionPointer, zoomOutBtn } = App.dom;
    const { state } = App;
    let wheelZoom = null;
    let mousePosition = null;
    let shownCursor = "";

    const marqueeCursors = {
        move: "move",
        n: "ns-resize", s: "ns-resize", e: "ew-resize", w: "ew-resize",
        nw: "nwse-resize", se: "nwse-resize", ne: "nesw-resize", sw: "nesw-resize",
    };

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

    function onDesktopWheel(e) {
        if (!state.image) return;
        e.preventDefault();
        if (state.drag) return;

        // Read deltaMode first: some browsers choose units for compatibility on first access.
        const mode = e.deltaMode;
        const unit = mode === 1 ? 16 : mode === 2 ? state.layout.height : 1;
        const delta = e.deltaY * unit;
        if (!delta) return;

        state.zoomAnim = null;
        App.viewport.measureOrigin();
        const { x, y } = pointerPos(e);
        // A touchpad pinch arrives as ctrl+wheel in small steps; a ctrl+mouse-wheel notch is 100 px or more.
        const speed = e.ctrlKey && mode === 0 && Math.abs(delta) < 50 ? DESKTOP_PINCH_ZOOM_SPEED : DESKTOP_WHEEL_ZOOM_SPEED;
        const target = clamp((wheelZoom?.target ?? state.zoom) * Math.exp(-delta * speed), 1, state.maxZoom);
        if (target === state.zoom) {
            wheelZoom = null;
            return;
        }
        if (reducedMotion.matches) {
            wheelZoom = null;
            App.viewport.zoomAbout(x, y, target);
        } else {
            wheelZoom = { x, y, target, last: wheelZoom?.last ?? null };
            App.frameLoop.requestFrame();
        }
    }

    function stepWheelZoom(now) {
        if (!wheelZoom) return false;
        const { x, y, target, last } = wheelZoom;
        const remaining = Math.log(target / state.zoom);
        if (reducedMotion.matches || Math.abs(remaining) <= 0.001) {
            App.viewport.zoomAbout(x, y, target);
            wheelZoom = null;
            return false;
        }

        // Ease in log space so the visible zoom rate stays consistent at every scale. The first frame
        // moves by one display frame's worth, so a zoom starts on the frame after the wheel event.
        const elapsed = last === null ? 1000 / 60 : clamp(now - last, 0, 100);
        const fraction = 1 - Math.exp(-elapsed / DESKTOP_WHEEL_ZOOM_MS);
        wheelZoom.last = now;
        App.viewport.zoomAbout(x, y, state.zoom * Math.exp(remaining * fraction));
        return true;
    }

    /* ===================== Selection gestures (locked) ===================== */

    function startDrag(e, p) {
        const { toImage } = App.viewport;
        if (state.mode === MODE_PIXEL) {
            state.drag = { id: e.pointerId, kind: "reticle", last: p };
            if (DESKTOP) App.reticle.pickDesktopPixel(p);
        } else if (state.mode === MODE_RECT) {
            const u = toImage(p);
            const action = App.marquee.marqueeHit(u, DESKTOP && e.pointerType === "mouse");
            const startPixel = App.marquee.toPixel(u);
            state.drag = {
                id: e.pointerId,
                kind: "rect",
                action,
                startPixel,
                startBox: action === "new" ? null : App.marquee.normalizedMarquee(),
            };
            if (action === "new") App.marquee.updateMarquee(startPixel);
            App.frameLoop.requestLiveAverage();
        } else {
            const u = toImage(p);
            if (App.lasso.pointInLasso(u)) {
                state.drag = { id: e.pointerId, kind: "lasso-move", start: u, startPoints: state.lasso, bounds: App.lasso.lassoBounds(state.lasso) };
            } else {
                state.lasso = [u];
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
                if (DESKTOP) {
                    App.reticle.pickDesktopPixel(p);
                    return;
                }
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
                App.marquee.updateMarquee(App.marquee.toPixel(App.viewport.toImage(p)));
                break;

            case "lasso-draw": {
                const events = typeof e.getCoalescedEvents === "function" ? e.getCoalescedEvents() : [];
                for (const ce of events) App.lasso.addLassoPoint(ce.clientX, ce.clientY);
                App.lasso.addLassoPoint(e.clientX, e.clientY);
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
            if (state.marquee) {
                const n = App.marquee.normalizedMarquee();
                state.marquee = { x1: n.minX, y1: n.minY, x2: n.maxX, y2: n.maxY };
            }
            App.averaging.updateSelectionColor(true);
        } else if (kind === "lasso-draw" || kind === "lasso-move") {
            if (kind === "lasso-draw") state.lasso = App.lasso.clipToImage(state.lasso);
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
        wheelZoom = null;
        if (state.drag) finishDrag();
        state.viewPointers.clear();
        state.viewBaseline = null;
        if (DESKTOP) {
            container.classList.remove("is-panning");
            App.frameLoop.invalidate("cursor");
        }
    }

    function pointerPos(e) {
        return { x: e.clientX - state.layout.left, y: e.clientY - state.layout.top };
    }

    function desktopCursor(point) {
        if (!point || !state.image || state.viewPointers.size) return "";
        const { drag, layout, mode } = state;
        // Pointer capture keeps the drag cursor active even outside the canvas.
        if (drag) {
            if (drag.id !== mousePosition.pointerId) return "";
            if (drag.kind === "reticle") return "none";
            if (drag.kind === "lasso-move") return "move";
            if (marqueeCursors[drag.action]) return marqueeCursors[drag.action];
        }

        const { x, y } = point;
        if (x < 0 || y < 0 || x >= layout.width || y >= layout.height) return "";
        // Controls above the photo retain their own cursor unless a selection has captured the pointer.
        if (!drag && document.elementFromPoint(mousePosition.clientX, mousePosition.clientY) !== container) return "";
        if (!drag && mode === MODE_RECT) {
            const action = App.marquee.marqueeHit(App.viewport.toImage(point), true);
            return marqueeCursors[action] || "plus";
        }
        if (!drag && mode === MODE_LASSO && App.lasso.pointInLasso(App.viewport.toImage(point))) return "move";
        if (mode === MODE_PIXEL && crosshair.classList.contains("visible")) {
            const { left, top, width, height } = crosshair.getBoundingClientRect();
            const dx = mousePosition.clientX - left - width / 2;
            const dy = mousePosition.clientY - top - height / 2;
            if (Math.hypot(dx, dy) <= width / 2) return "none";
        }
        return "plus";
    }

    function updateDesktopCursor() {
        const point = mousePosition ? pointerPos(mousePosition) : null;
        const cursorKind = desktopCursor(point);
        const showPlus = cursorKind === "plus";
        selectionPointer.classList.toggle("visible", showPlus);
        if (showPlus) App.reticle.drawPlus(selectionPointer, point);

        const cursor = showPlus ? "none" : cursorKind;
        if (cursor === shownCursor) return;
        shownCursor = cursor;
        if (cursor) container.style.setProperty("--photo-cursor", cursor);
        else container.style.removeProperty("--photo-cursor");
    }

    function trackDesktopMouse(e) {
        if (e.pointerType !== "mouse") return;
        mousePosition = e.type === "pointerleave" || e.type === "pointercancel"
            ? null
            : { clientX: e.clientX, clientY: e.clientY, pointerId: e.pointerId };
        // Zoom about wherever the mouse is now, so moving it while a wheel zoom settles steers the zoom.
        if (wheelZoom && mousePosition) Object.assign(wheelZoom, pointerPos(e));
        // Sample the photo once per display frame even when mouse events arrive faster.
        App.frameLoop.invalidate("cursor");
    }

    function onPointerDown(e) {
        if (!state.image) return;
        const middle = DESKTOP && e.pointerType === "mouse" && e.button === 1;
        if (DESKTOP && (!e.isPrimary || state.drag || state.viewPointers.size)) return;
        if ((DESKTOP || e.pointerType === "mouse") && e.button !== 0 && !middle) return;

        state.zoomAnim = null;
        wheelZoom = null;
        App.viewport.measureOrigin();
        try { container.setPointerCapture(e.pointerId); } catch (err) { /* synthetic or already gone */ }
        const p = pointerPos(e);

        if (middle || !state.locked) {
            state.viewPointers.set(e.pointerId, p);
            state.viewBaseline = pointerSpread();
            if (middle) container.classList.add("is-panning");
        } else if (!state.drag) {
            startDrag(e, p);  // extra fingers are ignored while selecting
        }
    }

    function onPointerMove(e) {
        if (state.drag && e.pointerId === state.drag.id) {
            moveDrag(e, pointerPos(e));
            if (DESKTOP && e.type === "pointermove" && e.pointerType === "mouse" && !(e.buttons & 1)) {
                finishDrag();
            }
        } else if (state.viewPointers.has(e.pointerId)) {
            if (DESKTOP && e.type === "pointermove" && !(e.buttons & 4)) {
                endViewPointer(e);
                return;
            }
            state.viewPointers.set(e.pointerId, pointerPos(e));
            moveView();
        }
    }

    function endPointer(e) {
        // The last position can arrive only on release. Cancellation coordinates are unreliable.
        if (e.type === "pointerup") onPointerMove(e);
        if (state.drag && e.pointerId === state.drag.id) finishDrag();
        endViewPointer(e);
    }

    function endViewPointer(e) {
        if (!state.viewPointers.delete(e.pointerId)) return;
        state.viewBaseline = pointerSpread();  // pinch → pan carries on smoothly
        if (DESKTOP) {
            container.classList.remove("is-panning");
            App.frameLoop.invalidate("cursor");
        }
    }

    function init() {
        container.addEventListener("wheel", DESKTOP ? onDesktopWheel : onWheel, { passive: false });
        container.addEventListener("pointerdown", onPointerDown);
        container.addEventListener("pointermove", onPointerMove);
        container.addEventListener("pointerup", endPointer);
        container.addEventListener("pointercancel", endPointer);
        container.addEventListener("lostpointercapture", endPointer);

        if (DESKTOP) {
            for (const type of ["pointerenter", "pointermove", "pointerdown", "pointerup", "pointerleave", "pointercancel"]) {
                container.addEventListener(type, trackDesktopMouse);
            }
            // Block browser autoscroll or middle-button paste while dragging the photo.
            container.addEventListener("mousedown", (e) => {
                if (e.button === 1) e.preventDefault();
            });
            window.addEventListener("blur", () => {
                cancelGestures();
                mousePosition = null;
                updateDesktopCursor();
            });
        } else {
            // Stop iOS from turning touches on the photo into text selection, callouts or page zoom.
            container.addEventListener("touchstart", (e) => {
                if (state.image && !zoomOutBtn.contains(e.target)) e.preventDefault();
            }, { passive: false });
        }
    }

    App.gestures = Object.freeze({ init, cancelGestures, stepWheelZoom, updateDesktopCursor });
})(window.ColorPicker);
