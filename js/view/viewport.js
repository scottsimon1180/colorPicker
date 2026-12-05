/*
 * iOS Color Picker: view/viewport.js
 *
 * Where the photo sits in the canvas container: the container's measured box (state.layout),
 * the fit / zoom / pan maths, and converting between container and image coordinates.
 *
 * The view: pixelSize() = fitScale * zoom (CSS px per photo pixel). panX / panY offset the photo's
 * centre from the container's centre, and clampPan() keeps the photo covering the view.
 *
 * Exposes App.viewport: pixelSize, imageOrigin, toImage, toContainer, visibleImageBounds,
 * measureOrigin, measureLayout, updateFit, clampPan, zoomAbout, handleResize.
 */
(function (App) {
    "use strict";

    const { MIN_MAX_ZOOM, MAX_PIXEL_SIZE } = App.config;
    const { clamp } = App.utils;
    const { container, imageCanvas, selectionCanvas, zoomOutBtn } = App.dom;
    const { state } = App;

    /* ===================== Coordinates ===================== */

    const pixelSize = () => state.fitScale * state.zoom;  // CSS px per photo pixel

    // The photo's top-left corner, in container coords.
    function imageOrigin() {
        const s = pixelSize();
        const { layout, image } = state;
        return {
            x: (layout.width - image.width * s) / 2 + state.panX,
            y: (layout.height - image.height * s) / 2 + state.panY,
        };
    }

    function toImage(p) {
        const s = pixelSize();
        const o = imageOrigin();
        return { x: (p.x - o.x) / s, y: (p.y - o.y) / s };
    }

    function toContainer(u) {
        const s = pixelSize();
        const o = imageOrigin();
        return { x: o.x + u.x * s, y: o.y + u.y * s };
    }

    // The part of the container the photo actually covers, in container coords.
    function visibleImageBounds() {
        const s = pixelSize();
        const o = imageOrigin();
        const { layout, image } = state;
        return {
            left: Math.max(0, o.x),
            top: Math.max(0, o.y),
            right: Math.min(layout.width, o.x + image.width * s),
            bottom: Math.min(layout.height, o.y + image.height * s),
        };
    }

    /* ===================== Layout & resize ===================== */

    function measureOrigin() {
        const rect = container.getBoundingClientRect();
        state.layout.left = rect.left + container.clientLeft;
        state.layout.top = rect.top + container.clientTop;
    }

    function measureLayout() {
        const { layout, zoomBtnCenter } = state;
        measureOrigin();
        const rect = container.getBoundingClientRect();
        const style = getComputedStyle(container);
        layout.width = Math.max(0, rect.width - parseFloat(style.borderLeftWidth) - parseFloat(style.borderRightWidth));
        layout.height = Math.max(0, rect.height - parseFloat(style.borderTopWidth) - parseFloat(style.borderBottomWidth));
        layout.dpr = window.devicePixelRatio || 1;

        zoomBtnCenter.x = zoomOutBtn.offsetLeft + zoomOutBtn.offsetWidth / 2;
        zoomBtnCenter.y = zoomOutBtn.offsetTop + zoomOutBtn.offsetHeight / 2;

        const w = Math.max(1, Math.round(layout.width * layout.dpr));
        const h = Math.max(1, Math.round(layout.height * layout.dpr));
        for (const canvas of [imageCanvas, selectionCanvas]) {
            if (canvas.width !== w || canvas.height !== h) {
                canvas.width = w;
                canvas.height = h;
            }
        }
    }

    function updateFit() {
        const { layout, image } = state;
        const fit = Math.min(layout.width / image.width, layout.height / image.height);
        state.fitScale = fit > 0 && isFinite(fit) ? fit : 1;
        state.maxZoom = Math.max(MIN_MAX_ZOOM, MAX_PIXEL_SIZE / state.fitScale);
        state.zoom = clamp(state.zoom, 1, state.maxZoom);
    }

    function clampPan() {
        const s = pixelSize();
        const { layout, image } = state;
        const maxX = Math.max(0, (image.width * s - layout.width) / 2);
        const maxY = Math.max(0, (image.height * s - layout.height) / 2);
        state.panX = clamp(state.panX, -maxX, maxX);
        state.panY = clamp(state.panY, -maxY, maxY);
    }

    // Zooms so the photo point under (ax, ay) ends up under (toX, toY).
    function zoomAbout(ax, ay, targetZoom, toX = ax, toY = ay) {
        const u = toImage({ x: ax, y: ay });
        state.zoom = clamp(targetZoom, 1, state.maxZoom);
        const s = pixelSize();
        const { layout, image } = state;
        state.panX = toX - u.x * s - (layout.width - image.width * s) / 2;
        state.panY = toY - u.y * s - (layout.height - image.height * s) / 2;
        clampPan();
        App.frameLoop.markViewChanged();
    }

    function handleResize() {
        const { layout, image, reticle } = state;
        // Keep the same photo point at the centre of the view, and the crosshair on the same pixel.
        let centre = null;
        let reticlePoint = null;
        if (image && layout.width > 0 && layout.height > 0) {
            centre = toImage({ x: layout.width / 2, y: layout.height / 2 });
            reticlePoint = toImage(reticle);
        }

        measureLayout();

        if (image) {
            updateFit();
            if (centre) {
                const s = pixelSize();
                state.panX = s * (image.width / 2 - centre.x);
                state.panY = s * (image.height / 2 - centre.y);
            }
            clampPan();
            if (reticlePoint) Object.assign(reticle, toContainer(reticlePoint));
            App.photo.buildPreview();
        }

        App.frameLoop.markViewChanged();
        App.frameLoop.renderNow();  // the canvases were just cleared by resizing; repaint before the browser does
    }

    App.viewport = Object.freeze({
        pixelSize, imageOrigin, toImage, toContainer, visibleImageBounds,
        measureOrigin, measureLayout, updateFit, clampPan, zoomAbout, handleResize,
    });
})(window.ColorPicker);
