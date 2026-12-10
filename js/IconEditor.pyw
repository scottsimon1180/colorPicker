"""Linked Icon & Cursor Editor.

A copy of this file lives in each program folder, next to that program's
``ICONS_linked.js`` (and optionally ``CURSERS_linked.js``), and edits only
the sheets beside it. CLAUDE.md documents every file contract it must keep.

Layout of this file, top to bottom:

1. Constants and tunables.
2. Pure-Python core: records, undo history, validation, the editor-config
   (identity) comment, sheet readers/writers, new-sheet templates, program
   creation, and single-instance naming. None of it needs a running GUI.
3. Qt rendering helpers and custom widgets.
4. ``SheetDocument`` and ``MainWindow``.
5. ``SingleInstanceGuard``, the style sheet, and ``main``.
"""

from __future__ import annotations

import ctypes
import hashlib
import itertools
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterable
from xml.dom import Node, minidom
from xml.etree import ElementTree
from xml.parsers.expat import ExpatError
from xml.sax.saxutils import escape, quoteattr

from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QElapsedTimer,
    QEvent,
    QIODevice,
    QObject,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    QThread,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QIcon,
    QImage,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QShortcut,
    QTextCursor,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollBar,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTextEdit,
    QToolTip,
    QVBoxLayout,
    QWidget,
)


# =============================================================================
# 1. Constants and tunables
# =============================================================================

# --- Sheets and identity -----------------------------------------------------
ICON_SHEET_NAME = "ICONS_linked.js"
CURSOR_SHEET_NAME = "CURSERS_linked.js"
IDENTITY_TEXT_MAX_LENGTH = 120
LEGACY_TITLE_KEYS = ("app_title", "gallery_header")
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
ICON_NUMBER = r"[+-]?(?:[0-9]*\.[0-9]+|[0-9]+\.?)(?:[eE][+-]?[0-9]+)?"
ICON_NUMBER_RE = re.compile(ICON_NUMBER)
ICON_LENGTH_RE = re.compile(rf"({ICON_NUMBER})(%|px|pt|pc|cm|mm|in|em|ex|rem)?")
ICON_NUMERIC_ATTRS = frozenset("""
    x y x1 y1 x2 y2 cx cy r rx ry fx fy fr width height refX refY offset
    opacity fill-opacity stroke-opacity stroke-width stroke-miterlimit stroke-dashoffset
    stop-opacity flood-opacity font-size letter-spacing word-spacing markerWidth markerHeight
    pathLength startOffset textLength
""".split())
ICON_NUMBER_LIST_ATTRS = {"viewBox", "points", "rotate"}
ICON_LENGTH_LIST_ATTRS = {"stroke-dasharray", "dx", "dy"}
ICON_PAINT_ATTRS = {"fill", "stroke", "color", "stop-color", "flood-color", "lighting-color"}
ICON_STYLE_PROPERTIES = ICON_NUMERIC_ATTRS | ICON_NUMBER_LIST_ATTRS | ICON_LENGTH_LIST_ATTRS | ICON_PAINT_ATTRS
ICON_TRANSFORM_ATTRS = {"transform", "gradientTransform", "patternTransform"}
ICON_TRANSFORM_RE = re.compile(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^()]*)\)")
ICON_PATH_ARITY = {"m": 2, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "q": 4, "t": 2, "a": 7, "z": 0}
SVG_PROLOGUE_RE = re.compile(
    r"(?:\s+|<\?.*?\?>|<!--.*?-->|<!DOCTYPE[^>\[]*(?:\[.*?\])?[^>]*>)*", re.DOTALL | re.IGNORECASE
)
ICON_EDITOR_NAMESPACE_RE = re.compile(
    r"^(?:http://www\.inkscape\.org/namespaces/inkscape|http://sodipodi\.sourceforge\.net/DTD/sodipodi-0\.dtd"
    r"|http://ns\.adobe\.com/(?:AdobeIllustrator|Graphs|SaveForWeb|Variables|Extensibility)/[^/]+/?)$"
)

# --- Per-program single instance and taskbar identity ------------------------
SINGLE_INSTANCE_SERVER_PREFIX = "linked-icon-editor"
WINDOWS_MUTEX_NAME_PREFIX = r"Local\LinkedIconEditor.IconEditor"
WINDOWS_APP_USER_MODEL_ID_PREFIX = "LinkedIconEditor.Program"

# --- Editor shortcut written by Create sheet ---------------------------------
SHORTCUT_TITLE_MAX_LENGTH = 80  # Title part of "<Title> - IconEditor (Shortcut).lnk" and "<Title>.ico"
SHORTCUT_ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
# Every editor copy saves shortcut .ico files here, in the master editor's folder.
SHORTCUT_ICON_FOLDER = Path(r"C:\Custom Scripts\Custom EXEs\17 linked_icons\SHORTCUT ICONS")
DEFAULT_SHORTCUT_ICON_NAME = "Default"  # .ico name for DEFAULT_PROGRAM_ICON_SVG
# Header logo, window/taskbar icon and shortcut icon when a sheet has no header_icon_svg.
DEFAULT_PROGRAM_ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-15.75 -10.88 1024 1024">'
    '<polyline points="830.18 366.52 830.18 972.06 30.28 972.06 30.28 172.16 602.85 172.16" fill="none"'
    ' stroke="#999" stroke-linecap="round" stroke-linejoin="round" stroke-width="79.81"'
    ' transform="translate(13.134, -13.152)"/>'
    '<path d="M520.18 525.17L903.02 143.01L848.67 88.32L465.83 470.48L432.54 543.85C429.48 551.32 437.98 559.82'
    ' 445.45 556.42L520.18 525.17ZM931.21 115.49L963.48 83.56C979.79 67.26 980.81 49.93 966.2 35.33L956.69'
    ' 25.81C942.42 11.55 924.76 12.91 908.79 28.87L876.52 60.8L931.21 115.49Z" fill="#999" stroke="none"'
    ' transform="translate(13.134, -13.152)"/></svg>'
)
WINDOWS_RESERVED_FILE_NAMES = frozenset(
    ["CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)), *(f"LPT{n}" for n in range(1, 10))]
)

# --- Shared SVG block contract -----------------------------------------------
BAR = "=" * 39
BLOCK_SEPARATOR = "\n\n\n\n"
CLOSING_BACKTICK_MARKER = "`; // DO NOT REMOVE THIS CLOSING BACKTICK!"
BLOCK_RE = re.compile(
    rf"/\*\n={{{len(BAR)}}}\n(?P<name>[A-Za-z0-9_-]+)\n={{{len(BAR)}}}\n\*/\n\n\t(?P<svg><svg\b[^\n]*?</svg>)",
    re.IGNORECASE,
)
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# The split regex both injection engines use; kept here for verification only.
ENGINE_SPLIT_RE = re.compile(r"/\*\s*={10,50}\s*([a-zA-Z0-9_-]+)\s*={10,50}\s*\*/")
DEFAULT_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
    '<path d="M12 4v16M4 12h16" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round"/>'
    "</svg>"
)
CREATE_SHEET_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" color="#00ff00">'
    '<title>arrow.up.document</title>'
    '<path d="M6.88 2.726L11.662 2.726C12.285 2.726 12.883 2.977 13.32 3.422L18.429 8.626'
    'C18.856 9.061 19.095 9.645 19.095 10.254L19.095 19.27C19.095 20.361 18.211 21.245 17.12 21.245'
    'L6.88 21.245C5.79 21.245 4.906 20.361 4.906 19.27L4.906 4.7C4.906 3.61 5.79 2.726 6.88 2.726Z"'
    ' fill="none" stroke="currentColor" stroke-opacity="1" stroke-width="1.5"/>'
    '<path d="M12.037 2.726L12.037 9.245C12.037 9.609 12.332 9.904 12.696 9.904L18.962 9.904"'
    ' fill="none" stroke="currentColor" stroke-opacity="1" stroke-width="1.5"/>'
    '<path d="M12 18.304L12 12.962" fill="none" stroke="currentColor" stroke-linecap="round"'
    ' stroke-opacity="1" stroke-width="1.5"/>'
    '<path d="M12 18.304L12 12.962" fill="none" stroke="currentColor" stroke-linecap="round"'
    ' stroke-opacity="1" stroke-width="1.5" transform="matrix(0, 1, -1, 0, 27.633, 3.633)"/>'
    '</svg>'
)

# --- Icon container ----------------------------------------------------------
ICON_TEMPLATE_OPEN_RE = re.compile(r"const\s+rawIconsData\s*=\s*`")
ICON_ENGINE_MARKER = "SMART INJECTION ENGINE"

# --- Cursor container --------------------------------------------------------
CURSOR_TEMPLATE_OPEN_RE = re.compile(r"const\s+rawCursorData\s*=\s*`")
CURSOR_META_OPEN_RE = re.compile(r"(?m)^[ \t]*const[ \t]+cursorMeta[ \t]*=\s*(?=\{)")
CURSOR_ENGINE_MARKER = "SMART CURSOR INJECTION ENGINE"
CURSOR_FALLBACK_KEYWORDS = [
    "default", "crosshair", "pointer", "grab", "grabbing", "move", "text",
    "cell", "copy", "none", "not-allowed", "wait", "progress", "help",
    "zoom-in", "zoom-out", "ew-resize", "ns-resize", "nwse-resize",
    "nesw-resize", "col-resize", "row-resize", "all-scroll", "auto", "context-menu",
    "vertical-text", "alias", "no-drop", "n-resize", "ne-resize", "e-resize",
    "se-resize", "s-resize", "sw-resize", "w-resize", "nw-resize",
]
DEFAULT_CURSOR_FALLBACK = "default"
MAX_HOTSPOT_COORDINATE = 2**31 - 1  # Qt's spin boxes and drag signal take signed ints.

# --- Layout and appearance ---------------------------------------------------
TILE_DEFAULT_SIZE = 102
TILE_ZOOM_MIN = 56
TILE_ZOOM_MAX = 176
TILE_ZOOM_STEP = 8
TILE_ZOOM_WHEEL_STEP = 6
TILE_GRID_GAP = 14
TILE_LABEL_MIN_SIZE = 78
GALLERY_BOTTOM_MARGIN = 8
GALLERY_CACHE_LIMIT = 4000
EDITOR_PANEL_WIDTH = 430
MAIN_WINDOW_MIN_WIDTH = 1220
MAIN_WINDOW_MIN_HEIGHT = 620
HEADER_LOGO_SIZE = 38
PREVIEW_PIXMAP_SIDE = 178  # large editor preview at full size
PREVIEW_MIN_HEIGHT = 72  # the preview shrinks toward this in short windows instead of clipping
SVG_CODE_MIN_HEIGHT = 72  # SVG code box; with PREVIEW_MIN_HEIGHT keeps both modes within MAIN_WINDOW_MIN_HEIGHT
PICKER_PREVIEW_SIDE = 64
CONFIRMATION_FLASH_FADE_IN_MS = 200
CONFIRMATION_FLASH_HOLD_MS = 700
CONFIRMATION_FLASH_FADE_OUT_MS = 200
CONFIRMATION_FLASH_DURATION_MS = (
    CONFIRMATION_FLASH_FADE_IN_MS + CONFIRMATION_FLASH_HOLD_MS + CONFIRMATION_FLASH_FADE_OUT_MS
)
CONFIRMATION_FLASH_DEFAULT_COLOR = "#3a3a42"
CONFIRMATION_FLASH_RING_WIDTH = 2.0
CONFIRMATION_FLASH_RING_RADIUS = 14.0
CONFIRMATION_FLASH_COPY_COLOR = "#34c759"
CONFIRMATION_FLASH_PASTE_COLOR = "#007aff"
CONFIRMATION_FLASH_CLEAR_COLOR = "#ff3b30"
ICON_HISTORY_COALESCE_MS = 750
CURSOR_META_LABEL_WIDTH = 72
HOTSPOT_MARKER_COLOR = "#ff2d2d"
HOTSPOT_MARKER_ARM_START = 2.6
HOTSPOT_MARKER_ARM_END = 8.2
HOTSPOT_MARKER_LINE_WIDTH = 1.0
HOTSPOT_MARKER_DOT_RADIUS = 0.9
HOTSPOT_DRAG_HIT_RADIUS = 12.0


# =============================================================================
# 2. Pure-Python core
# =============================================================================

class IconFormatError(RuntimeError):
    """A sheet could not be read, understood, or safely written."""


@dataclass(frozen=True)
class ConfigSpec:
    """Where a sheet's development-only identity comment lives and what it holds."""

    begin: str
    end: str
    keys: tuple[str, ...]


@dataclass(frozen=True)
class EditorConfig:
    """A sheet's base title and (icons only) logo."""

    title: str = ""
    header_icon_svg: str = ""

    def value(self, key: str) -> str:
        return {
            "title": self.title,
            "header_icon_svg": self.header_icon_svg,
        }[key]


@dataclass(frozen=True)
class SheetKind:
    key: str
    file_name: str
    noun: str
    meta_noun: str
    data_variable: str
    window_label: str
    gallery_label: str
    config: ConfigSpec
    has_icon: bool

    def default_identity(self) -> EditorConfig:
        return EditorConfig()

    def window_title(self, title: str) -> str:
        return f"{title} - {self.window_label}" if title else self.window_label

    def gallery_header(self, title: str) -> str:
        return f"{title} - {self.gallery_label}" if title else self.gallery_label


ICON_KIND = SheetKind(
    key="icon",
    file_name=ICON_SHEET_NAME,
    noun="icon",
    meta_noun="SVGs",
    data_variable="rawIconsData",
    window_label="Linked Icon Editor",
    gallery_label="Linked Icons",
    config=ConfigSpec(
        "LINKED_ICONS_EDITOR_CONFIG v1",
        "END_LINKED_ICONS_EDITOR_CONFIG",
        ("title", "header_icon_svg"),
    ),
    has_icon=True,
)
CURSOR_KIND = SheetKind(
    key="cursor",
    file_name=CURSOR_SHEET_NAME,
    noun="cursor",
    meta_noun="cursors",
    data_variable="rawCursorData",
    window_label="Linked Cursor Editor",
    gallery_label="Linked Cursors",
    config=ConfigSpec(
        "LINKED_CURSORS_EDITOR_CONFIG v1",
        "END_LINKED_CURSORS_EDITOR_CONFIG",
        ("title",),
    ),
    has_icon=False,
)
SHEET_KINDS = {"icon": ICON_KIND, "cursor": CURSOR_KIND}

_ICON_UID_COUNTER = itertools.count(1)


@dataclass(frozen=True)
class IconRecord:
    """One gallery entry. Cursor fields stay at their defaults for icons."""

    name: str
    svg: str
    uid: int = field(default_factory=lambda: next(_ICON_UID_COUNTER))
    # ``hotspot is not None`` marks a cursor record.
    hotspot: tuple[int, int] | None = None
    fallback: str | None = None
    # cursorMeta keys other than hotspot/fallback (e.g. rotationOrigin), kept as
    # (key, canonical JSON value) so they survive rename/edit/save verbatim.
    meta_extra: tuple[tuple[str, str], ...] = ()

    @property
    def is_cursor(self) -> bool:
        return self.hotspot is not None

    def content(self) -> tuple:
        return (self.name, self.svg, self.hotspot, self.fallback, self.meta_extra)


# --- Per-entry undo history --------------------------------------------------

@dataclass(frozen=True)
class IconHistoryState:
    content: tuple
    edit_field: str | None = None
    cursor: tuple[int, int] = (0, 0)
    before_cursor: tuple[int, int] = (0, 0)
    edit_group: int | None = None


@dataclass(frozen=True)
class IconHistoryRestore:
    name: str
    svg: str
    hotspot: tuple[int, int] | None
    fallback: str | None
    meta_extra: tuple[tuple[str, str], ...]
    edit_field: str | None
    cursor: tuple[int, int]

    def applied_to(self, record: IconRecord) -> IconRecord:
        return IconRecord(self.name, self.svg, record.uid, self.hotspot, self.fallback, self.meta_extra)


@dataclass
class IconHistory:
    """Undo/redo states for one entry; edits sharing an edit group coalesce."""

    states: list[IconHistoryState]
    position: int = 0

    @classmethod
    def for_icon(cls, icon: IconRecord) -> IconHistory:
        return cls([IconHistoryState(icon.content())])

    @property
    def current(self) -> IconHistoryState:
        return self.states[self.position]

    @property
    def can_undo(self) -> bool:
        return self.position > 0

    @property
    def can_redo(self) -> bool:
        return self.position + 1 < len(self.states)

    def record(
        self,
        icon: IconRecord,
        *,
        edit_field: str,
        edit_group: int,
        cursor: tuple[int, int] = (0, 0),
        before_cursor: tuple[int, int] = (0, 0),
    ) -> bool:
        state = IconHistoryState(icon.content(), edit_field, cursor, before_cursor, edit_group)
        if state.content == self.current.content:
            return False

        had_redo = self.can_redo
        if had_redo:
            del self.states[self.position + 1:]

        if not had_redo and self.current.edit_group == edit_group:
            self.states[self.position] = replace(state, before_cursor=self.current.before_cursor)
        else:
            self.states.append(state)
            self.position += 1

        if self.position > 0 and self.current.content == self.states[self.position - 1].content:
            del self.states[self.position]
            self.position -= 1
        return True

    def undo(self) -> IconHistoryRestore | None:
        if not self.can_undo:
            return None
        undone = self.current
        self.position -= 1
        return IconHistoryRestore(*self.current.content, undone.edit_field, undone.before_cursor)

    def redo(self) -> IconHistoryRestore | None:
        if not self.can_redo:
            return None
        self.position += 1
        target = self.current
        return IconHistoryRestore(*target.content, target.edit_field, target.cursor)

    def reconcile_current(self, icon: IconRecord) -> None:
        """Re-point the current state at ``icon`` (e.g. after save normalization)."""
        normalized = replace(self.current, content=icon.content())
        self.states[self.position] = normalized
        while self.position > 0 and self.states[self.position - 1].content == normalized.content:
            del self.states[self.position]
            self.position -= 1
        while self.can_redo and self.states[self.position + 1].content == normalized.content:
            del self.states[self.position + 1]


# --- Text and SVG helpers (BuildIconsJS.py duplicates several verbatim) ------

def to_lf(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n")


def detect_newline(value: str) -> str:
    return "\r\n" if "\r\n" in value else "\n"


def line_number_at(value: str, index: int) -> int:
    return value.count("\n", 0, max(index, 0)) + 1


def normalize_name_live(value: str) -> str:
    text = str(value or "").lower()
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"[^a-z0-9-]+", "-", text)
    text = re.sub(r"-{2,}", "-", text)
    text = re.sub(r"^-+", "", text)
    return text


def normalize_name_final(value: str) -> str:
    return normalize_name_live(value).strip("-")


def normalize_svg_line(svg_text: str) -> str:
    text = str(svg_text or "").strip()
    text = re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", text, flags=re.IGNORECASE)
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = re.sub(r">\s+<", "><", text)
    text = re.sub(r"\s{2,}", " ", text)
    if re.fullmatch(r"<svg(?:\s[^<>]*)?/>", text):
        text = text[:-2].rstrip() + "></svg>"
    return text.strip()


def xml_local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def validate_svg_text(svg_text: str) -> tuple[bool, str, str]:
    svg = normalize_svg_line(svg_text)

    if not svg:
        return False, "SVG code is empty.", svg
    if not re.match(r"^<svg(?:\s|>)", svg, flags=re.IGNORECASE):
        return False, "SVG code must start with an <svg> element.", svg
    if not re.search(r"</svg>\s*$", svg, flags=re.IGNORECASE):
        return False, "SVG code must end with </svg>.", svg
    if "`" in svg or "${" in svg:
        return False, "SVG code cannot contain a backtick or ${ because ICONS_linked.js stores SVGs in a template literal.", svg
    if "\\" in svg:
        return False, "SVG code cannot contain a backslash because ICONS_linked.js stores SVGs in a template literal.", svg
    if ENGINE_SPLIT_RE.search(svg):
        return False, "SVG code cannot contain a sheet entry separator.", svg

    try:
        root = ElementTree.fromstring(svg)
    except ElementTree.ParseError as error:
        return False, f"SVG XML is invalid: {error}.", svg

    if root.tag not in ("svg", "{http://www.w3.org/2000/svg}svg"):
        return False, "The root element must be <svg>.", svg

    for element in root.iter():
        if xml_local_name(element.tag) in ("script", "foreignobject"):
            return False, "SVG code cannot contain script or foreignObject elements.", svg
        for attr_name in element.attrib:
            if xml_local_name(attr_name).startswith("on"):
                return False, "SVG code cannot contain inline event handler attributes.", svg

    return True, "", svg


def icon_sort_key(icon: IconRecord) -> tuple[int, str]:
    return (0 if icon.name[:1].isdigit() else 1, icon.name)


def sorted_icons(icons: Iterable[IconRecord]) -> list[IconRecord]:
    return sorted(icons, key=icon_sort_key)


def unique_icon_name(base: str, used: set[str]) -> str:
    name = base
    counter = 2
    while name in used:
        name = f"{base}-{counter}"
        counter += 1
    return name


def preview_svg(svg: str, color: str) -> str:
    return re.sub(r"currentcolor", color, svg, flags=re.IGNORECASE)


