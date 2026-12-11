/*
 * iOS Color Picker: view/viewport.js
 *
 * Where the photo sits in the canvas container: the container's measured box (state.layout),
 * the fit / zoom / pan maths, and converting between container and image coordinates.
 *
 * The view: pixelSize() = fitScale * zoom (CSS px per photo pixel). panX / panY offset the photo's
 * centre from the container's centre. clampPan() keeps the photo covering the view on touch layouts
 * and lets a zoomed-in desktop photo pan past the frame.
 *
 * Exposes App.viewport: pixelSize, imageOrigin, toImage, toContainer, visibleImageBounds,
 * measureOrigin, updateFit, clampPan, zoomAbout, clearResizeAnchor, handleResize.
 */
(function (App) {
    "use strict";

    const { DESKTOP, DESKTOP_FREE_PAN_ZOOM, MIN_MAX_ZOOM, MAX_PIXEL_SIZE } = App.config;
    const { clamp, sizeCanvas } = App.utils;
    const { imageCanvas, selectionCanvas, zoomOutBtn } = App.dom;
    const { state } = App;
    let resizeAnchor = null;

    /* ===================== Coordinates ===================== */

    const pixelSize = () => state.fitScale * state.zoom;  // CSS px per photo pixel

    // The photo's top-left corner, in container coords.
    function imageOrigin() {
        return toContainer({ x: 0, y: 0 });
    }

    function toImage(p) {
        const s = pixelSize();
        const { layout, image, panX, panY } = state;
        // Work from the centre so an even-sized photo's midpoint is exact at any fit scale.
        return {
            x: image.width / 2 + (p.x - layout.width / 2 - panX) / s,
            y: image.height / 2 + (p.y - layout.height / 2 - panY) / s,
        };
    }

    function toContainer(u) {
        const s = pixelSize();
        const { layout, image, panX, panY } = state;
        return {
            x: layout.width / 2 + panX + (u.x - image.width / 2) * s,
            y: layout.height / 2 + panY + (u.y - image.height / 2) * s,
        };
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

    function measureOrigin(rect = imageCanvas.getBoundingClientRect()) {
        state.layout.left = rect.left;
        state.layout.top = rect.top;
    }

    function clearResizeAnchor() {
        resizeAnchor = null;
    }

    function updateFit() {
        const { layout, image } = state;
        const fit = Math.min(layout.width / image.width, layout.height / image.height);
        state.fitScale = fit > 0 && isFinite(fit) ? fit : 1;
        state.maxZoom = Math.max(MIN_MAX_ZOOM, MAX_PIXEL_SIZE / state.fitScale);
        state.zoom = clamp(state.zoom, 1, state.maxZoom);
    }

    // Touch layouts keep the photo covering the view. On desktop, once zoomed in, the photo can be
    // panned past the frame until any point of it, corners included, reaches the view's centre. The
    // allowance grows over the first doubling of zoom (DESKTOP_FREE_PAN_ZOOM), so a zoom-out eases back
    // to the centred fit instead of jumping, and zooming in about any photo point is never pushed away.
    function clampPan() {
        const s = pixelSize();
        const { layout, image } = state;
        const w = image.width * s;
        const h = image.height * s;
        let maxX = Math.max(0, (w - layout.width) / 2);
        let maxY = Math.max(0, (h - layout.height) / 2);
        if (DESKTOP) {
            const free = clamp((state.zoom - 1) / (DESKTOP_FREE_PAN_ZOOM - 1), 0, 1);
            maxX = Math.max(maxX, (w / 2) * free);
            maxY = Math.max(maxY, (h / 2) * free);
        }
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
        const { layout, image, reticle, zoomBtnCenter } = state;
        const rect = imageCanvas.getBoundingClientRect();
        const { width, height } = rect;
        // A temporarily collapsed photo box cannot supply a valid fit or selection.
        if (!width || !height) return;

        measureOrigin(rect);
        const dpr = window.devicePixelRatio || 1;
        const sizeChanged = width !== layout.width || height !== layout.height;
        if (!sizeChanged && dpr === layout.dpr) return;

        if (image && sizeChanged && !resizeAnchor) {
            // Keep the unclamped view through intermediate sizes and rotations. A photo edit or
            // gesture clears this anchor so the next resize follows the user's new view.
            const point = DESKTOP ? null : toImage(reticle);
            if (point && App.reticle.reticleActive()) {
                const { x, y, center } = App.reticle.samplePoint();
                // A drag against a viewport edge can sit on the boundary of the selected pixel.
                if (point.x < x || point.x >= x + 1) point.x = center.x;
                if (point.y < y || point.y >= y + 1) point.y = center.y;
            }
            resizeAnchor = {
                zoom: state.zoom,
                panX: state.panX / pixelSize(),
                panY: state.panY / pixelSize(),
                reticle: layout.width && layout.height ? point : null,
            };
        }
        Object.assign(layout, { width, height, dpr });
        zoomBtnCenter.x = zoomOutBtn.offsetLeft + zoomOutBtn.offsetWidth / 2;
        zoomBtnCenter.y = zoomOutBtn.offsetTop + zoomOutBtn.offsetHeight / 2;

        if (image && sizeChanged) {
            App.gestures.cancelGestures();
            const anchor = resizeAnchor;
            state.zoom = anchor.zoom;
            updateFit();
            state.panX = anchor.panX * pixelSize();
            state.panY = anchor.panY * pixelSize();
            clampPan();
            if (anchor.reticle) {
                if (App.reticle.reticleActive()) {
                    const p = toContainer(anchor.reticle);
                    const inset = Math.min(0.5, pixelSize() / 4, width / 2, height / 2);
                    state.panX += clamp(p.x, inset, width - inset) - p.x;
                    state.panY += clamp(p.y, inset, height - inset) - p.y;
                    clampPan();
                }
                Object.assign(reticle, toContainer(anchor.reticle));
            } else if (!DESKTOP) {
                Object.assign(reticle, { x: width / 2, y: height / 2 });
            }
        }

        const w = Math.max(1, Math.round(width * dpr));
        const h = Math.max(1, Math.round(height * dpr));
        sizeCanvas(imageCanvas, w, h);
        sizeCanvas(selectionCanvas, w, h);
        if (image) App.photo.buildPreview();
        App.frameLoop.renderViewNow();  // the canvases were just cleared; repaint before the browser does
    }

    App.viewport = Object.freeze({
        pixelSize, imageOrigin, toImage, toContainer, visibleImageBounds,
        measureOrigin, updateFit, clampPan, zoomAbout, clearResizeAnchor, handleResize,
    });
})(window.ColorPicker);
