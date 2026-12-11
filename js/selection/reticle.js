/*
 * iOS Color Picker: selection/reticle.js
 *
 * Pixel mode's crosshair. Touch layouts move an unsnapped point with relative drags.
 * On desktop, a click or primary-button drag picks a photo pixel directly.
 * The CSS ring sits at the centre of the part of the selected source pixel that's visible.
 *
 * Exposes App.reticle: reticleActive, clampReticle, centerReticle, samplePoint,
 * pickDesktopPixel, drawPlus, updateReticle.
 */
(function (App) {
    "use strict";

    const {
        DESKTOP, MODE_PIXEL, DARK_CROSSHAIR_LUMINANCE,
        RETICLE_SIZE, RETICLE_BAND, RETICLE_FRAME_GAP, RETICLE_FRAME_RADIUS, RETICLE_MORPH_FROM,
        RETICLE_PLUS_MIN_OPACITY,
    } = App.config;
    const { clamp, relativeLuminance } = App.utils;
    const { container, crosshair } = App.dom;
    const { state } = App;
    let desktopPixel = null;
    let ringShape = "";
    const plusArms = new WeakMap();  // element → { inner, outer }, its arms' reach from the centre in CSS px

    // The desktop stays in selection mode. On touch layouts the lock controls it.
    const reticleActive = () => !!state.image && state.locked && state.mode === MODE_PIXEL;

    function clampReticle() {
        const b = App.viewport.visibleImageBounds();
        const { reticle } = state;
        reticle.x = clamp(reticle.x, b.left, b.right);
        reticle.y = clamp(reticle.y, b.top, b.bottom);
    }

    function centerReticle() {
        App.viewport.clearResizeAnchor();
        const b = App.viewport.visibleImageBounds();
        const { reticle } = state;
        reticle.x = (b.left + b.right) / 2;
        reticle.y = (b.top + b.bottom) / 2;
        if (DESKTOP) pickDesktopPixel(reticle);
    }

    function sampleAxis(value, first, end) {
        // Ignore floating-point noise at exact pixel boundaries. A pixel touching the far edge
        // of the viewport without crossing it is outside the viewport.
        const margin = 1e-8;
        const pixel = clamp(Math.floor(value + margin), Math.floor(first + margin), Math.ceil(end - margin) - 1);
        return { pixel, center: (Math.max(pixel, first) + Math.min(pixel + 1, end)) / 2 };
    }

    function samplePoint() {
        const { reticle, image, layout } = state;
        const { toImage } = App.viewport;
        const point = toImage(reticle);
        const start = toImage({ x: 0, y: 0 });
        const end = toImage({ x: layout.width, y: layout.height });
        const x = sampleAxis(point.x, Math.max(0, start.x), Math.min(image.width, end.x));
        const y = sampleAxis(point.y, Math.max(0, start.y), Math.min(image.height, end.y));
        return { x: x.pixel, y: y.pixel, center: { x: x.center, y: y.center } };
    }

    function pickDesktopPixel(point) {
        Object.assign(state.reticle, point);
        clampReticle();
        const { x, y } = samplePoint();
        desktopPixel = { x, y, rgba: null };
        App.frameLoop.invalidate("reticle");
    }

    // Keep the selected pixel through navigation, even when the photo moves it offscreen.
    function desktopSamplePoint() {
        const { x, y } = desktopPixel;
        const { toImage } = App.viewport;
        const start = toImage({ x: 0, y: 0 });
        const end = toImage({ x: state.layout.width, y: state.layout.height });
        const left = Math.max(x, start.x), right = Math.min(x + 1, end.x);
        const top = Math.max(y, start.y), bottom = Math.min(y + 1, end.y);
        const center = left < right && top < bottom ? { x: (left + right) / 2, y: (top + bottom) / 2 } : null;
        return { x, y, center };
    }

    // Where a plus's arms reach, from its CSS (--cross-size, and --cross-gap for the crosshair's open centre).
    function armsOf(element) {
        let arms = plusArms.get(element);
        if (!arms) {
            const style = getComputedStyle(element);
            const size = parseFloat(style.getPropertyValue("--cross-size")) || 7;
            const gap = parseFloat(style.getPropertyValue("--cross-gap")) || 0;
            arms = { inner: gap / 2, outer: size / 2 };
            plusArms.set(element, arms);
        }
        return arms;
    }

    // How bright the plus's surroundings look (relative luminance, 0-1): the average over the photo
    // pixels under its four arms, sampled every CSS px. The crosshair's open centre leaves its sampled
    // pixel uncovered, so that pixel only counts once it is big enough to lie under the arms too.
    // Transparent pixels, and arms past the photo's edge, show the photo box's backdrop.
    function armBrightness(element, point) {
        const { inner, outer } = armsOf(element);
        const { image } = state;
        const { toImage } = App.viewport;
        let backdrop = null;
        const backdropBrightness = () => {
            if (backdrop === null) {
                const rgb = getComputedStyle(container).backgroundColor.match(/[\d.]+/g)?.map(Number) ?? [255, 255, 255];
                backdrop = relativeLuminance(rgb[0], rgb[1], rgb[2]);
            }
            return backdrop;
        };

        let total = 0;
        let count = 0;
        for (let d = inner + 0.5; d < outer; d++) {
            for (const [dx, dy] of [[d, 0], [-d, 0], [0, d], [0, -d]]) {
                const u = toImage({ x: point.x + dx, y: point.y + dy });
                const x = Math.floor(u.x);
                const y = Math.floor(u.y);
                let brightness;
                if (x >= 0 && y >= 0 && x < image.width && y < image.height) {
                    const [r, g, b, alpha] = App.photo.pixelAt(x, y);
                    brightness = relativeLuminance(r, g, b);
                    if (alpha < 255) brightness = brightness * (alpha / 255) + backdropBrightness() * (1 - alpha / 255);
                } else {
                    brightness = backdropBrightness();
                }
                total += brightness;
                count++;
            }
        }
        return count ? total / count : backdropBrightness();
    }

    // Places a plus and makes it white or black, whichever stands out more against the pixels its
    // arms cover (judged by perceived brightness, not the pixel at its centre).
    function drawPlus(element, point) {
        element.classList.toggle("invert-dark", armBrightness(element, point) > DARK_CROSSHAIR_LUMINANCE);
        element.style.transform = `translate3d(${point.x}px, ${point.y}px, 0) translate(-50%, -50%)`;
    }

    // As the selected pixel grows toward the ring's hole, the circle turns into a rounded frame just
    // outside the pixel's visible part, and the plus fades partway (to RETICLE_PLUS_MIN_OPACITY). The change runs
    // from RETICLE_MORPH_FROM to the pixel size the 45px frame fits exactly; past that the frame
    // grows with the pixel.
    function shapeRing(x, y) {
        const { toImage, pixelSize } = App.viewport;
        const s = pixelSize();
        const start = toImage({ x: 0, y: 0 });
        const end = toImage({ x: state.layout.width, y: state.layout.height });
        const visibleWidth = (Math.min(x + 1, end.x) - Math.max(x, start.x)) * s;
        const visibleHeight = (Math.min(y + 1, end.y) - Math.max(y, start.y)) * s;
        const margin = 2 * (RETICLE_FRAME_GAP + RETICLE_BAND);
        const t = clamp((s - RETICLE_MORPH_FROM) / (RETICLE_SIZE - margin - RETICLE_MORPH_FROM), 0, 1);
        const morph = t * t * (3 - 2 * t);  // smoothstep
        const width = Math.max(RETICLE_SIZE, visibleWidth + margin);
        const height = Math.max(RETICLE_SIZE, visibleHeight + margin);
        const radius = (Math.min(width, height) / 2) * (1 - morph) + RETICLE_FRAME_RADIUS * morph;

        const plusOpacity = 1 - (1 - RETICLE_PLUS_MIN_OPACITY) * morph;
        const shape = [width, height, radius, plusOpacity].map((v) => v.toFixed(2)).join();
        if (shape === ringShape) return;
        ringShape = shape;
        crosshair.style.setProperty("--ring-width", `${width.toFixed(2)}px`);
        crosshair.style.setProperty("--ring-height", `${height.toFixed(2)}px`);
        crosshair.style.setProperty("--ring-radius", `${radius.toFixed(2)}px`);
        crosshair.style.setProperty("--plus-opacity", plusOpacity.toFixed(2));
    }

    // Positions the crosshair and reads the pixel under it.
    function updateReticle() {
        if (!reticleActive()) {
            crosshair.classList.remove("visible");
            return;
        }

        if (!DESKTOP) clampReticle();
        const { x, y, center } = DESKTOP ? desktopSamplePoint() : samplePoint();
        const cached = DESKTOP && desktopPixel.rgba;
        const rgba = cached || App.photo.pixelAt(x, y);
        if (DESKTOP) desktopPixel.rgba = rgba;

        crosshair.classList.toggle("visible", !!center);
        if (center) {
            shapeRing(x, y);
            drawPlus(crosshair, App.viewport.toContainer(center));
        }

        // Navigation only repositions the existing desktop pick. A fresh pick updates the card.
        if (cached) return;
        const [r, g, b, a] = rgba;
        if (a === 0) App.resultCard.clearDisplay();
        else App.resultCard.showColor(r, g, b);
    }

    App.reticle = Object.freeze({ reticleActive, clampReticle, centerReticle, samplePoint, pickDesktopPixel, drawPlus, updateReticle });
})(window.ColorPicker);