def parse_svg_number(value: str | None) -> float | None:
    if not value:
        return None
    text = value.strip()
    if text.endswith("%"):
        return None
    match = re.match(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", text)
    if not match:
        return None
    number = float(match.group(0))
    return number if math.isfinite(number) and number > 0 else None


def svg_artboard_size(svg: str, renderer: QSvgRenderer | None = None) -> tuple[float, float]:
    """Artboard size from viewBox, then width/height, then Qt's own size for the SVG.

    Without ``renderer`` one is built only when the SVG declares no size, so the
    preview, hotspot steppers and crosshair drag always agree on the artboard.
    """
    try:
        root = ElementTree.fromstring(svg)
    except ElementTree.ParseError:
        return (1.0, 1.0)

    view_box = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    if view_box:
        parts = [part for part in re.split(r"[\s,]+", view_box.strip()) if part]
        if len(parts) == 4:
            try:
                width = float(parts[2])
                height = float(parts[3])
            except ValueError:
                width = height = 0.0
            if all(math.isfinite(value) and value > 0 for value in (width, height)):
                return (width, height)

    width = parse_svg_number(root.attrib.get("width"))
    height = parse_svg_number(root.attrib.get("height"))
    if width and height:
        return (width, height)

    if renderer is None:
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if renderer.isValid():
        default_size = renderer.defaultSize()
        if default_size.isValid() and default_size.width() > 0 and default_size.height() > 0:
            return (float(default_size.width()), float(default_size.height()))

    return (1.0, 1.0)


def hotspot_limit(dimension: float) -> int:
    return max(1, min(MAX_HOTSPOT_COORDINATE, round(dimension)))


def read_svg_file(path: Path) -> str:
    """Read an .svg file as text, honouring UTF-8/UTF-16 byte-order marks."""
    data = Path(path).read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")


def strip_svg_prologue(text: str) -> str:
    """Drop the XML declaration, comments, PIs and DOCTYPE that precede the root element.

    Exported files (Illustrator, Inkscape, ...) start with these, and the sheet
    format needs the line to begin with ``<svg``.
    """
    text = text.lstrip("﻿")
    return text[SVG_PROLOGUE_RE.match(text).end():]


# --- Identity (editor-config comment) ----------------------------------------

def validate_identity_title(value: str) -> str:
    """Return an error message for a title value, or "" when it is valid."""
    if any(character in value for character in "\n\r\u2028\u2029"):
        return "Title must be a single line."
    text = value.strip()
    if not text:
        return "Title cannot be empty."
    if "*/" in text:
        return "Title cannot contain */ because it is stored inside a JavaScript comment."
    if len(text) > IDENTITY_TEXT_MAX_LENGTH:
        return f"Title must be {IDENTITY_TEXT_MAX_LENGTH} characters or fewer."
    return ""


def validate_identity_icon(svg_text: str) -> tuple[bool, str, str]:
    """Validate an identity icon. An empty icon is allowed and means "no icon"."""
    if not normalize_svg_line(svg_text):
        return True, "", ""
    ok, message, normalized = validate_svg_text(svg_text)
    if ok and "*/" in normalized:
        return False, "The icon SVG cannot contain */ because it is stored inside a JavaScript comment.", normalized
    return ok, message, normalized


def _compact_icon_number(number: str, rounded: bool) -> str:
    try:
        value = Decimal(number)
    except InvalidOperation:
        return number
    if value.adjusted() > 15:
        return number
    if value.adjusted() < -20:
        return "0" if rounded else number
    if rounded and value.as_tuple().exponent < -2:
        value = value.quantize(Decimal(".01"))
    if not value:
        return "0"
    fixed = format(value, "f")
    if "." in fixed:
        fixed = fixed.rstrip("0").rstrip(".")
        if abs(value) < 1:
            fixed = fixed.replace("0.", ".", 1)
    original = number.lstrip("+")
    return fixed if rounded or len(fixed) <= len(original) else original


def _compact_icon_numbers(value: str, rounded: bool, *, allow_units: bool = False) -> str:
    tokens = re.split(r"[\s,]+", value.strip())
    if allow_units:
        lengths = [ICON_LENGTH_RE.fullmatch(token) for token in tokens]
        if all(lengths):
            return " ".join(_compact_icon_number(match[1], rounded) + (match[2] or "") for match in lengths)
        return value
    if all(ICON_NUMBER_RE.fullmatch(token) for token in tokens):
        return " ".join(_compact_icon_number(token, rounded) for token in tokens)
    return value


def _compact_icon_path(value: str, rounded: bool) -> str:
    parts: list[str] = []
    command = ""
    count = 0
    index = 0
    while index < len(value):
        char = value[index]
        if char in " \t\r\n,":
            index += 1
            continue
        if char.lower() in ICON_PATH_ARITY:
            if command and (not count or count % ICON_PATH_ARITY[command]):
                return value
            parts.append(char)
            command = "" if char.lower() == "z" else char.lower()
            count = 0
            index += 1
            continue
        if not command:
            return value
        # Arc flags are single digits and can touch one another or the next number.
        if command == "a" and count % 7 in (3, 4):
            if char not in "01":
                return value
            number = char
            index += 1
        else:
            match = ICON_NUMBER_RE.match(value, index)
            if not match:
                return value
            number = _compact_icon_number(match.group(), rounded)
            index = match.end()
        if count and not number.startswith("-"):
            parts.append(" ")
        parts.append(number)
        count += 1
    if command and (not count or count % ICON_PATH_ARITY[command]):
        return value
    return "".join(parts)


def _compact_icon_attribute(name: str, value: str, rounded: bool) -> str:
    if name == "d":
        return _compact_icon_path(value, rounded)
    if name in ICON_NUMBER_LIST_ATTRS:
        return _compact_icon_numbers(value, rounded)
    if name in ICON_LENGTH_LIST_ATTRS:
        return _compact_icon_numbers(value, rounded, allow_units=True)
    if name in ICON_TRANSFORM_ATTRS:
        def transform(match: re.Match[str]) -> str:
            return f"{match[1]}({_compact_icon_numbers(match[2], rounded)})"

        return ICON_TRANSFORM_RE.sub(transform, value.strip())
    if name in ICON_NUMERIC_ATTRS:
        match = ICON_LENGTH_RE.fullmatch(value.strip())
        if match:
            return _compact_icon_number(match[1], rounded) + (match[2] or "")
    if name in ICON_PAINT_ATTRS and re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        color = value.lower()
        if color[1::2] == color[2::2]:
            return "#" + color[1::2]
    if name == "style" and not any(char in value for char in "'\"()\\/"):
        declarations = []
        for declaration in value.split(";"):
            key, separator, content = declaration.partition(":")
            if separator and key.strip() in ICON_STYLE_PROPERTIES:
                key = key.strip()
                declaration = key + separator + _compact_icon_attribute(key, content.strip(), rounded)
            if declaration.strip():
                declarations.append(declaration.strip())
        return ";".join(declarations)
    return value


def _icon_xml_text(value: str) -> str:
    # Preserve meaningful whitespace through the editor's single-line SVG storage.
    line = re.sub(r"[^\S ]| {2,}", lambda match: "".join(f"&#{ord(c)};" for c in match[0]), value)
    # Character references survive XML parsing and keep JS delimiters out of the sheet.
    return line.replace("*/", "*&#47;").replace("\\", "&#92;").replace("${", "&#36;{").replace("`", "&#96;")


def _serialize_program_icon(root: minidom.Element, *, rounded: bool, strip_ids: bool) -> str:
    def dropped(node: minidom.Element | minidom.Attr) -> bool:
        """Export metadata and editor-namespace markup that the icon never needs."""
        if node.namespaceURI and ICON_EDITOR_NAMESPACE_RE.match(node.namespaceURI):
            return True
        return (
            node.nodeType == Node.ELEMENT_NODE
            and node.namespaceURI in (None, SVG_NAMESPACE)
            and node.localName in ("metadata", "title", "desc")
        )

    # Namespace prefixes still used by the kept markup; other xmlns:* declarations go.
    used_prefixes: set[str] = set()
    pending = [root]
    while pending:
        node = pending.pop()
        if node.prefix:
            used_prefixes.add(node.prefix)
        used_prefixes.update(
            attr.prefix for attr in node.attributes.values()
            if attr.prefix and attr.prefix != "xmlns" and not dropped(attr)
        )
        pending.extend(
            child for child in node.childNodes if child.nodeType == Node.ELEMENT_NODE and not dropped(child)
        )

    def element_xml(element: minidom.Element, preserve_space: bool) -> str:
        if dropped(element):
            return ""
        svg_node = element.namespaceURI in (None, SVG_NAMESPACE)
        preserve_space = (
            preserve_space or not svg_node or element.localName in ("text", "tspan", "textPath", "style")
            or element.getAttribute("xml:space") == "preserve"
        )
        attrs = []
        for attr in element.attributes.values():
            if dropped(attr):
                continue
            if attr.prefix == "xmlns" and attr.localName not in used_prefixes:
                continue
            if attr.name == "id" and strip_ids:
                continue
            value = _compact_icon_attribute(attr.name, attr.value, rounded) if svg_node else attr.value
            attrs.append(f" {attr.name}={_icon_xml_text(quoteattr(value))}")
        opening = "<" + element.tagName + "".join(attrs)
        children = []
        for child in element.childNodes:
            if child.nodeType == Node.ELEMENT_NODE:
                children.append(element_xml(child, preserve_space))
            elif child.nodeType in (Node.TEXT_NODE, Node.CDATA_SECTION_NODE):
                if preserve_space or child.data.strip():
                    children.append(_icon_xml_text(escape(child.data)))
        content = "".join(children)
        if content or element is root:
            return f"{opening}>{content}</{element.tagName}>"
        return opening + "/>"

    return element_xml(root, False)


@lru_cache(maxsize=8)
def prepare_identity_icon(svg_text: str) -> tuple[bool, str, str]:
    """Optimize the program icon while preserving the editor's SVG storage contract."""
    original = svg_text.strip().lstrip("\ufeff").strip()
    if not original:
        return True, "", ""
    original_ok, original_message, normalized = validate_identity_icon(original)
    try:
        document = minidom.parseString(original)
    except ExpatError:
        return original_ok, original_message, normalized
    try:
        root = document.documentElement
        elements = [root, *root.getElementsByTagName("*")]
        # Keep IDs when styles, references or animation might use them.
        strip_ids = not any(
            node.localName in ("style", "set") or node.localName.startswith("animate")
            or any(attr.localName == "href" or "url" in attr.value.lower()
                   for attr in node.attributes.values())
            for node in elements
        )
        compact = _serialize_program_icon(root, rounded=False, strip_ids=strip_ids)
        ok, message, compact = validate_identity_icon(compact)
        if not ok:
            # Never reject a valid icon just because its compacted form is not.
            return (True, "", normalized) if original_ok else (ok, message, compact)
        if not _same_program_icon(original, compact):
            if original_ok:
                return True, "", normalized
            return False, "The icon SVG could not be safely compacted.", compact
        if original_ok and len(compact) > len(normalized) and _same_program_icon(original, normalized):
            compact = normalized
        rounded = _serialize_program_icon(root, rounded=True, strip_ids=strip_ids)
        rounded_ok, _, rounded = validate_identity_icon(rounded)
        if rounded_ok and len(rounded) <= len(compact) and _same_program_icon(compact, rounded, allow_rounding=True):
            compact = rounded
        return True, "", compact
    except RecursionError:
        if original_ok:
            return True, "", normalized
        return False, "The icon SVG is nested too deeply to compact.", original


def validate_identity(identity: EditorConfig, kind: SheetKind) -> str:
    message = validate_identity_title(identity.title)
    if message:
        return message
    if kind.has_icon:
        ok, message, normalized = validate_identity_icon(identity.header_icon_svg)
        if not ok:
            return message
        if normalized != identity.header_icon_svg:
            return "The icon SVG must be normalized to one line before it is saved."
    elif identity.header_icon_svg:
        return f"{kind.file_name} does not store an icon."
    return ""


@lru_cache(maxsize=None)
def config_pattern(spec: ConfigSpec) -> re.Pattern[str]:
    return re.compile(
        r"/\*\s*" + re.escape(spec.begin) + r"[ \t]*\r?\n"
        r"(?:(?P<body>.*?)\r?\n)?"
        + re.escape(spec.end) + r"[ \t]*\*/",
        re.DOTALL,
    )


def read_config_values(text: str, spec: ConfigSpec) -> dict[str, str] | None:
    """Known ``key: value`` lines of the config comment, or None when absent."""
    match = config_pattern(spec).search(text)
    if not match:
        return None
    values: dict[str, str] = {}
    for line in (match.group("body") or "").split("\n"):
        key, separator, value = line.partition(":")
        key = key.strip()
        if separator and key in spec.keys + LEGACY_TITLE_KEYS:
            values[key] = value.strip()
    return values


def legacy_config_title(values: dict[str, str], kind: SheetKind) -> str:
    for key in LEGACY_TITLE_KEYS:
        title = values.get(key, "")
        for label in (kind.window_label, kind.gallery_label, "Icon Gallery", "Linked SVG Icon Gallery"):
            if title == label:
                title = ""
                break
            if title.endswith(f" - {label}"):
                title = title.removesuffix(f" - {label}").rstrip()
                break
        if not validate_identity_title(title):
            return title
    return ""


def parse_identity(text: str, kind: SheetKind) -> EditorConfig:
    """Identity from a config region. Missing or bad values fall back silently."""
    values = read_config_values(text, kind.config) or {}
    title = values["title"] if "title" in values else legacy_config_title(values, kind)
    if validate_identity_title(title):
        title = ""
    header_icon_svg = ""
    if kind.has_icon:
        svg_value = values.get("header_icon_svg", "")
        if svg_value and "*/" not in svg_value:
            valid, _, normalized = validate_svg_text(svg_value)
            if valid:
                header_icon_svg = normalized
    return EditorConfig(title, header_icon_svg)


def _config_line(key: str, value: str) -> str:
    return f"{key}: {value}" if value else f"{key}:"


def config_block_text(kind: SheetKind, identity: EditorConfig, newline: str = "\n") -> str:
    lines = ["/* " + kind.config.begin]
    lines.extend(_config_line(key, identity.value(key)) for key in kind.config.keys)
    lines.append(kind.config.end + " */")
    return newline.join(lines)


def apply_identity(region: str, kind: SheetKind, identity: EditorConfig, newline: str, insert_at: int) -> str:
    """Write ``identity`` into the config comment inside ``region``.

    Preserve unchanged lines and replace legacy title fields when writing an
    identity change. Insert a new comment at ``insert_at`` if it is missing.
    """
    current = parse_identity(region, kind)
    if identity == current:
        return region

    if kind.has_icon and identity.header_icon_svg != current.header_icon_svg:
        identity = _prepare_icon_identity(identity)
        if identity == current:
            return region

    message = validate_identity(identity, kind)
    if message:
        raise IconFormatError(f"Cannot write the sheet identity: {message}")

    spec = kind.config
    match = config_pattern(spec).search(region)
    if match is None:
        block = config_block_text(kind, identity, newline)
        return region[:insert_at] + newline * 3 + block + region[insert_at:]

    changed = [key for key in spec.keys if identity.value(key) != current.value(key)]
    block = match.group(0)
    block_newline = "\r\n" if "\r\n" in block else "\n"
    body = match.group("body")
    original_lines = body.split(block_newline) if body else []
    values = read_config_values(block, spec) or {}
    has_title = "title" in values
    lines = []

    seen: set[str] = set()
    for line in original_lines:
        key, separator, _ = line.partition(":")
        key = key.strip()
        if separator and key in LEGACY_TITLE_KEYS:
            if has_title:
                continue
            key = "title"
            has_title = True
        elif not separator or key not in changed:
            lines.append(line)
            continue
        indent = line[: len(line) - len(line.lstrip())]
        lines.append(indent + _config_line(key, identity.value(key)))
        seen.add(key)

    for key in changed:
        if key in seen:
            continue
        # Insert after the nearest preceding known key so field order holds.
        order = spec.keys.index(key)
        position = 0
        for index, line in enumerate(lines):
            line_key, separator, _ = line.partition(":")
            line_key = line_key.strip()
            if separator and line_key in spec.keys and spec.keys.index(line_key) < order:
                position = index + 1
        lines.insert(position, _config_line(key, identity.value(key)))

    if body is not None:
        start, end = match.span("body")
        return region[:start] + block_newline.join(lines) + region[end:]

    end_token = match.start() + block.rfind(spec.end)
    return region[:end_token] + block_newline.join(lines) + block_newline + region[end_token:]


# --- Sheet readers and writers -----------------------------------------------

def _publish_new_file(temp_name: str, path: Path) -> None:
    if sys.platform == "win32":
        os.rename(temp_name, path)  # Windows rename fails if the destination exists.
    else:
        os.link(temp_name, path)
        os.unlink(temp_name)


def write_text_atomic(
    path: Path, content: str, *, must_not_exist: bool = False, expected_text: str | None = None
) -> None:
    """Write via a sibling temp file and os.replace so a crash never truncates ``path``."""
    path = Path(path)
    temp_fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with open(temp_fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if must_not_exist:
            _publish_new_file(temp_name, path)
        else:
            if expected_text is not None:
                try:
                    current = path.read_text(encoding="utf-8", newline="")
                except (FileNotFoundError, UnicodeDecodeError):
                    current = None
                if current != expected_text:
                    raise IconFormatError(
                        f"{path.name} changed on disk after it was loaded. Your edits are still in the editor."
                    )
            os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def copy_file_atomic(source: Path, target: Path, *, replace_existing: bool) -> None:
    write_bytes_atomic(target, Path(source).read_bytes(), replace_existing=replace_existing)


def write_bytes_atomic(target: Path, data: bytes, *, replace_existing: bool) -> None:
    target = Path(target)
    temp_fd, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with open(temp_fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if replace_existing:
            os.replace(temp_name, target)
        else:
            _publish_new_file(temp_name, target)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


class _SheetFile:
    """Shared reading, block parsing/serialization and atomic saving."""

    kind: SheetKind = ICON_KIND
    open_re: re.Pattern[str] = ICON_TEMPLATE_OPEN_RE

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.newline = "\n"

    def read_text(self) -> str:
        name = self.kind.file_name
        try:
            return self.path.read_text(encoding="utf-8", newline="")
        except FileNotFoundError as error:
            raise IconFormatError(f"{name} was not found in {self.path.parent}.") from error
        except UnicodeDecodeError as error:
            raise IconFormatError(f"{name} is not valid UTF-8 text.") from error
        except OSError as error:
            raise IconFormatError(f"Could not read {name}: {error.strerror or error}.") from error

    def _split_data(self, text: str) -> tuple[str, str, str]:
        open_match = self.open_re.search(text)
        if not open_match:
            raise IconFormatError(f"Could not find: const {self.kind.data_variable} = `")
        body_start = open_match.end()
        body_end = text.find(CLOSING_BACKTICK_MARKER, body_start)
        if body_end == -1:
            raise IconFormatError("Could not find the protected closing backtick marker.")
        return text[:body_start], text[body_start:body_end], text[body_end:]

    def parse_blocks(self, body: str) -> list[tuple[str, str]]:
        variable = self.kind.data_variable
        noun = self.kind.noun
        body_lf = to_lf(body)
        if not body_lf.startswith("\n"):
            raise IconFormatError(f"{variable} must start with a newline before the first {noun} block.")
        if not body_lf.strip():
            return []

        items: list[tuple[str, str]] = []
        names: set[str] = set()
        duplicates: set[str] = set()
        position = 1
        while position < len(body_lf):
            match = BLOCK_RE.match(body_lf, position)
            if not match:
                line = line_number_at(body_lf, position)
                raise IconFormatError(
                    f"{noun.capitalize()} block formatting does not match the required format near {variable} line {line}."
                )
            name = match.group("name")
            svg = match.group("svg")
            if ENGINE_SPLIT_RE.search(svg) or any(token in svg for token in ("`", "${", "\\")):
                raise IconFormatError(f'The SVG for "{name}" breaks the {variable} template format.')
            if name in names:
                duplicates.add(name)
            names.add(name)
            items.append((name, svg))
            position = match.end()

            if body_lf.startswith(BLOCK_SEPARATOR, position):
                position += len(BLOCK_SEPARATOR)
                continue
            if position == len(body_lf):
                break
            line = line_number_at(body_lf, position)
            raise IconFormatError(f"Expected exactly three blank lines after the SVG near {variable} line {line}.")

        if duplicates:
            raise IconFormatError(f"Duplicate {noun} names found: " + ", ".join(sorted(duplicates)))
        return items

    @staticmethod
    def serialize_body(records: list[IconRecord], newline: str) -> str:
        blocks = [
            f"/*\n{BAR}\n{record.name}\n{BAR}\n*/\n\n\t{record.svg}"
            for record in sorted_icons(records)
        ]
        body = ("\n" + BLOCK_SEPARATOR.join(blocks) + BLOCK_SEPARATOR) if blocks else "\n"
        return body.replace("\n", newline)

    def build_text(
        self, records: list[IconRecord], identity: EditorConfig | None = None, *, source_text: str | None = None
    ) -> str:
        raise NotImplementedError

    def load(self, *, source_text: str | None = None) -> tuple[list[IconRecord], EditorConfig]:
        raise NotImplementedError

    def load_icons(self) -> list[IconRecord]:
        return self.load()[0]

    def load_editor_config(self) -> EditorConfig:
        return self.load()[1]

    def save(
        self, records: list[IconRecord], identity: EditorConfig | None = None, *, expected_text: str | None = None
    ) -> str:
        """Atomically write ``records`` (and ``identity`` when given) into the sheet."""
        content = self.build_text(records, identity, source_text=expected_text)
        write_text_atomic(self.path, content, expected_text=expected_text)
        return content

    save_icons = save


def _region_before(text: str, marker: str) -> tuple[str, str]:
    match = re.search(r"(?m)^[ \t]*(?://[ \t]*)?" + re.escape(marker) + r"[ \t]*\r?$", text)
    if match is None:
        return text, ""
    return text[:match.start()], text[match.start():]


class LinkedIconsFile(_SheetFile):
    """Reader/writer for ICONS_linked.js: rawIconsData blocks plus identity."""

    kind = ICON_KIND
    open_re = ICON_TEMPLATE_OPEN_RE

    def split_file(self, text: str | None = None) -> tuple[str, str, str, str]:
        if text is None:
            text = self.read_text()
        newline = detect_newline(text)
        prefix, body, suffix = self._split_data(text)
        if not _region_before(suffix, ICON_ENGINE_MARKER)[1]:
            raise IconFormatError('The "SMART INJECTION ENGINE" marker was not found after the icon list.')
        self.newline = newline
        return prefix, body, suffix, newline

    def parse_body(self, body: str) -> list[IconRecord]:
        return [IconRecord(name, svg) for name, svg in self.parse_blocks(body)]

    def load(self, *, source_text: str | None = None) -> tuple[list[IconRecord], EditorConfig]:
        _, body, suffix, _ = self.split_file(source_text)
        config_region, _ = _region_before(suffix, ICON_ENGINE_MARKER)
        return self.parse_body(body), parse_identity(config_region, self.kind)

    def load_editor_config(self) -> EditorConfig:
        _, _, suffix, _ = self.split_file()
        return parse_identity(_region_before(suffix, ICON_ENGINE_MARKER)[0], self.kind)

    def build_text(
        self, records: list[IconRecord], identity: EditorConfig | None = None, *, source_text: str | None = None
    ) -> str:
        prefix, _, suffix, newline = self.split_file(source_text)
        if identity is not None:
            region, engine = _region_before(suffix, ICON_ENGINE_MARKER)
            region = apply_identity(region, self.kind, identity, newline, len(CLOSING_BACKTICK_MARKER))
            suffix = region + engine
        return prefix + self.serialize_body(records, newline) + suffix


def _json_value_str(value) -> str:
    """Serialize a parsed JSON value back into cursorMeta's compact style."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, dict):
        inner = ", ".join(f"{json.dumps(k)}: {_json_value_str(v)}" for k, v in value.items())
        return "{ " + inner + " }" if inner else "{}"
    if isinstance(value, list):
        return "[" + ", ".join(_json_value_str(v) for v in value) + "]"
    return json.dumps(value)


class LinkedCursorsFile(_SheetFile):
    """Reader/writer for CURSERS_linked.js.

    Rewrites two regions, the rawCursorData blocks and the cursorMeta object,
    always together and 1:1 aligned, and keeps everything else verbatim.
    """

    kind = CURSOR_KIND
    open_re = CURSOR_TEMPLATE_OPEN_RE

    def split_file(self, text: str | None = None) -> tuple[str, str, str, str, str, str]:
        if text is None:
            text = self.read_text()
        newline = detect_newline(text)
        prefix, body, suffix = self._split_data(text)

        region, engine = _region_before(suffix, CURSOR_ENGINE_MARKER)
        if not engine:
            raise IconFormatError('The "SMART CURSOR INJECTION ENGINE" marker was not found after the cursor list.')
        meta_match = CURSOR_META_OPEN_RE.search(region)
        if not meta_match:
            raise IconFormatError("Could not find the cursorMeta object after the cursor list.")
        _, object_end = self._decode_meta(region, meta_match.end())
        terminator = re.match(r"\s*;", region[object_end:])
        if terminator is None:
            raise IconFormatError("The cursorMeta declaration is missing its closing semicolon.")
        declaration_end = object_end + terminator.end()
        mid = suffix[: meta_match.start()]
        meta_text = suffix[meta_match.start():declaration_end]
        tail = suffix[declaration_end:]

        self.newline = newline
        return prefix, body, mid, meta_text, tail, newline

    def parse_body(self, body: str) -> list[tuple[str, str]]:
        return self.parse_blocks(body)

    @staticmethod
    def _decode_meta(text: str, start: int) -> tuple[dict, int]:
        def reject_constant(value: str):
            raise ValueError(f"{value} is not a JSON value")

        def unique_keys(pairs: list[tuple[str, object]]) -> dict:
            values = dict(pairs)
            if len(values) != len(pairs):
                raise ValueError("duplicate object key")
            return values

        try:
            data, end = json.JSONDecoder(
                parse_float=Decimal, parse_constant=reject_constant, object_pairs_hook=unique_keys
            ).raw_decode(text, start)
        except (ValueError, InvalidOperation, RecursionError) as error:
            raise IconFormatError(f"cursorMeta is not valid JSON: {error}.") from error
        if not isinstance(data, dict):
            raise IconFormatError("cursorMeta must be a JSON object.")
        return data, end

    @staticmethod
    def parse_meta(meta_text: str) -> dict:
        start = meta_text.find("{")
        if start < 0:
            raise IconFormatError("cursorMeta is not a valid object.")
        return LinkedCursorsFile._decode_meta(meta_text, start)[0]

    @staticmethod
    def records_from(blocks: list[tuple[str, str]], meta: dict) -> list[IconRecord]:
        records: list[IconRecord] = []
        for name, svg in blocks:
            entry = meta.get(name)
            entry = entry if isinstance(entry, dict) else {}
            hotspot = entry.get("hotspot")
            hotspot = hotspot if isinstance(hotspot, dict) else {}
            coordinates = []
            for axis in ("x", "y"):
                value = hotspot.get(axis)
                if type(value) is int and 0 <= value <= MAX_HOTSPOT_COORDINATE:
                    coordinates.append(value)
                else:
                    coordinates.append(0)
            fallback = entry.get("fallback")
            fallback = fallback if isinstance(fallback, str) and fallback else DEFAULT_CURSOR_FALLBACK
            extra = tuple(
                (key, _json_value_str(value))
                for key, value in entry.items()
                if key not in ("hotspot", "fallback")
            )
            hx, hy = coordinates
            records.append(IconRecord(name, svg, hotspot=(hx, hy), fallback=fallback, meta_extra=extra))
        return records

    def load(self, *, source_text: str | None = None) -> tuple[list[IconRecord], EditorConfig]:
        _, body, _, meta_text, tail, _ = self.split_file(source_text)
        records = self.records_from(self.parse_blocks(body), self.parse_meta(meta_text))
        return records, parse_identity(_region_before(tail, CURSOR_ENGINE_MARKER)[0], self.kind)

    def load_editor_config(self) -> EditorConfig:
        _, _, _, _, tail, _ = self.split_file()
        return parse_identity(_region_before(tail, CURSOR_ENGINE_MARKER)[0], self.kind)

    @staticmethod
    def _meta_entry(record: IconRecord) -> str:
        hx, hy = record.hotspot or (0, 0)
        fields = [
            f'"hotspot": {{ "x": {int(hx)}, "y": {int(hy)} }}',
            f'"fallback": {json.dumps(record.fallback or DEFAULT_CURSOR_FALLBACK)}',
        ]
        fields.extend(f"{json.dumps(key)}: {value}" for key, value in record.meta_extra)
        return "    " + json.dumps(record.name) + ": { " + ", ".join(fields) + " }"

    def serialize_meta(self, records: list[IconRecord], newline: str) -> str:
        entries = [self._meta_entry(record) for record in sorted_icons(records)]
        if entries:
            meta = "{\n" + ",\n".join(entries) + "\n}"
        else:
            meta = "{}"
        return meta.replace("\n", newline)

    def build_text(
        self, records: list[IconRecord], identity: EditorConfig | None = None, *, source_text: str | None = None
    ) -> str:
        prefix, _, mid, meta_text, tail, newline = self.split_file(source_text)
        if identity is not None:
            region, engine = _region_before(tail, CURSOR_ENGINE_MARKER)
            tail = apply_identity(region, self.kind, identity, newline, 0) + engine
        return (
            prefix
            + self.serialize_body(records, newline)
            + mid
            + meta_text[:meta_text.index("{")]
            + self.serialize_meta(records, newline)
            + meta_text[meta_text.rindex("}") + 1:]
            + tail
        )


def sheet_file_for(kind: SheetKind, path: Path) -> _SheetFile:
    return LinkedCursorsFile(path) if kind is CURSOR_KIND else LinkedIconsFile(path)


def load_identity_or_default(kind: SheetKind, path: Path) -> EditorConfig:
    try:
        return sheet_file_for(kind, path).load_editor_config()
    except IconFormatError:
        return kind.default_identity()


# --- Templates for brand-new sheets -----------------------------------------
# The icon prefix and engine are byte-identical to the production sheet (and to
# BuildIconsJS.py's TEMPLATE_PREFIX / TEMPLATE_ENGINE). The cursor engine
# is a generic one: the production cursor engine holds app-specific CSS rules.

ICON_TEMPLATE_PREFIX = r"""/* fileName: ICONS (linked).js */
//
// =========================================================================
// HOW TO ADD OR EDIT AN ICON (match this format EXACTLY):
// =========================================================================
// 1. Paste your raw <svg>...</svg> as a NEW block inside the backticks below.
// 2. Every icon block MUST look exactly like this (copy an existing one):
//
//        /*
//        =======================================
//        icon-name
//        =======================================
//        */
//
//        <TAB><svg ...>...</svg>
//
// 3. FORMAT RULES (do not deviate):
//    - The name sits between two '=' bars, wrapped in a /* ... */ comment.
//    - Leave exactly ONE blank line between the '=' label and the <svg> line.
//    - Indent the <svg> line with exactly ONE tab.
//    - Leave exactly THREE blank lines between an <svg> and the next label.
//    - Keep every <svg> on a single line.
// 4. ORDERING: keep ALL icons in alphabetical order by name. Names that begin
//    with a number go at the very TOP, before the alphabetical names.
// 5. The name becomes the id "icon-<name>". Reference it in HTML as:
//        <svg class="icon-svg"><use href="#icon-<name>"></use></svg>
// 6. DO NOT remove the backtick ( ` ) at the very top or very bottom of the list.
// 7. DO NOT edit anything below the "SMART INJECTION ENGINE" line.
// =========================================================================

const rawIconsData = `"""

ICON_TEMPLATE_ENGINE = r"""


// =========================================================================
// SMART INJECTION ENGINE
// Do not edit below this line.
// This script automatically reads your formatting above, extracts the names,
// and injects them as fully functional <symbol> tags so your UI can use them.
// =========================================================================
(() => {
    const masterSvg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    
    // Instead of display: none, use absolute positioning to hide it from the visual layout
    // but keep it in the DOM tree so that WebKit browsers parse the symbols properly.
    masterSvg.style.position = 'absolute';
    masterSvg.style.width = '0';
    masterSvg.style.height = '0';
    masterSvg.style.overflow = 'hidden';
    masterSvg.setAttribute('aria-hidden', 'true');
    
    // Split the raw string using the formatted comment blocks
    // This allows anywhere from 10 to 50 equal signs just in case of typos
    const parts = rawIconsData.split(/\/\*\s*={10,50}\s*([a-zA-Z0-9_-]+)\s*={10,50}\s*\*\//);
    
    for (let i = 1; i < parts.length; i += 2) {
        const iconName = parts[i].trim();
        const iconHTML = parts[i + 1];
        
        const tempDiv = document.createElement('div');
        tempDiv.innerHTML = iconHTML.trim();
        const parsedSvg = tempDiv.querySelector('svg');
        
        if (parsedSvg) {
            const symbol = document.createElementNS("http://www.w3.org/2000/svg", "symbol");
            symbol.id = 'icon-' + iconName;
            
            if (parsedSvg.hasAttribute('viewBox')) {
                symbol.setAttribute('viewBox', parsedSvg.getAttribute('viewBox'));
            } else {
                symbol.setAttribute('viewBox', '0 0 24 24'); // Fallback if missing
            }
            
            // Move all internal paths/groups over to the symbol
            while (parsedSvg.firstChild) {
                symbol.appendChild(parsedSvg.firstChild);
            }
            masterSvg.appendChild(symbol);
        }
    }
    
    document.body.insertAdjacentElement('afterbegin', masterSvg);
})();
"""

CURSOR_TEMPLATE_PREFIX = r"""/* fileName: custom-cursors.js */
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
// 7. USING A CURSOR: every cursor gets a CSS class named "cursor-<name>":
//        <div class="cursor-<name>">...</div>
//    or read the CSS cursor value directly: window.customCursors.get('<name>').
// 8. DYNAMIC CURSORS: add cursorMeta.rotationOrigin { "x": .., "y": .. } and call
//    window.customCursors.get('<name>', { angle }) to rotate artwork at runtime.
// 9. DO NOT remove the backtick ( ` ) at the top or bottom of rawCursorData.
// 10. DO NOT edit anything below the "SMART CURSOR INJECTION ENGINE" line.
// =========================================================================

const rawCursorData = `"""

CURSOR_TEMPLATE_META = r"""


// Keep this object valid JSON syntax so the Linked Cursor Editor can
// parse and update hotspots without touching raw SVG artwork.
const cursorMeta = {};"""

CURSOR_TEMPLATE_ENGINE = r"""


// =========================================================================
// SMART CURSOR INJECTION ENGINE
// Do not edit below this line.
// This protected script extracts the formatted SVG blocks, combines them with
// cursorMeta, and injects a "cursor-<name>" CSS class for every cursor.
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
        style.textContent = Object.keys(cursorSvgs)
            .map(name => `.cursor-${name}, .cursor-${name} * { cursor:${cursorFor(name)}; }`)
            .join('\n');
        if (!existingStyle) (document.head || document.documentElement).appendChild(style);
    };

    window.customCursors = {
        get: cursorFor,
        svg: svgFor,
        injectStyles: injectCursorStyles
    };

    injectCursorStyles();
})();
"""


def _prepare_icon_identity(identity: EditorConfig) -> EditorConfig:
    ok, message, icon = prepare_identity_icon(identity.header_icon_svg)
    if not ok:
        raise IconFormatError(f"Cannot write the sheet identity: {message}")
    return replace(identity, header_icon_svg=icon)


def new_icon_sheet_text(identity: EditorConfig) -> str:
    identity = _prepare_icon_identity(identity)
    message = validate_identity(identity, ICON_KIND)
    if message:
        raise IconFormatError(message)
    return (
        ICON_TEMPLATE_PREFIX
        + "\n"
        + CLOSING_BACKTICK_MARKER
        + "\n\n\n"
        + config_block_text(ICON_KIND, identity)
        + ICON_TEMPLATE_ENGINE
    )


def new_cursor_sheet_text(identity: EditorConfig) -> str:
    config = "\n".join(
        [
            "/* " + CURSOR_KIND.config.begin,
            "asset_type: cursor",
            _config_line("title", identity.title),
            "source_file: " + CURSOR_SHEET_NAME,
            "svg_data_variable: rawCursorData",
            "metadata_variable: cursorMeta",
            "hotspot_x_path: hotspot.x",
            "hotspot_y_path: hotspot.y",
            "fallback_path: fallback",
            CURSOR_KIND.config.end + " */",
        ]
    )
    return (
        CURSOR_TEMPLATE_PREFIX
        + "\n"
        + CLOSING_BACKTICK_MARKER
        + CURSOR_TEMPLATE_META
        + "\n\n\n"
        + config
        + CURSOR_TEMPLATE_ENGINE
    )


# --- Creating a new program folder -------------------------------------------

@dataclass(frozen=True)
class NewSheetRequest:
    folder: Path
    identity: EditorConfig
    with_cursors: bool


@dataclass
class NewProgramResult:
    folder: Path
    editor_path: Path
    created: list[Path] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def create_program_files(
    folder: Path,
    identity: EditorConfig,
    *,
    with_cursors: bool,
    editor_source: Path,
    replace_editor: bool = False,
) -> NewProgramResult:
    """Create a blank sheet (and optional cursor sheet) plus an editor copy in ``folder``.

    Existing sheets are never overwritten. The editor copy is replaced only when
    ``replace_editor`` is true.
    """
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise IconFormatError(f"The folder {folder} does not exist.")
    icon_path = folder / ICON_SHEET_NAME
    if icon_path.exists():
        raise IconFormatError(f"{folder} already has an {ICON_SHEET_NAME}.")

    editor_source = Path(editor_source).resolve()
    result = NewProgramResult(folder, folder / editor_source.name)

    target = result.editor_path
    created_sheets: dict[Path, str] = {}
    try:
        icon_text = new_icon_sheet_text(identity)
        write_text_atomic(icon_path, icon_text, must_not_exist=True)
        created_sheets[icon_path] = icon_text

        if with_cursors:
            cursor_path = folder / CURSOR_SHEET_NAME
            cursor_identity = EditorConfig(identity.title)
            cursor_text = new_cursor_sheet_text(cursor_identity)
            try:
                write_text_atomic(cursor_path, cursor_text, must_not_exist=True)
            except FileExistsError:
                result.notes.append(f"{CURSOR_SHEET_NAME} already exists there, so it was left unchanged.")
            else:
                created_sheets[cursor_path] = cursor_text

        if target.resolve() != editor_source:
            if target.exists() and not replace_editor:
                result.notes.append(f"{target.name} already exists there, so it was left unchanged.")
            else:
                try:
                    copy_file_atomic(editor_source, target, replace_existing=replace_editor)
                except FileExistsError:
                    result.notes.append(f"{target.name} already exists there, so it was left unchanged.")
                else:
                    result.created.append(target)
    except OSError as error:
        for path, content in reversed(created_sheets.items()):
            try:
                if path.read_text(encoding="utf-8", newline="") == content:
                    path.unlink()
            except (OSError, UnicodeDecodeError) as cleanup_error:
                error.add_note(f"Could not remove {path}: {cleanup_error}")
        raise
    result.created[:0] = created_sheets
    add_editor_shortcut(result, identity)
    return result


def _clean_file_title(title: str) -> str:
    return " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", title).split())[:SHORTCUT_TITLE_MAX_LENGTH].strip()


def _unreserved_file_stem(stem: str) -> str:
    return "_" + stem if stem.split(".")[0].rstrip().upper() in WINDOWS_RESERVED_FILE_NAMES else stem


def editor_shortcut_name(title: str, editor_name: str = "IconEditor.pyw") -> str:
    """Return a safe "<Title> - IconEditor (Shortcut).lnk" file name."""
    title, label = _clean_file_title(title), f"{Path(editor_name).stem} (Shortcut)"
    return _unreserved_file_stem(f"{title} - {label}" if title else label) + ".lnk"


def find_editor_shortcuts(folder: Path, editor_name: str = "IconEditor.pyw") -> list[Path]:
    """Return the "... <editor stem> (Shortcut).lnk" files in ``folder``, whatever title they carry."""
    ending = f"{Path(editor_name).stem} (Shortcut).lnk".casefold()
    try:
        return sorted(path for path in Path(folder).iterdir() if path.name.casefold().endswith(ending))
    except OSError:
        return []


def save_shortcut_icon(svg: str, name: str) -> tuple[Path, bool]:
    """Save ``svg`` as ``SHORTCUT_ICON_FOLDER/<name>.ico``; return (path, newly written).

    An identical existing .ico is reused. A different one is never replaced:
    the next free "<name> (2).ico", "(3)", ... is used instead.
    """
    data = svg_ico_bytes(svg)
    if data is None:
        raise IconFormatError("the icon could not be rendered")
    folder = Path(SHORTCUT_ICON_FOLDER)
    folder.mkdir(exist_ok=True)
    stem = _unreserved_file_stem(_clean_file_title(name) or DEFAULT_SHORTCUT_ICON_NAME)
    for number in range(1, 1000):
        path = folder / (f"{stem}.ico" if number == 1 else f"{stem} ({number}).ico")
        try:
            write_bytes_atomic(path, data, replace_existing=False)
            return path, True
        except FileExistsError:
            try:
                if path.read_bytes() == data:
                    return path, False
            except OSError:
                pass
    raise FileExistsError(f"{folder} has too many icons named {stem}.")


def add_editor_shortcut(result: NewProgramResult, identity: EditorConfig) -> None:
    """Add "<Title> - IconEditor (Shortcut).lnk" beside the editor copy.

    Its icon is the program icon (or ``DEFAULT_PROGRAM_ICON_SVG``) saved as an
    .ico in ``SHORTCUT_ICON_FOLDER``, because shortcuts cannot use SVG. Best
    effort on Windows only: when the folder already has an editor shortcut
    (any title), nothing is added, and any problem becomes a note, never
    undoing the new sheets.
    """
    if sys.platform != "win32" or not result.editor_path.is_file():
        return
    link_path = result.folder / editor_shortcut_name(identity.title, result.editor_path.name)
    existing = find_editor_shortcuts(result.folder, result.editor_path.name)
    if existing or link_path.exists():
        result.notes.append(f"{(existing or [link_path])[0].name} already exists there, so it was left unchanged.")
        return
    icon_path: Path | None = None
    icon_written = False
    try:
        if identity.header_icon_svg:
            icon_path, icon_written = save_shortcut_icon(identity.header_icon_svg, identity.title)
        else:
            icon_path, icon_written = save_shortcut_icon(DEFAULT_PROGRAM_ICON_SVG, DEFAULT_SHORTCUT_ICON_NAME)
    except (OSError, IconFormatError) as error:
        result.notes.append(
            f"The shortcut icon could not be saved in {SHORTCUT_ICON_FOLDER} ({error}), "
            "so the shortcut uses the standard icon."
        )
    try:
        create_windows_shortcut(
            link_path, result.editor_path, icon_path=icon_path, description=ICON_KIND.window_title(identity.title)
        )
    except OSError as error:
        if icon_written:
            try:
                icon_path.unlink()
            except OSError:
                pass
        result.notes.append(f"The editor shortcut could not be created ({error}).")
        return
    result.created += ([icon_path] if icon_written else []) + [link_path]


def create_windows_shortcut(
    link_path: Path, target: Path, *, icon_path: Path | None = None, description: str = ""
) -> None:
    """Write a new shell link to ``target`` (never replacing ``link_path``); raise OSError on failure."""
    link_path, target = Path(link_path), Path(target)
    temp_fd, temp_name = tempfile.mkstemp(prefix=link_path.name + ".", suffix=".tmp", dir=link_path.parent)
    os.close(temp_fd)
    try:
        _save_shell_link(temp_name, link_path, target, icon_path, description)
        _publish_new_file(temp_name, link_path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _save_shell_link(save_path: str, link_path: Path, target: Path, icon_path: Path | None, description: str) -> None:
    """Fill an IShellLinkW through its COM vtable (stdlib ctypes only) and save it to ``save_path``."""
    c_wstr, c_ptr = ctypes.c_wchar_p, ctypes.c_void_p

    def guid(text: str) -> ctypes.Array:
        return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)

    def method(index: int, *argtypes):  # HRESULT methods raise OSError when they fail
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, *argtypes)(index, f"vtable{index}")

    release = ctypes.WINFUNCTYPE(ctypes.c_ulong)(2, "Release")
    ole32 = ctypes.WinDLL("ole32")
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoCreateInstance.restype = ctypes.HRESULT
    initialized = ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
    if initialized < 0 and initialized != ctypes.c_long(0x80010106).value:  # RPC_E_CHANGED_MODE is usable
        raise ctypes.WinError(initialized)
    link, persist = c_ptr(), c_ptr()
    try:
        ole32.CoCreateInstance(
            ctypes.byref(guid("00021401-0000-0000-C000-000000000046")),  # CLSID_ShellLink
            None,
            1,  # CLSCTX_INPROC_SERVER
            ctypes.byref(guid("000214F9-0000-0000-C000-000000000046")),  # IID_IShellLinkW
            ctypes.byref(link),
        )
        method(20, c_wstr)(link, str(target))  # SetPath
        method(9, c_wstr)(link, str(target.parent))  # SetWorkingDirectory
        method(7, c_wstr)(link, description)  # SetDescription
        if icon_path is not None:
            method(17, c_wstr, ctypes.c_int)(link, str(icon_path), 0)  # SetIconLocation
        method(18, c_wstr, ctypes.c_uint32)(link, str(link_path), 0)  # SetRelativePath: survives moving both
        iid_persist_file = guid("0000010B-0000-0000-C000-000000000046")
        method(0, c_ptr, c_ptr)(link, ctypes.byref(iid_persist_file), ctypes.byref(persist))  # QueryInterface
        method(6, c_wstr, ctypes.c_int)(persist, save_path, 1)  # IPersistFile::Save
    finally:
        if persist:
            release(persist)
        if link:
            release(link)
        if initialized >= 0:
            ole32.CoUninitialize()


# --- Per-program identity for single instance and the taskbar ---------------

def program_digest(icon_sheet_path: Path) -> str:
    identity_path = os.path.normcase(str(Path(icon_sheet_path).resolve()))
    return hashlib.sha256(identity_path.encode("utf-8")).hexdigest()[:16]


def single_instance_names(source_path: Path) -> tuple[str, str]:
    digest = program_digest(source_path)
    return (
        f"{SINGLE_INSTANCE_SERVER_PREFIX}-{digest}",
        f"{WINDOWS_MUTEX_NAME_PREFIX}.{digest}",
    )


def windows_app_user_model_id(source_path: Path) -> str:
    return f"{WINDOWS_APP_USER_MODEL_ID_PREFIX}.{program_digest(source_path)}"


def set_windows_app_user_model_id(app_id: str) -> None:
    """Give each program folder its own taskbar button, title and icon."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(app_id))
    except (AttributeError, OSError):
        pass


def launch_editor_process(editor_path: Path) -> subprocess.Popen:
    """Start another program folder's editor as its own process and window."""
    editor_path = Path(editor_path)
    interpreter = Path(sys.executable)
    creation_flags = 0
    if sys.platform == "win32":
        windowed = interpreter.with_name("pythonw.exe")
        if windowed.exists():
            interpreter = windowed
        creation_flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
        except (AttributeError, OSError):
            pass
    return subprocess.Popen(
        [str(interpreter), str(editor_path)],
        cwd=str(editor_path.parent),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=creation_flags,
    )


# =============================================================================
# 3. Qt rendering helpers and widgets
# =============================================================================

def screen_ratio(widget: QWidget | None = None) -> float:
    if widget is not None:
        return max(1.0, float(widget.devicePixelRatioF()))
    screen = QGuiApplication.primaryScreen()
    return max(1.0, float(screen.devicePixelRatio()) if screen else 1.0)


def transparent_pixmap(side: int, ratio: float) -> QPixmap:
    pixmap = QPixmap(max(1, round(side * ratio)), max(1, round(side * ratio)))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    return pixmap


def repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def fit_rect_to_aspect(bounds: QRectF, width: float, height: float) -> QRectF:
    if width <= 0 or height <= 0:
        width = height = 1.0
    aspect = width / height
    bounds_aspect = bounds.width() / bounds.height() if bounds.height() else 1.0
    if aspect >= bounds_aspect:
        fitted_width = bounds.width()
        fitted_height = fitted_width / aspect
    else:
        fitted_height = bounds.height()
        fitted_width = fitted_height * aspect
    return QRectF(
        bounds.x() + (bounds.width() - fitted_width) / 2,
        bounds.y() + (bounds.height() - fitted_height) / 2,
        fitted_width,
        fitted_height,
    )


def svg_artboard_preview_geometry(
    svg: str,
    side: int,
    renderer: QSvgRenderer | None = None,
) -> tuple[QRectF, float, float]:
    """Return the rendered artboard rectangle and its source dimensions."""
    margin = max(4, side // 10)
    bounds = QRectF(margin, margin, side - margin * 2, side - margin * 2)
    board_width, board_height = svg_artboard_size(svg, renderer)
    return fit_rect_to_aspect(bounds, board_width, board_height), board_width, board_height


def render_icon_pixmap(svg: str, side: int, ratio: float, color: str | None = None) -> QPixmap | None:
    """Render ``svg`` fitted (aspect-correct) into a transparent square."""
    source = preview_svg(svg, color) if color else svg
    renderer = QSvgRenderer(QByteArray(source.encode("utf-8")))
    if not renderer.isValid():
        return None
    pixmap = transparent_pixmap(side, ratio)
    width, height = svg_artboard_size(svg, renderer)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    renderer.render(painter, fit_rect_to_aspect(QRectF(0, 0, side, side), width, height))
    painter.end()
    return pixmap


def _same_program_icon(before: str, after: str, *, allow_rounding: bool = False) -> bool:
    if before == after:
        return True
    if not isinstance(QGuiApplication.instance(), QGuiApplication) and re.search(r"<(?:[\w.-]+:)?text\b", before):
        return False
    original, candidate = (QSvgRenderer(QByteArray(svg.encode("utf-8"))) for svg in (before, after))
    if not original.isValid() or not candidate.isValid():
        return False
    if original.animated() or candidate.animated():
        return False

    def render(renderer: QSvgRenderer, svg: str, side: int) -> bytes:
        image = QImage(side, side, QImage.Format.Format_RGBA8888_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        width, height = svg_artboard_size(svg, renderer)
        renderer.render(painter, fit_rect_to_aspect(QRectF(0, 0, side, side), width, height))
        painter.end()
        return bytes(image.constBits())

    for side in (16, HEADER_LOGO_SIZE, PICKER_PREVIEW_SIDE, 128, 256):
        first, second = render(original, before, side), render(candidate, after, side)
        if first == second:
            continue
        if not allow_rounding:
            return False
        # Accept minor antialiasing changes but retain features that rely on extra precision.
        if not any(first) or not any(second):
            return False
        differences = [abs(left - right) for left, right in zip(first, second)]
        if max(differences) > 64 or sum(change > 16 for change in differences) > len(differences) // 100:
            return False
    return True


def build_svg_icon(svg: str) -> QIcon:
    icon = QIcon()
    if not svg:
        return icon
    for side in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256):
        pixmap = render_icon_pixmap(svg, side, 1.0)
        if pixmap is None:
            return QIcon()
        icon.addPixmap(pixmap)
    return icon


def svg_ico_bytes(svg: str, sizes: Iterable[int] = SHORTCUT_ICON_SIZES) -> bytes | None:
    """Encode ``svg`` as a multi-size Windows .ico: 32-bit DIBs, PNG from 256 px up."""
    if not svg:
        return None
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not renderer.isValid():
        return None
    width, height = svg_artboard_size(svg, renderer)
    images: list[tuple[int, bytes]] = []
    for side in sizes:
        image = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        renderer.render(painter, fit_rect_to_aspect(QRectF(0, 0, side, side), width, height))
        painter.end()
        image = image.convertToFormat(QImage.Format.Format_ARGB32)  # ICO wants straight alpha, BGRA order
        if side >= 256:
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            if not image.save(buffer, "PNG"):
                return None
            data = buffer.data().data()
        else:
            pixels, stride = bytes(image.constBits()), image.bytesPerLine()
            rows = b"".join(pixels[y * stride:y * stride + side * 4] for y in reversed(range(side)))
            mask = bytes((side + 31) // 32 * 4 * side)  # all-zero AND mask; alpha does the masking
            data = struct.pack("<IiiHHIIiiII", 40, side, side * 2, 1, 32, 0, len(rows) + len(mask), 0, 0, 0, 0)
            data += rows + mask
        images.append((side, data))
    offset = 6 + 16 * len(images)
    entries = []
    for side, data in images:
        entries.append(struct.pack("<BBBBHHII", side % 256, side % 256, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
    return struct.pack("<HHH", 0, 1, len(images)) + b"".join(entries) + b"".join(data for _, data in images)


def draw_hotspot_marker(painter: QPainter, cx: float, cy: float, scale: float = 1.0) -> None:
    """Paint a thin red crosshair at (cx, cy).

    Four hairline arms form a plus whose center is left open, with a small dot
    marking the exact hotspot pixel so the coordinate and the artwork beneath
    it both stay visible.
    """
    arm_start = HOTSPOT_MARKER_ARM_START * scale
    arm_end = HOTSPOT_MARKER_ARM_END * scale
    dot_radius = HOTSPOT_MARKER_DOT_RADIUS * scale
    accent = QColor(HOTSPOT_MARKER_COLOR)

    painter.save()
    pen = QPen(accent, HOTSPOT_MARKER_LINE_WIDTH * scale)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for dx, dy in ((-1.0, 0.0), (1.0, 0.0), (0.0, -1.0), (0.0, 1.0)):
        painter.drawLine(
            QPointF(cx + dx * arm_start, cy + dy * arm_start),
            QPointF(cx + dx * arm_end, cy + dy * arm_end),
        )
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(accent)
    painter.drawEllipse(QPointF(cx, cy), dot_radius, dot_radius)
    painter.restore()


def _draw_render_failure(pixmap: QPixmap, side: int) -> QPixmap:
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QColor("#ff6b61"))
    painter.setFont(QFont("Segoe UI", max(8, side // 6), QFont.Weight.DemiBold))
    painter.drawText(QRectF(0, 0, side, side), Qt.AlignmentFlag.AlignCenter, "!")
    painter.end()
    return pixmap


def render_svg_artboard_pixmap(
    svg: str,
    side: int,
    color: str = "#9b9ba3",
    hotspot: tuple[float, float] | None = None,
    ratio: float | None = None,
) -> QPixmap:
    """Large editor preview: artwork fitted to its artboard plus a thin border."""
    ratio = ratio or screen_ratio()
    pixmap = transparent_pixmap(side, ratio)
    renderer = QSvgRenderer(QByteArray(preview_svg(svg, color).encode("utf-8")))
    if not renderer.isValid():
        return _draw_render_failure(pixmap, side)

    artboard_rect, board_width, board_height = svg_artboard_preview_geometry(svg, side, renderer)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    renderer.render(painter, artboard_rect)
    painter.setPen(QPen(QColor("#5d5d68"), 1.2))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(artboard_rect.adjusted(0.5, 0.5, -0.5, -0.5))

    if hotspot is not None and board_width > 0 and board_height > 0:
        marker_x = artboard_rect.x() + (hotspot[0] / board_width) * artboard_rect.width()
        marker_y = artboard_rect.y() + (hotspot[1] / board_height) * artboard_rect.height()
        draw_hotspot_marker(painter, marker_x, marker_y, max(1.0, side / 178.0))
    painter.end()
    return pixmap


def render_invalid_pixmap(side: int, text: str = "Invalid", ratio: float | None = None) -> QPixmap:
    pixmap = transparent_pixmap(side, ratio or screen_ratio())
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setPen(QPen(QColor("#ff6b61"), 2))
    painter.setBrush(QColor(255, 107, 97, 20))
    rect = QRectF(8, 8, side - 16, side - 16)
    painter.drawRoundedRect(rect, 14, 14)
    painter.setFont(QFont("Segoe UI", max(8, side // 11), QFont.Weight.DemiBold))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
    painter.end()
    return pixmap


def render_placeholder_pixmap(side: int, text: str, ratio: float | None = None) -> QPixmap:
    pixmap = transparent_pixmap(side, ratio or screen_ratio())
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    pen = QPen(QColor("#4a4a54"), 1.2)
    pen.setStyle(Qt.PenStyle.DashLine)
    pen.setDashPattern([3, 3])
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    rect = QRectF(6, 6, side - 12, side - 12)
    painter.drawRoundedRect(rect, 10, 10)
    painter.setPen(QColor("#6b6b75"))
    painter.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
    painter.end()
    return pixmap


def draw_invalid_badge(painter: QPainter, tile_width: float, icon_rect: QRectF, bottom_limit: float) -> None:
    """Gallery tile warning badge for entries whose SVG is invalid."""
    icon_side = icon_rect.width()
    badge_side = min(icon_side * 1.14, tile_width - 14, bottom_limit - 12)
    badge_rect = QRectF(
        (tile_width - badge_side) / 2,
        icon_rect.center().y() - badge_side / 2,
        badge_side,
        badge_side,
    )
    if badge_rect.top() < 6:
        badge_rect.moveTop(6)
    if badge_rect.bottom() > bottom_limit - 6:
        badge_rect.moveBottom(bottom_limit - 6)
    badge_radius = max(7, round(badge_side * 0.14))
    painter.setPen(QPen(QColor("#ff6b61"), max(1.4, icon_side * 0.045)))
    painter.setBrush(QColor("#3a2024"))
    painter.drawRoundedRect(badge_rect, badge_radius, badge_radius)

    center = badge_rect.center()
    triangle_width = badge_side * 0.72
    triangle_height = badge_side * 0.66
    painter.setPen(QPen(QColor("#ff6b61"), max(1.3, badge_side * 0.035)))
    painter.setBrush(QColor("#ffb13b"))
    painter.drawPolygon(
        QPolygonF(
            [
                QPointF(center.x(), center.y() - triangle_height * 0.50),
                QPointF(center.x() + triangle_width * 0.50, center.y() + triangle_height * 0.42),
                QPointF(center.x() - triangle_width * 0.50, center.y() + triangle_height * 0.42),
            ]
        )
    )
    stem_width = max(3.0, badge_side * 0.09)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#391416"))
    painter.drawRoundedRect(
        QRectF(center.x() - stem_width / 2, center.y() - triangle_height * 0.18, stem_width, triangle_height * 0.34),
        stem_width / 2,
        stem_width / 2,
    )
    dot_size = stem_width * 1.18
    painter.drawEllipse(QRectF(center.x() - dot_size / 2, center.y() + triangle_height * 0.25, dot_size, dot_size))


def draw_control_chevron(
    painter: QPainter,
    center_x: float,
    center_y: float,
    direction: int,
    color: QColor,
    half_width: float = 3.2,
    depth: float = 1.8,
) -> None:
    """Draw a crisp up/down control chevron without relying on platform glyphs."""
    pen = QPen(color, 1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolyline(
        QPolygonF(
            [
                QPointF(center_x - half_width, center_y - depth * direction),
                QPointF(center_x, center_y + depth * direction),
                QPointF(center_x + half_width, center_y - depth * direction),
            ]
        )
    )


def monospace_font(point_size: int = 10) -> QFont:
    font = QFont("Cascadia Mono")
    if not font.exactMatch():
        font = QFont("Consolas")
    font.setPointSize(point_size)
    return font


# --- Scrollbars and overlays -------------------------------------------------

class PolishedScrollBar(QScrollBar):
    THICKNESS = 10
    HANDLE_THICKNESS = 6
    BUTTON_LENGTH = 18
    MIN_HANDLE_LENGTH = 44

    def __init__(self, orientation: Qt.Orientation, parent: QWidget | None = None, background: str = "#202024") -> None:
        super().__init__(orientation, parent)
        self._background = QColor(background)
        self.setObjectName("PolishedScrollBar")
        self.setMouseTracking(True)
        self.setAutoFillBackground(False)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        if self.orientation() == Qt.Orientation.Vertical:
            return QSize(self.THICKNESS, 92)
        return QSize(92, self.THICKNESS)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        return self.sizeHint()

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().mouseReleaseEvent(event)
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().mouseMoveEvent(event)
        self.update()

    def sliderChange(self, change) -> None:  # noqa: N802 - Qt method name
        super().sliderChange(change)
        self.update()

    def _handle_rect(self) -> QRectF:
        vertical = self.orientation() == Qt.Orientation.Vertical
        length = self.height() if vertical else self.width()
        breadth = self.width() if vertical else self.height()
        available = max(1, length - self.BUTTON_LENGTH * 2)

        if self.maximum() <= self.minimum():
            handle_length = available
            handle_start = self.BUTTON_LENGTH
        else:
            handle_length = max(
                self.MIN_HANDLE_LENGTH,
                round(available * self.pageStep() / (self.maximum() - self.minimum() + self.pageStep())),
            )
            handle_length = min(handle_length, available)
            travel = max(1, available - handle_length)
            ratio = (self.value() - self.minimum()) / max(1, self.maximum() - self.minimum())
            handle_start = self.BUTTON_LENGTH + round(travel * ratio)

        cross_start = (breadth - self.HANDLE_THICKNESS) / 2
        if vertical:
            return QRectF(cross_start, handle_start, self.HANDLE_THICKNESS, handle_length)
        return QRectF(handle_start, cross_start, handle_length, self.HANDLE_THICKNESS)

    def _accent_color(self) -> QColor:
        if self.isSliderDown():
            return QColor("#0a6fd6")
        if self.underMouse():
            return QColor("#5a5a66")
        return QColor("#494954")

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        del event
        if self.maximum() <= self.minimum():
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), self._background)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._accent_color())
        radius = self.HANDLE_THICKNESS / 2
        painter.drawRoundedRect(self._handle_rect(), radius, radius)

        cx = self.width() / 2
        cy = self.height() / 2
        half = 4  # arrow half-width
        depth = 6  # arrow height
        if self.orientation() == Qt.Orientation.Vertical:
            bottom = self.height() - 4
            painter.drawPolygon(QPolygonF([QPointF(cx, 4), QPointF(cx - half, 4 + depth), QPointF(cx + half, 4 + depth)]))
            painter.drawPolygon(QPolygonF([QPointF(cx, bottom), QPointF(cx - half, bottom - depth), QPointF(cx + half, bottom - depth)]))
        else:
            right = self.width() - 4
            painter.drawPolygon(QPolygonF([QPointF(4, cy), QPointF(4 + depth, cy - half), QPointF(4 + depth, cy + half)]))
            painter.drawPolygon(QPolygonF([QPointF(right, cy), QPointF(right - depth, cy - half), QPointF(right - depth, cy + half)]))
        painter.end()


def install_polished_scrollbars(widget, background: str = "#202024") -> None:
    widget.setVerticalScrollBar(PolishedScrollBar(Qt.Orientation.Vertical, widget, background))
    widget.setHorizontalScrollBar(PolishedScrollBar(Qt.Orientation.Horizontal, widget, background))


def lerp_color(start: QColor, end: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        int(start.red() + (end.red() - start.red()) * t),
        int(start.green() + (end.green() - start.green()) * t),
        int(start.blue() + (end.blue() - start.blue()) * t),
    )


class ConfirmationFlashOverlay(QWidget):
    """Colored ring drawn over a text editor to confirm Copy/Paste/Clear."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._color: QColor | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.hide()

    def set_color(self, color: QColor) -> None:
        self._color = QColor(color)
        self.show()
        self.update()

    def clear_color(self) -> None:
        self._color = None
        self.hide()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        del event
        if self._color is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self._color, CONFIRMATION_FLASH_RING_WIDTH))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        inset = CONFIRMATION_FLASH_RING_WIDTH / 2
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(inset, inset, -inset, -inset),
            CONFIRMATION_FLASH_RING_RADIUS,
            CONFIRMATION_FLASH_RING_RADIUS,
        )
        painter.end()


class FlashTextEdit(QTextEdit):
    """SVG code editor that can flash a confirmation ring (fade in, hold, fade out)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._flash = ConfirmationFlashOverlay(self)
        self._flash_base = QColor(CONFIRMATION_FLASH_DEFAULT_COLOR)
        self._flash_target = QColor(CONFIRMATION_FLASH_DEFAULT_COLOR)
        self._flash_animation = QVariantAnimation(self)
        self._flash_animation.setStartValue(0.0)
        self._flash_animation.setEndValue(float(CONFIRMATION_FLASH_DURATION_MS))
        self._flash_animation.setDuration(CONFIRMATION_FLASH_DURATION_MS)
        self._flash_animation.valueChanged.connect(self._on_flash_step)
        self._flash_animation.finished.connect(self._flash.clear_color)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().resizeEvent(event)
        self._flash.setGeometry(self.rect())
        self._flash.raise_()

    def show_confirmation_flash(self, color: str) -> None:
        self._flash_animation.stop()
        self._flash_target = QColor(color)
        self._flash.setGeometry(self.rect())
        self._flash.raise_()
        self._flash.set_color(self._flash_base)
        self._flash_animation.start()

    def _on_flash_step(self, elapsed) -> None:
        elapsed = float(elapsed)
        if elapsed <= CONFIRMATION_FLASH_FADE_IN_MS:
            t = elapsed / CONFIRMATION_FLASH_FADE_IN_MS
        elif elapsed <= CONFIRMATION_FLASH_FADE_IN_MS + CONFIRMATION_FLASH_HOLD_MS:
            t = 1.0
        else:
            t = 1.0 - (elapsed - CONFIRMATION_FLASH_FADE_IN_MS - CONFIRMATION_FLASH_HOLD_MS) / CONFIRMATION_FLASH_FADE_OUT_MS
        self._flash.set_color(lerp_color(self._flash_base, self._flash_target, t))


class GalleryDropOverlay(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.hide()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.fillRect(self.rect(), QColor(20, 20, 24, 140))

        painter.setBrush(QColor(10, 132, 255, 15))
        pen = QPen(QColor("#0a84ff"), 2)
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setDashPattern([6, 4])
        painter.setPen(pen)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(16, 16, -16, -16), 16, 16)

        cx = self.width() / 2
        cy = self.height() / 2
        glyph_pen = QPen(QColor("#0a84ff"), 2.4)
        glyph_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        glyph_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(glyph_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        top = cy - 58
        painter.drawLine(QPointF(cx, top), QPointF(cx, top + 26))
        painter.drawPolyline(QPolygonF([QPointF(cx - 9, top + 15), QPointF(cx, top + 26), QPointF(cx + 9, top + 15)]))
        painter.drawPolyline(
            QPolygonF([QPointF(cx - 18, top + 22), QPointF(cx - 18, top + 34), QPointF(cx + 18, top + 34), QPointF(cx + 18, top + 22)])
        )

        painter.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
        painter.setPen(QColor("#d8ebff"))
        painter.drawText(QRectF(0, cy - 4, self.width(), 28), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "Drop SVG files to add them")
        painter.setFont(QFont("Segoe UI", 10))
        painter.setPen(QColor("#76767f"))
        painter.drawText(QRectF(0, cy + 26, self.width(), 22), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "Non-SVG files are ignored")
        painter.end()


# --- Cursor metadata controls ------------------------------------------------

class HotspotSpinBox(QSpinBox):
    """Hotspot stepper with deterministic high-DPI up/down indicators."""

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        active = QColor("#b8b8c2")
        inactive = QColor("#55555e")
        enabled = self.isEnabled()
        center_x = self.width() - 9.0
        up_color = active if enabled and self.value() < self.maximum() else inactive
        down_color = active if enabled and self.value() > self.minimum() else inactive
        draw_control_chevron(painter, center_x, self.height() * 0.29, -1, up_color, 2.8, 1.5)
        draw_control_chevron(painter, center_x, self.height() * 0.71, 1, down_color, 2.8, 1.5)
        painter.end()


class FallbackCombo(QComboBox):
    """Editable fallback selector with a deterministic dropdown indicator."""

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#a9a9b3") if self.isEnabled() else QColor("#55555e")
        draw_control_chevron(painter, self.width() - 14.0, self.height() / 2, 1, color, 3.5, 1.9)
        painter.end()


class HotspotPreview(QLabel):
    """Large preview that supports dragging the hotspot crosshair directly.

    Its size hints are fixed, so the rendered pixmap never feeds back into the
    layout; ``preview_side`` tells the window how large to render for the space
    the label actually has.
    """

    dragStarted = Signal()
    hotspotDragged = Signal(int, int)
    dragFinished = Signal()
    resized = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._artboard_rect: QRectF | None = None
        self._board_width = 0.0
        self._board_height = 0.0
        self._hotspot: tuple[int, int] | None = None
        self._dragging = False
        self._drag_offset = QPointF()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        return QSize(PREVIEW_PIXMAP_SIDE, PREVIEW_PIXMAP_SIDE)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        return QSize(PREVIEW_MIN_HEIGHT, PREVIEW_MIN_HEIGHT)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().resizeEvent(event)
        self.resized.emit()

    def preview_side(self) -> int:
        """Largest pixmap side, up to PREVIEW_PIXMAP_SIDE, whose artboard fits the label.

        The artboard leaves a transparent margin (see svg_artboard_preview_geometry)
        that may be cropped, but the artboard and its border never are.
        """
        room = min(self.contentsRect().width(), self.contentsRect().height())
        side = PREVIEW_PIXMAP_SIDE
        while side > 32 and side - 2 * max(4, side // 10) > room:
            side -= 2
        return side

    def set_hotspot_geometry(self, artboard_rect: QRectF, board_width: float, board_height: float, hotspot: tuple[int, int]) -> None:
        self._artboard_rect = QRectF(artboard_rect)
        self._board_width = max(1.0, board_width)
        self._board_height = max(1.0, board_height)
        self._hotspot = hotspot

    def clear_hotspot_geometry(self) -> None:
        was_dragging = self._dragging
        self._artboard_rect = None
        self._board_width = self._board_height = 0.0
        self._hotspot = None
        self._dragging = False
        if was_dragging:
            self.dragFinished.emit()

    def _pixmap_origin(self) -> QPointF | None:
        pixmap = self.pixmap()
        if pixmap is None or pixmap.isNull():
            return None
        ratio = max(1.0, pixmap.devicePixelRatio())
        contents = self.contentsRect()
        return QPointF(
            contents.x() + (contents.width() - pixmap.width() / ratio) / 2,
            contents.y() + (contents.height() - pixmap.height() / ratio) / 2,
        )

    def _marker_widget_position(self) -> QPointF | None:
        origin = self._pixmap_origin()
        artboard = self._artboard_rect
        hotspot = self._hotspot
        if origin is None or artboard is None or hotspot is None:
            return None
        return origin + QPointF(
            artboard.x() + (hotspot[0] / self._board_width) * artboard.width(),
            artboard.y() + (hotspot[1] / self._board_height) * artboard.height(),
        )

    def _hotspot_at_widget_position(self, position: QPointF) -> tuple[int, int] | None:
        origin = self._pixmap_origin()
        artboard = self._artboard_rect
        if origin is None or artboard is None or artboard.width() <= 0 or artboard.height() <= 0:
            return None
        local = position - origin
        x = min(max(local.x(), artboard.left()), artboard.right())
        y = min(max(local.y(), artboard.top()), artboard.bottom())
        hotspot_x = int(((x - artboard.left()) / artboard.width()) * self._board_width + 0.5)
        hotspot_y = int(((y - artboard.top()) / artboard.height()) * self._board_height + 0.5)
        return (
            max(0, min(hotspot_limit(self._board_width), hotspot_x)),
            max(0, min(hotspot_limit(self._board_height), hotspot_y)),
        )

    def _drag_to(self, position: QPointF) -> None:
        hotspot = self._hotspot_at_widget_position(position - self._drag_offset)
        if hotspot is None or hotspot == self._hotspot:
            return
        self._hotspot = hotspot
        self.hotspotDragged.emit(*hotspot)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt method name
        marker = self._marker_widget_position()
        if event.button() == Qt.MouseButton.LeftButton and marker is not None:
            delta = event.position() - marker
            if delta.x() ** 2 + delta.y() ** 2 <= HOTSPOT_DRAG_HIT_RADIUS ** 2:
                self._dragging = True
                self._drag_offset = delta
                self.dragStarted.emit()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if self._dragging:
            self._drag_to(event.position())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._drag_to(event.position())
            self._dragging = False
            self.dragFinished.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


# --- Toolbar widgets ---------------------------------------------------------

class ZoomStepButton(QPushButton):
    """A small circular +/- button whose glyph is painted for pixel-perfect centering."""

    def __init__(self, kind: str, diameter: int = 24, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = kind  # "plus" or "minus"
        self._diameter = diameter
        self._hovered = False
        self.setFixedSize(diameter, diameter)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def _palette(self) -> tuple[QColor, QColor, QColor]:
        if not self.isEnabled():
            return QColor("#232328"), QColor("#2f2f36"), QColor("#4f4f57")
        if self.isDown():
            return QColor("#233a50"), QColor("#0a84ff"), QColor("#e3f1ff")
        if self._hovered:
            return QColor("#33333a"), QColor("#5b5b66"), QColor("#f0f0f4")
        return QColor("#282830"), QColor("#3d3d46"), QColor("#c2c2cc")

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill, border, glyph = self._palette()
        d = self._diameter
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(fill)
        painter.drawEllipse(QRectF(1.0, 1.0, d - 2.0, d - 2.0))

        cx = cy = d / 2.0
        arm = d * 0.26
        thickness = max(1.6, d * 0.083)
        radius = thickness / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glyph)
        painter.drawRoundedRect(QRectF(cx - arm, cy - thickness / 2.0, arm * 2, thickness), radius, radius)
        if self._kind == "plus":
            painter.drawRoundedRect(QRectF(cx - thickness / 2.0, cy - arm, thickness, arm * 2), radius, radius)
        painter.end()


class ZoomSlider(QSlider):
    doubleClicked = Signal()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class ElidingLabel(QLabel):
    """A QLabel that elides with an ellipsis instead of forcing the layout wider."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt method name
        self._full_text = text
        self._apply_elided()

    def text(self) -> str:  # noqa: N802 - Qt method name
        return self._full_text

    def full_text_width(self) -> int:
        return self.fontMetrics().horizontalAdvance(self._full_text)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().resizeEvent(event)
        self._apply_elided()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._apply_elided()

    def _apply_elided(self) -> None:
        elided = self.fontMetrics().elidedText(self._full_text, Qt.TextElideMode.ElideRight, max(0, self.width()))
        super().setText(elided)


class SegmentedToggle(QWidget):
    """A custom-painted pill switch. Emits ``changed`` with the selected key."""

    changed = Signal(str)

    def __init__(self, segments: list[tuple[str, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._segments = list(segments)
        self._mode = self._segments[0][0]
        self._hover = -1
        self.setObjectName("SegmentedToggle")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._font = QFont("Segoe UI", 10)
        self._font.setWeight(QFont.Weight.DemiBold)
        metrics = QFontMetrics(self._font)
        # Capped so an unusual font substitution can never crowd the toolbar.
        self._seg_width = min(max(metrics.horizontalAdvance(label) for _, label in self._segments) + 30, 100)
        self.setFixedSize(self._seg_width * len(self._segments), 38)

    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        if mode != self._mode and any(key == mode for key, _ in self._segments):
            self._mode = mode
            self.update()

    def _index_at(self, x: float) -> int:
        return min(len(self._segments) - 1, max(0, int(x // self._seg_width)))

    def _emit(self, key: str) -> None:
        if key != self._mode:
            self._mode = key
            self.update()
            self.changed.emit(key)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if event.button() == Qt.MouseButton.LeftButton:
            self._emit(self._segments[self._index_at(event.position().x())][0])
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        index = self._index_at(event.position().x())
        if index != self._hover:
            self._hover = index
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self.update()
        super().focusOutEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt method name
        keys = [key for key, _ in self._segments]
        index = keys.index(self._mode)
        if event.key() == Qt.Key.Key_Left:
            self._emit(keys[(index - 1) % len(keys)])
            return
        if event.key() == Qt.Key.Key_Right:
            self._emit(keys[(index + 1) % len(keys)])
            return
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.changed.emit(self._mode)
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        width = self.width()
        height = self.height()
        radius = 11.0
        track = QRectF(0.75, 0.75, width - 1.5, height - 1.5)
        painter.setPen(QPen(QColor("#3f3f48"), 1))
        painter.setBrush(QColor("#29292f"))
        painter.drawRoundedRect(track, radius, radius)

        painter.setPen(QPen(QColor("#3a3a42"), 1))
        for index in range(1, len(self._segments)):
            x = index * self._seg_width
            painter.drawLine(QPointF(x, 10), QPointF(x, height - 10))

        painter.setFont(self._font)
        for index, (key, label) in enumerate(self._segments):
            segment = QRectF(index * self._seg_width, 0, self._seg_width, height)
            if key == self._mode:
                painter.setPen(QPen(QColor("#0a84ff"), 1.4))
                painter.setBrush(QColor("#103457"))
                painter.drawRoundedRect(segment.adjusted(3, 3, -3, -3), radius - 3, radius - 3)
                painter.setPen(QColor("#dbeeff"))
            elif self._hover == index:
                painter.setPen(QColor("#d1d1d8"))
            else:
                painter.setPen(QColor("#a9a9b1"))
            painter.drawText(segment, Qt.AlignmentFlag.AlignCenter, label)

        if self.hasFocus():
            painter.setPen(QPen(QColor("#0a84ff"), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(track.adjusted(1.4, 1.4, -1.4, -1.4), radius - 1, radius - 1)
        painter.end()


class HeaderLogo(QWidget):
    """The sheet's logo (or DEFAULT_PROGRAM_ICON_SVG); a dashed placeholder only if nothing renders."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(HEADER_LOGO_SIZE, HEADER_LOGO_SIZE)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._svg = ""
        self._cache: tuple[QPixmap | None, float] = (None, 0.0)

    def set_svg(self, svg: str) -> None:
        self._svg = svg or ""
        self._cache = (None, 0.0)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ratio = screen_ratio(self)
        if self._svg:
            pixmap, cached_ratio = self._cache
            if pixmap is None or cached_ratio != ratio:
                pixmap = render_icon_pixmap(self._svg, HEADER_LOGO_SIZE, ratio)
                self._cache = (pixmap, ratio)
            if pixmap is not None:
                painter.drawPixmap(0, 0, pixmap)
                painter.end()
                return

        side = HEADER_LOGO_SIZE
        pen = QPen(QColor("#4a4a54"), 1.2)
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setDashPattern([3, 3])
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(1, 1, side - 2, side - 2), 9, 9)
        plus = QPen(QColor("#6b6b75"), 1.6)
        plus.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(plus)
        center = side / 2
        painter.drawLine(QPointF(center - 6, center), QPointF(center + 6, center))
        painter.drawLine(QPointF(center, center - 6), QPointF(center, center + 6))
        painter.end()


class IdentityHeader(QWidget):
    """Top-left logo, gallery header and count. Double-click to edit the identity."""

    doubleClicked = Signal()
    PAD_X = 6
    PAD_Y = 4

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("IdentityHeader")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self.setMouseTracking(True)
        self._hovered = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(self.PAD_X, self.PAD_Y, 10, self.PAD_Y)
        layout.setSpacing(12)
        self.logo = HeaderLogo()
        layout.addWidget(self.logo, 0, Qt.AlignmentFlag.AlignVCenter)

        text_group = QVBoxLayout()
        text_group.setContentsMargins(0, 0, 0, 0)
        text_group.setSpacing(3)
        self.title_label = ElidingLabel("")
        self.title_label.setObjectName("Title")
        self.meta_label = ElidingLabel("")
        self.meta_label.setObjectName("Meta")
        for label in (self.title_label, self.meta_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            text_group.addWidget(label)
        layout.addLayout(text_group, 1)

    def set_identity(self, header: str, icon_svg: str, tooltip: str) -> None:
        self.title_label.setText(header)
        self.logo.set_svg(icon_svg)
        self.setToolTip(tooltip)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        size = super().sizeHint()
        text_width = max(self.title_label.full_text_width(), self.meta_label.full_text_width())
        return QSize(size.width() + text_width, size.height())

    def content_rect(self) -> QRectF:
        right = self.logo.geometry().right()
        for label in (self.title_label, self.meta_label):
            right = max(right, label.x() + min(label.width(), label.full_text_width()))
        return QRectF(0, 0, min(self.width(), right + 12), self.height())

    def _set_hovered(self, hovered: bool) -> None:
        if hovered != self._hovered:
            self._hovered = hovered
            self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self._set_hovered(self.content_rect().contains(event.position()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self._set_hovered(False)
        super().leaveEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if event.button() == Qt.MouseButton.LeftButton and self.content_rect().contains(event.position()):
            self.doubleClicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        del event
        if not self._hovered:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.setBrush(QColor(255, 255, 255, 9))
        painter.drawRoundedRect(self.content_rect().adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        painter.end()


# --- Gallery -----------------------------------------------------------------

class GalleryView(QAbstractScrollArea):
    """Justified, virtualized tile grid: only visible tiles are painted.

    The gap is identical horizontally and vertically at every zoom level; the
    zoom value is a *preferred* tile size that picks the column count whose
    tile lands closest to it, and leftover pixels become a symmetric margin.
    """

    entryClicked = Signal(int)
    zoomRequested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GalleryScroll")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBar(PolishedScrollBar(Qt.Orientation.Vertical, self))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        viewport = self.viewport()
        viewport.setObjectName("Gallery")
        viewport.setMouseTracking(True)
        viewport.setAutoFillBackground(False)

        self._records: list[IconRecord] = []
        self._selected_uid: int | None = None
        self._target = TILE_DEFAULT_SIZE
        self._columns = 1
        self._tile = TILE_DEFAULT_SIZE
        self._side = 0
        self._hover = -1
        self._pressed = -1
        self._empty_text = ""
        self._pixmaps: dict[tuple[str, int, float], QPixmap | None] = {}
        self._validity: dict[str, tuple[bool, str]] = {}

    # -- public API --
    def set_entries(self, records: list[IconRecord], selected_uid: int | None, empty_text: str) -> None:
        self._records = list(records)
        self._selected_uid = selected_uid
        self._empty_text = empty_text
        if self._hover >= len(self._records):
            self._hover = -1
        self._pressed = -1
        self._relayout()

    def set_selected(self, uid: int | None) -> None:
        if uid != self._selected_uid:
            self._selected_uid = uid
            self.viewport().update()

    def set_target_size(self, size: int) -> None:
        self._target = size
        self._relayout()

    def records(self) -> list[IconRecord]:
        return list(self._records)

    def metrics(self) -> tuple[int, int, int, int]:
        """(columns, tile size, gap, side margin) of the current layout."""
        return self._columns, self._tile, TILE_GRID_GAP, self._side

    def tile_rect(self, index: int) -> QRectF:
        step = self._tile + TILE_GRID_GAP
        row, column = divmod(index, self._columns)
        top = row * step - self.verticalScrollBar().value()
        return QRectF(self._side + column * step, top, self._tile, self._tile)

    def index_at(self, position: QPoint) -> int:
        step = self._tile + TILE_GRID_GAP
        x = position.x() - self._side
        y = position.y() + self.verticalScrollBar().value()
        if x < 0 or y < 0:
            return -1
        column, column_offset = divmod(x, step)
        row, row_offset = divmod(y, step)
        if column >= self._columns or column_offset >= self._tile or row_offset >= self._tile:
            return -1
        index = row * self._columns + column
        return index if index < len(self._records) else -1

    def ensure_visible(self, uid: int | None) -> None:
        index = next((i for i, record in enumerate(self._records) if record.uid == uid), -1)
        if index < 0:
            return
        bar = self.verticalScrollBar()
        step = self._tile + TILE_GRID_GAP
        top = (index // self._columns) * step
        bottom = top + self._tile
        height = self.viewport().height()
        if top < bar.value():
            bar.setValue(top)
        elif bottom > bar.value() + height:
            bar.setValue(bottom - height + GALLERY_BOTTOM_MARGIN)

    # -- layout --
    def _relayout(self) -> None:
        viewport_width = max(TILE_ZOOM_MIN, self.viewport().width())
        target = max(TILE_ZOOM_MIN, min(TILE_ZOOM_MAX, self._target))
        gap = TILE_GRID_GAP
        columns = max(1, int((viewport_width + gap) / (target + gap) + 0.5))
        tile = max(1, (viewport_width - (columns - 1) * gap) // columns)
        content_width = columns * tile + (columns - 1) * gap
        self._columns = columns
        self._tile = tile
        self._side = max(0, (viewport_width - content_width) // 2)

        rows = math.ceil(len(self._records) / columns) if self._records else 0
        content_height = rows * tile + max(0, rows - 1) * gap + GALLERY_BOTTOM_MARGIN if rows else 0
        bar = self.verticalScrollBar()
        page = self.viewport().height()
        bar.setRange(0, max(0, content_height - page))
        bar.setPageStep(max(1, page))
        bar.setSingleStep(max(16, (tile + gap) // 3))
        self.viewport().update()

    def viewportEvent(self, event) -> bool:  # noqa: N802 - Qt method name
        event_type = event.type()
        if event_type == QEvent.Type.Resize:
            result = super().viewportEvent(event)
            self._relayout()
            return result
        if event_type == QEvent.Type.ToolTip:
            index = self.index_at(event.pos())
            if index >= 0:
                QToolTip.showText(event.globalPos(), self._records[index].name, self.viewport(), self.tile_rect(index).toRect())
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        if event_type == QEvent.Type.Leave:
            self._set_hover(-1)
        return super().viewportEvent(event)

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802 - Qt method name
        del dx, dy
        self._refresh_hover()
        self.viewport().update()

    # -- interaction --
    def _set_hover(self, index: int) -> None:
        if index != self._hover:
            self._hover = index
            if index >= 0:
                self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                self.viewport().unsetCursor()
            self.viewport().update()

    def _refresh_hover(self) -> None:
        position = self.viewport().mapFromGlobal(QCursor.pos())
        inside = self.viewport().rect().contains(position)
        self._set_hover(self.index_at(position) if inside else -1)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self._set_hover(self.index_at(event.position().toPoint()))
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self._pressed = self.index_at(event.position().toPoint())
            self.viewport().update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if event.button() == Qt.MouseButton.LeftButton:
            pressed = self._pressed
            self._pressed = -1
            self.viewport().update()
            index = self.index_at(event.position().toPoint())
            if pressed >= 0 and index == pressed:
                self.entryClicked.emit(self._records[index].uid)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta:
                step = int(round(TILE_ZOOM_WHEEL_STEP * (delta / 120.0)))
                self.zoomRequested.emit(step or (1 if delta > 0 else -1))
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if not self._records:
            super().keyPressEvent(event)
            return
        count = len(self._records)
        current = next((i for i, record in enumerate(self._records) if record.uid == self._selected_uid), -1)
        visible_rows = max(1, self.viewport().height() // (self._tile + TILE_GRID_GAP))
        moves = {
            Qt.Key.Key_Left: -1,
            Qt.Key.Key_Right: 1,
            Qt.Key.Key_Up: -self._columns,
            Qt.Key.Key_Down: self._columns,
            Qt.Key.Key_PageUp: -self._columns * visible_rows,
            Qt.Key.Key_PageDown: self._columns * visible_rows,
        }
        key = event.key()
        if key == Qt.Key.Key_Home:
            target = 0
        elif key == Qt.Key.Key_End:
            target = count - 1
        elif key in moves:
            target = 0 if current < 0 else max(0, min(count - 1, current + moves[key]))
        else:
            super().keyPressEvent(event)
            return
        event.accept()
        if target != current:
            uid = self._records[target].uid
            self.entryClicked.emit(uid)
            self.ensure_visible(uid)

    # -- painting --
    def _validity_of(self, svg: str) -> tuple[bool, str]:
        cached = self._validity.get(svg)
        if cached is None:
            if len(self._validity) > GALLERY_CACHE_LIMIT:
                self._validity.clear()
            ok, _, normalized = validate_svg_text(svg)
            cached = (ok, normalized)
            self._validity[svg] = cached
        return cached

    def _pixmap_for(self, svg: str, side: int, ratio: float) -> QPixmap | None:
        key = (svg, side, ratio)
        if key not in self._pixmaps:
            if len(self._pixmaps) > GALLERY_CACHE_LIMIT:
                self._pixmaps.clear()
            self._pixmaps[key] = render_icon_pixmap(svg, side, ratio, "#a1a1aa")
        return self._pixmaps[key]

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        del event
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        if not self._records:
            font = QFont("Segoe UI")
            font.setPixelSize(16)
            painter.setFont(font)
            painter.setPen(QColor("#777780"))
            painter.drawText(
                QRectF(self.viewport().rect()).adjusted(24, 80, -24, -24),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                self._empty_text,
            )
            painter.end()
            return

        step = self._tile + TILE_GRID_GAP
        scroll = self.verticalScrollBar().value()
        first_row = max(0, scroll // step)
        last_row = (scroll + self.viewport().height()) // step
        show_label = self._target >= TILE_LABEL_MIN_SIZE
        ratio = screen_ratio(self.viewport())
        label_font = QFont("Segoe UI")
        label_font.setPointSize(10 if self._tile >= 132 else 9)
        label_font.setWeight(QFont.Weight.Medium)
        metrics = QFontMetrics(label_font)
        painter.setFont(label_font)

        for row in range(first_row, last_row + 1):
            for column in range(self._columns):
                index = row * self._columns + column
                if index >= len(self._records):
                    break
                self._paint_tile(
                    painter,
                    self._side + column * step,
                    row * step - scroll,
                    index,
                    show_label,
                    ratio,
                    metrics,
                )
        painter.end()

    def _paint_tile(self, painter: QPainter, x: int, y: int, index: int, show_label: bool, ratio: float, metrics: QFontMetrics) -> None:
        record = self._records[index]
        w = h = self._tile
        hovered = index == self._hover
        pressed = index == self._pressed
        selected = record.uid == self._selected_uid

        painter.save()
        painter.translate(x, y)
        radius = max(7, min(18, round(w * 0.13)))
        card = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        fill = QColor("#303036" if hovered else "#2b2b31")
        if selected:
            fill = QColor("#17314b" if hovered else "#13283f")
        if pressed:
            fill = QColor("#11243a" if selected else "#28282e")
        border = QColor("#0a84ff") if selected else QColor("#5b5b65" if hovered else "#3c3c44")
        painter.setPen(QPen(border, 1.7 if selected else 1.2))
        painter.setBrush(fill)
        painter.drawRoundedRect(card, radius, radius)
        if hovered:
            painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(card.adjusted(1.2, 1.2, -1.2, -1.2), radius - 1.5, radius - 1.5)

        if show_label:
            icon_side = round(w * 0.45)
            pad_x = max(6, round(w * 0.075))
            label_height = max(14, round(h * 0.17))
            label_top = h - max(6, round(h * 0.085)) - label_height
            icon_top = max(6, round((label_top - icon_side) / 2))
        else:
            icon_side = round(w * 0.48)
            pad_x = label_height = 0
            label_top = h
            icon_top = round((h - icon_side) / 2)
        if pressed:
            icon_top += 1
        icon_left = round((w - icon_side) / 2)
        icon_rect = QRectF(icon_left, icon_top, icon_side, icon_side)

        valid, normalized = self._validity_of(record.svg)
        pixmap = self._pixmap_for(normalized, icon_side, ratio) if valid else None
        if pixmap is not None:
            painter.drawPixmap(QPointF(icon_left, icon_top), pixmap)
        else:
            draw_invalid_badge(painter, w, icon_rect, label_top if show_label else h)

        if show_label:
            label_rect = QRectF(pad_x, label_top + (1 if pressed else 0), w - 2 * pad_x, label_height)
            label = metrics.elidedText(record.name or "untitled", Qt.TextElideMode.ElideRight, round(label_rect.width()))
            if selected:
                painter.setPen(QColor("#d8ebff"))
            else:
                painter.setPen(QColor("#b7b7c0" if hovered else "#96969f"))
            painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()


# --- Dialog building blocks --------------------------------------------------

class PaintedCheckBox(QCheckBox):
    """Checkbox with a painted rounded box and checkmark that matches the theme."""

    BOX = 18
    GAP = 10

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        metrics = self.fontMetrics()
        return QSize(self.BOX + self.GAP + metrics.horizontalAdvance(self.text()) + 4, max(self.BOX, metrics.height()) + 6)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        return self.sizeHint()

    def hitButton(self, position: QPoint) -> bool:  # noqa: N802 - Qt method name
        return self.rect().contains(position)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        box = QRectF(0.75, (self.height() - self.BOX) / 2 + 0.75, self.BOX - 1.5, self.BOX - 1.5)
        checked = self.isChecked()
        hovered = self.underMouse()
        if checked:
            painter.setPen(QPen(QColor("#0a84ff"), 1.3))
            painter.setBrush(QColor("#0a3e78"))
        else:
            painter.setPen(QPen(QColor("#0a84ff" if self.hasFocus() else ("#5b5b66" if hovered else "#4a4a54")), 1.2))
            painter.setBrush(QColor("#19191d"))
        painter.drawRoundedRect(box, 5, 5)
        if checked:
            pen = QPen(QColor("#dbeeff"), 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolyline(
                QPolygonF(
                    [
                        QPointF(box.left() + box.width() * 0.24, box.top() + box.height() * 0.52),
                        QPointF(box.left() + box.width() * 0.43, box.top() + box.height() * 0.70),
                        QPointF(box.left() + box.width() * 0.77, box.top() + box.height() * 0.32),
                    ]
                )
            )
        painter.setPen(QColor("#c4c4cc" if hovered else "#a9a9b1") if self.isEnabled() else QColor("#5f5f68"))
        painter.drawText(
            QRectF(self.BOX + self.GAP, 0, self.width() - self.BOX - self.GAP, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.text(),
        )
        painter.end()


class IconPickerField(QWidget):
    """Preview + one-line SVG code box with Load/Paste/Clear. Empty means no icon."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None, start_dir: Path | None = None) -> None:
        super().__init__(parent)
        self._start_dir = start_dir
        self._stored_svg = ""
        self.setAcceptDrops(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        self.preview = QLabel()
        self.preview.setObjectName("PickerPreview")
        self.preview.setFixedSize(PICKER_PREVIEW_SIDE + 22, PICKER_PREVIEW_SIDE + 22)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignTop)

        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        self.svg_input = QTextEdit()
        self.svg_input.setObjectName("PickerSvgInput")
        self.svg_input.setAcceptRichText(False)
        self.svg_input.setAcceptDrops(False)
        self.svg_input.setFixedHeight(86)
        self.svg_input.setFont(monospace_font(9))
        self.svg_input.setPlaceholderText("Paste SVG code or load an .svg file. Empty means no icon.")
        install_polished_scrollbars(self.svg_input, "#18181d")
        self.svg_input.textChanged.connect(self._refresh)
        column.addWidget(self.svg_input)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        for label, handler, tip in (
            ("Load .svg...", self._choose_file, "Load the icon from an .svg file (or drop one here)."),
            ("Paste", self._paste, "Replace the icon code with the clipboard text."),
            ("Clear", lambda: self.svg_input.clear(), "Remove the icon."),
        ):
            button = QPushButton(label)
            button.setObjectName("EditorToolButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAutoDefault(False)
            button.setToolTip(tip)
            button.clicked.connect(handler)
            buttons.addWidget(button, 0)
        buttons.addStretch(1)
        column.addLayout(buttons)
        layout.addLayout(column, 1)
        # Never let a crowded dialog squeeze the code box under its buttons.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._refresh()

    def svg_text(self) -> str:
        return self.svg_input.toPlainText()

    def set_svg(self, svg: str, *, stored: bool = False) -> None:
        if stored:
            self._stored_svg = svg
        self.svg_input.setPlainText(svg)

    def validation(self) -> tuple[bool, str, str]:
        text = self.svg_text()
        if text == self._stored_svg:
            return validate_identity_icon(text)
        return prepare_identity_icon(text)

    def _refresh(self) -> None:
        ok, message, normalized = self.validation()
        ratio = screen_ratio(self)
        if not normalized:
            pixmap = render_placeholder_pixmap(PICKER_PREVIEW_SIDE, "No icon", ratio)
        elif ok:
            pixmap = render_icon_pixmap(normalized, PICKER_PREVIEW_SIDE, ratio) or render_invalid_pixmap(PICKER_PREVIEW_SIDE, "Invalid", ratio)
        else:
            pixmap = render_invalid_pixmap(PICKER_PREVIEW_SIDE, "Invalid", ratio)
        self.preview.setPixmap(pixmap)
        self.svg_input.setProperty("state", "" if ok else "error")
        self.svg_input.setToolTip(message)
        repolish(self.svg_input)
        self.changed.emit()

    def _paste(self) -> None:
        self.set_svg(QGuiApplication.clipboard().text())

    def _choose_file(self) -> None:
        start = str(self._start_dir) if self._start_dir and Path(self._start_dir).exists() else ""
        selected, _ = QFileDialog.getOpenFileName(self, "Choose an SVG icon", start, "SVG files (*.svg);;All files (*.*)")
        if selected:
            self.load_path(Path(selected))

    def load_path(self, path: Path) -> None:
        try:
            text = read_svg_file(path)
        except (OSError, UnicodeDecodeError) as error:
            QMessageBox.warning(self, "Could not read the SVG", str(error))
            return
        ok, _, normalized = prepare_identity_icon(text)
        self.set_svg(normalized if ok else text)
        self._start_dir = path.parent

    @staticmethod
    def _svg_paths(event) -> list[Path]:
        if not event.mimeData().hasUrls():
            return []
        return [
            Path(url.toLocalFile())
            for url in event.mimeData().urls()
            if url.isLocalFile() and url.toLocalFile().lower().endswith(".svg")
        ]

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if self._svg_paths(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt method name
        paths = self._svg_paths(event)
        if paths:
            event.acceptProposedAction()
            self.load_path(paths[0])


def _field_caption(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("FieldLabel")
    label.setFixedWidth(84)
    return label


def _field_hint(text: str) -> QLabel:
    # No word wrap anywhere in these dialogs: height-for-width labels make Qt
    # under-estimate the minimum height and squeeze the icon picker.
    label = QLabel(text)
    label.setObjectName("FieldHint")
    return label


def _dialog_input(text: str = "", placeholder: str = "") -> QLineEdit:
    line_edit = QLineEdit(text)
    line_edit.setObjectName("DialogInput")
    line_edit.setPlaceholderText(placeholder)
    line_edit.setMaxLength(IDENTITY_TEXT_MAX_LENGTH)
    return line_edit


def _set_field_state(widget: QWidget, message: str) -> None:
    widget.setProperty("state", "error" if message else "")
    widget.setToolTip(message)
    repolish(widget)


class _ThemedDialog(QDialog):
    """Header / body / footer dialog shell shared by the identity and new-sheet dialogs."""

    def __init__(self, parent: QWidget | None, window_title: str, heading: str, subheading: str) -> None:
        super().__init__(parent)
        self.setObjectName("EditorDialog")
        self.setWindowTitle(window_title)
        self.setModal(True)
        self.setMinimumWidth(680)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame()
        header.setObjectName("DialogHeader")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(24, 18, 24, 16)
        header_layout.setSpacing(4)
        title = QLabel(heading)
        title.setObjectName("DialogTitle")
        header_layout.addWidget(title)
        subtitle = QLabel(subheading)
        subtitle.setObjectName("Hint")
        header_layout.addWidget(subtitle)
        root.addWidget(header)

        body = QFrame()
        body.setObjectName("DialogBody")
        self.form = QGridLayout(body)
        self.form.setContentsMargins(24, 20, 24, 12)
        self.form.setHorizontalSpacing(16)
        self.form.setVerticalSpacing(6)
        self.form.setColumnStretch(1, 1)
        root.addWidget(body, 1)

        self.message_label = QLabel("")
        self.message_label.setObjectName("ValidationMessage")
        message_holder = QFrame()
        message_holder.setObjectName("DialogBody")
        message_layout = QVBoxLayout(message_holder)
        message_layout.setContentsMargins(124, 0, 24, 10)
        message_layout.addWidget(self.message_label)
        root.addWidget(message_holder)

        footer = QFrame()
        footer.setObjectName("DialogFooter")
        self.footer_layout = QHBoxLayout(footer)
        self.footer_layout.setContentsMargins(24, 14, 24, 16)
        self.footer_layout.setSpacing(10)
        root.addWidget(footer)
        self._next_row = 0

    def add_field(self, caption: str, widget: QWidget, hint: str = "") -> None:
        row = self._next_row
        self.form.addWidget(_field_caption(caption), row, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        holder = QVBoxLayout()
        holder.setContentsMargins(0, 0, 0, 0)
        holder.setSpacing(5)
        holder.addWidget(widget)
        if hint:
            holder.addWidget(_field_hint(hint))
        self.form.addLayout(holder, row, 1)
        self.form.setRowMinimumHeight(row, 0)
        spacer_row = row + 1
        self.form.setRowMinimumHeight(spacer_row, 12)
        self._next_row = row + 2

    def add_wide(self, widget: QWidget) -> None:
        self.form.addWidget(widget, self._next_row, 1)
        self._next_row += 1

    def add_button(self, text: str, object_name: str, handler, *, default: bool = False) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setProperty("toolbar", "true")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setAutoDefault(default)
        button.setDefault(default)
        button.clicked.connect(handler)
        self.footer_layout.addWidget(button, 0)
        return button

    def show_message(self, text: str, kind: str = "error") -> None:
        self.message_label.setText(text)
        self.message_label.setProperty("kind", kind if text else "")
        repolish(self.message_label)


@dataclass(frozen=True)
class ProgramFileActions:
    """Lets IdentityDialog create this program's missing files beside the editor.

    ``existing(key)`` returns the name of the file already there ("" if none);
    ``create(key, identity)`` creates it and returns a status message plus, for
    the icon sheet, the identity now saved in it. Keys: "icon", "cursor", "shortcut".
    """

    editor_name: str
    existing: Callable[[str], str]
    create: Callable[[str, EditorConfig], tuple[str, EditorConfig | None]]


class IdentityDialog(_ThemedDialog):
    """Edit a sheet's title and (icon sheets) logo/taskbar icon; create missing program files."""

    def __init__(
        self,
        parent: QWidget | None,
        kind: SheetKind,
        current: EditorConfig,
        saved: EditorConfig,
        start_dir: Path | None = None,
        files: ProgramFileActions | None = None,
        sheet_present: bool = True,
    ) -> None:
        super().__init__(
            parent,
            "Program identity",
            "Program identity",
            f"Stored in {kind.file_name} and written the next time you click Save {kind.file_name}.",
        )
        self.kind = kind
        self.saved = saved
        self.files = files
        self.sheet_present = sheet_present
        self.result_identity: EditorConfig | None = None

        self.title_input = _dialog_input(current.title, "Program name")
        self.add_field("Title", self.title_input, "Used in the window title and gallery heading.")

        self.icon_picker: IconPickerField | None = None
        if kind.has_icon:
            self.icon_picker = IconPickerField(start_dir=start_dir)
            self.icon_picker.set_svg(current.header_icon_svg, stored=True)
            self.add_field("ICON", self.icon_picker, "Header logo and taskbar/window icon. Empty uses the default icon.")
            self.icon_picker.changed.connect(self._refresh_revert)
        else:
            note = _field_hint(
                f"Cursor sheets share the icon stored in {ICON_SHEET_NAME}. Switch to Icons to change it."
            )
            self.add_field("ICON", note)

        self.file_buttons: dict[str, QPushButton] = {}
        if files is not None:
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(8)
            for key, label in (("icon", "Create Icon JS"), ("cursor", "Create Cursor JS"), ("shortcut", "Create Shortcut")):
                button = QPushButton(label)
                button.setObjectName("EditorToolButton")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.setAutoDefault(False)
                button.clicked.connect(lambda _checked=False, key=key: self._create_file(key))
                row_layout.addWidget(button, 0)
                self.file_buttons[key] = button
            row_layout.addStretch(1)
            self.add_field(
                "FILES", row, f"Creates the file next to {files.editor_name}. Greyed out when it already exists."
            )
            self._refresh_file_buttons()

        self.revert_button = self.add_button("Revert to saved", "SecondaryButton", self._revert)
        self.footer_layout.addStretch(1)
        self.add_button("Cancel", "SecondaryButton", self.reject)
        self.apply_button = self.add_button("Apply", "PrimaryButton", self._apply, default=True)
        self.apply_button.setEnabled(sheet_present)
        if not sheet_present:
            self.show_message(f"No {kind.file_name} here yet. Create Icon JS makes one with this title and icon.", "info")

        self.title_input.textChanged.connect(self._refresh_revert)
        self._refresh_revert()

    def _values(self) -> EditorConfig:
        icon = ""
        if self.icon_picker is not None:
            _, _, icon = self.icon_picker.validation()
        return EditorConfig(self.title_input.text().strip(), icon)

    def _validated_values(self) -> EditorConfig | None:
        """Return the fields, or flag the first invalid one and return None."""
        title_message = validate_identity_title(self.title_input.text())
        _set_field_state(self.title_input, title_message)
        icon_message = ""
        if self.icon_picker is not None:
            ok, icon_message, _ = self.icon_picker.validation()
            icon_message = "" if ok else f"Icon: {icon_message}"
        first = title_message or icon_message
        if first:
            self.show_message(first)
            (self.title_input if title_message else self.icon_picker.svg_input).setFocus()
            return None
        return self._values()

    def _refresh_revert(self) -> None:
        self.revert_button.setEnabled(self.sheet_present and self._values() != self.saved)

    def _refresh_file_buttons(self) -> None:
        if self.files is None:
            return
        editor = self.files.editor_name
        enabled_tips = {
            "icon": f"Create a blank {ICON_SHEET_NAME} next to {editor} with this title and icon.",
            "cursor": f"Create a blank {CURSOR_SHEET_NAME} next to {editor} with this title.",
            "shortcut": f"Create a shortcut to {editor} named after this title, with this icon or the default one.",
        }
        for key, button in self.file_buttons.items():
            existing = self.files.existing(key)
            button.setEnabled(not existing)
            button.setToolTip(f"{existing} already exists here, so it won't be rewritten." if existing else enabled_tips[key])

    def _create_file(self, key: str) -> None:
        values = self._validated_values()
        if values is None or self.files is None:
            return
        try:
            message, saved_identity = self.files.create(key, values)
        except (OSError, IconFormatError) as error:
            self.show_message(str(error))
        else:
            if saved_identity is not None and self.kind is ICON_KIND:
                # The new icon sheet now holds these values, so this dialog edits a saved sheet.
                self.sheet_present = True
                self.saved = saved_identity
                self.title_input.setText(saved_identity.title)
                if self.icon_picker is not None:
                    self.icon_picker.set_svg(saved_identity.header_icon_svg, stored=True)
                self.apply_button.setEnabled(True)
                self._refresh_revert()
            self.show_message(message, "success")
        self._refresh_file_buttons()

    def _revert(self) -> None:
        self.title_input.setText(self.saved.title)
        if self.icon_picker is not None:
            self.icon_picker.set_svg(self.saved.header_icon_svg, stored=True)
        self.show_message("")

    def _apply(self) -> None:
        values = self._validated_values()
        if values is None or not self.sheet_present:
            return
        self.result_identity = values
        self.accept()


class NewSheetDialog(_ThemedDialog):
    """Collect the folder, title, icon and options for a new program sheet."""

    def __init__(self, parent: QWidget | None, start_folder: Path | None, editor_name: str) -> None:
        super().__init__(
            parent,
            "Create a new sheet",
            "Create a new sheet",
            f"Sets up a program folder with a blank {ICON_SHEET_NAME} and its own copy of this editor,\n"
            "so every program keeps its own icons, title and window.",
        )
        self.result_request: NewSheetRequest | None = None
        self._editor_name = editor_name
        self._title_edited = False

        folder_row = QWidget()
        folder_layout = QHBoxLayout(folder_row)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.setSpacing(8)
        self.folder_input = _dialog_input("", "Choose the program's folder")
        self.folder_input.setMaxLength(32767)
        folder_layout.addWidget(self.folder_input, 1)
        browse = QPushButton("Browse...")
        browse.setObjectName("SecondaryButton")
        browse.setProperty("toolbar", "true")
        browse.setCursor(Qt.CursorShape.PointingHandCursor)
        browse.setAutoDefault(False)
        browse.clicked.connect(self._browse)
        folder_layout.addWidget(browse, 0)
        self.add_field("FOLDER", folder_row, "The program's folder, where its HTML pages live.")

        self.title_input = _dialog_input("", "Program name")
        self.add_field("Title", self.title_input, "Used in the window title and gallery heading.")
        self.icon_picker = IconPickerField(start_dir=start_folder)
        self.add_field("ICON", self.icon_picker, "Header logo and taskbar/window icon. Optional, but it tells programs apart.")

        self.cursor_check = PaintedCheckBox(f"Also create a blank {CURSOR_SHEET_NAME}")
        self.add_wide(self.cursor_check)
        self.summary_label = _field_hint("")
        self.add_wide(self.summary_label)

        self.footer_layout.addStretch(1)
        self.add_button("Cancel", "SecondaryButton", self.reject)
        self.create_button = self.add_button("Create sheet", "PrimaryButton", self._create, default=True)

        self.folder_input.textChanged.connect(self._on_folder_changed)
        self.title_input.textEdited.connect(lambda text: setattr(self, "_title_edited", bool(text.strip())))
        self.cursor_check.toggled.connect(self._update_summary)
        if start_folder is not None:
            self.folder_input.setText(str(start_folder))
        self._on_folder_changed()

    def _folder(self) -> Path | None:
        text = self.folder_input.text().strip().strip('"')
        if not text:
            return None
        return Path(os.path.expandvars(text)).expanduser()

    def _browse(self) -> None:
        folder = self._folder()
        start = str(folder) if folder is not None and folder.exists() else ""
        selected = QFileDialog.getExistingDirectory(self, "Choose the program folder", start)
        if selected:
            self.folder_input.setText(str(Path(selected)))

    def _on_folder_changed(self) -> None:
        folder = self._folder()
        if not self._title_edited:
            self.title_input.setText((folder.name.strip() or "Program") if folder is not None else "")
        self._update_summary()

    def _update_summary(self) -> None:
        files = [ICON_SHEET_NAME] + ([CURSOR_SHEET_NAME] if self.cursor_check.isChecked() else [])
        lines = [
            f"Creates {' and '.join(files)} and copies {self._editor_name} beside it,",
            "adds a shortcut to it, then opens the new program's editor in its own window.",
        ]
        folder = self._folder()
        if folder is not None and folder.is_dir():
            if (folder / self._editor_name).exists():
                lines.append(f"{self._editor_name} is already in that folder; you'll be asked before it is replaced.")
            if self.cursor_check.isChecked() and (folder / CURSOR_SHEET_NAME).exists():
                lines.append(f"{CURSOR_SHEET_NAME} is already in that folder and will be left unchanged.")
        self.summary_label.setText("\n".join(lines))

    def _create(self) -> None:
        folder = self._folder()
        folder_message = ""
        if folder is None:
            folder_message = "Choose the folder for the new sheet."
        elif not folder.is_dir():
            folder_message = "That folder does not exist."
        elif (folder / ICON_SHEET_NAME).exists():
            folder_message = f"That folder already has an {ICON_SHEET_NAME}."
        title_message = validate_identity_title(self.title_input.text())
        icon_ok, icon_message, icon_svg = self.icon_picker.validation()
        icon_message = "" if icon_ok else f"Icon: {icon_message}"

        _set_field_state(self.folder_input, folder_message)
        _set_field_state(self.title_input, title_message)
        first = folder_message or title_message or icon_message
        if first:
            self.show_message(first)
            target = (
                self.folder_input if folder_message
                else self.title_input if title_message
                else self.icon_picker.svg_input
            )
            target.setFocus()
            return

        identity = EditorConfig(self.title_input.text().strip(), icon_svg)
        self.result_request = NewSheetRequest(folder.resolve(), identity, self.cursor_check.isChecked())
        self.accept()


# =============================================================================
# 4. Documents and the main window
# =============================================================================

class SheetDocument:
    """In-memory state of one sheet: entries, selection, histories and identity."""

    def __init__(self, kind: SheetKind, folder: Path) -> None:
        self.kind = kind
        self.path = Path(folder) / kind.file_name
        self.file = sheet_file_for(kind, self.path)
        self.load()

    def load(self) -> None:
        self.present = self.path.exists()
        self.load_error = ""
        self.error_reported = False
        records: list[IconRecord] = []
        identity = self.kind.default_identity()
        self.saved_text: str | None = None
        if self.present:
            try:
                text = self.file.read_text()
                records, identity = self.file.load(source_text=text)
                self.saved_text = text
            except IconFormatError as error:
                self.load_error = str(error)
                records = []
                identity = load_identity_or_default(self.kind, self.path)
        elif self.kind is ICON_KIND:
            self.load_error = f"{self.kind.file_name} was not found in {self.path.parent}."

        self.records = records
        self.saved_records = list(records)
        self.histories = {record.uid: IconHistory.for_icon(record) for record in records}
        self.selected_uid = records[0].uid if records else None
        self.identity = identity
        self.saved_identity = identity

    @property
    def editable(self) -> bool:
        """A sheet that failed to load is never edited, so it can never be overwritten."""
        return self.present and not self.load_error

    @property
    def dirty(self) -> bool:
        return self.records != self.saved_records or self.identity != self.saved_identity

    def index_of(self, uid: int | None) -> int | None:
        if uid is None:
            return None
        return next((index for index, record in enumerate(self.records) if record.uid == uid), None)

    def selected_index(self) -> int | None:
        index = self.index_of(self.selected_uid)
        if index is None:
            self.selected_uid = None
        return index

    def selected_record(self) -> IconRecord | None:
        index = self.selected_index()
        return self.records[index] if index is not None else None

    def make_record(self, name: str, svg: str) -> IconRecord:
        if self.kind is CURSOR_KIND:
            return IconRecord(name, svg, hotspot=(0, 0), fallback=DEFAULT_CURSOR_FALLBACK)
        return IconRecord(name, svg)


class MainWindow(QMainWindow):
    def __init__(self, folder: Path | None = None, editor_source: Path | None = None) -> None:
        super().__init__()
        self.folder = Path(folder).resolve() if folder is not None else Path(__file__).resolve().parent
        self.editor_source = Path(editor_source).resolve() if editor_source is not None else Path(__file__).resolve()
        self.docs: dict[str, SheetDocument] = {key: SheetDocument(kind, self.folder) for key, kind in SHEET_KINDS.items()}
        self.mode = "icon"
        self.tile_size = TILE_DEFAULT_SIZE

        self._updating_editor = False
        self._normalizing_name = False
        self._history_edit_uid: int | None = None
        self._history_edit_field: str | None = None
        self._history_edit_group: int | None = None
        self._history_group_counter = itertools.count(1)
        self._pending_history_cursor: tuple[int, str, int, int] | None = None
        self._hotspot_drag_active = False
        self._last_export_dir = self.folder
        self._window_icon_svg: str | None = None
        self._display_title = ""
        self._shown_once = False

        self._history_coalesce_timer = QTimer(self)
        self._history_coalesce_timer.setSingleShot(True)
        self._history_coalesce_timer.timeout.connect(self._on_history_coalesce_timeout)
        self._gallery_refresh_timer = QTimer(self)
        self._gallery_refresh_timer.setSingleShot(True)
        self._gallery_refresh_timer.timeout.connect(self._refresh_gallery_after_edit)

        self.setObjectName("MainWindow")
        self.resize(1520, 900)
        self.setMinimumSize(MAIN_WINDOW_MIN_WIDTH, MAIN_WINDOW_MIN_HEIGHT)
        self._build_ui()
        self._setup_shortcuts()
        self._apply_mode()
        self.centralWidget().setFocus(Qt.FocusReason.OtherFocusReason)

    @property
    def doc(self) -> SheetDocument:
        return self.docs[self.mode]

    # ------------------------------------------------------------------ UI --
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("Root")
        central.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        root_layout = QVBoxLayout(central)
        # The identity header carries its own hover padding, so the root margins
        # shrink by the same amount and the logo stays aligned with the gallery.
        root_layout.setContentsMargins(28 - IdentityHeader.PAD_X, 22 - IdentityHeader.PAD_Y, 28, 26)
        root_layout.setSpacing(16)
        self.setCentralWidget(central)

        topbar = QFrame()
        topbar.setObjectName("TopBar")
        top_layout = QHBoxLayout(topbar)
        top_layout.setContentsMargins(0, 0, 0, 4 - IdentityHeader.PAD_Y)
        top_layout.setSpacing(18)

        gallery_toolbar = QWidget()
        gallery_toolbar.setObjectName("GalleryToolbar")
        gallery_toolbar_layout = QHBoxLayout(gallery_toolbar)
        gallery_toolbar_layout.setContentsMargins(0, 0, 0, 0)
        gallery_toolbar_layout.setSpacing(8)

        self.identity_header = IdentityHeader()
        self.identity_header.doubleClicked.connect(self.edit_identity)
        self.gallery_title = self.identity_header.title_label
        self.meta_label = self.identity_header.meta_label
        gallery_toolbar_layout.addWidget(self.identity_header)

        self.create_sheet_button = QPushButton("Create sheet")
        self.create_sheet_button.setObjectName("CreateSheetButton")
        self.create_sheet_button.setProperty("toolbar", "true")
        self.create_sheet_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.create_sheet_button.setToolTip(
            f"Create a blank {ICON_SHEET_NAME} for another program, with its own copy of this editor"
        )
        self.create_sheet_button.setIcon(build_svg_icon(preview_svg(CREATE_SHEET_SVG, "#ffd287")))
        self.create_sheet_button.setIconSize(QSize(19, 19))
        self.create_sheet_button.clicked.connect(self.create_new_sheet)
        gallery_toolbar_layout.addWidget(self.create_sheet_button, 0, Qt.AlignmentFlag.AlignVCenter)
        gallery_toolbar_layout.addStretch(1)

        self.toggle = SegmentedToggle([("icon", "Icons"), ("cursor", "Cursors")])
        self.toggle.setToolTip(f"Switch between editing {ICON_SHEET_NAME} and {CURSOR_SHEET_NAME}")
        self.toggle.changed.connect(self.switch_mode)
        gallery_toolbar_layout.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignVCenter)

        zoom_controls = QWidget()
        zoom_controls.setObjectName("ZoomControls")
        zoom_layout = QHBoxLayout(zoom_controls)
        zoom_layout.setContentsMargins(0, 0, 0, 0)
        zoom_layout.setSpacing(6)
        self.zoom_out_button = ZoomStepButton("minus")
        self.zoom_out_button.setToolTip("Smaller tiles  (Ctrl-)")
        self.zoom_out_button.clicked.connect(lambda: self.adjust_tile_size(-TILE_ZOOM_STEP))
        self.zoom_slider = ZoomSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setObjectName("ZoomSlider")
        self.zoom_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.zoom_slider.setRange(TILE_ZOOM_MIN, TILE_ZOOM_MAX)
        self.zoom_slider.setSingleStep(2)
        self.zoom_slider.setPageStep(TILE_ZOOM_STEP)
        self.zoom_slider.setValue(self.tile_size)
        self.zoom_slider.setFixedWidth(80)
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider)
        self.zoom_slider.doubleClicked.connect(self.reset_tile_size)
        self.zoom_in_button = ZoomStepButton("plus")
        self.zoom_in_button.setToolTip("Larger tiles  (Ctrl+)")
        self.zoom_in_button.clicked.connect(lambda: self.adjust_tile_size(TILE_ZOOM_STEP))
        for button in (self.zoom_out_button, self.zoom_in_button):
            button.setAutoRepeat(True)
            button.setAutoRepeatDelay(320)
            button.setAutoRepeatInterval(55)
        zoom_layout.addWidget(self.zoom_out_button)
        zoom_layout.addWidget(self.zoom_slider)
        zoom_layout.addWidget(self.zoom_in_button)
        gallery_toolbar_layout.addWidget(zoom_controls, 0, Qt.AlignmentFlag.AlignVCenter)
        self._update_zoom_ui()
        top_layout.addWidget(gallery_toolbar, 1)

        actions_toolbar = QWidget()
        actions_toolbar.setObjectName("ActionsToolbar")
        actions_toolbar.setFixedWidth(EDITOR_PANEL_WIDTH)
        actions_layout = QHBoxLayout(actions_toolbar)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(10)
        actions_layout.addStretch(1)
        self.save_button = QPushButton(f"Save {ICON_SHEET_NAME}")
        self.save_button.setObjectName("SaveButton")
        self.save_button.setProperty("toolbar", "true")
        self.save_button.setMinimumWidth(160)
        self.save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_button.clicked.connect(self.save_active)
        actions_layout.addWidget(self.save_button, 0, Qt.AlignmentFlag.AlignVCenter)
        top_layout.addWidget(actions_toolbar, 0)
        root_layout.addWidget(topbar)

        body = QHBoxLayout()
        body.setContentsMargins(IdentityHeader.PAD_X, 0, 0, 0)
        body.setSpacing(18)
        root_layout.addLayout(body, 1)

        # -- gallery panel --
        self.gallery_panel = QFrame()
        self.gallery_panel.setObjectName("GalleryPanel")
        gallery_layout = QVBoxLayout(self.gallery_panel)
        gallery_layout.setContentsMargins(0, 0, 0, 0)
        gallery_layout.setSpacing(0)
        self.gallery = GalleryView()
        self.gallery.entryClicked.connect(self.select_uid)
        self.gallery.zoomRequested.connect(self.adjust_tile_size)
        gallery_layout.addWidget(self.gallery, 1)

        gallery_footer = QFrame()
        gallery_footer.setObjectName("GalleryFooter")
        footer_layout = QHBoxLayout(gallery_footer)
        footer_layout.setContentsMargins(0, 12, 0, 0)
        footer_layout.setSpacing(10)
        self.add_button = QPushButton("Add icon")
        self.add_button.setObjectName("SecondaryButton")
        self.add_button.setProperty("toolbar", "true")
        self.add_button.setMinimumWidth(92)
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.clicked.connect(self.add_entry)
        footer_layout.addWidget(self.add_button, 0)
        self.delete_button = QPushButton("Delete")
        self.delete_button.setObjectName("DangerButton")
        self.delete_button.setProperty("toolbar", "true")
        self.delete_button.setMinimumWidth(76)
        self.delete_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_button.clicked.connect(self.delete_selected)
        footer_layout.addWidget(self.delete_button, 0)
        footer_layout.addStretch(1)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("SearchInput")
        self.search_input.setAccessibleName("Search SVG names")
        self.search_input.setPlaceholderText("Search names...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setMinimumWidth(190)
        self.search_input.setMaximumWidth(360)
        self.search_input.textChanged.connect(self.refresh_gallery)
        footer_layout.addWidget(self.search_input, 1)
        gallery_layout.addWidget(gallery_footer, 0)
        body.addWidget(self.gallery_panel, 1)

        # -- editor panel --
        self.editor_panel = QFrame()
        self.editor_panel.setObjectName("EditorPanel")
        self.editor_panel.setFixedWidth(EDITOR_PANEL_WIDTH)
        editor_layout = QVBoxLayout(self.editor_panel)
        editor_layout.setContentsMargins(20, 20, 20, 20)
        editor_layout.setSpacing(12)

        history_row = QWidget()
        history_row.setObjectName("EditorHistoryHeader")
        history_layout = QHBoxLayout(history_row)
        history_layout.setContentsMargins(0, 0, 0, 0)
        history_layout.setSpacing(8)
        history_layout.addStretch(1)
        self.undo_button = QPushButton("Undo")
        self.undo_button.setObjectName("HistoryButton")
        self.undo_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.undo_button.clicked.connect(self.undo_selected)
        history_layout.addWidget(self.undo_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.redo_button = QPushButton("Redo")
        self.redo_button.setObjectName("HistoryButton")
        self.redo_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.redo_button.clicked.connect(self.redo_selected)
        history_layout.addWidget(self.redo_button, 0, Qt.AlignmentFlag.AlignVCenter)
        editor_layout.addWidget(history_row)

        name_row = QWidget()
        name_row.setObjectName("EditorNameRow")
        name_layout = QHBoxLayout(name_row)
        name_layout.setContentsMargins(0, 0, 0, 0)
        name_layout.setSpacing(12)
        self.editor_caption_label = QLabel("ICON LABEL")
        self.editor_caption_label.setObjectName("PanelLabel")
        name_layout.addWidget(self.editor_caption_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self.editor_name_input = QLineEdit()
        self.editor_name_input.setObjectName("EditorNameInput")
        self.editor_name_input.setPlaceholderText("icon-name")
        self.editor_name_input.textEdited.connect(self.on_editor_name_edited)
        self.editor_name_input.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.editor_name_input.customContextMenuRequested.connect(
            lambda position: self.show_editor_context_menu(self.editor_name_input, position)
        )
        self.editor_name_input.installEventFilter(self)
        name_layout.addWidget(self.editor_name_input, 1, Qt.AlignmentFlag.AlignVCenter)
        editor_layout.addWidget(name_row)

        preview_card = QFrame()
        preview_card.setObjectName("EditorPreviewCard")
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(18, 18, 18, 18)
        self.editor_preview = HotspotPreview()
        self.editor_preview.setObjectName("EditorPreview")
        self.editor_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.editor_preview.resized.connect(lambda: self._refresh_preview(self.doc.selected_record()))
        self.editor_preview.dragStarted.connect(self.on_preview_hotspot_drag_started)
        self.editor_preview.hotspotDragged.connect(self.on_preview_hotspot_dragged)
        self.editor_preview.dragFinished.connect(self.on_preview_hotspot_drag_finished)
        preview_layout.addWidget(self.editor_preview, 1)
        # Never taller than the full-size preview; in short windows it shares the
        # shortfall with the SVG code box and the preview renders smaller to fit.
        preview_card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        editor_layout.addWidget(preview_card, 1)

        # Cursor-only metadata rows (hidden in icon mode).
        self.hotspot_row = QWidget()
        self.hotspot_row.setObjectName("HotspotRow")
        hotspot_layout = QHBoxLayout(self.hotspot_row)
        hotspot_layout.setContentsMargins(0, 0, 0, 0)
        hotspot_layout.setSpacing(8)
        hotspot_caption = QLabel("HOTSPOT")
        hotspot_caption.setObjectName("PanelLabel")
        hotspot_caption.setFixedWidth(CURSOR_META_LABEL_WIDTH)
        hotspot_layout.addWidget(hotspot_caption, 0, Qt.AlignmentFlag.AlignVCenter)
        self.hotspot_x_input = self._make_hotspot_spin("X", "Hotspot X - pixels from the artboard's left edge", hotspot_layout)
        hotspot_layout.addSpacing(4)
        self.hotspot_y_input = self._make_hotspot_spin("Y", "Hotspot Y - pixels from the artboard's top edge", hotspot_layout)

        self.fallback_row = QWidget()
        self.fallback_row.setObjectName("FallbackRow")
        fallback_layout = QHBoxLayout(self.fallback_row)
        fallback_layout.setContentsMargins(0, 0, 0, 0)
        fallback_layout.setSpacing(8)
        fallback_caption = QLabel("FALLBACK")
        fallback_caption.setObjectName("PanelLabel")
        fallback_caption.setFixedWidth(CURSOR_META_LABEL_WIDTH)
        fallback_layout.addWidget(fallback_caption, 0, Qt.AlignmentFlag.AlignVCenter)
        self.fallback_input = FallbackCombo()
        self.fallback_input.setObjectName("FallbackCombo")
        self.fallback_input.setEditable(True)
        self.fallback_input.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.fallback_input.addItems(CURSOR_FALLBACK_KEYWORDS)
        self.fallback_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.fallback_input.setToolTip("CSS cursor used if the browser cannot show the SVG cursor")
        self.fallback_input.currentTextChanged.connect(self.on_fallback_changed)
        fallback_layout.addWidget(self.fallback_input, 1)

        # Ctrl+Z / Ctrl+Y inside the metadata controls go to the shared entry history.
        self._history_key_widgets: tuple[QWidget, ...] = (self.hotspot_x_input, self.hotspot_y_input, self.fallback_input)
        fallback_line_edit = self.fallback_input.lineEdit()
        if fallback_line_edit is not None:
            self._history_key_widgets += (fallback_line_edit,)
        for widget in self._history_key_widgets:
            widget.installEventFilter(self)
        editor_layout.addWidget(self.hotspot_row, 0)
        editor_layout.addWidget(self.fallback_row, 0)

        svg_label = QLabel("SVG CODE")
        svg_label.setObjectName("PanelLabel")
        editor_layout.addWidget(svg_label)
        self.editor_svg_input = FlashTextEdit()
        self.editor_svg_input.setObjectName("EditorSvgInput")
        self.editor_svg_input.setAcceptRichText(False)
        self.editor_svg_input.setUndoRedoEnabled(False)
        self.editor_svg_input.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.editor_svg_input.setMinimumHeight(SVG_CODE_MIN_HEIGHT)
        install_polished_scrollbars(self.editor_svg_input, "#18181d")
        self.editor_svg_input.setFont(monospace_font(10))
        self.editor_svg_input.textChanged.connect(self.on_editor_svg_changed)
        self.editor_svg_input.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.editor_svg_input.customContextMenuRequested.connect(
            lambda position: self.show_editor_context_menu(self.editor_svg_input, position)
        )
        self.editor_svg_input.installEventFilter(self)
        editor_layout.addWidget(self.editor_svg_input, 1)

        editor_tools = QFrame()
        editor_tools.setObjectName("EditorToolBar")
        tools_layout = QHBoxLayout(editor_tools)
        tools_layout.setContentsMargins(0, 0, 0, 0)
        tools_layout.setSpacing(8)
        self.editor_clear_button = self._make_tool_button("Clear", self.clear_editor_svg, tools_layout)
        self.editor_paste_button = self._make_tool_button("Paste", self.paste_editor_svg, tools_layout)
        tools_layout.addStretch(1)
        self.editor_copy_button = self._make_tool_button("Copy SVG Code", self.copy_editor_svg, tools_layout)
        self.editor_export_button = self._make_tool_button("Export .svg", self.export_selected_svg, tools_layout)
        editor_layout.addWidget(editor_tools)
        body.addWidget(self.editor_panel, 0)

        self.drop_overlay = GalleryDropOverlay(self.gallery_panel)
        self.setAcceptDrops(True)

    def _make_hotspot_spin(self, axis: str, tooltip: str, layout: QHBoxLayout) -> HotspotSpinBox:
        axis_label = QLabel(axis)
        axis_label.setObjectName("HotspotAxis")
        axis_label.setFixedSize(26, 26)
        axis_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(axis_label, 0, Qt.AlignmentFlag.AlignVCenter)
        spin = HotspotSpinBox()
        spin.setObjectName("HotspotSpin")
        spin.setRange(0, 24)
        spin.setMinimumWidth(72)
        spin.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        spin.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        spin.setKeyboardTracking(False)
        spin.setToolTip(tooltip)
        spin.valueChanged.connect(self.on_hotspot_changed)
        layout.addWidget(spin, 1)
        return spin

    @staticmethod
    def _make_tool_button(text: str, handler, layout: QHBoxLayout) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("EditorToolButton")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(handler)
        layout.addWidget(button, 0)
        return button

    def _setup_shortcuts(self) -> None:
        self._shortcuts: list[QShortcut] = []
        specs = [
            ("Ctrl+=", lambda: self.adjust_tile_size(TILE_ZOOM_STEP)),
            ("Ctrl++", lambda: self.adjust_tile_size(TILE_ZOOM_STEP)),
            ("Ctrl+-", lambda: self.adjust_tile_size(-TILE_ZOOM_STEP)),
            ("Ctrl+Z", self.undo_selected),
            ("Ctrl+Y", self.redo_selected),
            ("Ctrl+Shift+Z", self.redo_selected),
            ("Ctrl+S", self.save_active),
        ]
        for sequence, handler in specs:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(handler)
            self._shortcuts.append(shortcut)

    # ------------------------------------------------------- mode/identity --
    def _apply_mode(self) -> None:
        kind = self.doc.kind
        noun = kind.noun
        is_cursor = kind is CURSOR_KIND
        self.toggle.setVisible(self.docs["cursor"].present)
        self.toggle.set_mode(self.mode)
        self.editor_caption_label.setText("CURSOR LABEL" if is_cursor else "ICON LABEL")
        self.editor_name_input.setPlaceholderText(f"{noun}-name")
        self.save_button.setText(f"Save {kind.file_name}")
        self.add_button.setText(f"Add {noun}")
        self.hotspot_row.setVisible(is_cursor)
        self.fallback_row.setVisible(is_cursor)
        self.undo_button.setToolTip(f"Undo the last edit to the selected {noun}  (Ctrl+Z)")
        self.redo_button.setToolTip(f"Redo the last edit to the selected {noun}  (Ctrl+Y or Ctrl+Shift+Z)")
        self.editor_clear_button.setToolTip(f"Clear the SVG code for the selected {noun}.")
        self.editor_paste_button.setToolTip("Replace the SVG code with the current clipboard text.")
        self.editor_copy_button.setToolTip(f"Copy the selected {noun}'s SVG code.")
        self.editor_export_button.setToolTip(f"Export the selected {noun} as an SVG file.")
        self.save_button.setToolTip(f"Save {kind.file_name}  (Ctrl+S)")
        self._apply_identity()
        self._refresh_dirty_state()
        self.update_editor_from_selection()
        self.refresh_gallery()

    def _apply_identity(self) -> None:
        identity = self.doc.identity
        kind = self.doc.kind
        icon_svg = self.docs["icon"].identity.header_icon_svg or DEFAULT_PROGRAM_ICON_SVG
        what = "title and icon" if kind.has_icon else "title"
        self.identity_header.set_identity(
            kind.gallery_header(identity.title),
            icon_svg,
            f"{kind.window_title(identity.title)}\nDouble-click to edit this program's {what}.",
        )
        if icon_svg != self._window_icon_svg:
            self._window_icon_svg = icon_svg
            icon = build_svg_icon(icon_svg)
            self.setWindowIcon(icon)
            app = QApplication.instance()
            if app is not None:
                app.setWindowIcon(icon)

    def _refresh_dirty_state(self) -> None:
        doc = self.doc
        can_save = doc.dirty and doc.editable
        self.save_button.setEnabled(can_save)
        self.save_button.setProperty("dirty", "true" if can_save else "false")
        repolish(self.save_button)
        title = doc.kind.window_title(doc.identity.title)
        if title != self._display_title:
            self._display_title = title
            app = QApplication.instance()
            if app is not None:
                app.setApplicationName(title)
                # Qt appends the display name to window titles that lack it.
                app.setApplicationDisplayName(title)
        any_dirty = any(document.dirty for document in self.docs.values())
        self.setWindowTitle(title + (" *" if any_dirty else ""))

    def switch_mode(self, mode: str) -> None:
        if mode == self.mode or mode not in self.docs or not self.docs[mode].present:
            self.toggle.set_mode(self.mode)
            return
        self.finish_history_edit()
        self.mode = mode
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self._apply_mode()
        self._report_load_error()

    def _report_load_error(self) -> None:
        doc = self.doc
        if doc.present and doc.load_error and not doc.error_reported:
            doc.error_reported = True
            QMessageBox.critical(
                self,
                f"Could not load {doc.kind.file_name}",
                f"{doc.load_error}\n\nEditing is disabled so the file cannot be overwritten. "
                "Fix the file in a text editor, then reopen this editor.",
            )

    def edit_identity(self) -> None:
        doc = self.doc
        if doc.present and doc.load_error:
            QMessageBox.warning(
                self,
                "Sheet not loaded",
                f"{doc.kind.file_name} could not be loaded, so its identity can't be edited.\n\n{doc.load_error}",
            )
            return
        self.finish_history_edit()
        current, saved = doc.identity, doc.saved_identity
        if not doc.present:  # Only the icon sheet can be missing: the dialog offers Create Icon JS.
            current = saved = EditorConfig(self.folder.name.strip() or "Program")
        files = ProgramFileActions(
            self.editor_source.name,
            self.existing_program_file,
            lambda key, identity: self.create_program_file(key, identity, doc.kind),
        )
        dialog = IdentityDialog(self, doc.kind, current, saved, self.folder, files, sheet_present=doc.present)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result_identity is None or not doc.editable:
            return
        if dialog.result_identity != doc.identity:
            doc.identity = dialog.result_identity
            self._apply_identity()
            self._refresh_dirty_state()

    def existing_program_file(self, key: str) -> str:
        """Name of this program's existing "icon" / "cursor" sheet or editor "shortcut" ("" if none)."""
        if key == "shortcut":
            shortcuts = find_editor_shortcuts(self.folder, self.editor_source.name)
            return shortcuts[0].name if shortcuts else ""
        path = self.docs[key].path
        return path.name if path.exists() else ""

    def create_program_file(
        self, key: str, identity: EditorConfig, kind: SheetKind
    ) -> tuple[str, EditorConfig | None]:
        """Create a missing sheet or shortcut beside the editor (never rewriting one) and refresh."""
        existing = self.existing_program_file(key)
        if existing:
            raise IconFormatError(f"{existing} already exists here, so it was left unchanged.")
        if key == "shortcut":
            if sys.platform != "win32":
                raise IconFormatError("Shortcuts can only be created on Windows.")
            if kind is not ICON_KIND:  # Cursor sheets show the icon sheet's logo.
                identity = replace(identity, header_icon_svg=self.docs["icon"].identity.header_icon_svg)
            result = NewProgramResult(self.folder, self.editor_source)
            add_editor_shortcut(result, identity)
            links = [path for path in result.created if path.suffix.lower() == ".lnk"]
            if not links:
                raise IconFormatError(" ".join(result.notes) or "The shortcut could not be created.")
            return " ".join([f"Created {links[0].name}.", *result.notes]), None

        doc = self.docs[key]
        if key == "icon":
            text = new_icon_sheet_text(identity)
        else:
            text = new_cursor_sheet_text(EditorConfig(identity.title))
        write_text_atomic(doc.path, text, must_not_exist=True)
        doc.load()
        self._apply_mode()
        self._report_load_error()
        return f"Created {doc.path.name}.", doc.saved_identity if key == "icon" else None

    # ----------------------------------------------------- new program sheet --
    def create_new_sheet(self) -> None:
        self.finish_history_edit()
        start = self.folder if not self.docs["icon"].present else None
        dialog = NewSheetDialog(self, start, self.editor_source.name)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result_request is None:
            return
        request = dialog.result_request
        same_folder = os.path.normcase(str(request.folder)) == os.path.normcase(str(self.folder))
        target_editor = request.folder / self.editor_source.name
        replace_editor = False
        if target_editor.exists() and not same_folder:
            answer = QMessageBox.question(
                self,
                "Replace the editor?",
                f"{target_editor.name} already exists in:\n{request.folder}\n\n"
                "Replace it with this version of the editor?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            replace_editor = answer == QMessageBox.StandardButton.Yes

        try:
            result = create_program_files(
                request.folder,
                request.identity,
                with_cursors=request.with_cursors,
                editor_source=self.editor_source,
                replace_editor=replace_editor,
            )
        except (OSError, IconFormatError) as error:
            QMessageBox.critical(self, "Could not create the sheet", str(error))
            return

        if same_folder:
            self._reload_created_sheets(result)
        else:
            try:
                launch_editor_process(result.editor_path)
            except OSError as error:
                QMessageBox.warning(
                    self,
                    "Sheet created",
                    f"The new sheet was created in:\n{result.folder}\n\n"
                    f"Its editor could not be opened automatically ({error}). "
                    f"Open {result.editor_path.name} in that folder to start editing.",
                )
                return
        if result.notes:
            QMessageBox.information(self, "Sheet created", "\n".join(result.notes))

    def _reload_created_sheets(self, result: NewProgramResult) -> None:
        created = {os.path.normcase(str(path)) for path in result.created}
        for document in self.docs.values():
            if os.path.normcase(str(document.path)) in created and not document.dirty:
                document.load()
        self.mode = "icon"
        self._apply_mode()
        self._report_load_error()

    # ------------------------------------------------------ gallery/select --
    def filtered_records(self) -> list[IconRecord]:
        """Entries whose name contains the search text ("arrow up" also finds "arrow-up")."""
        query = self.search_input.text().strip().lower()
        if not query:
            return list(self.doc.records)
        kebab = normalize_name_live(query)
        return [
            record
            for record in self.doc.records
            if query in record.name.lower() or (kebab and kebab in record.name.lower())
        ]

    def _empty_gallery_text(self) -> str:
        doc = self.doc
        kind = doc.kind
        if not doc.present and kind is ICON_KIND:
            return (
                f"There is no {kind.file_name} in this folder yet.\n"
                "Double-click the title above and click Create Icon JS to create one here."
            )
        if doc.load_error:
            return f"{kind.file_name} could not be loaded, so editing is disabled to protect it.\n\n{doc.load_error}"
        if not doc.records:
            return f"No {kind.noun}s yet. Click Add {kind.noun} or drop .svg files here."
        return "No SVG names match that search."

    def refresh_gallery(self) -> None:
        self._gallery_refresh_timer.stop()
        doc = self.doc
        matches = self.filtered_records()
        self.meta_label.setText(f"{len(matches)} / {len(doc.records)} {doc.kind.meta_noun} from {doc.kind.file_name}")
        self.identity_header.updateGeometry()
        self.identity_header.update()
        self.gallery.set_entries(matches, doc.selected_uid, self._empty_gallery_text())

    def _refresh_gallery_after_edit(self) -> None:
        # A rename re-sorts the entry, so keep the tile being edited in view.
        self.refresh_gallery()
        self.gallery.ensure_visible(self.doc.selected_uid)

    def select_uid(self, uid: int) -> None:
        if self.doc.index_of(uid) is None:
            return
        self.finish_history_edit()
        self.doc.selected_uid = uid
        self.update_editor_from_selection()
        self.gallery.set_selected(uid)

    def update_buttons(self) -> None:
        doc = self.doc
        has_selection = doc.editable and doc.selected_index() is not None
        self.add_button.setEnabled(doc.editable)
        self.delete_button.setEnabled(has_selection)
        for widget in (
            self.editor_name_input,
            self.editor_svg_input,
            self.editor_clear_button,
            self.editor_paste_button,
            self.editor_copy_button,
            self.editor_export_button,
            self.hotspot_x_input,
            self.hotspot_y_input,
            self.fallback_input,
        ):
            widget.setEnabled(has_selection)
        history = doc.histories.get(doc.selected_uid) if has_selection else None
        self.undo_button.setEnabled(bool(history and history.can_undo))
        self.redo_button.setEnabled(bool(history and history.can_redo))

    # -------------------------------------------------------- editor panel --
    def update_editor_from_selection(self) -> None:
        record = self.doc.selected_record()
        self._updating_editor = True
        try:
            if record is None:
                self.editor_name_input.clear()
                self.editor_svg_input.clear()
            else:
                self.editor_name_input.setText(record.name)
                self.editor_svg_input.setPlainText(record.svg)
            if self.doc.kind is CURSOR_KIND:
                self._sync_hotspot_controls(record)
        finally:
            self._updating_editor = False
        self.update_buttons()
        self.validate_selected()

    def set_field_validation(self, widget: QWidget, message: str) -> None:
        widget.setProperty("state", "error" if message else "")
        widget.setToolTip(message)
        repolish(widget)

    def validate_selected(self) -> None:
        record = self.doc.selected_record()
        svg_message = self._refresh_preview(record)
        if record is None:
            for widget in (self.editor_name_input, self.editor_svg_input, self.fallback_input):
                self.set_field_validation(widget, "")
            return
        self.set_field_validation(self.editor_name_input, self.validate_name_for_editor(record))
        self.set_field_validation(self.editor_svg_input, svg_message)
        self.set_field_validation(self.fallback_input, self.validate_fallback_for_editor(record))

    def _refresh_preview(self, record: IconRecord | None) -> str:
        """Render the large preview at the size its label has room for; return the SVG error ("" if valid)."""
        preview = self.editor_preview
        side = preview.preview_side()
        ratio = screen_ratio(preview)
        if record is None:
            preview.setPixmap(render_invalid_pixmap(side, f"No {self.doc.kind.noun}", ratio))
            preview.clear_hotspot_geometry()
            return ""

        svg_ok, svg_message, normalized = validate_svg_text(record.svg)
        if not svg_ok:
            preview.setPixmap(render_invalid_pixmap(side, "Invalid SVG", ratio))
            preview.clear_hotspot_geometry()
            return svg_message

        hotspot = record.hotspot if self.doc.kind is CURSOR_KIND else None
        preview.setPixmap(render_svg_artboard_pixmap(normalized, side, "#a7a7b0", hotspot=hotspot, ratio=ratio))
        if hotspot is None:
            preview.clear_hotspot_geometry()
            return ""
        artboard_rect, board_width, board_height = svg_artboard_preview_geometry(normalized, side)
        preview.set_hotspot_geometry(artboard_rect, board_width, board_height, hotspot)
        self._update_hotspot_ranges(record, (hotspot_limit(board_width), hotspot_limit(board_height)))
        return ""

    def validate_name_for_editor(self, record: IconRecord) -> str:
        noun = self.doc.kind.noun
        if not record.name:
            return f"{noun.capitalize()} label cannot be empty."
        if not NAME_RE.fullmatch(record.name):
            return f"{noun.capitalize()} label must be lowercase kebab-case, for example {noun}-one."
        if sum(1 for item in self.doc.records if item.name == record.name) > 1:
            return f'The {noun} label "{record.name}" is already used.'
        return ""

    def validate_fallback_for_editor(self, record: IconRecord) -> str:
        if self.doc.kind is not CURSOR_KIND:
            return ""
        if (record.fallback or "").strip().lower() not in CURSOR_FALLBACK_KEYWORDS:
            return "Fallback must be a CSS cursor keyword, for example crosshair."
        return ""

    @staticmethod
    def _artboard_dims(svg: str) -> tuple[int, int]:
        ok, _, normalized = validate_svg_text(svg)
        if not ok:
            return 9999, 9999
        width, height = svg_artboard_size(normalized)
        return hotspot_limit(width), hotspot_limit(height)

    def _sync_hotspot_controls(self, record: IconRecord | None) -> None:
        if record is None:
            self.hotspot_x_input.setValue(0)
            self.hotspot_y_input.setValue(0)
            self.fallback_input.setCurrentText(DEFAULT_CURSOR_FALLBACK)
            return
        board_width, board_height = self._artboard_dims(record.svg)
        hotspot_x, hotspot_y = record.hotspot or (0, 0)
        # Edits are clamped to the artboard, but a saved value is always shown as it is.
        self.hotspot_x_input.setMaximum(max(board_width, hotspot_x))
        self.hotspot_y_input.setMaximum(max(board_height, hotspot_y))
        self.hotspot_x_input.setValue(hotspot_x)
        self.hotspot_y_input.setValue(hotspot_y)
        self.fallback_input.setCurrentText(record.fallback or DEFAULT_CURSOR_FALLBACK)

    def _update_hotspot_ranges(self, record: IconRecord, board: tuple[int, int]) -> None:
        """Follow artboard changes while typing SVG without ever moving the hotspot."""
        board_width, board_height = board
        hotspot_x, hotspot_y = record.hotspot or (0, 0)
        was_updating = self._updating_editor
        self._updating_editor = True
        try:
            self.hotspot_x_input.setMaximum(max(board_width, hotspot_x, self.hotspot_x_input.value()))
            self.hotspot_y_input.setMaximum(max(board_height, hotspot_y, self.hotspot_y_input.value()))
        finally:
            self._updating_editor = was_updating

    # ------------------------------------------------------------- history --
    def _on_history_coalesce_timeout(self) -> None:
        # A hotspot drag stays one history step however long the pointer pauses.
        if not self._hotspot_drag_active:
            self.finish_history_edit()

    def finish_history_edit(self) -> None:
        self._history_coalesce_timer.stop()
        self._history_edit_uid = None
        self._history_edit_field = None
        self._history_edit_group = None
        self._pending_history_cursor = None

    def _editor_cursor_state(self, edit_field: str) -> tuple[int, int]:
        if edit_field == "name":
            position = self.editor_name_input.cursorPosition()
            start = self.editor_name_input.selectionStart()
            if start < 0:
                return position, position
            end = start + len(self.editor_name_input.selectedText())
            return position, (end if position == start else start)
        if edit_field == "svg":
            cursor = self.editor_svg_input.textCursor()
            return cursor.position(), cursor.anchor()
        return 0, 0

    def _capture_history_cursor(self, widget: QWidget) -> None:
        record = self.doc.selected_record()
        if record is None:
            self._pending_history_cursor = None
            return
        edit_field = "name" if widget is self.editor_name_input else "svg"
        position, anchor = self._editor_cursor_state(edit_field)
        self._pending_history_cursor = (record.uid, edit_field, position, anchor)

    def _take_history_cursor_before(self, record: IconRecord, edit_field: str, fallback: tuple[int, int]) -> tuple[int, int]:
        pending = self._pending_history_cursor
        self._pending_history_cursor = None
        if pending is not None and pending[0] == record.uid and pending[1] == edit_field:
            return pending[2], pending[3]
        return fallback

    def _record_history(self, old: IconRecord, new: IconRecord, edit_field: str) -> None:
        doc = self.doc
        history = doc.histories.get(new.uid)
        if history is None:
            history = IconHistory.for_icon(old)
            doc.histories[new.uid] = history
        elif history.current.content != old.content:
            history.reconcile_current(old)

        cursor = self._editor_cursor_state(edit_field)
        before = self._take_history_cursor_before(old, edit_field, cursor)
        same_group = (
            (self._history_coalesce_timer.isActive() or (edit_field == "hotspot" and self._hotspot_drag_active))
            and self._history_edit_uid == new.uid
            and self._history_edit_field == edit_field
            and self._history_edit_group is not None
        )
        if not same_group:
            self.finish_history_edit()
            self._history_edit_uid = new.uid
            self._history_edit_field = edit_field
            self._history_edit_group = next(self._history_group_counter)

        history.record(new, edit_field=edit_field, edit_group=self._history_edit_group, cursor=cursor, before_cursor=before)
        self._history_coalesce_timer.start(ICON_HISTORY_COALESCE_MS)
        self.update_buttons()

    def undo_selected(self) -> None:
        self._step_history(undo=True)

    def redo_selected(self) -> None:
        self._step_history(undo=False)

    def _step_history(self, *, undo: bool) -> None:
        self.finish_history_edit()
        record = self.doc.selected_record()
        history = self.doc.histories.get(record.uid) if record is not None else None
        restore = (history.undo() if undo else history.redo()) if history is not None else None
        if record is None or restore is None:
            self.update_buttons()
            return
        self._apply_history_restore(record.uid, restore)

    def _apply_history_restore(self, uid: int, restore: IconHistoryRestore) -> None:
        doc = self.doc
        index = doc.index_of(uid)
        if index is None:
            return
        self._gallery_refresh_timer.stop()
        records = list(doc.records)
        records[index] = restore.applied_to(records[index])
        doc.records = sorted_icons(records)
        doc.selected_uid = uid
        self._refresh_dirty_state()
        self.update_editor_from_selection()
        self._refresh_gallery_after_edit()
        self._restore_editor_cursor(restore.edit_field, *restore.cursor)

    def _restore_editor_cursor(self, edit_field: str | None, position: int, anchor: int) -> None:
        if edit_field == "name":
            length = len(self.editor_name_input.text())
            position = max(0, min(position, length))
            anchor = max(0, min(anchor, length))
            self.editor_name_input.setFocus(Qt.FocusReason.ShortcutFocusReason)
            if position == anchor:
                self.editor_name_input.setCursorPosition(position)
            else:
                self.editor_name_input.setSelection(anchor, position - anchor)
        elif edit_field == "svg":
            length = len(self.editor_svg_input.toPlainText())
            position = max(0, min(position, length))
            anchor = max(0, min(anchor, length))
            cursor = self.editor_svg_input.textCursor()
            cursor.setPosition(anchor)
            cursor.setPosition(position, QTextCursor.MoveMode.KeepAnchor)
            self.editor_svg_input.setTextCursor(cursor)
            self.editor_svg_input.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def _build_editor_context_menu(self, widget: QWidget) -> QMenu:
        menu = widget.createStandardContextMenu()
        # The widget's own Undo/Redo use a separate history and must never be reachable.
        for action in list(menu.actions()):
            menu.removeAction(action)
            if action.isSeparator():
                break
        first = menu.actions()[0] if menu.actions() else None
        history = self.doc.histories.get(self.doc.selected_uid) if self.doc.selected_uid is not None else None
        undo_action = QAction("Undo\tCtrl+Z", menu)
        undo_action.setObjectName("IconHistoryUndoAction")
        undo_action.setEnabled(bool(history and history.can_undo))
        undo_action.triggered.connect(self.undo_selected)
        redo_action = QAction("Redo\tCtrl+Y", menu)
        redo_action.setObjectName("IconHistoryRedoAction")
        redo_action.setEnabled(bool(history and history.can_redo))
        redo_action.triggered.connect(self.redo_selected)
        if first is None:
            menu.addAction(undo_action)
            menu.addAction(redo_action)
            menu.addSeparator()
        else:
            menu.insertAction(first, undo_action)
            menu.insertAction(first, redo_action)
            menu.insertSeparator(first)
        return menu

    def show_editor_context_menu(self, widget: QWidget, position) -> None:
        self.finish_history_edit()
        self._capture_history_cursor(widget)
        menu = self._build_editor_context_menu(widget)
        menu.exec(widget.mapToGlobal(position))
        self.finish_history_edit()
        menu.deleteLater()

    def _perform_atomic_editor_action(self, widget: QWidget, action) -> None:
        self.finish_history_edit()
        self._capture_history_cursor(widget)
        action()
        self.finish_history_edit()

    @staticmethod
    def _history_shortcut_direction(event) -> str | None:
        if event.matches(QKeySequence.StandardKey.Redo):
            return "redo"
        if event.matches(QKeySequence.StandardKey.Undo):
            return "undo"
        modifiers = event.modifiers()
        control = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        if not control or modifiers & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier):
            return None
        if event.key() == Qt.Key.Key_Z:
            return "redo" if shift else "undo"
        if event.key() == Qt.Key.Key_Y and not shift:
            return "redo"
        return None

    # ------------------------------------------------------------- editing --
    def replace_selected(
        self,
        *,
        name: str | None = None,
        svg: str | None = None,
        hotspot: tuple[int, int] | None = None,
        fallback: str | None = None,
        history_field: str | None = None,
    ) -> None:
        doc = self.doc
        index = doc.selected_index()
        if index is None or not doc.editable:
            return
        old = doc.records[index]
        new = IconRecord(
            old.name if name is None else name,
            old.svg if svg is None else svg,
            old.uid,
            old.hotspot if hotspot is None else hotspot,
            old.fallback if fallback is None else fallback,
            old.meta_extra,
        )
        if new == old:
            return
        records = list(doc.records)
        records[index] = new
        doc.records = sorted_icons(records)
        if history_field is not None:
            self._record_history(old, new, history_field)
        self._refresh_dirty_state()
        self.validate_selected()
        # Debounced so per-keystroke edits do not re-sort and repaint the gallery each time.
        self._gallery_refresh_timer.start(120)

    def on_editor_name_edited(self, text: str) -> None:
        if self._updating_editor or self._normalizing_name:
            return
        normalized = normalize_name_live(text)
        if normalized != text:
            prefix = normalize_name_live(text[: self.editor_name_input.cursorPosition()])
            self._normalizing_name = True
            self.editor_name_input.setText(normalized)
            self.editor_name_input.setCursorPosition(len(prefix))
            self._normalizing_name = False
        self.replace_selected(name=normalized, history_field="name")

    def on_editor_svg_changed(self) -> None:
        if self._updating_editor:
            return
        self.replace_selected(svg=self.editor_svg_input.toPlainText(), history_field="svg")

    def on_hotspot_changed(self, _value: int = 0) -> None:
        if self._updating_editor or self.doc.selected_record() is None:
            return
        self.replace_selected(
            hotspot=(self.hotspot_x_input.value(), self.hotspot_y_input.value()),
            history_field="hotspot",
        )

    def on_preview_hotspot_drag_started(self) -> None:
        if self.doc.kind is not CURSOR_KIND or self.doc.selected_record() is None:
            return
        self.finish_history_edit()
        self._hotspot_drag_active = True

    def on_preview_hotspot_dragged(self, hotspot_x: int, hotspot_y: int) -> None:
        record = self.doc.selected_record()
        hotspot = (hotspot_x, hotspot_y)
        if self.doc.kind is not CURSOR_KIND or record is None or record.hotspot == hotspot:
            return
        self._updating_editor = True
        try:
            self.hotspot_x_input.setValue(hotspot_x)
            self.hotspot_y_input.setValue(hotspot_y)
        finally:
            self._updating_editor = False
        self.replace_selected(hotspot=hotspot, history_field="hotspot")

    def on_preview_hotspot_drag_finished(self) -> None:
        self._hotspot_drag_active = False
        self.finish_history_edit()

    def on_fallback_changed(self, text: str) -> None:
        if self._updating_editor or self.doc.selected_record() is None:
            return
        self.replace_selected(fallback=text.strip(), history_field="fallback")

    def add_entry(self) -> None:
        doc = self.doc
        if not doc.editable:
            return
        self.finish_history_edit()
        name = unique_icon_name(f"new-{doc.kind.noun}", {record.name for record in doc.records})
        record = doc.make_record(name, DEFAULT_SVG)
        doc.records = sorted_icons([*doc.records, record])
        doc.histories[record.uid] = IconHistory.for_icon(record)
        doc.selected_uid = record.uid
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self._refresh_dirty_state()
        self.update_editor_from_selection()
        self.refresh_gallery()
        self.gallery.ensure_visible(record.uid)

    def delete_selected(self) -> None:
        doc = self.doc
        self.finish_history_edit()
        index = doc.selected_index()
        if index is None or not doc.editable:
            return
        record = doc.records[index]
        records = list(doc.records)
        del records[index]
        doc.records = records
        doc.histories.pop(record.uid, None)
        doc.selected_uid = records[min(index, len(records) - 1)].uid if records else None
        self._refresh_dirty_state()
        self.update_editor_from_selection()
        self.refresh_gallery()

    # --------------------------------------------------------- code tools --
    def clear_editor_svg(self) -> None:
        if self.doc.selected_record() is None:
            return
        self._perform_atomic_editor_action(self.editor_svg_input, self.editor_svg_input.clear)
        self.editor_svg_input.show_confirmation_flash(CONFIRMATION_FLASH_CLEAR_COLOR)
        self.editor_svg_input.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def paste_editor_svg(self) -> None:
        if self.doc.selected_record() is None:
            return
        text = QGuiApplication.clipboard().text()
        self._perform_atomic_editor_action(self.editor_svg_input, lambda: self.editor_svg_input.setPlainText(text))
        self.editor_svg_input.show_confirmation_flash(CONFIRMATION_FLASH_PASTE_COLOR)
        self.editor_svg_input.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def copy_editor_svg(self) -> None:
        if self.doc.selected_record() is None:
            return
        QGuiApplication.clipboard().setText(self.editor_svg_input.toPlainText())
        self.editor_svg_input.show_confirmation_flash(CONFIRMATION_FLASH_COPY_COLOR)

    def export_selected_svg(self) -> None:
        record = self.doc.selected_record()
        if record is None:
            return
        ok, message, normalized = validate_svg_text(self.editor_svg_input.toPlainText())
        if not ok:
            self.set_field_validation(self.editor_svg_input, message)
            self.editor_svg_input.setFocus(Qt.FocusReason.ShortcutFocusReason)
            return
        export_dir = self._last_export_dir if self._last_export_dir.exists() else self.folder
        default_path = export_dir / f"{normalize_name_final(record.name) or self.doc.kind.noun}.svg"
        selected, _ = QFileDialog.getSaveFileName(self, "Export SVG", str(default_path), "SVG files (*.svg);;All files (*.*)")
        if not selected:
            return
        export_path = Path(selected)
        if export_path.suffix.lower() != ".svg":
            # Append rather than replace the typed extension, and confirm any file that
            # the dialog's own overwrite prompt never saw.
            export_path = export_path.with_name(export_path.name + ".svg")
            if export_path.exists():
                answer = QMessageBox.question(
                    self,
                    "Replace file?",
                    f"{export_path.name} already exists in:\n{export_path.parent}\n\nReplace it?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
        try:
            write_text_atomic(export_path, normalized + "\n")
        except OSError as error:
            QMessageBox.critical(self, "Could not export SVG", str(error))
            return
        self._last_export_dir = export_path.parent

    # --------------------------------------------------------------- save --
    def validate_for_save(self, doc: SheetDocument) -> tuple[list[IconRecord] | None, tuple[int, str, str] | None]:
        """Normalized records ready to write, or the first (uid, field, message) failure."""
        noun = doc.kind.noun
        used: set[str] = set()
        normalized: list[IconRecord] = []
        for record in doc.records:
            name = normalize_name_final(record.name)
            if not name:
                return None, (record.uid, "name", f"Cannot save: one {noun} has an empty label.")
            if not NAME_RE.fullmatch(name):
                return None, (record.uid, "name", f'Cannot save: "{record.name}" is not valid lowercase kebab-case.')
            if name in used:
                return None, (record.uid, "name", f'Cannot save: duplicate {noun} label "{name}".')
            used.add(name)

            ok, message, svg = validate_svg_text(record.svg)
            if not ok:
                return None, (record.uid, "svg", f'Cannot save "{name}": {message}')

            fallback = record.fallback
            if record.is_cursor:
                fallback = (record.fallback or "").strip().lower()
                if fallback not in CURSOR_FALLBACK_KEYWORDS:
                    return None, (record.uid, "fallback", f'Cannot save "{name}": invalid fallback cursor "{fallback}".')
            normalized.append(IconRecord(name, svg, record.uid, record.hotspot, fallback, record.meta_extra))
        return sorted_icons(normalized), None

    def _focus_save_issue(self, uid: int, field_name: str, message: str) -> None:
        self.finish_history_edit()
        self.doc.selected_uid = uid
        self.update_editor_from_selection()
        self.refresh_gallery()
        self.gallery.ensure_visible(uid)
        widget = {"name": self.editor_name_input, "svg": self.editor_svg_input, "fallback": self.fallback_input}[field_name]
        widget.setFocus(Qt.FocusReason.ShortcutFocusReason)
        QToolTip.showText(widget.mapToGlobal(QPoint(12, widget.height())), message, widget)

    def save_active(self) -> bool:
        return self.save_document(self.doc)

    def save_document(self, doc: SheetDocument) -> bool:
        if not doc.dirty:
            return True
        if not doc.editable:
            return False
        self.finish_history_edit()
        records, failure = self.validate_for_save(doc)
        if records is None:
            if doc is self.doc and failure is not None:
                self._focus_save_issue(*failure)
            return False
        identity = doc.identity if doc.identity != doc.saved_identity else None
        try:
            doc.saved_text = doc.file.save(records, identity, expected_text=doc.saved_text)
        except (OSError, IconFormatError) as error:
            QMessageBox.critical(self, f"Could not save {doc.kind.file_name}", str(error))
            return False

        doc.records = records
        for record in records:
            history = doc.histories.get(record.uid)
            if history is None:
                doc.histories[record.uid] = IconHistory.for_icon(record)
            else:
                history.reconcile_current(record)
        doc.saved_records = list(records)
        doc.saved_identity = doc.identity
        self._refresh_dirty_state()
        if doc is self.doc:
            self.update_editor_from_selection()
            self.refresh_gallery()
        return True

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self.finish_history_edit()
        dirty = [doc for doc in self.docs.values() if doc.dirty]
        if not dirty:
            event.accept()
            return
        names = " and ".join(doc.kind.file_name for doc in dirty)
        answer = QMessageBox.question(
            self,
            "Unsaved changes",
            f"Save changes to {names} before closing?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if answer == QMessageBox.StandardButton.Cancel:
            event.ignore()
            return
        if answer == QMessageBox.StandardButton.Save:
            for doc in dirty:
                if doc is not self.doc:
                    self.switch_mode(doc.kind.key)
                if not self.save_document(doc):
                    event.ignore()
                    return
        event.accept()

    # ----------------------------------------------------------- drag/drop --
    def _drop_over_gallery(self) -> bool:
        return self.gallery_panel.rect().contains(self.gallery_panel.mapFromGlobal(QCursor.pos()))

    def _accepts_drop(self, event) -> bool:
        return bool(event.mimeData().hasUrls()) and self.doc.editable and self._drop_over_gallery()

    def _position_drop_overlay(self) -> None:
        self.drop_overlay.setGeometry(self.gallery.geometry())

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self.dragMoveEvent(event)

    def dragMoveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if self._accepts_drop(event):
            self._position_drop_overlay()
            self.drop_overlay.raise_()
            self.drop_overlay.show()
            event.acceptProposedAction()
            return
        self.drop_overlay.hide()
        event.ignore()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self.drop_overlay.hide()
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt method name
        self.drop_overlay.hide()
        if not self._accepts_drop(event):
            event.ignore()
            return
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile() and url.toLocalFile()]
        event.acceptProposedAction()
        if paths:
            skipped: list[str] = []
            self.import_svg_files(paths, skipped=skipped)
            if skipped:
                # Deferred so the drag source (e.g. Explorer) is released before the dialog opens.
                QTimer.singleShot(0, lambda: self._report_skipped_imports(skipped))

    def _report_skipped_imports(self, skipped: list[str]) -> None:
        shown = skipped[:12] + ([f"... and {len(skipped) - 12} more"] if len(skipped) > 12 else [])
        QMessageBox.warning(
            self,
            "Some SVG files were not added",
            f"{len(skipped)} SVG file(s) could not be added:\n\n" + "\n".join(shown),
        )

    def import_svg_files(self, paths: list[Path], *, skipped: list[str] | None = None) -> int:
        """Add the valid .svg files among ``paths``; describe the rejected ones in ``skipped``."""
        doc = self.doc
        if not doc.editable:
            return 0
        self.finish_history_edit()
        rejected = skipped if skipped is not None else []
        used = {record.name for record in doc.records}
        imported: list[IconRecord] = []
        for path in paths:
            if path.suffix.lower() != ".svg":
                continue
            try:
                raw = read_svg_file(path)
            except (OSError, UnicodeDecodeError) as error:
                rejected.append(f"{path.name}: could not be read ({getattr(error, 'strerror', None) or error}).")
                continue
            ok, message, normalized = validate_svg_text(strip_svg_prologue(raw))
            if not ok:
                rejected.append(f"{path.name}: {message}")
                continue
            name = unique_icon_name(normalize_name_final(path.stem) or doc.kind.noun, used)
            used.add(name)
            imported.append(doc.make_record(name, normalized))
        if not imported:
            return 0
        doc.records = sorted_icons([*doc.records, *imported])
        for record in imported:
            doc.histories[record.uid] = IconHistory.for_icon(record)
        doc.selected_uid = imported[-1].uid
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self._refresh_dirty_state()
        self.update_editor_from_selection()
        self.refresh_gallery()
        self.gallery.ensure_visible(doc.selected_uid)
        return len(imported)

    # --------------------------------------------------------------- zoom --
    def set_tile_size(self, size: int, *, from_slider: bool = False) -> None:
        size = max(TILE_ZOOM_MIN, min(TILE_ZOOM_MAX, int(round(size))))
        changed = size != self.tile_size
        self.tile_size = size
        if not from_slider and self.zoom_slider.value() != size:
            self.zoom_slider.blockSignals(True)
            self.zoom_slider.setValue(size)
            self.zoom_slider.blockSignals(False)
        self._update_zoom_ui()
        if changed:
            self.gallery.set_target_size(size)

    def adjust_tile_size(self, delta: int) -> None:
        self.set_tile_size(self.tile_size + delta)

    def reset_tile_size(self) -> None:
        self.set_tile_size(TILE_DEFAULT_SIZE)

    def _on_zoom_slider(self, value: int) -> None:
        self.set_tile_size(value, from_slider=True)
        QToolTip.showText(QCursor.pos(), f"{round(value / TILE_DEFAULT_SIZE * 100)}%", self.zoom_slider)

    def _update_zoom_ui(self) -> None:
        self.zoom_out_button.setEnabled(self.tile_size > TILE_ZOOM_MIN)
        self.zoom_in_button.setEnabled(self.tile_size < TILE_ZOOM_MAX)
        percent = round(self.tile_size / TILE_DEFAULT_SIZE * 100)
        self.zoom_slider.setToolTip(f"Tile size: {percent}%  ·  double-click to reset")

    # ------------------------------------------------------------- events --
    def showEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().showEvent(event)
        if not self._shown_once:
            self._shown_once = True
            QTimer.singleShot(0, self._report_load_error)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().resizeEvent(event)
        self._position_drop_overlay()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.reload_new_sheets()

    def reload_new_sheets(self) -> None:
        """Load sheets that were missing and have since appeared beside the editor.

        Another editor's Create sheet or BuildIconsJS.py may add them while this
        window is open. A missing sheet holds no edits, so this never discards work.
        """
        appeared = [document for document in self.docs.values() if not document.present and document.path.exists()]
        if not appeared:
            return
        self.finish_history_edit()
        for document in appeared:
            document.load()
        self._apply_mode()
        QTimer.singleShot(0, self._report_load_error)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt method name
        if watched in getattr(self, "_history_key_widgets", ()) and event.type() == QEvent.Type.KeyPress:
            direction = self._history_shortcut_direction(event)
            if direction is not None:
                self.undo_selected() if direction == "undo" else self.redo_selected()
                event.accept()
                return True

        if watched in (getattr(self, "editor_name_input", None), getattr(self, "editor_svg_input", None)):
            event_type = event.type()
            if event_type == QEvent.Type.FocusOut:
                self.finish_history_edit()
            elif event_type == QEvent.Type.KeyPress:
                direction = self._history_shortcut_direction(event)
                if direction is not None:
                    self.undo_selected() if direction == "undo" else self.redo_selected()
                    event.accept()
                    return True
                if event.matches(QKeySequence.StandardKey.Cut):
                    self._perform_atomic_editor_action(watched, watched.cut)
                    event.accept()
                    return True
                if event.matches(QKeySequence.StandardKey.Paste):
                    self._perform_atomic_editor_action(watched, watched.paste)
                    event.accept()
                    return True
                self._capture_history_cursor(watched)
            elif event_type in (QEvent.Type.InputMethod, QEvent.Type.Drop):
                self._capture_history_cursor(watched)
        return super().eventFilter(watched, event)


# =============================================================================
# 5. Single instance, style sheet and entry point
# =============================================================================

class SingleInstanceGuard(QObject):
    """One window per program folder; relaunching the same folder activates it."""

    def __init__(self, server_name: str, mutex_name: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.server_name = server_name
        self.mutex_name = mutex_name
        self.server = QLocalServer(self)
        self.window: QMainWindow | None = None
        self.mutex_handle: int | None = None
        self.notified_existing_instance = False
        self.listen_error = ""
        self.server.newConnection.connect(self._on_new_connection)

    def acquire(self) -> bool:
        if sys.platform == "win32":
            if not self._acquire_windows_mutex():
                if self.listen_error:
                    return False
                timer = QElapsedTimer()
                timer.start()
                while timer.elapsed() < 1500:
                    if self.notify_existing_instance(self.server_name):
                        self.notified_existing_instance = True
                        return False
                    QThread.msleep(50)
                if self._acquire_windows_mutex():
                    return self._listen_on_windows()
                if not self.listen_error:
                    self.listen_error = "Another instance is already running, but its window could not be activated."
                return False
            return self._listen_on_windows()

        if self.server.listen(self.server_name):
            return True
        if self.notify_existing_instance(self.server_name):
            self.notified_existing_instance = True
            return False
        QLocalServer.removeServer(self.server_name)
        if self.server.listen(self.server_name):
            return True
        self.listen_error = self.server.errorString()
        return False

    def _listen_on_windows(self) -> bool:
        QLocalServer.removeServer(self.server_name)
        if self.server.listen(self.server_name):
            return True
        self.listen_error = self.server.errorString()
        self.release()
        return False

    def release(self) -> None:
        self.server.close()
        if self.mutex_handle is None or sys.platform != "win32":
            return
        try:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self.mutex_handle))
        except (AttributeError, OSError):
            pass
        self.mutex_handle = None

    def set_window(self, window: QMainWindow) -> None:
        self.window = window

    def _acquire_windows_mutex(self) -> bool:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_bool

        ctypes.set_last_error(0)
        handle = kernel32.CreateMutexW(None, False, self.mutex_name)
        last_error = ctypes.get_last_error()
        if not handle:
            self.listen_error = f"Could not create the single-instance mutex. Windows error {last_error}."
            return False
        if last_error == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return False
        self.mutex_handle = handle
        return True

    @staticmethod
    def notify_existing_instance(server_name: str) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(server_name)
        if not socket.waitForConnected(250):
            socket.abort()
            return False
        socket.write(b"activate")
        socket.flush()
        socket.waitForBytesWritten(250)
        socket.disconnectFromServer()
        return True

    def _on_new_connection(self) -> None:
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.disconnectFromServer()
            socket.deleteLater()
        QTimer.singleShot(0, self.activate_window)

    def activate_window(self) -> None:
        if self.window is None:
            return
        if self.window.isMinimized():
            self.window.showNormal()
        else:
            self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.window.winId())
            if ctypes.windll.user32.IsIconic(hwnd):
                ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        except (AttributeError, OSError, TypeError, ValueError):
            pass


STYLE_SHEET = """
QWidget {
    background-color: #202024;
    color: #96969e;
    font-family: "Segoe UI";
    font-size: 13px;
}

QMainWindow#MainWindow,
QFrame#TopBar,
QFrame#DialogBody {
    background-color: #202024;
}

QFrame#GalleryPanel,
QWidget#IdentityHeader,
QWidget#ZoomControls,
QWidget#SegmentedToggle,
QWidget#EditorHistoryHeader,
QWidget#EditorNameRow,
QWidget#HotspotRow,
QWidget#FallbackRow,
QFrame#EditorToolBar,
QLabel#EditorPreview {
    background-color: transparent;
}

QAbstractScrollArea#GalleryScroll {
    border: 0;
    background-color: transparent;
}

QWidget#Gallery {
    background-color: #202024;
}

QFrame#EditorPanel {
    border: 1px solid #383840;
    border-radius: 16px;
    background-color: #24242a;
}

QLabel#Title {
    background-color: transparent;
    color: #a9a9b1;
    font-size: 22px;
    font-weight: 700;
}

QLabel#Meta {
    background-color: transparent;
    color: #76767f;
    font-size: 13px;
}

QLineEdit#SearchInput,
QLineEdit#EditorNameInput,
QLineEdit#DialogInput {
    min-height: 38px;
    padding: 0 14px;
    border: 1px solid #3a3a42;
    border-radius: 12px;
    background-color: #19191d;
    color: #c4c4cc;
    selection-background-color: #0a84ff;
}

QLineEdit#EditorNameInput {
    min-height: 42px;
}

QLineEdit#DialogInput {
    padding: 0 12px;
}

QLineEdit#DialogInput:focus,
QLineEdit#SearchInput:focus {
    border-color: #0a84ff;
}

QLineEdit#EditorNameInput[state="error"],
QLineEdit#DialogInput[state="error"] {
    border-color: #b44842;
    background-color: #211a1c;
}

QPushButton {
    min-height: 38px;
    padding: 0 16px;
    border: 1px solid #3b3b43;
    border-radius: 19px;
    background-color: #2a2a2f;
    color: #a9a9b1;
}

QPushButton:hover {
    border-color: #55555e;
    background-color: #303036;
    color: #c4c4cc;
}

QPushButton:disabled {
    border-color: #323239;
    background-color: #26262b;
    color: #5f5f68;
}

QPushButton#PrimaryButton,
QPushButton#SaveButton[dirty="true"] {
    border-color: #0a84ff;
    background-color: #0a3e78;
    color: #dbeeff;
}

QPushButton#PrimaryButton:hover,
QPushButton#SaveButton[dirty="true"]:hover {
    background-color: #0a4f99;
}

QPushButton#PrimaryButton:disabled {
    border-color: #323239;
    background-color: #26262b;
    color: #5f5f68;
}

QPushButton#DangerButton {
    border-color: #a33731;
    background-color: #331f20;
    color: #e58d88;
}

QPushButton#DangerButton:hover {
    border-color: #df453d;
    background-color: #432122;
}

QPushButton#DangerButton:disabled {
    border-color: #3a2a2b;
    background-color: #282226;
    color: #66585a;
}

QPushButton[toolbar="true"] {
    border-radius: 12px;
}

QPushButton#CreateSheetButton {
    border-color: #a47132;
    background-color: #392b1c;
    color: #ffd287;
    font-weight: 600;
}

QPushButton#CreateSheetButton:hover {
    border-color: #c5934b;
    background-color: #48341f;
}

QPushButton#CreateSheetButton:focus {
    border-color: #ffd287;
}

QPushButton#CreateSheetButton:pressed {
    background-color: #50381e;
}

QSlider#ZoomSlider {
    min-height: 24px;
    background-color: transparent;
}

QSlider#ZoomSlider::groove:horizontal {
    height: 5px;
    border-radius: 2px;
    background-color: #34343c;
}

QSlider#ZoomSlider::sub-page:horizontal {
    height: 5px;
    border-radius: 2px;
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0a6fd6, stop:1 #2a97ff);
}

QSlider#ZoomSlider::add-page:horizontal {
    height: 5px;
    border-radius: 2px;
    background-color: #34343c;
}

QSlider#ZoomSlider::handle:horizontal {
    width: 15px;
    height: 15px;
    margin: -6px 0;
    border-radius: 8px;
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffffff, stop:1 #dcdce3);
    border: 1px solid #202027;
}

QSlider#ZoomSlider::handle:horizontal:hover,
QSlider#ZoomSlider::handle:horizontal:pressed {
    background-color: #ffffff;
    border-color: #0a84ff;
}

QFrame#EditorPreviewCard {
    border: 1px solid #3b3b43;
    border-radius: 14px;
    background-color: #2b2b31;
}

QLabel#PanelLabel {
    background-color: transparent;
    color: #81818a;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}

QPushButton#HistoryButton {
    min-width: 52px;
    min-height: 26px;
    max-height: 26px;
    padding: 0 10px;
    border: 1px solid #3f3f48;
    border-radius: 10px;
    background-color: #29292f;
    color: #aaaab3;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#HistoryButton:hover,
QPushButton#EditorToolButton:hover {
    border-color: #5a5a64;
    background-color: #323238;
    color: #d1d1d8;
}

QPushButton#HistoryButton:pressed,
QPushButton#EditorToolButton:pressed {
    border-color: #0a84ff;
    background-color: #233a50;
    color: #e3f1ff;
}

QPushButton#HistoryButton:disabled,
QPushButton#EditorToolButton:disabled {
    border-color: #33333a;
    background-color: #25252a;
    color: #5f5f68;
}

QTextEdit#EditorSvgInput,
QTextEdit#PickerSvgInput {
    border: 1px solid #3a3a42;
    border-radius: 14px;
    background-color: #18181d;
    color: #b9b9c2;
    padding: 12px;
    selection-background-color: #0a84ff;
}

QTextEdit#PickerSvgInput {
    border-radius: 12px;
    padding: 8px;
}

QTextEdit#EditorSvgInput[state="error"],
QTextEdit#PickerSvgInput[state="error"] {
    border-color: #b44842;
}

QTextEdit#EditorSvgInput:disabled,
QLineEdit#EditorNameInput:disabled {
    color: #5f5f68;
    background-color: #202025;
}

QLabel#PickerPreview {
    border: 1px solid #3b3b43;
    border-radius: 12px;
    background-color: #2b2b31;
}

QLabel#HotspotAxis {
    border: 1px solid #41414a;
    border-radius: 8px;
    background-color: #303037;
    color: #b3b3bd;
    font-size: 11px;
    font-weight: 700;
}

QSpinBox#HotspotSpin {
    min-height: 34px;
    max-height: 34px;
    border: 1px solid #3a3a42;
    border-radius: 10px;
    background-color: #19191d;
    color: #cfcfd6;
    font-weight: 600;
    padding-left: 8px;
    padding-right: 2px;
    selection-background-color: #0a84ff;
}

QSpinBox#HotspotSpin:focus,
QComboBox#FallbackCombo:focus {
    border-color: #0a84ff;
}

QSpinBox#HotspotSpin:disabled,
QComboBox#FallbackCombo:disabled {
    color: #5f5f68;
    background-color: #202025;
}

QSpinBox#HotspotSpin::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 18px;
    border: 0;
    border-left: 1px solid #303038;
    border-top-right-radius: 10px;
    background: transparent;
}

QSpinBox#HotspotSpin::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 18px;
    border: 0;
    border-left: 1px solid #303038;
    border-bottom-right-radius: 10px;
    background: transparent;
}

QSpinBox#HotspotSpin::up-button:hover,
QSpinBox#HotspotSpin::down-button:hover {
    background: #26262d;
}

QSpinBox#HotspotSpin::up-arrow,
QSpinBox#HotspotSpin::down-arrow,
QComboBox#FallbackCombo::down-arrow {
    image: none;
    width: 0;
    height: 0;
}

QComboBox#FallbackCombo {
    min-height: 34px;
    max-height: 34px;
    border: 1px solid #3a3a42;
    border-radius: 10px;
    background-color: #19191d;
    color: #cfcfd6;
    padding-left: 10px;
    padding-right: 30px;
    selection-background-color: #0a84ff;
}

QComboBox#FallbackCombo[state="error"] {
    border-color: #b44842;
    background-color: #211a1c;
}

QComboBox#FallbackCombo::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 28px;
    border: 0;
    border-left: 1px solid #303038;
    background: transparent;
}

QComboBox#FallbackCombo QLineEdit {
    border: 0;
    background: transparent;
    color: #cfcfd6;
    padding: 0;
    selection-background-color: #0a84ff;
}

QComboBox#FallbackCombo QAbstractItemView {
    border: 1px solid #3a3a42;
    border-radius: 8px;
    background-color: #1c1c21;
    color: #c4c4cc;
    selection-background-color: #0a3e78;
    selection-color: #dbeeff;
    outline: 0;
    padding: 4px;
}

QPushButton#EditorToolButton {
    min-height: 30px;
    max-height: 30px;
    padding: 0 12px;
    border: 1px solid #3f3f48;
    border-radius: 12px;
    background-color: #29292f;
    color: #aaaab3;
    font-size: 12px;
    font-weight: 600;
}

QDialog#EditorDialog {
    background-color: #202024;
}

QFrame#DialogHeader,
QFrame#DialogFooter {
    background-color: #24242a;
    border: 0;
}

QFrame#DialogHeader {
    border-bottom: 1px solid #3a3a42;
}

QFrame#DialogFooter {
    border-top: 1px solid #3a3a42;
}

QLabel#DialogTitle {
    background-color: transparent;
    color: #b4b4bc;
    font-size: 20px;
    font-weight: 700;
}

QLabel#FieldLabel {
    background-color: transparent;
    color: #81818a;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
    padding-top: 11px;
}

QLabel#Hint,
QLabel#FieldHint {
    background-color: transparent;
    color: #777780;
}

QLabel#FieldHint {
    font-size: 12px;
}

QLabel#ValidationMessage {
    color: #777780;
    min-height: 20px;
}

QLabel#ValidationMessage[kind="error"] {
    color: #ff8d86;
}

QLabel#ValidationMessage[kind="success"] {
    color: #7ee29a;
}

QCheckBox {
    background-color: transparent;
    color: #a9a9b1;
}

QScrollBar:vertical,
QScrollBar:horizontal {
    border: 0;
    background: transparent;
    background-color: transparent;
}

QScrollBar:vertical {
    width: 10px;
    margin: 18px 0;
}

QScrollBar:horizontal {
    height: 10px;
    margin: 0 18px;
}

QScrollBar::handle:vertical,
QScrollBar::handle:horizontal {
    border: 0;
    border-radius: 3px;
    background: #494954;
}

QScrollBar::handle:vertical {
    min-height: 42px;
}

QScrollBar::handle:horizontal {
    min-width: 42px;
}

QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical,
QScrollBar::add-page:horizontal,
QScrollBar::sub-page:horizontal {
    background: transparent;
    background-color: transparent;
}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 18px;
    border: 0;
    background: transparent;
}

QScrollBar::sub-line:vertical {
    subcontrol-origin: margin;
    subcontrol-position: top;
}

QScrollBar::add-line:vertical {
    subcontrol-origin: margin;
    subcontrol-position: bottom;
}

QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal {
    width: 18px;
    border: 0;
    background: transparent;
}

QScrollBar::sub-line:horizontal {
    subcontrol-origin: margin;
    subcontrol-position: left;
}

QScrollBar::add-line:horizontal {
    subcontrol-origin: margin;
    subcontrol-position: right;
}

QScrollBar::up-arrow:vertical,
QScrollBar::down-arrow:vertical,
QScrollBar::left-arrow:horizontal,
QScrollBar::right-arrow:horizontal {
    width: 8px;
    height: 6px;
    background: transparent;
}
"""


def main() -> int:
    folder = Path(__file__).resolve().parent
    icon_path = folder / ICON_SHEET_NAME
    set_windows_app_user_model_id(windows_app_user_model_id(icon_path))

    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE_SHEET)
    app.setFont(QFont("Segoe UI", 10))

    server_name, mutex_name = single_instance_names(icon_path)
    guard = SingleInstanceGuard(server_name, mutex_name, app)
    if not guard.acquire():
        if guard.notified_existing_instance:
            return 0
        QMessageBox.critical(None, ICON_KIND.window_label, f"Could not start the single-instance listener: {guard.listen_error}")
        return 1
    app.aboutToQuit.connect(guard.release)

    window = MainWindow(folder)
    guard.set_window(window)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
