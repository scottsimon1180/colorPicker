/*
 * iOS Color Picker: settings/layout-editor.js
 *
 * The Interface Layout page: the order, top to bottom, of the toolbar, the photo and the color
 * values. It shows a live miniature (.layout-preview) above a reorder list (#layout-list, one
 * .layout-row[data-part] each).
 *
 * Dragging a row lifts it; the rows it passes slide by one row pitch, and the miniature shows the
 * order it would make through its own --order-* variables. Release settles the rows by DOM reorder
 * plus a FLIP animation, then commitLayout() saves, applies and re-measures. pointercancel,
 * closing the sheet or changing page drops the drag without saving. Up/Down arrows move a focused
 * row, and a keyboard-focused row tints its part of the miniature. Moves are announced in
 * #layout-status (aria-live).
 *
 * Exposes App.layoutEditor: init, syncLayoutControls, finishRowDrag.
 */
(function (App) {
    "use strict";

    const { LAYOUT_PARTS, ROW_LIFT_SCALE } = App.config;
    const { clamp, reducedMotion } = App.utils;
    const { layoutList, layoutReset, layoutStatus, layoutScreen, previewParts } = App.dom;

    let rowDrag = null;     // { id, row, rows, index, target, startY, pitch } while a layout row is dragged

    /* ===================== Animation ===================== */

    // Moves `els` from where they are on screen to where `change()` puts them, by animating a
    // transform from the old position back to none (FLIP). Positions are measured at the middle
    // (so a scaled element lines up), and the new one with no transform, so an element still
    // sliding from an earlier move carries on from where it is instead of jumping.
    // `scale` converts screen px into the elements' own px, for the miniature, which is drawn
    // scaled up. `lifted` starts at ROW_LIFT_SCALE and shrinks back as it settles.
    function flip(els, change, { scale = 1, lifted = null } = {}) {
        if (reducedMotion.matches) {
            change();
            return;
        }
        const middle = (el) => {
            const r = el.getBoundingClientRect();
            return (r.top + r.bottom) / 2;
        };
        const before = els.map(middle);
        change();
        for (const el of els) {
            el.style.transition = "none";
            el.style.transform = "";
        }
        const after = els.map(middle);
        els.forEach((el, i) => {
            const dy = (before[i] - after[i]) / scale;
            const grow = el === lifted ? ` scale(${ROW_LIFT_SCALE})` : "";
            el.style.transform = dy || grow ? `translateY(${dy}px)${grow}` : "";
        });
        void els[0].offsetWidth;  // commit the start positions before animating
        for (const el of els) {
            el.style.transition = "";
            el.style.transform = "";
        }
    }

    /* ===================== Miniature ===================== */

    function previewScale() {
        const thumb = layoutScreen.parentElement;
        return thumb.getBoundingClientRect().height / thumb.offsetHeight || 1;
    }

    // Shows `order` in the miniature while a row is dragged; null goes back to the saved layout.
    function showPreviewOrder(order) {
        flip(previewParts, () => {
            if (order) App.settingsStore.setOrderVars(layoutScreen, order);
            else LAYOUT_PARTS.forEach((part) => layoutScreen.style.removeProperty(`--order-${part}`));
        }, { scale: previewScale() });
    }

    function tintPreviewPart(part, on) {
        previewParts[LAYOUT_PARTS.indexOf(part)].classList.toggle("thumb-focus", on);
    }

    /* ===================== Rows ===================== */

    function layoutRows() {
        return Array.from(layoutList.children);
    }

    function rowFor(part) {
        return layoutList.querySelector(`.layout-row[data-part="${part}"]`);
    }

    function rowLabel(row) {
        return row.querySelector(".layout-label").textContent;
    }

    // Puts the rows in `order` (moving only if needed, as a move blurs a focused row).
    function placeRows(order) {
        const current = layoutRows().map((row) => row.dataset.part);
        if (order.every((part, i) => part === current[i])) return;
        const focused = document.activeElement;
        order.forEach((part) => layoutList.appendChild(rowFor(part)));
        if (focused && layoutList.contains(focused)) focused.focus({ preventScroll: true });
    }

    // Brings the list, its labels and Reset Layout in line with the saved order.
    function syncLayoutControls() {
        const order = App.settingsStore.layoutOrder();
        placeRows(order);
        layoutRows().forEach((row, i) => {
            row.setAttribute("aria-label", `${rowLabel(row)}, ${i + 1} of ${order.length}`);
        });
        const isDefault = order.every((part, i) => part === LAYOUT_PARTS[i]);
        if (isDefault && document.activeElement === layoutReset) rowFor(order[0]).focus({ preventScroll: true });
        layoutReset.disabled = isDefault;
    }

    // Saves and applies a new order, sliding the miniature's parts into place.
    function commitLayout(order) {
        const store = App.settingsStore;
        flip(previewParts, () => {
            store.settings.layout = order;
            store.saveSettings();
            store.applySettings();
            LAYOUT_PARTS.forEach((part) => layoutScreen.style.removeProperty(`--order-${part}`));
        }, { scale: previewScale() });
        App.viewport.handleResize();  // the photo box moved: re-measure so the crosshair stays on its pixel
        syncLayoutControls();
    }

    function announce(text) {
        layoutStatus.textContent = text;
    }

    function orderWithMove(order, from, to) {
        const next = order.slice();
        next.splice(to, 0, next.splice(from, 1)[0]);
        return next;
    }

    // Arrow keys move the focused row one place.
    function moveRow(row, delta) {
        const order = App.settingsStore.layoutOrder();
        const from = order.indexOf(row.dataset.part);
        const to = from + delta;
        if (to < 0 || to >= order.length) return;
        const next = orderWithMove(order, from, to);
        flip(layoutRows(), () => placeRows(next));
        commitLayout(next);
        announce(`${rowLabel(row)} moved to position ${to + 1} of ${next.length}.`);
    }

    /* ===================== Dragging a row ===================== */

    // Dragging a row: it lifts and follows the finger; the rows it passes slide out of its way
    // and the miniature shows the order it would make. Releasing settles it into its new place.
    function onRowPointerDown(e) {
        const grip = e.target.closest(".layout-grip");
        if (!grip || rowDrag || !e.isPrimary || e.button !== 0) return;
        const row = grip.closest(".layout-row");
        const rows = layoutRows();
        const index = rows.indexOf(row);
        rowDrag = {
            id: e.pointerId, row, rows, index, target: index, startY: e.clientY,
            pitch: rows.length > 1 ? rows[1].offsetTop - rows[0].offsetTop : row.offsetHeight,
        };
        try { layoutList.setPointerCapture(e.pointerId); } catch (err) { /* synthetic pointer: nothing to capture */ }
        layoutList.classList.add("dragging");
        row.classList.add("lifted");
        row.style.transform = `scale(${ROW_LIFT_SCALE})`;
        tintPreviewPart(row.dataset.part, true);
    }

    function onRowPointerMove(e) {
        const d = rowDrag;
        if (!d || e.pointerId !== d.id) return;
        const last = d.rows.length - 1;
        const dy = clamp(e.clientY - d.startY, -d.index * d.pitch, (last - d.index) * d.pitch);
        d.row.style.transform = `translateY(${dy}px) scale(${ROW_LIFT_SCALE})`;
        const target = clamp(Math.round(d.index + dy / d.pitch), 0, last);
        if (target === d.target) return;
        d.target = target;
        d.rows.forEach((r, i) => {
            if (r === d.row) return;
            let shift = 0;
            if (d.index < target && i > d.index && i <= target) shift = -d.pitch;
            else if (d.index > target && i >= target && i < d.index) shift = d.pitch;
            r.style.transform = shift ? `translateY(${shift}px)` : "";
        });
        showPreviewOrder(orderWithMove(d.rows.map((r) => r.dataset.part), d.index, target));
    }

    // Ends a row drag, if one is running: `commit` saves the new order, otherwise the row goes back.
    function finishRowDrag(commit) {
        const d = rowDrag;
        if (!d) return;
        rowDrag = null;
        const target = commit ? d.target : d.index;
        const order = orderWithMove(d.rows.map((r) => r.dataset.part), d.index, target);

        // Put the rows in their new DOM order, then settle each from where it is on screen: the
        // lifted one from under the finger, the others from wherever their slide had got to.
        flip(d.rows, () => {
            d.rows.forEach((r) => { r.style.transform = ""; });
            layoutList.classList.remove("dragging");
            d.row.classList.remove("lifted");
            placeRows(order);
        }, { lifted: d.row });
        tintPreviewPart(d.row.dataset.part, false);

        if (target !== d.index) {
            commitLayout(order);
            announce(`${rowLabel(d.row)} moved to position ${target + 1} of ${order.length}.`);
        } else {
            showPreviewOrder(null);
        }
    }

    function endRowDrag(e) {
        if (!rowDrag || e.pointerId !== rowDrag.id) return;
        if (e.type === "pointerup") onRowPointerMove(e);
        finishRowDrag(e.type === "pointerup");
    }

    function init() {
        layoutList.addEventListener("pointerdown", onRowPointerDown);
        layoutList.addEventListener("pointermove", onRowPointerMove);
        layoutList.addEventListener("pointerup", endRowDrag);
        layoutList.addEventListener("pointercancel", endRowDrag);
        layoutList.addEventListener("lostpointercapture", endRowDrag);

        layoutList.addEventListener("keydown", (e) => {
            const row = e.target.closest(".layout-row");
            if (!row || rowDrag || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
            e.preventDefault();
            moveRow(row, e.key === "ArrowUp" ? -1 : 1);
        });

        // A keyboard-focused row tints its part of the miniature.
        layoutList.addEventListener("focusin", (e) => {
            const row = e.target.closest(".layout-row");
            if (row && row.matches(":focus-visible")) tintPreviewPart(row.dataset.part, true);
        });
        layoutList.addEventListener("focusout", (e) => {
            const row = e.target.closest(".layout-row");
            if (row && !(rowDrag && rowDrag.row === row)) tintPreviewPart(row.dataset.part, false);
        });

        layoutReset.addEventListener("click", () => {
            finishRowDrag(false);
            const order = LAYOUT_PARTS.slice();
            flip(layoutRows(), () => placeRows(order));
            commitLayout(order);
            announce("Layout reset.");
        });
    }

    App.layoutEditor = Object.freeze({ init, syncLayoutControls, finishRowDrag });
})(window.ColorPicker);
