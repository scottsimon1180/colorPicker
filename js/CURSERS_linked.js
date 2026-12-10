/* fileName: custom-cursors.js */
//
// =========================================================================
// HOW TO ADD OR EDIT A CUSTOM CURSOR (match this format EXACTLY):
// =========================================================================
// 1. Cursor SVG artwork and cursor metadata are intentionally independent:
//    - Paste/edit raw <svg>...</svg> artwork in rawCursorData.
//    - Edit hotspot/fallback values in cursorMeta.
//    Replacing SVG artwork must never require embedding hotspot data in the SVG.
// 2. Every SVG block MUST look exactly like this (copy an existing one):
//
//        /*
//        =======================================
//        cursor-name
//        =======================================
//        */
//
//        <TAB><svg ...>...</svg>
//
// 3. SVG FORMAT RULES (do not deviate):
//    - The name sits between two '=' bars, wrapped in a /* ... */ comment.
//    - Leave exactly ONE blank line between the '=' label and the <svg> line.
//    - Indent the <svg> line with exactly ONE tab.
//    - Leave exactly THREE blank lines between an <svg> and the next label.
//    - Keep every <svg> on a single line.
// 4. ORDERING: keep ALL cursor SVG blocks alphabetical by name. Keep cursorMeta
//    in the exact same order, with exactly one metadata entry per SVG block.
// 5. HOTSPOTS: cursorMeta.hotspot.x is measured rightward from the cursor's
//    left edge; hotspot.y is measured downward from its top edge.
// 6. FALLBACKS: cursorMeta.fallback is the native CSS cursor used if the browser
//    cannot display the SVG cursor.
// 7. DYNAMIC CURSORS: keep runtime behavior out of editable SVG artwork.
//    selection-rotate uses cursorMeta.rotationOrigin; do not add {{angle}} to SVG.
// 8. SAVING: reload the app after editing this external file. A future live editor
//    can call window.customCursors.injectStyles() to rebuild the loaded rules.
// 9. DO NOT remove the backtick ( ` ) at the top or bottom of rawCursorData.
// 10. DO NOT edit anything below the "SMART CURSOR INJECTION ENGINE" line.
// =========================================================================

const rawCursorData = `
`; // DO NOT REMOVE THIS CLOSING BACKTICK!


// Keep this object valid JSON syntax so the future Linked Cursor Editor can
// parse and update hotspots without touching raw SVG artwork.
const cursorMeta = {};


/* LINKED_CURSORS_EDITOR_CONFIG v1
asset_type: cursor
title: Svgoria
source_file: custom-cursors.js
svg_data_variable: rawCursorData
metadata_variable: cursorMeta
hotspot_x_path: hotspot.x
hotspot_y_path: hotspot.y
fallback_path: fallback
END_LINKED_CURSORS_EDITOR_CONFIG */


// =========================================================================
// SMART CURSOR INJECTION ENGINE
// Do not edit below this line.
// This protected script extracts the formatted SVG blocks, combines them with cursorMeta,
// applies protected runtime transforms, and injects all custom-cursor CSS.
// =========================================================================
(() => {
    const parts = rawCursorData.split(/\/\*\s*={10,50}\s*([a-zA-Z0-9_-]+)\s*={10,50}\s*\*\//);
    const cursorSvgs = {};

    for (let i = 1; i < parts.length; i += 2) {
        const cursorName = parts[i].trim();
        const cursorSvg = (parts[i + 1] || '').trim();
        if (cursorName && cursorSvg) cursorSvgs[cursorName] = cursorSvg;
    }

    const applyRuntimeTransform = (name, svg, vars) => {
        const origin = cursorMeta[name]?.rotationOrigin;
        if (!origin || !Number.isFinite(vars.angle)) return svg;

        const angle = vars.angle.toFixed(2);
        const openEnd = svg.indexOf('>');
        const closeStart = svg.lastIndexOf('</svg>');
        if (openEnd < 0 || closeStart < 0) return svg;

        return `${svg.slice(0, openEnd + 1)}<g transform="rotate(${angle} ${origin.x} ${origin.y})">${svg.slice(openEnd + 1, closeStart)}</g>${svg.slice(closeStart)}`;
    };

    const svgFor = (name, vars = {}) => {
        let svg = cursorSvgs[name] || '';
        Object.keys(vars).forEach(key => {
            const value = Number.isFinite(vars[key]) ? vars[key].toFixed(2) : String(vars[key]);
            svg = svg.replace(new RegExp(`{{${key}}}`, 'g'), value);
        });
        return applyRuntimeTransform(name, svg, vars);
    };

    const cursorFor = (name, vars = {}) => {
        const meta = cursorMeta[name];
        const svg = svgFor(name, vars);
        const hotspot = meta?.hotspot;
        if (!meta || !svg || !Number.isFinite(hotspot?.x) || !Number.isFinite(hotspot?.y)) return 'default';
        const hotspotSignature = `<!--cursor-hotspot:${hotspot.x},${hotspot.y}-->`;
        const signedSvg = svg.replace('</svg>', `${hotspotSignature}</svg>`);
        return `url("data:image/svg+xml,${encodeURIComponent(signedSvg)}") ${hotspot.x} ${hotspot.y}, ${meta.fallback || 'default'}`;
    };

    const injectCursorStyles = () => {
        const existingStyle = document.getElementById('customCursorStyles');
        const style = existingStyle || document.createElement('style');
        if (!existingStyle) style.id = 'customCursorStyles';
        style.textContent = `
body.is-eyedropper-active, body.is-eyedropper-active * { cursor:${cursorFor('eyedropper')} !important; }
body.sel-cur-rotate, body.sel-cur-rotate * { cursor:var(--sel-rotate-cursor, grab) !important; }
.preview-box.sel-active, .preview-box.sel-active * { cursor:${cursorFor('selection-tool')}; }
.preview-box.dsel-active, .preview-box.dsel-active * { cursor:${cursorFor('direct-selection-tool')}; }
.preview-box.lasso-active, .preview-box.lasso-active * { cursor:${cursorFor('direct-selection-lasso')}; }
.preview-box.lasso-active.lasso-cur-add, .preview-box.lasso-active.lasso-cur-add * { cursor:${cursorFor('direct-selection-lasso-add')}; }
.preview-box.lasso-active.lasso-cur-minus, .preview-box.lasso-active.lasso-cur-minus * { cursor:${cursorFor('direct-selection-lasso-minus')}; }
.preview-box.lasso-active .canvas-statusbar, .preview-box.lasso-active .canvas-statusbar * { cursor:default; }
.preview-box.lasso-active .canvas-statusbar button, .preview-box.lasso-active .canvas-statusbar button * { cursor:pointer; }
.preview-box.pen-active, .preview-box.pen-active * { cursor:${cursorFor('pen-tool')}; }
.preview-box.pen-active.pen-cur-new, .preview-box.pen-active.pen-cur-new * { cursor:${cursorFor('pen-tool-new')}; }
.preview-box.pen-active.pen-cur-close, .preview-box.pen-active.pen-cur-close * { cursor:${cursorFor('pen-tool-close')}; }
.preview-box.pen-active.pen-cur-add, .preview-box.pen-active.pen-cur-add * { cursor:${cursorFor('pen-tool-add')}; }
.preview-box.pen-active.pen-cur-minus, .preview-box.pen-active.pen-cur-minus * { cursor:${cursorFor('pen-tool-minus')}; }
.preview-box.pen-active .canvas-statusbar, .preview-box.pen-active .canvas-statusbar * { cursor:default; }
.preview-box.pen-active .canvas-statusbar button, .preview-box.pen-active .canvas-statusbar button * { cursor:pointer; }
.preview-box.scissors-active, .preview-box.scissors-active * { cursor:${cursorFor('scissors-tool')}; }
.preview-box.scissors-active .canvas-statusbar, .preview-box.scissors-active .canvas-statusbar * { cursor:default; }
.preview-box.scissors-active .canvas-statusbar button, .preview-box.scissors-active .canvas-statusbar button * { cursor:pointer; }
.preview-box.anchorpt-active, .preview-box.anchorpt-active * { cursor:${cursorFor('anchor-point-tool')}; }
.preview-box.anchorpt-active .canvas-statusbar, .preview-box.anchorpt-active .canvas-statusbar * { cursor:default; }
.preview-box.anchorpt-active .canvas-statusbar button, .preview-box.anchorpt-active .canvas-statusbar button * { cursor:pointer; }
.preview-box.pbrush-active, .preview-box.pbrush-active * { cursor:${cursorFor('paintbrush-tool')}; }
.preview-box.pbrush-active .canvas-statusbar, .preview-box.pbrush-active .canvas-statusbar * { cursor:default; }
.preview-box.pbrush-active .canvas-statusbar button, .preview-box.pbrush-active .canvas-statusbar button * { cursor:pointer; }
`;
        if (!existingStyle) (document.head || document.documentElement).appendChild(style);
    };

    window.customCursors = {
        get: cursorFor,
        svg: svgFor,
        injectStyles: injectCursorStyles
    };

    injectCursorStyles();
})();
