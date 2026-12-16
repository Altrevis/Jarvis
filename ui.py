from __future__ import annotations

import html
import json
import math
import os
import platform
import random
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

if platform.system() == "Windows":
    _WIN_HIDE: dict = {"creationflags": subprocess.CREATE_NO_WINDOW}
else:
    _WIN_HIDE: dict = {}

# Qt's video backend prints the ffmpeg stream banner — codec, bitrate, the
# whole signed googlevideo URL — to the console for every stream it opens. That
# is two screenfuls per video, it looks like an error to anyone reading the log,
# and it puts a URL carrying the viewer's IP address into a terminal people
# paste into bug reports. Silenced here, before Qt initialises its logging.
# An explicit setting from the user is left alone.
os.environ.setdefault("QT_LOGGING_RULES", "qt.multimedia.*=false")

from PyQt6.QtCore import (
    QEasingCurve, QEvent, QLineF, QMimeData, QObject, QParallelAnimationGroup, QPointF,
    QPoint, QPropertyAnimation, QRect, QRectF, QSize, QSizeF, Qt, QTimer,
    QUrl, QVariantAnimation, pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush, QColor, QConicalGradient, QCursor, QDragEnterEvent, QDropEvent, QFont,
    QFontDatabase, QFontMetricsF, QIcon, QKeySequence, QTextBlockFormat,
    QTextCharFormat, QTextCursor, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker,
    QPalette, QPen, QPixmap, QPolygonF, QRadialGradient, QShortcut, QDesktopServices,
)
# Video playback for the HUD. Part of PyQt6, so it costs no new dependency —
# but the multimedia plugins are a separate piece of the Qt install and can be
# absent on a stripped-down system, so a failure here disables one feature
# rather than stopping JARVIS from starting.
try:
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PyQt6.QtMultimediaWidgets import QGraphicsVideoItem
    HAVE_VIDEO = True
except Exception as _e:            # noqa: BLE001 - reported, never fatal
    QAudioOutput = QMediaPlayer = QGraphicsVideoItem = None
    HAVE_VIDEO = False
    print(f"[Video] playback unavailable ({_e}) — the HUD will not show video.")

from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout,
    QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMenu, QPushButton, QScrollArea, QSizePolicy, QSplitter,
    QGraphicsItem, QGraphicsObject, QGraphicsOpacityEffect, QGraphicsPathItem,
    QGraphicsScene, QGraphicsView,
    QStackedWidget, QTextEdit, QPlainTextEdit, QVBoxLayout, QWidget, QProgressBar,
)



def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent

BASE_DIR   = _base_dir()
CONFIG_DIR = BASE_DIR / "config"
API_FILE   = CONFIG_DIR / "api_keys.json"


def _read_full_config() -> dict:
    """Read api_keys.json config dict. Returns {} on any error."""
    try:
        return json.loads(API_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


# Single source of truth for the release name — the window title, the header
# badge and the readme must never disagree again.
APP_VERSION  = "MARK LV"

_DEFAULT_W, _DEFAULT_H = 1440, 900
_MIN_W,     _MIN_H     = 1080, 660
_SIDE_W   = 236    # the navigation column on the left
_SIDE_W_S = 72     # the same, icons only, on a narrow window
_RIGHT_W  = 370    # the conversation column
_MENU_W   = 300    # the settings menu, over the conversation
_HEADER_H = 72     # the top bar: status, clock, settings
_FOOTER_H = 70     # the bottom bar: system line, TALK, briefing
_GUTTER   = 14     # the margin round the cards — the bars line up on it

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"


class C:
    """The palette of the command centre: deep navy glass, cyan light.

    Cards are dark panes over a near-black page, edged with a cyan hairline;
    the accent (PRI) is the light of the interface and follows the colour
    picker. The names come from earlier versions and are kept so every widget
    picks the colours up: PRI is the accent, WHITE is the strongest text.
    _LIGHT below holds the daylight version ("ui_theme": "light")."""
    BG        = "#040a14"   # the page: navy black
    PANEL     = "#0a1526"   # cards
    PANEL2    = "#0e1d33"   # rows inside a card, hover
    BORDER    = "#15304b"   # hairline
    BORDER_B  = "#1f4a6e"   # stronger hairline
    BORDER_A  = "#183b5a"
    PRI       = "#38d6ff"   # cyan: accent text, lines, the core
    PRI_DIM   = "#1d7ea6"   # dim cyan: borders, hover
    PRI_GHO   = "#0b2a42"   # cyan wash: selected and hover backgrounds
    ACC       = "#ff9f5a"   # orange: speaking, high load
    ACC2      = "#ffc94d"   # amber: working, warnings, standby
    GREEN     = "#2fe39a"   # green: listening, success, connected
    GREEN_D   = "#1fae74"
    RED       = "#ff5d73"   # red: errors, overdue
    MUTED_C   = "#ff7a8a"   # microphone off
    PURPLE    = "#a78bfa"   # memory and agents, as a second accent
    TEXT      = "#cfe3f5"   # body text
    TEXT_DIM  = "#6a8aa8"   # hints (5:1 on PANEL)
    TEXT_MED  = "#93b4cf"   # labels
    WHITE     = "#eef8ff"   # the strongest text
    DARK      = "#06101d"   # side column, top and bottom bars
    BAR_BG    = "#11243a"   # the empty part of a bar or a ring

    # Fields and state washes.
    INPUT     = "#050d19"   # fields sit a shade below the panel they are on
    OK_BG     = "#0b2a24"   # green wash: a switch that is on
    OK_BG_H   = "#0f3a30"
    BAD_BG    = "#2a0f17"   # red wash: off, stop, delete
    BAD_BG_H  = "#3a1420"
    BAD_BG_P  = "#4a1a28"
    WARN_BG   = "#2a2210"   # amber wash: asks for a decision
    OVERLAY   = "rgba(10, 21, 38, 250)"   # floating panels

    # The light the core sits in (alpha of the accent glow on the page).
    GLOW_A    = 46


# The same palette in daylight, for "ui_theme": "light" in api_keys.json.
# Applied once, at import, before any widget reads a colour.
_LIGHT = {
    "BG": "#eaf1f8", "PANEL": "#ffffff", "PANEL2": "#f1f6fb",
    "BORDER": "#d3e0ec", "BORDER_B": "#b4c9dd", "BORDER_A": "#c6d6e6",
    "PRI": "#0a7ea8", "PRI_DIM": "#5aa9c9", "PRI_GHO": "#dcf0f8",
    "ACC": "#c25e14", "ACC2": "#a87400", "GREEN": "#13865a", "GREEN_D": "#0d6a47",
    "RED": "#c0283f", "MUTED_C": "#c23a4e", "PURPLE": "#6d4fd8",
    "TEXT": "#1a2b3c", "TEXT_DIM": "#5d7186", "TEXT_MED": "#3f566c",
    "WHITE": "#08131f", "DARK": "#f5f9fc", "BAR_BG": "#dde7f1",
    "INPUT": "#ffffff", "OK_BG": "#e2f4ec", "OK_BG_H": "#d3eee2",
    "BAD_BG": "#fbe6e9", "BAD_BG_H": "#f6d5da", "BAD_BG_P": "#efc2c9",
    "WARN_BG": "#fbf0d9", "OVERLAY": "rgba(255, 255, 255, 250)",
    "GLOW_A": 60,
}

from memory.config_manager import get_ui_theme   # noqa: E402 — needed before the palette is used

UI_THEME = get_ui_theme()
if UI_THEME == "light":
    for _k, _v in _LIGHT.items():
        setattr(C, _k, _v)


# Keys tied to the accent colour. Only the gold family moves: shifting the hue
# of the page and of the text as well tinted the whole window.
_HUE_LINKED = ("PRI", "PRI_DIM", "PRI_GHO")
_PALETTE_DEFAULTS: dict[str, str] = {k: getattr(C, k) for k in _HUE_LINKED}

DEFAULT_UI_COLOR = _PALETTE_DEFAULTS["PRI"]


def apply_ui_accent(accent_hex: str) -> bool:
    """
    Re-derives the whole teal-family palette from the chosen accent colour
    (hue shift — brightness/saturation ratios are preserved, design stays intact).
    Painted elements (HUD, waveform, metrics) pick up the new colour on the next
    frame; stylesheet-based panels pick it up when they are rebuilt.
    """
    import colorsys

    accent_hex = (accent_hex or "").strip().lower()
    if not (accent_hex.startswith("#") and len(accent_hex) == 7):
        return False
    try:
        int(accent_hex[1:], 16)
    except ValueError:
        return False

    def _hsv(h: str) -> tuple[float, float, float]:
        r = int(h[1:3], 16) / 255
        g = int(h[3:5], 16) / 255
        b = int(h[5:7], 16) / 255
        return colorsys.rgb_to_hsv(r, g, b)

    base_h            = _hsv(_PALETTE_DEFAULTS["PRI"])[0]
    acc_h, acc_s, _av = _hsv(accent_hex)
    dh   = acc_h - base_h
    grey = acc_s < 0.08   # near-grey accent → the whole theme is desaturated

    for key, hex0 in _PALETTE_DEFAULTS.items():
        h, s, v = _hsv(hex0)
        if grey:
            s *= 0.15
        r, g, b = colorsys.hsv_to_rgb((h + dh) % 1.0, s, v)
        setattr(C, key, "#{:02x}{:02x}{:02x}".format(
            int(r * 255 + 0.5), int(g * 255 + 0.5), int(b * 255 + 0.5)))
    return True


def current_palette() -> dict[str, str]:
    """A snapshot of the accent-linked colours currently on class C."""
    return {k: getattr(C, k) for k in _HUE_LINKED}


def retheme_all_widgets(old: dict[str, str], new: dict[str, str]) -> None:
    """
    LIVE full theme change. Replaces the old palette colours with the new ones
    in EVERY widget's stylesheet across the app and repaints them. This way the
    colour change applies INSTANTLY across the whole interface — panels, buttons,
    borders included — not just the painted elements. No restart needed.
    """
    mapping = {old[k].lower(): new[k].lower()
               for k in old if old[k].lower() != new.get(k, old[k]).lower()}
    if not mapping:
        return
    app = QApplication.instance()
    if app is None:
        return
    for w in app.allWidgets():
        try:
            ss = w.styleSheet()
            if ss:
                s2 = ss
                for o, n in mapping.items():
                    if o in s2:
                        s2 = s2.replace(o, n)
                if s2 != ss:
                    w.setStyleSheet(s2)
            w.update()
        except Exception:
            pass


def qcol(h: str, a: int = 255) -> QColor:
    c = QColor(h); c.setAlpha(a); return c


# ── Typography ───────────────────────────────────────────────────────────────
# Two faces, shipped in config/fonts (SIL Open Font Licence, see credits.json)
# so the window looks the same on a machine that has never seen them: Rajdhani,
# a squared technical face, for the name, titles, the clock and the figures;
# Inter for everything that is read.
FONT_DIR = CONFIG_DIR / "fonts"
SANS    = ["Inter", "Segoe UI", "Helvetica Neue", "Arial"]
DISPLAY = ["Rajdhani", "Inter", "Segoe UI", "Arial"]


def _font(size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """The interface face. Bold at label sizes becomes a medium weight with a
    little air between the capitals, as on an instrument panel. Bold at title
    sizes is a panel's title, and titles are set in the display face."""
    if weight.value >= QFont.Weight.Bold.value and size >= 11:
        f = _display(size + 3, QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
        return f
    f = QFont()
    f.setFamilies(SANS)
    f.setPointSize(max(1, int(size)))
    if weight.value >= QFont.Weight.Bold.value and size <= 10:
        f.setWeight(QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 112)
    else:
        f.setWeight(weight)
    return f


def _display(size: int, weight: QFont.Weight = QFont.Weight.DemiBold,
             italic: bool = False, tabular: bool = False) -> QFont:
    """The display face: the assistant's name, titles, the clock, the figures.

    Rajdhani is narrow, so it is set one step larger than the text face to
    read at the same size. Tabular figures are asked for on a clock so its
    width does not wobble every second (Qt 6.7+; older Qt ignores it).
    Rajdhani has no italic: `italic` slants it, and is best left off."""
    f = QFont()
    f.setFamilies(DISPLAY)
    f.setPointSize(max(1, int(round(size * 1.12))))
    f.setWeight(weight)
    f.setItalic(italic)
    if tabular and hasattr(f, "setFeature"):
        f.setFeature(QFont.Tag("tnum"), 1)
    return f


def _section_label(text: str) -> QLabel:
    """A section's title: small spaced capitals over a hairline."""
    lbl = QLabel(text)
    lbl.setFont(_font(7, QFont.Weight.Bold))
    lbl.setStyleSheet(f"color: {C.PRI}; background: transparent; "
                      f"border: none; border-bottom: 1px solid {C.BORDER}; "
                      f"padding-bottom: 6px;")
    return lbl


def _side_style(colour: str = "", compact: bool = False) -> str:
    """A line of the navigation column: an icon and a word on a quiet row,
    lit with a cyan wash and edge while its page or panel is open."""
    colour = colour or C.TEXT_MED
    pad = "0" if compact else "0 0 0 14px"
    align = "center" if compact else "left"
    return (f"QPushButton {{ background: transparent; color: {colour}; "
            f"border: 1px solid transparent; border-radius: 6px; "
            f"text-align: {align}; padding: {pad}; }}"
            f"QPushButton:hover {{ background: {C.PANEL2}; color: {C.WHITE}; }}"
            f"QPushButton:checked {{ background: {C.PRI_GHO}; color: {C.WHITE}; "
            f"border: 1px solid {C.PRI_DIM}; }}")


def _ghost_style(colour: str = "", radius: int = 6) -> str:
    """A framed button on a card: hairline edge, cyan on hover."""
    colour = colour or C.TEXT
    return (f"QPushButton {{ background: {C.PANEL2}; color: {colour}; "
            f"border: 1px solid {C.BORDER}; border-radius: {radius}px; "
            f"text-align: left; padding: 0 12px; }}"
            f"QPushButton:hover {{ border: 1px solid {C.PRI_DIM}; color: {C.WHITE}; "
            f"background: {C.PRI_GHO}; }}"
            f"QPushButton:checked {{ border: 1px solid {C.PRI}; color: {C.WHITE}; "
            f"background: {C.PRI_GHO}; }}")


def _row_style(state: bool | None = None, primary: bool = False) -> str:
    """A line of the side menu: words on a hairline. state True / False
    colours a switch that is on / off; None is a plain action."""
    if state is True:
        colour = C.GREEN
    elif state is False:
        colour = C.TEXT_DIM
    else:
        colour = C.PRI if primary else C.TEXT
    return (f"QPushButton {{ background: transparent; color: {colour}; border: none; "
            f"border-bottom: 1px solid {C.BORDER}; text-align: left; padding: 0 2px; }}"
            f"QPushButton:hover {{ color: {C.PRI}; }}")


# ── Line icons ───────────────────────────────────────────────────────────────
# Drawn in code so the buttons need no image file and follow the theme. Each
# entry draws on a unit square (0..1, y down) scaled to the icon's size.

def _ico_mic(p: QPainter, off: bool = False) -> None:
    p.drawRoundedRect(QRectF(0.38, 0.12, 0.24, 0.44), 0.12, 0.12)
    p.drawArc(QRectF(0.26, 0.30, 0.48, 0.40), 180 * 16, 180 * 16)
    p.drawLine(QPointF(0.5, 0.70), QPointF(0.5, 0.84))
    p.drawLine(QPointF(0.38, 0.84), QPointF(0.62, 0.84))
    if off:
        p.drawLine(QPointF(0.22, 0.14), QPointF(0.78, 0.88))


def _ico_lines(p: QPainter, *segments) -> None:
    for x1, y1, x2, y2 in segments:
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _ico_gear(p: QPainter) -> None:
    p.drawEllipse(QPointF(0.5, 0.5), 0.13, 0.13)
    p.drawEllipse(QPointF(0.5, 0.5), 0.27, 0.27)
    for i in range(8):
        a = math.radians(i * 45)
        p.drawLine(QPointF(0.5 + 0.27 * math.cos(a), 0.5 + 0.27 * math.sin(a)),
                   QPointF(0.5 + 0.38 * math.cos(a), 0.5 + 0.38 * math.sin(a)))


def _ico_chip(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(0.27, 0.27, 0.46, 0.46), 0.06, 0.06)
    p.drawRect(QRectF(0.40, 0.40, 0.20, 0.20))
    for t in (0.38, 0.5, 0.62):
        _ico_lines(p, (t, 0.12, t, 0.27), (t, 0.73, t, 0.88),
                   (0.12, t, 0.27, t), (0.73, t, 0.88, t))


def _ico_database(p: QPainter) -> None:
    p.drawEllipse(QRectF(0.22, 0.14, 0.56, 0.18))
    p.drawArc(QRectF(0.22, 0.38, 0.56, 0.18), 180 * 16, 180 * 16)
    p.drawArc(QRectF(0.22, 0.64, 0.56, 0.18), 180 * 16, 180 * 16)
    _ico_lines(p, (0.22, 0.23, 0.22, 0.73), (0.78, 0.23, 0.78, 0.73))


def _ico_graph(p: QPainter) -> None:
    """Three linked nodes: the memory graph."""
    nodes = ((0.26, 0.28), (0.76, 0.34), (0.46, 0.76))
    r = 0.10
    for i, j in ((0, 1), (0, 2), (1, 2)):
        (x1, y1), (x2, y2) = nodes[i], nodes[j]
        d = math.hypot(x2 - x1, y2 - y1)
        ux, uy = (x2 - x1) / d * r, (y2 - y1) / d * r
        p.drawLine(QPointF(x1 + ux, y1 + uy), QPointF(x2 - ux, y2 - uy))
    for x, y in nodes:
        p.drawEllipse(QPointF(x, y), r, r)


def _ico_branch(p: QPainter) -> None:
    """A branch leaving a line of commits: Git (the Éditeur's GIT mode)."""
    r = 0.09
    for x, y in ((0.32, 0.20), (0.32, 0.80), (0.70, 0.32)):
        p.drawEllipse(QPointF(x, y), r, r)
    _ico_lines(p, (0.32, 0.20 + r, 0.32, 0.80 - r))
    path = QPainterPath(QPointF(0.70, 0.32 + r))
    path.cubicTo(QPointF(0.70, 0.56), QPointF(0.34, 0.50), QPointF(0.33, 0.68))
    p.drawPath(path)


def _ico_flask(p: QPainter) -> None:
    """An Erlenmeyer flask, a line of liquid in it: the lab."""
    p.drawPolygon(QPointF(0.40, 0.16), QPointF(0.60, 0.16), QPointF(0.60, 0.40),
                  QPointF(0.84, 0.84), QPointF(0.16, 0.84), QPointF(0.40, 0.40))
    _ico_lines(p, (0.34, 0.16, 0.66, 0.16), (0.28, 0.62, 0.72, 0.62))


def _ico_journal(p: QPainter) -> None:
    """A page of dated lines: the action journal."""
    p.drawRoundedRect(QRectF(0.20, 0.12, 0.60, 0.76), 0.08, 0.08)
    for y in (0.34, 0.50, 0.66):
        p.drawEllipse(QPointF(0.33, y), 0.025, 0.025)
    _ico_lines(p, (0.42, 0.34, 0.68, 0.34), (0.42, 0.50, 0.68, 0.50), (0.42, 0.66, 0.60, 0.66))


def _ico_robot(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(0.20, 0.32, 0.60, 0.46), 0.10, 0.10)
    p.drawEllipse(QPointF(0.38, 0.54), 0.05, 0.05)
    p.drawEllipse(QPointF(0.62, 0.54), 0.05, 0.05)
    _ico_lines(p, (0.5, 0.32, 0.5, 0.18), (0.12, 0.50, 0.12, 0.62), (0.88, 0.50, 0.88, 0.62))
    p.drawEllipse(QPointF(0.5, 0.15), 0.035, 0.035)


_ICONS = {
    "mic":      lambda p: _ico_mic(p),
    "mic_off":  lambda p: _ico_mic(p, off=True),
    "plus":     lambda p: _ico_lines(p, (0.5, 0.22, 0.5, 0.78), (0.22, 0.5, 0.78, 0.5)),
    "send":     lambda p: _ico_lines(p, (0.22, 0.5, 0.78, 0.5), (0.56, 0.28, 0.78, 0.5),
                                     (0.56, 0.72, 0.78, 0.5)),
    "grid":     lambda p: [p.drawRoundedRect(QRectF(x, y, 0.28, 0.28), 0.05, 0.05)
                           for x in (0.17, 0.55) for y in (0.17, 0.55)],
    "chip":     _ico_chip,
    "folder":   lambda p: p.drawPolygon(QPointF(0.14, 0.26), QPointF(0.40, 0.26),
                                        QPointF(0.47, 0.34), QPointF(0.86, 0.34),
                                        QPointF(0.86, 0.78), QPointF(0.14, 0.78)),
    "headset":  lambda p: (p.drawArc(QRectF(0.20, 0.16, 0.60, 0.62), 0, 180 * 16),
                           p.drawRoundedRect(QRectF(0.16, 0.50, 0.14, 0.28), 0.05, 0.05),
                           p.drawRoundedRect(QRectF(0.70, 0.50, 0.14, 0.28), 0.05, 0.05)),
    "database": _ico_database,
    "graph":    _ico_graph,
    "branch":   _ico_branch,
    "flask":    _ico_flask,
    "journal":  _ico_journal,
    # The editor (ui_editor.py): its line in the column, and its explorer's tools.
    "code":     lambda p: _ico_lines(p, (0.34, 0.28, 0.14, 0.5), (0.14, 0.5, 0.34, 0.72),
                                     (0.66, 0.28, 0.86, 0.5), (0.86, 0.5, 0.66, 0.72),
                                     (0.56, 0.20, 0.44, 0.80)),
    "file_plus": lambda p: _ico_lines(p, (0.20, 0.12, 0.52, 0.12), (0.52, 0.12, 0.68, 0.28),
                                      (0.68, 0.28, 0.68, 0.48), (0.20, 0.12, 0.20, 0.88),
                                      (0.20, 0.88, 0.50, 0.88),
                                      (0.74, 0.58, 0.74, 0.90), (0.58, 0.74, 0.90, 0.74)),
    "folder_plus": lambda p: _ico_lines(p, (0.12, 0.24, 0.36, 0.24), (0.36, 0.24, 0.43, 0.32),
                                        (0.43, 0.32, 0.84, 0.32), (0.84, 0.32, 0.84, 0.50),
                                        (0.12, 0.24, 0.12, 0.78), (0.12, 0.78, 0.52, 0.78),
                                        (0.74, 0.58, 0.74, 0.90), (0.58, 0.74, 0.90, 0.74)),
    "refresh":  lambda p: (p.drawArc(QRectF(0.20, 0.20, 0.60, 0.60), 60 * 16, 270 * 16),
                           _ico_lines(p, (0.66, 0.16, 0.66, 0.30), (0.66, 0.30, 0.80, 0.30))),
    "collapse": lambda p: (p.drawRect(QRectF(0.18, 0.18, 0.64, 0.64)),
                           _ico_lines(p, (0.34, 0.5, 0.66, 0.5))),
    "search":   lambda p: (p.drawEllipse(QPointF(0.44, 0.44), 0.24, 0.24),
                           _ico_lines(p, (0.62, 0.62, 0.84, 0.84))),
    "files":    lambda p: _ico_lines(p, (0.30, 0.12, 0.62, 0.12), (0.62, 0.12, 0.78, 0.28),
                                     (0.78, 0.28, 0.78, 0.74), (0.78, 0.74, 0.30, 0.74),
                                     (0.30, 0.74, 0.30, 0.12), (0.20, 0.26, 0.20, 0.88),
                                     (0.20, 0.88, 0.66, 0.88)),
    "blocks":   lambda p: (p.drawRoundedRect(QRectF(0.16, 0.16, 0.30, 0.30), 0.05, 0.05),
                           p.drawRoundedRect(QRectF(0.16, 0.54, 0.30, 0.30), 0.05, 0.05),
                           p.drawRoundedRect(QRectF(0.54, 0.54, 0.30, 0.30), 0.05, 0.05),
                           _ico_lines(p, (0.69, 0.16, 0.69, 0.46), (0.54, 0.31, 0.84, 0.31))),
    "speaker":  lambda p: (p.drawPolygon(QPointF(0.16, 0.40), QPointF(0.30, 0.40),
                                         QPointF(0.48, 0.24), QPointF(0.48, 0.76),
                                         QPointF(0.30, 0.60), QPointF(0.16, 0.60)),
                           p.drawArc(QRectF(0.44, 0.34, 0.20, 0.32), -60 * 16, 120 * 16),
                           p.drawArc(QRectF(0.44, 0.20, 0.38, 0.60), -60 * 16, 120 * 16)),
    "sliders":  lambda p: (_ico_lines(p, (0.16, 0.28, 0.84, 0.28), (0.16, 0.50, 0.84, 0.50),
                                      (0.16, 0.72, 0.84, 0.72)),
                           p.drawEllipse(QPointF(0.36, 0.28), 0.06, 0.06),
                           p.drawEllipse(QPointF(0.64, 0.50), 0.06, 0.06),
                           p.drawEllipse(QPointF(0.44, 0.72), 0.06, 0.06)),
    "phone":    lambda p: (p.drawRoundedRect(QRectF(0.30, 0.12, 0.40, 0.76), 0.08, 0.08),
                           _ico_lines(p, (0.44, 0.78, 0.56, 0.78))),
    "gear":     _ico_gear,
    "expand":   lambda p: _ico_lines(p, (0.16, 0.36, 0.16, 0.16), (0.16, 0.16, 0.36, 0.16),
                                     (0.64, 0.16, 0.84, 0.16), (0.84, 0.16, 0.84, 0.36),
                                     (0.84, 0.64, 0.84, 0.84), (0.84, 0.84, 0.64, 0.84),
                                     (0.36, 0.84, 0.16, 0.84), (0.16, 0.84, 0.16, 0.64)),
    "wave":     lambda p: _ico_lines(p, (0.18, 0.42, 0.18, 0.58), (0.34, 0.28, 0.34, 0.72),
                                     (0.50, 0.16, 0.50, 0.84), (0.66, 0.30, 0.66, 0.70),
                                     (0.82, 0.42, 0.82, 0.58)),
    "bell":     lambda p: (p.drawArc(QRectF(0.26, 0.16, 0.48, 0.52), 0, 180 * 16),
                           _ico_lines(p, (0.26, 0.42, 0.26, 0.62), (0.74, 0.42, 0.74, 0.62),
                                      (0.18, 0.70, 0.82, 0.70), (0.26, 0.62, 0.18, 0.70),
                                      (0.74, 0.62, 0.82, 0.70)),
                           p.drawArc(QRectF(0.42, 0.70, 0.16, 0.14), 180 * 16, 180 * 16)),
    "tasks":    lambda p: (_ico_lines(p, (0.18, 0.30, 0.26, 0.38), (0.26, 0.38, 0.38, 0.22),
                                      (0.48, 0.30, 0.84, 0.30), (0.48, 0.52, 0.84, 0.52),
                                      (0.48, 0.74, 0.84, 0.74)),
                           p.drawRect(QRectF(0.18, 0.46, 0.14, 0.12)),
                           p.drawRect(QRectF(0.18, 0.68, 0.14, 0.12))),
    "shield":   lambda p: (p.drawPolygon(QPointF(0.5, 0.12), QPointF(0.80, 0.24),
                                         QPointF(0.76, 0.56), QPointF(0.5, 0.86),
                                         QPointF(0.24, 0.56), QPointF(0.20, 0.24)),
                           _ico_lines(p, (0.38, 0.50, 0.47, 0.60), (0.47, 0.60, 0.64, 0.40))),
    "robot":    _ico_robot,
    "clock":    lambda p: (p.drawEllipse(QPointF(0.5, 0.5), 0.34, 0.34),
                           _ico_lines(p, (0.5, 0.5, 0.5, 0.30), (0.5, 0.5, 0.64, 0.58))),
    "wifi":     lambda p: (p.drawArc(QRectF(0.12, 0.24, 0.76, 0.76), 45 * 16, 90 * 16),
                           p.drawArc(QRectF(0.26, 0.40, 0.48, 0.48), 45 * 16, 90 * 16),
                           p.drawEllipse(QPointF(0.5, 0.74), 0.04, 0.04)),
    "monitor":  lambda p: (p.drawRoundedRect(QRectF(0.14, 0.20, 0.72, 0.46), 0.05, 0.05),
                           _ico_lines(p, (0.5, 0.66, 0.5, 0.80), (0.34, 0.80, 0.66, 0.80))),
    "chat":     lambda p: (p.drawRoundedRect(QRectF(0.14, 0.20, 0.72, 0.48), 0.10, 0.10),
                           _ico_lines(p, (0.30, 0.68, 0.26, 0.84), (0.26, 0.84, 0.46, 0.68))),
    "doc":      lambda p: (p.drawPolygon(QPointF(0.24, 0.12), QPointF(0.60, 0.12),
                                         QPointF(0.76, 0.28), QPointF(0.76, 0.88),
                                         QPointF(0.24, 0.88)),
                           _ico_lines(p, (0.34, 0.46, 0.66, 0.46), (0.34, 0.60, 0.66, 0.60),
                                      (0.34, 0.74, 0.54, 0.74))),
    "compress": lambda p: _ico_lines(p, (0.16, 0.16, 0.40, 0.40), (0.40, 0.40, 0.40, 0.24),
                                     (0.40, 0.40, 0.24, 0.40), (0.84, 0.84, 0.60, 0.60),
                                     (0.60, 0.60, 0.60, 0.76), (0.60, 0.60, 0.76, 0.60)),
    "play":     lambda p: p.drawPolygon(QPointF(0.32, 0.20), QPointF(0.78, 0.5),
                                        QPointF(0.32, 0.80)),
    "spark":    lambda p: p.drawPolygon(QPointF(0.5, 0.12), QPointF(0.58, 0.42),
                                        QPointF(0.88, 0.5), QPointF(0.58, 0.58),
                                        QPointF(0.5, 0.88), QPointF(0.42, 0.58),
                                        QPointF(0.12, 0.5), QPointF(0.42, 0.42)),
    "user":     lambda p: (p.drawEllipse(QPointF(0.5, 0.36), 0.16, 0.16),
                           p.drawArc(QRectF(0.20, 0.58, 0.60, 0.56), 0, 180 * 16)),
    # The mark beside the name: the core, a globe in a ring of light.
    "core":     lambda p: (p.drawEllipse(QPointF(0.5, 0.5), 0.44, 0.44),
                           p.drawEllipse(QPointF(0.5, 0.5), 0.28, 0.28),
                           p.drawEllipse(QRectF(0.22, 0.42, 0.56, 0.16)),
                           p.drawEllipse(QRectF(0.42, 0.22, 0.16, 0.56)),
                           p.drawEllipse(QPointF(0.5, 0.5), 0.05, 0.05)),
}


def _icon_pixmap(kind: str, colour: str, size: int = 18) -> QPixmap:
    """The icon `kind` (a key of _ICONS) as a pixmap, for labels."""
    dpr = 2.0
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size, size)
    pen = QPen(QColor(colour), 1.4 / size)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    draw = _ICONS.get(kind)
    if draw is not None:
        draw(p)
    p.end()
    return pm


def _line_icon(kind: str, colour: str, size: int = 18) -> QIcon:
    """The icon `kind` (a key of _ICONS) as a QIcon, for buttons."""
    return QIcon(_icon_pixmap(kind, colour, size))


def apply_app_theme() -> None:
    """Fonts, palette and tooltips for the whole application, so the widgets
    that carry no stylesheet of their own (message boxes, menus, file dialogs,
    combo pop-ups) match the rest. Safe to call more than once."""
    app = QApplication.instance()
    if app is None or app.property("jarvis_theme"):
        return
    app.setProperty("jarvis_theme", True)
    for path in sorted(FONT_DIR.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))
    app.setFont(_font(9))
    pal = app.palette()
    for role, col in (
            (QPalette.ColorRole.Window,          C.BG),
            (QPalette.ColorRole.WindowText,      C.TEXT),
            (QPalette.ColorRole.Base,            C.INPUT),
            (QPalette.ColorRole.AlternateBase,   C.PANEL2),
            (QPalette.ColorRole.Text,            C.TEXT),
            (QPalette.ColorRole.Button,          C.PANEL),
            (QPalette.ColorRole.ButtonText,      C.TEXT),
            (QPalette.ColorRole.Highlight,       C.PRI_GHO),
            (QPalette.ColorRole.HighlightedText, C.WHITE),
            (QPalette.ColorRole.ToolTipBase,     C.PANEL),
            (QPalette.ColorRole.ToolTipText,     C.TEXT),
            (QPalette.ColorRole.PlaceholderText, C.TEXT_DIM)):
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    app.setStyleSheet(
        f"QToolTip {{ background: {C.PANEL}; color: {C.TEXT}; "
        f"border: 1px solid {C.BORDER_B}; padding: 4px 7px; }}")


# ── Windows GPU via NVML DLL (no subprocess, no console window) ──────────────
_nvml_lib: object = None   # cached ctypes DLL
_nvml_ok:  object = None   # None=untested, True=works, False=unavailable


def _nvml_gpu_windows() -> float:
    """Return NVIDIA GPU utilisation % using nvml.dll directly — zero subprocess."""
    global _nvml_lib, _nvml_ok
    if _nvml_ok is False:
        return -1.0
    try:
        import ctypes

        class _Util(ctypes.Structure):
            _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]

        if _nvml_lib is None:
            for dll_name in ("nvml", r"C:\Windows\System32\nvml.dll"):
                try:
                    lib = ctypes.WinDLL(dll_name)
                    lib.nvmlInit_v2()
                    _nvml_lib = lib
                    break
                except Exception:
                    continue

        if _nvml_lib is None:
            import pynvml  # type: ignore
            pynvml.nvmlInit()
            h = pynvml.nvmlDeviceGetHandleByIndex(0)
            _nvml_ok = True
            return float(pynvml.nvmlDeviceGetUtilizationRates(h).gpu)

        dev = ctypes.c_void_p()
        _nvml_lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev))
        util = _Util()
        _nvml_lib.nvmlDeviceGetUtilizationRates(dev, ctypes.byref(util))
        _nvml_ok = True
        return float(util.gpu)
    except Exception:
        _nvml_ok = False
        return -1.0


class _SysMetrics:
    def __init__(self):
        self.cpu  = 0.0
        self.mem  = 0.0
        self.net  = 0.0   
        self.gpu  = -1.0  
        self.tmp  = -1.0  
        self._lock = threading.Lock()
        self._last_net = psutil.net_io_counters()
        self._last_net_t = time.time()
        self._running = True
        # Probe caches — GPU (NVML) and temperature (WMI) are the expensive
        # queries; initialise their handles once and reuse them instead of
        # rebuilding a connection on every poll.
        self._slow_tick = 0            # gpu/temp refreshed every 3rd cycle
        self._pynvml    = None         # cached pynvml module + device handle
        self._pynvml_h  = None
        self._pynvml_ok = None         # None=untested, False=unavailable here
        self._nv_unix   = None         # cached (lib, dev) for Linux/macOS NVML
        self._wmi_conn  = None         # cached WMI connection (creating one is slow)
        self._wmi_ok    = None         # None=untested, False=unavailable here
        t = threading.Thread(target=self._loop, daemon=True)
        t.start()

    def _loop(self):
        while self._running:
            try:
                self._update()
            except Exception:
                pass
            time.sleep(2.0)

    def _update(self):
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory().percent

        nc  = psutil.net_io_counters()
        now = time.time()
        dt  = now - self._last_net_t
        if dt > 0:
            sent = (nc.bytes_sent - self._last_net.bytes_sent) / dt
            recv = (nc.bytes_recv - self._last_net.bytes_recv) / dt
            net  = (sent + recv) / (1024 * 1024)
        else:
            net = 0.0
        self._last_net   = nc
        self._last_net_t = now

        # GPU and temperature change slowly and are the most expensive probes
        # (NVML / WMI) — refresh them every 3rd cycle (~6 s) instead of every
        # cycle, reusing the previous reading in between.
        self._slow_tick = (self._slow_tick + 1) % 3
        if self._slow_tick == 1:
            gpu = self._get_gpu()
            tmp = self._get_temp()
        else:
            gpu = self.gpu
            tmp = self.tmp

        with self._lock:
            self.cpu = cpu
            self.mem = mem
            self.net = net
            self.gpu = gpu
            self.tmp = tmp

    def _get_gpu(self) -> float:
        # pynvml — subprocess-free; initialise once and reuse the handle.
        # Re-initialising NVML on every poll is slow, so cache it and stop
        # retrying pynvml entirely once it proves unavailable here.
        if self._pynvml_ok is not False:
            try:
                if self._pynvml_h is None:
                    import pynvml  # type: ignore
                    pynvml.nvmlInit()
                    self._pynvml    = pynvml
                    self._pynvml_h  = pynvml.nvmlDeviceGetHandleByIndex(0)
                    self._pynvml_ok = True
                return float(self._pynvml.nvmlDeviceGetUtilizationRates(self._pynvml_h).gpu)
            except Exception:
                self._pynvml_ok = False

        # Windows: nvml.dll via ctypes (already cached in _nvml_gpu_windows)
        if _OS == "Windows":
            return _nvml_gpu_windows()

        # Linux / macOS: libnvidia-ml shared lib via ctypes — init once, reuse
        try:
            import ctypes

            class _Util(ctypes.Structure):
                _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]

            if self._nv_unix is None:
                _lib = "libnvidia-ml.so.1" if _OS == "Linux" else "libnvidia-ml.dylib"
                nv = ctypes.CDLL(_lib)
                nv.nvmlInit_v2()
                dev = ctypes.c_void_p()
                nv.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev))
                self._nv_unix = (nv, dev)

            nv, dev = self._nv_unix
            u = _Util()
            nv.nvmlDeviceGetUtilizationRates(dev, ctypes.byref(u))
            return float(u.gpu)
        except Exception:
            pass

        return -1.0   # N/A — zero subprocess on all platforms

    def _get_temp(self) -> float:
        # psutil — works on Linux; occasionally Windows with driver support
        try:
            temps = psutil.sensors_temperatures()
            for name in ["coretemp", "k10temp", "cpu_thermal", "acpitz",
                         "cpu-thermal", "zenpower", "it8688"]:
                if name in temps and temps[name]:
                    return temps[name][0].current
            for entries in temps.values():
                if entries:
                    return entries[0].current
        except Exception:
            pass

        # Windows: wmi module (pure Python COM, zero subprocess). Reuse a single
        # connection — building a fresh wmi.WMI() on every poll spins up a COM
        # connection each time and is very slow. Give up after one failure.
        if _OS == "Windows" and self._wmi_ok is not False:
            try:
                if self._wmi_conn is None:
                    import wmi  # type: ignore
                    self._wmi_conn = wmi.WMI(namespace="root/wmi")
                tz = self._wmi_conn.MSAcpi_ThermalZoneTemperature()
                if tz:
                    return (tz[0].CurrentTemperature / 10.0) - 273.15
            except Exception:
                self._wmi_ok   = False
                self._wmi_conn = None

        return -1.0   # N/A — zero subprocess on all platforms

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "cpu": self.cpu,
                "mem": self.mem,
                "net": self.net,
                "gpu": self.gpu,
                "tmp": self.tmp,
            }


_metrics = _SysMetrics()

def _qpolygon(xy) -> QPolygonF:
    """A QPolygonF filled straight from an (n, 2) numpy array of float64,
    without making a QPointF per point: ~1 ms saved a frame on the globe's
    coastlines. Qt stores a QPolygonF as n pairs of qreal, which is a double
    on every desktop build of Qt."""
    import numpy as np
    n = len(xy)
    poly = QPolygonF()
    poly.resize(n)
    if n:
        buf = poly.data()
        buf.setsize(n * 16)
        np.frombuffer(buf, dtype=np.float64).reshape(n, 2)[:] = xy
    return poly


class HudCanvas(QWidget):
    """The centre of the window: the assistant, drawn as a holographic core.

    A wireframe globe turning over a projector ring, with satellites on two
    orbits and the name inside. Nothing on it moves for its own sake: the
    globe and the satellites turn at a rate the state sets (faster while a
    task runs), the ring round the globe is the real audio level (the user's
    while listening, the assistant's own while it speaks), and the line under
    the ring says what it is doing."""

    # Tilt of the globe's axis towards the viewer, in degrees: enough to read
    # it as a sphere seen from slightly above.
    _TILT = 18.0

    def __init__(self, assistant_name: str = "J.A.R.V.I.S", parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setMinimumSize(260, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.muted    = False
        self.speaking = False
        # True while a tool is running. Set from the task bar, which is the one
        # place that knows — so the rings and the status line can never claim
        # work is happening when it is not.
        self.busy     = False
        self.state    = "INITIALISING"
        self._assistant_name = assistant_name
        self._core_phase = 0.0

        self._tick       = 0
        self._step_t     = time.time()
        self._blink      = True
        self._blink_tick = 0

        # Everything that never moves (the glow, the stars, the projector
        # ring, the orbits, the latitudes, the name) is drawn once per size
        # and accent into a pixmap, so a frame is one blit plus the few moving
        # parts.
        self._static: QPixmap | None = None
        self._names: QPixmap | None = None
        self._static_key = None
        # Angles in degrees, integrated in _step() so a change of state
        # changes the speed without a jump: the globe's turn (_sweep) and
        # the satellites' (_orbit).
        self._sweep  = 0.0
        self._orbit  = time.localtime().tm_sec * 6.0
        self._rate_s = 10.0
        self._rate_o = 14.0
        # Repaint throttle counter (idle frames drop to ~20 Hz — see _step()).
        self._paint_tick = 0

        # Live audio reactivity: _live_amp is written from the audio threads
        # (0.0–1.0), _amp_disp is the smoothed value the paint code reads.
        self._live_amp  = 0.0
        self._amp_disp  = 0.0
        # (levels, start_time, hop) posted by the playback thread — see
        # push_levels(). None means "no schedule; use the plain level".
        self._levels = None

        # The Earth (#7): the coastlines as 3D unit vectors, read on a thread
        # (core/geo.py, ~100 ms) and drawn once they are there; a place lit
        # up or a route between two, for SHOW_S seconds; and the turn that
        # brings it in front of the user.
        self._coast = None                  # (V (N, 3), joined (N-1,) bool)
        self._place: dict | None = None     # {"place", "v", "kind", "t0", "until"}
        self._route: dict | None = None     # {"a", "b", "arc" (M, 3), "kind", "t0", "until"}
        self._turn: tuple | None = None     # (from sweep, by degrees, start, duration)
        self._hold_until = 0.0              # the globe stays still until then
        self.reduce_motion = False          # the window's « Réduire les animations »
        threading.Thread(target=self._load_coast, daemon=True, name="hud-coast").start()

        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._tmr.start(16)

    # ── the Earth (#7) ───────────────────────────────────────────────────────
    SHOW_S = 20.0         # how long a place or a route stays lit
    TURN_S = 1.2          # how long the globe takes to bring it in front

    def _load_coast(self) -> None:
        try:
            import numpy as np
            from core import geo
            V, starts = geo.coast_vectors()
            joined = np.ones(max(0, len(V) - 1), dtype=bool)
            joined[starts[1:] - 1] = False      # no segment from one line to the next
            self._coast = (V, joined)           # one assignment: the paint sees all or nothing
        except Exception as e:                  # noqa: BLE001 — the globe stays a plain wireframe
            print(f"[HUD] Coastlines unavailable: {e}")

    def _turn_to(self, lon: float) -> None:
        """Turn the globe, the short way round, so longitude `lon` faces the
        user; then hold it there while the place is shown."""
        now = time.time()
        target = (-lon) % 360.0
        delta = ((target - self._sweep + 540.0) % 360.0) - 180.0
        self._turn = (self._sweep, delta, now, 0.0 if self.reduce_motion else self.TURN_S)
        self._hold_until = now + self.SHOW_S

    def show_place(self, place, kind: str = "") -> None:
        """Light `place` (a core.geo.Place) with its name, and turn to it."""
        from core import geo
        now = time.time()
        self._route = None
        self._place = {"place": place, "v": geo.vector(place.lat, place.lon), "kind": kind,
                       "t0": now, "until": now + self.SHOW_S}
        self._turn_to(place.lon)
        self.update()

    def show_route(self, a, b, kind: str = "") -> None:
        """An arc from place `a` to place `b` along the great circle, drawn
        as it goes, both ends named; the globe turns to its middle."""
        import numpy as np
        from core import geo
        va, vb = geo.vector(a.lat, a.lon), geo.vector(b.lat, b.lon)
        omega = math.acos(max(-1.0, min(1.0, float(va @ vb))))
        ts = np.linspace(0.0, 1.0, 64)
        if omega < 1e-6:
            arc = np.repeat(va[None, :], len(ts), axis=0)
        else:
            arc = (np.sin((1 - ts) * omega)[:, None] * va
                   + np.sin(ts * omega)[:, None] * vb) / math.sin(omega)
        # Lifted off the surface in its middle, so it reads as a flight.
        arc *= (1.0 + 0.10 * np.sin(ts * math.pi))[:, None]
        mid = arc[len(arc) // 2]
        now = time.time()
        self._place = None
        self._route = {"a": a, "b": b, "va": va, "vb": vb, "arc": arc, "kind": kind,
                       "t0": now, "until": now + self.SHOW_S}
        self._turn_to(math.degrees(math.atan2(mid[0], mid[2])))
        self.update()

    def _screen(self, V, cx: float, cy: float, r: float):
        """Unit vectors (N, 3) of the unturned globe → screen x, screen y and
        depth (> 0 faces the user), after the turn (_sweep) and the tilt."""
        s, t = math.radians(self._sweep), math.radians(self._TILT)
        cs, ss, ct, st = math.cos(s), math.sin(s), math.cos(t), math.sin(t)
        x = V[:, 0] * cs + V[:, 2] * ss
        z = V[:, 2] * cs - V[:, 0] * ss
        y = V[:, 1]
        return cx + x * r, cy - (y * ct - z * st) * r, y * st + z * ct

    def _paint_coast(self, p: QPainter, cx: float, cy: float, r: float) -> None:
        """The coastlines on the side facing the user only."""
        coast = self._coast
        if coast is None:
            return
        import numpy as np
        V, joined = coast
        X, Y, D = self._screen(V, cx, cy, r)
        dim = 0.5 if self.muted else 1.0
        p.setBrush(Qt.BrushStyle.NoBrush)
        # A cosmetic pen (1 device pixel, never scaled): Qt draws it with its
        # fast line rasteriser. A 1.25 px pen goes through the full path
        # stroker instead — measured 9 ms a frame for these ~1 400 segments,
        # against 0.4 ms.
        pen = QPen(qcol(C.PRI, int(215 * dim)), 1.0)
        pen.setCosmetic(True)
        p.setPen(pen)
        self._draw_runs(p, np.column_stack((X, Y)), joined & (D[:-1] > 0) & (D[1:] > 0))

    @staticmethod
    def _draw_runs(p: QPainter, XY, seg) -> None:
        """Draw the segments i → i+1 of the points XY (n, 2) for which
        seg[i] is True, each run of consecutive ones as one polyline."""
        import numpy as np
        if not seg.any():
            return
        edges = np.flatnonzero(np.diff(np.concatenate(([0], seg.view(np.int8), [0]))))
        for a, b in zip(edges[0::2].tolist(), edges[1::2].tolist()):
            p.drawPolyline(_qpolygon(XY[a:b + 1]))

    def _fade(self, shown: dict, now: float) -> float:
        """0 → 1 over the first 0.3 s, back to 0 over the last second."""
        return max(0.0, min(1.0, (now - shown["t0"]) / 0.3, shown["until"] - now))

    def _paint_mark(self, p: QPainter, x: float, y: float, depth: float, alpha: float,
                    label: str, kind: str, now: float, r: float, left: bool = False) -> None:
        """A lit point: a ring that keeps opening, the dot, and its name in a
        tag beside it (not while the point is behind the globe)."""
        if depth < 0:
            alpha *= 0.30
        col = QColor(C.ACC2)
        k = (now * 0.8) % 1.0
        ring = QColor(col)
        ring.setAlphaF(alpha * (1.0 - k) * 0.9)
        p.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(ring, 1.0)
        pen.setCosmetic(True)               # the fast thin-line path (see _paint_coast)
        p.setPen(pen)
        p.drawEllipse(QPointF(x, y), 4 + 14 * k, 4 + 14 * k)
        dot = QColor(col)
        dot.setAlphaF(alpha)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(dot)
        p.drawEllipse(QPointF(x, y), 4.2, 4.2)
        p.setBrush(qcol(C.WHITE, int(255 * alpha)))
        p.drawEllipse(QPointF(x, y), 1.6, 1.6)
        if depth < 0 or not label:
            return
        f = _display(8, QFont.Weight.Bold)
        f.setPixelSize(max(11, int(r * 0.075)))
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
        fk = _display(7, QFont.Weight.DemiBold)
        fk.setPixelSize(max(9, int(r * 0.05)))
        fk.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        fm, fmk = QFontMetricsF(f), QFontMetricsF(fk)
        w = max(fm.horizontalAdvance(label), fmk.horizontalAdvance(kind) if kind else 0) + 18
        h = fm.height() + (fmk.height() if kind else 0) + 8
        gap = 16
        left = left or x + gap + w > self.width() - 6
        bx = x - gap - w if left else x + gap
        box = QRectF(bx, y - h / 2, w, h)
        line = QColor(col)
        line.setAlphaF(alpha * 0.8)
        p.setPen(QPen(line, 1))
        p.drawLine(QPointF(x + (-5 if left else 5), y), QPointF(box.right() if left else box.left(), y))
        p.setBrush(qcol(C.PANEL, int(225 * alpha)))
        p.drawRoundedRect(box, 5, 5)
        ty = box.top() + 4
        if kind:
            p.setFont(fk)
            p.setPen(qcol(C.ACC2, int(255 * alpha)))
            p.drawText(QRectF(box.left() + 9, ty, w, fmk.height()), Qt.AlignmentFlag.AlignVCenter, kind)
            ty += fmk.height()
        p.setFont(f)
        p.setPen(qcol(C.WHITE, int(255 * alpha)))
        p.drawText(QRectF(box.left() + 9, ty, w, fm.height()), Qt.AlignmentFlag.AlignVCenter, label)

    def _paint_places(self, p: QPainter, cx: float, cy: float, r: float) -> None:
        """The place or the route being shown, if any."""
        import numpy as np
        now = time.time()
        if self._place is not None:
            sh = self._place
            if now >= sh["until"]:
                self._place = None
            else:
                X, Y, D = self._screen(sh["v"][None, :], cx, cy, r)
                self._paint_mark(p, X[0], Y[0], D[0], self._fade(sh, now),
                                 sh["place"].label.upper(), sh["kind"].upper(), now, r)
        if self._route is not None:
            sh = self._route
            if now >= sh["until"]:
                self._route = None
                return
            alpha = self._fade(sh, now)
            arc = sh["arc"]
            n = max(2, int(len(arc) * min(1.0, (now - sh["t0"]) / 1.4)))   # drawn as it goes
            X, Y, D = self._screen(arc[:n], cx, cy, r)
            path, pen_down = QPainterPath(), False
            for x, y, d in zip(X.tolist(), Y.tolist(), D.tolist()):
                # Above the surface, so a point just behind the rim still shows.
                if d <= -0.15:
                    pen_down = False
                elif pen_down:
                    path.lineTo(x, y)
                else:
                    path.moveTo(x, y)
                    pen_down = True
            # Two thin lines a pixel apart read as one 2 px line, and stay on
            # Qt's fast thin-line path (a real 2 px pen costs ~2 ms a frame).
            col = QColor(C.ACC2)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for dy, a in ((1.0, 0.45), (0.0, 1.0)):
                col.setAlphaF(alpha * a)
                pen = QPen(col, 1.0)
                pen.setCosmetic(True)
                p.setPen(pen)
                p.drawPath(path.translated(0, dy))
            ends = self._screen(np.stack([sh["va"], sh["vb"]]), cx, cy, r)
            xa, xb = float(ends[0][0]), float(ends[0][1])
            for i, (pl, left) in enumerate(((sh["a"], xa < xb), (sh["b"], xb <= xa))):
                if i == 1 and n < len(arc):
                    continue                    # the far end lights when the arc reaches it
                kind = sh["kind"].upper() if i == 0 else ""
                self._paint_mark(p, float(ends[0][i]), float(ends[1][i]), float(ends[2][i]),
                                 alpha, pl.label.upper(), kind, now, r, left=left)

    def push_levels(self, levels, hop: float, at: float) -> None:
        """Thread-safe: a schedule of 20 ms loudness values for speech that is
        about to be heard, the first one sounding at wall-clock time `at`.

        The playback thread hands over up to 200 ms of audio at once and far
        faster than it plays, so a single level per batch would move five times
        a second and run ahead of the sound. Batches are instead appended into
        one timeline that `_step()` plays out against the clock."""
        try:
            if not levels:
                return
            hop = max(1e-3, float(hop))
            at = float(at)
            new = [float(v) for v in levels]
            cur = self._levels
            if cur is not None:
                old, t0, ohop = cur
                if abs(ohop - hop) < 1e-6:
                    i = int(round((at - t0) / hop))
                    if 0 <= i <= len(old) + 1:
                        merged = old[:i] + new
                        played = int((time.time() - t0) / hop) - 2
                        if played > 60:
                            merged = merged[played:]
                            t0 += played * hop
                        self._levels = (merged, t0, hop)
                        return
            self._levels = (new, at, hop)
        except Exception:
            pass

    def set_audio_level(self, level: float) -> None:
        """Thread-safe entry point for the audio threads. Stores the louder of
        the incoming level and the current value so brief gaps between chunks
        don't make the waveform stutter; _step() decays it back down."""
        try:
            lv = float(level)
        except (TypeError, ValueError):
            return
        if lv < 0.0:
            lv = 0.0
        elif lv > 1.0:
            lv = 1.0
        if lv > self._live_amp:
            self._live_amp = lv

    def _working(self) -> bool:
        return self.busy or self.state == "CONNECTING"

    def _rates(self) -> tuple[float, float]:
        """Degrees per second for the globe's turn and for the satellites."""
        if self.muted:
            return 3.0, 4.0
        if self._working():
            return 45.0, 110.0
        if self.speaking:
            return 20.0, 34.0
        return 10.0, 14.0

    def _step(self):
        self._tick += 1
        now = time.time()

        # The assistant's own voice arrives as a schedule; play it out against
        # the clock. The loudest of the last few frames is taken so a short
        # peak between two ticks is not skipped.
        sched = self._levels
        if sched is not None:
            levels, t0, hop = sched
            i = int((now - t0) / hop)
            if 0 <= i < len(levels):
                peak = max(levels[max(0, i - 2):i + 1])
                if peak > self._live_amp:
                    self._live_amp = peak
            elif i >= len(levels):
                self._levels = None         # schedule spent

        # Audio threads push peaks into _live_amp; decay it toward silence so
        # gaps between chunks fade out instead of freezing, then smooth it.
        self._live_amp *= 0.86
        self._amp_disp += (self._live_amp - self._amp_disp) * 0.45
        amp = self._amp_disp

        # Integrated, not derived from absolute time: multiplying wall-clock by
        # a rate that changes with state would jump the rings the instant the
        # state changes.
        dt = min(0.10, max(0.0, now - self._step_t))
        self._step_t = now
        self._core_phase += dt
        # Eased toward the state's pace: the bead speeds up into a task and
        # settles back after it, rather than switching speed in one frame.
        want_s, want_o = self._rates()
        self._rate_s += (want_s - self._rate_s) * 0.06
        self._rate_o += (want_o - self._rate_o) * 0.06
        if self._turn is not None:
            # Turning to a place (#7): eased in and out, the short way round.
            a0, delta, t0, dur = self._turn
            k = 1.0 if dur <= 0 else min(1.0, (now - t0) / dur)
            self._sweep = (a0 + delta * (k * k * (3.0 - 2.0 * k))) % 360.0
            if k >= 1.0:
                self._turn = None
        elif now >= self._hold_until:
            self._sweep = (self._sweep + dt * self._rate_s) % 360.0
        self._orbit = (self._orbit + dt * self._rate_o) % 360.0

        self._blink_tick += 1
        if self._blink_tick >= 38:
            self._blink = not self._blink
            self._blink_tick = 0
            _blinked = True
        else:
            _blinked = False

        # Repaint throttling — advancing the animation state is cheap at 60 Hz,
        # the paint is not. Active (speaking, audio, working) paints at ~30 Hz;
        # idle drops to ~12 Hz, which the globe's slow turn does not need more
        # than, so a quiet HUD stops pinning a CPU core.
        self._paint_tick = (self._paint_tick + 1) % 30
        active = (self.speaking or amp > 0.02 or self._working() or self._turn is not None
                  or self._place is not None or self._route is not None)
        if _blinked or (self._paint_tick % 2 == 0 if active
                        else self._paint_tick % 5 == 0):
            # Nothing is on screen when the window is hidden or minimised, so
            # painting is pure waste — and this app is meant to sit running
            # all day.
            if self._on_screen():
                self.update()

    def _on_screen(self) -> bool:
        """True only when this canvas can actually be seen by the user."""
        try:
            if not self.isVisible():
                return False
            win = self.window()
            return not (win.isMinimized() or win.isHidden())
        except Exception:
            return True      # never let a visibility check stop the HUD drawing

    # ── the core ─────────────────────────────────────────────────────────────
    # Software QPainter, no GPU. The static layer is drawn once per size and
    # accent; a frame adds the meridians, the satellites, the voice ring and
    # the status line.

    # The satellites' orbits: width and height (in globe radii), tilt in
    # degrees, speed relative to _orbit, and where the first satellite starts.
    _ORBITS = ((1.52, 0.30, -9.0, 1.0, 0.0), (1.30, 0.44, 15.0, -0.7, 140.0))

    @staticmethod
    def _geometry(W: float, H: float) -> tuple[float, float, float]:
        """Centre and radius of the globe: as large as the canvas allows while
        leaving room for the orbits on the sides and, below, the projector
        ring and the status line."""
        r = max(24.0, min(W / 3.4, H / 2.95))
        return W / 2.0, H * 0.43, r

    def _point(self, cx: float, cy: float, r: float, x: float, y: float,
               z: float) -> tuple[float, float, float]:
        """A point of the unit globe (y up, z towards the viewer) on screen,
        after the tilt: (screen x, screen y, depth — positive faces us)."""
        t = math.radians(self._TILT)
        yt = y * math.cos(t) - z * math.sin(t)
        zt = y * math.sin(t) + z * math.cos(t)
        return cx + x * r, cy - yt * r, zt

    @staticmethod
    def _wire(pts: list[tuple[float, float, float]]) -> tuple[QPainterPath, QPainterPath]:
        """A closed loop of projected points, split into the part that faces
        the viewer and the part behind the globe."""
        front, back = QPainterPath(), QPainterPath()
        last = None
        x0, y0, d0 = pts[-1]
        for x, y, d in pts:
            side = front if d0 + d >= 0 else back
            if side is not last:
                side.moveTo(x0, y0)
                last = side
            side.lineTo(x, y)
            x0, y0, d0 = x, y, d
        return front, back

    def _static_layer(self, W: int, H: int) -> QPixmap:
        dpr = self.devicePixelRatioF()
        pm = QPixmap(max(1, int(W * dpr)), max(1, int(H * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(qcol(C.PANEL))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy, r = self._geometry(W, H)

        # The light the core gives off, and a few stars in it.
        g = QRadialGradient(cx, cy, r * 2.4)
        g.setColorAt(0.0, qcol(C.PRI, C.GLOW_A))
        g.setColorAt(1.0, qcol(C.PRI, 0))
        p.fillRect(QRectF(0, 0, W, H), QBrush(g))
        rnd = random.Random(int(W) * 7919 + int(H))
        p.setPen(Qt.PenStyle.NoPen)
        for _ in range(90):
            sx, sy = rnd.uniform(0, W), rnd.uniform(0, H)
            p.setBrush(qcol(C.PRI, rnd.randint(25, 110)))
            p.drawEllipse(QPointF(sx, sy), rnd.uniform(0.5, 1.4), rnd.uniform(0.5, 1.4))

        self._paint_projector(p, cx, cy, r)

        # The orbits: all of each, faint, under the globe...
        p.setBrush(Qt.BrushStyle.NoBrush)
        for rx, ry, tilt, _speed, _start in self._ORBITS:
            p.save()
            p.translate(cx, cy)
            p.rotate(tilt)
            p.setPen(QPen(qcol(C.PRI, 45), 1))
            p.drawEllipse(QPointF(0, 0), rx * r, ry * r)
            p.restore()

        # ...the globe, lit off-centre so it reads as a sphere...
        body = QRadialGradient(QPointF(cx, cy), r, QPointF(cx - r * 0.3, cy - r * 0.35))
        body.setColorAt(0.0, qcol(C.PRI, 14))
        body.setColorAt(0.75, qcol(C.PRI, 26))
        body.setColorAt(1.0, qcol(C.PRI, 70))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(body))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(qcol(C.PRI, 40), max(3.0, r * 0.05)))
        p.drawEllipse(QPointF(cx, cy), r * 1.02, r * 1.02)
        p.setPen(QPen(qcol(C.PRI, 190), 1.4))
        p.drawEllipse(QPointF(cx, cy), r, r)

        # ...its latitudes, which the turn leaves where they are...
        for lat in range(-60, 61, 20):
            a = math.radians(lat)
            pts = [self._point(cx, cy, r, math.cos(a) * math.sin(b), math.sin(a),
                               math.cos(a) * math.cos(b))
                   for b in (i * math.pi / 24 for i in range(48))]
            front, back = self._wire(pts)
            p.setPen(QPen(qcol(C.PRI, 30), 1))
            p.drawPath(back)
            p.setPen(QPen(qcol(C.PRI, 95 if lat else 150), 1))
            p.drawPath(front)

        # ...and the front half of each orbit, over it.
        for rx, ry, tilt, _speed, _start in self._ORBITS:
            p.save()
            p.translate(cx, cy)
            p.rotate(tilt)
            p.setPen(QPen(qcol(C.PRI, 110), 1))
            p.drawArc(QRectF(-rx * r, -ry * r, 2 * rx * r, 2 * ry * r), 180 * 16, 180 * 16)
            p.restore()
        p.end()
        return pm

    def _name_layer(self, W: int, H: int) -> QPixmap:
        """The name and its titles on a clear pixmap, laid over the turning
        meridians so the lines never cross the letters."""
        dpr = self.devicePixelRatioF()
        pm = QPixmap(max(1, int(W * dpr)), max(1, int(H * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_name(p, *self._geometry(W, H))
        p.end()
        return pm

    def _paint_projector(self, p: QPainter, cx: float, cy: float, r: float) -> None:
        """The ring the globe floats over, and the light rising from it."""
        py = cy + r * 1.22
        beam = QLinearGradient(0, py, 0, cy)
        beam.setColorAt(0.0, qcol(C.PRI, 34))
        beam.setColorAt(1.0, qcol(C.PRI, 0))
        cone = QPainterPath()
        cone.moveTo(cx - r * 0.95, py)
        cone.lineTo(cx - r * 0.55, cy)
        cone.lineTo(cx + r * 0.55, cy)
        cone.lineTo(cx + r * 0.95, py)
        cone.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(beam))
        p.drawPath(cone)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k, alpha in ((1.0, 150), (0.82, 90), (0.62, 60), (0.40, 40)):
            p.setPen(QPen(qcol(C.PRI, alpha), 1.2 if k == 1.0 else 1))
            p.drawEllipse(QPointF(cx, py), r * k, r * k * 0.2)
        # The graduation round the outer ring.
        ticks = []
        for i in range(72):
            a = math.radians(i * 5.0)
            ca, sa = math.cos(a), math.sin(a)
            ticks.append(QLineF(cx + ca * r * 1.06, py + sa * r * 1.06 * 0.2,
                                cx + ca * r * 1.14, py + sa * r * 1.14 * 0.2))
        p.setPen(QPen(qcol(C.PRI, 80), 1))
        p.drawLines(ticks)

    def _paint_name(self, p: QPainter, cx: float, cy: float, r: float) -> None:
        """The name inside the globe, lit from within, then what it is and
        the release. Sized from the string rather than from the radius alone:
        "J.A.R.V.I.S" and a name someone renamed to "MAX" are very different
        widths."""
        name = (self._assistant_name or "").upper()
        size = max(12.0, min(r * 0.30, r * 1.5 / max(1, len(name)) * 1.25))
        if name:
            f = _display(10, QFont.Weight.Bold)
            f.setPixelSize(int(size))
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, size * 0.24)
            path = QPainterPath()
            path.addText(QPointF(0, 0), f, name)
            box = path.boundingRect()
            path.translate(cx - box.center().x(), cy - size * 0.12 - box.center().y())
            for width, alpha in ((size * 0.22, 22), (size * 0.10, 45)):
                pen = QPen(qcol(C.PRI, alpha), width)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.strokePath(path, pen)
            p.fillPath(path, QBrush(qcol(C.WHITE)))
        y = cy + size * 0.55
        f = _display(8, QFont.Weight.Bold)
        f.setPixelSize(max(10, int(r * 0.10)))
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, max(2.0, r * 0.04))
        p.setFont(f)
        p.setPen(qcol(C.PRI))
        p.drawText(QRectF(cx - r, y, 2 * r, r * 0.14), Qt.AlignmentFlag.AlignCenter, "AI CORE")
        f = _display(7, QFont.Weight.DemiBold)
        f.setPixelSize(max(9, int(r * 0.072)))
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, max(1.0, r * 0.015))
        p.setFont(f)
        p.setPen(qcol(C.TEXT_MED))
        p.drawText(QRectF(cx - r, y + r * 0.15, 2 * r, r * 0.12),
                   Qt.AlignmentFlag.AlignCenter, APP_VERSION)

    def _status(self) -> tuple[str, str]:
        """What the assistant is doing, and its colour."""
        if self.muted:
            return "MUTED", C.MUTED_C
        if self.speaking:
            return "SPEAKING", C.PRI
        if self.busy:
            # Only while a tool is actually running — the task bar below says
            # which one.
            return "WORKING", C.ACC2
        if self.state == "CONNECTING":
            return "CONNECTING", C.ACC2
        if self.state == "LISTENING":
            return "LISTENING", C.GREEN
        return self.state, C.TEXT_MED

    _MERIDIANS = None     # (V (6 × 49, 3), joined), built on first use

    def _paint_meridians(self, p: QPainter, cx: float, cy: float, r: float) -> None:
        """The globe's meridians, turned by _sweep like the coastlines: six
        great circles through the poles, the halves behind the globe fainter
        than those in front. The circles are unit vectors made once and
        turned with numpy (#7): 1.3 ms a frame in plain Python before."""
        import numpy as np
        if HudCanvas._MERIDIANS is None:
            t = np.arange(49) * (math.pi / 24)          # 48 steps, closed: point 48 = point 0
            rows = []
            for k in range(6):
                lon = math.radians(k * 30.0)
                rows.append(np.stack([np.cos(t) * math.sin(lon), np.sin(t),
                                      np.cos(t) * math.cos(lon)], axis=1))
            joined = np.ones(6 * 49 - 1, dtype=bool)
            joined[48::49] = False                      # no segment between two circles
            HudCanvas._MERIDIANS = (np.concatenate(rows), joined)
        V, joined = HudCanvas._MERIDIANS
        X, Y, D = self._screen(V, cx, cy, r)
        XY = np.column_stack((X, Y))
        front = (D[:-1] + D[1:]) >= 0                   # the same rule as _wire
        dim = 0.5 if self.muted else 1.0
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(qcol(C.PRI, int(32 * dim)), 1))
        self._draw_runs(p, XY, joined & ~front)
        p.setPen(QPen(qcol(C.PRI, int(120 * dim)), 1))
        self._draw_runs(p, XY, joined & front)

    def _paint_heart(self, p: QPainter, cx: float, cy: float, r: float,
                     col: QColor) -> None:
        """A light at the heart of the globe that swells with the voice."""
        k = min(1.0, self._amp_disp * 1.4)
        pulse = 0.5 + 0.5 * math.sin(self._core_phase * 1.6)
        alpha = int(26 + 18 * pulse + 70 * k)
        g = QRadialGradient(cx, cy, r * 0.85)
        c = QColor(col)
        c.setAlpha(alpha)
        g.setColorAt(0.0, c)
        c.setAlpha(0)
        g.setColorAt(1.0, c)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), r * 0.85, r * 0.85)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _paint_satellites(self, p: QPainter, cx: float, cy: float, r: float,
                          col: QColor) -> None:
        """Two lights on each orbit; dimmed while they pass behind the globe."""
        p.setPen(Qt.PenStyle.NoPen)
        for rx, ry, tilt, speed, start in self._ORBITS:
            ta = math.radians(tilt)
            for extra in (0.0, 180.0):
                th = math.radians(self._orbit * speed + start + extra)
                ex, ey = rx * r * math.cos(th), ry * r * math.sin(th)
                sx = cx + ex * math.cos(ta) - ey * math.sin(ta)
                sy = cy + ex * math.sin(ta) + ey * math.cos(ta)
                hidden = math.sin(th) < 0 and math.hypot(sx - cx, sy - cy) < r
                a = 0.3 if hidden else 1.0
                halo = QRadialGradient(sx, sy, r * 0.07)
                c = QColor(col)
                c.setAlpha(int(150 * a))
                halo.setColorAt(0.0, c)
                c.setAlpha(0)
                halo.setColorAt(1.0, c)
                p.setBrush(QBrush(halo))
                p.drawEllipse(QPointF(sx, sy), r * 0.07, r * 0.07)
                p.setBrush(QBrush(qcol(C.WHITE, int(235 * a))))
                p.drawEllipse(QPointF(sx, sy), 2.0, 2.0)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _paint_voice(self, p: QPainter, cx: float, cy: float, r: float,
                     col: QColor) -> None:
        """The voice: a ring that breathes at rest and swells with the sound."""
        amp = self._amp_disp
        live = (self.speaking or amp > 0.04) and not self.muted
        t = self._core_phase
        k = min(1.0, amp * 1.4) if live else 0.0
        R0 = r * 1.10
        if k > 0.02:
            glow = QRadialGradient(cx, cy, R0 * 1.3)
            c = QColor(col)
            for at, a in ((0.62, 0), (0.77, int(70 * k)), (0.95, 0)):
                c.setAlpha(a)
                glow.setColorAt(at, QColor(c))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(glow))
            p.drawEllipse(QPointF(cx, cy), R0 * 1.3, R0 * 1.3)
            p.setBrush(Qt.BrushStyle.NoBrush)
        import numpy as np
        a = np.arange(145) * (2.0 * math.pi / 144)      # closed: point 144 = point 0
        for phase, alpha, width in ((0.0, 230, 1.5), (2.1, 90, 1.0)):
            breath = 0.007 * math.sin(t * 0.9 + phase)
            d = breath + k * (0.060 * np.sin(3 * a + t * 1.7 + phase)
                              + 0.035 * np.sin(5 * a - t * 2.3)
                              + 0.020 * np.sin(9 * a + t * 3.1 + phase))
            rad = R0 * (1 + d)
            ring = _qpolygon(np.column_stack((cx + rad * np.cos(a), cy + rad * np.sin(a))))
            # Quiet at rest so the globe reads first; bright with the sound.
            c = QColor(col)
            c.setAlpha(int(alpha * (0.45 + 0.55 * k) * (0.6 if self.muted else 1.0)))
            p.setPen(QPen(c, width))
            p.drawPolyline(ring)

    def _paint_status(self, p: QPainter, cx: float, cy: float, r: float,
                      label: str, col: QColor) -> None:
        """What the assistant is doing, under the projector ring: a pulsing
        dot and the word, in the state's colour."""
        f = _display(8, QFont.Weight.Bold)
        f.setPixelSize(max(10, int(r * 0.075)))
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, max(1.5, r * 0.02))
        p.setFont(f)
        fm = QFontMetricsF(f)
        tw = fm.horizontalAdvance(label)
        dot = max(2.5, r * 0.016)
        ty = min(self.height() - 8.0, cy + r * 1.58)
        x0 = cx - (tw + dot * 5) / 2.0
        pulse = 0.55 + 0.45 * math.sin(self._core_phase * 3.0)
        c = QColor(col)
        c.setAlphaF(pulse)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawEllipse(QPointF(x0 + dot, ty - fm.ascent() * 0.36), dot, dot)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor(col))
        p.drawText(QPointF(x0 + dot * 5, ty), label)

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():      # device not ready (e.g. 0-size during layout) — skip cleanly
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()

        # The static layer, rebuilt only when the size, the name (written in
        # the globe) or the colours (accent picker, theme) change.
        key = (W, H, self.devicePixelRatioF(), self._assistant_name, C.PRI, C.PANEL)
        if self._static is None or self._static_key != key:
            self._static = self._static_layer(W, H)
            self._names = self._name_layer(W, H)
            self._static_key = key
        p.drawPixmap(0, 0, self._static)

        cx, cy, r = self._geometry(W, H)
        label, hexcol = self._status()
        col = QColor(hexcol)
        self._paint_heart(p, cx, cy, r, col)
        self._paint_meridians(p, cx, cy, r)
        self._paint_coast(p, cx, cy, r)
        p.drawPixmap(0, 0, self._names)
        self._paint_voice(p, cx, cy, r, col)
        self._paint_satellites(p, cx, cy, r, col)
        self._paint_places(p, cx, cy, r)
        self._paint_status(p, cx, cy, r, label, col)
        p.end()   # end deterministically so the backing store never flushes an active painter


def _tail_lines(fm: QFontMetricsF, text: str, width: float, max_lines: int) -> list[str]:
    """The END of `text` in at most `max_lines` lines of `width`, as subtitles
    show it: the last words. Lines are filled from the last word backwards;
    the first line opens on … when earlier words did not fit."""
    words = text.split()

    def line_ending_at(end: int, room: float) -> int:
        """Index of the first word of the line that ends before words[end]."""
        start = end - 1
        while start > 0 and fm.horizontalAdvance(" ".join(words[start - 1:end])) <= room:
            start -= 1
        return start

    lines: list[str] = []
    end = len(words)
    while end > 0 and len(lines) < max_lines:
        start = line_ending_at(end, width)
        if start > 0 and len(lines) == max_lines - 1:
            # The text goes on before this line: make room for the "… ".
            start = line_ending_at(end, width - fm.horizontalAdvance("… "))
            lines.insert(0, "… " + " ".join(words[start:end]))
        else:
            lines.insert(0, " ".join(words[start:end]))
        end = start
    # A single word wider than the bar (a URL) keeps its end, not its start.
    return [fm.elidedText(ln, Qt.TextElideMode.ElideLeft, width) for ln in lines]


class _CaptionBar(QWidget):
    """Live subtitles (AMELIORATIONS #14): what the user says and what the
    assistant answers, word by word while it is being said.

    Two lines at most — the last words — the user's in TEXT_MED, the
    assistant's in WHITE, under a small tag saying who speaks. It fades out
    four seconds after the sentence ends.

    It is laid OVER the foot of the stage, not under it in the layout: a band
    that came and went would resize the core at every sentence (and rebuild
    its static layer), and one always there would take room from it in
    silence. It lets the mouse through to what is under it."""

    _LINGER_MS = 4000
    _FADE_MS = 450
    _PX = {"normal": 17, "large": 27}     # text size in pixels, per setting
    _MAX_W = 980
    _PAD_X, _PAD_Y = 18, 10

    def __init__(self, stage: QWidget, assistant_name: str):
        super().__init__(stage)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._stage = stage
        stage.installEventFilter(self)          # follow its size
        self.assistant_name = assistant_name
        self._mode = "normal"
        self._who = ""                          # "user" or "assistant"
        self._text = ""
        self._lines: list[str] = []
        self._alpha = 1.0
        self._linger = QTimer(self)
        self._linger.setSingleShot(True)
        self._linger.timeout.connect(self._fade_out)
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(self._FADE_MS)
        self._fade.setStartValue(1.0)
        self._fade.setEndValue(0.0)
        self._fade.valueChanged.connect(self._on_fade)
        self._fade.finished.connect(self.clear)
        self.hide()

    # ── What main.py feeds it (through JarvisUI.caption) ────────────────────

    def set_mode(self, mode: str) -> None:
        """'normal', 'large' or 'off' (memory.config_manager.CAPTION_MODES)."""
        self._mode = mode if mode in ("normal", "large", "off") else "normal"
        if self._mode == "off":
            self.clear()
        else:
            self._layout()

    def show_caption(self, who: str, text: str, final: bool) -> None:
        """`text` is everything `who` has said in this turn so far."""
        if self._mode == "off":
            return
        text = " ".join(str(text or "").split())
        if not text:
            if final:
                self._linger.start(self._LINGER_MS)
            return
        self._fade.stop()
        self._alpha = 1.0
        self._who = "user" if who == "user" else "assistant"
        self._text = text
        self._layout()
        self.show()
        self.raise_()
        if final:
            self._linger.start(self._LINGER_MS)
        else:
            self._linger.stop()

    def clear(self) -> None:
        self._linger.stop()
        self._fade.stop()
        self._text, self._lines = "", []
        self.hide()

    # ── Drawing ─────────────────────────────────────────────────────────────

    def _fade_out(self) -> None:
        self._fade.start()

    def _on_fade(self, v) -> None:
        self._alpha = float(v)
        self.update()

    def _text_font(self) -> QFont:
        f = _font(12, QFont.Weight.Medium)
        f.setPixelSize(self._PX.get(self._mode, 17))
        return f

    @staticmethod
    def _tag_font() -> QFont:
        return _font(7, QFont.Weight.Bold)

    def eventFilter(self, obj, ev):
        if obj is self._stage and ev.type() == QEvent.Type.Resize and self._text:
            self._layout()
        return False

    def _layout(self) -> None:
        """Wrap the text for the stage's width and sit on its foot."""
        if not self._text:
            return
        sw, sh = self._stage.width(), self._stage.height()
        w = int(min(self._MAX_W, max(200, sw - 40)))
        fm = QFontMetricsF(self._text_font())
        self._lines = _tail_lines(fm, self._text, w - 2 * self._PAD_X, 2)
        tag_h = QFontMetricsF(self._tag_font()).height() + 4
        h = int(2 * self._PAD_Y + tag_h + len(self._lines) * fm.lineSpacing())
        self.setGeometry((sw - w) // 2, max(0, sh - h - 14), w, h)
        self.update()

    def paintEvent(self, _):
        if not self._lines:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        a = max(0.0, min(1.0, self._alpha))
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(qcol(C.BORDER_B, int(200 * a)), 1))
        p.setBrush(qcol(C.PANEL, int(225 * a)))
        p.drawRoundedRect(box, 10, 10)

        user = self._who == "user"
        tf = self._tag_font()
        p.setFont(tf)
        p.setPen(qcol(C.TEXT_DIM if user else C.PRI, int(255 * a)))
        tfm = QFontMetricsF(tf)
        y = self._PAD_Y + tfm.ascent()
        p.drawText(QPointF(self._PAD_X, y),
                   "VOUS" if user else self.assistant_name.upper())

        f = self._text_font()
        p.setFont(f)
        fm = QFontMetricsF(f)
        p.setPen(qcol(C.TEXT_MED if user else C.WHITE, int(255 * a)))
        y = self._PAD_Y + tfm.height() + 4 + fm.ascent()
        for line in self._lines:
            p.drawText(QPointF(self._PAD_X, y), line)
            y += fm.lineSpacing()
        p.end()


class _PageTransition(QWidget):
    """A change of page, played on two still pictures (AMELIORATIONS #10).

    The page that leaves fades out; the one that arrives fades in while
    sliding 24 px into place — or, coming back to the Command Center, its
    cards light up one after the other, 40 ms apart. Only snapshots move:
    an opacity effect on the live graph or editor would re-render them at
    every frame. The real page is already in place underneath and the
    overlay lets the mouse through, so nothing waits for the animation; it
    removes itself at the end."""

    # 180 ms, not the 220 first planned: the two snapshots take 30-50 ms
    # before it starts, and the whole change must stay under 250 ms.
    _MS = 180          # fade and slide of a page
    _SHIFT = 24        # px the arriving page slides
    _STAGGER = 40      # ms between two cards of the cascade
    _CARD_MS = 160     # fade of one card
    _RISE = 10         # px a card rises while it appears

    def __init__(self, stack: QWidget, old: QPixmap, new: QPixmap,
                 cards: list[QRect] | None = None):
        super().__init__(stack)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setGeometry(stack.rect())
        self._old, self._new = old, new
        # Each card cut out of the new picture once, not at every frame.
        dpr = new.devicePixelRatio()
        self._cards: list[tuple[QRect, QPixmap]] = []
        for r in cards or []:
            piece = new.copy(QRect(int(r.x() * dpr), int(r.y() * dpr),
                                   int(r.width() * dpr), int(r.height() * dpr)))
            piece.setDevicePixelRatio(dpr)
            self._cards.append((r, piece))
        total = self._MS
        if self._cards:
            total = max(total, self._STAGGER * (len(self._cards) - 1) + self._CARD_MS)
        self._t = 0.0
        self._ease = QEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(float(total))
        self._anim.setDuration(total)
        self._anim.valueChanged.connect(self._on_tick)
        self._anim.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self._anim.start()

    def _on_tick(self, v) -> None:
        self._t = float(v)
        self.update()

    def _k(self, start: float, length: float) -> float:
        """Eased progress, 0 → 1, of a part starting at `start` ms."""
        x = (self._t - start) / length
        return self._ease.valueForProgress(max(0.0, min(1.0, x)))

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), qcol(C.BG))
        k = self._k(0, self._MS)
        if k < 1.0:
            p.setOpacity(1.0 - k)
            p.drawPixmap(QPointF(0, 0), self._old)
        if not self._cards:
            p.setOpacity(k)
            p.drawPixmap(QPointF(self._SHIFT * (1.0 - k), 0), self._new)
        else:
            for i, (r, piece) in enumerate(self._cards):
                ki = self._k(i * self._STAGGER, self._CARD_MS)
                if ki <= 0.0:
                    continue
                p.setOpacity(ki)
                p.drawPixmap(QPointF(r.x(), r.y() + self._RISE * (1.0 - ki)), piece)
        p.end()


class TaskBar(QWidget):
    """One line under the HUD that answers "is it still working?".

    Every tool the assistant runs appears here the moment it starts, with an
    animated bar and a running clock, and leaves with a green tick (or a red
    cross) and how long it took. It sits OUTSIDE the centre stack, so it stays
    visible while a video, a chart or the camera covers the HUD."""

    _H = 30
    _DONE_HOLD = 2.5      # seconds the "done" line stays before going idle

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(self._H)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self._tasks: dict[str, tuple[str, float]] = {}      # id -> (label, started)
        self._last: tuple[str, bool, float, float] | None = None  # label, ok, secs, at
        self._phase = 0.0
        self._t = time.monotonic()
        self.on_busy_changed = None          # callable(bool), set by MainWindow
        # The session's tasks, newest last, for the dashboard's agents and
        # timeline cards: {"id", "label", "at" (wall clock), "secs", "ok"};
        # "ok" is None while the task runs. on_change is called after each
        # start and finish.
        self.history: list[dict] = []
        self.on_change = None
        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._tick)
        self._tmr.start(33)

    _HISTORY = 40

    @property
    def busy(self) -> bool:
        return bool(self._tasks)

    def running(self) -> list[tuple[str, float]]:
        """(label, seconds so far) of each task running now, oldest first."""
        now = time.monotonic()
        return [(label, now - t0) for label, t0 in
                sorted(self._tasks.values(), key=lambda v: v[1])]

    def start(self, tid: str, label: str) -> None:
        was = self.busy
        self._tasks[tid] = (label or "TASK", time.monotonic())
        self.history.append({"id": tid, "label": label or "TASK", "at": time.time(),
                             "secs": None, "ok": None})
        del self.history[:-self._HISTORY]
        if not was and self.on_busy_changed:
            self.on_busy_changed(True)
        if self.on_change:
            self.on_change()
        self.update()

    def finish(self, tid: str, ok: bool = True) -> None:
        item = self._tasks.pop(tid, None)
        if item is not None:
            label, t0 = item
            now = time.monotonic()
            self._last = (label, bool(ok), now - t0, now)
            for row in reversed(self.history):
                if row["id"] == tid and row["ok"] is None:
                    row["ok"], row["secs"] = bool(ok), now - t0
                    break
        if not self.busy and self.on_busy_changed:
            self.on_busy_changed(False)
        if self.on_change:
            self.on_change()
        self.update()

    def _tick(self) -> None:
        now = time.monotonic()
        dt, self._t = now - self._t, now
        if self._tasks:
            self._phase = (self._phase + dt * 0.75) % 1.0
            self.update()
        elif self._last and now - self._last[3] < self._DONE_HOLD + 0.2:
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        # The row's hairline is drawn by its container, which also holds STOP.
        p.fillRect(self.rect(), qcol(C.PANEL))

        now = time.monotonic()
        x0, x1 = 22.0, W - 22.0
        tw = max(10.0, x1 - x0)
        ty = H - 6.0
        f = _font(8, QFont.Weight.Bold)
        p.setFont(f)
        fm = p.fontMetrics()
        text_r = QRectF(x0, 2, tw, H - 10)

        if self._tasks:
            p.fillRect(QRectF(x0, ty, tw, 1), qcol(C.BORDER))
            _tid, (label, t0) = max(self._tasks.items(), key=lambda kv: kv[1][1])
            more = len(self._tasks) - 1
            col = qcol(C.PRI)
            right = f"{now - t0:4.1f}s"
            left = f"{label}" + (f"   +{more}" if more else "")
            rw = fm.horizontalAdvance(right) + 16
            p.setPen(QPen(col, 1))
            p.drawText(text_r.adjusted(0, 0, -rw, 0),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(left, Qt.TextElideMode.ElideRight, int(tw - rw)))
            p.setPen(QPen(qcol(C.TEXT_MED), 1))
            p.drawText(text_r, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, right)

            # Indeterminate sweep: a gold segment crossing the hairline,
            # eased so it reads as motion rather than flicker.
            seg = tw * 0.22
            e = 0.5 - 0.5 * math.cos(self._phase * math.pi)
            sx = x0 - seg + e * (tw + seg)
            g = QLinearGradient(sx, 0, sx + seg, 0)
            c0 = QColor(col); c0.setAlpha(0)
            g.setColorAt(0.0, c0)
            g.setColorAt(0.5, col)
            g.setColorAt(1.0, c0)
            p.save()
            p.setClipRect(QRectF(x0, ty - 1, tw, 3))
            p.fillRect(QRectF(sx, ty - 0.5, seg, 2), QBrush(g))
            p.restore()
        elif self._last and now - self._last[3] < self._DONE_HOLD:
            label, ok, secs, at = self._last
            fade = 1.0 - (now - at) / self._DONE_HOLD
            col = QColor(qcol(C.GREEN if ok else C.RED))
            txt = (f"✓  {label} — DONE IN {secs:.1f}s" if ok
                   else f"✕  {label} — FAILED AFTER {secs:.1f}s")
            p.setPen(QPen(col, 1))
            p.drawText(text_r, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(txt, Qt.TextElideMode.ElideRight, int(tw)))
            col.setAlpha(int(255 * max(0.0, fade)))
            p.fillRect(QRectF(x0, ty - 0.5, tw, 2), col)
        # Idle: nothing. The dial already says the assistant is waiting.
        p.end()


class _ScaledImage(QLabel):
    """A picture that always fits its panel, keeping its proportions."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._src: QPixmap | None = None
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(1, 1)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setStyleSheet("background: transparent;")

    def set_source(self, px: QPixmap | None) -> None:
        self._src = px
        self._refit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._refit()

    def _refit(self) -> None:
        if self._src is None or self._src.isNull():
            self.clear()
            return
        self.setPixmap(self._src.scaled(
            max(1, self.width()), max(1, self.height()),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))


# ── Dashboard pieces ─────────────────────────────────────────────────────────
# The command centre is built from a few painted widgets: the card every pane
# sits in, a ring gauge, a voice meter, the round microphone, the TALK button,
# a status tile and the memory map. All read class C when they paint, so the
# accent picker and the light theme reach them without a rebuild.

def _caps(size: int, colour: str, weight: QFont.Weight = QFont.Weight.Bold,
          spacing: float = 1.4) -> QLabel:
    """A label in spaced capitals of the display face; text is set later."""
    lbl = QLabel()
    f = _display(size, weight)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    lbl.setFont(f)
    lbl.setStyleSheet(f"color: {colour}; background: transparent;")
    return lbl


def _text_label(size: int, colour: str, text: str = "") -> QLabel:
    """A plain label of the text face."""
    lbl = QLabel(text)
    lbl.setFont(_font(size))
    lbl.setStyleSheet(f"color: {colour}; background: transparent;")
    return lbl


class Card(QFrame):
    """A pane of the command centre: dark glass edged with a hairline, a
    bracket of light on each corner and a title in spaced capitals.

    Children go in `body` (a QVBoxLayout). `head` is the title row: a card
    adds a count or a link on its right with add_link()."""

    _R = 8.0      # corner radius

    def __init__(self, title: str = "", parent=None, pad: int = 14):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(pad, 11 if title else pad, pad, pad - 2)
        outer.setSpacing(9)
        self.head = QHBoxLayout()
        self.head.setSpacing(6)
        self.title = _caps(8, C.TEXT, spacing=1.8)
        self.title.setText(title.upper())
        self.head.addWidget(self.title)
        self.head.addStretch()
        if title:
            outer.addLayout(self.head)
        else:
            self.title.hide()
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(6)
        outer.addLayout(self.body, 1)

    def add_link(self, text: str, slot=None) -> QPushButton:
        """A small cyan word on the title row ("View all ›")."""
        b = QPushButton(text)
        b.setFont(_font(7, QFont.Weight.Bold))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(f"QPushButton {{ background: transparent; color: {C.PRI}; "
                        f"border: none; padding: 0; }}"
                        f"QPushButton:hover {{ color: {C.WHITE}; }}")
        if slot is not None:
            b.clicked.connect(slot)
        self.head.addWidget(b)
        return b

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0.0, qcol(C.PANEL2))
        g.setColorAt(1.0, qcol(C.PANEL))
        p.setBrush(QBrush(g))
        p.setPen(QPen(qcol(C.BORDER_B), 1))
        p.drawRoundedRect(r, self._R, self._R)
        # A bracket of light on each corner, just past the rounding.
        pen = QPen(qcol(C.PRI, 190), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        L, k = 14.0, self._R + 2.0
        x0, y0, x1, y1 = r.left(), r.top(), r.right(), r.bottom()
        p.drawLines([QLineF(x0 + k, y0, x0 + k + L, y0), QLineF(x0, y0 + k, x0, y0 + k + L),
                     QLineF(x1 - k, y0, x1 - k - L, y0), QLineF(x1, y0 + k, x1, y0 + k + L),
                     QLineF(x0 + k, y1, x0 + k + L, y1), QLineF(x0, y1 - k, x0, y1 - k - L),
                     QLineF(x1 - k, y1, x1 - k - L, y1), QLineF(x1, y1 - k, x1, y1 - k - L)])
        p.end()


class RingGauge(QWidget):
    """A share in a ring (CPU, memory, disk): accent while there is room,
    orange past 65 %, red past 85 %. The name and the figure sit inside."""

    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        self._label = label
        self._value = 0.0       # 0–100
        self._text = "--"
        self.setMinimumSize(70, 70)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_value(self, pct: float, text: str) -> None:
        v = max(0.0, min(100.0, pct))
        if v == self._value and text == self._text:
            return          # unchanged — skip the repaint
        self._value, self._text = v, text
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 6.0
        if side < 20:
            p.end()
            return
        w = max(4.0, side * 0.085)
        rect = QRectF((self.width() - side) / 2 + w / 2, (self.height() - side) / 2 + w / 2,
                      side - w, side - w)
        col = C.RED if self._value > 85 else C.ACC if self._value > 65 else C.PRI
        p.setPen(QPen(qcol(C.BAR_BG), w))
        p.drawEllipse(rect)
        span = int(-self._value / 100.0 * 360 * 16)
        if span:
            glow = QPen(qcol(col, 50), w * 2.2)
            glow.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(glow)
            p.drawArc(rect, 90 * 16, span)
            arc = QPen(qcol(col), w)
            arc.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(arc)
            p.drawArc(rect, 90 * 16, span)
        f = _display(7, QFont.Weight.Bold)
        f.setPixelSize(max(8, int(side * 0.13)))
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
        p.setFont(f)
        p.setPen(qcol(C.TEXT_MED))
        p.drawText(QRectF(rect.left(), rect.center().y() - side * 0.24, rect.width(), side * 0.18),
                   Qt.AlignmentFlag.AlignCenter, self._label)
        f = _display(12, QFont.Weight.Bold)
        f.setPixelSize(max(10, int(side * 0.25)))
        p.setFont(f)
        p.setPen(qcol(C.WHITE if self._text not in ("--", "N/A") else C.TEXT_DIM))
        p.drawText(QRectF(rect.left(), rect.center().y() - side * 0.07, rect.width(), side * 0.3),
                   Qt.AlignmentFlag.AlignCenter, self._text)
        p.end()


class Waveform(QWidget):
    """Bars that move with a sound level, as a voice meter.

    `level()` returns 0..1 (the HUD's smoothed audio level) and `colour()`
    the bars' colour; both are read at 20 Hz while the meter is on screen.
    At rest the bars keep a low, slow ripple so the meter reads as alive."""

    def __init__(self, level, colour, bars: int = 32, parent=None):
        super().__init__(parent)
        self._level, self._colour, self._bars = level, colour, bars
        self._t = 0.0
        self._n = 0
        self.setMinimumHeight(24)
        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._tick)
        self._tmr.start(50)

    def _tick(self) -> None:
        self._t += 0.05
        self._n = (self._n + 1) % 2
        # 20 Hz with sound, 10 Hz at rest: the ripple needs no more.
        if ((self._level() > 0.02 or self._n == 0) and self.isVisible()
                and not self.window().isMinimized()):
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _paint_bars(p, QRectF(self.rect()), self._bars, self._level(), self._t,
                    QColor(self._colour()))
        p.end()


def _paint_bars(p: QPainter, box: QRectF, bars: int, level: float, t: float,
                col: QColor) -> None:
    """Vertical bars centred on `box`'s middle line, tallest in the middle,
    their height following `level` (0..1) with a ripple running through."""
    if bars <= 0 or box.width() <= 0:
        return
    step = box.width() / bars
    w = max(1.5, step * 0.45)
    mid = box.center().y()
    level = max(0.0, min(1.0, level))
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(bars):
        u = (i + 0.5) / bars
        env = math.sin(math.pi * u) ** 1.5
        ripple = 0.5 + 0.5 * math.sin(t * 5.0 + i * 0.9) * math.sin(t * 2.3 + i * 0.37)
        h = box.height() * (0.10 + env * (0.32 * ripple + 0.58 * level * (0.35 + 0.65 * ripple)))
        c = QColor(col)
        c.setAlpha(int(110 + 145 * env))
        p.setBrush(c)
        x = box.left() + i * step + (step - w) / 2
        p.drawRoundedRect(QRectF(x, mid - h / 2, w, h), w / 2, w / 2)
    p.setBrush(Qt.BrushStyle.NoBrush)


class MicButton(QPushButton):
    """The round microphone of the voice card: rings of light round a mic,
    cyan while it listens, red and struck through while it is off."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.muted = False
        self.setFixedSize(88, 88)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        col = C.MUTED_C if self.muted else C.PRI
        hover = self.underMouse()
        g = QRadialGradient(c, 44)
        g.setColorAt(0.45, qcol(col, 70 if hover else 45))
        g.setColorAt(1.0, qcol(col, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(c, 44, 44)
        p.setBrush(QBrush(qcol(C.PANEL)))
        p.setPen(QPen(qcol(col, 90), 1))
        p.drawEllipse(c, 34, 34)
        p.setPen(QPen(qcol(col, 230), 1.6))
        p.setBrush(QBrush(qcol(C.PRI_GHO if not self.muted else C.BAD_BG)))
        p.drawEllipse(c, 25, 25)
        p.drawPixmap(int(c.x() - 12), int(c.y() - 12),
                     _icon_pixmap("mic_off" if self.muted else "mic", C.WHITE, 24))
        p.end()


class TalkButton(QPushButton):
    """TALK TO JARVIS, in the middle of the bottom bar: a pill of light with a
    voice meter on each side. A click turns the microphone on or off; the
    line under the words says what the assistant is doing."""

    def __init__(self, level, parent=None):
        super().__init__(parent)
        self._level = level
        self.title = "TALK TO JARVIS"
        self.sub = "I am listening…"
        self.colour = C.PRI
        self._t = 0.0
        self._n = 0
        self.setFixedSize(340, 52)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._tick)
        self._tmr.start(50)

    def _tick(self) -> None:
        self._t += 0.05
        self._n = (self._n + 1) % 2
        # 20 Hz with sound, 10 Hz at rest, as the Waveform.
        if ((self._level() > 0.02 or self._n == 0) and self.isVisible()
                and not self.window().isMinimized()):
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        rad = r.height() / 2
        col = QColor(self.colour)
        p.setPen(QPen(qcol(self.colour, 60 if self.underMouse() else 36), 7))
        p.drawRoundedRect(r, rad, rad)
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        g.setColorAt(0.0, qcol(C.PRI_GHO))
        g.setColorAt(1.0, qcol(C.PANEL))
        p.setBrush(QBrush(g))
        p.setPen(QPen(col, 1.4))
        p.drawRoundedRect(r, rad, rad)
        lvl = self._level()
        side = r.width() * 0.22
        _paint_bars(p, QRectF(r.left() + rad * 0.7, r.top() + 8, side, r.height() - 16),
                    12, lvl, self._t, col)
        _paint_bars(p, QRectF(r.right() - rad * 0.7 - side, r.top() + 8, side, r.height() - 16),
                    12, lvl, self._t + 1.7, col)
        f = _display(11, QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.0)
        p.setFont(f)
        p.setPen(qcol(C.WHITE))
        p.drawText(QRectF(r.left(), r.top() + 5, r.width(), r.height() * 0.55),
                   Qt.AlignmentFlag.AlignCenter, self.title)
        p.setFont(_font(7))
        p.setPen(qcol(C.TEXT_MED))
        p.drawText(QRectF(r.left(), r.center().y() + 1, r.width(), r.height() * 0.45 - 4),
                   Qt.AlignmentFlag.AlignCenter, self.sub)
        p.end()


class Tile(QWidget):
    """A small framed row: an icon in a lit square, a name, and a status in
    the status's colour. `active` adds a moving voice meter on the right, for
    an agent at work. A click emits `clicked`.

    `colour` is a hex string, or the name of a palette entry ("PRI") read at
    each paint, so a tile in the accent follows the colour picker."""

    clicked = pyqtSignal()

    def __init__(self, icon: str, title: str, status: str = "", colour: str = "",
                 parent=None):
        super().__init__(parent)
        self.icon, self.title, self.status = icon, title, status
        self.colour = colour or "PRI"
        self.active = False
        self._t = 0.0
        self.setMinimumHeight(40)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set(self, title: str | None = None, status: str | None = None,
            colour: str | None = None, icon: str | None = None,
            active: bool | None = None) -> None:
        """Changes what the tile says; repaints only when something moved."""
        new = (title if title is not None else self.title,
               status if status is not None else self.status,
               colour if colour is not None else self.colour,
               icon if icon is not None else self.icon,
               active if active is not None else self.active)
        if new != (self.title, self.status, self.colour, self.icon, self.active):
            self.title, self.status, self.colour, self.icon, self.active = new
            self.update()

    def advance(self, dt: float) -> None:
        """Moves the meter of an active tile on; called by its card's timer."""
        if self.active:
            self._t += dt
            self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(e)

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        hover = self.underMouse()
        hue = getattr(C, self.colour, self.colour)      # "PRI" → the accent now
        p.setBrush(QBrush(qcol(C.PRI_GHO if hover else C.PANEL)))
        p.setPen(QPen(qcol(C.PRI_DIM if hover else C.BORDER), 1))
        p.drawRoundedRect(r, 6, 6)
        s = min(30.0, r.height() - 10)
        box = QRectF(r.left() + 6, r.center().y() - s / 2, s, s)
        p.setBrush(QBrush(qcol(hue, 28)))
        p.setPen(QPen(qcol(hue, 120), 1))
        p.drawRoundedRect(box, 5, 5)
        ic = int(s * 0.62)
        p.drawPixmap(int(box.center().x() - ic / 2), int(box.center().y() - ic / 2),
                     _icon_pixmap(self.icon, hue, ic))
        tx = box.right() + 9
        meter = r.width() * 0.32 if self.active and r.width() > 190 else 0.0
        tw = max(10.0, r.right() - tx - meter - 8)
        f = _font(8, QFont.Weight.Bold)
        p.setFont(f)
        fm = QFontMetricsF(f)
        p.setPen(qcol(C.WHITE))
        line_h = fm.height()
        top = r.center().y() - line_h - 1 if self.status else r.center().y() - line_h / 2
        p.drawText(QRectF(tx, top, tw, line_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(self.title, Qt.TextElideMode.ElideRight, int(tw)))
        if self.status:
            f2 = _font(7)
            p.setFont(f2)
            fm2 = QFontMetricsF(f2)
            p.setPen(qcol(hue))
            p.drawText(QRectF(tx, r.center().y() + 1, tw, fm2.height()),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm2.elidedText(self.status, Qt.TextElideMode.ElideRight, int(tw)))
        if meter:
            _paint_bars(p, QRectF(r.right() - meter - 6, r.top() + 8, meter, r.height() - 16),
                        14, 0.55, self._t, QColor(hue))
        p.end()


class Constellation(QWidget):
    """The memory map: one star per field of the memory, as bright as the
    field holds facts, joined in the order the fields come. Placed from the
    field's name, so a field keeps its place from one refresh to the next."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._fields: list[tuple[str, int]] = []
        self.setMinimumSize(110, 70)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_fields(self, fields: list[tuple[str, int]]) -> None:
        if fields != self._fields:
            self._fields = list(fields)
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        pts = []
        # With nothing remembered yet, a faint sketch of the map to come.
        fields = self._fields or [(f"empty{i}", 0) for i in range(7)]
        n = len(fields)
        for i, (key, count) in enumerate(fields):
            rnd = random.Random(sum(map(ord, key)) * 31 + i)
            x = W * (0.08 + 0.84 * (i + 0.5) / n) + rnd.uniform(-0.04, 0.04) * W
            y = H * rnd.uniform(0.15, 0.85)
            pts.append((QPointF(x, y), count))
        empty = not self._fields
        if len(pts) > 1:
            p.setPen(QPen(qcol(C.PRI, 35 if empty else 90), 1))
            p.drawPolyline(*[pt for pt, _ in pts])
        top = max([c for _, c in pts] or [1]) or 1
        p.setPen(Qt.PenStyle.NoPen)
        for pt, count in pts:
            k = 0.35 + 0.65 * (count / top)
            rad = 2.0 + 3.5 * k
            g = QRadialGradient(pt, rad * 3)
            g.setColorAt(0.0, qcol(C.PRI, int((40 if empty else 120) * k)))
            g.setColorAt(1.0, qcol(C.PRI, 0))
            p.setBrush(QBrush(g))
            p.drawEllipse(pt, rad * 3, rad * 3)
            p.setBrush(QBrush(qcol(C.WHITE if count else C.TEXT_DIM, 255 if count else 120)))
            p.drawEllipse(pt, rad * 0.6, rad * 0.6)
        if empty:
            p.setPen(qcol(C.TEXT_MED))
            p.setFont(_font(8))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No memory yet")
        p.end()


class TimelineView(QWidget):
    """The session's last tasks, newest first: the hour, the task on a line
    of light, and how it went (running, done in so long, failed).

    Rows are TaskBar.history entries: {"label", "at", "secs", "ok"}."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[dict] = []
        self.setMinimumHeight(60)

    def set_rows(self, rows: list[dict]) -> None:
        self._rows = [dict(r) for r in rows]
        self.update()

    @staticmethod
    def _outcome(row: dict) -> tuple[str, str]:
        if row.get("ok") is None:
            return f"Running · {time.time() - row['at']:.0f}s", C.ACC2
        if row["ok"]:
            return f"Done · {row['secs']:.1f}s", C.GREEN
        return "Failed", C.RED

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        if not self._rows:
            p.setFont(_font(8))
            p.setPen(qcol(C.TEXT_DIM))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "No task yet this session")
            p.end()
            return
        n = 4
        step = H / n
        tf = _display(8, QFont.Weight.DemiBold, tabular=True)
        lf = _font(8)
        sf = _font(7)
        tx = QFontMetricsF(tf).horizontalAdvance("00:00") + 6
        lx = tx + 14
        p.setPen(QPen(qcol(C.BORDER_B), 1))
        p.drawLine(QPointF(tx + 5, step * 0.5), QPointF(tx + 5, step * (len(self._rows) - 0.5)))
        for i, row in enumerate(self._rows[:n]):
            cy = step * (i + 0.5)
            status, col = self._outcome(row)
            p.setFont(tf)
            p.setPen(qcol(C.TEXT_DIM))
            p.drawText(QRectF(0, cy - 9, tx, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       time.strftime("%H:%M", time.localtime(row["at"])))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcol(col))
            p.drawEllipse(QPointF(tx + 5, cy), 3, 3)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setFont(sf)
            sw = QFontMetricsF(sf).horizontalAdvance(status) + 4
            p.setPen(qcol(col))
            p.drawText(QRectF(W - sw, cy - 10, sw, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       status)
            p.setFont(lf)
            fm = QFontMetricsF(lf)
            lw = max(10.0, W - lx - sw - 8)
            p.setPen(qcol(C.TEXT))
            p.drawText(QRectF(lx, cy - 10, lw, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(row["label"].capitalize(), Qt.TextElideMode.ElideRight, int(lw)))
            # A hairline under the task, lit in its outcome's colour.
            p.fillRect(QRectF(lx, cy + 8, W - lx, 1), qcol(C.BORDER))
            p.fillRect(QRectF(lx, cy + 7.5, (W - lx) * (0.45 if row.get("ok") is None else 1.0), 2),
                       qcol(col, 150))
        p.end()

class LogWidget(QTextEdit):
    """The conversation. Lines arrive as "You: …", "<name>: …", "SYS: …",
    "ERR: …" or "FILE: …". For the two speakers the prefix becomes a label in
    small capitals over the message; everything else is set small and quiet,
    so the exchange is what reads first. Each line appears whole."""
    _sig = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        # Cap scrollback so an hours-long session can't grow the document
        # without bound — keeps memory flat and every insert cheap. Oldest
        # lines drop off the top automatically.
        self.document().setMaximumBlockCount(600)
        self.setFont(_font(10))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(f"""
            QTextEdit {{
                background: transparent;
                color: {C.TEXT};
                border: none;
                selection-background-color: {C.PRI_GHO};
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 6px;
                border: none;
            }}
            QScrollBar::handle:vertical {{
                background: {C.BORDER_B};
                border-radius: 3px;
                min-height: 20px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
            }}
        """)
        self.document().setDocumentMargin(0)
        self._ai_name_lc = "jarvis"   # updated when assistant name changes
        self._empty = True
        # Lines come from any thread; the signal brings them to the UI thread
        # in the order they were sent.
        self._sig.connect(self._render)

    def append_log(self, text: str):
        self._sig.emit(text)

    def show_turns(self, turns: list[dict], note: str = "") -> None:
        """Another conversation: the log is emptied, then `note` (a "SYS: …"
        line) and its turns — {"who": "you" | "ai", "at": "HH:MM", "text"} —
        at the time each was said. UI thread."""
        self.clear()
        self.setExtraSelections([])
        self._empty = True
        if note:
            self._render(note)
        for t in turns:
            who = "You" if t.get("who") == "you" else self._ai_name_lc.upper()
            self._render(f"{who}: {t.get('text', '')}", t.get("at", ""))

    def focus_text(self, sentence: str, words: list[str]) -> bool:
        """Scroll to the last line that says `sentence` and light the `words`
        found in it (folded: case and accents ignored) — a sentence picked in
        the memory search (#19). False when it is not in the log."""
        from memory.memory_graph import fold_map
        sentence = " ".join(str(sentence or "").split())
        block = self.document().lastBlock()
        while block.isValid() and sentence not in " ".join(block.text().split()):
            block = block.previous()
        if not block.isValid():
            return False
        text = block.text()
        folded, origin = fold_map(text)
        lit = QTextCharFormat()
        lit.setBackground(QBrush(qcol(C.PRI, 70)))
        lit.setForeground(QBrush(qcol(C.WHITE)))
        sels = []
        for w in words:
            at = folded.find(w)
            while w and at >= 0:
                end = origin[at + len(w) - 1] + 1
                cur = QTextCursor(block)
                cur.setPosition(block.position() + origin[at])
                cur.setPosition(block.position() + end, QTextCursor.MoveMode.KeepAnchor)
                sel = QTextEdit.ExtraSelection()
                sel.cursor, sel.format = cur, lit
                sels.append(sel)
                at = folded.find(w, at + len(w))
        self.setExtraSelections(sels)
        top = self.document().documentLayout().blockBoundingRect(block).top()
        self.verticalScrollBar().setValue(max(0, int(top) - 24))
        return True

    def _parse(self, text: str) -> tuple[str, str]:
        """(who, message) — who is you, ai, file, err or sys."""
        low = text.lower()
        rest = text.partition(":")[2].strip()
        if low.startswith("you:"):
            return "you", rest
        if low.startswith(f"{self._ai_name_lc}:") or low.startswith("jarvis:"):
            return "ai", rest
        if low.startswith("file:"):
            return "file", rest
        if "err" in low:
            return "err", rest if low.startswith(("err:", "sys:")) else text
        return "sys", rest if low.startswith("sys:") else text

    def _render(self, text: str, at: str = "") -> None:
        """One line; `at` is when it was said (HH:MM), now when empty."""
        who, message = self._parse(text)
        speaker = who in ("you", "ai")
        cur = self.textCursor()
        cur.movePosition(cur.MoveOperation.End)
        block = QTextBlockFormat()
        block.setTopMargin(0 if self._empty else (18 if speaker else 7))
        block.setLineHeight(135, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        if self._empty:
            cur.setBlockFormat(block)
            self._empty = False
        else:
            cur.insertBlock(block)

        if speaker:
            label = QTextCharFormat()
            label.setFont(_font(7, QFont.Weight.Bold))
            label.setForeground(QBrush(qcol(C.PRI if who == "ai" else C.TEXT_MED)))
            cur.insertText(self._ai_name_lc.upper() if who == "ai" else "YOU", label)
            when = QTextCharFormat()
            when.setFont(_font(7))
            when.setForeground(QBrush(qcol(C.TEXT_DIM)))
            cur.insertText("   " + (at or time.strftime("%H:%M")), when)
            cur.insertText(" ", label)        # a line break inside the paragraph
            body = QTextCharFormat()
            body.setFont(_font(10))
            body.setForeground(QBrush(qcol(C.WHITE if who == "you" else C.TEXT)))
            cur.insertText(message, body)
        else:
            # System lines are the bulk of the log: small, and quiet enough
            # to read past. Errors and files keep a colour.
            small = QTextCharFormat()
            small.setFont(_font(8))
            small.setForeground(QBrush(qcol({"err": C.RED, "file": C.GREEN}
                                            .get(who, C.TEXT_DIM))))
            cur.insertText(message, small)
        self.setTextCursor(cur)
        self.ensureCursorVisible()


def _fmt_size(size: int) -> str:
    if   size < 1024:    return f"{size} B"
    elif size < 1024**2: return f"{size/1024:.1f} KB"
    elif size < 1024**3: return f"{size/1024**2:.1f} MB"
    else:                return f"{size/1024**3:.1f} GB"


class FileDropZone(QWidget):
    """The attached file, as a small card above the message bar: its type,
    name and size, and a ✕ to let it go. Drops are handled by the window
    (MainWindow.dropEvent), so a file can land anywhere on it."""
    file_selected = pyqtSignal(str)
    cleared       = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(64)
        self._current_file: str | None = None
        self._hovering  = False
        self._drag_over = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._canvas = _DropCanvas(self)
        layout.addWidget(self._canvas)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._browse()

    def enterEvent(self, e):
        self._hovering = True; self._canvas.update()

    def leaveEvent(self, e):
        self._hovering = False; self._canvas.update()

    def current_file(self) -> str | None:
        return self._current_file

    def clear_file(self):
        self._current_file = None; self._canvas.update()
        self.cleared.emit()

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select a file for JARVIS", str(Path.home()),
            "All Files (*.*);;"
            "Images (*.jpg *.jpeg *.png *.gif *.webp *.bmp *.svg);;"
            "Documents (*.pdf *.docx *.txt *.md *.pptx);;"
            "Data (*.csv *.xlsx *.json *.xml);;"
            "Code (*.py *.js *.ts *.html *.css *.java *.cpp *.go);;"
            "Audio (*.mp3 *.wav *.ogg *.m4a *.aac *.flac);;"
            "Video (*.mp4 *.avi *.mov *.mkv *.wmv *.webm);;"
            "Archives (*.zip *.rar *.tar *.gz *.7z)",
        )
        if path:
            self._set_file(path)

    def _set_file(self, path: str):
        self._current_file = path
        self._canvas.update()
        self.file_selected.emit(path)


class _DropCanvas(QWidget):
    def __init__(self, zone: FileDropZone):
        super().__init__(zone)
        self._z = zone

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        z    = self._z
        W, H = self.width(), self.height()
        pad  = 6
        rect = QRectF(pad, pad, W - pad * 2, H - pad * 2)

        bg_col = qcol(C.PRI_GHO if z._drag_over else (C.INPUT if z._hovering else C.PANEL))
        p.setBrush(QBrush(bg_col)); p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 2, 2)

        if z._current_file:   border_col = qcol(C.GREEN)
        elif z._drag_over:    border_col = qcol(C.PRI)
        elif z._hovering:     border_col = qcol(C.PRI_DIM)
        else:                 border_col = qcol(C.BORDER_B)

        pen = QPen(border_col, 1, Qt.PenStyle.CustomDashLine)
        pen.setDashPattern([3, 4])
        if z._current_file:
            pen.setStyle(Qt.PenStyle.SolidLine)
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 2, 2)

        if z._current_file:   self._paint_file(p, W, H)
        elif z._drag_over:    self._paint_drag_over(p, W, H)
        else:                 self._paint_idle(p, W, H, z._hovering)

        p.end()

    def _paint_idle(self, p, W, H, hover):
        cx, cy = W / 2, H / 2
        p.setFont(_display(14))
        p.setPen(QPen(qcol(C.PRI if hover else C.TEXT_MED), 1))
        p.drawText(QRectF(0, cy - 22, W, 24), Qt.AlignmentFlag.AlignCenter,
                   "Drop a file, or click to browse")
        p.setFont(_font(7, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.TEXT_DIM), 1))
        p.drawText(QRectF(0, cy + 6, W, 14), Qt.AlignmentFlag.AlignCenter,
                   "IMAGES · VIDEO · AUDIO · PDF · DOCS · CODE · DATA")

    def _paint_drag_over(self, p, W, H):
        cx, cy = W / 2, H / 2
        p.setFont(_display(15))
        p.setPen(QPen(qcol(C.PRI), 1))
        p.drawText(QRectF(0, cy - 12, W, 24), Qt.AlignmentFlag.AlignCenter, "Release to load")

    def _paint_file(self, p, W, H):
        path = Path(self._z._current_file)
        size_str = _fmt_size(path.stat().st_size)
        ext_str  = path.suffix.upper().lstrip(".") or "FILE"

        # The file's type as a small engraved plate rather than an emoji.
        block_x, block_w = 14, 52
        plate = QRectF(block_x, H / 2 - 22, block_w, 44)
        p.setPen(QPen(qcol(C.PRI_DIM), 1))
        p.setBrush(QBrush(qcol(C.INPUT)))
        p.drawRect(plate)
        p.setFont(_display(12 if len(ext_str) <= 4 else 9, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.PRI), 1))
        p.drawText(plate, Qt.AlignmentFlag.AlignCenter, ext_str[:6])
        p.setBrush(Qt.BrushStyle.NoBrush)

        tx = block_x + block_w + 12
        tw = W - tx - 38

        p.setFont(_font(8, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.WHITE), 1))
        name = path.name if len(path.name) <= 34 else path.name[:31] + "..."
        p.drawText(QRectF(tx, H * 0.18, tw, 16),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)

        p.setFont(_font(7))
        p.setPen(QPen(qcol(C.TEXT_DIM), 1))
        p.drawText(QRectF(tx, H * 0.18 + 18, tw, 14),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   f"{ext_str}  ·  {size_str}")

        p.setFont(_font(6))
        p.setPen(QPen(qcol(C.TEXT_DIM), 1))
        par = str(path.parent)
        if len(par) > 42: par = "…" + par[-41:]
        p.drawText(QRectF(tx, H * 0.18 + 34, tw, 12),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, par)

        p.setFont(_font(9, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.RED, 180), 1))
        p.drawText(QRectF(W - 34, 0, 28, H), Qt.AlignmentFlag.AlignCenter, "✕")

    def mousePressEvent(self, e):
        z = self._z
        if z._current_file and e.pos().x() > self.width() - 34:
            z.clear_file()
        else:
            z.mousePressEvent(e)


class _CameraPreview(QWidget):
    """Floating overlay that briefly shows what the camera captured."""

    _W, _H = 244, 188

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            _CameraPreview {{
                background: {C.OVERLAY};
                border: 1px solid {C.PRI};
                border-radius: 6px;
            }}
        """)
        self.setFixedWidth(self._W)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 5, 6, 6)
        lay.setSpacing(4)

        hdr = QHBoxLayout()
        title = QLabel("VISUAL INPUT")
        title.setFont(_font(7, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch()
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(16, 16)
        close_btn.setFont(_font(8))
        close_btn.setStyleSheet(
            f"color: {C.TEXT_DIM}; background: transparent; border: none;"
        )
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.hide)
        hdr.addWidget(close_btn)
        lay.addLayout(hdr)

        self._img_lbl = QLabel()
        self._img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_lbl.setStyleSheet("background: transparent;")
        lay.addWidget(self._img_lbl)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

        self.hide()

    def show_frame(self, img_bytes: bytes) -> None:
        px = QPixmap()
        px.loadFromData(img_bytes)
        if not px.isNull():
            max_w = self._W - 12
            scaled = px.scaled(
                max_w, 160,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._img_lbl.setPixmap(scaled)
            self._img_lbl.setFixedSize(scaled.width(), scaled.height())
            self.adjustSize()
        self.show()
        self.raise_()
        self._timer.start(6_000)   # auto-dismiss after 6 s


class SetupOverlay(QWidget):
    done = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            SetupOverlay {{
                background: {C.OVERLAY};
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)

        detected = {"darwin": "mac", "windows": "windows"}.get(
            _OS.lower(), "linux"
        )
        self._sel_os = detected

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 22, 30, 22)
        layout.setSpacing(8)

        def _lbl(txt, font_size=9, bold=False, color=C.PRI,
                 align=Qt.AlignmentFlag.AlignCenter):
            w = QLabel(txt)
            w.setAlignment(align)
            w.setFont(_font(font_size,
                            QFont.Weight.Bold if bold else QFont.Weight.Normal))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            return w

        layout.addWidget(_lbl("INITIALISATION REQUIRED", 13, True))
        layout.addWidget(_lbl("Configure J.A.R.V.I.S. before first boot.", 9, color=C.PRI_DIM))
        layout.addSpacing(6)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER};"); layout.addWidget(sep)
        layout.addSpacing(4)

        layout.addWidget(_lbl("GEMINI API KEY", 8, color=C.TEXT_DIM,
                               align=Qt.AlignmentFlag.AlignLeft))
        self._key_input = QLineEdit()
        self._key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_input.setPlaceholderText("AIza…")
        self._key_input.setFont(_font(10))
        self._key_input.setFixedHeight(32)
        self._key_input.setStyleSheet(f"""
            QLineEdit {{
                background: {C.INPUT}; color: {C.TEXT};
                border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 8px;
            }}
            QLineEdit:focus {{ border: 1px solid {C.PRI}; }}
        """)
        layout.addWidget(self._key_input)
        layout.addSpacing(12)

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"color: {C.BORDER};"); layout.addWidget(sep2)
        layout.addSpacing(4)

        layout.addWidget(_lbl("OPERATING SYSTEM", 8, color=C.TEXT_DIM,
                               align=Qt.AlignmentFlag.AlignLeft))
        det_name = {"windows": "Windows", "mac": "macOS", "linux": "Linux"}[detected]
        layout.addWidget(_lbl(f"Auto-detected: {det_name}", 8, color=C.ACC2,
                               align=Qt.AlignmentFlag.AlignLeft))

        os_row = QHBoxLayout(); os_row.setSpacing(6)
        self._os_btns: dict[str, QPushButton] = {}
        for key, label in [("windows","Windows"),("mac","  macOS"),("linux","🐧  Linux")]:
            btn = QPushButton(label)
            btn.setFont(_font(9, QFont.Weight.Bold))
            btn.setFixedHeight(32)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, k=key: self._sel(k))
            os_row.addWidget(btn)
            self._os_btns[key] = btn
        layout.addLayout(os_row)
        self._sel(detected)
        layout.addSpacing(12)

        init_btn = QPushButton("INITIALISE SYSTEMS")
        init_btn.setFont(_font(10, QFont.Weight.Bold))
        init_btn.setFixedHeight(36)
        init_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        init_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 3px;
            }}
            QPushButton:hover {{
                background: {C.PRI_GHO}; border: 1px solid {C.PRI};
            }}
        """)
        init_btn.clicked.connect(self._submit)
        layout.addWidget(init_btn)

    def _sel(self, key: str):
        self._sel_os = key
        for k, btn in self._os_btns.items():
            if k == key:
                # The choice is filled in ink, the others stay outlined.
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {C.WHITE}; color: {C.BG};
                        border: 1px solid {C.WHITE}; border-radius: 3px;
                    }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {C.INPUT}; color: {C.TEXT_DIM};
                        border: 1px solid {C.BORDER}; border-radius: 3px;
                    }}
                    QPushButton:hover {{ color: {C.TEXT}; border: 1px solid {C.BORDER_B}; }}
                """)

    def _submit(self):
        key = self._key_input.text().strip()
        if not key:
            self._key_input.setStyleSheet(
                self._key_input.styleSheet() +
                f" QLineEdit {{ border: 1px solid {C.RED}; }}"
            )
            return
        self.done.emit(key, self._sel_os)


class HueWheel(QWidget):
    """
    Circular colour picker. The user drags the handle (small white circle)
    around the wheel to choose from ALL hues. The filled circle in the centre
    is a live preview of the selected colour.
    """

    hue_picked    = pyqtSignal(str)   # while dragging (live)
    hue_committed = pyqtSignal(str)   # when the handle is released

    _RING = 16   # ring thickness (px)

    def __init__(self, initial_hex: str = DEFAULT_UI_COLOR, parent=None):
        super().__init__(parent)
        self.setFixedSize(148, 148)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hue  = 0.53
        self._drag = False
        self.set_color(initial_hex)

    # ── API ──────────────────────────────────────────────────────────────────
    def color(self) -> str:
        return QColor.fromHsvF(self._hue, 1.0, 1.0).name()

    def set_color(self, hex_str: str):
        c = QColor((hex_str or "").strip())
        if c.isValid() and c.hsvHueF() >= 0:
            self._hue = c.hsvHueF()
            self.update()

    # ── geometry helpers ─────────────────────────────────────────────────────
    def _ring_rect(self) -> QRectF:
        m = self._RING / 2 + 3
        return QRectF(self.rect()).adjusted(m, m, -m, -m)

    def _hue_from_pos(self, pos: QPointF) -> float:
        c  = QRectF(self.rect()).center()
        dx = pos.x() - c.x()
        dy = c.y() - pos.y()          # screen y goes down — flip to math axis
        ang = math.atan2(dy, dx)      # [-π, π], counter-clockwise
        return (ang / (2 * math.pi)) % 1.0

    # ── drawing ──────────────────────────────────────────────────────────────
    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect   = self._ring_rect()
        center = rect.center()

        # Drawn in the tones the accent will really take: apply_ui_accent()
        # moves the hue and keeps the antique gold's depth, so a vivid
        # rainbow here would promise colours the window never shows.
        base = QColor(DEFAULT_UI_COLOR)
        s, v = base.hsvSaturationF(), base.valueF()
        grad = QConicalGradient(center, 0)
        for i in range(0, 361, 20):
            grad.setColorAt(i / 360.0, QColor.fromHsvF((i % 360) / 360.0, s, v))
        p.setPen(QPen(QBrush(grad), self._RING))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(rect)

        # centre preview circle
        preview = QColor.fromHsvF(self._hue, s, v)
        inner   = rect.adjusted(30, 30, -30, -30)
        p.setPen(QPen(qcol(C.BORDER_B), 1))
        p.setBrush(QBrush(preview))
        p.drawEllipse(inner)

        # draggable handle
        r   = rect.width() / 2
        ang = self._hue * 2 * math.pi
        hx  = center.x() + r * math.cos(ang)
        hy  = center.y() - r * math.sin(ang)
        p.setPen(QPen(qcol(C.WHITE), 1.5))
        p.setBrush(QBrush(qcol(C.PANEL)))
        p.drawEllipse(QPointF(hx, hy), 7.5, 7.5)
        p.end()

    # ── fare ─────────────────────────────────────────────────────────────────
    def mousePressEvent(self, e):
        self._drag = True
        self._hue  = self._hue_from_pos(e.position())
        self.update()
        self.hue_picked.emit(self.color())

    def mouseMoveEvent(self, e):
        if self._drag:
            self._hue = self._hue_from_pos(e.position())
            self.update()
            self.hue_picked.emit(self.color())

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = False
            self.hue_committed.emit(self.color())


class CustomizeOverlay(QWidget):
    """Floating overlay — change assistant name, user name, UI colour and voice."""

    # assistant_name, user_name, ui_color, voice, persona, reduce_motion
    saved = pyqtSignal(str, str, str, str, str, bool)
    _OW, _OH = 420, 676

    def __init__(self, assistant_name="JARVIS", user_name="",
                 ui_color=DEFAULT_UI_COLOR, voice="", persona_key="standard",
                 reduce_motion=False, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            CustomizeOverlay {{
                background: {C.OVERLAY};
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(8)

        def _lbl(txt, fs=9, bold=False, color=C.PRI, align=Qt.AlignmentFlag.AlignCenter):
            w = QLabel(txt); w.setAlignment(align)
            w.setFont(_font(fs,
                            QFont.Weight.Bold if bold else QFont.Weight.Normal))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            return w

        _fs = (f"QLineEdit {{ background: {C.INPUT}; color: {C.TEXT}; "
               f"border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 8px; }}"
               f"QLineEdit:focus {{ border: 1px solid {C.PRI}; }}")

        lay.addWidget(_lbl("CUSTOMISE ASSISTANT", 12, True))
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep)

        lay.addWidget(_lbl("ASSISTANT NAME", 8, color=C.TEXT_DIM,
                            align=Qt.AlignmentFlag.AlignLeft))
        self._name_input = QLineEdit(assistant_name)
        self._name_input.setFont(_font(10))
        self._name_input.setFixedHeight(32)
        self._name_input.setStyleSheet(_fs)
        lay.addWidget(self._name_input)

        lay.addSpacing(4)
        lay.addWidget(_lbl("YOUR NAME  (leave blank for default sir / efendim)", 8,
                            color=C.TEXT_DIM, align=Qt.AlignmentFlag.AlignLeft))
        self._user_input = QLineEdit(user_name)
        self._user_input.setPlaceholderText("e.g.  Tony   (leave blank for auto)")
        self._user_input.setFont(_font(10))
        self._user_input.setFixedHeight(32)
        self._user_input.setStyleSheet(_fs)
        lay.addWidget(self._user_input)

        # ── Assistant voice — Gemini prebuilt voices ─────────────────────────
        # Names are language-neutral proper nouns, so the row reads the same in
        # every locale. Selecting one and applying rebuilds the Live session.
        from memory.config_manager import AVAILABLE_VOICES, DEFAULT_VOICE
        lay.addSpacing(4)
        lay.addWidget(_lbl("ASSISTANT VOICE", 8, color=C.TEXT_DIM,
                            align=Qt.AlignmentFlag.AlignLeft))
        self._sel_voice   = (voice or DEFAULT_VOICE)
        if self._sel_voice not in AVAILABLE_VOICES:
            self._sel_voice = DEFAULT_VOICE
        self._voice_btns: dict[str, QPushButton] = {}
        voice_row = QHBoxLayout(); voice_row.setSpacing(4)
        for _v in AVAILABLE_VOICES:
            b = QPushButton(_v)
            b.setCheckable(True)
            b.setFixedHeight(28)
            b.setFont(_font(8, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, name=_v: self._on_voice_pick(name))
            self._voice_btns[_v] = b
            voice_row.addWidget(b)
        lay.addLayout(voice_row)
        self._refresh_voice_btns()

        # ── Response persona (#15) — applied without cutting the conversation
        from core import persona as _persona
        lay.addSpacing(4)
        lay.addWidget(_lbl("STYLE DES RÉPONSES", 8, color=C.TEXT_DIM,
                            align=Qt.AlignmentFlag.AlignLeft))
        self._sel_persona = persona_key if persona_key in _persona.PERSONAS else "standard"
        self._persona_btns: dict[str, QPushButton] = {}
        persona_row = QHBoxLayout(); persona_row.setSpacing(4)
        for key, (lbl, rule) in _persona.PERSONAS.items():
            # Short names on the pills, the full one and the rule in the tip.
            b = QPushButton(lbl.split(" ")[0])
            b.setCheckable(True)
            b.setFixedHeight(28)
            b.setFont(_font(8, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(f"{lbl} — {rule}" if rule else f"{lbl} — le style habituel")
            b.clicked.connect(lambda _=False, k=key: self._on_persona_pick(k))
            self._persona_btns[key] = b
            persona_row.addWidget(b)
        lay.addLayout(persona_row)
        self._refresh_persona_btns()

        # ── UI colour — colour wheel ─────────────────────────────────────────
        lay.addSpacing(4)
        clr_hdr = QHBoxLayout()
        clr_hdr.addWidget(_lbl("UI COLOUR  —  drag the handle", 8,
                               color=C.TEXT_DIM, align=Qt.AlignmentFlag.AlignLeft))
        clr_hdr.addStretch()
        df_btn = QPushButton("DEFAULT")
        df_btn.setFixedSize(64, 20)
        df_btn.setFont(_font(7, QFont.Weight.Bold))
        df_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        df_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px;
            }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        df_btn.clicked.connect(lambda: self._set_color(DEFAULT_UI_COLOR))
        clr_hdr.addWidget(df_btn)
        lay.addLayout(clr_hdr)

        self._initial_color = (ui_color or DEFAULT_UI_COLOR).strip().lower()
        self._sel_color     = self._initial_color
        self.on_preview     = None   # callable(hex) — live preview; MainWindow wires it

        self._wheel = HueWheel(self._sel_color)
        wheel_row = QHBoxLayout()
        wheel_row.addStretch(); wheel_row.addWidget(self._wheel); wheel_row.addStretch()
        lay.addLayout(wheel_row)
        self._wheel.hue_picked.connect(self._on_wheel_pick)
        self._wheel.hue_committed.connect(self._on_wheel_commit)

        self._hex_input = QLineEdit(self._sel_color)
        self._hex_input.setPlaceholderText(f"{DEFAULT_UI_COLOR}   (custom hex colour)")
        self._hex_input.setFont(_font(10))
        self._hex_input.setFixedHeight(28)
        self._hex_input.setStyleSheet(_fs)
        self._hex_input.textEdited.connect(self._on_hex_edited)
        lay.addWidget(self._hex_input)

        # ── Reduce motion (#10): pages change at once, no cascade ───────────
        lay.addSpacing(4)
        self._reduce_motion = bool(reduce_motion)
        self._motion_btn = QPushButton()
        self._motion_btn.setFixedHeight(28)
        self._motion_btn.setFont(_font(8, QFont.Weight.Bold))
        self._motion_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._motion_btn.setToolTip("Les pages changent d'un coup, sans glissement "
                                    "ni fondu, et les cartes s'affichent ensemble.")
        self._motion_btn.clicked.connect(self._toggle_motion)
        lay.addWidget(self._motion_btn)
        self._refresh_motion_btn()

        lay.addSpacing(6)
        btn_row = QHBoxLayout(); btn_row.setSpacing(8)

        save_btn = QPushButton("APPLY CHANGES")
        save_btn.setFixedHeight(34)
        save_btn.setFont(_font(9, QFont.Weight.Bold))
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 3px;
            }}
            QPushButton:hover {{ background: {C.PRI_GHO}; border: 1px solid {C.PRI}; }}
        """)
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(save_btn)

        cancel_btn = QPushButton("CANCEL")
        cancel_btn.setFixedHeight(34)
        cancel_btn.setFont(_font(9))
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px;
            }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        cancel_btn.clicked.connect(self._cancel)
        btn_row.addWidget(cancel_btn)
        lay.addLayout(btn_row)

    # ── voice selection ──────────────────────────────────────────────────────
    def _on_voice_pick(self, name: str):
        self._sel_voice = name
        self._refresh_voice_btns()

    @staticmethod
    def _pill_style(on: bool) -> str:
        if on:
            return f"""
                QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI};
                    border: 1px solid {C.PRI}; border-radius: 3px; }}
            """
        return f"""
            QPushButton {{ background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px; }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """

    def _refresh_voice_btns(self):
        """Highlight the selected voice pill; dim the rest."""
        for name, b in self._voice_btns.items():
            on = (name == self._sel_voice)
            b.setChecked(on)
            b.setStyleSheet(self._pill_style(on))

    def _on_persona_pick(self, key: str):
        self._sel_persona = key
        self._refresh_persona_btns()

    def _refresh_persona_btns(self):
        for key, b in self._persona_btns.items():
            b.setChecked(key == self._sel_persona)
            b.setStyleSheet(self._pill_style(key == self._sel_persona))

    def _toggle_motion(self):
        self._reduce_motion = not self._reduce_motion
        self._refresh_motion_btn()

    def _refresh_motion_btn(self):
        on = self._reduce_motion
        self._motion_btn.setText("RÉDUIRE LES ANIMATIONS : " + ("OUI" if on else "NON"))
        self._motion_btn.setStyleSheet(self._pill_style(on))

    # ── colour flow ──────────────────────────────────────────────────────────
    def _set_color(self, hx: str, update_wheel: bool = True, preview: bool = True):
        """Updates the selected colour; hex box + wheel stay in sync, theme is live-previewed."""
        self._sel_color = hx.strip().lower()
        self._hex_input.blockSignals(True)
        self._hex_input.setText(self._sel_color)
        self._hex_input.blockSignals(False)
        if update_wheel:
            self._wheel.set_color(self._sel_color)
        if preview and self.on_preview:
            self.on_preview(self._sel_color)

    def _on_wheel_pick(self, hx: str):
        # While dragging: update the hex box, don't apply the theme yet
        self._sel_color = hx
        self._hex_input.blockSignals(True)
        self._hex_input.setText(hx)
        self._hex_input.blockSignals(False)

    def _on_wheel_commit(self, hx: str):
        # Handle released → live-preview the whole interface
        self._set_color(hx, update_wheel=False)

    def _on_hex_edited(self, text: str):
        t = text.strip().lower()
        if t.startswith("#") and len(t) == 7:
            try:
                int(t[1:], 16)
            except ValueError:
                return
            self._set_color(t, update_wheel=True, preview=True)

    def _cancel(self):
        # If a preview was applied, revert to the colour from launch
        if self.on_preview and self._sel_color != self._initial_color:
            self.on_preview(self._initial_color)
        self.hide()

    def _save(self):
        name = self._name_input.text().strip() or "JARVIS"
        user = self._user_input.text().strip()
        self.saved.emit(name, user, self._sel_color or DEFAULT_UI_COLOR, self._sel_voice,
                        self._sel_persona, self._reduce_motion)
        self.hide()


class PluginManagerOverlay(QWidget):
    """Floating overlay — lists discovered plugins with per-plugin ON/OFF toggles."""

    _OW = 420

    def __init__(self, plugins: list[dict], parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            PluginManagerOverlay {{
                background: {C.OVERLAY};
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)
        self.setFixedWidth(self._OW)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(6)

        hdr = QLabel("PLUGIN MANAGER")
        hdr.setFont(_font(12, QFont.Weight.Bold))
        hdr.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        lay.addWidget(hdr)
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep)

        if not plugins:
            empty = QLabel("No plugins found in /plugins.")
            empty.setFont(_font(8))
            empty.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
            lay.addWidget(empty)

        for p in plugins:
            lay.addLayout(self._build_row(p))

        lay.addSpacing(4)
        close_btn = QPushButton("CLOSE")
        close_btn.setFixedHeight(30)
        close_btn.setFont(_font(9))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px;
            }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        close_btn.clicked.connect(self.hide)
        lay.addWidget(close_btn)
        self.adjustSize()

    def _build_row(self, p: dict) -> QHBoxLayout:
        row = QHBoxLayout(); row.setSpacing(6)

        label_text = p["name"] if p["valid"] else f"{p['name']}  (⚠ {p['file']})"
        lbl = QLabel(label_text)
        lbl.setFont(_font(8))
        lbl.setStyleSheet(f"color: {C.TEXT if p['valid'] else C.TEXT_DIM}; background: transparent;")
        lbl.setToolTip(p["description"] if p["valid"] else p["error"])
        lbl.setWordWrap(False)
        row.addWidget(lbl, stretch=1)

        btn = QPushButton()
        btn.setFixedSize(72, 24)
        btn.setFont(_font(7, QFont.Weight.Bold))
        if not p["valid"]:
            btn.setText("BROKEN")
            btn.setEnabled(False)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent; color: {C.TEXT_DIM};
                    border: 1px solid {C.BORDER}; border-radius: 3px;
                }}
            """)
        else:
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._style_toggle(btn, p["enabled"])
            btn.clicked.connect(lambda _, name=p["name"], b=btn: self._toggle(name, b))
        row.addWidget(btn)
        return row

    def _style_toggle(self, btn: QPushButton, enabled: bool):
        if enabled:
            btn.setText("ON")
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: {C.OK_BG}; color: {C.GREEN};
                    border: 1px solid {C.GREEN_D}; border-radius: 3px;
                }}
                QPushButton:hover {{ background: {C.OK_BG_H}; }}
            """)
        else:
            btn.setText("OFF")
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent; color: {C.TEXT_DIM};
                    border: 1px solid {C.BORDER}; border-radius: 3px;
                }}
                QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
            """)

    def _toggle(self, name: str, btn: QPushButton):
        from memory.config_manager import get_plugin_enabled, save_plugin_enabled
        new_val = not get_plugin_enabled(name)
        save_plugin_enabled(name, new_val)
        self._style_toggle(btn, new_val)


class _HudOverlay(QWidget):
    """Base for the floating panels placed by hand over the HUD.

    They are children of the central widget but sit in no layout, so Qt never
    invalidates the region they occupy when they hide or shrink: the HUD keeps
    painting around them and their last frame stays on screen as a ghost. Any
    overlay positioned with _centre_overlay needs this."""

    def hideEvent(self, e):
        p = self.parentWidget()
        if p is not None:
            # Repaint exactly what we were covering, before we stop covering it.
            p.update(self.geometry())
        super().hideEvent(e)

    def closeEvent(self, e):
        p = self.parentWidget()
        if p is not None:
            p.update(self.geometry())
        super().closeEvent(e)


class ConfirmBanner(_HudOverlay):
    """The gate in front of an action that cannot be taken back.

    The old confirmation was a tool parameter the model filled in itself, which
    means it confirmed its own shutdown requests. This is the interface asking,
    and the answer travels from a human finger to core/confirm.py without the
    model in the loop. Nothing blocks while it is up: the assistant keeps
    talking, so this costs no latency — unlike the old gate, which spent two
    tool round trips on every power command."""

    answered = pyqtSignal(bool)
    _OW = 430

    def __init__(self, title: str, detail: str, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            ConfirmBanner {{
                background: {C.WARN_BG};
                border: 1px solid {C.ACC};
                border-radius: 6px;
            }}
        """)
        self.setFixedWidth(self._OW)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(8)

        hdr = QLabel("CONFIRM")
        hdr.setFont(_font(11, QFont.Weight.Bold))
        hdr.setStyleSheet(f"color: {C.ACC}; background: transparent;")
        lay.addWidget(hdr)

        ttl = QLabel(title)
        ttl.setWordWrap(True)
        ttl.setFont(_font(10, QFont.Weight.Bold))
        ttl.setStyleSheet(f"color: {C.TEXT}; background: transparent;")
        lay.addWidget(ttl)

        if detail:
            dtl = QLabel(detail)
            dtl.setWordWrap(True)
            dtl.setFont(_font(8))
            dtl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
            lay.addWidget(dtl)

        row = QHBoxLayout(); row.setSpacing(8)

        yes = QPushButton("CONFIRM")
        yes.setFixedHeight(32)
        yes.setFont(_font(9, QFont.Weight.Bold))
        yes.setCursor(Qt.CursorShape.PointingHandCursor)
        yes.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.ACC};
                border: 1px solid {C.ACC}; border-radius: 3px; }}
            QPushButton:hover {{ background: {C.WARN_BG}; }}
        """)
        yes.clicked.connect(lambda: self.answered.emit(True))
        row.addWidget(yes)

        no = QPushButton("CANCEL")
        no.setFixedHeight(32)
        no.setFont(_font(9))
        no.setCursor(Qt.CursorShape.PointingHandCursor)
        no.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px; }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        no.clicked.connect(lambda: self.answered.emit(False))
        row.addWidget(no)
        lay.addLayout(row)

        # Default focus on CANCEL: if someone hits Enter without reading, the
        # safe answer wins.
        no.setDefault(True)
        no.setFocus()


class MyDataOverlay(_HudOverlay):
    """MES DONNÉES (AMELIORATIONS #24): the right of access and the right to
    erasure. Export everything Jarvis keeps about the user in one readable
    archive, or erase it all — in two steps, the second asking for the word
    EFFACER typed by hand. Says where else Jarvis writes, and honestly what
    erasing here cannot reach. memory/my_data.py does the work, off the UI
    thread."""

    erased = pyqtSignal(dict)            # erase_all() finished: the window refreshes
    _done = pyqtSignal(str, object)      # (what, its result or the exception) from a worker
    _OW = 560
    _WORD = "EFFACER"

    def __init__(self, parent=None):
        super().__init__(parent)
        from memory import my_data
        self._api = my_data
        self._folder: Path | None = None
        self.setObjectName("MyData")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#MyData {{ background: {C.OVERLAY}; "
                           f"border: 1px solid {C.BORDER_B}; border-radius: 8px; }}")
        self.setFixedWidth(self._OW)
        self._done.connect(self._on_done)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; }}
            QScrollBar::handle:vertical {{ background: {C.BORDER_B}; border-radius: 3px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        """)
        body = QWidget()
        body.setObjectName("MyDataBody")
        body.setStyleSheet("QWidget#MyDataBody { background: transparent; }")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(24, 18, 24, 20)
        lay.setSpacing(8)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.addWidget(scroll)
        scroll.setWidget(body)
        self._scroll = scroll

        head = QHBoxLayout()
        title = _caps(12, C.PRI, spacing=2.4)
        title.setText("MES DONNÉES")
        head.addWidget(title)
        head.addStretch()
        close = QPushButton("✕")
        close.setFixedSize(28, 28)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setStyleSheet(f"QPushButton {{ color: {C.TEXT_DIM}; background: transparent; "
                            f"border: none; font-size: 14px; }}"
                            f"QPushButton:hover {{ color: {C.PRI}; }}")
        close.clicked.connect(self.hide)
        head.addWidget(close)
        lay.addLayout(head)
        self._counts = _text_label(9, C.TEXT_MED, "Lecture de la mémoire…")
        lay.addWidget(self._counts)

        def text(s: str, colour: str = C.TEXT_MED) -> QLabel:
            lbl = _text_label(9, colour, s)
            lbl.setWordWrap(True)
            lay.addWidget(lbl)
            return lbl

        # ── Export ──
        lay.addSpacing(10)
        lay.addWidget(_section_label("EXPORTER"))
        text("Une archive .zip dans Documents/JARVIS : un LISEZ-MOI.html qui se lit dans "
             "n'importe quel navigateur (les faits, chaque conversation avec ses phrases, "
             "les liens) et les fichiers bruts. Sans clé d'API ni mot de passe.")
        row = QHBoxLayout()
        self._export_btn = self._button("EXPORTER MES DONNÉES", self._export, C.PRI)
        row.addWidget(self._export_btn)
        self._open_btn = self._button("OUVRIR LE DOSSIER", self._open_folder)
        self._open_btn.hide()
        row.addWidget(self._open_btn)
        row.addStretch()
        lay.addLayout(row)
        self._export_info = text("", C.GREEN)
        self._export_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._export_info.hide()

        # ── Elsewhere ──
        lay.addSpacing(10)
        lay.addWidget(_section_label("AILLEURS SUR CET ORDINATEUR"))
        text("Jarvis écrit aussi ces fichiers pour vous. Ni exportés ni effacés d'ici : ce "
             "sont vos documents.", C.TEXT_DIM)
        for label, where in my_data.elsewhere():
            lbl = text(f"<span style='color:{C.TEXT}'>{html.escape(label)}</span><br>"
                       f"<span style='color:{C.TEXT_DIM}'>{html.escape(str(where))}</span>")
            lbl.setTextFormat(Qt.TextFormat.RichText)
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        # ── What cannot be erased from here ──
        lay.addSpacing(10)
        lay.addWidget(_section_label("CE QUI NE S'EFFACE PAS D'ICI"))
        links = "<br>".join(f"<a style='color:{C.PRI}' href='{html.escape(url)}'>"
                            f"{html.escape(label)}</a>" for label, url in my_data.PRIVACY_LINKS)
        lbl = text("Ce qui a déjà été envoyé aux services d'IA — votre voix et vos messages "
                   "à Gemini, les questions et fichiers confiés à Claude, ce qui est passé "
                   "par une passerelle gratuite si vous en avez réglé une — reste soumis à "
                   f"leurs propres règles :<br>{links}")
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setOpenExternalLinks(True)

        # ── Erase everything ──
        lay.addSpacing(10)
        lay.addWidget(_section_label("TOUT EFFACER"))
        text("Les faits, toutes les conversations et leurs phrases, les liens, le compteur "
             "de jetons — et les sauvegardes, sinon ce ne serait pas un effacement. "
             "Jarvis repart de zéro.")
        self._erase_btn = self._button("TOUT EFFACER…", self._arm, C.MUTED_C)
        lay.addWidget(self._erase_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        self._step2 = QFrame()
        self._step2.setObjectName("EraseStep")
        self._step2.setStyleSheet(f"QFrame#EraseStep {{ background: {C.BAD_BG}; "
                                  f"border: 1px solid {C.RED}; border-radius: 6px; }}")
        s2 = QVBoxLayout(self._step2)
        s2.setContentsMargins(14, 12, 14, 12)
        s2.setSpacing(8)
        warn = _text_label(9, C.TEXT, "Ce n'est pas réversible. Voulez-vous d'abord une copie ?")
        warn.setWordWrap(True)
        s2.addWidget(warn)
        s2.addWidget(self._button("EXPORTER D'ABORD", self._export, C.PRI),
                     alignment=Qt.AlignmentFlag.AlignLeft)
        s2.addWidget(_text_label(8, C.TEXT_MED, f"Pour confirmer, tapez {self._WORD} :"))
        self._word = QLineEdit()
        self._word.setFixedHeight(32)
        self._word.setFont(_font(10))
        self._word.setStyleSheet(f"QLineEdit {{ background: {C.INPUT}; color: {C.TEXT}; "
                                 f"border: 1px solid {C.BORDER}; border-radius: 4px; "
                                 f"padding: 0 8px; }} QLineEdit:focus {{ border-color: {C.RED}; }}")
        self._word.textChanged.connect(self._check_word)
        s2.addWidget(self._word)
        row = QHBoxLayout()
        self._go_btn = self._button("EFFACER DÉFINITIVEMENT", self._erase, C.RED)
        self._go_btn.setEnabled(False)
        row.addWidget(self._go_btn)
        row.addWidget(self._button("ANNULER", self._disarm))
        row.addStretch()
        s2.addLayout(row)
        self._step2.hide()
        lay.addWidget(self._step2)
        self._erase_info = text("", C.GREEN)
        self._erase_info.hide()
        lay.addStretch()
        self._count()

    @staticmethod
    def _button(label: str, slot, colour: str = "") -> QPushButton:
        b = QPushButton(label)
        b.setFixedHeight(32)
        b.setFont(_font(8, QFont.Weight.Bold))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(_ghost_style(colour).replace("text-align: left", "text-align: center")
                        + f"QPushButton:disabled {{ color: {C.TEXT_DIM}; "
                          f"border-color: {C.BORDER}; background: transparent; }}")
        b.clicked.connect(slot)
        return b

    def event(self, e):
        # The window's Échap interrupts Jarvis: while the focus is in this
        # panel, Échap is the panel's (it climbs here from the field or a button).
        if e.type() == QEvent.Type.ShortcutOverride and e.key() == Qt.Key.Key_Escape:
            e.accept()
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            if self._step2.isVisible():
                self._disarm()               # first Échap: back out of the erase
            else:
                self.hide()
            return
        super().keyPressEvent(e)

    def _worker(self, what: str, fn) -> None:
        def run():
            try:
                result = fn()
            except Exception as e:                    # noqa: BLE001 — shown in the panel
                result = e
            self._done.emit(what, result)
        threading.Thread(target=run, daemon=True, name=f"my-data-{what}").start()

    def _count(self) -> None:
        self._worker("count", self._api.summary)      # reads every conversation file

    def _export(self) -> None:
        self._export_btn.setEnabled(False)
        self._export_info.setText("Export en cours…")
        self._export_info.show()
        self._worker("export", self._api.export)

    def _open_folder(self) -> None:
        if self._folder is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._folder)))

    def _arm(self) -> None:
        self._erase_btn.hide()
        self._erase_info.hide()
        self._step2.show()
        self._word.clear()
        self._word.setFocus()
        QTimer.singleShot(0, lambda: self._scroll.ensureWidgetVisible(self._step2))

    def _disarm(self) -> None:
        self._step2.hide()
        self._word.clear()
        self._erase_btn.show()

    def _check_word(self, text: str) -> None:
        self._go_btn.setEnabled(text.strip() == self._WORD)

    def _erase(self) -> None:
        if self._word.text().strip() != self._WORD:
            return
        self._go_btn.setEnabled(False)
        self._worker("erase", self._api.erase_all)

    def _on_done(self, what: str, result) -> None:
        failed = isinstance(result, Exception)
        if what == "count" and not failed:
            n = result
            self._counts.setText(f"{n['facts']} fait(s)  ·  {n['conversations']} conversation(s)"
                                 f"  ·  {n['turns']} phrase(s)  ·  {n['links']} lien(s)")
        elif what == "export":
            self._export_btn.setEnabled(True)
            if failed:
                self._export_info.setText(f"L'export a échoué : {result}")
                self._export_info.setStyleSheet(f"color: {C.RED}; background: transparent;")
            else:
                self._folder = Path(result).parent
                self._export_info.setText(f"Archive écrite : {result}")
                self._export_info.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
                self._open_btn.show()
        elif what == "erase":
            self._disarm()
            if failed:
                self._erase_info.setText(f"L'effacement a échoué : {result}")
                self._erase_info.setStyleSheet(f"color: {C.RED}; background: transparent;")
            else:
                self._erase_info.setText(
                    f"Effacé : {result['facts']} fait(s), {result['conversations']} "
                    f"conversation(s), {len(result['removed'])} fichier(s) et dossier(s), "
                    f"sauvegardes comprises.")
                self._erase_info.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
                self.erased.emit(result)
            self._erase_info.show()
            self._count()


class CompactBanner(_HudOverlay):
    """The /compact question, every `usage.compact_every()` tokens.

    Nothing waits on it: the conversation goes on while it is up, and « plus
    tard » only means the next question comes another 400 000 tokens on."""

    answered = pyqtSignal(bool)        # True: compact now
    _OW = 440

    def __init__(self, since: int, every: int, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            CompactBanner {{
                background: {C.OVERLAY};
                border: 1px solid {C.PRI};
                border-radius: 6px;
            }}
        """)
        self.setFixedWidth(self._OW)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(8)

        def _label(text: str, size: int, color: str, bold: bool = False) -> QLabel:
            w = QLabel(text)
            w.setWordWrap(True)
            w.setFont(_font(size, QFont.Weight.Bold if bold else QFont.Weight.Normal))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            lay.addWidget(w)
            return w

        _label("/COMPACT", 11, C.PRI, bold=True)
        self._title = _label("", 10, C.TEXT, bold=True)
        self.set_count(since)
        _label(f"Compacter résume la conversation et la reprend dans une session neuve : "
               f"chaque échange coûte alors bien moins de tokens. Rien d'autre n'est perdu — "
               f"mémoire, projets et tâches en cours restent. La question revient tous les "
               f"{every // 1000}k tokens ; tape /compact dans le chat quand tu veux.",
               8, C.TEXT_MED)

        row = QHBoxLayout(); row.setSpacing(8)
        yes = QPushButton("COMPACTER")
        yes.setFixedHeight(32)
        yes.setFont(_font(9, QFont.Weight.Bold))
        yes.setCursor(Qt.CursorShape.PointingHandCursor)
        yes.setStyleSheet(f"""
            QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI};
                border: 1px solid {C.PRI}; border-radius: 3px; }}
            QPushButton:hover {{ background: {C.PRI}; color: {C.BG}; }}
        """)
        yes.clicked.connect(lambda: self.answered.emit(True))
        row.addWidget(yes)
        later = QPushButton("PLUS TARD")
        later.setFixedHeight(32)
        later.setFont(_font(9))
        later.setCursor(Qt.CursorShape.PointingHandCursor)
        later.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px; }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        later.clicked.connect(lambda: self.answered.emit(False))
        row.addWidget(later)
        lay.addLayout(row)
        # Placed by hand, in no layout: adjustSize() alone reads the wrapped
        # labels' one-line height and clips the text. Ask for the height the
        # layout needs at this width instead.
        self.setMinimumHeight(lay.totalHeightForWidth(self._OW))

    def set_count(self, since: int) -> None:
        """A banner still up when the next threshold passes shows the new total."""
        self._title.setText(f"{since / 1000:.0f}k tokens consommés depuis le dernier /compact.")


class AudioDeviceOverlay(_HudOverlay):
    """Choose which microphone JARVIS listens to and which speakers it uses.

    Both audio streams used to open with no `device=` at all, so they always
    took the OS default — which on Windows moves by itself the moment a headset
    is plugged in. 'JARVIS can't hear me' is usually 'JARVIS is listening to the
    webcam'."""

    picked = pyqtSignal()      # emitted after Apply, when something changed
    _OW = 460

    def __init__(self, parent=None):
        super().__init__(parent)
        from core.audio_devices import list_devices, DEFAULT_LABEL
        from memory.config_manager import get_input_device, get_output_device

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            AudioDeviceOverlay {{
                background: {C.OVERLAY};
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)
        self.setFixedWidth(self._OW)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(6)

        hdr = QLabel("AUDIO DEVICES")
        hdr.setFont(_font(12, QFont.Weight.Bold))
        hdr.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        lay.addWidget(hdr)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep)

        _combo_css = (
            f"QComboBox {{ background: {C.INPUT}; color: {C.TEXT}; "
            f"border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 8px; }}"
            f"QComboBox:hover {{ border-color: {C.BORDER_B}; }}"
            f"QComboBox QAbstractItemView {{ background: {C.INPUT}; color: {C.TEXT}; "
            f"selection-background-color: {C.PRI_GHO}; border: 1px solid {C.BORDER}; }}"
        )

        def _row(label: str, kind: str, current: str) -> QComboBox:
            cap = QLabel(label)
            cap.setFont(_font(8))
            cap.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
            lay.addWidget(cap)

            box = QComboBox()
            box.setFont(_font(9))
            box.setFixedHeight(30)
            box.setStyleSheet(_combo_css)
            # The list is served from a cache warmed on a background thread at
            # startup, so opening this panel never blocks the Qt thread on the
            # host audio API.
            box.addItem(DEFAULT_LABEL, "")
            for name in list_devices(kind):
                box.addItem(name, name)
            idx = box.findData(current) if current else 0
            box.setCurrentIndex(idx if idx >= 0 else 0)
            if current and idx < 0:
                # Saved device is not plugged in right now. Show it rather than
                # silently resetting the user's choice to default.
                box.addItem(f"{current}  (not connected)", current)
                box.setCurrentIndex(box.count() - 1)
            lay.addWidget(box)
            return box

        self._in_box  = _row("MICROPHONE — what JARVIS hears you with",
                             "input", get_input_device())
        lay.addSpacing(4)
        self._out_box = _row("SPEAKERS — what JARVIS talks through",
                             "output", get_output_device())

        note = QLabel("Applying reconnects the session. Your conversation is kept.")
        note.setWordWrap(True)
        note.setFont(_font(7))
        note.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        lay.addSpacing(6)
        lay.addWidget(note)

        row = QHBoxLayout(); row.setSpacing(8)
        ok = QPushButton("APPLY")
        ok.setFixedHeight(32)
        ok.setFont(_font(9, QFont.Weight.Bold))
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 3px; }}
            QPushButton:hover {{ background: {C.PRI_GHO}; border-color: {C.PRI}; }}
        """)
        ok.clicked.connect(self._apply)
        row.addWidget(ok)

        cancel = QPushButton("CLOSE")
        cancel.setFixedHeight(32)
        cancel.setFont(_font(9))
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px; }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        cancel.clicked.connect(self.hide)
        row.addWidget(cancel)
        lay.addLayout(row)

    def _apply(self):
        from memory.config_manager import (
            get_input_device, get_output_device,
            save_input_device, save_output_device,
        )
        new_in  = self._in_box.currentData()  or ""
        new_out = self._out_box.currentData() or ""
        changed = (new_in != get_input_device()) or (new_out != get_output_device())
        save_input_device(new_in)
        save_output_device(new_out)
        self.hide()
        # Only rebuild the session if something actually moved — a no-op Apply
        # should not cost a reconnect.
        if changed:
            self.picked.emit()


class ClaudeOverlay(_HudOverlay):
    """Claude: who answers the text calls, and how it signs in.

    Claude is reached through Claude Code on this machine (core/claude.py), so
    signing in is Claude Code's own: either the login it already has, or the
    long-lived token `claude setup-token` prints, pasted here. Gemini keeps the
    voice either way — Claude has no realtime audio API."""

    _status_ready = pyqtSignal(dict)
    _test_done = pyqtSignal(bool, str)
    engine_changed = pyqtSignal(str)   # saved engine differs from before → rebuild session
    _OW = 500

    def __init__(self, parent=None):
        super().__init__(parent)
        from memory.config_manager import get_ai_engine, get_claude_token

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            ClaudeOverlay {{
                background: {C.OVERLAY};
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)
        self.setFixedWidth(self._OW)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(6)

        def _label(text, size=8, color=C.TEXT_DIM, bold=False):
            w = QLabel(text)
            w.setWordWrap(True)
            w.setFont(_font(size,
                            QFont.Weight.Bold if bold else QFont.Weight.Normal))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            lay.addWidget(w)
            return w

        _label("CLAUDE", 12, C.PRI, bold=True)
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep)
        _label("Claude does the thinking — answers, documents, skills, videos. "
               "Gemini keeps the voice.", 8, C.TEXT_MED)

        self._status = _label("Checking Claude Code…", 8, C.TEXT_DIM)

        _label("ENGINE FOR TEXT CALLS", 8)
        row = QHBoxLayout(); row.setSpacing(6)
        self._engine = get_ai_engine()
        self._engine_btns: dict[str, QPushButton] = {}
        for key, text in (("claude", "CLAUDE"), ("gemini", "GEMINI ONLY")):
            b = QPushButton(text)
            b.setFixedHeight(28)
            b.setFont(_font(8, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._pick_engine(k))
            row.addWidget(b)
            self._engine_btns[key] = b
        lay.addLayout(row)
        self._paint_engine()

        def _field(text, placeholder, secret=False):
            w = QLineEdit(text)
            if secret:
                w.setEchoMode(QLineEdit.EchoMode.Password)
            w.setPlaceholderText(placeholder)
            w.setFont(_font(9))
            w.setFixedHeight(30)
            w.setStyleSheet(f"""
                QLineEdit {{ background: {C.INPUT}; color: {C.TEXT};
                    border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 8px; }}
                QLineEdit:focus {{ border: 1px solid {C.PRI}; }}
            """)
            lay.addWidget(w)
            return w

        _label("CLAUDE TOKEN  (optional)", 8)
        self._token = _field(get_claude_token(), "sk-ant-oat01-…", secret=True)
        _label("In a terminal run  claude setup-token , sign in with your Claude "
               "subscription and paste the token it prints. Leave it empty to use "
               "the login Claude Code already has on this computer.", 7)

        # The free gateway: the calls ticked here go to it before Claude, which
        # leaves the subscription's usage limit for the long jobs.
        from memory.config_manager import get_gateway_config
        gw = get_gateway_config()
        _label("FREE GATEWAY  (optional — OmniRoute or FreeLLMAPI)", 8)
        self._gw_url = _field(gw["url"], "http://localhost:20128/v1  ·  FreeLLMAPI: :3001/v1")
        self._gw_key = _field(gw["key"], "the gateway's own API key", secret=True)
        row = QHBoxLayout(); row.setSpacing(6)
        self._gw_tiers = set(gw["tiers"])
        self._tier_btns: dict[str, QPushButton] = {}
        for key, text in (("fast", "FAST CALLS FIRST"), ("smart", "SMART CALLS FIRST")):
            b = QPushButton(text)
            b.setFixedHeight(26)
            b.setFont(_font(7, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._toggle_tier(k))
            row.addWidget(b)
            self._tier_btns[key] = b
        lay.addLayout(row)
        self._paint_tiers()
        _label("Pools the free tiers of many providers behind one endpoint. FAST "
               "calls (short decisions, extraction) are the frequent ones: sending "
               "them here first saves the most Claude quota. Empty URL = off.", 7)
        self._usage = _label("", 7, C.TEXT_MED)
        self._show_usage()

        self._result = _label("", 8, C.TEXT_MED)
        self._result.hide()

        def _btn(text, primary=False):
            b = QPushButton(text)
            b.setFixedHeight(30)
            b.setFont(_font(8, QFont.Weight.Bold if primary else QFont.Weight.Normal))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            col, border = (C.PRI, C.PRI_DIM) if primary else (C.TEXT_MED, C.BORDER)
            b.setStyleSheet(f"""
                QPushButton {{ background: transparent; color: {col};
                    border: 1px solid {border}; border-radius: 3px; }}
                QPushButton:hover {{ background: {C.PRI_GHO}; color: {C.PRI};
                    border-color: {C.PRI}; }}
            """)
            return b

        row = QHBoxLayout(); row.setSpacing(6)
        save = _btn("SAVE && TEST", primary=True)   # && — a lone & is a Qt mnemonic
        save.clicked.connect(self._save_and_test)
        row.addWidget(save)
        skills = _btn("SKILLS FOLDER")
        skills.clicked.connect(self._open_skills)
        row.addWidget(skills)
        close = _btn("CLOSE")
        close.clicked.connect(self.hide)
        row.addWidget(close)
        lay.addLayout(row)

        self._status_ready.connect(self._show_status)
        self._test_done.connect(self._show_test)
        self._refresh_status()

    # ── state ──
    def _paint_engine(self):
        for key, b in self._engine_btns.items():
            on = key == self._engine
            b.setStyleSheet(f"""
                QPushButton {{ background: {C.PRI if on else 'transparent'};
                    color: {C.BG if on else C.TEXT_MED};
                    border: 1px solid {C.PRI if on else C.BORDER}; border-radius: 3px; }}
                QPushButton:hover {{ border-color: {C.PRI}; }}
            """)

    def _pick_engine(self, key: str):
        # Saved on the click itself: a pick that waited for SAVE && TEST was
        # lost whenever the panel was closed first, and the session kept Claude.
        self._engine = key
        self._paint_engine()
        self._commit_engine()

    def _paint_tiers(self):
        for key, b in self._tier_btns.items():
            on = key in self._gw_tiers
            b.setStyleSheet(f"""
                QPushButton {{ background: {C.PRI_GHO if on else 'transparent'};
                    color: {C.PRI if on else C.TEXT_DIM};
                    border: 1px solid {C.PRI if on else C.BORDER}; border-radius: 3px; }}
                QPushButton:hover {{ border-color: {C.PRI}; }}
            """)

    def _toggle_tier(self, key: str):
        self._gw_tiers ^= {key}
        self._paint_tiers()

    def _show_usage(self):
        try:
            from core import usage
            self._usage.setText(f"{usage.summary_line()}\n{usage.compact_line()}")
        except Exception:
            self._usage.setText("")

    def _commit_engine(self):
        from memory.config_manager import get_ai_engine, save_ai_engine
        if get_ai_engine() == self._engine:
            return
        save_ai_engine(self._engine)
        self.engine_changed.emit(self._engine)

    def _emit_safely(self, signal, *args):
        # The worker can outlive the panel; a deleted panel has nothing to update.
        try:
            signal.emit(*args)
        except RuntimeError:
            pass

    def _refresh_status(self):
        def work():
            from core import claude
            self._emit_safely(self._status_ready, claude.status())
        threading.Thread(target=work, daemon=True, name="claude-status").start()

    def _show_status(self, st: dict):
        if not st.get("installed"):
            self._status.setText("✕ Claude Code is not installed. Install it from "
                                 "claude.com/claude-code, then reopen this panel. "
                                 "Until then Gemini answers everything.")
            self._status.setStyleSheet(f"color: {C.RED}; background: transparent;")
            return
        sub = st.get("subscription") or st.get("auth") or "?"
        who = f" · {st['email']}" if st.get("email") else ""
        if st.get("token_configured"):
            how = "token"
        elif st.get("logged_in"):
            how = f"login ({sub}{who})"
        else:
            how = "NOT SIGNED IN"
        text = f"Claude Code {st.get('version') or ''} — signed in with: {how}"
        if st.get("cooling"):
            text += f"\nResting: {st['cooling']}"
        ok = st.get("logged_in") or st.get("token_configured")
        self._status.setText(text)
        self._status.setStyleSheet(
            f"color: {C.GREEN if ok and not st.get('cooling') else C.ACC}; background: transparent;")

    def _save_and_test(self):
        from memory.config_manager import save_claude_token, save_gateway_config
        self._commit_engine()
        save_claude_token(self._token.text())
        save_gateway_config(self._gw_url.text(), self._gw_key.text(), self._gw_tiers)
        self._result.setText("Testing…")
        self._result.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        self._result.show()
        self.adjustSize()

        def work():
            from core import claude, gateway
            ok, msg = claude.test()
            msg = f"{'✓' if ok else '✕'} {msg}"
            if gateway.settings()["url"]:
                gw_ok, gw_msg = gateway.test()
                ok = ok and gw_ok
                msg += f"\n{'✓' if gw_ok else '✕'} {gw_msg}"
            self._emit_safely(self._test_done, ok, msg)
        threading.Thread(target=work, daemon=True, name="claude-test").start()

    def _show_test(self, ok: bool, msg: str):
        engine = "Claude" if self._engine == "claude" else "Gemini only"
        self._result.setText(f"{msg}\nSaved — text calls: {engine}.")
        self._result.setStyleSheet(
            f"color: {C.GREEN if ok else C.RED}; background: transparent;")
        self._show_usage()
        self.adjustSize()
        self._refresh_status()

    def _open_skills(self):
        from core import claude
        path = str(claude.skills_dir())
        try:
            if _OS == "Windows":
                os.startfile(path)                      # noqa: S606
            elif _OS == "Darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as e:
            self._result.setText(f"Skills live in {path} ({e})")
            self._result.show()


class ClipboardPanel(QWidget):
    """Floating panel shown when text is copied — offers quick Jarvis actions."""

    action_requested = pyqtSignal(str)
    _W, _H = 326, 112

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            ClipboardPanel {{
                background: {C.OVERLAY};
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)
        self.setFixedWidth(self._W)
        self._clip_text = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 7)
        lay.setSpacing(4)

        hdr = QHBoxLayout(); hdr.setSpacing(4)
        icon_lbl = QLabel("CLIPBOARD DETECTED")
        icon_lbl.setFont(_font(7, QFont.Weight.Bold))
        icon_lbl.setStyleSheet(f"color: {C.ACC2}; background: transparent;")
        hdr.addWidget(icon_lbl); hdr.addStretch()
        x_btn = QPushButton("✕")
        x_btn.setFixedSize(16, 16)
        x_btn.setFont(_font(8))
        x_btn.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; border: none;")
        x_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        x_btn.clicked.connect(self.hide)
        hdr.addWidget(x_btn)
        lay.addLayout(hdr)

        self._preview = QLabel()
        self._preview.setFont(_font(8))
        self._preview.setStyleSheet(f"""
            color: {C.TEXT}; background: {C.PANEL2};
            border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 6px;
        """)
        self._preview.setWordWrap(False)
        self._preview.setFixedHeight(28)
        lay.addWidget(self._preview)

        btn_row = QHBoxLayout(); btn_row.setSpacing(4)
        _bs = (f"QPushButton {{ background: {C.PANEL2}; color: {C.TEXT_MED}; "
               f"border: 1px solid {C.BORDER}; border-radius: 2px; }}"
               f"QPushButton:hover {{ color: {C.PRI}; border-color: {C.BORDER_B}; }}")
        for label, cmd_fmt in [
            ("TRANSLATE", "Translate this text to English: {text}"),
            ("SUMMARISE", "Summarise this: {text}"),
            ("EXPLAIN",   "Explain this: {text}"),
            ("FIX",       "Fix grammar and spelling: {text}"),
        ]:
            b = QPushButton(label)
            b.setFixedHeight(22)
            b.setFont(_font(7, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(_bs)
            b.clicked.connect(lambda _, c=cmd_fmt: self._trigger(c))
            btn_row.addWidget(b)
        lay.addLayout(btn_row)

        self._dismiss_timer = QTimer(self)
        self._dismiss_timer.setSingleShot(True)
        self._dismiss_timer.timeout.connect(self.hide)
        self.hide()

    def _trigger(self, cmd_fmt: str):
        if self._clip_text:
            self.action_requested.emit(cmd_fmt.format(text=self._clip_text[:800]))
        self.hide()

    def show_clipboard(self, text: str):
        self._clip_text = text
        preview = text[:58].replace('\n', ' ')
        if len(text) > 58:
            preview += "…"
        self._preview.setText(f'"{preview}"')
        self.show(); self.raise_()
        self._dismiss_timer.start(8000)


class PluginSettingsOverlay(QWidget):
    """Floating overlay — renders per-plugin settings forms.

    Fully generic: it iterates the settings schemas a plugin declared via its
    PLUGIN_SETTINGS constant (delivered by PluginRegistry.settings_schemas) and
    builds a form for each. It knows NOTHING about any specific plugin, so the
    core stays clean and plugins remain pure drop-in — install a plugin that
    declares fields (e.g. the 3D-printer suite) and its section appears here;
    install none and this panel simply says there's nothing to configure.
    """

    _test_done = pyqtSignal(str, bool, str)   # namespace, ok, message
    _OW = 460

    def __init__(self, sections: list[dict], parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            PluginSettingsOverlay {{
                background: {C.OVERLAY};
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)
        self._sections = sections or []
        self._widgets: dict[tuple, object] = {}    # (namespace, key) -> input widget
        self._types:   dict[tuple, str]    = {}     # (namespace, key) -> field type
        self._status_labels: dict[str, QLabel] = {} # namespace -> status QLabel
        self._test_done.connect(self._on_test_done)

        self._fs = (f"QLineEdit {{ background: {C.INPUT}; color: {C.TEXT}; "
                    f"border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 8px; }}"
                    f"QLineEdit:focus {{ border: 1px solid {C.PRI}; }}")

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 16, 22, 16)
        root.setSpacing(8)

        root.addWidget(self._lbl("PLUGIN SETTINGS", 12, True))
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        root.addWidget(sep)

        if not self._sections:
            root.addWidget(self._lbl(
                "No configurable plugins are installed.\nDrop a plugin that needs "
                "settings (like the 3D-printer suite) into the plugins folder and "
                "it will show up here.", 9, color=C.TEXT_DIM))
        else:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setStyleSheet("QScrollArea { background: transparent; }")
            inner = QWidget()
            inner.setStyleSheet("background: transparent;")
            form = QVBoxLayout(inner)
            form.setContentsMargins(0, 0, 6, 0)
            form.setSpacing(6)
            for sec in self._sections:
                self._build_section(form, sec)
            form.addStretch(1)
            scroll.setWidget(inner)
            root.addWidget(scroll, 1)

        # ── bottom buttons ───────────────────────────────────────────────────
        btn_row = QHBoxLayout(); btn_row.setSpacing(8)
        if self._sections:
            save_btn = QPushButton("SAVE")
            save_btn.setFixedHeight(34)
            save_btn.setFont(_font(9, QFont.Weight.Bold))
            save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            save_btn.setStyleSheet(f"""
                QPushButton {{ background: transparent; color: {C.PRI};
                    border: 1px solid {C.PRI_DIM}; border-radius: 3px; }}
                QPushButton:hover {{ background: {C.PRI_GHO}; border: 1px solid {C.PRI}; }}
            """)
            save_btn.clicked.connect(self._save_all)
            btn_row.addWidget(save_btn)

        close_btn = QPushButton("CLOSE")
        close_btn.setFixedHeight(34)
        close_btn.setFont(_font(9))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px; }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        close_btn.clicked.connect(self.hide)
        btn_row.addWidget(close_btn)
        root.addLayout(btn_row)

    # ── helpers ───────────────────────────────────────────────────────────────
    def _lbl(self, txt, fs=9, bold=False, color=C.PRI,
             align=Qt.AlignmentFlag.AlignLeft):
        w = QLabel(txt); w.setAlignment(align); w.setWordWrap(True)
        w.setFont(_font(fs,
                        QFont.Weight.Bold if bold else QFont.Weight.Normal))
        w.setStyleSheet(f"color: {color}; background: transparent;")
        return w

    def _build_section(self, form: QVBoxLayout, sec: dict):
        ns     = sec.get("namespace") or sec.get("plugin") or "plugin"
        title  = sec.get("title") or ns
        fields = sec.get("fields") or []
        values = sec.get("values") or {}

        form.addSpacing(4)
        form.addWidget(self._lbl(title, 10, True, C.PRI))

        for field in fields:
            if not isinstance(field, dict) or not field.get("key"):
                continue
            key   = field["key"]
            ftype = (field.get("type") or "text").lower()
            label = field.get("label") or key
            default = field.get("default")
            stored  = values.get(key, default)

            form.addWidget(self._lbl(label.upper(), 8, color=C.TEXT_DIM))

            if ftype == "choice":
                w = QComboBox()
                w.addItems([str(o) for o in field.get("options", [])])
                w.setFont(_font(9))
                w.setFixedHeight(30)
                w.setStyleSheet(
                    f"QComboBox {{ background: {C.INPUT}; color: {C.TEXT}; "
                    f"border: 1px solid {C.BORDER}; border-radius: 3px; padding: 2px 8px; }}"
                    f"QComboBox QAbstractItemView {{ background: {C.INPUT}; color: {C.TEXT}; "
                    f"selection-background-color: {C.PRI_GHO}; }}")
                if stored is not None:
                    w.setCurrentText(str(stored))
            elif ftype == "toggle":
                w = QPushButton()
                w.setCheckable(True)
                w.setChecked(bool(stored))
                w.setFixedHeight(28)
                w.setFont(_font(8, QFont.Weight.Bold))
                w.setCursor(Qt.CursorShape.PointingHandCursor)
                self._style_toggle(w)
                w.toggled.connect(lambda _=False, b=w: self._style_toggle(b))
            else:  # text / password
                w = QLineEdit("" if stored is None else str(stored))
                w.setFont(_font(10))
                w.setFixedHeight(30)
                w.setStyleSheet(self._fs)
                if field.get("placeholder"):
                    w.setPlaceholderText(str(field["placeholder"]))
                if ftype == "password":
                    w.setEchoMode(QLineEdit.EchoMode.Password)

            self._widgets[(ns, key)] = w
            self._types[(ns, key)]   = ftype
            form.addWidget(w)

        # optional test/connect action button + status line
        action = sec.get("action")
        if isinstance(action, dict) and callable(action.get("run")):
            form.addSpacing(2)
            ab = QPushButton(str(action.get("label") or "TEST"))
            ab.setFixedHeight(30)
            ab.setFont(_font(8, QFont.Weight.Bold))
            ab.setCursor(Qt.CursorShape.PointingHandCursor)
            ab.setStyleSheet(f"""
                QPushButton {{ background: {C.PANEL}; color: {C.PRI};
                    border: 1px solid {C.PRI_DIM}; border-radius: 3px; }}
                QPushButton:hover {{ background: {C.PRI_GHO}; border-color: {C.PRI}; }}
            """)
            ab.clicked.connect(lambda _=False, n=ns: self._run_action(n))
            form.addWidget(ab)

        status = self._lbl("", 8, color=C.TEXT_DIM)
        self._status_labels[ns] = status
        form.addWidget(status)

        line = QFrame(); line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet(f"color: {C.BORDER}; margin: 4px 0;")
        form.addWidget(line)

    def _style_toggle(self, btn: QPushButton):
        on = btn.isChecked()
        btn.setText("ON" if on else "OFF")
        if on:
            btn.setStyleSheet(f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; "
                              f"border: 1px solid {C.PRI}; border-radius: 3px; }}")
        else:
            btn.setStyleSheet(f"QPushButton {{ background: transparent; color: {C.TEXT_MED}; "
                              f"border: 1px solid {C.BORDER}; border-radius: 3px; }}")

    # ── data ──────────────────────────────────────────────────────────────────
    def _gather(self, ns: str) -> dict:
        out = {}
        for (n, key), w in self._widgets.items():
            if n != ns:
                continue
            t = self._types.get((n, key), "text")
            if t == "choice":
                out[key] = w.currentText()
            elif t == "toggle":
                out[key] = w.isChecked()
            else:
                out[key] = w.text().strip()
        return out

    def _save_ns(self, ns: str):
        from memory.config_manager import save_plugin_config
        save_plugin_config(ns, self._gather(ns))

    def _save_all(self):
        for sec in self._sections:
            ns = sec.get("namespace") or sec.get("plugin")
            if ns:
                self._save_ns(ns)
                lbl = self._status_labels.get(ns)
                if lbl:
                    lbl.setText("Saved ✓")
                    lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")

    def _run_action(self, ns: str):
        sec = next((s for s in self._sections
                    if (s.get("namespace") or s.get("plugin")) == ns), None)
        if not sec:
            return
        run_fn = (sec.get("action") or {}).get("run")
        if not callable(run_fn):
            return
        self._save_ns(ns)                 # persist what the user typed before testing
        values = self._gather(ns)
        lbl = self._status_labels.get(ns)
        if lbl:
            lbl.setText("Testing…")
            lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")

        def worker():
            try:
                res = run_fn(values)
                if isinstance(res, tuple) and len(res) == 2:
                    ok, msg = bool(res[0]), str(res[1])
                else:
                    ok, msg = bool(res), str(res)
            except Exception as e:
                ok, msg = False, str(e)
            self._test_done.emit(ns, ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_test_done(self, ns: str, ok: bool, msg: str):
        lbl = self._status_labels.get(ns)
        if not lbl:
            return
        lbl.setText(msg)
        color = C.PRI if ok else "#ff6b6b"
        lbl.setStyleSheet(f"color: {color}; background: transparent;")


class RemoteKeyOverlay(QWidget):
    """Floating overlay — QR code for instant phone pairing + manual key fallback.

    The QR code pairs the phone and opens the remote; from there the phone can
    install it as an app (dashboard/static/app.html), which only opens while
    this PC runs JARVIS. Paired phones are remembered across restarts —
    FORGET PHONES drops them all. The certificate line is the fingerprint of
    this PC's local authority, to compare with the one the phone installs."""

    closed = pyqtSignal()

    _OW, _OH = 420, 500

    def __init__(self, url: str, key: str, auto_login_url: str = "",
                 manual_url: str = "", expiry_secs: int = 600, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            RemoteKeyOverlay {{
                background: {C.OVERLAY};
                border: 1px solid {C.BORDER_B};
                border-radius: 14px;
            }}
        """)
        self._expiry          = time.time() + expiry_secs
        self._on_new_key      = None
        self._on_forget       = None
        self._auto_login_url  = auto_login_url
        self._manual_url      = manual_url or url

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 16, 24, 16)
        lay.setSpacing(5)

        def _lbl(txt, fs=9, bold=False, color=C.PRI,
                 align=Qt.AlignmentFlag.AlignCenter):
            w = QLabel(txt)
            w.setAlignment(align)
            w.setFont(_font(fs,
                            QFont.Weight.Bold if bold else QFont.Weight.Normal))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            w.setWordWrap(True)
            return w

        lay.addWidget(_lbl("REMOTE ACCESS", 12, True))
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 1px 0;")
        lay.addWidget(sep)

        # ── QR code ───────────────────────────────────────────────────────────
        self._qr_label = QLabel()
        self._qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._qr_label.setFixedSize(176, 176)
        self._qr_label.setStyleSheet(
            "background: white; border-radius: 10px; padding: 4px;"
        )
        qr_row = QHBoxLayout()
        qr_row.addStretch()
        qr_row.addWidget(self._qr_label)
        qr_row.addStretch()
        lay.addLayout(qr_row)

        self._update_qr(auto_login_url)

        lay.addWidget(_lbl("Scan with the phone's camera — then INSTALL to keep it on the "
                           "home screen. The app opens only while JARVIS runs here.",
                           8, color=C.TEXT_DIM))

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"color: {C.BORDER}; margin: 1px 0;")
        lay.addWidget(sep2)

        lay.addWidget(_lbl("Or enter manually:", 7, color=C.TEXT_DIM,
                           align=Qt.AlignmentFlag.AlignLeft))

        self._url_lbl = QLabel(self._manual_url)
        self._url_lbl.setFont(_font(8))
        self._url_lbl.setStyleSheet(f"color: {C.PRI_DIM}; background: transparent;")
        self._url_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._url_lbl.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self._url_lbl)

        self._key_lbl = QLabel(key)
        self._key_lbl.setFont(_font(28, QFont.Weight.Bold))
        self._key_lbl.setStyleSheet(f"""
            color: {C.ACC};
            background: {C.PANEL2};
            border: 1px solid {C.BORDER_B};
            border-radius: 8px;
            padding: 6px 4px;
            letter-spacing: 10px;
        """)
        self._key_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._key_lbl)

        self._timer_lbl = QLabel()
        self._timer_lbl.setFont(_font(8))
        self._timer_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        self._timer_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._timer_lbl)

        try:
            from dashboard.server import ca_fingerprint
            fp = ca_fingerprint()
        except Exception:
            fp = ""
        if fp:
            fp_lbl = _lbl(f"Certificate  {fp}…", 7, color=C.TEXT_DIM)
            fp_lbl.setToolTip("Empreinte du certificat de ce PC — la même doit apparaître "
                              "dans les détails du certificat installé sur le téléphone.")
            fp_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lay.addWidget(fp_lbl)

        btn_row = QHBoxLayout(); btn_row.setSpacing(8)
        new_btn = QPushButton("NEW KEY")
        new_btn.setFixedHeight(32)
        new_btn.setFont(_font(8, QFont.Weight.Bold))
        new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_btn.setStyleSheet(f"""
            QPushButton {{
                background: {C.PANEL}; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 5px;
            }}
            QPushButton:hover {{ background: {C.PRI_GHO}; border: 1px solid {C.PRI}; }}
        """)
        new_btn.clicked.connect(self._refresh_key)
        btn_row.addWidget(new_btn)

        forget_btn = QPushButton("FORGET PHONES")
        forget_btn.setFixedHeight(32)
        forget_btn.setFont(_font(8, QFont.Weight.Bold))
        forget_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        forget_btn.setToolTip("Oublie tous les téléphones appairés : "
                              "ils devront rescanner un QR code.")
        forget_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.RED};
                border: 1px solid {C.BORDER}; border-radius: 5px;
            }}
            QPushButton:hover {{ background: {C.BAD_BG}; border: 1px solid {C.RED}; }}
        """)
        forget_btn.clicked.connect(self._forget_phones)
        btn_row.addWidget(forget_btn)

        close_btn = QPushButton("DISMISS")
        close_btn.setFixedHeight(32)
        close_btn.setFont(_font(8, QFont.Weight.Bold))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 5px;
            }}
            QPushButton:hover {{ color: {C.TEXT}; border: 1px solid {C.BORDER_B}; }}
        """)
        close_btn.clicked.connect(self._do_close)
        btn_row.addWidget(close_btn)
        lay.addLayout(btn_row)

        self._ctimer = QTimer(self)
        self._ctimer.timeout.connect(self._tick)
        self._ctimer.start(1000)
        self._tick()

    def set_new_key_callback(self, fn) -> None:
        self._on_new_key = fn

    def set_forget_callback(self, fn) -> None:
        self._on_forget = fn

    def _forget_phones(self) -> None:
        if not self._on_forget:
            return
        try:
            n = int(self._on_forget() or 0)
        except Exception:
            n = 0
        self._ctimer.stop()
        self._timer_lbl.setText(f"{n} phone{'s' if n != 1 else ''} forgotten — "
                                "scan again to pair" if n else "No paired phone")
        self._timer_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        QTimer.singleShot(2500, self._resume_countdown)

    def _resume_countdown(self) -> None:
        if self.isVisible() and self._expiry > time.time():
            self._ctimer.start(1000)
            self._tick()

    def _update_qr(self, url: str) -> None:
        if not url:
            self._qr_label.setText("—")
            return
        try:
            import qrcode as _qrmod
            from io import BytesIO
            qr = _qrmod.QRCode(
                box_size=5, border=2,
                error_correction=_qrmod.constants.ERROR_CORRECT_M,
            )
            qr.add_data(url)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            buf = BytesIO()
            img.save(buf, format="PNG")
            px = QPixmap()
            px.loadFromData(buf.getvalue())
            self._qr_label.setPixmap(
                px.scaled(170, 170,
                          Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
            )
        except ImportError:
            self._qr_label.setText("pip install\nqrcode[pil]")
            self._qr_label.setFont(_font(8))
            self._qr_label.setStyleSheet(
                "color: #888; background: white; border-radius: 10px; padding: 4px;"
            )
        except Exception:
            self._qr_label.setText(url[:28])
            self._qr_label.setFont(_font(7))
            self._qr_label.setStyleSheet(
                f"color: {C.PRI}; background: white; border-radius: 10px; padding: 4px;"
            )

    def _tick(self):
        remaining = max(0, int(self._expiry - time.time()))
        m, s = divmod(remaining, 60)
        self._timer_lbl.setText(f"Key expires in  {m:02d}:{s:02d}")
        if remaining == 0:
            self._do_close()

    def mark_connected(self) -> None:
        """Call from any thread when a phone successfully connects."""
        self._ctimer.stop()
        self._key_lbl.setText("CONNECTED")
        self._key_lbl.setStyleSheet(f"""
            color: {C.GREEN};
            background: {C.OK_BG};
            border: 1px solid {C.GREEN};
            border-radius: 8px;
            padding: 6px 4px;
            letter-spacing: 4px;
        """)
        self._qr_label.setText("✓")
        self._qr_label.setFont(_font(54, QFont.Weight.Bold))
        self._qr_label.setStyleSheet(
            f"color: {C.GREEN}; background: {C.OK_BG}; border-radius: 10px;"
        )
        self._timer_lbl.setText("Phone connected — JARVIS ready")
        self._timer_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")

    def _refresh_key(self):
        if self._on_new_key:
            result = self._on_new_key()
            if result:
                url    = result[0]
                key    = result[1]
                auto   = result[2] if len(result) >= 3 else ""
                manual = result[3] if len(result) >= 4 else url
                self._manual_url     = manual or url
                self._url_lbl.setText(self._manual_url)
                self._key_lbl.setText(key)
                self._auto_login_url = auto
                self._update_qr(auto or url)
                self._expiry = time.time() + 600
                self._key_lbl.setStyleSheet(f"""
                    color: {C.ACC};
                    background: {C.PANEL2};
                    border: 1px solid {C.BORDER_B};
                    border-radius: 8px;
                    padding: 6px 4px;
                    letter-spacing: 10px;
                """)
                self._timer_lbl.setStyleSheet(
                    f"color: {C.TEXT_MED}; background: transparent;"
                )
                self._ctimer.start(1000)
                self._tick()

    def _do_close(self):
        self._ctimer.stop()
        self.hide()
        self.closed.emit()


class DirectionPage(QWidget):
    """« Direction Projet »: describe a project once, Jarvis makes the whole file.

    It takes the centre of the window while it is on — the header button of
    MainWindow switches between it and the HUD, and the activity log stays on
    the right. The work itself is actions/direction.py, one background job, so
    the page can be left and opened again at any time: it only reads that
    run's state files, every second and a half while it is on screen.

    Two ways to describe the project: a free prompt, or a questionnaire whose
    answers actions/direction.py turns into the same brief, with no model call.

    MES PROJETS, at the top, lists every run made here: one click puts it back
    in the form (brief or answers, language, phases) and shows its follow-up,
    where MODIFIER CE PROJET changes one part already produced — a relaunch
    never redoes a step that is done."""

    back = pyqtSignal()

    _TYPES = ("Application web", "Site vitrine", "E-commerce", "Application mobile",
              "API / back-end", "Logiciel desktop", "Outil interne", "Autre")
    _CADRES = ("Projet école", "Client / freelance", "Startup / produit",
               "Interne entreprise", "Personnel")
    _DONNEES = ("Oui", "Non", "Je ne sais pas")
    _OUTPUTS = (("dossier", "DOSSIER SCRUM"), ("cdc", "CAHIER DES CHARGES"),
                ("ddd", "MODÈLE DU DOMAINE"), ("chiffrage", "CHIFFRAGE"), ("code", "CODE"),
                ("deck", "PRÉSENTATION"), ("folder", "DOSSIER"))

    def __init__(self, player=None, parent=None):
        super().__init__(parent)
        from actions import direction          # already loaded at boot, with the other actions
        self._api = direction
        self.player = player                   # the JarvisUI: the job reports through it
        self._mode = "libre"
        self._stop_sent = False
        self.setObjectName("DirectionPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#DirectionPage {{ background: {C.BG}; }}")

        # Built here, not at class level: the saved accent colour is applied
        # to C when the window starts, after this module is imported.
        self._field_css = f"""
            QLineEdit, QTextEdit {{ background: {C.DARK}; color: {C.TEXT};
                border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 8px; }}
            QLineEdit:focus, QTextEdit:focus {{ border: 1px solid {C.PRI}; }}
        """
        self._primary_css = f"""
            QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI};
                border: 1px solid {C.PRI}; border-radius: 3px; }}
            QPushButton:hover {{ background: {C.PRI}; color: {C.BG}; }}
            QPushButton:disabled {{ background: transparent; color: {C.TEXT_DIM};
                border-color: {C.BORDER}; }}
        """

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_top())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ background: {C.BG}; width: 6px; border: none; }}
            QScrollBar::handle:vertical {{ background: {C.BORDER_B}; border-radius: 3px;
                min-height: 16px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; border: none; }}
        """)
        body = QWidget()
        body.setObjectName("DirectionBody")
        body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        body.setStyleSheet(f"QWidget#DirectionBody {{ background: {C.BG}; }}")
        self._lay = QVBoxLayout(body)
        self._lay.setContentsMargins(18, 12, 18, 18)
        self._lay.setSpacing(6)
        scroll.setWidget(body)
        outer.addWidget(scroll, stretch=1)

        self._build_projects()
        self._build_project()
        self._build_brief()
        self._build_phases()
        self._build_follow()
        self._lay.addStretch()

        self._timer = QTimer(self)
        self._timer.setInterval(1500)
        self._timer.timeout.connect(self._refresh)
        self._name.textChanged.connect(self._refresh)
        self._pick_mode("libre")

    # ── Small builders ──
    def _text(self, text: str, size: int = 8, color: str = "", bold: bool = False,
              wrap: bool = True) -> QLabel:
        w = QLabel(text)
        w.setWordWrap(wrap)
        w.setFont(_font(size, QFont.Weight.Bold if bold else QFont.Weight.Normal))
        w.setStyleSheet(f"color: {color or C.TEXT_MED}; background: transparent;")
        return w

    def _section(self, text: str, lay=None) -> None:
        lbl = QLabel(f"{text}")
        lbl.setFont(_font(8, QFont.Weight.Bold))
        lbl.setStyleSheet(f"color: {C.PRI_DIM}; background: transparent; "
                          f"border-bottom: 1px solid {C.BORDER}; padding: 8px 0 3px 0;")
        # `is None`, not `or`: an empty QLayout has len() 0 and is falsy.
        (self._lay if lay is None else lay).addWidget(lbl)

    def _line(self, placeholder: str) -> QLineEdit:
        w = QLineEdit()
        w.setPlaceholderText(placeholder)
        w.setFont(_font(9))
        w.setFixedHeight(30)
        w.setStyleSheet(self._field_css)
        return w

    def _area(self, placeholder: str, lines: int = 3) -> QTextEdit:
        w = QTextEdit()
        w.setAcceptRichText(False)
        w.setPlaceholderText(placeholder)
        w.setFont(_font(9))
        w.setFixedHeight(17 * lines + 16)
        w.setStyleSheet(self._field_css)
        return w

    def _chip(self, text: str, left: bool = False) -> QPushButton:
        """A checkable button: a choice in the questionnaire, a phase, a mode."""
        b = QPushButton(text)
        b.setCheckable(True)
        b.setFixedHeight(26)
        b.setFont(_font(8))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px; padding: 0 8px;
                {'text-align: left;' if left else ''} }}
            QPushButton:hover {{ color: {C.PRI}; border-color: {C.BORDER_B}; }}
            QPushButton:checked {{ background: {C.PRI_GHO}; color: {C.PRI}; border-color: {C.PRI}; }}
        """)
        return b

    def _chips(self, options, columns: int = 4) -> tuple[QWidget, QButtonGroup]:
        """One choice among `options`, laid out in a grid."""
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(5)
        group = QButtonGroup(box)
        for i, option in enumerate(options):
            b = self._chip(option)
            group.addButton(b)
            grid.addWidget(b, i // columns, i % columns)
        return box, group

    # ── The page ──
    def _build_top(self) -> QWidget:
        w = QWidget()
        w.setObjectName("DirectionTop")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setStyleSheet(f"QWidget#DirectionTop {{ background: {C.DARK}; "
                        f"border-bottom: 1px solid {C.BORDER}; }}")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(16, 8, 12, 8)
        lay.addWidget(self._text("DIRECTION PROJET", 11, C.PRI, bold=True, wrap=False))
        lay.addStretch()
        back = QPushButton("✕  RETOUR AU HUD")
        back.setFont(_font(8, QFont.Weight.Bold))
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.setStyleSheet(f"""
            QPushButton {{ color: {C.TEXT_DIM}; background: transparent; border: none;
                padding: 2px 6px; }}
            QPushButton:hover {{ color: {C.PRI}; }}
        """)
        back.clicked.connect(self.back.emit)
        lay.addWidget(back)
        return w

    def _build_projects(self) -> None:
        """MES PROJETS: every run made on this page, newest first, to reopen."""
        self._lay.addWidget(self._text(
            "Décris le projet une fois : Jarvis enchaîne le dossier Scrum et le cahier des "
            "charges, le modèle du domaine (DDD), le chiffrage, le code puis la présentation, "
            "chaque étape construite sur la précédente."))
        row = QHBoxLayout()
        row.setSpacing(6)
        title = QLabel("MES PROJETS")
        title.setFont(_font(8, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.PRI_DIM}; background: transparent; "
                            f"border-bottom: 1px solid {C.BORDER}; padding: 8px 0 3px 0;")
        row.addWidget(title, stretch=1)
        new = QPushButton("+NOUVEAU PROJET")
        new.setFixedHeight(24)
        new.setFont(_font(7, QFont.Weight.Bold))
        new.setCursor(Qt.CursorShape.PointingHandCursor)
        new.setToolTip("Vider le formulaire pour décrire un autre projet")
        new.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 3px; padding: 0 8px; }}
            QPushButton:hover {{ background: {C.PRI_GHO}; border-color: {C.PRI}; }}
        """)
        new.clicked.connect(self._new_project)
        row.addWidget(new, alignment=Qt.AlignmentFlag.AlignBottom)
        self._lay.addLayout(row)

        self._proj_scroll = QScrollArea()
        self._proj_scroll.setWidgetResizable(True)
        self._proj_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._proj_scroll.setStyleSheet(f"""
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ background: {C.BG}; width: 6px; border: none; }}
            QScrollBar::handle:vertical {{ background: {C.BORDER_B}; border-radius: 3px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; border: none; }}
        """)
        inner = QWidget()
        inner.setObjectName("DirectionProjects")
        inner.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        inner.setStyleSheet(f"QWidget#DirectionProjects {{ background: {C.BG}; }}")
        self._proj_lay = QVBoxLayout(inner)
        self._proj_lay.setContentsMargins(0, 0, 4, 0)
        self._proj_lay.setSpacing(3)
        self._proj_scroll.setWidget(inner)
        self._lay.addWidget(self._proj_scroll)
        self._proj_empty = self._text("Aucun projet pour l'instant : le premier que tu lances "
                                      "apparaîtra ici, pour le reprendre ou le modifier.",
                                      7, C.TEXT_DIM)
        self._lay.addWidget(self._proj_empty)
        self._proj_sig = None                      # what the list shows, to redraw on change only
        self._proj_btns: dict[str, QPushButton] = {}

    _PROJ_STATES = {"running": ("⟳", "en cours"), "done": ("✓", "terminé"),
                    "partial": ("~", "partiel"), "stopped": ("■", "arrêté"),
                    "failed": ("✕", "échec")}

    @staticmethod
    def _when(iso: str) -> str:
        """'2026-11-24T11:02:39' -> '24/11 11:02'."""
        return f"{iso[8:10]}/{iso[5:7]} {iso[11:16]}" if len(iso) >= 16 else iso

    def _fill_projects(self, items: list[dict]) -> None:
        sig = tuple((p["slug"], p["status"], p["updated"][:16]) for p in items)
        if sig == self._proj_sig:
            return
        self._proj_sig = sig
        while self._proj_lay.count():
            w = self._proj_lay.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self._proj_btns = {}
        for p in items:
            mark, state = self._PROJ_STATES.get(p["status"], ("·", "brouillon"))
            b = self._chip(f"{mark}  {p['name']}   —   {state} · {self._when(p['updated'])}"
                           .replace("&", "&&"), left=True)
            b.setToolTip("Rouvrir ce projet : son brief, ses phases, son suivi")
            # Opened on the next turn: _refresh may redraw this list, and the
            # button that was clicked must not be destroyed inside its own signal.
            b.clicked.connect(lambda _=False, s=p["slug"]:
                              QTimer.singleShot(0, lambda: self._open_project(s)))
            self._proj_lay.addWidget(b)
            self._proj_btns[p["slug"]] = b
        self._proj_lay.addStretch()
        self._proj_scroll.setFixedHeight(min(140, 29 * len(items) + 2))
        self._proj_scroll.setVisible(bool(items))
        self._proj_empty.setVisible(not items)

    def _build_project(self) -> None:
        self._section("PROJET")
        row = QHBoxLayout()
        row.setSpacing(6)
        self._name = self._line("Nom du projet (ex. Gestion d'association)")
        row.addWidget(self._name, stretch=1)
        self._lang = QButtonGroup(self)
        for language, text in (("French", "FR"), ("English", "EN")):
            b = self._chip(text)
            b.setFixedSize(44, 30)
            b.setToolTip(f"Langue des livrables : {'français' if text == 'FR' else 'anglais'}")
            b.setProperty("language", language)
            b.setChecked(language == "French")
            self._lang.addButton(b)
            row.addWidget(b)
        self._lay.addLayout(row)
        self._hint = self._text("", 7, C.ACC2)
        self._hint.hide()
        self._lay.addWidget(self._hint)

    def _build_brief(self) -> None:
        self._section("LE PROJET")
        row = QHBoxLayout()
        row.setSpacing(6)
        self._mode_btns: dict[str, QPushButton] = {}
        for key, text in (("libre", "✎  PROMPT LIBRE"), ("questionnaire", "☰  QUESTIONNAIRE")):
            b = self._chip(text)
            b.setFixedHeight(30)
            b.setFont(_font(8, QFont.Weight.Bold))
            b.clicked.connect(lambda _=False, k=key: self._pick_mode(k))
            row.addWidget(b)
            self._mode_btns[key] = b
        self._lay.addLayout(row)

        # The example goes in a note under the box: a QTextEdit placeholder is
        # drawn on one line and cut at the edge.
        self._free = QWidget()
        free = QVBoxLayout(self._free)
        free.setContentsMargins(0, 0, 0, 0)
        free.setSpacing(4)
        self._prompt = self._area("Ce que tu veux faire, pour qui, avec quelles contraintes…",
                                  lines=9)
        free.addWidget(self._prompt)
        free.addWidget(self._text(
            "Ex. : une application web pour qu'une association de quartier gère ses "
            "adhérents, ses événements et ses cotisations — paiement en ligne, espace "
            "membre, tableau de bord pour le bureau. Projet école Ynov, 4 développeurs, "
            "3 mois.", 7, C.TEXT_DIM))
        self._lay.addWidget(self._free)
        self._form = self._build_form()
        self._lay.addWidget(self._form)

    def _build_form(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(4)

        def ask(question: str, field: QWidget, note: str = "") -> None:
            lay.addWidget(self._text(question, 8, C.TEXT, bold=True))
            if note:
                lay.addWidget(self._text(note, 7, C.TEXT_DIM))
            lay.addWidget(field)
            lay.addSpacing(4)

        box, self._q_type = self._chips(self._TYPES)
        self._q_type.buttonClicked.connect(self._type_picked)
        ask("1. Quel type de projet ?", box)
        self._q_besoin = self._area("Le problème, aujourd'hui, et ce qui doit changer")
        ask("2. Quel problème résout-il ?  (obligatoire)", self._q_besoin,
            "Ex. : les inscriptions se font sur papier et le bureau passe ses soirées à "
            "relancer les cotisations.")
        self._q_cible = self._line("Ex. : les 200 adhérents et les 5 membres du bureau")
        ask("3. Pour qui ?", self._q_cible)
        self._q_must = self._area("Une par ligne", lines=4)
        ask("4. Les fonctionnalités indispensables", self._q_must,
            "Le minimum pour que le projet serve déjà. Ex. : inscription en ligne · paiement "
            "de la cotisation · agenda des événements.")
        self._q_later = self._area("Une par ligne", lines=2)
        ask("5. Plus tard, ou hors périmètre", self._q_later,
            "Ce qui attendra une version suivante.")
        box, self._q_cadre = self._chips(self._CADRES, columns=3)
        ask("6. Dans quel cadre ?", box)
        self._q_team = self._line("Ex. : 1 PO, 1 Scrum Master, 4 développeurs — vide : équipe type")
        ask("7. Qui réalise ?", self._q_team)
        self._q_delai = self._line("Ex. : 3 mois, livraison le 15/03/2027")
        ask("8. Quel délai ?", self._q_delai)
        self._q_budget = self._line("Ex. : 40 000 € HT, ou TJM 450 € — vide : Jarvis estime")
        ask("9. Quel budget ?", self._q_budget)
        self._q_tech = self._line("Ex. : React + Node.js, PostgreSQL — vide : Jarvis choisit")
        ask("10. Une technique imposée ?", self._q_tech)
        box, self._q_data = self._chips(self._DONNEES, columns=3)
        ask("11. Des données personnelles ?", box,
            "Comptes, adresses, paiements… : le RGPD entre alors dans le cahier des charges.")
        self._q_notes = self._area("Concurrents, inspirations, contraintes particulières…", lines=2)
        ask("12. Autre chose à savoir ?", self._q_notes)
        return w

    def _build_phases(self) -> None:
        self._section("CE QUE JARVIS PRODUIT")
        self._phase_btns: dict[str, QPushButton] = {}
        for ph in self._api.plan():
            row = QHBoxLayout()
            row.setSpacing(8)
            b = self._chip("", left=True)
            label = ph["label"].replace("&", "&&")     # a lone & is a Qt mnemonic
            b.toggled.connect(lambda on, b=b, t=label: b.setText(f"{'☑' if on else '☐'}  {t}"))
            b.setChecked(True)
            row.addWidget(b, stretch=1)
            runs = ph["runs"]
            cost = self._text(f"{runs} agent{'s' if runs > 1 else ''} · {ph['models']}",
                              7, C.TEXT_DIM, wrap=False)
            cost.setFixedWidth(190)                    # one column: the phases line up
            row.addWidget(cost)
            self._lay.addLayout(row)
            self._phase_btns[ph["key"]] = b
        self._lay.addWidget(self._text(
            "Le code est la phase la plus longue (jusqu'à 40 minutes par étape lourde). "
            "Une étape déjà faite n'est jamais refaite : si Claude atteint sa limite ou si tu "
            "arrêtes, relancer reprend là où ça s'est arrêté.", 7, C.TEXT_DIM))

        row = QHBoxLayout()
        row.setSpacing(6)
        self._go = QPushButton("LANCER LA CONCEPTION")
        self._go.setFixedHeight(34)
        self._go.setFont(_font(9, QFont.Weight.Bold))
        self._go.setCursor(Qt.CursorShape.PointingHandCursor)
        self._go.setStyleSheet(self._primary_css)
        self._go.clicked.connect(self._launch)
        row.addWidget(self._go, stretch=2)
        self._stop = QPushButton("ARRÊTER")
        self._stop.setFixedHeight(34)
        self._stop.setFont(_font(8, QFont.Weight.Bold))
        self._stop.setCursor(Qt.CursorShape.PointingHandCursor)
        self._stop.setToolTip("Termine l'étape en cours, puis s'arrête")
        self._stop.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.ACC};
                border: 1px solid {C.ACC}; border-radius: 3px; }}
            QPushButton:hover {{ background: {C.WARN_BG}; }}
            QPushButton:disabled {{ color: {C.TEXT_DIM}; border-color: {C.BORDER}; }}
        """)
        self._stop.clicked.connect(self._ask_stop)
        self._stop.setEnabled(False)
        row.addWidget(self._stop, stretch=1)
        self._lay.addLayout(row)
        self._msg = self._text("", 8)
        self._msg.hide()
        self._lay.addWidget(self._msg)

    def _build_follow(self) -> None:
        self._follow_box = QWidget()
        lay = QVBoxLayout(self._follow_box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)
        self._section("SUIVI", lay)
        self._status_lbl = self._text("", 8, C.TEXT, bold=True)
        lay.addWidget(self._status_lbl)
        self._track = QLabel()
        self._track.setTextFormat(Qt.TextFormat.RichText)
        self._track.setWordWrap(True)
        self._track.setFont(_font(8))
        self._track.setStyleSheet("background: transparent;")
        lay.addWidget(self._track)

        grid = QGridLayout()
        grid.setSpacing(5)
        self._out_btns: dict[str, QPushButton] = {}
        for i, (key, text) in enumerate(self._OUTPUTS):
            b = QPushButton(f"{text}" if key != "folder" else text)
            b.setFixedHeight(26)
            b.setFont(_font(7, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"""
                QPushButton {{ background: transparent; color: {C.TEXT_MED};
                    border: 1px solid {C.BORDER_B}; border-radius: 3px; }}
                QPushButton:hover {{ color: {C.PRI}; border-color: {C.PRI}; }}
                QPushButton:disabled {{ color: {C.BORDER_B}; border-color: {C.BORDER}; }}
            """)
            b.clicked.connect(lambda _=False, k=key: self._open(k))
            grid.addWidget(b, i // 3, i % 3)
            self._out_btns[key] = b
        lay.addLayout(grid)
        lay.addWidget(self._build_modify())
        self._follow_box.hide()
        self._lay.addWidget(self._follow_box)

    def _build_modify(self) -> QWidget:
        """MODIFIER CE PROJET: one part already produced, changed by one agent."""
        self._mod_box = QWidget()
        lay = QVBoxLayout(self._mod_box)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(5)
        self._section("MODIFIER CE PROJET", lay)
        lay.addWidget(self._text(
            "REPRENDRE ne refait jamais une étape terminée. Pour changer ce qui est déjà "
            "produit, choisis la partie et dis ce qu'il faut changer : un agent la reprend "
            "(une exécution, plus les corrections de la vérification), sans refaire le reste.",
            7, C.TEXT_DIM))
        grid = QGridLayout()
        grid.setSpacing(5)
        self._mod_group = QButtonGroup(self)
        self._mod_btns: dict[str, QPushButton] = {}
        for i, (key, text) in enumerate(self._api.MODIFY_TARGETS.items()):
            b = self._chip(text.replace("&", "&&"))
            b.setStyleSheet(b.styleSheet() + f"""
                QPushButton:disabled {{ color: {C.BORDER_B}; border-color: {C.BORDER}; }}
            """)                                  # a part not produced yet reads as such
            b.setProperty("target", key)
            self._mod_group.addButton(b)
            grid.addWidget(b, i // 3, i % 3)
            self._mod_btns[key] = b
        lay.addLayout(grid)
        self._mod_text = self._area("Ce qu'il faut changer…", lines=3)
        lay.addWidget(self._mod_text)
        lay.addWidget(self._text(
            "Ex. : ajoute une page « Tarifs » · passe l'équipe à 3 développeurs · le paiement "
            "se fait aussi par virement. Seule la partie choisie change : si c'est le périmètre "
            "qui bouge, demande-le aussi au chiffrage, au code ou à la présentation.",
            7, C.TEXT_DIM))
        self._mod_go = QPushButton("APPLIQUER LA MODIFICATION")
        self._mod_go.setFixedHeight(32)
        self._mod_go.setFont(_font(9, QFont.Weight.Bold))
        self._mod_go.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mod_go.setStyleSheet(self._primary_css)
        self._mod_go.clicked.connect(self._apply_change)
        lay.addWidget(self._mod_go)
        self._mod_msg = self._text("", 8)
        self._mod_msg.hide()
        lay.addWidget(self._mod_msg)
        self._mod_hist = QLabel()
        self._mod_hist.setTextFormat(Qt.TextFormat.RichText)
        self._mod_hist.setWordWrap(True)
        self._mod_hist.setFont(_font(8))
        self._mod_hist.setStyleSheet("background: transparent;")
        lay.addWidget(self._mod_hist)
        return self._mod_box

    # ── Behaviour ──
    def _pick_mode(self, mode: str) -> None:
        self._mode = mode
        for key, b in self._mode_btns.items():
            b.setChecked(key == mode)
        self._free.setVisible(mode == "libre")
        self._form.setVisible(mode == "questionnaire")

    @staticmethod
    def _picked(group: QButtonGroup) -> str:
        b = group.checkedButton()
        return b.text() if b else ""

    def _type_picked(self, button) -> None:
        """A showcase site has no business logic to model: its domain-model
        phase is unticked, and ticked back when another type is picked."""
        ddd = getattr(self, "_phase_btns", {}).get("ddd")
        if ddd is None:
            return
        static = button.text() in self._api.STATIC_TYPES
        if static and ddd.isChecked():
            ddd.setChecked(False)
            self._ddd_auto_off = True
            self._say(f"{button.text()} : le modèle du domaine est décoché (rien de métier à "
                      f"modéliser) et le code sera un site statique, sans back-end. Recoche-le "
                      f"si tu y tiens.")
        elif not static and getattr(self, "_ddd_auto_off", False):
            ddd.setChecked(True)
            self._ddd_auto_off = False
            self._say("")

    def _answers(self) -> dict:
        return {
            "type": self._picked(self._q_type), "besoin": self._q_besoin.toPlainText(),
            "cible": self._q_cible.text(), "indispensable": self._q_must.toPlainText(),
            "plus_tard": self._q_later.toPlainText(), "cadre": self._picked(self._q_cadre),
            "equipe": self._q_team.text(), "delai": self._q_delai.text(),
            "budget": self._q_budget.text(), "technique": self._q_tech.text(),
            "donnees": self._picked(self._q_data), "remarques": self._q_notes.toPlainText(),
        }

    def _say(self, text: str, ok: bool = True) -> None:
        self._msg.setText(text)
        self._msg.setStyleSheet(f"color: {C.GREEN if ok else C.RED}; background: transparent;")
        self._msg.setVisible(bool(text))

    def _launch(self) -> None:
        lang = self._lang.checkedButton()
        form = {"name": self._name.text(), "mode": self._mode,
                "language": lang.property("language") if lang else "French",
                "phases": [k for k, b in self._phase_btns.items() if b.isChecked()]}
        if self._mode == "libre":
            form["prompt"] = self._prompt.toPlainText()
        else:
            form["answers"] = self._answers()
        try:
            ok, msg = self._api.launch(form, player=self.player)
        except Exception as e:                  # noqa: BLE001 — shown, never fatal
            ok, msg = False, f"Impossible de lancer : {e}"
        self._say(msg, ok)
        self._stop_sent = False
        self._refresh()

    def _ask_stop(self) -> None:
        if self._api.request_stop(self._name.text()):
            self._stop_sent = True
            self._say("Arrêt demandé : l'étape en cours se termine d'abord.", True)
        self._refresh()

    def _open(self, kind: str) -> None:
        why = self._api.open_output(self._name.text(), kind)
        if why:
            self._say(why, False)

    # ── Earlier projects ──
    def _fill_answers(self, a: dict) -> None:
        """The questionnaire as it was answered ({} empties it)."""
        def pick(group: QButtonGroup, value) -> None:
            group.setExclusive(False)          # an exclusive group cannot be left empty
            for b in group.buttons():
                b.setChecked(b.text() == str(value or ""))
            group.setExclusive(True)
        pick(self._q_type, a.get("type"))
        pick(self._q_cadre, a.get("cadre"))
        pick(self._q_data, a.get("donnees"))
        for field, key in ((self._q_besoin, "besoin"), (self._q_must, "indispensable"),
                           (self._q_later, "plus_tard"), (self._q_notes, "remarques")):
            field.setPlainText(str(a.get(key) or ""))
        for field, key in ((self._q_cible, "cible"), (self._q_team, "equipe"),
                           (self._q_delai, "delai"), (self._q_budget, "budget"),
                           (self._q_tech, "technique")):
            field.setText(str(a.get(key) or ""))

    def _open_project(self, slug: str) -> None:
        """Put a saved project back in the form, as it was launched."""
        form = self._api.form_of(slug)
        if not form:
            self._say("Ce projet n'existe plus sur le disque.", False)
            return
        self._name.setText(form["name"])
        for b in self._lang.buttons():
            b.setChecked(b.property("language") == form["language"])
        self._pick_mode(form["mode"])
        # The brief goes in the free prompt even for a questionnaire: switching
        # to PROMPT LIBRE then shows it, ready to edit.
        self._prompt.setPlainText(form["brief"])
        self._fill_answers(form["answers"])
        self._ddd_auto_off = False
        for key, b in self._phase_btns.items():
            b.setChecked(key in form["phases"])
        self._mod_text.clear()
        self._say_mod("")
        self._say(f"« {form['name']} » rouvert. REPRENDRE fait ce qui reste ; pour changer ce "
                  f"qui est déjà produit, MODIFIER CE PROJET plus bas.", True)
        self._refresh()

    def _new_project(self) -> None:
        self._name.clear()
        self._prompt.clear()
        self._fill_answers({})
        for b in self._lang.buttons():
            b.setChecked(b.property("language") == "French")
        self._ddd_auto_off = False
        for b in self._phase_btns.values():
            b.setChecked(True)
        self._pick_mode("libre")
        self._mod_text.clear()
        self._say_mod("")
        self._say("")
        self._name.setFocus()
        self._refresh()

    def _say_mod(self, text: str, ok: bool = True) -> None:
        self._mod_msg.setText(text)
        self._mod_msg.setStyleSheet(f"color: {C.GREEN if ok else C.RED}; background: transparent;")
        self._mod_msg.setVisible(bool(text))

    def _apply_change(self) -> None:
        b = self._mod_group.checkedButton()
        try:
            ok, msg = self._api.modify(self._name.text(), b.property("target") if b else "",
                                       self._mod_text.toPlainText(), player=self.player)
        except Exception as e:                  # noqa: BLE001 — shown, never fatal
            ok, msg = False, f"Impossible de lancer : {e}"
        self._say_mod(msg, ok)
        if ok:
            self._mod_text.clear()
        self._refresh()

    def _paint_modify(self, info: dict) -> None:
        from html import escape
        can = set(info.get("modifiable") or ())
        self._mod_box.setVisible(bool(can))
        if not can:
            return
        checked = self._mod_group.checkedButton()
        for key, b in self._mod_btns.items():
            b.setEnabled(key in can)
            b.setToolTip("" if key in can else "Pas encore produit")
        if checked is None or checked.property("target") not in can:
            self._mod_btns[next(k for k in self._api.MODIFY_TARGETS if k in can)].setChecked(True)
        self._mod_go.setEnabled(not info.get("running"))

        colours = {"done": C.GREEN, "partial": C.ACC2, "running": C.PRI, "failed": C.RED,
                   "stopped": C.ACC}
        rows = []
        for c in reversed(info.get("changes") or ()):
            st = c.get("status", "")
            mark = self._PROJ_STATES.get(st, ("·", ""))[0]
            what = self._api.MODIFY_TARGETS.get(c.get("target", ""), c.get("target", ""))
            note = (f"<br><span style='color:{C.TEXT_DIM}'>&nbsp;&nbsp;&nbsp;"
                    f"{escape(str(c['note'])[:180])}</span>" if c.get("note") else "")
            rows.append(f"<p style='margin:3px 0'><span style='color:{colours.get(st, C.TEXT_DIM)}'>"
                        f"{mark}</span> <span style='color:{C.TEXT_DIM}'>{self._when(c.get('at', ''))}"
                        f"</span> <b style='color:{C.TEXT}'>{escape(what)}</b> "
                        f"<span style='color:{C.TEXT_MED}'>— {escape(str(c.get('request', ''))[:160])}"
                        f"</span>{note}</p>")
        html = "".join(rows)
        if html != self._mod_hist.text():       # the timer ticks every 1.5 s: no needless redraw
            self._mod_hist.setText(html)
        self._mod_hist.setVisible(bool(rows))

    def _refresh(self) -> None:
        name = self._name.text().strip()
        try:
            info = self._api.follow(name) if name else {"exists": False}
            seen = self._api.lookup(name) if name else {}
            items = self._api.projects()
        except Exception as e:                  # noqa: BLE001 — a bad state file, not a crash
            print(f"[Direction] {e}")
            return
        self._fill_projects(items)
        for slug, b in self._proj_btns.items():
            b.setChecked(slug == seen.get("slug"))
        running = bool(info.get("running"))
        if not running:
            self._stop_sent = False
        if info.get("exists"):
            hint = ("Ce projet existe : REPRENDRE fait les étapes qui restent, sans rien refaire. "
                    "Un brief modifié vaut pour la suite ; pour changer ce qui est déjà produit, "
                    "MODIFIER CE PROJET, plus bas. Brief vide : celui enregistré est gardé.")
        else:
            found = [what for what, key in (("un dossier Scrum", "scrum"),
                                            ("un projet de code", "project")) if seen.get(key)]
            hint = (f"Il existe déjà {' et '.join(found)} à ce nom : Jarvis le reprend au lieu "
                    f"d'en créer un autre." if found else "")
        self._hint.setText(hint)
        self._hint.setVisible(bool(hint))
        self._go.setText("REPRENDRE" if info.get("exists") else "LANCER LA CONCEPTION")
        self._go.setEnabled(not running)
        self._stop.setEnabled(running and not self._stop_sent)
        self._follow_box.setVisible(bool(info.get("exists")))
        if info.get("exists"):
            self._paint_follow(info)

    def _paint_follow(self, info: dict) -> None:
        from html import escape
        status = info.get("status", "")
        title, colour = {
            "running": ("⟳  EN COURS", C.PRI), "done": ("✓  TERMINÉ", C.GREEN),
            "partial": ("~  TERMINÉ, AVEC DES ÉTAPES PARTIELLES", C.ACC2),
            "stopped": ("ARRÊTÉ", C.ACC), "failed": ("✕  ÉCHEC", C.RED),
        }.get(status, ("", C.TEXT_MED))
        if status == "running" and info.get("current"):
            title += f" — {info['current']}"
        elif info.get("note"):
            title += f" — {info['note']}"
        self._status_lbl.setText(title)
        self._status_lbl.setStyleSheet(f"color: {colour}; background: transparent;")

        colours = {"done": C.GREEN, "partial": C.ACC2, "failed": C.RED, "running": C.PRI}
        marks = {"done": "✓", "partial": "~", "failed": "✕", "running": "⟳"}
        blocks = []
        for ph in info.get("phases") or ():
            if not ph["on"] and not ph["done"]:
                continue
            steps = "&nbsp;&nbsp; ".join(
                f"<span style='color:{colours.get(st, C.TEXT_DIM)}'>"
                f"{marks.get(st, '·')}&nbsp;{escape(step)}</span>"
                for step, st in ph["steps"])
            note = (f"<br><span style='color:{C.TEXT_DIM}'>{escape(ph['note'])}</span>"
                    if ph["note"] else "")
            blocks.append(f"<p style='margin:4px 0'><b style='color:{C.TEXT}'>"
                          f"{escape(ph['label'])}</b> <span style='color:{C.TEXT_DIM}'>"
                          f"{ph['done']}/{len(ph['steps'])}</span><br>{steps}{note}</p>")
        self._track.setText("".join(blocks))
        found = info.get("outputs") or {}
        for key, b in self._out_btns.items():
            b.setEnabled(key in found)
        self._paint_modify(info)

    def showEvent(self, e):
        super().showEvent(e)
        self._refresh()
        self._timer.start()

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)


# ── Graphe mémoire ───────────────────────────────────────────────────────────
# A page of the window: every saved conversation is a block (memory/
# memory_graph.py), and the user links blocks by hand — drag from one of the
# points on a block's sides onto another block. A block takes any number of
# links, and a message says who was just linked to whom.

_GB_W, _GB_H = 232.0, 112.0      # a block, in scene units
_GB_PORT     = 5.5               # radius of a connection point
# The four connection points: where they sit (fractions of the block's size)
# and the way a link leaves them.
_GB_PORTS    = ((0.5, 0.0, 0.0, -1.0), (1.0, 0.5, 1.0, 0.0),
                (0.5, 1.0, 0.0, 1.0), (0.0, 0.5, -1.0, 0.0))
_MONTHS_FR   = ("JANV", "FÉVR", "MARS", "AVR", "MAI", "JUIN", "JUIL", "AOÛT",
                "SEPT", "OCT", "NOV", "DÉC")


def _fr_date(block: dict) -> str:
    """'2026-11-27' and '14:32' → '27 NOV 2026 · 14:32'."""
    try:
        y, m, d = (int(x) for x in str(block.get("date", "")).split("-"))
        text = f"{d} {_MONTHS_FR[m - 1]} {y}"
    except Exception:
        text = str(block.get("date", "")) or "—"
    return f"{text} · {block['time']}" if block.get("time") else text


def _short(text: str, n: int = 34) -> str:
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def _wrap_lines(fm: QFontMetricsF, text: str, width: float, max_lines: int) -> list[str]:
    """`text` in at most `max_lines` lines of `width`; the last one ends in
    … when the text goes on."""
    words, lines, start = text.split(), [], 0
    for i in range(2, len(words) + 1):
        if fm.horizontalAdvance(" ".join(words[start:i])) > width:
            if len(lines) == max_lines - 1:
                break
            lines.append(" ".join(words[start:i - 1]))
            start = i - 1
    rest = " ".join(words[start:])
    if rest:
        lines.append(fm.elidedText(rest, Qt.TextElideMode.ElideRight, width))
    return lines


def _wire_controls(p1: QPointF, port1: int, p2: QPointF,
                   port2: int = -1) -> tuple[QPointF, QPointF]:
    """The two control points of a link's curve. It leaves each point square
    to its side, like a cable, and bends more the further apart the points
    are. Without `port2` it ends on the pointer, while a link is drawn."""
    d = max(36.0, min(150.0, QLineF(p1, p2).length() * 0.42))
    _fx, _fy, nx, ny = _GB_PORTS[port1]
    c1 = QPointF(p1.x() + nx * d, p1.y() + ny * d)
    c2 = p2
    if port2 >= 0:
        _fx, _fy, nx, ny = _GB_PORTS[port2]
        c2 = QPointF(p2.x() + nx * d, p2.y() + ny * d)
    return c1, c2


def _wire(p1: QPointF, port1: int, p2: QPointF, port2: int = -1) -> QPainterPath:
    c1, c2 = _wire_controls(p1, port1, p2, port2)
    path = QPainterPath(p1)
    path.cubicTo(c1, c2, p2)
    return path


def _bezier_points(p1: QPointF, c1: QPointF, c2: QPointF, p2: QPointF,
                   steps: int = 12) -> list[tuple[float, float]]:
    """steps + 1 points along a cubic curve — what a link is measured with:
    computed here, QPainterPath.pointAtPercent is far too slow for it."""
    pts = []
    for k in range(steps + 1):
        t = k / steps
        u = 1.0 - t
        a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
        pts.append((a * p1.x() + b * c1.x() + c * c2.x() + d * p2.x(),
                    a * p1.y() + b * c1.y() + c * c2.y() + d * p2.y()))
    return pts


def _spread(pos, pairs: list[tuple[int, int]], iterations: int = 220):
    """One group of linked blocks: links pull, blocks push each other away
    (Fruchterman–Reingold), then any two that still overlap are moved apart.
    `pos` is an (n, 2) numpy array of centres, changed in place."""
    import numpy as np
    n, k, heat = len(pos), 300.0, 120.0
    a = np.array([i for i, _j in pairs], dtype=int)
    b = np.array([j for _i, j in pairs], dtype=int)
    for _ in range(iterations if n > 1 else 0):
        delta = pos[:, None, :] - pos[None, :, :]
        disp = (delta * (k * k / ((delta ** 2).sum(-1) + 1.0))[:, :, None]).sum(1)
        d = pos[a] - pos[b]
        pull = d * np.sqrt((d ** 2).sum(-1, keepdims=True)) / k
        np.add.at(disp, a, -pull)
        np.add.at(disp, b, pull)
        disp -= (pos - pos.mean(0)) * 0.05
        length = np.sqrt((disp ** 2).sum(-1, keepdims=True)) + 0.01
        pos += disp / length * np.minimum(length, heat)
        heat = max(3.0, heat * 0.975)
    gx, gy = _GB_W + 50.0, _GB_H + 40.0          # blocks are boxes, not points
    for _ in range(80):
        moved = False
        for i in range(n):
            for j in range(i + 1, n):
                dx, dy = pos[j] - pos[i]
                ox, oy = gx - abs(dx), gy - abs(dy)
                if ox > 0 and oy > 0:
                    moved = True
                    axis, gap, sign = (0, ox, dx) if ox < oy else (1, oy, dy)
                    shift = gap / 2 * (1 if sign >= 0 else -1)
                    pos[i, axis] -= shift
                    pos[j, axis] += shift
        if not moved:
            break


def _arrange_layout(centres: list[tuple[float, float]],
                    pairs: list[tuple[int, int]]) -> list[tuple[float, float]]:
    """Where the blocks go when the page arranges them. Each group of linked
    blocks is laid out on its own (_spread); the groups, largest first, then
    the blocks with no link, are put side by side in rows, from where the
    graph is now. Centres in, centres out."""
    import numpy as np
    n = len(centres)
    group = list(range(n))                       # union–find: one id per group

    def root(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for i, j in pairs:
        group[root(i)] = root(j)
    members: dict[int, list[int]] = {}
    for i in range(n):
        members.setdefault(root(i), []).append(i)
    groups = sorted(members.values(), key=lambda m: (-len(m), m[0]))

    start = np.array(centres, dtype=float)
    out = start.copy()
    rng = np.random.default_rng(7)
    x0, y0 = start.min(0)
    x, y, row_h, gap = x0, y0, 0.0, 70.0
    row_w = max(3 * (_GB_W + 50.0), 900.0)
    for m in groups:
        local = {i: n_ for n_, i in enumerate(m)}
        pos = start[m] + rng.normal(0.0, 1.0, (len(m), 2))   # two blocks on one spot
        _spread(pos, [(local[i], local[j]) for i, j in pairs if i in local])
        pos -= pos.min(0)
        w, h = pos.max(0) + (_GB_W, _GB_H)
        if x > x0 and x - x0 + w > max(row_w, w):  # no room left on this row
            x, y, row_h = x0, y + row_h + gap, 0.0
        out[m] = pos + (x, y)
        x += w + gap
        row_h = max(row_h, h)
    return [(float(cx), float(cy)) for cx, cy in out]


class _GraphBlock(QGraphicsObject):
    """One saved conversation: its date, its title, the start of its summary
    and how many links it has. The point in the middle of each side is where
    a link is drawn from; anywhere else, the block is moved."""

    _F: dict | None = None               # fonts and their metrics, made once
    _SHAPE: QPainterPath | None = None   # the same for every block

    def __init__(self, data: dict):
        super().__init__()
        self.data = data
        self.id = data["id"]
        self.edges: list[_GraphEdge] = []
        self._hover = False
        self._hot_port = -1
        self._linking = False            # this press draws a link, it does not move
        self._moved = False
        self.current = False             # the conversation going on (set_current)
        self.group: _GraphGroup | None = None   # the frame it is in (#21)
        self.hints: list[_HintEdge] = []        # the links suggested for it (#20)
        self._text_key = None            # the title and summary _lines were cut for
        self._lines: tuple[list[str], list[str]] = ([], [])
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                      | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
                      | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setZValue(2)
        # Painted once into a pixmap, then only copied, until update() says
        # it changed: hovering one block repaints the page, not every text.
        self.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)

    @classmethod
    def _fonts(cls) -> dict:
        if cls._F is None:                       # made once a QApplication exists
            date = _display(7, QFont.Weight.DemiBold)
            date.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
            title, text = _display(11, QFont.Weight.Bold), _font(8)
            cls._F = {"date": date, "title": title, "text": text, "date_fm": QFontMetricsF(date),
                      "title_fm": QFontMetricsF(title), "text_fm": QFontMetricsF(text)}
        return cls._F

    def _text_lines(self) -> tuple[list[str], list[str]]:
        """The title in two lines at most, and as much of the summary as fits
        under it — cut again only when either changes, not on every paint."""
        key = (self.title, self.data.get("summary", ""))
        if key != self._text_key:
            f = self._fonts()
            w = _GB_W - 32.0
            title = _wrap_lines(f["title_fm"], key[0], w, 2)
            top = 30.0 + len(title) * (f["title_fm"].height() - 1) + 3
            room = max(1, int((_GB_H - 10 - top) // f["text_fm"].height()))
            self._lines = (title, _wrap_lines(f["text_fm"], key[1], w, room))
            self._text_key = key
        return self._lines

    @property
    def title(self) -> str:
        return self.data.get("title") or "Sans titre"

    @property
    def is_fact(self) -> bool:
        """A fact Jarvis saved, rather than a saved conversation."""
        return self.data.get("kind") == "fact"

    def caption(self) -> str:
        """The small line on top: the date, and the field for a fact."""
        if self.is_fact:
            return f"{_fr_date(self.data)} · {self.data.get('field', '').upper()}"
        return _fr_date(self.data)

    def port(self, i: int) -> QPointF:
        fx, fy, _nx, _ny = _GB_PORTS[i]
        return QPointF(fx * _GB_W, fy * _GB_H)

    def port_scene(self, i: int) -> QPointF:
        return self.mapToScene(self.port(i))

    def port_at(self, pos: QPointF) -> int:
        """The connection point under `pos` (the block's coordinates), or -1."""
        for i in range(4):
            if QLineF(pos, self.port(i)).length() <= _GB_PORT + 6:
                return i
        return -1

    def boundingRect(self) -> QRectF:
        m = _GB_PORT + 8.0
        return QRectF(-m, -m, _GB_W + 2 * m, _GB_H + 2 * m)

    def shape(self) -> QPainterPath:
        """The block and the four points, which stick out of it."""
        if _GraphBlock._SHAPE is None:
            shape = QPainterPath()
            shape.addRoundedRect(QRectF(0, 0, _GB_W, _GB_H), 8, 8)
            for i in range(4):
                dot = QPainterPath()
                dot.addEllipse(self.port(i), _GB_PORT + 6, _GB_PORT + 6)
                shape = shape.united(dot)
            _GraphBlock._SHAPE = shape
        return _GraphBlock._SHAPE

    def paint(self, p: QPainter, _option=None, _widget=None) -> None:
        sc = self.scene()
        graph = sc if isinstance(sc, _GraphScene) else None
        target = graph is not None and graph.drop_target is self
        linking = graph is not None and graph.linking is not None
        sel = self.isSelected()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(0, 0, _GB_W, _GB_H)
        glow = C.GREEN if target else C.PRI if sel else ""
        if glow:
            p.setBrush(Qt.BrushStyle.NoBrush)
            for width, alpha in ((10.0, 20), (5.0, 45)):
                p.setPen(QPen(qcol(glow, alpha), width))
                p.drawRoundedRect(r, 9, 9)
        g = QLinearGradient(0, 0, 0, _GB_H)
        g.setColorAt(0.0, qcol(C.PANEL2))
        g.setColorAt(1.0, qcol(C.PANEL))
        p.setBrush(QBrush(g))
        edge = glow or (C.GREEN if self.current else C.PRI_DIM if self._hover else C.BORDER_B)
        p.setPen(QPen(qcol(edge), 1.3 if glow or self.current else 1.0))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        # The strip down the left side says what kind of memory it is: the
        # second accent for a fact, the accent for a conversation — green for
        # the conversation going on.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcol(C.GREEN if self.current else C.PURPLE if self.is_fact else C.PRI,
                        220 if sel or self.current else 130))
        p.drawRoundedRect(QRectF(0.5, 18, 3, _GB_H - 36), 1.5, 1.5)

        f = self._fonts()
        if self.current:
            # A tab on its top edge, left of the middle connection point.
            tag = "EN COURS"
            pill = QRectF(14, -7, f["date_fm"].horizontalAdvance(tag) + 14, 14)
            p.setBrush(qcol(C.GREEN))
            p.drawRoundedRect(pill, 7, 7)
            p.setFont(f["date"])
            p.setPen(qcol(C.BG))
            p.drawText(pill, Qt.AlignmentFlag.AlignCenter, tag)
        x, w = 16.0, _GB_W - 32.0
        p.setFont(f["date"])
        p.setPen(qcol(C.TEXT_DIM))
        row = QRectF(x, 10, w, 14)
        p.drawText(row, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self.caption())
        n = len(self.edges)
        if n:
            p.setPen(qcol(C.PRI))
            p.drawText(row, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"{n} LIEN{'S' if n > 1 else ''}")
        title, summary = self._text_lines()
        y = 30.0
        fm = f["title_fm"]
        p.setFont(f["title"])
        p.setPen(qcol(C.WHITE))
        for line in title:
            p.drawText(QPointF(x, y + fm.ascent()), line)
            y += fm.height() - 1
        fm = f["text_fm"]
        y += 3
        p.setFont(f["text"])
        p.setPen(qcol(C.TEXT_MED))
        for line in summary:
            p.drawText(QPointF(x, y + fm.ascent()), line)
            y += fm.height()

        # The connection points: a ring where a link can start, filled where
        # one is attached, a faint dot otherwise.
        used = {e.port_of(self) for e in self.edges}
        shown = self._hover or sel or linking
        for i in range(4):
            c = self.port(i)
            hot = i == self._hot_port
            if hot or shown or i in used:
                p.setPen(QPen(qcol(C.PRI if (hot or i in used) else C.PRI_DIM), 1.4))
                p.setBrush(qcol(C.PRI if hot else C.PANEL))
                rad = _GB_PORT + (1.5 if hot else 0.0)
                p.drawEllipse(c, rad, rad)
                if i in used and not hot:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(qcol(C.PRI))
                    p.drawEllipse(c, 2.4, 2.4)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcol(C.BORDER_B))
                p.drawEllipse(c, 2.2, 2.2)

    # ── Pointer ──
    def hoverEnterEvent(self, e):
        self._hover = True
        if isinstance(self.scene(), _GraphScene):
            self.scene().set_hover(self.id)
        self.update()                            # its edge and its points light up
        super().hoverEnterEvent(e)

    def hoverMoveEvent(self, e):
        i = self.port_at(e.pos())
        if i != self._hot_port:
            self._hot_port = i
            self.setCursor(Qt.CursorShape.CrossCursor if i >= 0
                           else Qt.CursorShape.OpenHandCursor)
            self.setToolTip("Glisse ce point jusqu'à un autre bloc pour les relier"
                            if i >= 0 else "")
            self.update()
        super().hoverMoveEvent(e)

    def hoverLeaveEvent(self, e):
        self._hover = False
        self._hot_port = -1
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if isinstance(self.scene(), _GraphScene):
            self.scene().set_hover(None)
        self.update()
        super().hoverLeaveEvent(e)

    def mousePressEvent(self, e):
        i = self.port_at(e.pos())
        if e.button() == Qt.MouseButton.LeftButton and i >= 0:
            self._linking = True
            self.scene().begin_link(self, i)
            e.accept()
            return
        self._moved = False
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._linking:
            self.scene().drag_link(e.scenePos())
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._linking:
            self._linking = False
            self.scene().end_link()
            return
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(e)
        if self._moved:
            self._moved = False
            self.scene().moved.emit()
        elif e.button() == Qt.MouseButton.LeftButton:
            self.scene().block_clicked.emit(self.id)     # clicked, not dragged

    def mouseDoubleClickEvent(self, e):
        if self.port_at(e.pos()) < 0:
            self.scene().open_block.emit(self.id)
        e.accept()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self._moved = True
            sc = self.scene()
            if not (isinstance(sc, _GraphScene) and sc.batch):   # a group refreshes once
                for edge in [*self.edges, *self.hints]:
                    edge.refresh()
        return super().itemChange(change, value)


def _shown_end(block: _GraphBlock):
    """Where a link to `block` is drawn: the block, or its group when the
    group is collapsed (#21) — the link then ends on the group."""
    g = block.group
    return g if g is not None and g.collapsed else block


class _GraphEdge(QGraphicsPathItem):
    """A link between two blocks: a curve of light between their two nearest
    points. Hovered or clicked, it shows a ✕ in its middle that undoes it."""

    def __init__(self, a: _GraphBlock, b: _GraphBlock):
        super().__init__()
        self.a, self.b = a, b
        self.pa = self.pb = 0
        self._hover = False
        self._shape = QPainterPath()
        self._mid_pt = QPointF()
        a.edges.append(self)
        b.edges.append(self)
        self.setZValue(1)
        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # Its curve is made by refresh(), once it is in the scene and can see
        # the blocks it must go round.

    def other(self, block: _GraphBlock) -> _GraphBlock:
        return self.b if block is self.a else self.a

    def port_of(self, block: _GraphBlock) -> int:
        return self.pa if block is self.a else self.pb

    def refresh(self) -> None:
        """Follow the blocks: the pair of points whose curve is shortest
        without passing under another block — a link drawn under a block
        would look like two links through it. A link inside one collapsed
        group is hidden; one leaving it starts from the group."""
        sc = self.scene()
        A, B = _shown_end(self.a), _shown_end(self.b)
        if A is B:
            self.hide()
            return
        self.show()
        span = A.sceneBoundingRect().united(B.sceneBoundingRect()).adjusted(
            -160, -160, 160, 160)
        others = []                              # the blocks the curve could cross
        for item in (sc.items(span) if sc is not None else []):
            if (isinstance(item, _GraphBlock) and item is not A and item is not B
                    and item.isVisible()):
                r = item.sceneBoundingRect().adjusted(6, 6, -6, -6)
                others.append((r.left(), r.top(), r.right(), r.bottom()))
        ports_a = [A.port_scene(i) for i in range(4)]
        ports_b = [B.port_scene(j) for j in range(4)]
        best = None
        for i, p1 in enumerate(ports_a):
            for j, p2 in enumerate(ports_b):
                c1, c2 = _wire_controls(p1, i, p2, j)
                pts = _bezier_points(p1, c1, c2, p2)
                cost = sum(math.dist(pts[k], pts[k + 1]) for k in range(len(pts) - 1))
                for x, y in pts[1:-1]:
                    for x0, y0, x1, y1 in others:
                        if x0 <= x <= x1 and y0 <= y <= y1:
                            cost += 400
                if best is None or cost < best[0]:
                    best = (cost, i, j, c1, c2)
        _cost, pa, pb, c1, c2 = best
        changed = (pa, pb) != (self.pa, self.pb)
        self.pa, self.pb = pa, pb
        path = QPainterPath(ports_a[pa])
        path.cubicTo(c1, c2, ports_b[pb])
        self.setPath(path)
        self._mid_pt = QPointF(*_bezier_points(ports_a[pa], c1, c2, ports_b[pb], 2)[1])
        # Wide enough to take the ✕ in the middle as well: a union of paths
        # would cost far more, on every move of a block.
        stroke = QPainterPathStroker()
        stroke.setWidth(20)
        self._shape = stroke.createStroke(path)
        self.setToolTip(f"« {self.a.title} »  ⟷  « {self.b.title} »\n"
                        f"Clic puis ✕ (ou Suppr) pour défaire ce lien")
        if changed:                              # the blocks show which points are used
            self.a.update()
            self.b.update()

    def _mid(self) -> QPointF:
        return self._mid_pt

    def boundingRect(self) -> QRectF:
        return self.path().boundingRect().adjusted(-14, -14, 14, 14)

    def shape(self) -> QPainterPath:
        return self._shape

    def hoverEnterEvent(self, e):
        self._hover = True
        self.update()
        super().hoverEnterEvent(e)

    def hoverLeaveEvent(self, e):
        self._hover = False
        self.update()
        super().hoverLeaveEvent(e)

    def mousePressEvent(self, e):
        if (e.button() == Qt.MouseButton.LeftButton and (self._hover or self.isSelected())
                and QLineF(e.scenePos(), self._mid()).length() <= 11):
            self.scene().unlink_asked.emit(self.a.id, self.b.id)
            e.accept()
            return
        super().mousePressEvent(e)

    def paint(self, p: QPainter, _option=None, _widget=None) -> None:
        sc = self.scene()
        graph = sc if isinstance(sc, _GraphScene) else None
        lit = graph is not None and graph.lit is not None
        on = lit and graph.focus_key in (self.a.id, self.b.id)
        active = self._hover or self.isSelected() or on
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if lit and not on:
            p.setOpacity(0.22)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if active:                               # the glow only where the eye is: it is
            halo = QPen(qcol(C.PRI, 55), 8.0)    # the costly half of drawing a link
            halo.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(halo)
            p.drawPath(self.path())
        p.setPen(QPen(qcol(C.WHITE if self.isSelected() else C.PRI, 240 if active else 175),
                      2.0 if active else 1.5))
        p.drawPath(self.path())
        if self._hover or self.isSelected():
            m, k = self._mid(), 3.6
            p.setPen(QPen(qcol(C.MUTED_C), 1.4))
            p.setBrush(qcol(C.PANEL))
            p.drawEllipse(m, 9.0, 9.0)
            p.drawLine(QPointF(m.x() - k, m.y() - k), QPointF(m.x() + k, m.y() + k))
            p.drawLine(QPointF(m.x() - k, m.y() + k), QPointF(m.x() + k, m.y() - k))


class _GraphGroup(QGraphicsObject):
    """A named, coloured frame round blocks (AMELIORATIONS #21), behind them.

    Dragged by its title bar or its edge, it takes its blocks along; the grip
    in its bottom-right corner resizes it; ▾ collapses it into one block that
    shows its name and how many memories it holds, and the links of its
    blocks then end on it. Inside the frame, the background still pans the
    view: only the bar, the edge and the grip belong to the frame."""

    _HEAD = 30.0          # the title bar
    _EDGE = 7.0           # the band along the edge that drags the frame
    _GRIP = 18.0
    _BTN = 20.0

    def __init__(self, data: dict):
        super().__init__()
        self.data = data
        self.id = data["id"]
        self.members: list[_GraphBlock] = []
        self.collapsed = False
        x, y, self.w, self.h = data["rect"]
        self.edges: list = []            # a collapsed group draws like a block: no links of its own
        self._resizing: tuple[QPointF, float, float] | None = None
        self._moved = False
        self._hover = False
        self._dragging = False           # held by the mouse: suggestions wait (itemChange)
        self._stale: set = set()         # the suggestions hidden while it is dragged
        self.setPos(x, y)
        self._last = QPointF(x, y)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                      | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setAcceptHoverEvents(True)
        self.setZValue(-10)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    # ── What it is ──
    @property
    def name(self) -> str:
        return self.data.get("name") or "Groupe"

    title = name                          # what a link's tooltip reads

    @property
    def colour(self) -> str:
        """Its colour, read from C at paint time: it follows the theme."""
        return getattr(C, self.data.get("color", "PRI"), C.PRI)

    def frame(self) -> QRectF:
        return QRectF(0, 0, _GB_W, _GB_H) if self.collapsed else QRectF(0, 0, self.w, self.h)

    def scene_frame(self) -> QRectF:
        return self.frame().translated(self.pos())

    def _button(self) -> QRectF:
        r = self.frame()
        return QRectF(r.right() - self._BTN - 8, 6 if not self.collapsed else 8, self._BTN, self._BTN)

    def _grip(self) -> QRectF:
        return QRectF(self.w - self._GRIP, self.h - self._GRIP, self._GRIP, self._GRIP)

    # A collapsed group stands for its blocks: links end on its points.
    def port(self, i: int) -> QPointF:
        fx, fy, _nx, _ny = _GB_PORTS[i]
        return QPointF(fx * _GB_W, fy * _GB_H)

    def port_scene(self, i: int) -> QPointF:
        return self.mapToScene(self.port(i))

    def boundingRect(self) -> QRectF:
        return self.frame().adjusted(-4, -8, 4, 4)

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        if self.collapsed:
            path.addRoundedRect(self.frame(), 8, 8)
            return path
        r = self.frame()
        path.addRect(QRectF(0, 0, r.width(), self._HEAD))
        e = self._EDGE
        for band in (QRectF(0, 0, e, r.height()), QRectF(r.width() - e, 0, e, r.height()),
                     QRectF(0, r.height() - e, r.width(), e)):
            path.addRect(band)
        path.addRect(self._grip())
        return path

    def set_size(self, w: float, h: float) -> None:
        self.prepareGeometryChange()
        self.w, self.h = max(200.0, w), max(120.0, h)
        self.update()

    def set_collapsed(self, collapsed: bool) -> None:
        """Fold into one block, or open again: its blocks hide or show, and
        their links follow."""
        self.prepareGeometryChange()
        self.collapsed = collapsed
        self.setZValue(2 if collapsed else -10)
        for m in self.members:
            m.setVisible(not collapsed)
        for m in self.members:
            for e in [*m.edges, *m.hints]:
                e.refresh()
        self.update()

    # ── Drawing ──
    def paint(self, p: QPainter, _option=None, _widget=None) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = self.colour
        f = _GraphBlock._fonts()
        n = len(self.members)
        if self.collapsed:
            r = self.frame()
            # A second card peeks out behind: it holds several memories.
            p.setPen(QPen(qcol(col, 90), 1.0))
            p.setBrush(qcol(C.PANEL))
            p.drawRoundedRect(r.adjusted(8, -6, -8, -6), 7, 7)
            g = QLinearGradient(0, 0, 0, _GB_H)
            g.setColorAt(0.0, qcol(C.PANEL2))
            g.setColorAt(1.0, qcol(C.PANEL))
            p.setBrush(QBrush(g))
            p.setPen(QPen(qcol(col, 230 if self._hover else 170), 1.4))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcol(col, 220))
            p.drawRoundedRect(QRectF(0.5, 18, 3, _GB_H - 36), 1.5, 1.5)
            p.setFont(f["date"])
            p.setPen(qcol(C.TEXT_DIM))
            p.drawText(QRectF(16, 10, _GB_W - 60, 14),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       f"GROUPE · {n} SOUVENIR{'S' if n > 1 else ''}")
            p.setFont(f["title"])
            p.setPen(qcol(C.WHITE))
            lines = _wrap_lines(f["title_fm"], self.name, _GB_W - 32, 2)
            y = 34.0
            for line in lines:
                p.drawText(QPointF(16, y + f["title_fm"].ascent()), line)
                y += f["title_fm"].height() - 1
            self._paint_button(p, "▸", col)
            return
        r = self.frame()
        p.setBrush(qcol(col, 20))
        p.setPen(QPen(qcol(col, 210 if self._hover else 140), 1.2))
        p.drawRoundedRect(r.adjusted(0.6, 0.6, -0.6, -0.6), 12, 12)
        # The title bar: a wash a shade stronger, the name, the count.
        bar = QPainterPath()
        bar.addRoundedRect(QRectF(0.6, 0.6, r.width() - 1.2, self._HEAD), 12, 12)
        bar.addRect(QRectF(0.6, self._HEAD / 2, r.width() - 1.2, self._HEAD / 2))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcol(col, 38))
        p.drawPath(bar.simplified())
        p.setFont(f["title"])
        p.setPen(qcol(col))
        name = f["title_fm"].elidedText(self.name, Qt.TextElideMode.ElideRight, r.width() - 110)
        p.drawText(QPointF(14, 7 + f["title_fm"].ascent()), name)
        p.setFont(f["date"])
        p.setPen(qcol(C.TEXT_DIM))
        x = 14 + f["title_fm"].horizontalAdvance(name) + 10
        p.drawText(QPointF(x, 10 + f["date_fm"].ascent()), f"{n}")
        self._paint_button(p, "▾", col)
        # The grip: three short strokes across the corner.
        p.setPen(QPen(qcol(col, 170), 1.2))
        for k in (5, 9, 13):
            p.drawLine(QPointF(r.right() - k, r.bottom() - 3), QPointF(r.right() - 3, r.bottom() - k))

    def _paint_button(self, p: QPainter, glyph: str, col: str) -> None:
        b = self._button()
        p.setPen(QPen(qcol(col, 160), 1.0))
        p.setBrush(qcol(C.PANEL, 200))
        p.drawRoundedRect(b, 5, 5)
        p.setFont(_font(9, QFont.Weight.Bold))
        p.setPen(qcol(col))
        p.drawText(b, Qt.AlignmentFlag.AlignCenter, glyph)

    # ── Pointer ──
    def hoverEnterEvent(self, e):
        self._hover = True
        self.update()
        super().hoverEnterEvent(e)

    def hoverMoveEvent(self, e):
        if not self.collapsed and self._grip().contains(e.pos()):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif self._button().contains(e.pos()):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().hoverMoveEvent(e)

    def hoverLeaveEvent(self, e):
        self._hover = False
        self.update()
        super().hoverLeaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            e.ignore()                       # the right button opens the page's menu
            return
        if self._button().contains(e.pos()):
            self.scene().group_toggle.emit(self.id)
            e.accept()
            return
        if not self.collapsed and self._grip().contains(e.pos()):
            self._resizing = (e.scenePos(), self.w, self.h)
            e.accept()
            return
        self._moved = False
        self._dragging = True
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._resizing is not None:
            start, w, h = self._resizing
            d = e.scenePos() - start
            self.set_size(w + d.x(), h + d.y())
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._resizing is not None:
            self._resizing = None
            self.scene().group_changed.emit(self.id, True)
            return
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(e)
        self.end_drag()
        if self._moved:
            self._moved = False
            self.scene().group_changed.emit(self.id, False)

    def end_drag(self) -> None:
        """Let go: the suggestions hidden during the drag come back, placed."""
        self._dragging = False
        for hint in self._stale:
            if hint.scene() is not None:
                hint.refresh()
        self._stale.clear()

    def mouseDoubleClickEvent(self, e):
        if self.collapsed or e.pos().y() <= self._HEAD:
            self.scene().group_rename.emit(self.id)
        e.accept()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self._moved = True
            delta = self.pos() - self._last
            self._last = self.pos()
            sc = self.scene()
            if self.members and isinstance(sc, _GraphScene):
                # The blocks follow, then each link is drawn again once —
                # not once per block it touches. Suggestions are hints: while
                # the mouse holds the frame they hide, and come back on release
                # (they were most of the cost of a drag).
                sc.batch = True
                for m in self.members:
                    m.setPos(m.pos() + delta)
                sc.batch = False
                for e in {e for m in self.members for e in m.edges}:
                    e.refresh()
                hints = {h for m in self.members for h in m.hints}
                if self._dragging:
                    for h in hints - self._stale:
                        h.hide()
                    self._stale |= hints
                else:
                    for h in hints:
                        h.refresh()
        return super().itemChange(change, value)


class _HintEdge(QGraphicsPathItem):
    """A suggested link (AMELIORATIONS #20): dashed, in the second accent,
    with ✓ and ✕ in its middle. ✓ makes it a link, ✕ turns it down for good.
    It is never a link by itself, and recall_memory never follows it."""

    _R = 8.5               # radius of ✓ and ✕

    def __init__(self, a: _GraphBlock, b: _GraphBlock, score: float, words: tuple):
        super().__init__()
        self.a, self.b, self.score, self.words = a, b, score, words
        self._mid_pt = QPointF()
        self._hover = False
        self.near = False      # one of its blocks is hovered or selected: ✓ ✕ show
        self._shape = QPainterPath()
        a.hints.append(self)
        b.hints.append(self)
        self.setZValue(0.5)
        # A dashed curve is costly to draw: painted once into a picture, then
        # copied, until it moves or is hovered.
        self.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        common = ", ".join(words) if words else "—"
        self.setToolTip(f"Suggestion : « {a.title} »  ⟷  « {b.title} »\n"
                        f"En commun : {common}\n✓ relier  ·  ✕ ne plus proposer")

    def _yes(self) -> QPointF:
        return QPointF(self._mid_pt.x() - self._R - 2, self._mid_pt.y())

    def _no(self) -> QPointF:
        return QPointF(self._mid_pt.x() + self._R + 2, self._mid_pt.y())

    def refresh(self) -> None:
        """The nearest two points, without going round the other blocks: a
        suggestion is a hint, it costs less than a link. Hidden when either
        block is folded into a group."""
        if not (self.a.isVisible() and self.b.isVisible()):
            self.hide()
            return
        self.show()
        pa, pb, best = 0, 0, None
        for i in range(4):
            for j in range(4):
                d = QLineF(self.a.port_scene(i), self.b.port_scene(j)).length()
                if best is None or d < best:
                    pa, pb, best = i, j, d
        p1, p2 = self.a.port_scene(pa), self.b.port_scene(pb)
        c1, c2 = _wire_controls(p1, pa, p2, pb)
        path = QPainterPath(p1)
        path.cubicTo(c1, c2, p2)
        self.setPath(path)
        self._mid_pt = QPointF(*_bezier_points(p1, c1, c2, p2, 2)[1])
        stroke = QPainterPathStroker()
        stroke.setWidth(14)
        shape = stroke.createStroke(path)
        shape.addEllipse(self._yes(), self._R + 3, self._R + 3)
        shape.addEllipse(self._no(), self._R + 3, self._R + 3)
        self._shape = shape

    def boundingRect(self) -> QRectF:
        return self.path().boundingRect().adjusted(-24, -14, 24, 14)

    def shape(self) -> QPainterPath:
        return self._shape

    def hoverEnterEvent(self, e):
        self._hover = True
        self.update()
        super().hoverEnterEvent(e)

    def hoverLeaveEvent(self, e):
        self._hover = False
        self.update()
        super().hoverLeaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and (self._hover or self.near):
            for spot, yes in ((self._yes(), True), (self._no(), False)):
                if QLineF(e.scenePos(), spot).length() <= self._R + 2:
                    self.scene().hint_answered.emit(self.a.id, self.b.id, yes)
                    e.accept()
                    return
        e.ignore()

    def paint(self, p: QPainter, _option=None, _widget=None) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self._hover or self.near
        pen = QPen(qcol(C.PURPLE, 235 if on else 120), 1.8 if self._hover else 1.3,
                   Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(self.path())
        if not on:
            # Many suggestions at once must not bury the graph: ✓ and ✕ wait
            # for the pointer, on the suggestion or on one of its blocks.
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcol(C.PURPLE, 170))
            p.drawEllipse(self._mid_pt, 3.0, 3.0)
            return
        k = 3.2
        for spot, colour, yes in ((self._yes(), C.GREEN, True), (self._no(), C.MUTED_C, False)):
            p.setPen(QPen(qcol(colour, 255 if self._hover else 190), 1.3))
            p.setBrush(qcol(C.PANEL))
            p.drawEllipse(spot, self._R, self._R)
            x, y = spot.x(), spot.y()
            if yes:
                p.drawPolyline(QPolygonF([QPointF(x - k, y), QPointF(x - 0.8, y + k - 0.6),
                                          QPointF(x + k + 0.4, y - k + 0.4)]))
            else:
                p.drawLine(QPointF(x - k, y - k), QPointF(x + k, y + k))
                p.drawLine(QPointF(x - k, y + k), QPointF(x + k, y - k))


class _GraphScene(QGraphicsScene):
    """The blocks, their links and the link being drawn. It says what the
    user did through its signals; MemoryGraphPage writes it down."""

    link_made    = pyqtSignal(str, str)      # from the block dragged, onto the other
    unlink_asked = pyqtSignal(str, str)
    moved        = pyqtSignal()              # a block was dropped somewhere new
    open_block   = pyqtSignal(str)           # double-click: change its title
    block_clicked = pyqtSignal(str)          # pressed and let go without moving it
    group_changed = pyqtSignal(str, bool)    # a frame moved (False) or resized (True)
    group_toggle  = pyqtSignal(str)          # ▾ / ▸: collapse or open it
    group_rename  = pyqtSignal(str)          # double-click on its title
    hint_answered = pyqtSignal(str, str, bool)   # a suggestion: ✓ (True) or ✕

    def __init__(self, parent=None):
        super().__init__(parent)
        self.blocks: dict[str, _GraphBlock] = {}
        self.edges: list[_GraphEdge] = []
        self.groups: dict[str, _GraphGroup] = {}
        self.hints: list[_HintEdge] = []
        self.batch = False               # a group moves its blocks: links wait (itemChange)
        self.linking: tuple[_GraphBlock, int] | None = None
        self.drop_target: _GraphBlock | None = None
        # The block lit up with its neighbours (hovered, else selected), and
        # their ids; None when nothing is lit and every block is shown alike.
        self.focus_key: str | None = None
        self.lit: set[str] | None = None
        self._hover_id: str | None = None
        self._selected_id: str | None = None
        self._wire = QGraphicsPathItem()
        self._wire.setZValue(5)
        self._wire.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._wire.hide()
        self.addItem(self._wire)
        self.selectionChanged.connect(self._on_selection)

    # ── Contents ──
    def clear_graph(self) -> None:
        self.cancel_link()
        for item in [*self.hints, *self.edges, *self.blocks.values(), *self.groups.values()]:
            self.removeItem(item)
        self.hints.clear()
        self.edges.clear()
        self.blocks.clear()
        self.groups.clear()
        self._hover_id = self._selected_id = None
        self._relight()

    def add_block(self, block: _GraphBlock) -> None:
        self.blocks[block.id] = block
        self.addItem(block)

    # ── Groups (#21) ──
    def add_group(self, group: _GraphGroup, members: list[str]) -> None:
        self.groups[group.id] = group
        self.addItem(group)
        for bid in members:
            self.join(bid, group)

    def join(self, bid: str, group: _GraphGroup | None) -> None:
        """`bid` belongs to `group` now (None: to no group)."""
        block = self.blocks.get(bid)
        if block is None or block.group is group:
            return
        if block.group is not None:
            block.group.members.remove(block)
            block.group.update()
        block.group = group
        if group is not None:
            group.members.append(block)
            group.update()
            block.setVisible(not group.collapsed)

    def remove_group(self, gid: str) -> None:
        group = self.groups.pop(gid, None)
        if group is None:
            return
        if group.collapsed:
            group.set_collapsed(False)          # its blocks come back into view
        for block in list(group.members):
            block.group = None
        self.removeItem(group)

    def group_at(self, pos: QPointF, exclude: _GraphGroup | None = None) -> _GraphGroup | None:
        """The open frame whose inside holds `pos` — the smallest, if they overlap."""
        found = [g for g in self.groups.values()
                 if g is not exclude and not g.collapsed and g.scene_frame().contains(pos)]
        return min(found, key=lambda g: g.w * g.h, default=None)

    # ── Suggestions (#20) ──
    def set_hints(self, suggestions) -> None:
        """The suggested links to show now, in place of those before."""
        for h in self.hints:
            h.a.hints.remove(h)
            h.b.hints.remove(h)
            self.removeItem(h)
        self.hints.clear()
        for s in suggestions:
            a, b = self.blocks.get(s.a), self.blocks.get(s.b)
            if a is None or b is None or self.edge(s.a, s.b):
                continue
            hint = _HintEdge(a, b, s.score, s.words)
            self.hints.append(hint)
            self.addItem(hint)
            hint.refresh()
        self._relight()                          # those of the selected block show ✓ ✕

    def drop_hint(self, a: str, b: str) -> None:
        for h in [h for h in self.hints if {h.a.id, h.b.id} == {a, b}]:
            h.a.hints.remove(h)
            h.b.hints.remove(h)
            self.hints.remove(h)
            self.removeItem(h)

    def edge(self, a: str, b: str) -> _GraphEdge | None:
        return next((e for e in self.edges if {e.a.id, e.b.id} == {a, b}), None)

    def add_edge(self, a: str, b: str) -> None:
        if a in self.blocks and b in self.blocks and a != b and not self.edge(a, b):
            self.drop_hint(a, b)                 # a suggestion accepted becomes this link
            edge = _GraphEdge(self.blocks[a], self.blocks[b])
            self.edges.append(edge)
            self.addItem(edge)
            edge.refresh()
            edge.a.update()
            edge.b.update()
            self._relight()

    def remove_edge(self, a: str, b: str) -> None:
        edge = self.edge(a, b)
        if edge is None:
            return
        edge.a.edges.remove(edge)
        edge.b.edges.remove(edge)
        self.edges.remove(edge)
        self.removeItem(edge)
        edge.a.update()
        edge.b.update()
        self._relight()

    def remove_block(self, bid: str) -> None:
        block = self.blocks.get(bid)
        if block is None:
            return
        for edge in list(block.edges):
            self.remove_edge(edge.a.id, edge.b.id)
        for hint in list(block.hints):
            self.drop_hint(hint.a.id, hint.b.id)
        self.join(bid, None)
        del self.blocks[bid]
        if self._hover_id == bid:
            self._hover_id = None
        self.removeItem(block)
        self._relight()

    def selected_block(self) -> _GraphBlock | None:
        found = [i for i in self.selectedItems() if isinstance(i, _GraphBlock)]
        return found[0] if len(found) == 1 else None

    def blocks_rect(self) -> QRectF:
        rect = QRectF()
        for block in self.blocks.values():
            if block.isVisible():
                rect = rect.united(block.sceneBoundingRect())
        for group in self.groups.values():
            rect = rect.united(group.scene_frame())
        return rect

    # ── Who is lit ──
    def set_hover(self, bid: str | None) -> None:
        if bid != self._hover_id:
            self._hover_id = bid
            self._relight()

    def _on_selection(self) -> None:
        block = self.selected_block()
        self._selected_id = block.id if block else None
        self._relight()

    def _relight(self) -> None:
        """A block with links, hovered or selected, lights up with the blocks
        it is linked to; the rest fades. Nothing fades while a link is drawn."""
        key = None if self.linking else (self._hover_id or self._selected_id)
        block = self.blocks.get(key) if key else None
        if block is None or not block.edges:
            self.focus_key, self.lit = None, None
        else:
            self.focus_key = key
            self.lit = {key} | {e.other(block).id for e in block.edges}
        # The item's own opacity, not the painter's: a faded block keeps its
        # cached picture.
        for bid, b in self.blocks.items():
            b.setOpacity(0.35 if self.lit is not None and bid not in self.lit else 1.0)
        # The suggestions of the block under the pointer, or selected, show ✓ ✕.
        near = self._hover_id or self._selected_id
        for h in self.hints:
            now = near is not None and near in (h.a.id, h.b.id)
            if now != h.near:
                h.near = now
                h.update()
        self.update()

    def _repaint_blocks(self) -> None:
        """Every block painted again: their points show while a link is drawn."""
        for b in self.blocks.values():
            b.update()

    # ── Drawing a link ──
    def begin_link(self, block: _GraphBlock, port: int) -> None:
        self.linking = (block, port)
        self._wire.setPen(QPen(qcol(C.PRI), 1.8, Qt.PenStyle.DashLine))
        self._wire.setPath(QPainterPath(block.port_scene(port)))
        self._wire.show()
        self._relight()
        self._repaint_blocks()

    def drag_link(self, pos: QPointF) -> None:
        if self.linking is None:
            return
        src, port = self.linking
        target = next((i for i in self.items(pos)
                       if isinstance(i, _GraphBlock) and i is not src), None)
        if target is not self.drop_target:
            old, self.drop_target = self.drop_target, target
            for block in (old, target):
                if block is not None:
                    block.update()
        start = src.port_scene(port)
        if target is None:
            self._wire.setPath(_wire(start, port, pos))
        else:
            j = min(range(4), key=lambda j: QLineF(start, target.port_scene(j)).length())
            self._wire.setPath(_wire(start, port, target.port_scene(j), j))

    def end_link(self) -> None:
        if self.linking is None:
            return
        src, target = self.linking[0], self.drop_target
        self.cancel_link()
        if target is not None:
            self.link_made.emit(src.id, target.id)

    def cancel_link(self) -> None:
        was = self.linking is not None
        old = self.drop_target
        self.linking, self.drop_target = None, None
        self._wire.hide()
        if old is not None:
            old.update()
        self._relight()
        if was:
            self._repaint_blocks()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            if self.linking is not None:
                self.cancel_link()
            else:
                self.clearSelection()
            return
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            for edge in [i for i in self.selectedItems() if isinstance(i, _GraphEdge)]:
                self.unlink_asked.emit(edge.a.id, edge.b.id)
            return
        super().keyPressEvent(e)


class _GraphView(QGraphicsView):
    """The graph on a field of dots: drag the background to move around,
    the wheel to zoom; Maj + drag draws a lasso round blocks (#21), the right
    button asks the page for its menu."""

    _MIN_ZOOM, _MAX_ZOOM = 0.3, 1.8
    menu_asked = pyqtSignal(QPoint, QPointF)     # (where on screen, where in the graph)

    def mousePressEvent(self, e):
        if (e.button() == Qt.MouseButton.LeftButton
                and e.modifiers() & Qt.KeyboardModifier.ShiftModifier
                and self.itemAt(e.position().toPoint()) is None):
            self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        if self.dragMode() == QGraphicsView.DragMode.RubberBandDrag:
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

    def contextMenuEvent(self, e):
        self.menu_asked.emit(e.globalPos(), self.mapToScene(e.pos()))
        e.accept()

    def __init__(self, scene: _GraphScene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHints(QPainter.RenderHint.Antialiasing
                            | QPainter.RenderHint.TextAntialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        # The field of dots is drawn again only when the view moves or zooms.
        self.setCacheMode(QGraphicsView.CacheModeFlag.CacheBackground)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def drawBackground(self, p: QPainter, rect: QRectF) -> None:
        p.fillRect(rect, qcol(C.BG))
        step = 28.0
        while step * self.transform().m11() < 14:
            step *= 2
        dots = QPolygonF()
        y = math.floor(rect.top() / step) * step
        while y <= rect.bottom():
            x = math.floor(rect.left() / step) * step
            while x <= rect.right():
                dots.append(QPointF(x, y))
                x += step
            y += step
        pen = QPen(qcol(C.BORDER_B, 170), 1.8)
        pen.setCosmetic(True)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawPoints(dots)

    def wheelEvent(self, e):
        zoom = self.transform().m11()
        f = 1.0015 ** e.angleDelta().y()
        f = max(self._MIN_ZOOM / zoom, min(self._MAX_ZOOM / zoom, f))
        self.scale(f, f)

    def fit_all(self) -> None:
        """Every block in sight — never larger than life, never too small to read."""
        rect = self.scene().blocks_rect()
        self.resetTransform()
        if rect.isNull():
            self.centerOn(0, 0)
            return
        self.fitInView(rect.adjusted(-50, -50, 50, 50), Qt.AspectRatioMode.KeepAspectRatio)
        zoom = self.transform().m11()
        if not self._MIN_ZOOM <= zoom <= 1.0:
            self.resetTransform()
            if zoom < self._MIN_ZOOM:
                self.scale(self._MIN_ZOOM, self._MIN_ZOOM)
        self.centerOn(rect.center())


class _GraphToast(QFrame):
    """The message after each change — who is now linked to whom — at the
    bottom of the graph, for a few seconds."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("GraphToast")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 9, 16, 9)
        lay.setSpacing(10)
        self._icon = QLabel()
        lay.addWidget(self._icon, alignment=Qt.AlignmentFlag.AlignTop)
        self._text = QLabel()
        self._text.setFont(_font(9))
        self._text.setTextFormat(Qt.TextFormat.RichText)
        self._text.setWordWrap(True)
        lay.addWidget(self._text, stretch=1)
        self._fx = QGraphicsOpacityEffect(self)
        self._fx.setOpacity(0.0)
        self.setGraphicsEffect(self._fx)
        self._anim = QPropertyAnimation(self._fx, b"opacity", self)
        self._anim.setDuration(220)
        self._anim.finished.connect(self._faded)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(4200)
        self._timer.timeout.connect(lambda: self._fade_to(0.0))
        self.hide()

    def show_message(self, text: str, colour: str, icon: str = "graph") -> None:
        """`text` is rich text: names in it are already escaped and bold."""
        self.setStyleSheet(
            f"QFrame#GraphToast {{ background: {C.PANEL2}; border: 1px solid {colour}; "
            f"border-radius: 10px; }} QLabel {{ background: transparent; color: {C.TEXT_MED}; }}")
        self._icon.setPixmap(_icon_pixmap(icon, colour, 18))
        self._text.setText(text)
        self.place()
        self.show()
        self.raise_()
        self._fade_to(1.0)
        self._timer.start()

    def place(self) -> None:
        par = self.parentWidget()
        first = re.sub(r"<[^>]+>", "", self._text.text().split("<br>")[0])
        plain = QFontMetricsF(self._text.font()).horizontalAdvance(html.unescape(first))
        width = int(min(max(plain + 70, 260), 640, par.width() - 40))
        self.setFixedWidth(width)
        self.setFixedHeight(self.layout().heightForWidth(width) if
                            self.layout().hasHeightForWidth() else self.sizeHint().height())
        self.move((par.width() - width) // 2, par.height() - self.height() - 18)

    def _fade_to(self, value: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._fx.opacity())
        self._anim.setEndValue(value)
        self._anim.start()

    def _faded(self) -> None:
        if self._fx.opacity() <= 0.01:
            self.hide()


class _InlineEdit(QLineEdit):
    """A name typed in place: Entrée keeps it (returnPressed), Échap gives it
    up (cancelled). Échap is its own while it has the focus — the window's
    Échap would otherwise interrupt Jarvis instead."""

    cancelled = pyqtSignal()

    def event(self, e):
        if e.type() == QEvent.Type.ShortcutOverride and e.key() == Qt.Key.Key_Escape:
            e.accept()
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            return
        super().keyPressEvent(e)


def _mark_words(text: str, words: list[str], colour: str) -> str:
    """`text` as HTML, the `words` found in it (case and accents ignored) in
    bold and in `colour`."""
    from memory.memory_graph import fold_map
    folded, origin = fold_map(text)
    lit = [False] * len(text)
    for w in words:
        at = folded.find(w)
        while w and at >= 0:
            for k in range(at, min(at + len(w), len(origin))):
                lit[origin[k]] = True
            at = folded.find(w, at + len(w))
    out, start = [], 0
    for i in range(1, len(text) + 1):          # one piece per run of lit / unlit
        if i == len(text) or lit[i] != lit[start]:
            piece = html.escape(text[start:i])
            out.append(f"<b style='color:{colour}'>{piece}</b>" if lit[start] else piece)
            start = i
    return "".join(out)


class _HitRow(QFrame):
    """One thing the memory search found (#19): what and where it is, then
    the words round the match, the match lit. A click goes there."""

    clicked = pyqtSignal(object)        # the memory_graph.Hit

    def __init__(self, hit, words: list[str], assistant: str, parent=None):
        super().__init__(parent)
        self.hit = hit
        self.setObjectName("HitRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # Styled by the list holding the rows (STYLE below), once for all:
        # a style sheet per row made 60 rows take a fifth of a second.
        if hit.kind == "fact":
            tag, colour = "FAIT", C.PURPLE
        elif hit.where == "turn":
            tag, colour = ("VOUS" if hit.who == "you" else assistant.upper()), C.GREEN
        else:
            tag, colour = "CONVERSATION", C.PRI
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 7, 10, 8)
        lay.setSpacing(3)
        head = QLabel()
        head.setFont(_font(7, QFont.Weight.Bold))
        head.setTextFormat(Qt.TextFormat.RichText)
        date = _fr_date({"date": hit.date}) if hit.date else ""
        head.setText(f"<span style='color:{colour}'>{tag}</span>"
                     f"<span style='color:{C.TEXT_DIM}'>  ·  {html.escape(_short(hit.title, 38))}"
                     f"{'  ·  ' + date if date else ''}</span>")
        lay.addWidget(head)
        body = QLabel(_mark_words(hit.excerpt, words, C.WHITE))
        body.setTextFormat(Qt.TextFormat.RichText)
        body.setFont(_font(9))
        body.setWordWrap(True)
        lay.addWidget(body)
        for lbl in (head, body):
            lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    @staticmethod
    def style() -> str:
        """The rows' style sheet, set on the widget that holds them."""
        return f"""
            QFrame#HitRow {{ background: {C.PANEL2}; border: 1px solid {C.BORDER};
                border-radius: 6px; }}
            QFrame#HitRow:hover {{ background: {C.PRI_GHO}; border: 1px solid {C.PRI_DIM}; }}
            QFrame#HitRow QLabel {{ color: {C.TEXT_MED}; background: transparent; }}
        """

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.hit)
        super().mouseReleaseEvent(e)


class MemoryGraphPage(QWidget):
    """GRAPHE MÉMOIRE: what Jarvis remembers as blocks, linked by hand — each
    fact it saved, and each saved conversation.

    Drag from one of the points on a block's sides onto another block and
    the two are linked; a block takes as many links as you like, to and from
    any other. A message says who was linked to whom. A click on a block lists
    what it is linked to, on the right, where its title can be changed and it
    can be deleted. A click on a conversation also makes it the conversation
    going on (conversation_picked): the Conversation card shows what was said
    in it and Jarvis carries on from there; its block reads EN COURS.

    Every change is written at once (memory/memory_graph.json for links and
    places, long_term.json for a fact renamed or deleted), and recall_memory
    reads the links: asking Jarvis about one memory also brings back the ones
    linked to it. Both files are checked every second while the page is on
    screen: a fact Jarvis saves mid-conversation, or a conversation that ends,
    appears by itself, with a message."""

    back = pyqtSignal()
    message = pyqtSignal(str)           # one line for the activity log
    conversation_picked = pyqtSignal(str)   # a conversation clicked: carry it on
    # A sentence found by the search: (conversation, the sentence, the query)
    # — the window reopens it and shows the sentence in the Conversation card.
    turn_picked = pyqtSignal(str, str, str)
    my_data = pyqtSignal()              # MES DONNÉES clicked: the window opens the panel
    _search_done = pyqtSignal(int, object)  # (search number, hits) from the worker
    _hints_done = pyqtSignal(int, object)   # (computation number, suggestions) — #20

    _PANEL_W = 292
    _PANEL_PAD = 14
    _RESULTS_W = 340

    def __init__(self, parent=None):
        super().__init__(parent)
        from memory import memory_graph
        self._api = memory_graph
        self.assistant_name = "Jarvis"   # the tag of its sentences in the results
        self._search_seq = 0             # the latest search; older answers are dropped
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(120)     # typing: search once it pauses
        self._search_timer.timeout.connect(self._run_search)
        self._search_done.connect(self._show_hits)
        # Suggested links (#20): computed in a worker after each reload, shown
        # while the SUGGESTIONS switch is on (kept in the settings).
        from memory.config_manager import load_api_keys
        self._hints_on = bool(load_api_keys().get("graph_suggestions", True))
        self._hint_seq = 0
        self._hints_done.connect(self._show_hints)
        self._stamp = None               # memory_graph.stamp() when last read
        self._first_show = True
        self._title_for = ""             # the block whose title is in the field
        self._confirm_delete = ""        # the block DELETE was clicked once for
        self._placed: dict[str, tuple[float, float]] = {}   # where the file has the blocks
        self._arrange_anim: QVariantAnimation | None = None
        self._current = ""               # the block of the conversation going on
        self.setObjectName("GraphPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#GraphPage {{ background: {C.BG}; }}")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_top())
        self._stage = QWidget()
        self._stage.installEventFilter(self)
        outer.addWidget(self._stage, stretch=1)

        self._scene = _GraphScene(self)
        self._scene.link_made.connect(self._on_link)
        self._scene.unlink_asked.connect(self._on_unlink)
        self._scene.moved.connect(self._on_moved)
        self._scene.open_block.connect(self._edit_title)
        self._scene.block_clicked.connect(self._on_block_clicked)
        self._scene.selectionChanged.connect(self._show_selected)
        self._scene.group_changed.connect(self._on_group_changed)
        self._scene.group_toggle.connect(self._toggle_group)
        self._scene.group_rename.connect(self._rename_group)
        self._scene.hint_answered.connect(self._on_hint)
        self._view = _GraphView(self._scene, self._stage)
        self._view.menu_asked.connect(self._on_menu)
        self._group_edit: QLineEdit | None = None    # a group's name being typed

        self._empty = QLabel(
            "Jarvis n'a encore rien retenu.\n\n"
            "Chaque fait qu'il enregistre et chaque conversation (＋ NOUVELLE dans la "
            "carte Conversation l'enregistre) deviennent un bloc ici, aussitôt. Tu "
            "pourras alors relier les blocs entre eux, et reprendre une conversation "
            "d'un clic.", self._stage)
        self._empty.setFont(_font(10))
        self._empty.setWordWrap(True)
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; padding: 60px;")
        self._empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._panel = self._build_panel()
        self._search = self._build_search()
        self._results = self._build_results()
        self._search.installEventFilter(self)    # Échap, and the warm-up on focus
        self._toast = _GraphToast(self._stage)
        find = QShortcut(QKeySequence("Ctrl+F"), self)
        find.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        find.activated.connect(self._focus_search)

        # Two stat() calls a second while the page is on screen: what makes
        # a fact saved by Jarvis appear without a click.
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._poll)
        self._reload()

    # ── Building ──
    def _button(self, text: str, tip: str, slot, colour: str = "") -> QPushButton:
        b = QPushButton(text)
        b.setFixedHeight(28)
        b.setFont(_font(8, QFont.Weight.Bold))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip(tip)
        b.setStyleSheet(_ghost_style(colour).replace("text-align: left", "text-align: center"))
        b.clicked.connect(slot)
        return b

    def _build_top(self) -> QWidget:
        w = QWidget()
        w.setObjectName("GraphTop")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setStyleSheet(f"QWidget#GraphTop {{ background: {C.DARK}; "
                        f"border-bottom: 1px solid {C.BORDER}; }}")
        # The title and the buttons; under them the counts, then the hint,
        # each across the whole width — squeezed beside the buttons, they
        # were cut.
        col = QVBoxLayout(w)
        col.setContentsMargins(16, 8, 12, 8)
        col.setSpacing(3)
        lay = QHBoxLayout()
        lay.setSpacing(8)
        title = _caps(12, C.PRI, spacing=2.4)
        title.setText("GRAPHE MÉMOIRE")
        lay.addWidget(title)
        lay.addStretch(1)
        self._count = _caps(8, C.TEXT_MED, QFont.Weight.DemiBold, spacing=1.2)
        # A narrow window cuts the counts rather than widening the page.
        self._count.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        hint = _text_label(8, C.TEXT_DIM,
                           "Clic sur une conversation : la reprendre  ·  "
                           "glisse un point ● d'un bloc jusqu'à un autre pour les relier  ·  "
                           "clic sur un lien puis ✕ pour le défaire  ·  clic droit : groupes  ·  "
                           "Maj + glisser : sélectionner  ·  molette : zoom")
        hint.setWordWrap(True)
        col.addLayout(lay)
        col.addWidget(self._count)
        col.addWidget(hint)
        self._hints_btn = self._button("", "Liens suggérés par Jarvis, en pointillés : "
                                       "✓ pour relier, ✕ pour ne plus proposer",
                                       self._toggle_hints, C.PURPLE)
        self._show_hints_btn()
        lay.addWidget(self._hints_btn)
        lay.addWidget(self._button("TOUT VOIR", "Voir tous les blocs", self._view_all))
        lay.addWidget(self._button("RÉORGANISER",
                                   "Ranger les blocs : ceux qui sont reliés se rapprochent",
                                   self._arrange))
        lay.addWidget(self._button("MES DONNÉES",
                                   "Exporter tout ce que Jarvis garde sur vous, ou tout effacer",
                                   self.my_data.emit, C.PURPLE))
        back = QPushButton("✕  RETOUR")
        back.setFont(_font(8, QFont.Weight.Bold))
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.setStyleSheet(f"""
            QPushButton {{ color: {C.TEXT_DIM}; background: transparent; border: none;
                padding: 2px 6px; }}
            QPushButton:hover {{ color: {C.PRI}; }}
        """)
        back.clicked.connect(self.back.emit)
        lay.addWidget(back)
        return w

    def _build_panel(self) -> Card:
        """The block selected: its date, its title (editable), its summary,
        what it is linked to — each one a click away — and DELETE.

        All but the title row and DELETE scrolls: the panel grows with what it
        holds up to the height of the page, then a bar appears on its right.
        DELETE has its own strip at the bottom, under a line: it stays there,
        whatever the number of links, and never covers one."""
        card = Card("Souvenir", self._stage, pad=self._PANEL_PAD)
        card.add_link("✕", self._scene.clearSelection).setToolTip("Fermer")

        content = QWidget()
        content.setStyleSheet("background: transparent;")
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(6)
        self._meta = _text_label(7, C.TEXT_DIM)
        body.addWidget(self._meta)
        self._title_edit = QLineEdit()
        self._title_edit.setFont(_display(12, QFont.Weight.Bold))
        self._title_edit.setMaxLength(self._api.TITLE_MAX)
        self._title_edit.setToolTip("Le titre du bloc — Entrée pour l'enregistrer")
        self._title_edit.setStyleSheet(f"""
            QLineEdit {{ background: {C.PANEL}; color: {C.WHITE}; border: 1px solid {C.BORDER};
                border-radius: 6px; padding: 3px 8px; }}
            QLineEdit:focus {{ border: 1px solid {C.PRI}; }}
        """)
        self._title_edit.editingFinished.connect(self._save_title)
        body.addWidget(self._title_edit)
        self._summary = _text_label(8, C.TEXT_MED)
        self._summary.setWordWrap(True)
        self._summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.addWidget(self._summary)
        body.addSpacing(4)
        self._links_head = _caps(8, C.PRI, spacing=1.6)
        body.addWidget(self._links_head)
        self._links_box = QWidget()
        self._links_box.setStyleSheet("background: transparent;")
        self._links_lay = QVBoxLayout(self._links_box)
        self._links_lay.setContentsMargins(0, 0, 0, 0)
        self._links_lay.setSpacing(4)
        body.addWidget(self._links_box)
        self._no_links = _text_label(8, C.TEXT_DIM,
                                     "Aucun lien pour l'instant : tire un trait depuis un de "
                                     "ses points ● jusqu'à un autre bloc.")
        self._no_links.setWordWrap(True)
        body.addWidget(self._no_links)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setMinimumHeight(40)
        self._scroll.setStyleSheet(f"""
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ background: {C.PANEL}; width: 6px; border: none;
                border-radius: 3px; margin: 0; }}
            QScrollBar::handle:vertical {{ background: {C.TEXT_DIM}; border-radius: 3px;
                min-height: 28px; }}
            QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed {{
                background: {C.PRI}; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; border: none; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        """)
        self._scroll.viewport().setStyleSheet("background: transparent;")
        self._scroll.setWidget(content)
        self._scroll.verticalScrollBar().rangeChanged.connect(self._scroll_gutter)
        card.body.addWidget(self._scroll, 1)

        foot = QWidget()
        foot.setObjectName("GraphPanelFoot")
        foot.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        foot.setStyleSheet(f"QWidget#GraphPanelFoot {{ background: transparent; "
                           f"border-top: 1px solid {C.BORDER}; }}")
        foot_lay = QVBoxLayout(foot)
        foot_lay.setContentsMargins(0, 10, 0, 0)
        self._delete_btn = QPushButton()
        self._delete_btn.setFixedHeight(30)
        self._delete_btn.setFont(_font(8, QFont.Weight.Bold))
        self._delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._delete_btn.clicked.connect(self._delete_selected)
        foot_lay.addWidget(self._delete_btn)
        card.body.addWidget(foot)
        self._style_delete(False)
        card.hide()
        return card

    def _scroll_gutter(self, _low: int, high: int) -> None:
        """A gap between the rows and the scroll bar, while there is one."""
        self._scroll.widget().layout().setContentsMargins(0, 0, 10 if high > 0 else 0, 0)

    def _build_search(self) -> QLineEdit:
        """The search field (#19), floating over the top left of the graph —
        the top bar has no room left for it on a laptop screen."""
        field = QLineEdit(self._stage)
        field.setPlaceholderText("Rechercher dans les souvenirs…   Ctrl+F")
        field.addAction(_line_icon("search", C.TEXT_DIM, 16),
                        QLineEdit.ActionPosition.LeadingPosition)
        field.setClearButtonEnabled(True)
        field.setFixedHeight(34)
        field.setFont(_font(9))
        field.setToolTip("Faits, titres, résumés et phrases exactes des conversations — "
                         "majuscules et accents ignorés. Entrée : le premier résultat  ·  "
                         "Échap : fermer")
        field.setStyleSheet(f"""
            QLineEdit {{ background: {C.PANEL}; color: {C.TEXT}; border: 1px solid {C.BORDER_B};
                border-radius: 8px; padding: 0 8px 0 4px; }}
            QLineEdit:focus {{ border: 1px solid {C.PRI}; }}
        """)
        field.textChanged.connect(self._on_query)
        field.returnPressed.connect(self._open_first_hit)
        return field

    def _build_results(self) -> Card:
        """What the search found, under the search field (#19)."""
        card = Card("Résultats", self._stage, pad=12)
        card.add_link("✕", self._clear_search).setToolTip("Fermer la recherche  ·  Échap")
        rows = QWidget()
        rows.setObjectName("HitRows")
        rows.setStyleSheet("QWidget#HitRows { background: transparent; }" + _HitRow.style())
        self._hits_lay = QVBoxLayout(rows)
        self._hits_lay.setContentsMargins(0, 0, 8, 0)
        self._hits_lay.setSpacing(6)
        self._hits_lay.addStretch()
        self._hits_scroll = QScrollArea()
        self._hits_scroll.setWidgetResizable(True)
        self._hits_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._hits_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._hits_scroll.setStyleSheet(self._scroll.styleSheet())
        self._hits_scroll.viewport().setStyleSheet("background: transparent;")
        self._hits_scroll.setWidget(rows)
        card.body.addWidget(self._hits_scroll, 1)
        self._no_hit = _text_label(9, C.TEXT_DIM)
        self._no_hit.setWordWrap(True)
        card.body.addWidget(self._no_hit)
        card.hide()
        return card

    def _panel_height(self, w: int) -> int:
        """The height the panel needs at width w to show all it holds without
        scrolling: its fixed parts (title row, DELETE) plus its content."""
        content = self._scroll.widget()
        inner = w - 2 * self._PANEL_PAD
        need = (content.heightForWidth(inner) if content.hasHeightForWidth()
                else content.sizeHint().height())
        fixed = self._panel.sizeHint().height() - self._scroll.sizeHint().height()
        return fixed + need

    def _style_delete(self, armed: bool) -> None:
        block = self._scene.selected_block()
        self._delete_btn.setText("CONFIRMER : SUPPRIMER POUR DE BON" if armed
                                 else "SUPPRIMER CE SOUVENIR")
        if armed:
            self._delete_btn.setToolTip("")
        elif block is not None and block.is_fact:
            self._delete_btn.setToolTip("Jarvis oublie ce fait, et ses liens disparaissent")
        else:
            self._delete_btn.setToolTip("Jarvis oublie cette conversation et ses liens "
                                        "(copie dans memory/memory_graph.backup.json)")
        if armed:
            self._delete_btn.setStyleSheet(
                f"QPushButton {{ background: {C.RED}; color: {C.WHITE}; border: none; "
                f"border-radius: 6px; }}")
        else:
            self._delete_btn.setStyleSheet(_ghost_style(C.MUTED_C).replace(
                "text-align: left", "text-align: center"))

    def _link_row(self, me: _GraphBlock, other: _GraphBlock) -> QWidget:
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        go = QPushButton(_short(other.title, 30))
        go.setFixedHeight(30)
        go.setFont(_font(8))
        go.setIcon(_line_icon("graph", C.PRI, 14))
        go.setCursor(Qt.CursorShape.PointingHandCursor)
        go.setToolTip(f"{other.caption()} — {other.title}\nClic : aller à ce bloc")
        go.setStyleSheet(_ghost_style())
        go.clicked.connect(lambda _=False, bid=other.id: self._select(bid))
        cut = QPushButton("✕")
        cut.setFixedSize(30, 30)
        cut.setFont(_font(9, QFont.Weight.Bold))
        cut.setCursor(Qt.CursorShape.PointingHandCursor)
        cut.setToolTip("Défaire ce lien")
        cut.setStyleSheet(_ghost_style(C.MUTED_C).replace("text-align: left; padding: 0 12px;",
                                                          "text-align: center; padding: 0;"))
        cut.clicked.connect(lambda _=False, a=me.id, b=other.id: self._on_unlink(a, b))
        lay.addWidget(go, stretch=1)
        lay.addWidget(cut)
        return row

    # ── Layout of the stage: the graph, and over it the panel and the message ──
    def eventFilter(self, obj, e):
        if obj is self._stage:
            if e.type() == QEvent.Type.Resize:
                self._place_overlays()
        elif obj is self._search:
            if e.type() == QEvent.Type.FocusIn:
                # The conversations' sentences read once, off the UI thread,
                # before the first word is typed (memory_graph.warm_index).
                threading.Thread(target=self._api.warm_index, daemon=True,
                                 name="memory-search-warm").start()
            elif (e.type() == QEvent.Type.ShortcutOverride and e.key() == Qt.Key.Key_Escape
                  and (self._search.text() or self._results.isVisible())):
                e.accept()        # Échap closes the search here, not STOP of the window
                return True
            elif e.type() == QEvent.Type.KeyPress and e.key() == Qt.Key.Key_Escape:
                self._clear_search()
                return True
        return super().eventFilter(obj, e)

    def _place_overlays(self) -> None:
        r = self._stage.rect()
        self._view.setGeometry(r)
        self._empty.setGeometry(r)
        w = min(self._PANEL_W, r.width() - 24)
        h = max(150, min(self._panel_height(w), r.height() - 24))
        # On the right, unless it would hide the block it describes — and
        # always there while the search results hold the left.
        x, y = r.width() - w - 12, 12
        block = self._scene.selected_block()
        if block is not None and not self._results.isVisible():
            seen = self._view.mapFromScene(block.sceneBoundingRect()).boundingRect()
            if (QRect(x, 12, w, h).intersected(seen).width()
                    > QRect(12, 12, w, h).intersected(seen).width()):
                x, y = 12, 56                     # under the search field
                h = min(h, r.height() - 68)
        self._panel.setGeometry(x, y, w, h)
        # The search field on the top left, its results under it.
        sw = min(self._RESULTS_W, r.width() - 24)
        self._search.setGeometry(12, 12, sw, self._search.height())
        self._search.raise_()
        if self._results.isVisible():
            rows = self._hits_scroll.widget()
            need = (self._results.sizeHint().height() - self._hits_scroll.sizeHint().height()
                    + rows.sizeHint().height())
            self._results.setGeometry(12, 54, sw, max(90, min(need, r.height() - 66)))
        if self._toast.isVisible():
            self._toast.place()

    # ── Search in the memories (#19) ──
    def _focus_search(self) -> None:
        self._search.setFocus()
        self._search.selectAll()

    def _on_query(self, _text: str) -> None:
        if self._search.text().strip():
            self._search_timer.start()
        else:
            self._clear_search(keep_focus=True)

    def _run_search(self) -> None:
        """In a worker: the first search may read every conversation's file."""
        query = self._search.text()
        self._search_seq += 1
        seq = self._search_seq

        def work():
            try:
                hits = self._api.find(query)
            except Exception as e:                # noqa: BLE001 — shown, never raised
                hits = e
            self._search_done.emit(seq, hits)
        threading.Thread(target=work, daemon=True, name="memory-search").start()

    def _show_hits(self, seq: int, hits) -> None:
        if seq != self._search_seq or not self._search.text().strip():
            return                                # an older search, or cleared since
        while self._hits_lay.count() > 1:         # all but the stretch at the end
            item = self._hits_lay.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        query = self._search.text().strip()
        if isinstance(hits, Exception):
            self._no_hit.setText(f"La recherche a échoué : {html.escape(str(hits))}")
            hits = []
        else:
            self._no_hit.setText(f"Rien sur « {html.escape(query)} » dans les faits, "
                                 f"les titres, les résumés ni les phrases des conversations.")
        self._add_hit_rows(seq, hits, self._api.fold(query).split(), 0)
        self._results.title.setText(f"RÉSULTATS  ·  {len(hits)}{'+' if len(hits) >= 80 else ''}")
        self._no_hit.setVisible(not hits)
        self._hits_scroll.setVisible(bool(hits))
        self._hits_scroll.verticalScrollBar().setValue(0)
        self._results.show()
        self._results.raise_()
        self._toast.raise_()
        self._place_overlays()

    _HIT_CHUNK = 15

    def _add_hit_rows(self, seq: int, hits: list, words: list[str], start: int) -> None:
        """The rows, fifteen at a time, one turn of the event loop apart:
        laying out sixty rows of wrapped text at once held the window for a
        sixth of a second."""
        if seq != self._search_seq:
            return                                # another search since
        for i in range(start, min(start + self._HIT_CHUNK, len(hits))):
            row = _HitRow(hits[i], words, self.assistant_name)
            row.clicked.connect(self._open_hit)
            self._hits_lay.insertWidget(i, row)
        if start + self._HIT_CHUNK < len(hits):
            QTimer.singleShot(0, lambda: self._add_hit_rows(seq, hits, words,
                                                            start + self._HIT_CHUNK))
        elif start:
            self._place_overlays()                # the card may grow with the last rows

    def _open_hit(self, hit) -> None:
        """A fact, a title or a summary: the view goes to its block and lights
        it. A sentence: its conversation is reopened, at that sentence."""
        self._select(hit.block_id)
        if hit.where == "turn":
            self.turn_picked.emit(hit.block_id, hit.text, self._search.text().strip())

    def _open_first_hit(self) -> None:
        for i in range(self._hits_lay.count()):
            row = self._hits_lay.itemAt(i).widget()
            if isinstance(row, _HitRow):
                self._open_hit(row.hit)
                return

    def _clear_search(self, keep_focus: bool = False) -> None:
        self._search_seq += 1                     # an answer on its way is dropped
        self._search_timer.stop()
        if self._search.text():
            self._search.blockSignals(True)
            self._search.clear()
            self._search.blockSignals(False)
        self._results.hide()
        if not keep_focus:
            self._view.setFocus()
        self._place_overlays()

    # ── Reading the file ──
    def _reload(self) -> None:
        """Every block and link: the facts Jarvis saved, the saved
        conversations. A block that has no place yet gets the first free one,
        and keeps it."""
        # Taken before reading: a fact saved while this runs is then seen
        # as new by the next check, not lost between the two.
        seen = self._api.stamp()
        graph = self._api.load()
        kept = self._scene.selected_block()
        kept_id = kept.id if kept else ""
        self._scene.blockSignals(True)
        self._scene.clear_graph()
        self._scene.blockSignals(False)
        placed = {}
        later = []
        for data in graph["blocks"]:
            if isinstance(data.get("x"), (int, float)) and isinstance(data.get("y"), (int, float)):
                block = _GraphBlock(data)
                block.setPos(data["x"], data["y"])
                self._scene.add_block(block)
            else:
                later.append(data)
        for data in later:
            block = _GraphBlock(data)
            spot = self._free_spot()
            block.setPos(spot)
            self._scene.add_block(block)
            placed[block.id] = (spot.x(), spot.y())
        for link in graph["links"]:
            self._scene.add_edge(link["a"], link["b"])
        for data in graph.get("groups", []):
            group = _GraphGroup(data)
            self._scene.add_group(group, data["members"])
            if data.get("collapsed"):
                group.set_collapsed(True)
        if self._current in self._scene.blocks:
            self._scene.blocks[self._current].current = True
        self._placed = {bid: (b.pos().x(), b.pos().y()) for bid, b in self._scene.blocks.items()}
        if placed:                               # our own write: not a change to read back
            self._api.place(placed)
            seen = (self._api.stamp()[0], seen[1])
        self._stamp = seen
        if kept_id in self._scene.blocks:
            self._scene.blocks[kept_id].setSelected(True)
        self._show_selected()
        self._after_change()
        self._compute_hints()

    def _free_spot(self) -> QPointF:
        """The first place on a grid of three columns where no block is —
        three, so a new graph is still legible when it is all in view."""
        taken = [b.sceneBoundingRect() for b in self._scene.blocks.values()]
        taken += [g.scene_frame() for g in self._scene.groups.values()]
        k = 0
        while True:
            x, y = (k % 3) * (_GB_W + 80), (k // 3) * (_GB_H + 70)
            spot = QRectF(x - 20, y - 20, _GB_W + 40, _GB_H + 40)
            if not any(spot.intersects(t) for t in taken):
                return QPointF(x, y)
            k += 1

    def _poll(self) -> None:
        """A fact saved by Jarvis, a conversation saved or brought up to
        date: the page follows, and says what is new. It waits while a block
        is held, a link drawn or a title typed."""
        if (QApplication.mouseButtons() != Qt.MouseButton.NoButton
                or self._scene.linking is not None
                or (self._title_edit.hasFocus() and self._title_edit.isModified())):
            return
        if self._api.stamp() == self._stamp:
            return
        before = set(self._scene.blocks)
        self._reload()
        new = [b for bid, b in self._scene.blocks.items() if bid not in before]
        if new:
            names = ", ".join(self._name(b.title) for b in new[:3])
            more = f" et {len(new) - 3} autre(s)" if len(new) > 3 else ""
            self._toast.show_message(
                f"Nouveau souvenir : {names}{more}" if len(new) == 1
                else f"{len(new)} nouveaux souvenirs : {names}{more}", C.PURPLE)

    def _after_change(self) -> None:
        """What every change updates: the counts, the room around the blocks,
        the empty page, the links listed for the block selected."""
        n, m = len(self._scene.blocks), len(self._scene.edges)
        facts = sum(1 for b in self._scene.blocks.values() if b.is_fact)
        talks = n - facts
        k = len(self._scene.groups)
        self._count.setText(f"{facts} FAIT{'S' if facts > 1 else ''}  ·  "
                            f"{talks} CONVERSATION{'S' if talks > 1 else ''}  ·  "
                            f"{m} LIEN{'S' if m > 1 else ''}"
                            + (f"  ·  {k} GROUPE{'S' if k > 1 else ''}" if k else ""))
        self._count.setToolTip(self._count.text())    # whole, if a narrow window cuts it
        rect = self._scene.blocks_rect()
        self._scene.setSceneRect((rect if not rect.isNull() else QRectF(0, 0, 1, 1))
                                 .adjusted(-2400, -2400, 2400, 2400))
        self._empty.setVisible(n == 0)
        block = self._scene.selected_block()
        if block is not None:
            self._fill_links(block)
        self._place_overlays()

    # ── The panel ──
    def _show_selected(self) -> None:
        block = self._scene.selected_block()
        self._confirm_delete = ""
        self._style_delete(False)
        if block is None:
            self._panel.hide()
            self._title_for = ""
            return
        if block.id != self._title_for:          # another block: back to its top
            self._scroll.verticalScrollBar().setValue(0)
        self._title_for = block.id
        self._panel.title.setText("FAIT  ·  " + block.data.get("field", "").upper()
                                  if block.is_fact else "CONVERSATION")
        self._meta.setText("  ·  ".join(x for x in (_fr_date(block.data),
                                                    block.data.get("language", ""),
                                                    "EN COURS" if block.current else "") if x))
        self._title_edit.setText(block.title)
        self._title_edit.setCursorPosition(0)
        self._summary.setText(block.data.get("summary", "") or "—")
        self._fill_links(block)
        self._panel.show()
        self._panel.raise_()
        self._toast.raise_()
        self._place_overlays()

    def _fill_links(self, block: _GraphBlock) -> None:
        while self._links_lay.count():
            item = self._links_lay.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        others = [e.other(block) for e in block.edges]
        self._links_head.setText(f"RELIÉ À  ·  {len(others)}")
        for other in others:
            self._links_lay.addWidget(self._link_row(block, other))
        self._links_box.setVisible(bool(others))
        self._no_links.setVisible(not others)

    def _select(self, bid: str) -> None:
        block = self._scene.blocks.get(bid)
        if block is None:
            return
        if block.group is not None and block.group.collapsed:
            self._toggle_group(block.group.id)          # a memory found inside a folded group
        self._scene.clearSelection()
        block.setSelected(True)
        self._view.centerOn(block)

    def _edit_title(self, bid: str) -> None:
        self._select(bid)
        self._scroll.ensureWidgetVisible(self._title_edit)
        self._title_edit.setFocus()
        self._title_edit.selectAll()

    def _save_title(self) -> None:
        block = self._scene.blocks.get(self._title_for)
        text = " ".join(self._title_edit.text().split())
        if block is None or text == block.title:
            return
        try:
            new_id, title = self._api.rename(block.id, text)
        except ValueError as e:
            self._toast.show_message(html.escape(str(e)), C.ACC2)
            self._title_edit.setText(block.title)
            return
        self._title_edit.setModified(False)
        if new_id != block.id:
            # A fact renamed changes key in long_term.json, so its id: the
            # page reads it back with its links, and keeps it selected.
            self._title_for = new_id
            self._reload()
            if new_id in self._scene.blocks:
                self._scene.clearSelection()
                self._scene.blocks[new_id].setSelected(True)
        else:
            block.data["title"] = title
            block.update()
            for edge in block.edges:
                edge.refresh()
            self._fill_links(block)
            self._stamp = self._api.stamp()
        self._toast.show_message(f"Titre enregistré : {self._name(title)}", C.PRI)

    def _delete_selected(self) -> None:
        block = self._scene.selected_block()
        if block is None:
            return
        if self._confirm_delete != block.id:       # the first click only arms it
            self._confirm_delete = block.id
            self._style_delete(True)
            QTimer.singleShot(4000, lambda bid=block.id: self._disarm(bid))
            return
        title = block.title
        undone = self._api.delete(block.id)
        self._scene.remove_block(block.id)
        self._stamp = self._api.stamp()
        extra = (f" — {undone} lien{'s' if undone > 1 else ''} défait{'s' if undone > 1 else ''}"
                 if undone else "")
        self._toast.show_message(f"{self._name(title)} est supprimé{extra}.", C.MUTED_C)
        self.message.emit(f"SYS: Graphe mémoire — « {title} » supprimé{extra}.")
        self._after_change()

    def _disarm(self, bid: str) -> None:
        if self._confirm_delete == bid:
            self._confirm_delete = ""
            self._style_delete(False)

    # ── What the user did in the graph ──
    @staticmethod
    def _name(title: str) -> str:
        return f"<b style='color:{C.WHITE}'>« {html.escape(_short(title))} »</b>"

    def _on_link(self, a: str, b: str) -> None:
        A, B = self._scene.blocks.get(a), self._scene.blocks.get(b)
        if A is None or B is None:
            return
        try:
            made = self._api.link(a, b)
        except ValueError as e:
            self._toast.show_message(html.escape(str(e)), C.ACC2)
            return
        if not made:
            if self._scene.edge(a, b):
                self._toast.show_message(
                    f"{self._name(A.title)} et {self._name(B.title)} sont déjà reliés.", C.ACC2)
            else:                                  # the file changed under the page
                self._reload()
            return
        self._scene.add_edge(a, b)
        self._stamp = self._api.stamp()
        text = f"{self._name(A.title)} est maintenant relié à {self._name(B.title)}"
        if len(B.edges) > 1:                       # several blocks onto one: say which
            names = [e.other(B).title for e in B.edges]
            shown = ", ".join(f"« {html.escape(_short(t, 24))} »" for t in names[:4])
            more = f" et {len(names) - 4} autre(s)" if len(names) > 4 else ""
            text += (f"<br><span style='color:{C.TEXT_DIM}'>{self._name(B.title)} est relié "
                     f"à {len(names)} souvenirs : {shown}{more}</span>")
        self._toast.show_message(text, C.GREEN)
        self.message.emit(f"SYS: Graphe mémoire — « {A.title} » relié à « {B.title} ».")
        self._after_change()

    def _on_unlink(self, a: str, b: str) -> None:
        A, B = self._scene.blocks.get(a), self._scene.blocks.get(b)
        if A is None or B is None:
            return
        self._api.unlink(a, b)
        self._scene.remove_edge(a, b)
        self._stamp = self._api.stamp()
        self._toast.show_message(
            f"{self._name(A.title)} n'est plus relié à {self._name(B.title)}.", C.MUTED_C)
        self.message.emit(f"SYS: Graphe mémoire — « {A.title} » n'est plus relié à « {B.title} ».")
        self._after_change()

    def _on_moved(self) -> None:
        now = {bid: (b.pos().x(), b.pos().y()) for bid, b in self._scene.blocks.items()}
        # A block dropped into a group's frame joins it; dropped out of every
        # frame, it leaves its group (#21). Blocks a frame carried along are
        # still inside it: nothing changes for them.
        for bid, pos in now.items():
            block = self._scene.blocks[bid]
            if self._placed.get(bid) == pos or not block.isVisible():
                continue
            home = self._scene.group_at(block.sceneBoundingRect().center())
            if home is not block.group:
                old = block.group
                self._scene.join(bid, home)
                self._api.set_group_of(bid, home.id if home else "")
                if home is not None:
                    self._toast.show_message(f"{self._name(block.title)} rejoint le groupe "
                                             f"{self._name(home.name)}.", home.colour)
                elif old is not None:
                    self._toast.show_message(f"{self._name(block.title)} quitte le groupe "
                                             f"{self._name(old.name)}.", C.TEXT_MED)
        # A block dropped somewhere new may now sit on a link, or have left
        # room for a shorter one: those links find their way again.
        zones = []
        for bid, pos in now.items():
            if self._placed.get(bid) != pos:
                zones.append(self._scene.blocks[bid].sceneBoundingRect())
                if bid in self._placed:
                    x, y = self._placed[bid]
                    zones.append(QRectF(x, y, _GB_W, _GB_H))
        for edge in self._scene.edges:
            if any(edge.boundingRect().intersects(z) for z in zones):
                edge.refresh()
        self._placed = now
        self._api.place(now)
        self._stamp = self._api.stamp()
        self._after_change()

    # ── The buttons of the top bar ──
    def _view_all(self) -> None:
        self._view.fit_all()

    @staticmethod
    def _layout(blocks: list[_GraphBlock], edges) -> list[QPointF]:
        """Where `blocks` go when arranged among themselves (top-left corners),
        the linked ones close together."""
        index = {b.id: i for i, b in enumerate(blocks)}
        pairs = [(index[e.a.id], index[e.b.id]) for e in edges
                 if e.a.id in index and e.b.id in index]
        ends = _arrange_layout([(b.x() + _GB_W / 2, b.y() + _GB_H / 2) for b in blocks], pairs)
        return [QPointF(x - _GB_W / 2, y - _GB_H / 2) for x, y in ends]

    def _arrange(self) -> None:
        """RÉORGANISER: linked blocks move close together, the others around
        them — animated, then kept. A group stays a group (#21): its blocks
        are arranged inside its frame, which fits round them; the blocks of
        no group are arranged apart, clear of every frame. A folded group is
        left as it is."""
        if self._arrange_anim is not None and \
                self._arrange_anim.state() == QVariantAnimation.State.Running:
            return
        moving: list[_GraphBlock] = []
        goals: list[QPointF] = []
        sizes: dict[_GraphGroup, tuple[float, float]] = {}
        pad, head = 24.0, _GraphGroup._HEAD + 16.0
        for g in self._scene.groups.values():
            if g.collapsed or not g.members:
                continue
            spots = self._layout(g.members, self._scene.edges)
            x0 = min(s.x() for s in spots)
            y0 = min(s.y() for s in spots)
            shift = g.pos() + QPointF(pad, head) - QPointF(x0, y0)
            spots = [s + shift for s in spots]
            sizes[g] = (max(s.x() for s in spots) + _GB_W + pad - g.x(),
                        max(s.y() for s in spots) + _GB_H + pad - g.y())
            moving += g.members
            goals += spots
        free = [b for b in self._scene.blocks.values() if b.group is None]
        if len(free) + len(moving) < 2:
            self._view_all()
            return
        if free:
            spots = self._layout(free, self._scene.edges)
            frames = QRectF()
            for g in self._scene.groups.values():
                w, h = sizes.get(g, (g.frame().width(), g.frame().height()))
                frames = frames.united(QRectF(g.x(), g.y(), w, h))
            if not frames.isNull():
                box = QRectF()
                for s in spots:
                    box = box.united(QRectF(s, QSizeF(_GB_W, _GB_H)))
                if box.intersects(frames.adjusted(-40, -40, 40, 40)):
                    d = QPointF(frames.left() - box.left(), frames.bottom() + 80 - box.top())
                    spots = [s + d for s in spots]
            moving += free
            goals += spots
        blocks = moving
        starts = [b.pos() for b in blocks]
        for g, (w, h) in sizes.items():
            g.set_size(w, h)                       # the frame fits round its blocks

        def step(t):
            for block, s, g in zip(blocks, starts, goals):
                block.setPos(s + (g - s) * float(t))

        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(520)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(step)
        anim.finished.connect(self._on_moved)
        anim.finished.connect(lambda: self._save_frames(list(sizes)))
        anim.finished.connect(self._view_all)
        self._arrange_anim = anim
        anim.start()

    def _save_frames(self, groups: list[_GraphGroup]) -> None:
        for g in groups:
            self._api.update_group(g.id, rect=[g.x(), g.y(), g.w, g.h])
        self._stamp = self._api.stamp()

    # ── Groups (#21) ──
    @staticmethod
    def _menu(parent: QWidget) -> QMenu:
        menu = QMenu(parent)
        menu.setStyleSheet(f"""
            QMenu {{ background: {C.PANEL2}; color: {C.TEXT};
                border: 1px solid {C.BORDER_B}; padding: 4px; }}
            QMenu::item {{ padding: 6px 22px 6px 14px; border-radius: 4px; }}
            QMenu::item:selected {{ background: {C.PRI_GHO}; color: {C.WHITE}; }}
            QMenu::item:disabled {{ color: {C.TEXT_DIM}; }}
            QMenu::separator {{ height: 1px; background: {C.BORDER}; margin: 4px 8px; }}
        """)
        return menu

    @staticmethod
    def _dot(colour: str) -> QIcon:
        pix = QPixmap(12, 12)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcol(colour))
        p.drawEllipse(QRectF(1, 1, 10, 10))
        p.end()
        return QIcon(pix)

    _COLOUR_NAMES = {"PRI": "Accent", "PURPLE": "Violet", "GREEN": "Vert",
                     "ACC": "Orange", "ACC2": "Ambre", "RED": "Rouge"}

    def _on_menu(self, screen: QPoint, pos: QPointF) -> None:
        """The right button: what a group, a block or the background offers."""
        sc = self._scene
        block = next((i for i in sc.items(pos) if isinstance(i, _GraphBlock) and i.isVisible()), None)
        group = None if block else (
            next((i for i in sc.items(pos) if isinstance(i, _GraphGroup)), None) or sc.group_at(pos))
        chosen = [b for b in sc.selectedItems() if isinstance(b, _GraphBlock) and b.isVisible()]
        menu = self._menu(self)
        if group is not None:
            menu.addSection(group.name)
            menu.addAction("Renommer…").triggered.connect(lambda: self._rename_group(group.id))
            colours = menu.addMenu("Couleur")
            colours.setStyleSheet(menu.styleSheet())
            for key in self._api.GROUP_COLOURS:
                act = colours.addAction(self._dot(getattr(C, key)),
                                        ("●  " if key == group.data.get("color") else "")
                                        + self._COLOUR_NAMES[key])
                act.triggered.connect(lambda _=False, k=key: self._recolour_group(group.id, k))
            menu.addAction("Déplier" if group.collapsed else "Replier").triggered.connect(
                lambda: self._toggle_group(group.id))
            menu.addSeparator()
            menu.addAction("Supprimer le groupe (les souvenirs restent)").triggered.connect(
                lambda: self._delete_group(group.id))
        else:
            if block is not None and block.group is not None:
                menu.addAction(f"Retirer du groupe « {_short(block.group.name, 28)} »") \
                    .triggered.connect(lambda: self._leave_group(block.id))
            if chosen:
                menu.addAction(f"Grouper la sélection ({len(chosen)})").triggered.connect(
                    lambda: self._group_selection(chosen))
            elif block is not None:
                menu.addAction("Nouveau groupe avec ce souvenir").triggered.connect(
                    lambda: self._group_selection([block]))
            if block is None:
                menu.addAction("Nouveau groupe ici").triggered.connect(lambda: self._group_here(pos))
            if not chosen:
                tip = menu.addAction("Maj + glisser : sélectionner plusieurs blocs")
                tip.setEnabled(False)
        menu.exec(screen)

    def _new_group(self, rect: QRectF, members: list[str]) -> None:
        colours = self._api.GROUP_COLOURS
        colour = colours[(len(self._scene.groups) + 1) % len(colours)]   # violet first
        data = self._api.add_group("Nouveau groupe", colour,
                                   [rect.x(), rect.y(), rect.width(), rect.height()], members)
        group = _GraphGroup(data)
        self._scene.add_group(group, data["members"])
        self._stamp = self._api.stamp()
        self._after_change()
        self._rename_group(data["id"])

    def _group_here(self, pos: QPointF) -> None:
        """A frame where the right button was, taking the free blocks under it."""
        rect = QRectF(pos.x() - 24, pos.y() - 24, 2 * _GB_W + 96, _GB_H + 110)
        inside = [b.id for b in self._scene.blocks.values()
                  if b.isVisible() and b.group is None
                  and rect.contains(b.sceneBoundingRect().center())]
        self._new_group(rect, inside)

    def _group_selection(self, blocks: list[_GraphBlock]) -> None:
        box = QRectF()
        for b in blocks:
            box = box.united(QRectF(b.pos(), QSizeF(_GB_W, _GB_H)))
        self._new_group(box.adjusted(-24, -(_GraphGroup._HEAD + 16), 24, 24), [b.id for b in blocks])

    def _rename_group(self, gid: str) -> None:
        """The group's name, typed in place over its title bar: Entrée keeps
        it, Échap leaves it as it was."""
        group = self._scene.groups.get(gid)
        if group is None:
            return
        if self._group_edit is not None:
            self._group_edit.deleteLater()
        edit = _InlineEdit(group.name, self._view.viewport())
        edit.setFont(_display(10, QFont.Weight.Bold))
        edit.setStyleSheet(f"QLineEdit {{ background: {C.INPUT}; color: {C.WHITE}; "
                           f"border: 1px solid {group.colour}; border-radius: 4px; padding: 0 6px; }}")
        zoom = self._view.transform().m11()
        at = self._view.mapFromScene(group.scenePos() + QPointF(8, 2))
        edit.setGeometry(at.x(), at.y(), int(max(200, min(360, group.frame().width() * zoom - 48))), 26)
        done = {"yet": False}

        def finish(keep: bool) -> None:
            if done["yet"]:
                return
            done["yet"] = True
            name = " ".join(edit.text().split())
            edit.hide()
            edit.deleteLater()
            self._group_edit = None
            if keep and name and name != group.name:
                data = self._api.update_group(gid, name=name)
                if data is not None:
                    group.data["name"] = data["name"]
                    group.update()
                    self._stamp = self._api.stamp()
                    self._toast.show_message(f"Groupe renommé {self._name(data['name'])}.",
                                             group.colour)

        edit.returnPressed.connect(lambda: finish(True))
        edit.editingFinished.connect(lambda: finish(True))
        edit.cancelled.connect(lambda: finish(False))
        edit.show()
        edit.selectAll()
        edit.setFocus()
        self._group_edit = edit

    def _recolour_group(self, gid: str, colour: str) -> None:
        group = self._scene.groups.get(gid)
        if group is None or self._api.update_group(gid, colour=colour) is None:
            return
        group.data["color"] = colour
        group.update()
        self._stamp = self._api.stamp()

    def _toggle_group(self, gid: str) -> None:
        group = self._scene.groups.get(gid)
        if group is None:
            return
        if not group.collapsed and any(b.isSelected() for b in group.members):
            self._scene.clearSelection()
        group.set_collapsed(not group.collapsed)
        self._api.update_group(gid, collapsed=group.collapsed)
        self._stamp = self._api.stamp()
        self._after_change()

    def _delete_group(self, gid: str) -> None:
        group = self._scene.groups.get(gid)
        if group is None:
            return
        n = len(group.members)
        self._api.delete_group(gid)
        self._scene.remove_group(gid)
        self._stamp = self._api.stamp()
        self._toast.show_message(f"Groupe {self._name(group.name)} supprimé — ses {n} souvenir(s) "
                                 f"restent dans le graphe.", C.TEXT_MED)
        self._after_change()

    def _leave_group(self, bid: str) -> None:
        block = self._scene.blocks.get(bid)
        if block is None or block.group is None:
            return
        old = block.group
        self._scene.join(bid, None)
        self._api.set_group_of(bid, "")
        self._stamp = self._api.stamp()
        self._toast.show_message(f"{self._name(block.title)} quitte le groupe "
                                 f"{self._name(old.name)}.", C.TEXT_MED)

    def _on_group_changed(self, gid: str, resized: bool) -> None:
        """A frame dropped somewhere new (its blocks came along), or resized:
        then it holds exactly the free blocks inside it, and its own."""
        group = self._scene.groups.get(gid)
        if group is None:
            return
        members = None
        if resized:
            frame = group.scene_frame()
            inside = [b for b in self._scene.blocks.values()
                      if b.isVisible() and b.group in (None, group)
                      and frame.contains(b.sceneBoundingRect().center())]
            for b in list(group.members):
                if b not in inside:
                    self._scene.join(b.id, None)
            for b in inside:
                self._scene.join(b.id, group)
            members = [b.id for b in group.members]
        self._api.update_group(gid, rect=[group.x(), group.y(), group.w, group.h], members=members)
        self._on_moved()                       # saves where its blocks are now

    # ── Suggested links (#20) ──
    def _show_hints_btn(self) -> None:
        self._hints_btn.setText("SUGGESTIONS : OUI" if self._hints_on else "SUGGESTIONS : NON")

    def _toggle_hints(self) -> None:
        from memory.config_manager import _patch_config
        self._hints_on = not self._hints_on
        _patch_config(graph_suggestions=self._hints_on)
        self._show_hints_btn()
        self._compute_hints()

    def _compute_hints(self) -> None:
        """The suggestions for the graph as it is now, from a worker."""
        self._hint_seq += 1
        if not self._hints_on:
            self._scene.set_hints([])
            return
        seq = self._hint_seq

        def work():
            try:
                found = self._api.suggest()
            except Exception as e:                 # noqa: BLE001 — no hints, said in the console
                print(f"[Graph] suggestions failed: {e}")
                found = []
            self._hints_done.emit(seq, found)
        threading.Thread(target=work, daemon=True, name="graph-hints").start()

    def _show_hints(self, seq: int, found) -> None:
        if seq == self._hint_seq and self._hints_on:
            self._scene.set_hints(found)

    def _on_hint(self, a: str, b: str, yes: bool) -> None:
        """✓ links the pair (as a drawn link would); ✕ turns it down for good."""
        if yes:
            self._on_link(a, b)
            return
        A, B = self._scene.blocks.get(a), self._scene.blocks.get(b)
        self._api.reject(a, b)
        self._scene.drop_hint(a, b)
        self._stamp = self._api.stamp()
        if A is not None and B is not None:
            self._toast.show_message(f"Suggestion écartée : {self._name(A.title)} et "
                                     f"{self._name(B.title)} ne seront plus proposés.", C.TEXT_MED)

    # ── The conversation going on ──
    def _on_block_clicked(self, bid: str) -> None:
        block = self._scene.blocks.get(bid)
        if block is not None and not block.is_fact and bid != self._current:
            self.conversation_picked.emit(bid)

    def after_erase(self) -> None:
        """MES DONNÉES erased everything: no block, no result, nothing selected."""
        self._clear_search()
        self._scene.clearSelection()
        self._current = ""
        self._reload()

    def set_current(self, bid: str) -> None:
        """`bid` is the conversation going on ('' for one not saved yet): its
        block reads EN COURS, and only its block."""
        self._current = bid
        for b in self._scene.blocks.values():
            if b.current != (b.id == bid):
                b.current = b.id == bid
                b.update()                       # a cached picture: painted again
        if self._scene.selected_block() is not None:
            self._show_selected()

    # ── On screen ──
    def repaint_blocks(self) -> None:
        """After the accent colour changed: the blocks are cached pictures."""
        self._scene._repaint_blocks()

    def showEvent(self, e):
        super().showEvent(e)
        if self._api.stamp() != self._stamp:
            self._reload()
        self._timer.start()
        if self._first_show:
            self._first_show = False
            QTimer.singleShot(0, self._view_all)

    def hideEvent(self, e):
        self._timer.stop()
        self._scene.cancel_link()
        super().hideEvent(e)


# ── Laboratoire ──────────────────────────────────────────────────────────────

def _mono(size: int = 9) -> QFont:
    """The computer's fixed-width face: code and what it prints."""
    f = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    f.setPointSize(size)
    return f


class _CodeEdit(QPlainTextEdit):
    """The lab's editor: Tab writes four spaces, Enter keeps the indent (one
    more after ':' or '{'), Ctrl+S saves."""

    save_asked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(_mono(10))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(QFontMetricsF(self.font()).horizontalAdvance(" ") * 4)

    def keyPressEvent(self, e):
        if e.matches(QKeySequence.StandardKey.Save):
            self.save_asked.emit()
            return
        cur = self.textCursor()
        if e.key() == Qt.Key.Key_Tab and not cur.hasSelection():
            cur.insertText("    ")
            return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not e.modifiers():
            line = cur.block().text()[:cur.positionInBlock()]
            indent = line[:len(line) - len(line.lstrip())]
            if line.rstrip().endswith((":", "{", "[", "(")):
                indent += "    "
            cur.insertText("\n" + indent)
            self.ensureCursorVisible()
            return
        super().keyPressEvent(e)


class _ChoiceTile(QFrame):
    """One choice of the lab designer — a language, an isolation level: its
    name, a line on what it means, a badge, and why it cannot be picked when
    it cannot."""

    clicked = pyqtSignal(str)

    def __init__(self, key: str, title: str, text: str = "", parent=None):
        super().__init__(parent)
        self.key = key
        self._on = False
        self._ok = True
        self.setObjectName("ChoiceTile")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 10)
        lay.setSpacing(3)
        self._title = _caps(9, C.WHITE, spacing=1.4)
        self._title.setText(title.upper())
        lay.addWidget(self._title)
        self._text = _text_label(8, C.TEXT_DIM, text)
        self._text.setWordWrap(True)
        lay.addWidget(self._text)
        lay.addStretch()
        # Under the text, not beside the title: three tiles side by side
        # must still fit a narrow window.
        self._badge = _caps(6, C.GREEN, spacing=1.2)
        self._badge.hide()
        lay.addWidget(self._badge)
        self._restyle()

    def set_text(self, text: str) -> None:
        self._text.setText(text)

    def set_badge(self, text: str, colour: str = "") -> None:
        self._badge.setText(text.upper())
        self._badge.setStyleSheet(f"color: {colour or C.GREEN}; background: transparent;")
        self._badge.setVisible(bool(text))

    def set_ok(self, ok: bool, why: str = "") -> None:
        self._ok = ok
        self.setToolTip("" if ok else why)
        self.setCursor(Qt.CursorShape.PointingHandCursor if ok else Qt.CursorShape.ForbiddenCursor)
        self._restyle()

    def set_on(self, on: bool) -> None:
        self._on = on
        self._restyle()

    def is_ok(self) -> bool:
        return self._ok

    def _restyle(self) -> None:
        if self._on:
            frame = f"background: {C.PRI_GHO}; border: 1px solid {C.PRI};"
        else:
            frame = f"background: {C.PANEL2}; border: 1px solid {C.BORDER};"
        self.setStyleSheet(f"QFrame#ChoiceTile {{ {frame} border-radius: 6px; }}"
                           f"QFrame#ChoiceTile:hover {{ border: 1px solid "
                           f"{C.PRI if self._on else (C.PRI_DIM if self._ok else C.BORDER)}; }}")
        self._title.setStyleSheet(f"color: {(C.PRI if self._on else C.WHITE) if self._ok else C.TEXT_DIM}; "
                                  f"background: transparent;")

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self._ok:
            self.clicked.emit(self.key)


class _LabChip(QFrame):
    """A lab in the strip at the top of LABORATOIRE: its name, its language
    and isolation, a dot for its state (green ready, amber at work, red
    error)."""

    clicked = pyqtSignal(str)

    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        self.key = key
        self._on = False
        self.setObjectName("LabChip")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(48)
        self.setMinimumWidth(150)
        self.setMaximumWidth(240)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 6, 12, 6)
        lay.setSpacing(1)
        top = QHBoxLayout()
        top.setSpacing(6)
        self._dot = QLabel("●")
        self._dot.setFont(_font(8))
        top.addWidget(self._dot)
        self._name = QLabel()
        self._name.setFont(_font(9, QFont.Weight.DemiBold))
        top.addWidget(self._name, 1)
        lay.addLayout(top)
        self._meta = _caps(7, C.TEXT_DIM, spacing=1.0)
        lay.addWidget(self._meta)
        self._restyle()

    def set_lab(self, lab, runtime: str, isolation: str, busy: str) -> None:
        if busy or lab.status == "setup":
            colour, state = C.ACC2, busy or "préparation interrompue"
        elif lab.status == "error":
            colour, state = C.RED, lab.error or "erreur"
        else:
            colour, state = C.GREEN, "prêt"
        self._dot.setStyleSheet(f"color: {colour}; background: transparent;")
        self._name.setText(_short(lab.name, 24))
        self._meta.setText(f"{runtime}  ·  {isolation}")
        self.setToolTip(f"{lab.name} — {state}")

    def set_on(self, on: bool) -> None:
        self._on = on
        self._restyle()

    def _restyle(self) -> None:
        bg, edge = (C.PRI_GHO, C.PRI) if self._on else (C.PANEL, C.BORDER)
        self.setStyleSheet(f"QFrame#LabChip {{ background: {bg}; border: 1px solid {edge}; "
                           f"border-radius: 6px; }}"
                           f"QFrame#LabChip:hover {{ border: 1px solid {C.PRI_DIM if not self._on else C.PRI}; }}"
                           f"QLabel {{ background: transparent; color: {C.WHITE}; }}")

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.key)


class _LabCharts(QWidget):
    """Three charts under a comparison of LABORATOIRE, side by side:
        TEMPS MOYEN       a bar per version (its mean), its min–max as a whisker
        AU FIL DES ESSAIS each version's time along the lab's history
        MÉMOIRE MAX       a bar per version (peak memory of its runs)
    Everything comes from runs.jsonl — the comparison shown and the lab's
    history (lab.history) — never an estimate: a version with no figure has
    no bar. Colours are read from C at paint time (both themes)."""

    H = 196
    GAP = 18

    def __init__(self, api, parent=None):
        super().__init__(parent)
        self._api = api
        self._results: list[dict] = []
        self._history: list[dict] = []       # oldest first
        self.setFixedHeight(self.H)
        self.setMinimumWidth(420)

    def set_data(self, rec: dict | None, history: list[dict]) -> None:
        """rec: a comparison record; history: lab.history() (newest first)."""
        self._results = list((rec or {}).get("results") or [])
        self._history = list(reversed(history))
        self.setVisible(bool(self._results))
        self.update()

    @staticmethod
    def _series_colours() -> list[str]:
        return [C.PRI, C.ACC2, C.GREEN, C.PURPLE]

    def _time_of(self, r: dict) -> float:
        return float(r.get("mean", r.get("median", 0.0)))

    def paintEvent(self, _e):
        if not self._results:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = (self.width() - 2 * self.GAP) / 3
        panels = [QRectF(i * (w + self.GAP), 0, w, self.H) for i in range(3)]
        self._paint_times(p, panels[0])
        self._paint_trend(p, panels[1])
        self._paint_memory(p, panels[2])
        p.end()

    # ── Pieces shared by the three ──
    def _frame(self, p: QPainter, box: QRectF, title: str) -> QRectF:
        """The panel's title and base line; returns the plotting area."""
        f = _font(7, QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
        p.setFont(f)
        p.setPen(QColor(C.TEXT_DIM))
        p.drawText(QRectF(box.left(), box.top(), box.width(), 16),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        plot = QRectF(box.left() + 2, box.top() + 34, box.width() - 4, box.height() - 34 - 26)
        p.setPen(QPen(QColor(C.BORDER), 1))
        p.drawLine(QPointF(plot.left(), plot.bottom()), QPointF(plot.right(), plot.bottom()))
        return plot

    def _note(self, p: QPainter, plot: QRectF, text: str) -> None:
        p.setFont(_font(8))
        p.setPen(QColor(C.TEXT_DIM))
        p.drawText(plot, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)

    def _bars(self, p: QPainter, plot: QRectF, values: list[float | None], top: float,
              colours: list[QColor], labels: list[str]) -> list[QRectF]:
        """One bar per value (None: no bar) on plot, scaled to `top`; the
        version's name under it, its figure above. Returns each slot."""
        n = max(1, len(values))
        slot_w = plot.width() / n
        bar_w = min(34.0, slot_w * 0.46)
        slots = []
        fm = QFontMetricsF(_font(7))
        for i, (v, colour, label) in enumerate(zip(values, colours, labels)):
            slot = QRectF(plot.left() + i * slot_w, plot.top(), slot_w, plot.height())
            slots.append(slot)
            p.setFont(_mono(7))
            p.setPen(QColor(C.TEXT_MED))
            name = fm.elidedText(self._results[i]["target"], Qt.TextElideMode.ElideMiddle, slot_w - 4)
            p.drawText(QRectF(slot.left(), plot.bottom() + 4, slot_w, 14),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, name)
            if v is None:
                p.setFont(_font(7))
                p.setPen(QColor(C.TEXT_DIM))
                p.drawText(QRectF(slot.left(), plot.bottom() - 18, slot_w, 14),
                           Qt.AlignmentFlag.AlignHCenter, "—")
                continue
            h = max(1.5, plot.height() * v / top) if top > 0 else 1.5
            bar = QRectF(slot.center().x() - bar_w / 2, plot.bottom() - h, bar_w, h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colour)
            p.drawRoundedRect(bar, 2, 2)
            p.setFont(_font(7, QFont.Weight.Bold))
            p.setPen(QColor(C.WHITE))
            p.drawText(QRectF(slot.left(), bar.top() - 16, slot_w, 14),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom, label)
        return slots

    # ── The three charts ──
    def _paint_times(self, p: QPainter, box: QRectF) -> None:
        plot = self._frame(p, box, "TEMPS MOYEN · MIN–MAX")
        res = self._results
        top = max(r["max"] for r in res) * 1.18 or 1.0
        fastest = min((self._time_of(r) for r in res if r["ok"]), default=None)
        colours = []
        for r in res:
            c = QColor(C.RED if not r["ok"] else C.PRI)
            if r["ok"] and self._time_of(r) != fastest:
                c.setAlpha(120)
            colours.append(c)
        fmt = self._api.fmt_seconds
        slots = self._bars(p, plot, [self._time_of(r) for r in res], top, colours,
                           ["" for _ in res])
        # The whisker: from the fastest run to the slowest, and the mean's figure.
        p.setPen(QPen(QColor(C.TEXT_MED), 1))
        for r, slot in zip(res, slots):
            x = slot.center().x()
            y1 = plot.bottom() - plot.height() * r["min"] / top
            y2 = plot.bottom() - plot.height() * r["max"] / top
            p.drawLine(QPointF(x, y1), QPointF(x, y2))
            for y in (y1, y2):
                p.drawLine(QPointF(x - 5, y), QPointF(x + 5, y))
            p.setFont(_font(7, QFont.Weight.Bold))
            p.setPen(QColor(C.WHITE))
            p.drawText(QRectF(slot.left(), y2 - 16, slot.width(), 14),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                       fmt(self._time_of(r)))
            p.setPen(QPen(QColor(C.TEXT_MED), 1))

    def _paint_trend(self, p: QPainter, box: QRectF) -> None:
        plot = self._frame(p, box, "AU FIL DES ESSAIS")
        targets = [r["target"] for r in self._results][:4]
        # Each record of the history where a version ran without error is a
        # step of the x axis: a comparison (its mean) or a run of that file.
        steps: list[dict[str, float]] = []
        for rec in self._history:
            point = {}
            if rec.get("kind") == "compare":
                for r in rec.get("results") or []:
                    if r.get("target") in targets and r.get("ok"):
                        point[r["target"]] = self._time_of(r)
            elif (rec.get("kind") == "run" and rec.get("target") in targets
                  and rec.get("exit") == 0 and not rec.get("timed_out") and not rec.get("stopped")):
                point[rec["target"]] = float(rec.get("seconds") or 0.0)
            if point:
                steps.append(point)
        steps = steps[-30:]
        if not steps:
            self._note(p, plot, "Aucune exécution réussie à suivre.")
            return
        top = max(v for s in steps for v in s.values()) * 1.15 or 1.0
        n = len(steps)

        def at(i: int, v: float) -> QPointF:
            x = plot.left() + (plot.width() * (i + 0.5) / n)
            return QPointF(x, plot.bottom() - plot.height() * v / top)

        colours = self._series_colours()
        for k, t in enumerate(targets):
            pts = [at(i, s[t]) for i, s in enumerate(steps) if t in s]
            colour = QColor(colours[k % len(colours)])
            if len(pts) > 1:
                p.setPen(QPen(colour, 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPolyline(QPolygonF(pts))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colour)
            for pt in pts:
                p.drawEllipse(pt, 2.6, 2.6)
        p.setFont(_font(7))
        p.setPen(QColor(C.TEXT_DIM))
        p.drawText(QRectF(plot.left(), plot.top() - 16, plot.width(), 14),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                   f"max {self._api.fmt_seconds(top / 1.15)}  ·  {n} essai{'s' if n > 1 else ''}")
        # The legend under the axis: a coloured square and the version's name.
        fm = QFontMetricsF(_mono(7))
        x = plot.left()
        each = plot.width() / max(1, len(targets))
        for k, t in enumerate(targets):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(colours[k % len(colours)]))
            p.drawRect(QRectF(x, plot.bottom() + 8, 7, 7))
            p.setFont(_mono(7))
            p.setPen(QColor(C.TEXT_MED))
            p.drawText(QRectF(x + 11, plot.bottom() + 4, each - 14, 14),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                       fm.elidedText(t, Qt.TextElideMode.ElideMiddle, each - 14))
            x += each

    def _paint_memory(self, p: QPainter, box: QRectF) -> None:
        plot = self._frame(p, box, "MÉMOIRE MAX")
        peaks = [r.get("peak_mb") for r in self._results]
        if not any(peaks):
            self._note(p, plot, "Pas mesurée pour cette comparaison "
                                "(Windows, ou faite avant cette version de Jarvis).")
            return
        top = max(v for v in peaks if v) * 1.18
        colour = QColor(C.ACC2)
        self._bars(p, plot, peaks, top, [colour] * len(peaks),
                   [self._api.fmt_mb(v) if v else "" for v in peaks])


class LabPage(QWidget):
    """LABORATOIRE: environments of their own, where code is tried without
    touching the computer. actions/lab.py does the work; Jarvis's `lab` tool
    and this page share it, so what one does the other shows as it happens.

    The strip at the top lists the labs; + NOUVEAU LABO designs one in a few
    clicks: a template (lab.TEMPLATES: Flask, FastAPI, React + Vite…), or a
    language, an isolation level (the safest the computer offers is marked),
    packages picked among suggestions, the internet while scripts run, a
    time limit.

    Below, the bench of the lab selected: its packages (add, remove), for a
    web template its server (▶ LANCER LE SERVEUR, then OUVRIR in the
    browser, on 127.0.0.1 only), its files in an editor, ▶ EXÉCUTER with the
    output as it comes, ⇄ COMPARER to run two versions or more side by side
    (time, memory, same output or not — with charts, _LabCharts, drawn from
    runs.jsonl only), and its history. Long work runs on a thread; its lines
    come back through lab.subscribe(), and the page reads the labs again
    every two seconds while it is on screen — a file changed outside shows
    too."""

    back = pyqtSignal()
    message = pyqtSignal(str)              # one line for the activity log
    _event = pyqtSignal(str, str, str)     # lab.subscribe() → the Qt thread
    _failed = pyqtSignal(str, str)         # (lab key, what went wrong) from a worker
    _found = pyqtSignal(object)            # lab.isolations() answered
    _created = pyqtSignal(str)             # a lab was made: put it on the bench

    _ISO_TEXT = {
        "docker": "Le plus étanche : le code ne voit que le dossier du labo. "
                  "1 Go de mémoire, 2 processeurs.",
        "sandbox": "Système en lecture seule, ton dossier personnel caché. "
                   "Rien à télécharger.",
        "folder": "Paquets séparés seulement : le code s'exécute normalement "
                  "et peut lire tes fichiers.",
    }
    _TIMEOUTS = ((30, "30 s"), (60, "1 min"), (300, "5 min"))
    _KIND_GLYPH = {"run": "▶", "compare": "⇄", "install": "+", "setup": "⚙", "serve": "◎"}

    def __init__(self, parent=None):
        super().__init__(parent)
        from actions import lab
        self._api = lab
        self._labs: dict[str, object] = {}     # key → Lab, last used first
        self._order: list[str] = []
        self._key = ""                         # the lab on the bench
        self._file = ""                        # the file in the editor
        self._saved_text = ""                  # that file as on disk
        self._file_mtime = 0.0
        self._loading = False                  # the editor is being filled, not typed in
        self._stamp = None
        self._iso: dict[str, tuple[bool, str]] = {}
        self._confirm = ""                     # what was clicked once: "lab:<key>", "file:<name>"
        # Output waiting for the console: (lab key, line), None for a line
        # when a new piece of work starts — the console is emptied there.
        self._lines: list[tuple[str, str | None]] = []
        self._lines_lock = threading.Lock()
        self._mine: set[str] = set()           # labs whose work this page started
        self._pick = {"runtime": "python", "isolation": "", "network": False, "timeout": 60,
                      "template": ""}
        self.setObjectName("LabPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#LabPage {{ background: {C.BG}; }}")
        self._field_css = f"""
            QLineEdit {{ background: {C.INPUT}; color: {C.TEXT};
                border: 1px solid {C.BORDER}; border-radius: 4px; padding: 3px 8px; }}
            QLineEdit:focus {{ border: 1px solid {C.PRI}; }}
            QLineEdit:disabled {{ color: {C.TEXT_DIM}; }}
        """
        self._primary_css = f"""
            QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI};
                border: 1px solid {C.PRI}; border-radius: 4px; padding: 0 14px; }}
            QPushButton:hover {{ background: {C.PRI}; color: {C.BG}; }}
            QPushButton:disabled {{ background: transparent; color: {C.TEXT_DIM};
                border-color: {C.BORDER}; }}
        """
        self._scroll_css = f"""
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ background: {C.BG}; width: 6px; border: none; }}
            QScrollBar::handle:vertical {{ background: {C.BORDER_B}; border-radius: 3px;
                min-height: 24px; }}
            QScrollBar::handle:vertical:hover {{ background: {C.PRI}; }}
            QScrollBar:horizontal {{ background: {C.BG}; height: 6px; border: none; }}
            QScrollBar::handle:horizontal {{ background: {C.BORDER_B}; border-radius: 3px;
                min-width: 24px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; }}
        """

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_top())
        self._stage = QWidget()
        self._stage.installEventFilter(self)
        outer.addWidget(self._stage, stretch=1)
        self._scroll = QScrollArea(self._stage)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(self._scroll_css)
        body = QWidget()
        body.setObjectName("LabBody")
        body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        body.setStyleSheet(f"QWidget#LabBody {{ background: {C.BG}; }}")
        self._body = QVBoxLayout(body)
        self._body.setContentsMargins(16, 12, 16, 18)
        self._body.setSpacing(12)
        self._scroll.setWidget(body)
        self._toast = _GraphToast(self._stage)

        self._body.addWidget(self._build_strip())
        # Not a QStackedWidget: that one is as tall as the bench even while
        # the designer shows, and stretches its tiles.
        self._designer = self._build_designer()
        self._bench = self._build_bench()
        self._body.addWidget(self._designer)
        self._body.addWidget(self._bench)
        self._body.addStretch()

        # Queued even from this thread: a file saved here is announced while
        # the save is still under way, and must not be read back mid-save.
        self._event.connect(self._on_event, Qt.ConnectionType.QueuedConnection)
        self._failed.connect(self._on_failed)
        self._found.connect(self._on_found)
        self._created.connect(self._on_created)
        lab.subscribe(self._listen)
        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(60)
        self._flush_timer.timeout.connect(self._flush)
        self._flush_timer.start()
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._poll)
        # Docker is asked once (up to six seconds), off this thread.
        threading.Thread(target=lambda: self._found.emit(lab.isolations()), daemon=True,
                         name="lab-isolations").start()
        self._reload()
        if self._order:
            self._show_bench(self._order[0])
        else:
            self._new_lab()

    # ── Small builders ──
    def _button(self, text: str, tip: str, slot, colour: str = "", h: int = 28) -> QPushButton:
        b = QPushButton(text)
        b.setFixedHeight(h)
        b.setFont(_font(8, QFont.Weight.Bold))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip(tip)
        b.setStyleSheet(_ghost_style(colour).replace("text-align: left", "text-align: center"))
        b.clicked.connect(slot)
        return b

    def _primary(self, text: str, slot, h: int = 32) -> QPushButton:
        b = QPushButton(text)
        b.setFixedHeight(h)
        b.setFont(_font(8, QFont.Weight.Bold))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(self._primary_css)
        b.clicked.connect(slot)
        return b

    def _chip(self, text: str, checkable: bool = True) -> QPushButton:
        b = QPushButton(text)
        b.setCheckable(checkable)
        b.setFixedHeight(26)
        b.setFont(_font(8))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 13px; padding: 0 11px; }}
            QPushButton:hover {{ color: {C.PRI}; border-color: {C.BORDER_B}; }}
            QPushButton:checked {{ background: {C.PRI_GHO}; color: {C.PRI}; border-color: {C.PRI}; }}
            QPushButton:disabled {{ color: {C.BORDER_B}; border-color: {C.BORDER}; }}
        """)
        return b

    def _line(self, placeholder: str) -> QLineEdit:
        w = QLineEdit()
        w.setPlaceholderText(placeholder)
        w.setFont(_font(9))
        w.setFixedHeight(30)
        w.setStyleSheet(self._field_css)
        return w

    def _label(self, text: str) -> QLabel:
        lbl = _caps(8, C.PRI, spacing=1.6)
        lbl.setText(text)
        return lbl

    def _row(self, *widgets, stretch_last: bool = False, spacing: int = 6) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(spacing)
        for w in widgets:
            row.addWidget(w)
        if not stretch_last:
            row.addStretch()
        return row

    @staticmethod
    def _shrinkable(w: QWidget) -> QWidget:
        """A one-line text that may be cut rather than widen the page (its
        whole text stays in the tooltip, set by the caller)."""
        w.setSizePolicy(QSizePolicy.Policy.Ignored, w.sizePolicy().verticalPolicy())
        w.setMinimumWidth(40)
        return w

    def _show_page(self, bench: bool) -> None:
        """The bench of a lab, or the designer of a new one."""
        self._designer.setVisible(not bench)
        self._bench.setVisible(bench)

    def _on_bench(self) -> bool:
        return not self._bench.isHidden()

    @staticmethod
    def _clear(lay) -> None:
        while lay.count():
            item = lay.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
            elif item.layout() is not None:
                LabPage._clear(item.layout())

    # ── The top bar, the strip of labs ──
    def _build_top(self) -> QWidget:
        w = QWidget()
        w.setObjectName("LabTop")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setStyleSheet(f"QWidget#LabTop {{ background: {C.DARK}; "
                        f"border-bottom: 1px solid {C.BORDER}; }}")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(16, 8, 12, 8)
        lay.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(2)
        row = QHBoxLayout()
        row.setSpacing(12)
        title = _caps(12, C.PRI, spacing=2.4)
        title.setText("LABORATOIRE")
        row.addWidget(title)
        self._count = _caps(8, C.TEXT_MED, QFont.Weight.DemiBold, spacing=1.2)
        row.addWidget(self._count)
        row.addStretch()
        col.addLayout(row)
        hint = _text_label(8, C.TEXT_DIM, "Des environnements isolés pour installer, tester et "
                                          "comparer du code sans toucher à ton système")
        hint.setWordWrap(True)
        col.addWidget(hint)
        lay.addLayout(col, stretch=1)
        lay.addWidget(self._button("+  NOUVEAU LABO", "Concevoir un nouveau labo", self._new_lab))
        back = QPushButton("✕  RETOUR")
        back.setFont(_font(8, QFont.Weight.Bold))
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.setStyleSheet(f"""
            QPushButton {{ color: {C.TEXT_DIM}; background: transparent; border: none;
                padding: 2px 6px; }}
            QPushButton:hover {{ color: {C.PRI}; }}
        """)
        back.clicked.connect(self.back.emit)
        lay.addWidget(back)
        return w

    def _build_strip(self) -> QWidget:
        self._strip_scroll = QScrollArea()
        self._strip_scroll.setWidgetResizable(True)
        self._strip_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._strip_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._strip_scroll.setFixedHeight(58)
        self._strip_scroll.setStyleSheet(self._scroll_css)
        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        self._strip = QHBoxLayout(inner)
        self._strip.setContentsMargins(0, 0, 0, 6)
        self._strip.setSpacing(8)
        self._strip_scroll.setWidget(inner)
        self._chips: dict[str, _LabChip] = {}
        return self._strip_scroll

    # ── The designer ──
    def _build_designer(self) -> Card:
        card = Card("Nouveau labo", pad=16)
        self._designer_close = card.add_link("✕", self._close_designer)
        self._designer_close.setToolTip("Revenir au labo ouvert")
        body = card.body
        body.setSpacing(8)
        intro = _text_label(9, C.TEXT_MED,
                            "Pars d'un modèle ou compose ton labo : tout se change ensuite.")
        intro.setWordWrap(True)
        body.addWidget(intro)

        body.addWidget(self._label("MODÈLES"))
        presets = QGridLayout()
        presets.setSpacing(6)
        self._tpl_chips: dict[str, QPushButton] = {}
        for i, (key, tpl) in enumerate(self._api.TEMPLATES.items()):
            b = self._chip(tpl["label"])
            pkgs = ", ".join(tpl["packages"])
            b.setToolTip(f"{tpl['about']}.\n{self._api.RUNTIMES[tpl['runtime']]['label']}"
                         + (f" avec {pkgs}" if pkgs else ", sans paquet")
                         + (" · serveur web sur 127.0.0.1" if "port" in tpl else "")
                         + "\nUn second clic le retire.")
            b.clicked.connect(lambda _=False, k=key: self._apply_template(k))
            presets.addWidget(b, i // 4, i % 4)
            self._tpl_chips[key] = b
        body.addLayout(presets)

        body.addWidget(self._label("NOM"))
        self._name_edit = self._line("Labo 1")
        self._name_edit.setMaxLength(48)
        self._name_edit.textChanged.connect(self._refresh_summary)
        body.addWidget(self._name_edit)

        body.addWidget(self._label("LANGAGE"))
        grid = QGridLayout()
        grid.setSpacing(8)
        self._rt_tiles: dict[str, _ChoiceTile] = {}
        for i, (key, rt) in enumerate(self._api.RUNTIMES.items()):
            tile = _ChoiceTile(key, rt["label"])
            tile.setMinimumHeight(58)
            tile.clicked.connect(self._pick_runtime)
            grid.addWidget(tile, 0, i)
            self._rt_tiles[key] = tile
        body.addLayout(grid)

        body.addWidget(self._label("ISOLATION"))
        grid = QGridLayout()
        grid.setSpacing(8)
        self._iso_tiles: dict[str, _ChoiceTile] = {}
        for i, (key, iso) in enumerate(self._api.ISOLATIONS.items()):
            tile = _ChoiceTile(key, iso["label"], self._ISO_TEXT[key])
            tile.setMinimumHeight(92)
            tile.clicked.connect(self._pick_isolation)
            grid.addWidget(tile, 0, i)
            self._iso_tiles[key] = tile
        body.addLayout(grid)

        self._pkg_label = self._label("PAQUETS")
        body.addWidget(self._pkg_label)
        self._pkg_edit = self._line("numpy, pandas==2.2 …  (séparés par des virgules)")
        self._pkg_edit.textChanged.connect(self._sync_suggestions)
        body.addWidget(self._pkg_edit)
        self._suggest_box = QWidget()
        self._suggest_box.setStyleSheet("background: transparent;")
        self._suggest = QGridLayout(self._suggest_box)
        self._suggest.setContentsMargins(0, 0, 0, 0)
        self._suggest.setSpacing(6)
        body.addWidget(self._suggest_box)
        self._sug_chips: dict[str, QPushButton] = {}

        body.addWidget(self._label("PENDANT LES ESSAIS"))
        self._net_off, self._net_on = self._chip("Internet coupé"), self._chip("Internet autorisé")
        self._net_group = QButtonGroup(self)
        for b, on in ((self._net_off, False), (self._net_on, True)):
            self._net_group.addButton(b)
            b.clicked.connect(lambda _=False, v=on: self._set_pick("network", v))
        self._time_group = QButtonGroup(self)
        self._time_chips = []
        for secs, text in self._TIMEOUTS:
            b = self._chip(f"{text} max")
            self._time_group.addButton(b)
            b.clicked.connect(lambda _=False, v=secs: self._set_pick("timeout", v))
            self._time_chips.append((secs, b))
        body.addLayout(self._row(self._net_off, self._net_on, _text_label(8, C.BORDER_B, "│"),
                                 *(b for _, b in self._time_chips)))
        self._net_note = _text_label(8, C.ACC2)
        self._net_note.setWordWrap(True)
        body.addWidget(self._net_note)

        body.addSpacing(4)
        foot = QHBoxLayout()
        foot.setSpacing(10)
        self._summary = _text_label(8, C.TEXT_MED)
        self._summary.setWordWrap(True)
        foot.addWidget(self._summary, stretch=1)
        self._create_btn = self._primary("CRÉER LE LABO", self._create)
        foot.addWidget(self._create_btn)
        body.addLayout(foot)
        return card

    def _unique_name(self, base: str) -> str:
        """`base`, or `base 2`, `base 3`… — the first no lab has."""
        taken = {self._api._fold(lab.name) for lab in self._labs.values()}
        taken |= {self._api._fold(key) for key in self._labs}
        name, k = base, 2
        while self._api._fold(name) in taken:
            name, k = f"{base} {k}", k + 1
        return name

    def _default_name(self) -> str:
        return self._unique_name(f"Labo {len(self._labs) + 1}")

    def _new_lab(self) -> None:
        if self._pick["template"]:                     # each new lab starts without one
            self._pick["template"] = ""
            self._pkg_edit.clear()
        self._name_edit.setText(self._default_name())
        self._show_page(bench=False)
        self._designer_close.setVisible(bool(self._labs))
        for chip in self._chips.values():
            chip.set_on(False)
        self._refresh_designer()
        self._scroll.verticalScrollBar().setValue(0)
        self._name_edit.setFocus()
        self._name_edit.selectAll()

    def _close_designer(self) -> None:
        if self._labs:
            self._show_bench(self._key or self._order[0])

    def _apply_template(self, key: str) -> None:
        """A template picked (or, clicked again, dropped): its language, its
        packages in the field, its name when the lab has no name of its own."""
        api = self._api
        labels = {t["label"] for t in api.TEMPLATES.values()}

        def default_name(name: str) -> bool:
            base = re.sub(r" \d+$", "", name)
            return not name or bool(re.fullmatch(r"Labo \d+( \d+)?", name)) or base in labels

        name = self._name_edit.text().strip()
        if self._pick["template"] == key:              # dropped
            self._pick["template"] = ""
            self._pkg_edit.clear()
            if default_name(name):
                self._name_edit.setText(self._default_name())
        else:
            tpl = api.TEMPLATES[key]
            self._pick["template"], self._pick["runtime"] = key, tpl["runtime"]
            self._pkg_edit.setText(", ".join(tpl["packages"]))
            if default_name(name):
                self._name_edit.setText(self._unique_name(tpl["label"]))
        self._refresh_designer()

    def _pick_runtime(self, key: str) -> None:
        if key != self._pick["runtime"]:
            self._pick["runtime"] = key
            self._pick["template"] = ""                # a template has its language
            self._pkg_edit.clear()
        self._refresh_designer()

    def _pick_isolation(self, key: str) -> None:
        self._pick["isolation"] = key
        self._refresh_designer()

    def _network_picked(self) -> bool:
        """The internet while scripts run: what was picked — always open in
        a plain folder, which cannot cut it."""
        return self._pick["network"] or self._pick["isolation"] == "folder"

    def _set_pick(self, what: str, value) -> None:
        self._pick[what] = value
        self._refresh_designer()

    def _refresh_designer(self) -> None:
        """Every tile, chip and note of the designer from self._pick and what
        the computer offers."""
        api, pick = self._api, self._pick
        known = bool(self._iso)
        if known and not (pick["isolation"] and self._iso.get(pick["isolation"], (False,))[0]):
            pick["isolation"] = api.best_isolation(self._iso)
        best = api.best_isolation(self._iso) if known else ""
        for key, tile in self._iso_tiles.items():
            ok, why = self._iso.get(key, (False, "vérification…"))
            tile.set_ok(ok, why)
            tile.set_on(key == pick["isolation"])
            if not known:
                tile.set_badge("vérification…", C.TEXT_DIM)
            elif not ok:
                tile.set_badge("indisponible", C.TEXT_DIM)
                tile.set_text(why)
            else:
                tile.set_badge("recommandé" if key == best else "", C.GREEN)
                tile.set_text(self._ISO_TEXT[key])
        iso = pick["isolation"] or "folder"
        for key, tile in self._rt_tiles.items():
            ok, why = api.runtime_ok(key, iso)
            version = api.runtime_version(key, iso) if ok else ""
            tile.set_ok(ok, why)
            tile.set_text(why if not ok else
                          {"python": f"{version} · paquets pip", "node": f"{version} · paquets npm",
                           "shell": "bash · sans paquets"}[key])
        if not api.runtime_ok(pick["runtime"], iso)[0]:
            pick["runtime"] = "python"                 # Python always runs
        if pick["template"] and api.TEMPLATES[pick["template"]]["runtime"] != pick["runtime"]:
            pick["template"] = ""                      # its language cannot run here
        for key, b in self._tpl_chips.items():
            b.setChecked(key == pick["template"])
            b.setEnabled(api.runtime_ok(api.TEMPLATES[key]["runtime"], iso)[0])
        for key, tile in self._rt_tiles.items():
            tile.set_on(key == pick["runtime"])
        shell = pick["runtime"] == "shell"
        self._pkg_label.setVisible(not shell)
        self._pkg_edit.setVisible(not shell)
        self._suggest_box.setVisible(not shell)
        self._fill_suggestions()
        folder = pick["isolation"] == "folder"
        self._net_off.setEnabled(not folder)
        (self._net_on if self._network_picked() else self._net_off).setChecked(True)
        self._net_note.setText("Un dossier isolé ne peut pas couper internet : seul un conteneur "
                               "ou le bac à sable le peut." if folder else
                               ("Internet reste ouvert pour installer les paquets." if
                                not self._network_picked() else ""))
        self._net_note.setVisible(bool(self._net_note.text()))
        for secs, b in self._time_chips:
            b.setChecked(secs == pick["timeout"])
        self._refresh_summary()

    def _fill_suggestions(self) -> None:
        runtime = self._pick["runtime"]
        if getattr(self, "_sug_for", None) != runtime:
            self._sug_for = runtime
            self._clear(self._suggest)
            self._sug_chips = {}
            for i, name in enumerate(self._api.RUNTIMES[runtime]["suggest"]):
                b = self._chip(name)
                b.setToolTip(f"Ajouter {name} aux paquets")
                b.toggled.connect(lambda on, n=name: self._toggle_suggestion(n, on))
                self._suggest.addWidget(b, i // 6, i % 6)
                self._sug_chips[name] = b
        self._sync_suggestions()

    def _packages_typed(self) -> list[str]:
        return self._api.split_packages(self._pkg_edit.text())

    def _sync_suggestions(self) -> None:
        bases = {self._api.package_base(p, self._pick["runtime"]) for p in self._packages_typed()}
        for name, b in self._sug_chips.items():
            b.blockSignals(True)
            b.setChecked(name in bases)
            b.blockSignals(False)
        self._refresh_summary()

    def _toggle_suggestion(self, name: str, on: bool) -> None:
        rt = self._pick["runtime"]
        pkgs = [p for p in self._packages_typed() if self._api.package_base(p, rt) != name]
        if on:
            pkgs.append(name)
        self._pkg_edit.setText(", ".join(pkgs))

    def _refresh_summary(self) -> None:
        api, pick = self._api, self._pick
        iso = pick["isolation"]
        pkgs = [] if pick["runtime"] == "shell" else self._packages_typed()
        parts = ([f"modèle {api.TEMPLATES[pick['template']]['label']}"] if pick["template"] else []) + [
                 f"{api.RUNTIMES[pick['runtime']]['label']} "
                 f"{api.runtime_version(pick['runtime'], iso or 'folder')}".strip(),
                 api.ISOLATIONS[iso]["label"] if iso else "isolation : vérification…",
                 (", ".join(pkgs) if pkgs else "aucun paquet"),
                 "internet autorisé" if self._network_picked() else "internet coupé",
                 dict(self._TIMEOUTS).get(pick["timeout"], f"{pick['timeout']} s") + " max"]
        self._summary.setText("  ·  ".join(parts))
        self._create_btn.setEnabled(bool(iso) and bool(self._name_edit.text().strip()))

    def _create(self) -> None:
        api, pick = self._api, dict(self._pick, network=self._network_picked())
        name = self._name_edit.text().strip() or self._default_name()
        packages = [] if pick["runtime"] == "shell" else self._packages_typed()
        self._create_btn.setEnabled(False)
        self._create_btn.setText("CRÉATION…")
        self._mine.add(api._folder_name(name))     # not one of Jarvis's, when it appears

        def work():
            try:
                lab = api.create(name, pick["runtime"], pick["isolation"], packages,
                                 network=pick["network"], timeout=pick["timeout"],
                                 template=pick["template"])
            except api.LabError as e:
                self._failed.emit("", str(e))
                return
            self._created.emit(lab.key)
            try:
                api.setup(lab)
            except api.LabError:
                pass                                   # shown on the bench, in red
            except Exception as e:                     # noqa: BLE001 — shown, never fatal
                self._failed.emit(lab.key, str(e))

        threading.Thread(target=work, daemon=True, name="lab-create").start()

    def _on_created(self, key: str) -> None:
        self._create_btn.setText("CRÉER LE LABO")
        self._reload()
        self._show_bench(key)
        lab = self._labs.get(key)
        if lab is not None:
            self._toast.show_message(f"Labo <b style='color:{C.WHITE}'>« {html.escape(lab.name)} »</b> "
                                     f"créé — préparation de son environnement…", C.PRI, "flask")
            self.message.emit(f"SYS: Laboratoire — « {lab.name} » créé "
                              f"({self._api.RUNTIMES[lab.runtime]['label']}, "
                              f"{self._api.ISOLATIONS[lab.isolation]['label']}).")

    def _on_found(self, found) -> None:
        self._iso = dict(found)
        self._refresh_designer()

    # ── The bench ──
    def _build_bench(self) -> QWidget:
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)
        col.addWidget(self._build_head())
        col.addWidget(self._build_editor())
        col.addWidget(self._build_output())
        col.addWidget(self._build_history())
        return w

    def _build_head(self) -> Card:
        card = Card(pad=16)
        body = card.body
        body.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(10)
        title = QVBoxLayout()
        title.setSpacing(0)
        self._lab_name = self._shrinkable(QLabel())
        self._lab_name.setFont(_display(15, QFont.Weight.Bold))
        self._lab_name.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
        title.addWidget(self._lab_name)
        self._lab_state = self._shrinkable(QLabel())
        self._lab_state.setFont(_font(7, QFont.Weight.Bold))
        title.addWidget(self._lab_state)
        top.addLayout(title, stretch=1)
        top.addWidget(self._button("DOSSIER", "Ouvrir le dossier du labo", self._open_folder))
        self._rebuild_btn = self._button("RÉINSTALLER", "Refaire l'environnement du labo et "
                                         "réinstaller ses paquets", self._rebuild)
        top.addWidget(self._rebuild_btn)
        self._del_lab_btn = self._button("SUPPRIMER", "", self._delete_lab, C.MUTED_C)
        top.addWidget(self._del_lab_btn)
        body.addLayout(top)
        self._lab_meta = _text_label(8, C.TEXT_MED)
        self._lab_meta.setWordWrap(True)
        body.addWidget(self._lab_meta)
        self._lab_error = _text_label(8, C.RED)
        self._lab_error.setWordWrap(True)
        self._lab_error.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.addWidget(self._lab_error)

        # A web template's server: started here, opened in the browser.
        self._serve_box = QWidget()
        self._serve_box.setStyleSheet("background: transparent;")
        row = QHBoxLayout(self._serve_box)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(8)
        self._serve_btn = self._primary("▶  LANCER LE SERVEUR", self._serve, h=28)
        row.addWidget(self._serve_btn)
        self._serve_url = self._shrinkable(_text_label(9, C.TEXT_MED))
        self._serve_url.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(self._serve_url, stretch=1)
        self._open_btn = self._button("OUVRIR ↗", "Ouvrir l'adresse du serveur dans le navigateur",
                                      self._open_server)
        row.addWidget(self._open_btn)
        body.addWidget(self._serve_box)

        self._pkgs_head = self._label("PAQUETS")
        body.addWidget(self._pkgs_head)
        self._pkgs_box = QWidget()
        self._pkgs_box.setStyleSheet("background: transparent;")
        self._pkgs = QGridLayout(self._pkgs_box)
        self._pkgs.setContentsMargins(0, 0, 0, 0)
        self._pkgs.setSpacing(6)
        self._pkgs.setColumnStretch(4, 1)          # the chips keep their width
        body.addWidget(self._pkgs_box)
        self._add_pkg = self._line("Ajouter : httpx, numpy==2.1 …")
        self._add_pkg.returnPressed.connect(self._install)
        self._install_btn = self._button("+  INSTALLER", "Installer ces paquets dans le labo "
                                         "(internet ouvert le temps de l'installation)", self._install)
        self._pkgs_row = QWidget()
        self._pkgs_row.setStyleSheet("background: transparent;")
        row = QHBoxLayout(self._pkgs_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self._add_pkg, stretch=1)
        row.addWidget(self._install_btn)
        body.addWidget(self._pkgs_row)

        body.addWidget(self._label("PENDANT LES ESSAIS"))
        self._b_net_off, self._b_net_on = self._chip("Internet coupé"), self._chip("Internet autorisé")
        group = QButtonGroup(card)
        for b, on in ((self._b_net_off, False), (self._b_net_on, True)):
            group.addButton(b)
            b.clicked.connect(lambda _=False, v=on: self._configure(network=v))
        group = QButtonGroup(card)
        self._b_time = []
        for secs, text in self._TIMEOUTS:
            b = self._chip(f"{text} max")
            group.addButton(b)
            b.clicked.connect(lambda _=False, v=secs: self._configure(timeout=v))
            self._b_time.append((secs, b))
        body.addLayout(self._row(self._b_net_off, self._b_net_on, _text_label(8, C.BORDER_B, "│"),
                                 *(b for _, b in self._b_time)))
        return card

    def _build_editor(self) -> Card:
        card = Card("Fichiers", pad=14)
        self._new_file_link = card.add_link("+ FICHIER", self._ask_new_file)
        self._new_file_link.setToolTip("Créer un fichier dans le labo")
        self._variant_link = card.add_link("⧉ VARIANTE", self._make_variant)
        self._variant_link.setToolTip("Copier ce fichier en variante, pour essayer une autre "
                                      "version et la comparer")
        self._del_file_link = card.add_link("✕ SUPPRIMER", self._delete_file)
        for link in (self._variant_link, self._del_file_link):
            link.setStyleSheet(link.styleSheet() + f"QPushButton:disabled {{ color: {C.TEXT_DIM}; }}")
        body = card.body
        body.setSpacing(8)
        tabs = QScrollArea()
        tabs.setWidgetResizable(True)
        tabs.setFrameShape(QFrame.Shape.NoFrame)
        tabs.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tabs.setFixedHeight(36)
        tabs.setStyleSheet(self._scroll_css)
        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        self._tabs = QHBoxLayout(inner)
        self._tabs.setContentsMargins(0, 0, 0, 4)
        self._tabs.setSpacing(6)
        tabs.setWidget(inner)
        body.addWidget(tabs)
        self._tab_group = QButtonGroup(card)
        self._tab_btns: dict[str, QPushButton] = {}
        self._new_file_edit = self._line("nom du fichier, ex. essai.py — Entrée pour créer")
        self._new_file_edit.returnPressed.connect(self._create_file)
        self._new_file_edit.hide()
        body.addWidget(self._new_file_edit)

        self._editor = _CodeEdit()
        self._editor.setMinimumHeight(260)
        self._editor.setStyleSheet(f"""
            QPlainTextEdit {{ background: {C.INPUT}; color: {C.TEXT};
                border: 1px solid {C.BORDER}; border-radius: 4px; padding: 6px;
                selection-background-color: {C.PRI_DIM}; }}
            QPlainTextEdit:focus {{ border: 1px solid {C.PRI_DIM}; }}
        """ + self._scroll_css.replace("QScrollArea", "QPlainTextEdit"))
        self._editor.textChanged.connect(self._edited)
        self._editor.save_asked.connect(self._save_file)
        body.addWidget(self._editor)
        self._reload_bar = QPushButton("Ce fichier a changé sur le disque (Jarvis l'a peut-être "
                                       "modifié) — cliquer pour recharger")
        self._reload_bar.setFont(_font(8))
        self._reload_bar.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reload_bar.setStyleSheet(f"QPushButton {{ background: {C.WARN_BG}; color: {C.ACC2}; "
                                       f"border: 1px solid {C.ACC2}; border-radius: 4px; "
                                       f"padding: 5px 10px; text-align: left; }}")
        self._reload_bar.clicked.connect(lambda: self._open_file(self._file))
        self._reload_bar.hide()
        body.addWidget(self._reload_bar)

        run = QHBoxLayout()
        run.setSpacing(6)
        self._run_btn = self._primary("▶  EXÉCUTER", self._run, h=30)
        self._run_btn.setToolTip("Enregistrer puis exécuter ce fichier dans le labo")
        run.addWidget(self._run_btn)
        self._args = self._line("arguments (facultatif)")
        self._args.returnPressed.connect(self._run)
        run.addWidget(self._args, stretch=1)
        self._cmp_btn = self._button("⇄  COMPARER", "Exécuter plusieurs versions à la suite et "
                                     "les comparer : durée, réussite, même sortie",
                                     self._toggle_compare, h=30)
        self._cmp_btn.setCheckable(True)
        run.addWidget(self._cmp_btn)
        self._stop_btn = self._button("■  ARRÊTER", "Arrêter ce qui tourne dans le labo",
                                      self._stop, C.MUTED_C, h=30)
        self._stop_btn.hide()
        run.addWidget(self._stop_btn)
        body.addLayout(run)
        self._file_state = _text_label(8, C.TEXT_DIM)
        self._file_state.setWordWrap(True)
        body.addWidget(self._file_state)

        self._cmp_box = QFrame()
        self._cmp_box.setObjectName("LabCompare")
        self._cmp_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._cmp_box.setStyleSheet(f"QFrame#LabCompare {{ background: {C.PANEL2}; "
                                    f"border: 1px solid {C.BORDER}; border-radius: 6px; }}")
        box = QVBoxLayout(self._cmp_box)
        box.setContentsMargins(12, 10, 12, 10)
        box.setSpacing(8)
        how = _text_label(8, C.TEXT_MED, "Coche les versions à comparer (deux ou plus) : "
                                         "chacune est exécutée à tour de rôle.")
        how.setWordWrap(True)
        box.addWidget(how)
        cmp_files = QWidget()
        cmp_files.setStyleSheet("background: transparent;")
        self._cmp_files = QGridLayout(cmp_files)
        self._cmp_files.setContentsMargins(0, 0, 0, 0)
        self._cmp_files.setSpacing(6)
        self._cmp_files.setColumnStretch(4, 1)
        box.addWidget(cmp_files)
        self._cmp_checks: dict[str, QPushButton] = {}
        group = QButtonGroup(self._cmp_box)
        self._cmp_runs = []
        for n in (1, 3, 5):
            b = self._chip(f"{n} essai{'s' if n > 1 else ''}")
            group.addButton(b)
            self._cmp_runs.append((n, b))
        self._cmp_runs[1][1].setChecked(True)
        self._cmp_go = self._primary("LANCER LA COMPARAISON", self._compare, h=28)
        row = self._row(*(b for _, b in self._cmp_runs))
        row.addWidget(self._cmp_go)
        box.addLayout(row)
        self._cmp_box.hide()
        body.addWidget(self._cmp_box)
        return card

    def _build_output(self) -> Card:
        card = Card("Sortie", pad=14)
        self._out_state = self._shrinkable(_caps(7, C.TEXT_DIM, spacing=1.0))
        self._out_state.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        card.head.addWidget(self._out_state, stretch=1)
        clear = card.add_link("EFFACER", lambda: (self._console.clear(), self._results_box.hide()))
        clear.setToolTip("Vider la console")
        body = card.body
        self._console = QPlainTextEdit()
        self._console.setReadOnly(True)
        self._console.setFont(_mono(9))
        self._console.setMaximumBlockCount(5000)
        self._console.setMinimumHeight(190)
        self._console.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self._console.setPlaceholderText("Ce que le code affiche apparaît ici, au fur et à mesure.")
        self._console.setStyleSheet(f"""
            QPlainTextEdit {{ background: {C.INPUT}; color: {C.TEXT};
                border: 1px solid {C.BORDER}; border-radius: 4px; padding: 6px; }}
        """ + self._scroll_css.replace("QScrollArea", "QPlainTextEdit"))
        body.addWidget(self._console)
        self._results_box = QWidget()
        self._results_box.setStyleSheet("background: transparent;")
        res = QVBoxLayout(self._results_box)
        res.setContentsMargins(0, 4, 0, 0)
        res.setSpacing(6)
        res.addWidget(self._label("COMPARAISON"))
        grid_box = QWidget()
        grid_box.setStyleSheet("background: transparent;")
        self._results = QGridLayout(grid_box)
        self._results.setContentsMargins(0, 0, 0, 0)
        self._results.setHorizontalSpacing(14)
        self._results.setVerticalSpacing(4)
        res.addWidget(grid_box)
        self._verdict = _text_label(9, C.WHITE)
        self._verdict.setWordWrap(True)
        res.addWidget(self._verdict)
        self._charts = _LabCharts(self._api)
        res.addWidget(self._charts)
        self._results_box.hide()
        body.addWidget(self._results_box)
        return card

    def _build_history(self) -> Card:
        card = Card("Historique", pad=14)
        box = QWidget()
        box.setStyleSheet("background: transparent;")
        self._hist = QVBoxLayout(box)
        self._hist.setContentsMargins(0, 0, 0, 0)
        self._hist.setSpacing(3)
        card.body.addWidget(box)
        self._hist_empty = _text_label(8, C.TEXT_DIM, "Rien d'exécuté pour l'instant.")
        card.body.addWidget(self._hist_empty)
        return card

    # ── Reading the labs ──
    def _reload(self) -> None:
        """The labs from disk: the strip, the counts, and the bench of the one
        open — its editor is left alone while it holds unsaved typing."""
        api = self._api
        self._stamp = api.stamp()
        labs = api.list_labs()
        self._labs = {lab.key: lab for lab in labs}
        order = [lab.key for lab in labs]
        if set(order) != set(self._order):
            self._order = order
            self._clear(self._strip)
            self._chips = {}
            for key in order:
                chip = _LabChip(key)
                chip.clicked.connect(self._show_bench)
                self._strip.addWidget(chip)
                self._chips[key] = chip
            self._strip.addStretch()
        for key, chip in self._chips.items():
            lab = self._labs[key]
            chip.set_lab(lab, api.RUNTIMES[lab.runtime]["label"].upper(),
                         api.ISOLATIONS[lab.isolation]["short"], api.busy(lab))
            chip.set_on(key == self._key and self._on_bench())
        self._strip_scroll.setVisible(bool(labs))
        n = len(labs)
        self._count.setText(f"{n} LABO{'S' if n > 1 else ''}" if n else "AUCUN LABO")
        if self._key and self._key not in self._labs:
            self._key, self._file = "", ""
            if labs:
                self._show_bench(order[0])
            else:
                self._new_lab()
        elif self._key:
            self._fill_bench()

    def _poll(self) -> None:
        if self._api.stamp() != self._stamp:
            self._reload()
        elif self._key and self._file:
            self._check_file_on_disk()

    def _lab(self):
        return self._labs.get(self._key)

    def _show_bench(self, key: str) -> None:
        if key not in self._labs:
            return
        if key != self._key:
            self._save_file(quiet=True)
            self._key, self._file = key, ""
            self._console.clear()
            self._results_box.hide()
            self._out_state.setText("")
            self._cmp_btn.setChecked(False)
            self._cmp_box.hide()
            self._new_file_edit.hide()
            self._confirm = ""
        self._show_page(bench=True)
        for k, chip in self._chips.items():
            chip.set_on(k == key)
        self._fill_bench()
        last = next(iter(self._api.history(self._labs[key], 1)), None)
        if last is not None and not self._console.toPlainText():
            self._show_record(last)

    def _fill_bench(self) -> None:
        api, lab = self._api, self._lab()
        if lab is None:
            return
        working = api.busy(lab)
        self._lab_name.setText(lab.name)
        self._lab_name.setToolTip(lab.name)
        if working:
            state, colour = working.upper(), C.ACC2
        elif lab.status == "ready":
            state, colour = "PRÊT", C.GREEN
        elif lab.status == "error":
            state, colour = "ERREUR", C.RED
        else:
            state, colour = "PRÉPARATION INTERROMPUE", C.ACC2
        self._lab_state.setText(f"●  {_short(state, 40)}")
        self._lab_state.setStyleSheet(f"color: {colour}; background: transparent;")
        created = lab.created[:10].split("-")
        self._lab_meta.setText("  ·  ".join(x for x in (
            f"{api.RUNTIMES[lab.runtime]['label']} {api.runtime_version(lab.runtime, lab.isolation)}",
            api.ISOLATIONS[lab.isolation]["label"],
            f"créé le {created[2]}/{created[1]}/{created[0]}" if len(created) == 3 else "",
            lab.description) if x))
        self._lab_meta.setToolTip(str(lab.path))
        error = lab.error if lab.status == "error" else (
            "La préparation n'est pas allée au bout (Jarvis a été fermé ?) : RÉINSTALLER la reprend."
            if lab.status == "setup" and not working else "")
        self._lab_error.setText(error)
        self._lab_error.setVisible(bool(error))
        self._style_delete_lab()
        self._fill_server(lab, working)

        shell = lab.runtime == "shell"
        for w in (self._pkgs_head, self._pkgs_box, self._pkgs_row):
            w.setVisible(not shell)
        if not shell:
            self._clear(self._pkgs)
            if not lab.packages:
                self._pkgs.addWidget(_text_label(8, C.TEXT_DIM, "Aucun paquet : ajoute-en ci-dessous."),
                                     0, 0, 1, 4)
            for i, spec in enumerate(lab.packages):
                b = self._chip(f"{spec}   ✕", checkable=False)
                b.setToolTip(f"Retirer {spec} du labo")
                b.clicked.connect(lambda _=False, s=spec: self._uninstall(s))
                b.setEnabled(not working)
                self._pkgs.addWidget(b, i // 4, i % 4)
        folder = lab.isolation == "folder"
        self._b_net_off.setEnabled(not folder)
        self._b_net_off.setToolTip("Un dossier isolé ne peut pas couper internet" if folder else "")
        (self._b_net_on if lab.network or folder else self._b_net_off).setChecked(True)
        for secs, b in self._b_time:
            b.setChecked(secs == lab.timeout)

        files = api.files(lab)
        if list(self._tab_btns) != files:
            for b in self._tab_btns.values():
                self._tab_group.removeButton(b)
            self._clear(self._tabs)
            self._tab_btns = {}
            for name in files:
                b = self._chip(name)
                b.setFont(_mono(9))
                self._tab_group.addButton(b)
                b.clicked.connect(lambda _=False, n=name: self._open_file(n))
                self._tabs.addWidget(b)
                self._tab_btns[name] = b
            self._tabs.addStretch()
            self._fill_compare_files(files)
        if self._file not in files:
            runnable = [f for f in files if Path(f).suffix in api._RUN_BY_SUFFIX]
            self._open_file((runnable or files or [""])[0])
        elif self._file:
            self._tab_btns[self._file].setChecked(True)
            self._check_file_on_disk()
        self._fill_history(lab)
        self._set_working(bool(working))

    def _fill_server(self, lab, working: str) -> None:
        """The server row: shown for a web template; its address once it answers."""
        api = self._api
        target = api.serve_file(lab)
        self._serve_box.setVisible(bool(target))
        if not target:
            return
        url = api.serving(lab)
        starting = working == "serveur en marche" and not url
        if url:
            self._serve_btn.setText("■  ARRÊTER LE SERVEUR")
            self._serve_url.setText(f"{url}   ·   sur ce PC seulement")
            self._serve_url.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        else:
            self._serve_btn.setText("DÉMARRAGE…" if starting else "▶  LANCER LE SERVEUR")
            closed = lab.isolation != "folder"
            self._serve_url.setText(
                f"{target} — " + ("réseau coupé : seul ce PC y accède, par 127.0.0.1"
                                  if closed else "écoute sur 127.0.0.1, sortie internet non coupée"))
            self._serve_url.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        self._serve_url.setToolTip(self._serve_url.text())
        self._serve_btn.setEnabled(bool(url) or (lab.status == "ready" and not working))
        self._open_btn.setEnabled(bool(url))

    def _serve(self) -> None:
        lab = self._lab()
        if lab is None:
            return
        if self._api.serving(lab):
            self._api.stop(lab)
            return
        self._start("serveur", lambda lab: self._api.start_server(lab))

    def _open_server(self) -> None:
        lab = self._lab()
        url = self._api.serving(lab) if lab is not None else ""
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def _set_working(self, working: bool) -> None:
        lab = self._lab()
        ready = lab is not None and lab.status == "ready"
        self._run_btn.setEnabled(ready and not working and bool(self._file))
        self._cmp_go.setEnabled(ready and not working)
        self._install_btn.setEnabled(ready and not working)
        self._add_pkg.setEnabled(ready and not working)
        self._rebuild_btn.setEnabled(not working)
        self._stop_btn.setVisible(working)
        self._cmp_btn.setVisible(not working)

    # ── Files ──
    def _open_file(self, name: str) -> None:
        """`name` in the editor, read from disk (the file open before it is
        saved first; the same one read again loses what was typed)."""
        lab = self._lab()
        if lab is None:
            return
        if name != self._file:
            self._save_file(quiet=True)
        self._file = name
        self._reload_bar.hide()
        self._loading = True
        try:
            if name:
                self._editor.setPlainText(self._api.read_file(lab, name))
                self._file_mtime = (lab.path / name).stat().st_mtime
            else:
                self._editor.setPlainText("")
        except (self._api.LabError, OSError) as e:
            self._editor.setPlainText("")
            self._toast.show_message(html.escape(str(e)), C.ACC2, "flask")
        finally:
            self._loading = False
        self._saved_text = self._editor.toPlainText()
        self._editor.setEnabled(bool(name))
        if name in self._tab_btns:
            self._tab_btns[name].setChecked(True)
        self._variant_link.setEnabled(bool(name))
        self._style_delete_file()
        self._set_file_state()
        lab_ready = lab.status == "ready" and not self._api.busy(lab)
        self._run_btn.setEnabled(lab_ready and bool(name))
        self._run_btn.setText(f"▶  EXÉCUTER {_short(name, 22).upper()}" if name else "▶  EXÉCUTER")

    def _edited(self) -> None:
        if not self._loading:
            self._set_file_state()

    def _dirty(self) -> bool:
        """The editor holds something the file does not (compared, not
        flagged: undoing back to the saved text is not a change)."""
        return bool(self._file) and self._editor.toPlainText() != self._saved_text

    def _forget_typing(self) -> None:
        self._saved_text = self._editor.toPlainText()

    def _set_file_state(self) -> None:
        dirty = self._dirty()
        if not self._file:
            self._file_state.setText("Aucun fichier : + FICHIER pour en créer un.")
        elif dirty:
            self._file_state.setText(f"●  {self._file} — modifié, Ctrl+S pour enregistrer "
                                     f"(enregistré aussi avant chaque exécution)")
        else:
            self._file_state.setText(f"{self._file} — enregistré")
        self._file_state.setStyleSheet(f"color: {C.ACC2 if dirty else C.TEXT_DIM}; "
                                       f"background: transparent;")

    def _save_file(self, quiet: bool = False) -> bool:
        lab = self._lab()
        if lab is None or not self._dirty():
            return True
        text = self._editor.toPlainText()
        try:
            path = self._api.write_file(lab, self._file, text)
        except (self._api.LabError, OSError) as e:
            self._toast.show_message(html.escape(str(e)), C.RED, "flask")
            return False
        self._file_mtime = path.stat().st_mtime
        self._saved_text = text
        self._reload_bar.hide()
        self._set_file_state()
        if not quiet:
            self._toast.show_message(f"<b style='color:{C.WHITE}'>{html.escape(self._file)}</b> "
                                     f"enregistré.", C.PRI, "flask")
        return True

    def _check_file_on_disk(self) -> None:
        """The file open was changed outside the page (by Jarvis, another
        editor): read again — or, while it holds typing, ask first."""
        lab = self._lab()
        try:
            mtime = (lab.path / self._file).stat().st_mtime
        except (OSError, AttributeError):
            return
        if mtime == self._file_mtime:
            return
        if self._dirty():
            self._reload_bar.show()
        else:
            self._open_file(self._file)

    def _ask_new_file(self) -> None:
        lab = self._lab()
        if lab is None:
            return
        suffix = Path(self._api.RUNTIMES[lab.runtime]["starter"]).suffix
        self._new_file_edit.setText(f"essai{suffix}")
        self._new_file_edit.show()
        self._new_file_edit.setFocus()
        self._new_file_edit.setSelection(0, len("essai"))

    def _create_file(self) -> None:
        lab, name = self._lab(), self._new_file_edit.text().strip()
        self._new_file_edit.hide()
        if lab is None or not name:
            return
        if (lab.path / name).exists():
            self._open_file(name)
            return
        try:
            self._api.write_file(lab, name, "")
        except self._api.LabError as e:
            self._toast.show_message(html.escape(str(e)), C.ACC2, "flask")
            return
        self._reload()
        self._open_file(name)

    def _make_variant(self) -> None:
        lab = self._lab()
        if lab is None or not self._file:
            return
        self._save_file(quiet=True)
        name = self._api.variant_name(lab, self._file)
        self._api.write_file(lab, name, self._editor.toPlainText())
        self._reload()
        self._open_file(name)
        self._toast.show_message(f"<b style='color:{C.WHITE}'>{html.escape(name)}</b> : une copie "
                                 f"à modifier, puis ⇄ COMPARER.", C.PRI, "flask")

    def _style_delete_file(self) -> None:
        armed = self._confirm == f"file:{self._file}"
        self._del_file_link.setText("CONFIRMER ✕" if armed else "✕ SUPPRIMER")
        self._del_file_link.setToolTip(f"Supprimer {self._file} pour de bon" if self._file else "")
        self._del_file_link.setEnabled(bool(self._file))

    def _delete_file(self) -> None:
        lab = self._lab()
        if lab is None or not self._file:
            return
        if self._confirm != f"file:{self._file}":
            self._arm(f"file:{self._file}")
            self._style_delete_file()
            return
        self._confirm = ""
        self._api.delete_file(lab, self._file)
        self._toast.show_message(f"{html.escape(self._file)} supprimé.", C.MUTED_C, "flask")
        self._file = ""
        self._forget_typing()
        self._reload()

    def _arm(self, what: str) -> None:
        self._confirm = what
        QTimer.singleShot(4000, lambda w=what: self._disarm(w))

    def _disarm(self, what: str) -> None:
        if self._confirm == what:
            self._confirm = ""
            self._style_delete_file()
            self._style_delete_lab()

    # ── Work in the lab (on a thread; its lines come through _listen) ──
    def _start(self, label: str, fn) -> None:
        """Run fn(lab) off the Qt thread; a LabError is shown in a message."""
        lab = self._lab()
        if lab is None:
            return
        self._mine.add(lab.key)

        def work():
            try:
                fn(lab)
            except self._api.LabError as e:
                self._failed.emit(lab.key, str(e))
            except Exception as e:                         # noqa: BLE001 — shown, never fatal
                self._failed.emit(lab.key, f"{label} : {e}")

        threading.Thread(target=work, daemon=True, name=f"lab-{label}").start()

    def _run(self) -> None:
        if not self._run_btn.isEnabled() or not self._save_file(quiet=True):
            return
        name, args = self._file, self._args.text()
        self._start("exécution", lambda lab: self._api.run(lab, name, args=args))

    def _toggle_compare(self, on: bool) -> None:
        self._cmp_box.setVisible(on)
        if on:
            self._fill_compare_files(list(self._tab_btns))

    def _fill_compare_files(self, files: list[str]) -> None:
        runnable = [f for f in files if Path(f).suffix in self._api._RUN_BY_SUFFIX]
        was = {n for n, b in self._cmp_checks.items() if b.isChecked()}
        self._clear(self._cmp_files)
        self._cmp_checks = {}
        if not was:
            # The file open and the newest variant: the comparison one expects.
            variants = [f for f in runnable if f.startswith("variante_")]
            was = {self._file, *(variants[-1:] or runnable[1:2])}
        for i, name in enumerate(runnable):
            b = self._chip(name)
            b.setFont(_mono(9))
            b.setChecked(name in was)
            self._cmp_files.addWidget(b, i // 4, i % 4)
            self._cmp_checks[name] = b
        if len(runnable) < 2:
            self._cmp_files.addWidget(_text_label(8, C.ACC2, "Il faut au moins deux fichiers : "
                                                  "⧉ VARIANTE copie celui-ci."), 1, 0, 1, 4)

    def _compare(self) -> None:
        if not self._save_file(quiet=True):
            return
        names = [n for n, b in self._cmp_checks.items() if b.isChecked()]
        if len(names) < 2:
            self._toast.show_message("Coche au moins deux fichiers à comparer.", C.ACC2, "flask")
            return
        runs = next(n for n, b in self._cmp_runs if b.isChecked())
        args = self._args.text()
        self._start("comparaison", lambda lab: self._api.compare(lab, names, runs, args))

    def _install(self) -> None:
        pkgs = self._api.split_packages(self._add_pkg.text())
        if not pkgs or not self._install_btn.isEnabled():
            return
        self._add_pkg.clear()
        self._start("installation", lambda lab: self._api.install(lab, pkgs))

    def _uninstall(self, spec: str) -> None:
        self._start("désinstallation", lambda lab: self._api.uninstall(lab, spec))

    def _rebuild(self) -> None:
        self._start("préparation", lambda lab: self._api.setup(lab))

    def _stop(self) -> None:
        lab = self._lab()
        if lab is not None:
            self._api.stop(lab)

    def _configure(self, network: bool | None = None, timeout: int | None = None) -> None:
        lab = self._lab()
        if lab is not None:
            self._api.configure(lab, network=network, timeout=timeout)
            self._reload()

    def _open_folder(self) -> None:
        lab = self._lab()
        if lab is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(lab.path)))

    def _style_delete_lab(self) -> None:
        armed = self._confirm == f"lab:{self._key}"
        self._del_lab_btn.setText("CONFIRMER LA SUPPRESSION" if armed else "SUPPRIMER")
        self._del_lab_btn.setToolTip("" if armed else "Supprimer le labo et tout son dossier "
                                                       "(fichiers, environnement, historique)")
        if armed:
            self._del_lab_btn.setStyleSheet(f"QPushButton {{ background: {C.RED}; color: {C.WHITE}; "
                                            f"border: none; border-radius: 6px; padding: 0 12px; }}")
        else:
            self._del_lab_btn.setStyleSheet(_ghost_style(C.MUTED_C).replace(
                "text-align: left", "text-align: center"))

    def _delete_lab(self) -> None:
        lab = self._lab()
        if lab is None:
            return
        if self._confirm != f"lab:{lab.key}":
            self._arm(f"lab:{lab.key}")
            self._style_delete_lab()
            return
        self._confirm = ""
        self._forget_typing()
        name = lab.name

        def work():
            try:
                self._api.delete(lab)
            except OSError as e:
                self._failed.emit("", f"Le dossier n'a pas pu être supprimé : {e}")

        threading.Thread(target=work, daemon=True, name="lab-delete").start()
        self._toast.show_message(f"Labo <b style='color:{C.WHITE}'>« {html.escape(name)} »</b> "
                                 f"supprimé.", C.MUTED_C, "flask")
        self.message.emit(f"SYS: Laboratoire — « {name} » supprimé.")

    # ── What comes back from the work ──
    def _listen(self, key: str, kind: str, text: str) -> None:
        """From any thread: lines wait for the next flush (which keeps those
        of the lab on the bench), the rest goes to the Qt thread as a signal."""
        if kind in ("line", "busy"):
            with self._lines_lock:
                self._lines.append((key, text if kind == "line" else None))
            if kind == "line":
                return
        try:
            self._event.emit(key, kind, text)
        except RuntimeError:                  # the page is gone
            self._api.unsubscribe(self._listen)

    def _flush(self) -> None:
        with self._lines_lock:
            items, self._lines = self._lines, []
        batch: list[str] = []
        for key, text in items:
            if key != self._key:
                continue
            if text is None:                       # new work: a clean console
                batch = []
                self._console.clear()
                self._results_box.hide()
            else:
                batch.append(text)
        if batch:
            self._console.appendPlainText("\n".join(batch))
            self._console.verticalScrollBar().setValue(self._console.verticalScrollBar().maximum())

    def _on_event(self, key: str, kind: str, text: str) -> None:
        if kind == "busy":
            if key == self._key:
                self._flush()
                self._out_state.setText(f"EN COURS  ·  {_short(text, 46).upper()}")
                self._out_state.setStyleSheet(f"color: {C.ACC2}; background: transparent;")
            self._reload()
            return
        if kind == "idle":
            self._flush()
            self._reload()
            lab = self._labs.get(key)
            if key == self._key and lab is not None:
                last = next(iter(self._api.history(lab, 1)), None)
                if last is not None:
                    self._show_record(last, live=True)
            if key in self._mine and lab is not None:
                self._mine.discard(key)
                self.message.emit(f"SYS: Laboratoire « {lab.name} » — {text}")
            return
        # 'changed' — a lab no one made here is Jarvis's: said, and shown when
        # the page had none.
        new = key not in self._labs and key not in self._mine
        self._reload()
        lab = self._labs.get(key)
        url = self._api.serving(lab) if text == "serve" and lab is not None else ""
        if url:
            self._toast.show_message(f"Serveur de <b style='color:{C.WHITE}'>« {html.escape(lab.name)} »"
                                     f"</b> prêt : {html.escape(url)}", C.GREEN, "flask")
            self.message.emit(f"SYS: Laboratoire « {lab.name} » — serveur sur {url}")
        if new and lab is not None:
            self._toast.show_message(f"Jarvis a créé le labo <b style='color:{C.WHITE}'>"
                                     f"« {html.escape(lab.name)} »</b>.", C.PURPLE, "flask")
            if not self._key:
                self._show_bench(key)

    def _on_failed(self, _key: str, text: str) -> None:
        self._create_btn.setText("CRÉER LE LABO")
        self._refresh_summary()
        self._toast.show_message(html.escape(text), C.RED, "flask")
        self._reload()

    def _show_record(self, rec: dict, live: bool = False) -> None:
        """A run of the history in the console — its output, and the table of
        a comparison."""
        ok = rec.get("exit") == 0 and not rec.get("timed_out") and not rec.get("stopped")
        self._out_state.setText(f"{'✓' if ok else '✕'}  {_short(self._api.describe(rec), 60).upper()}")
        self._out_state.setToolTip(self._api.describe(rec))
        self._out_state.setStyleSheet(f"color: {C.GREEN if ok else C.RED}; background: transparent;")
        if not live:
            self._console.setPlainText(rec.get("output", "") or "(rien d'affiché)")
        elif not self._console.toPlainText().strip():
            self._console.setPlainText(rec.get("output", "") or "(rien d'affiché)")
        self._fill_results(rec if rec.get("kind") == "compare" else None)

    def _fill_results(self, rec: dict | None) -> None:
        self._clear(self._results)
        if not rec or not rec.get("results"):
            self._results_box.hide()
            return
        heads = ("VERSION", "ÉTAT", "MÉDIANE", "MIN – MAX", "MÉMOIRE MAX", "")
        for c, h in enumerate(heads):
            lbl = _caps(7, C.TEXT_DIM, spacing=1.0)
            lbl.setText(h)
            self._results.addWidget(lbl, 0, c)
        fastest = min((r["median"] for r in rec["results"] if r["ok"]), default=None)
        fmt = self._api.fmt_seconds
        for i, r in enumerate(rec["results"], start=1):
            name = QLabel(r["target"])
            name.setFont(_mono(9))
            name.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
            state = _text_label(8, C.GREEN if r["ok"] else C.RED,
                                "réussi" if r["ok"] else f"erreur ({', '.join(map(str, set(r['exits'])))})")
            med = _text_label(9, C.PRI if r["median"] == fastest else C.TEXT, fmt(r["median"]))
            med.setFont(_display(11, QFont.Weight.Bold, tabular=True))
            span = _text_label(8, C.TEXT_MED, f"{fmt(r['min'])} – {fmt(r['max'])}  ·  {r['runs']}×")
            mem = _text_label(8, C.TEXT_MED, self._api.fmt_mb(r["peak_mb"]) if r.get("peak_mb")
                              else "—")
            out = QPushButton("voir la sortie")
            out.setFont(_font(7))
            out.setCursor(Qt.CursorShape.PointingHandCursor)
            out.setStyleSheet(f"QPushButton {{ background: transparent; color: {C.PRI}; border: none; }}"
                              f"QPushButton:hover {{ color: {C.WHITE}; }}")
            out.clicked.connect(lambda _=False, t=r["target"], o=r.get("output", ""):
                                self._console.setPlainText(f"── {t}\n{o}"))
            for c, w in enumerate((name, state, med, span, mem, out)):
                self._results.addWidget(w, i, c)
        self._results.setColumnStretch(4, 0)
        self._results.setColumnStretch(5, 1)
        self._verdict.setText(rec.get("verdict") or self._api.verdict(rec))
        lab = self._lab()
        self._charts.set_data(rec, self._api.history(lab, 120) if lab is not None else [])
        self._results_box.show()

    def _fill_history(self, lab) -> None:
        records = self._api.history(lab, 12)
        self._clear(self._hist)
        self._hist_empty.setVisible(not records)
        for rec in records:
            ok = rec.get("exit") == 0 and not rec.get("timed_out") and not rec.get("stopped")
            glyph = self._KIND_GLYPH.get(rec.get("kind"), "·")
            text = self._api.describe(rec)
            b = self._shrinkable(QPushButton(f"{rec.get('at', '')[11:16]}   {glyph}   {text}"))
            b.setFont(_font(8))
            b.setFixedHeight(26)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(f"{text}\nClic : afficher sa sortie")
            b.setStyleSheet(f"""
                QPushButton {{ background: transparent; color: {C.TEXT if ok else C.MUTED_C};
                    border: none; border-bottom: 1px solid {C.BORDER}; text-align: left;
                    padding: 0 4px; }}
                QPushButton:hover {{ color: {C.PRI}; background: {C.PANEL2}; }}
            """)
            b.clicked.connect(lambda _=False, r=rec: self._show_record(r))
            self._hist.addWidget(b)

    # ── Opening on a lab (Jarvis's `open`), the page on screen ──
    def open_lab(self, key: str = "") -> None:
        self._reload()
        if key in self._labs:
            self._show_bench(key)

    def eventFilter(self, obj, e):
        if obj is self._stage and e.type() == QEvent.Type.Resize:
            self._scroll.setGeometry(self._stage.rect())
            if self._toast.isVisible():
                self._toast.place()
        return super().eventFilter(obj, e)

    def showEvent(self, e):
        super().showEvent(e)
        self._reload()
        self._poll_timer.start()

    def hideEvent(self, e):
        self._poll_timer.stop()
        self._save_file(quiet=True)
        super().hideEvent(e)


class MainWindow(QMainWindow):
    _log_sig        = pyqtSignal(str)
    _state_sig      = pyqtSignal(str)
    _content_sig    = pyqtSignal(str, str)   # (title, text) — thread-safe content display
    _reconfig_sig   = pyqtSignal()           # trigger setup overlay from any thread
    _camera_sig     = pyqtSignal(bytes)      # show camera frame preview (small overlay)
    _cam_stream_sig = pyqtSignal(bool)       # True=start live stream, False=stop
    _cam_frame_sig  = pyqtSignal(bytes)      # live camera frame → HUD area
    _video_open_sig  = pyqtSignal(str, str, bool, str)  # video, title, muted, audio
    _wake_btns_sig   = pyqtSignal()          # wake state resolved off-thread
    _video_close_sig = pyqtSignal()
    _video_mute_sig  = pyqtSignal(bool)
    _clipboard_sig  = pyqtSignal(str)        # clipboard text changed (thread-safe)
    _confirm_sig    = pyqtSignal(str, str)   # (title, detail) — irreversible-action gate
    _confirm_hide_sig = pyqtSignal()
    _compact_sig    = pyqtSignal(int)        # tokens since the last /compact — ask to compact
    _wake_dl_sig    = pyqtSignal(bool, str)  # wake-word install finished (ok, message)
    _quiz_sig       = pyqtSignal(str, object, object)  # (topic, questions, grader)
    _quiz_hide_sig  = pyqtSignal()
    _review_sig     = pyqtSignal(str, str, object, object)  # document review payload
    _task_start_sig = pyqtSignal(str, str)   # (task id, label) — a tool started
    _task_end_sig   = pyqtSignal(str, bool)  # (task id, ok) — it finished
    _image_sig      = pyqtSignal(str, str)   # (file path, title) — chart / image
    _open_lab_sig   = pyqtSignal(str)        # (lab folder) — the lab tool's `open`
    _place_sig      = pyqtSignal(object, str)          # (core.geo.Place, kind) — the globe, #7
    _route_sig      = pyqtSignal(object, object, str)  # (from, to, kind)
    _open_editor_sig = pyqtSignal(str, str, str)   # (path, request, mode) — the editor tool
    _media_close_sig = pyqtSignal()
    _slow_sig       = pyqtSignal(object)     # dashboard figures read off the UI thread
    _conv_sig       = pyqtSignal(object, str)      # (reopened block or None, note) — another conversation
    _conv_saved_sig = pyqtSignal(str, str, bool)   # (block id, title, the one going on)
    _caption_sig    = pyqtSignal(str, str, bool)   # (who, text so far, final) — live subtitles
    _caption_clear_sig = pyqtSignal()
    _erased_sig     = pyqtSignal()           # memory/my_data.erase_all finished, any thread

    def __init__(self):
        super().__init__()
        apply_app_theme()

        # Load customization from config
        _cfg = _read_full_config()
        self._assistant_name: str = (_cfg.get("assistant_name") or "JARVIS").strip()
        _display = self._assistant_name.upper()

        # Apply the saved UI colour BEFORE panels/stylesheets are built
        _ui_color = (_cfg.get("ui_color") or "").strip()
        if _ui_color and _ui_color.lower() != DEFAULT_UI_COLOR:
            apply_ui_accent(_ui_color)

        self.setWindowTitle(f"{_display} — {APP_VERSION}")
        # The dashboard wants room; on a small screen it takes what there is.
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(_DEFAULT_W, screen.width() - 40)
        h = min(_DEFAULT_H, screen.height() - 40)
        self.setMinimumSize(min(_MIN_W, w), min(_MIN_H, h))
        self.resize(w, h)
        self.move(screen.x() + (screen.width() - w) // 2,
                  screen.y() + (screen.height() - h) // 2)

        self.on_text_command   = None
        self.on_remote_clicked = None   # callable: () -> (url, key) | None
        self.on_forget_devices = None   # callable: () -> int — unpair every phone
        self.on_interrupt      = None   # callable: () -> None — stop JARVIS mid-speech
        self.on_voice_change   = None   # callable: () -> None — rebuild session with new voice
        self.on_audio_device_change = None  # callable: () -> None — reopen audio streams
        self.on_new_conversation = None     # callable: () -> None — save this one, start another
        self.on_open_conversation = None    # callable: (block id) -> None — carry on that one
        self.on_quit = None                 # callable: () -> None — save before the process ends
        self._current_conv = ""             # the block of the conversation going on, once saved
        self._turn_to_show = None           # (block id, sentence, words) once it is reopened
        self.on_engine_change = None        # callable: () -> None — new session, other AI engine
        self.on_compact       = None        # callable: () -> None — /compact the conversation
        self.on_persona_change = None       # callable: (key) -> None — style picked in the window
        self._confirm_overlay  = None   # live ConfirmBanner, if one is on screen
        self._compact_overlay  = None   # live CompactBanner, if one is on screen
        self.get_plugins       = None   # callable: () -> list[dict], set by JarvisLive
        self.get_plugin_settings = None # callable: () -> list[dict] settings schemas, set by JarvisLive
        self.on_wake_toggle    = None   # callable: (enable: bool) -> str, set by JarvisLive
        self.on_wake_manual    = None   # callable: () -> None — manual sleep/wake
        self.on_push_to_talk   = None   # callable: (enable: bool) -> str scope
        self.ptt_hold          = None   # callable: (held: bool) -> None — windowed chord
        self.wake_get_state    = None   # callable: () -> dict {enabled, awake, ready}
        self._muted            = False
        self.player            = None   # the JarvisUI wrapping this window, set by it
        self._direction_page: DirectionPage | None = None   # built on first use
        self._graph_page: MemoryGraphPage | None = None     # the same
        self._lab_page: LabPage | None = None               # the same
        self._editor_page = None                            # ui_editor.EditorPage, the same
        self._journal_page = None                           # ui_journal.JournalPage, the same
        self._lecture = None                 # actions.lecture.Lecture while a lecture is heard
        self._lecture_was_muted = False      # the microphone as it was before it
        self._lecture_timer: QTimer | None = None
        self._current_file: str | None = None
        self._remote_overlay: RemoteKeyOverlay | None = None
        self._customize_overlay: CustomizeOverlay | None = None

        self.on_briefing      = None    # callable: () -> None — the briefing, now
        self._focus           = False   # FOCUS MODE: the core and the conversation only
        self._side_compact    = False   # the navigation column shows icons only
        self._live_key        = None    # last state painted on the bars (see _sync_live)
        self._slow: dict      = {}      # last _gather_slow() result
        self._wake_cache: dict | None = None   # last _wake_state(), off the UI thread
        self._accent_icons: list = []   # (widget, icon, size) drawn in the accent
        from memory.config_manager import get_reduce_motion
        self._reduce_motion   = get_reduce_motion()   # pages change at once (#10)
        self._page_anim       = None    # the _PageTransition playing, if any

        central = QWidget()
        central.setStyleSheet(f"background: {C.BG};")
        self.setCentralWidget(central)

        # Center column: HUD + resizable content panel via QSplitter
        self.hud = HudCanvas(_display)
        self.hud.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.hud.reduce_motion = self._reduce_motion       # the globe jumps instead of turning
        self._content_panel = self._build_content_panel()
        self._quiz_panel = self._build_quiz_panel()

        # Live camera container — replaces HUD when camera stream is active
        _cam_cont = QWidget()
        _cam_cont.setStyleSheet(f"background: {C.BG};")
        _cam_v = QVBoxLayout(_cam_cont)
        _cam_v.setContentsMargins(0, 0, 0, 0)
        _cam_v.setSpacing(0)
        _cam_hdr = QHBoxLayout()
        _cam_hdr.setContentsMargins(8, 5, 8, 5)
        _cam_title = QLabel("CAMERA FEED")
        _cam_title.setFont(_font(8, QFont.Weight.Bold))
        _cam_title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        _cam_hdr.addWidget(_cam_title)
        _cam_hdr.addStretch()
        _cam_x = QPushButton("✕  CLOSE")
        _cam_x.setFont(_font(8, QFont.Weight.Bold))
        _cam_x.setCursor(Qt.CursorShape.PointingHandCursor)
        _cam_x.setStyleSheet(f"""
            QPushButton {{
                color: {C.TEXT_DIM}; background: transparent;
                border: none; padding: 2px 6px;
            }}
            QPushButton:hover {{ color: {C.PRI}; }}
        """)
        _cam_x.clicked.connect(self.stop_camera_stream)
        _cam_hdr.addWidget(_cam_x)
        _cam_v.addLayout(_cam_hdr)
        self._cam_live_lbl = QLabel()
        self._cam_live_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._cam_live_lbl.setStyleSheet("background: transparent;")
        self._cam_live_lbl.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        _cam_v.addWidget(self._cam_live_lbl, stretch=1)

        # ── Video surface ────────────────────────────────────────────────
        # Built exactly like the camera page above and stacked beside it,
        # because it is the same idea: something takes the centre of the HUD
        # for a while and then gives it back. Sharing the stack rather than
        # inventing a second mechanism means the HUD core, the camera and a video
        # can never be on screen at once.
        self._video_split = False        # is the sound a separate stream?
        self._video_auto_muted = False   # did JARVIS close the mic, or the user?
        # A plain flag rather than reading the widget. video_is_playing() is
        # called from plugin threads, and reading a widget's state from one is
        # not something to rely on; an attribute is.
        self._video_on = False
        self._video_cont = QWidget()
        self._video_cont.setStyleSheet(f"background: {C.BG};")
        _vid_v = QVBoxLayout(self._video_cont)
        _vid_v.setContentsMargins(8, 6, 8, 8)
        _vid_v.setSpacing(4)

        _vid_hdr = QHBoxLayout()
        self._video_title = QLabel("VIDEO")
        self._video_title.setFont(_font(9, QFont.Weight.Bold))
        self._video_title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        _vid_hdr.addWidget(self._video_title)
        _vid_hdr.addStretch()

        def _vid_btn(text: str) -> QPushButton:
            b = QPushButton(text)
            b.setFont(_font(8, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"""
                QPushButton {{
                    color: {C.TEXT_DIM}; background: transparent;
                    border: none; padding: 2px 6px;
                }}
                QPushButton:hover {{ color: {C.PRI}; }}
            """)
            return b

        # Muted is the default and the button says so, because a soundtrack
        # talking over JARVIS is the one way this feature could make the
        # assistant worse rather than better.
        self._video_mute_btn = _vid_btn("SOUND OFF")
        self._video_mute_btn.clicked.connect(self._toggle_video_mute)
        _vid_hdr.addWidget(self._video_mute_btn)

        _vid_x = _vid_btn("✕  CLOSE")
        _vid_x.clicked.connect(self.stop_video)
        _vid_hdr.addWidget(_vid_x)
        _vid_v.addLayout(_vid_hdr)

        if HAVE_VIDEO:
            # A GRAPHICS ITEM, NOT A QVideoWidget.
            #
            # QVideoWidget gets a native window of its own, and a native window
            # is painted by the compositor above every ordinary widget that
            # shares the screen with it — so the settings drawer opened
            # *underneath* the video and raise_() could not help, because the
            # two are not in the same painting order at all. A video item drawn
            # into a QGraphicsView goes through Qt's own painter like any other
            # widget, and anything laid over it stays over it.
            self._video_scene = QGraphicsScene(self)
            self._video_item = QGraphicsVideoItem()
            self._video_scene.addItem(self._video_item)
            self._video_widget = QGraphicsView(self._video_scene)
            self._video_widget.setStyleSheet("background: #000; border: none;")
            self._video_widget.setFrameShape(QGraphicsView.Shape.NoFrame)
            self._video_widget.setHorizontalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self._video_widget.setVerticalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self._video_widget.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
            )
            _vid_v.addWidget(self._video_widget, stretch=1)

            self._video_audio = QAudioOutput()
            self._video_audio.setMuted(True)
            self._video_player = QMediaPlayer()
            self._video_player.setVideoOutput(self._video_item)
            # Keep the picture filling the view as the window is resized.
            self._video_item.nativeSizeChanged.connect(self._fit_video)
            self._video_player.setAudioOutput(self._video_audio)
            self._video_player.errorOccurred.connect(self._on_video_error)

            # A SECOND player, for sound that arrives separately.
            #
            # YouTube no longer serves a single stream carrying both picture and
            # sound — not for new uploads and not for old ones; checked against
            # three videos including the oldest on the site, and every one of
            # them offered zero combined formats. Picture and sound are two
            # URLs, so they are two players, started together and nudged back
            # into line by the timer below.
            #
            # A local file or a direct video URL still uses the first player
            # alone: one stream, one player, nothing to synchronise.
            self._video_sound = QMediaPlayer()
            self._video_sound_out = QAudioOutput()
            self._video_sound_out.setMuted(True)
            self._video_sound.setAudioOutput(self._video_sound_out)

            self._video_sync = QTimer(self)
            self._video_sync.setInterval(1000)
            self._video_sync.timeout.connect(self._sync_video_sound)
        else:
            self._video_scene = None
            self._video_item = None
            self._video_widget = None
            self._video_player = None
            self._video_audio = None
            self._video_sound = None
            self._video_sound_out = None
            self._video_sync = None
            _miss = QLabel("Video playback is not available in this Qt install.")
            _miss.setAlignment(Qt.AlignmentFlag.AlignCenter)
            _miss.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
            _vid_v.addWidget(_miss, stretch=1)

        # ── Picture surface: charts and generated images ─────────────────
        # Same idea as the camera and the video: it takes the centre for a
        # while and gives it back to the HUD when closed.
        self._media_path = ""
        self._media_cont = QWidget()
        self._media_cont.setStyleSheet(f"background: {C.BG};")
        _med_v = QVBoxLayout(self._media_cont)
        _med_v.setContentsMargins(8, 6, 8, 8)
        _med_v.setSpacing(4)
        _med_hdr = QHBoxLayout()
        self._media_title = QLabel("IMAGE")
        self._media_title.setFont(_font(9, QFont.Weight.Bold))
        self._media_title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        _med_hdr.addWidget(self._media_title)
        _med_hdr.addStretch()
        _med_open = _vid_btn("OPEN")
        _med_open.setToolTip("Open the file in your image viewer")
        _med_open.clicked.connect(self._open_media_file)
        _med_hdr.addWidget(_med_open)
        _med_dir = _vid_btn("FOLDER")
        _med_dir.setToolTip("Show the folder it was saved in")
        _med_dir.clicked.connect(self._open_media_folder)
        _med_hdr.addWidget(_med_dir)
        _med_x = _vid_btn("✕  CLOSE")
        _med_x.clicked.connect(self._close_media)
        _med_hdr.addWidget(_med_x)
        _med_v.addLayout(_med_hdr)
        self._media_img = _ScaledImage()
        _med_v.addWidget(self._media_img, stretch=1)

        # Stack: 0 = HUD core, 1 = live camera, 2 = video, 3 = chart / image
        self._hud_cam_stack = QStackedWidget()
        self._hud_cam_stack.addWidget(self.hud)
        self._hud_cam_stack.addWidget(_cam_cont)
        self._hud_cam_stack.addWidget(self._video_cont)
        self._hud_cam_stack.addWidget(self._media_cont)

        # Live subtitles, over the foot of whatever has the centre — the core,
        # a video or a chart (AMELIORATIONS #14).
        from memory.config_manager import get_captions
        self._captions = _CaptionBar(self._hud_cam_stack, _display)
        self._captions.set_mode(get_captions())

        # The task bar sits under the stack, not inside it, so "still
        # working?" is answered even while a video or a chart has the centre.
        self._task_bar = TaskBar()
        self._task_bar.on_busy_changed = self._on_busy_changed
        # STOP sits beside it and shows only while there is something to
        # stop — the assistant speaking or a task running. ESC always works.
        self._interrupt_btn = QPushButton("STOP  ·  ESC")
        self._interrupt_btn.setFixedHeight(TaskBar._H)
        self._interrupt_btn.setFont(_font(8, QFont.Weight.Bold))
        self._interrupt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._interrupt_btn.setToolTip("Interrupt the assistant")
        self._interrupt_btn.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C.MUTED_C};
                border: none; padding: 0 22px; }}
            QPushButton:hover {{ color: {C.WHITE}; }}
        """)
        self._interrupt_btn.clicked.connect(self._do_interrupt)
        self._interrupt_btn.hide()
        _foot = QWidget()
        _foot.setObjectName("StageFoot")
        _foot.setStyleSheet(f"QWidget#StageFoot {{ background: {C.PANEL}; "
                            f"border-top: 1px solid {C.BORDER}; }}")
        _foot_h = QHBoxLayout(_foot)
        _foot_h.setContentsMargins(0, 0, 0, 0)
        _foot_h.setSpacing(0)
        _foot_h.addWidget(self._task_bar, stretch=1)
        _foot_h.addWidget(self._interrupt_btn)
        _centre = QWidget()
        _centre_v = QVBoxLayout(_centre)
        _centre_v.setContentsMargins(0, 0, 0, 0)
        _centre_v.setSpacing(0)
        _centre_v.addWidget(self._hud_cam_stack, stretch=1)
        _centre_v.addWidget(_foot)

        self._center_split = QSplitter(Qt.Orientation.Vertical)
        self._center_split.setStyleSheet(f"""
            QSplitter::handle {{
                background: {C.PANEL};
                border-top: 1px solid {C.BORDER};
                height: 5px;
            }}
            QSplitter::handle:hover {{
                border-top: 1px solid {C.PRI_DIM};
            }}
        """)
        self._center_split.addWidget(_centre)
        self._center_split.addWidget(self._content_panel)
        self._center_split.addWidget(self._quiz_panel)
        self._center_split.setStretchFactor(0, 3)
        self._center_split.setStretchFactor(1, 1)
        self._center_split.setCollapsible(0, False)

        # The window: the navigation column on the left; on the right the top
        # bar, then the dashboard (or the Direction Projet page) beside the
        # conversation; the bottom bar under everything.
        # Stack: 0 = the dashboard round the core, 1 = the Direction Projet
        # page, added the first time it is opened.
        self._mode_stack = QStackedWidget()
        self._mode_stack.addWidget(self._build_dashboard(self._center_split))
        self._right_panel = self._build_right_panel()

        body = QHBoxLayout()
        body.setContentsMargins(_GUTTER, _GUTTER, _GUTTER, _GUTTER)
        body.setSpacing(12)
        body.addWidget(self._mode_stack, stretch=1)
        body.addWidget(self._right_panel)

        main_col = QVBoxLayout()
        main_col.setContentsMargins(0, 0, 0, 0)
        main_col.setSpacing(0)
        main_col.addWidget(self._build_topbar())
        main_col.addLayout(body, stretch=1)

        upper = QHBoxLayout()
        upper.setContentsMargins(0, 0, 0, 0)
        upper.setSpacing(0)
        upper.addWidget(self._build_sidebar())
        upper.addLayout(main_col, stretch=1)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addLayout(upper, stretch=1)
        root.addWidget(self._build_footer())

        # The side menu (floating, built after the central layout is done).
        self._menu = self._build_menu()
        self._warm_wake_state()
        # Files can be dropped anywhere on the window, not on one zone.
        self.setAcceptDrops(True)
        self._stop_tmr = QTimer(self)
        self._stop_tmr.timeout.connect(self._sync_stop_btn)
        self._stop_tmr.timeout.connect(self._sync_live)
        self._stop_tmr.start(200)
        # The dashboard's slow figures (memory, engines, specialists, disk)
        # are read off the UI thread every 20 s; the tasks cards follow the
        # task bar and tick each second while something runs.
        self._slow_sig.connect(self._apply_slow)
        self._slow_tmr = QTimer(self)
        self._slow_tmr.timeout.connect(self._refresh_slow)
        self._slow_tmr.start(20000)
        QTimer.singleShot(800, self._refresh_slow)
        self._task_bar.on_change = self._refresh_tasks
        self._tasks_tmr = QTimer(self)
        self._tasks_tmr.timeout.connect(self._tick_tasks)
        self._tasks_tmr.start(250)
        self._tasks_n = 0
        self._refresh_tasks()
        self._update_autostart_btn(self._check_autostart())
        from memory.config_manager import get_brief_enabled as _gbe
        self._update_brief_btn(_gbe())

        self._clock_tmr = QTimer(self)
        self._clock_tmr.timeout.connect(self._tick_clock)
        self._clock_tmr.start(1000)
        self._tick_clock()

        # Metric update timer
        self._metric_tmr = QTimer(self)
        self._metric_tmr.timeout.connect(self._update_metrics)
        self._metric_tmr.start(2000)
        self._update_metrics()

        self._log_sig.connect(self._log.append_log)
        self._state_sig.connect(self._apply_state)
        self._content_sig.connect(self._show_content)
        self._reconfig_sig.connect(self._show_setup)
        self._camera_sig.connect(self._show_camera_frame)
        self._confirm_sig.connect(self._show_confirm_banner)
        self._confirm_hide_sig.connect(self._hide_confirm_banner)
        self._compact_sig.connect(self._show_compact_banner)
        # Closing Jarvis mid-lecture: the recording is closed properly and kept
        # (python -m actions.lecture "<folder>" finishes it later).
        QApplication.instance().aboutToQuit.connect(
            lambda: self._stop_lecture(synthesize=False))
        # Closing the window ends the process: the conversation going on is
        # saved into the memory graph first.
        QApplication.instance().aboutToQuit.connect(
            lambda: self.on_quit and self.on_quit())
        self._conv_sig.connect(self._show_conversation)
        self._conv_saved_sig.connect(self._on_conversation_saved)
        self._caption_sig.connect(self._captions.show_caption)
        self._caption_clear_sig.connect(self._captions.clear)
        # Everything erased (MES DONNÉES, or the `my_data` tool once the
        # confirmation was clicked): the figures and the graph start again.
        from memory import my_data
        self._my_data_overlay: MyDataOverlay | None = None
        self._erased_sig.connect(self._after_erase)
        my_data.subscribe(lambda _result: self._erased_sig.emit())
        self._cam_stream_sig.connect(self._on_cam_stream)
        self._cam_frame_sig.connect(self._on_cam_frame)
        self._wake_btns_sig.connect(self._refresh_wake_btns)
        self._video_open_sig.connect(self._on_video_open)
        self._video_close_sig.connect(self._on_video_close)
        self._video_mute_sig.connect(self._on_video_mute)
        self._clipboard_sig.connect(self._show_clipboard_panel)
        self._wake_dl_sig.connect(self._on_wake_install_done)
        self._quiz_sig.connect(self._show_quiz)
        self._quiz_hide_sig.connect(self._hide_quiz)
        self._review_sig.connect(self._show_review)
        self._task_start_sig.connect(self._task_bar.start)
        self._task_end_sig.connect(self._task_bar.finish)
        self._image_sig.connect(self._on_image_show)
        self._open_lab_sig.connect(self._open_lab)
        self._place_sig.connect(self.hud.show_place)
        self._route_sig.connect(self.hud.show_route)
        self._open_editor_sig.connect(self._open_editor)
        self._media_close_sig.connect(self._close_media)
        self._cam_stop = threading.Event()

        # Camera preview overlay (child of central widget, positioned in resizeEvent)
        self._cam_preview = _CameraPreview(self.centralWidget())

        # Clipboard panel (child of central widget, bottom-center)
        self._clipboard_panel = ClipboardPanel(self.centralWidget())
        self._clipboard_panel.action_requested.connect(self._on_clipboard_action)
        QApplication.clipboard().dataChanged.connect(self._on_clipboard_changed)

        self._overlay: SetupOverlay | None = None
        self._ready = self._check_config()
        if not self._ready:
            self._show_setup()

        sc_mute = QShortcut(QKeySequence("F4"), self)
        sc_mute.activated.connect(self._toggle_mute)
        sc_full = QShortcut(QKeySequence("F11"), self)
        sc_full.activated.connect(self._toggle_fullscreen)
        sc_intr = QShortcut(QKeySequence("Escape"), self)
        sc_intr.activated.connect(self._do_interrupt)

    def _show_camera_frame(self, img_bytes: bytes):
        """Slot — display camera preview overlay (main thread)."""
        self._cam_preview.show_frame(img_bytes)
        cw = self.centralWidget()
        pw = _CameraPreview._W
        ph = self._cam_preview.height()
        self._cam_preview.setGeometry(
            cw.width() - _RIGHT_W - pw - 40,
            cw.height() - _FOOTER_H - ph - 28,
            pw, ph,
        )

    # --- Live camera stream in HUD area ------------------------------------
    def _on_cam_stream(self, start: bool) -> None:
        if start:
            self._hud_cam_stack.setCurrentIndex(1)
        else:
            self._hud_cam_stack.setCurrentIndex(0)
            self._cam_live_lbl.clear()

    def _on_cam_frame(self, data: bytes) -> None:
        px = QPixmap()
        px.loadFromData(data)
        if not px.isNull():
            w, h = self._cam_live_lbl.width(), self._cam_live_lbl.height()
            if w > 1 and h > 1:
                self._cam_live_lbl.setPixmap(
                    px.scaled(w, h,
                              Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
                )

    def start_camera_stream(self) -> None:
        self._cam_stop.clear()
        self._cam_stream_sig.emit(True)
        t = threading.Thread(target=self._cam_loop, daemon=True, name="cam-stream")
        t.start()

    def _cam_loop(self) -> None:
        try:
            import cv2
            # Reuse camera index detected by screen_processor (cached in api_keys.json)
            cam_idx = 0
            try:
                import json as _j
                cfg = _j.loads((CONFIG_DIR / "api_keys.json").read_text())
                cam_idx = int(cfg.get("camera_index", 0))
            except Exception:
                pass
            try:
                backend = cv2.CAP_DSHOW if _OS == "Windows" else cv2.CAP_ANY
            except AttributeError:
                backend = 0
            cap = cv2.VideoCapture(cam_idx, backend)
            if not cap.isOpened():
                cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                return
            # warm-up frames
            for _ in range(5):
                cap.read()
            while not self._cam_stop.wait(0.033) and cap.isOpened():
                ret, frame = cap.read()
                if ret and frame is not None:
                    _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 65])
                    self._cam_frame_sig.emit(buf.tobytes())
            cap.release()
        except Exception as e:
            print(f"[Camera] Stream error: {e}")
        finally:
            self._cam_stream_sig.emit(False)

    def stop_camera_stream(self) -> None:
        self._cam_stop.set()

    # --- Task bar / charts and images in the HUD area ----------------------
    def _on_busy_changed(self, busy: bool) -> None:
        self.hud.busy = bool(busy)
        self.hud.update()

    def _on_image_show(self, path: str, title: str) -> None:
        px = QPixmap(path)
        if px.isNull():
            self._log.append_log(f"SYS: Could not display {path}")
            return
        # One thing in the centre at a time.
        if self._video_on:
            self._on_video_close()
        self._cam_stop.set()
        self._media_path = path
        self._media_title.setText(f"{(title or 'IMAGE')[:60].upper()}")
        self._media_title.setToolTip(path)
        self._media_img.set_source(px)
        self._hud_cam_stack.setCurrentIndex(3)

    def _close_media(self) -> None:
        if self._hud_cam_stack.currentIndex() == 3:
            self._hud_cam_stack.setCurrentIndex(0)
        self._media_img.set_source(None)

    def _open_media_file(self) -> None:
        if self._media_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._media_path))

    def _open_media_folder(self) -> None:
        if self._media_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self._media_path).parent)))

    def close_display(self) -> None:
        """Give the centre back to the HUD, whatever is on it."""
        self._media_close_sig.emit()
        self._video_close_sig.emit()
        self._cam_stop.set()

    # --- Video in the HUD area ---------------------------------------------
    #
    # Everything below runs on the Qt thread. Plugins and the assistant reach it
    # through the signals above, the same way every other panel is driven, so a
    # background thread never touches a widget.
    def _on_video_open(self, source: str, title: str, muted: bool,
                       audio_source: str = "") -> None:
        if not HAVE_VIDEO or not self._video_player:
            self.write_log("SYS: Video playback is not available in this Qt "
                           "install.")
            return
        # A video and the live camera cannot share the centre of the HUD.
        self._cam_stop.set()

        self._video_title.setText(f"{(title or 'VIDEO')[:44].upper()}")
        self._video_split = bool(audio_source)
        self._set_video_muted(bool(muted))

        url = (QUrl.fromLocalFile(source) if Path(source).exists()
               else QUrl(source))
        self._video_player.setSource(url)
        if self._video_split:
            self._video_sound.setSource(QUrl(audio_source))
        self._hud_cam_stack.setCurrentIndex(2)
        self._video_on = True
        # Re-run now that the video counts as playing: _set_video_muted ran
        # before this line and saw no video, so its mic check was a no-op.
        self._sync_mic_for_video()
        self._video_player.play()
        if self._video_split:
            self._video_sound.play()
            self._video_sync.start()

    def _fit_video(self, *_a) -> None:
        """Size the picture to the panel, keeping its shape."""
        if not (self._video_item and self._video_widget):
            return
        try:
            native = self._video_item.nativeSize()
            if native.isEmpty():
                return
            view = self._video_widget.viewport().size()
            scale = min(view.width() / native.width(),
                        view.height() / native.height())
            w, h = native.width() * scale, native.height() * scale
            self._video_item.setSize(QSizeF(w, h))
            self._video_scene.setSceneRect(0, 0, w, h)
            self._video_widget.centerOn(self._video_item)
        except Exception:
            pass

    def _on_video_close(self) -> None:
        if self._video_sync:
            self._video_sync.stop()
        for p in (self._video_player, self._video_sound):
            if p:
                p.stop()
                p.setSource(QUrl())
        self._video_split = False
        self._video_on = False
        self._hud_cam_stack.setCurrentIndex(0)
        self._sync_mic_for_video()      # gives the microphone back

    def _set_video_muted(self, muted: bool) -> None:
        """Silence whichever output is carrying the sound for this video."""
        muted = bool(muted)
        if self._video_audio:
            # When the sound is a separate stream this player has none, but
            # muting it too costs nothing and keeps the two paths identical.
            self._video_audio.setMuted(muted)
        if self._video_sound_out:
            self._video_sound_out.setMuted(muted)
        self._sync_video_mute_btn()
        self._sync_mic_for_video()

    def _on_video_mute(self, muted: bool) -> None:
        self._set_video_muted(muted)

    def _sync_mic_for_video(self) -> None:
        """Close the microphone while the video is making sound.

        JARVIS subtracts its OWN output from the microphone — that is what
        core/echo.py does — but a video plays through a different output
        entirely, so the guard has never heard of it and the assistant answers
        the film. There is no arrangement in which an open microphone and a
        loudspeaker in the same room do not do that.

        So the microphone closes for exactly as long as the sound is on, and
        opens again by itself the moment it goes off or the video is closed.
        Only if JARVIS closed it: a microphone the user muted themselves stays
        muted, and pressing the mute key during a video hands the decision back
        to them for good.
        """
        sound_on = bool(self._video_on and self._video_sound_out
                        and not self._video_sound_out.isMuted())
        if sound_on and not self._muted:
            self._video_auto_muted = True
            self._set_muted(True, "The video's sound is on — silence it, close "
                                  "it, or press F4 to talk. Typing still works.")
        elif not sound_on and self._video_auto_muted:
            self._video_auto_muted = False
            self._set_muted(False, "The video is quiet again.")

    def _sync_video_sound(self) -> None:
        """Keep the separate soundtrack in step with the picture.

        Two players started at the same moment do not stay together: they buffer
        independently, and measured on a real stream they were about half a
        second apart after nine seconds. So the sound is nudged back to the
        picture whenever it drifts far enough to hear — and only then, because
        correcting a smaller gap is itself audible.
        """
        if not (self._video_split and self._video_sound and self._video_player):
            return
        try:
            if self._video_player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                return
            drift = self._video_sound.position() - self._video_player.position()
            if abs(drift) > 300:
                self._video_sound.setPosition(self._video_player.position())
        except Exception:
            pass

    def _sync_video_mute_btn(self) -> None:
        out = self._video_sound_out if self._video_split else self._video_audio
        muted = bool(out and out.isMuted())
        self._video_mute_btn.setText("SOUND OFF" if muted else "SOUND ON")

    def _toggle_video_mute(self) -> None:
        out = self._video_sound_out if self._video_split else self._video_audio
        if out:
            self._set_video_muted(not out.isMuted())

    def _on_video_error(self, *_a) -> None:
        err = ""
        try:
            err = self._video_player.errorString()
        except Exception:
            pass
        self.write_log(f"SYS: The video could not be played{(' — ' + err) if err else ''}.")
        self._on_video_close()

    def stop_video(self) -> None:
        self._video_close_sig.emit()

    def video_is_playing(self) -> bool:
        return bool(self._video_on)

    # ------------------------------------------------------------------
    # Icon generation — arc-reactor style, rendered with Pillow
    # ------------------------------------------------------------------
    @staticmethod
    def _build_jarvis_icon(out_path: Path) -> bool:
        """
        Render a JARVIS arc-reactor icon at 4× resolution and downsample
        for crisp results at all sizes. Saves a multi-res .ico to out_path.
        Returns True on success.
        """
        try:
            import math
            import PIL.Image
            import PIL.ImageDraw
            import PIL.ImageFilter
        except ImportError:
            return False

        CYAN   = (0, 212, 255)
        DIM    = (0, 100, 140)
        DARK   = (0, 6, 10)
        GLOW   = (0, 160, 200)
        WHITE  = (220, 240, 255)

        def _render(sz: int) -> PIL.Image.Image:
            S  = sz * 4                     # draw at 4× then downscale
            img = PIL.Image.new("RGBA", (S, S), (0, 0, 0, 0))
            d   = PIL.ImageDraw.Draw(img)
            cx = cy = S // 2

            # ── filled background circle ──────────────────────────────────
            R = S // 2 - 2
            d.ellipse([cx-R, cy-R, cx+R, cy+R], fill=(*DARK, 255))

            # ── outer border ring ─────────────────────────────────────────
            lw = max(2, S // 40)
            d.ellipse([cx-R, cy-R, cx+R, cy+R],
                      outline=(*CYAN, 220), width=lw)

            # ── mid decorative ring ───────────────────────────────────────
            R2 = int(R * 0.72)
            d.ellipse([cx-R2, cy-R2, cx+R2, cy+R2],
                      outline=(*DIM, 180), width=max(1, lw // 2))

            # ── 6 radial spokes (hex bolt) ────────────────────────────────
            R_inner = int(R * 0.30)
            R_outer = int(R * 0.62)
            spoke_w = max(1, S // 80)
            for i in range(6):
                angle = math.radians(i * 60 - 30)
                x1 = cx + int(R_inner * math.cos(angle))
                y1 = cy + int(R_inner * math.sin(angle))
                x2 = cx + int(R_outer * math.cos(angle))
                y2 = cy + int(R_outer * math.sin(angle))
                d.line([x1, y1, x2, y2], fill=(*GLOW, 200), width=spoke_w)

            # ── 6 tick marks on outer ring ────────────────────────────────
            for i in range(6):
                angle = math.radians(i * 60)
                for dr in range(lw * 2):
                    rx = (R - lw - dr)
                    d.point(
                        [cx + int(rx * math.cos(angle)),
                         cy + int(rx * math.sin(angle))],
                        fill=(*WHITE, 220),
                    )

            # ── inner glowing ring ────────────────────────────────────────
            Ri = int(R * 0.26)
            d.ellipse([cx-Ri, cy-Ri, cx+Ri, cy+Ri],
                      outline=(*CYAN, 255), width=max(2, lw))

            # ── bright glow soft blur applied before core ─────────────────
            # (draw a slightly larger cyan circle on a separate layer)
            glow_layer = PIL.Image.new("RGBA", (S, S), (0, 0, 0, 0))
            gd = PIL.ImageDraw.Draw(glow_layer)
            Rc = int(R * 0.13)
            gd.ellipse([cx-Rc*2, cy-Rc*2, cx+Rc*2, cy+Rc*2],
                       fill=(*CYAN, 110))
            glow_layer = glow_layer.filter(PIL.ImageFilter.GaussianBlur(S // 14))
            img = PIL.Image.alpha_composite(img, glow_layer)
            d   = PIL.ImageDraw.Draw(img)

            # ── core dot ──────────────────────────────────────────────────
            d.ellipse([cx-Rc, cy-Rc, cx+Rc, cy+Rc], fill=(*WHITE, 255))

            # ── downscale to target size ──────────────────────────────────
            return img.resize((sz, sz), PIL.Image.LANCZOS)

        try:
            sizes  = [256, 128, 64, 48, 32, 16]
            frames = [_render(s) for s in sizes]
            frames[0].save(
                out_path,
                format="ICO",
                append_images=frames[1:],
                sizes=[(s, s) for s in sizes],
            )
            return True
        except Exception as e:
            print(f"[Shortcut] ⚠️  Icon generation failed: {e}")
            return False

    @staticmethod
    def _create_lnk_windows(lnk: str, target: str, args: str,
                             work_dir: str, icon_loc: str) -> None:
        """
        Create a Windows .lnk shortcut WITHOUT launching PowerShell or cmd.
        Tries win32com (pywin32) first; falls back to wscript.exe + VBScript.
        wscript.exe is a GUI-mode host — it never opens a console window.
        """
        # ── Option 1: pywin32 (pure Python COM, zero subprocess) ──────────
        try:
            from win32com.client import Dispatch   # type: ignore
            sh = Dispatch("WScript.Shell")
            sc = sh.CreateShortCut(lnk)
            sc.TargetPath       = target
            sc.Arguments        = f'"{args}"'
            sc.WorkingDirectory = work_dir
            sc.Description      = "J.A.R.V.I.S AI Assistant"
            sc.IconLocation     = icon_loc
            sc.save()
            return
        except ImportError:
            pass

        # ── Option 2: wscript.exe + VBScript (always available on Windows,
        #    GUI-mode executable — never opens a console window) ────────────
        vbs = "\n".join([
            'Set ws = CreateObject("WScript.Shell")',
            f'Set sc = ws.CreateShortcut("{lnk}")',
            f'sc.TargetPath = "{target}"',
            f'sc.Arguments = Chr(34) & "{args}" & Chr(34)',
            f'sc.WorkingDirectory = "{work_dir}"',
            'sc.Description = "J.A.R.V.I.S AI Assistant"',
            f'sc.IconLocation = "{icon_loc}"',
            'sc.Save',
        ])
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".vbs")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(vbs)
            proc = subprocess.Popen(
                ["wscript.exe", "/nologo", tmp],
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW,
            )
            proc.wait(timeout=10)
        finally:
            try:
                os.unlink(tmp)
            except Exception:
                pass

    @staticmethod
    def _desktop_entry(name: str, exe: str, args: list[str], workdir: str = "",
                       icon: str = "", extra: str = "") -> str:
        """A freedesktop .desktop launcher, written to the spec.

        Exec used to be `{python} {script}` as is. A path with a space in it —
        this project lives in "Projet et cours Ynov" — was then read as the
        program "/home/…/Projet" plus arguments, and the launcher did nothing.
        Each Exec argument is now double-quoted, with ", `, $ and \\ escaped
        inside the quotes (the spec's rule), then \\ escaped again and %
        doubled because Exec is itself a key-file string. Other values only
        need \\ and line breaks escaped: spaces are fine there."""
        def value(text: str) -> str:
            return str(text).replace("\\", "\\\\").replace("\n", "\\n")

        def arg(text: str) -> str:
            inner = (str(text).replace("\\", "\\\\").replace('"', '\\"')
                     .replace("`", "\\`").replace("$", "\\$"))
            return f'"{inner}"'

        # GLib checks that the program exists before it turns %% back into %,
        # so a program path with a % in it is never found: /usr/bin/env runs it
        # instead (measured with `gio launch`; arguments are not checked).
        argv = ["/usr/bin/env", exe, *args] if "%" in str(exe) else [exe, *args]
        exec_line = " ".join(arg(a) for a in argv)
        exec_line = exec_line.replace("\\", "\\\\").replace("%", "%%")
        lines = ["[Desktop Entry]", "Version=1.0", "Type=Application",
                 f"Name={value(name)}", "Comment=Assistant vocal JARVIS",
                 f"Exec={exec_line}", "Terminal=false", "StartupNotify=true",
                 "Categories=Utility;"]
        if workdir:
            lines.append(f"Path={value(workdir)}")
        if icon:
            lines.append(f"Icon={value(icon)}")
        return "\n".join(lines) + "\n" + extra

    @staticmethod
    def _trust_launcher(path: Path) -> bool:
        """Mark a launcher on the desktop as allowed to run.

        Ubuntu's desktop (GNOME, Desktop Icons NG) shows a .desktop file it
        does not trust as a plain unreadable file, executable bit or not, until
        someone right-clicks it → « Autoriser le lancement ». That is what this
        does, through gio. False when gio is missing or refuses (another
        desktop): the file still works from a file manager.

        The snap VS Code terminal leaks GIO_MODULE_DIR (core/snap_compat.py):
        with it, gio loads the snap's modules, has no metadata support and
        answers « attribut non pris en charge ». main.py already drops it at
        start; the call drops it again so it never depends on that."""
        from core.snap_compat import _SNAP_VARS
        env = {k: v for k, v in os.environ.items()
               if not (k in _SNAP_VARS and "/snap/" in v)}
        try:
            done = subprocess.run(["gio", "set", str(path), "metadata::trusted", "true"],
                                  capture_output=True, timeout=5, env=env)
            return done.returncode == 0
        except Exception:
            return False

    @staticmethod
    def _get_desktop_dir() -> Path:
        """
        Resolve the user's REAL desktop directory instead of assuming
        ~/Desktop, which breaks when:
          • OneDrive "Known Folder Move" relocates the desktop
            (C:/Users/x/OneDrive/Desktop) — very common on Win 10/11;
          • the XDG desktop is localized on Linux (~/Masaüstü,
            ~/Schreibtisch, ~/Bureau, …).
        Falls back to ~/Desktop only as a last resort.
        """
        home = Path.home()
        _os = platform.system()

        if _os == "Windows":
            # ── 1) SHGetKnownFolderPath(FOLDERID_Desktop) — the canonical
            #       answer; follows OneDrive redirection. No dependencies. ──
            try:
                import ctypes
                from ctypes import wintypes

                class _GUID(ctypes.Structure):
                    _fields_ = [("Data1", wintypes.DWORD),
                                ("Data2", wintypes.WORD),
                                ("Data3", wintypes.WORD),
                                ("Data4", ctypes.c_ubyte * 8)]

                # FOLDERID_Desktop {B4BFCC3A-DB2C-424C-B029-7FE99A87C641}
                fid = _GUID(0xB4BFCC3A, 0xDB2C, 0x424C,
                            (ctypes.c_ubyte * 8)(0xB0, 0x29, 0x7F, 0xE9,
                                                 0x9A, 0x87, 0xC6, 0x41))
                buf = ctypes.c_wchar_p()
                if ctypes.windll.shell32.SHGetKnownFolderPath(
                        ctypes.byref(fid), 0, None, ctypes.byref(buf)) == 0:
                    p = Path(buf.value)
                    ctypes.windll.ole32.CoTaskMemFree(buf)
                    if p.is_dir():
                        return p
            except Exception:
                pass

            # ── 2) Registry: User Shell Folders (may contain %VARS%) ──────
            try:
                import winreg
                with winreg.OpenKey(
                        winreg.HKEY_CURRENT_USER,
                        r"Software\Microsoft\Windows\CurrentVersion"
                        r"\Explorer\User Shell Folders") as key:
                    val, _t = winreg.QueryValueEx(key, "Desktop")
                p = Path(os.path.expandvars(val))
                if p.is_dir():
                    return p
            except Exception:
                pass

        elif _os == "Linux":
            # ── xdg-user-dir honours localized names (~/Masaüstü, …) ──────
            try:
                out = subprocess.run(["xdg-user-dir", "DESKTOP"],
                                     capture_output=True, text=True, timeout=5)
                p = Path(out.stdout.strip())
                if out.stdout.strip() and p != home and p.is_dir():
                    return p
            except Exception:
                pass
            try:
                cfg = home / ".config" / "user-dirs.dirs"
                for line in cfg.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line.startswith("XDG_DESKTOP_DIR"):
                        val = line.split("=", 1)[1].strip().strip('"')
                        p = Path(val.replace("$HOME", str(home)))
                        if p != home and p.is_dir():
                            return p
            except Exception:
                pass

        # macOS: ~/Desktop is always the real path (localization is
        # display-only). Everything else lands here as a last resort.
        return home / "Desktop"

    def _create_desktop_shortcut(self):
        """
        Create a desktop shortcut on Windows / macOS / Linux.
        Never opens a terminal, console, or PowerShell window on any platform.
        """
        import stat as _stat
        script  = Path(__file__).resolve().parent / "main.py"
        python  = Path(sys.executable)
        desktop = self._get_desktop_dir()

        # Arc-reactor icon (.ico — also exported as .png for Linux/macOS)
        ico_path = Path(__file__).resolve().parent / "config" / "jarvis.ico"
        if not ico_path.exists():
            self._build_jarvis_icon(ico_path)

        try:
            _os = platform.system()

            # ── Windows ───────────────────────────────────────────────────────
            if _os == "Windows":
                pythonw  = python.parent / "pythonw.exe"
                target   = str(pythonw if pythonw.exists() else python)
                lnk      = str(desktop / "J.A.R.V.I.S.lnk")
                icon_loc = str(ico_path) if ico_path.exists() else f"{target},0"
                self._create_lnk_windows(lnk, target, str(script),
                                         str(script.parent), icon_loc)

            # ── macOS — proper .app bundle (no Terminal window) ───────────────
            elif _os == "Darwin":
                app     = desktop / "J.A.R.V.I.S.app"
                mac_dir = app / "Contents" / "MacOS"
                res_dir = app / "Contents" / "Resources"
                mac_dir.mkdir(parents=True, exist_ok=True)
                res_dir.mkdir(exist_ok=True)

                # Launcher executable (bash — runs as background process,
                # macOS does NOT open Terminal for executables inside .app bundles)
                launcher = mac_dir / "JARVIS"
                launcher.write_text(
                    "#!/usr/bin/env bash\n"
                    f'cd "{script.parent}"\n'
                    f'exec "{python}" "{script}"\n'
                )
                launcher.chmod(launcher.stat().st_mode
                               | _stat.S_IEXEC | _stat.S_IXGRP | _stat.S_IXOTH)

                # Minimal Info.plist (required for .app recognition)
                (app / "Contents" / "Info.plist").write_text(
                    '<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
                    '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                    '<plist version="1.0"><dict>\n'
                    '  <key>CFBundleExecutable</key><string>JARVIS</string>\n'
                    '  <key>CFBundleIdentifier</key>'
                    '<string>com.jarvis.assistant</string>\n'
                    '  <key>CFBundleName</key><string>J.A.R.V.I.S</string>\n'
                    '  <key>CFBundlePackageType</key><string>APPL</string>\n'
                    '  <key>CFBundleVersion</key><string>1.0</string>\n'
                    '</dict></plist>\n'
                )

                # Optional: copy icon as .icns (skip silently if Pillow is missing)
                try:
                    import PIL.Image
                    icns = res_dir / "AppIcon.icns"
                    PIL.Image.open(ico_path).save(icns, format="ICNS")
                    # Inject icon reference into plist
                    plist = app / "Contents" / "Info.plist"
                    txt = plist.read_text()
                    plist.write_text(
                        txt.replace(
                            '</dict></plist>',
                            '  <key>CFBundleIconFile</key>'
                            '<string>AppIcon</string>\n</dict></plist>\n',
                        )
                    )
                except Exception:
                    pass  # icon is optional

            # ── Linux — .desktop file (Terminal=false, no console) ────────────
            else:
                # Export .ico → .png for better desktop integration
                png_path = ico_path.with_suffix(".png")
                if not png_path.exists() and ico_path.exists():
                    try:
                        import PIL.Image
                        PIL.Image.open(ico_path).resize(
                            (256, 256), PIL.Image.LANCZOS
                        ).save(png_path, format="PNG")
                    except Exception:
                        png_path = ico_path  # fallback to .ico

                entry = self._desktop_entry(
                    self._assistant_name, str(python), [str(script)],
                    workdir=str(script.parent),
                    icon=str(png_path) if png_path.exists() else "")
                # The same launcher in the applications menu, so Jarvis is
                # found by search and can be pinned to the dock. Its name
                # matches setDesktopFileName("jarvis") in JarvisUI: the running
                # window then takes this icon on the dock.
                apps = Path.home() / ".local" / "share" / "applications"
                apps.mkdir(parents=True, exist_ok=True)
                (apps / "jarvis.desktop").write_text(entry, encoding="utf-8")

                desktop.mkdir(parents=True, exist_ok=True)
                old = desktop / "J.A.R.V.I.S.desktop"   # what this button used to write
                if old.is_file():
                    old.unlink()
                desk = desktop / "jarvis.desktop"
                desk.write_text(entry, encoding="utf-8")
                desk.chmod(0o755)
                if not self._trust_launcher(desk):
                    self._log.append_log(
                        "SYS: Desktop shortcut created — if it shows as a file, right-click it "
                        "→ « Autoriser le lancement ».")
                    return
                self._log.append_log("SYS: Desktop shortcut created (desktop + applications menu).")
                return

            self._log.append_log("SYS: Desktop shortcut created.")
        except Exception as e:
            self._log.append_log(f"ERR: Shortcut failed — {e}")

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cw = self.centralWidget()
        if self._overlay and self._overlay.isVisible():
            ow, oh = 460, 390
            self._overlay.setGeometry(
                (cw.width()  - ow) // 2,
                (cw.height() - oh) // 2,
                ow, oh,
            )
        if self._remote_overlay and self._remote_overlay.isVisible():
            ow, oh = RemoteKeyOverlay._OW, RemoteKeyOverlay._OH
            self._remote_overlay.setGeometry(
                (cw.width()  - ow) // 2,
                (cw.height() - oh) // 2,
                ow, oh,
            )
        if self._customize_overlay and self._customize_overlay.isVisible():
            ow, oh = CustomizeOverlay._OW, CustomizeOverlay._OH
            self._customize_overlay.setGeometry(
                (cw.width()  - ow) // 2,
                (cw.height() - oh) // 2,
                ow, oh,
            )
        # Camera preview — bottom-right corner of the center/HUD area
        pw = _CameraPreview._W
        ph = self._cam_preview.height() or _CameraPreview._H
        self._cam_preview.setGeometry(
            cw.width() - _RIGHT_W - pw - 40,
            cw.height() - _FOOTER_H - ph - 28,
            pw, ph,
        )
        self._apply_responsive()
        # Clipboard panel — bottom-center
        if hasattr(self, '_clipboard_panel') and self._clipboard_panel.isVisible():
            self._position_clipboard_panel()
        if hasattr(self, '_menu') and self._menu.isVisible():
            self._position_menu()
        self._fit_video()

    def _update_metrics(self):
        """Every 2 s: the machine's figures — rings, uptime, network and the
        system tile — all read without blocking."""
        snap = _metrics.snapshot()
        cpu, mem, net = snap["cpu"], snap["mem"], snap["net"]
        self._ring_cpu.set_value(cpu, f"{cpu:.0f}%")
        self._ring_mem.set_value(mem, f"{mem:.0f}%")
        disk = self._slow.get("disk")
        if disk is not None:
            self._ring_disk.set_value(disk, f"{disk:.0f}%")

        extra = []
        if snap["gpu"] >= 0:
            extra.append(f"GPU {snap['gpu']:.0f}%")
        if snap["tmp"] >= 0:
            extra.append(f"TEMP {snap['tmp']:.0f}°C")
        try:
            extra.append(f"PROC {len(psutil.pids())}")
        except Exception:
            pass
        self._sys_extra.setText("   ·   ".join(extra))

        net_str = f"{net * 1024:.0f} KB/s" if net < 1.0 else f"{net:.1f} MB/s"
        self._chip_net.set(title=net_str)
        try:
            elapsed = time.time() - psutil.boot_time()
            self._chip_up.set(title=f"{int(elapsed // 3600):02d} h {int(elapsed % 3600 // 60):02d}")
        except Exception:
            self._chip_up.set(title="--")

        load = max(cpu, mem)
        self._tile_system.set(status="High load" if load > 85 else
                              "Busy" if load > 65 else "Optimal",
                              colour=C.RED if load > 85 else C.ACC if load > 65 else C.GREEN)

    # ── The command centre: sidebar, top bar, dashboard, bottom bar ─────────

    def _build_sidebar(self) -> QWidget:
        """The navigation column: the name, the pages and panels, and the
        voice card (meter, microphone, FOCUS MODE) at the bottom."""
        w = QWidget()
        w.setObjectName("Sidebar")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setFixedWidth(_SIDE_W)
        w.setStyleSheet(f"QWidget#Sidebar {{ background: {C.DARK}; "
                        f"border-right: 1px solid {C.BORDER}; }}")
        self._sidebar = w
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 0, 14, 16)
        lay.setSpacing(4)

        # The name, beside the mark of the core. Plain containers are made
        # transparent: the page's background would otherwise paint them.
        brand = QWidget()
        brand.setStyleSheet("background: transparent;")
        brand.setFixedHeight(_HEADER_H)
        bl = QHBoxLayout(brand)
        bl.setContentsMargins(4, 0, 0, 0)
        bl.setSpacing(10)
        self._brand_mark = QLabel()
        self._brand_mark.setPixmap(_icon_pixmap("core", C.PRI, 34))
        self._brand_mark.setStyleSheet("background: transparent;")
        self._accent_icons.append((self._brand_mark, "core", 34))
        bl.addWidget(self._brand_mark)
        names = QVBoxLayout()
        names.setSpacing(0)
        self._title_lbl = _caps(17, C.WHITE, spacing=5.0)
        self._title_lbl.setText(self._assistant_name.upper())
        names.addWidget(self._title_lbl)
        self._sub_lbl = _caps(7, C.PRI, QFont.Weight.DemiBold, spacing=2.2)
        self._sub_lbl.setText("COMMAND CENTER")
        names.addWidget(self._sub_lbl)
        self._brand_names = QWidget()
        self._brand_names.setLayout(names)
        bl.addWidget(self._brand_names)
        bl.addStretch()
        lay.addWidget(brand)
        lay.addSpacing(10)

        self._nav_btns: list[tuple[QPushButton, str]] = []

        def nav(icon: str, text: str, tip: str, slot, checkable: bool = False) -> QPushButton:
            b = QPushButton(text)
            b.setFixedHeight(40)
            b.setFont(_font(9))
            b.setIcon(_line_icon(icon, C.TEXT_MED))
            b.setIconSize(QSize(18, 18))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            b.setCheckable(checkable)
            b.setStyleSheet(_side_style())
            b.clicked.connect(slot)
            lay.addWidget(b)
            self._nav_btns.append((b, text))
            return b

        self._home_btn = nav("grid", "Command Center", "The dashboard round the core",
                             self._go_home, checkable=True)
        self._home_btn.setChecked(True)
        self._dir_btn = nav("folder", "Direction Projet",
                            "Direction Projet — un brief, et Jarvis fait tout le dossier",
                            self._toggle_direction, checkable=True)
        # « Écoute le cours » (actions/lecture.py): the same line starts the
        # listening and stops it, and the synthesis is made.
        self._lecture_btn = nav("headset", "Écoute le cours", "", self._toggle_lecture)
        self._style_lecture_btn(False)
        self._graph_btn = nav("graph", "Graphe mémoire",
                              "Ce dont Jarvis se souvient : ses faits, tes conversations "
                              "(clic sur l'une pour la reprendre), et les liens que tu traces",
                              self._toggle_graph, checkable=True)
        self._lab_btn = nav("flask", "Laboratoire",
                            "Des environnements isolés pour installer, tester et comparer du code",
                            self._toggle_lab, checkable=True)
        self._editor_btn = nav("code", "Éditeur",
                               "Un mini VS Code : tes fichiers, un terminal, et Claude pour coder",
                               self._toggle_editor, checkable=True)
        self._journal_btn = nav("journal", "Journal",
                                "Tout ce que Jarvis a fait sur cet ordinateur : filtrer, "
                                "chercher, annuler, exporter",
                                self._toggle_journal, checkable=True)
        nav("chip", "AI Engine", "Claude or Gemini only, models, usage", self._open_claude_panel)
        self._plug_btn = nav("blocks", "Plugins", "Turn plugins on or off",
                             self._open_plugin_manager)
        nav("speaker", "Audio Devices", "Microphone and speakers", self._open_audio_devices)
        nav("sliders", "Customise", "Name, voice and colour of the assistant",
            self._open_customize)
        nav("phone", "Remote Control", "Use the assistant from your phone", self._open_remote)
        lay.addStretch()

        # The voice card: what the microphone hears, and the switch for it.
        self._voice_card = Card("Voice status", pad=12)
        vb = self._voice_card.body
        vb.setSpacing(4)
        self._side_wave = Waveform(lambda: self.hud._amp_disp,
                                   lambda: C.MUTED_C if self._muted else C.PRI, bars=30)
        self._side_wave.setFixedHeight(34)
        vb.addWidget(self._side_wave)
        self._voice_state = _text_label(8, C.TEXT_MED, "Listening…")
        self._voice_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vb.addWidget(self._voice_state)
        self._mic_big = MicButton()
        self._mic_big.clicked.connect(self._toggle_mute)
        vb.addWidget(self._mic_big, alignment=Qt.AlignmentFlag.AlignHCenter)
        self._mic_hint = _text_label(7, C.TEXT_DIM, "Tap to mute  ·  F4")
        self._mic_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vb.addWidget(self._mic_hint)
        lay.addWidget(self._voice_card)
        lay.addSpacing(8)
        self._focus_btn = QPushButton("  Focus Mode")
        self._focus_btn.setFixedHeight(38)
        self._focus_btn.setFont(_font(8, QFont.Weight.Bold))
        self._focus_btn.setIcon(_line_icon("spark", C.PRI, 16))
        self._accent_icons.append((self._focus_btn, "spark", 16))
        self._focus_btn.setCheckable(True)
        self._focus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._focus_btn.setToolTip("Only the core and the conversation")
        self._focus_btn.setStyleSheet(_ghost_style(radius=19).replace(
            "text-align: left", "text-align: center"))
        self._focus_btn.clicked.connect(self._toggle_focus)
        lay.addWidget(self._focus_btn)
        return w

    def _set_side_compact(self, compact: bool) -> None:
        """Icons only on a narrow window; the names come back when there is
        room (the voice card is _apply_responsive's: it needs height too)."""
        self._side_compact = compact
        self._sidebar.setFixedWidth(_SIDE_W_S if compact else _SIDE_W)
        self._brand_names.setVisible(not compact)
        self._focus_btn.setText("" if compact else "  Focus Mode")
        for b, text in self._nav_btns:
            if b is self._lecture_btn:
                continue                    # its text is set by _style_lecture_btn
            b.setText("" if compact else text)
            b.setStyleSheet(_side_style(compact=compact))
        self._style_lecture_btn(self._lecture is not None)

    def _build_topbar(self) -> QWidget:
        """The status of the assistant on the left, the date and the time in
        the middle, full screen, settings and the user on the right."""
        w = QWidget()
        w.setObjectName("Topbar")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setFixedHeight(_HEADER_H)
        w.setStyleSheet(f"QWidget#Topbar {{ background: {C.DARK}; "
                        f"border-bottom: 1px solid {C.BORDER}; }}")
        grid = QGridLayout(w)
        # The margin of the cards below (_GUTTER): the pill starts where the
        # first card does, the user button ends where the conversation does.
        grid.setContentsMargins(_GUTTER, 0, _GUTTER, 0)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)

        # Left: SYSTEM STATUS · ONLINE, in a pill.
        pill = QFrame()
        pill.setObjectName("Pill")
        pill.setStyleSheet(f"QFrame#Pill {{ background: {C.PANEL}; "
                           f"border: 1px solid {C.BORDER_B}; border-radius: 15px; }}")
        pill.setFixedHeight(30)
        pl = QHBoxLayout(pill)
        pl.setContentsMargins(14, 0, 14, 0)
        pl.setSpacing(8)
        cap = _caps(8, C.TEXT, spacing=1.6)
        cap.setText("SYSTEM STATUS")
        pl.addWidget(cap)
        self._status_dot = QLabel("●")
        self._status_dot.setFont(_font(8))
        pl.addWidget(self._status_dot)
        self._status_word = _caps(8, C.GREEN, spacing=1.6)
        pl.addWidget(self._status_word)

        # Beside it, the response persona in use (#15); a click lists them.
        self._persona_btn = QPushButton()
        self._persona_btn.setFixedHeight(30)
        f = _display(8, QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.6)
        self._persona_btn.setFont(f)
        self._persona_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._persona_btn.setToolTip("Style des réponses — cliquer pour en changer "
                                     "(ou dire « passe en mode concis »)")
        self._persona_btn.setStyleSheet(f"""
            QPushButton {{ background: {C.PANEL}; color: {C.PURPLE};
                border: 1px solid {C.BORDER_B}; border-radius: 15px; padding: 0 14px; }}
            QPushButton:hover {{ border-color: {C.PURPLE}; }}
        """)
        self._persona_btn.clicked.connect(self._persona_menu)
        left = QHBoxLayout()
        left.setSpacing(8)
        left.addWidget(pill)
        left.addWidget(self._persona_btn)
        grid.addLayout(left, 0, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        from core import persona as _persona
        self._show_persona(_persona.active())

        # Middle: the date over the time, lit.
        mid = QVBoxLayout()
        mid.setSpacing(0)
        self._date_lbl = _text_label(8, C.TEXT_MED)
        self._date_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mid.addWidget(self._date_lbl)
        self._clock_lbl = QLabel("00:00:00")
        f = _display(21, QFont.Weight.Bold, tabular=True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.0)
        self._clock_lbl.setFont(f)
        self._clock_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._clock_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        glow = QGraphicsDropShadowEffect(self._clock_lbl)
        glow.setOffset(0, 0)
        glow.setBlurRadius(18)
        glow.setColor(qcol(C.PRI, 170))
        self._clock_lbl.setGraphicsEffect(glow)
        mid.addWidget(self._clock_lbl)
        grid.addLayout(mid, 0, 1, Qt.AlignmentFlag.AlignCenter)

        # Right: full screen, settings, and who is at the controls.
        right = QHBoxLayout()
        right.setSpacing(8)

        def square(icon: str, tip: str, slot, checkable: bool = False) -> QPushButton:
            b = QPushButton()
            b.setIcon(_line_icon(icon, C.TEXT_MED))
            b.setIconSize(QSize(18, 18))
            b.setFixedSize(38, 38)
            b.setCheckable(checkable)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            # _ghost_style sets rows of text on the left; an icon alone goes in
            # the middle of its square.
            b.setStyleSheet(_ghost_style().replace("text-align: left; padding: 0 12px",
                                                   "text-align: center; padding: 0"))
            b.clicked.connect(slot)
            right.addWidget(b)
            return b

        square("expand", "Full screen  ·  F11", self._toggle_fullscreen)
        self._menu_btn = square("gear", "Settings: wake word, push-to-talk, start-up, plugins",
                                self._toggle_menu, checkable=True)
        self._user_btn = QPushButton()
        self._user_btn.setFixedHeight(38)
        self._user_btn.setIcon(_line_icon("user", C.PRI, 18))
        self._accent_icons.append((self._user_btn, "user", 18))
        self._user_btn.setIconSize(QSize(18, 18))
        self._user_btn.setFont(_font(8, QFont.Weight.Bold))
        self._user_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._user_btn.setToolTip("Customise the assistant")
        self._user_btn.setStyleSheet(_ghost_style(radius=19))
        self._user_btn.clicked.connect(self._open_customize)
        self._set_user_label(_read_full_config().get("user_name") or "")
        right.addWidget(self._user_btn)
        grid.addLayout(right, 0, 2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return w

    def _set_user_label(self, user_name: str) -> None:
        name = (user_name or "").strip()
        self._user_btn.setText(f"  {name}  ·  Operator" if name else "  Operator")

    # ── Response persona (AMELIORATIONS #15) ─────────────────────────────────

    def _show_persona(self, key: str) -> None:
        """The pill says which persona answers."""
        from core import persona
        self._persona_btn.setText(f"STYLE · {persona.label(key).upper()}")

    def _persona_menu(self) -> None:
        from core import persona
        menu = QMenu(self)
        menu.setStyleSheet(f"""
            QMenu {{ background: {C.PANEL2}; color: {C.TEXT};
                border: 1px solid {C.BORDER_B}; padding: 4px; }}
            QMenu::item {{ padding: 6px 22px 6px 14px; border-radius: 4px; }}
            QMenu::item:selected {{ background: {C.PRI_GHO}; color: {C.WHITE}; }}
            QMenu::indicator {{ width: 0; }}
        """)
        current = persona.active()
        for key, (lbl, _) in persona.PERSONAS.items():
            act = menu.addAction(("●  " if key == current else "     ") + lbl)
            act.triggered.connect(lambda _=False, k=key: self._pick_persona(k))
        btn = self._persona_btn
        menu.exec(btn.mapToGlobal(QPoint(0, btn.height() + 4)))

    def _pick_persona(self, key: str) -> None:
        """A persona chosen in the window: saved, shown, and handed to the
        running session (main.py sends it without reconnecting)."""
        from core import persona
        if key == persona.active():
            return
        persona.save(key)
        self._show_persona(key)
        self._log.append_log(f"SYS: Style des réponses — {persona.label(key)}.")
        if self.on_persona_change:
            self.on_persona_change(key)

    def _build_footer(self) -> QWidget:
        """The machine on the left, TALK in the middle, STOP and the
        briefing on the right."""
        w = QWidget()
        w.setObjectName("Footer")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setFixedHeight(_FOOTER_H)
        w.setStyleSheet(f"QWidget#Footer {{ background: {C.DARK}; "
                        f"border-top: 1px solid {C.BORDER}; }}")
        grid = QGridLayout(w)
        grid.setContentsMargins(_GUTTER, 0, _GUTTER, 0)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)

        left = QHBoxLayout()
        left.setSpacing(8)
        os_name = {"Windows": "Windows", "Darwin": "macOS", "Linux": "Linux"}.get(_OS, _OS)
        chips = (("monitor", os_name, "SYSTEM"), ("clock", "--", "UPTIME"),
                 ("wifi", "--", "NETWORK"))
        made = []
        for icon, value, caption in chips:
            chip = Tile(icon, value, caption, "PRI")
            chip.setFixedSize(150, 44)
            chip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            left.addWidget(chip)
            made.append(chip)
        _os_chip, self._chip_up, self._chip_net = made
        left.addStretch()
        grid.addLayout(left, 0, 0)

        self._talk_btn = TalkButton(lambda: self.hud._amp_disp)
        self._talk_btn.title = f"TALK TO {self._assistant_name.upper()}"
        self._talk_btn.setToolTip("Turn the microphone on or off  ·  F4")
        self._talk_btn.clicked.connect(self._toggle_mute)
        grid.addWidget(self._talk_btn, 0, 1, Qt.AlignmentFlag.AlignCenter)

        right = QHBoxLayout()
        right.setSpacing(8)
        right.addStretch()
        brief = QPushButton("  Briefing")
        brief.setFixedHeight(38)
        brief.setFont(_font(8, QFont.Weight.Bold))
        brief.setIcon(_line_icon("play", C.PRI, 14))
        self._accent_icons.append((brief, "play", 14))
        brief.setCursor(Qt.CursorShape.PointingHandCursor)
        brief.setToolTip("The assistant greets you with the time, your memory and the news")
        brief.setStyleSheet(_ghost_style())
        brief.clicked.connect(self._ask_briefing)
        right.addWidget(brief)
        grid.addLayout(right, 0, 2)
        return w

    def _build_dashboard(self, stage: QWidget) -> QWidget:
        """The cards round the core: what the assistant is and does on the
        first row, its agents and tasks on the second, the machine, the
        memory and the AI engines on the third."""
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(12)
        self._core_card = self._build_core_card()
        top.addWidget(self._core_card)
        stage_card = Card(pad=6)
        stage_card.body.addWidget(stage)
        top.addWidget(stage_card, stretch=1)
        lay.addLayout(top, stretch=1)

        self._row_mid = QWidget()
        mid = QHBoxLayout(self._row_mid)
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(12)
        mid.addWidget(self._build_agents_card(), stretch=4)
        mid.addWidget(self._build_timeline_card(), stretch=3)
        mid.addWidget(self._build_quick_card(), stretch=3)
        self._row_mid.setFixedHeight(172)
        lay.addWidget(self._row_mid)

        self._row_low = QWidget()
        low = QHBoxLayout(self._row_low)
        low.setContentsMargins(0, 0, 0, 0)
        low.setSpacing(12)
        low.addWidget(self._build_system_card(), stretch=3)
        low.addWidget(self._build_memory_card(), stretch=3)
        low.addWidget(self._build_llm_card(), stretch=4)
        self._row_low.setFixedHeight(184)
        lay.addWidget(self._row_low)
        # In the order they light up when coming back here (#10).
        self._dash_cards = [self._core_card, stage_card,
                            *self._row_mid.findChildren(Card, options=Qt.FindChildOption.FindDirectChildrenOnly),
                            *self._row_low.findChildren(Card, options=Qt.FindChildOption.FindDirectChildrenOnly)]
        return w

    def _build_core_card(self) -> Card:
        card = Card("AI Core overview")
        card.setFixedWidth(258)
        self._tile_engine = Tile("chip", "AI Engine", "…")
        self._tile_engine.clicked.connect(self._open_claude_panel)
        self._tile_memory = Tile("graph", "Graphe mémoire", "…", C.PURPLE)
        self._tile_memory.clicked.connect(self._open_graph)
        self._tile_voice = Tile("mic", "Voice", "…", C.GREEN)
        self._tile_voice.clicked.connect(self._toggle_mute)
        self._tile_wake = Tile("bell", "Wake word", "…", C.TEXT_DIM)
        self._tile_wake.clicked.connect(self._toggle_menu_from_tile)
        self._tile_tasks = Tile("tasks", "Tasks", "Idle", C.TEXT_MED)
        self._tile_tasks.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._tile_system = Tile("shield", "System", "…", C.GREEN)
        self._tile_system.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        for t in (self._tile_engine, self._tile_memory, self._tile_voice,
                  self._tile_wake, self._tile_tasks, self._tile_system):
            card.body.addWidget(t)
        card.body.addStretch()
        return card

    def _build_agents_card(self) -> Card:
        card = Card("Active agents")
        card.add_link("View all  ›", self._show_agents)
        grid = QGridLayout()
        grid.setSpacing(8)
        self._agent_tiles = []
        for i in range(4):
            t = Tile("robot", "", "", C.TEXT_DIM)
            t.clicked.connect(self._show_agents)
            grid.addWidget(t, i // 2, i % 2)
            self._agent_tiles.append(t)
        card.body.addLayout(grid)
        card.body.addStretch()
        self._agents_card = card
        return card

    def _build_timeline_card(self) -> Card:
        card = Card("Mission timeline")
        self._timeline_count = card.add_link("Today")
        self._timeline_count.setEnabled(False)
        self._timeline = TimelineView()
        card.body.addWidget(self._timeline, stretch=1)
        return card

    def _build_quick_card(self) -> Card:
        card = Card("Quick commands")

        def cmd(icon: str, text: str, tip: str, slot) -> None:
            b = QPushButton(f"  {text}")
            b.setFixedHeight(28)
            b.setFont(_font(8))
            b.setIcon(_line_icon(icon, C.PRI, 15))
            self._accent_icons.append((b, icon, 15))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            b.setStyleSheet(_ghost_style())
            b.clicked.connect(slot)
            card.body.addWidget(b)

        cmd("folder", "New project", "Direction Projet: one brief, the whole file",
            self._open_direction)
        cmd("doc", "Briefing", "The assistant greets you with the time and the news",
            self._ask_briefing)
        cmd("compress", "Compact conversation",
            "/compact — summarise the conversation and start lighter", self._ask_compact)
        cmd("phone", "Remote control", "Use the assistant from your phone", self._open_remote)
        card.body.addStretch()
        return card

    def _build_system_card(self) -> Card:
        card = Card("System monitor")
        rings = QHBoxLayout()
        rings.setSpacing(6)
        self._ring_cpu = RingGauge("CPU")
        self._ring_mem = RingGauge("RAM")
        self._ring_disk = RingGauge("DISK")
        for ring in (self._ring_cpu, self._ring_mem, self._ring_disk):
            rings.addWidget(ring)
        card.body.addLayout(rings, stretch=1)
        self._sys_extra = _text_label(7, C.TEXT_DIM)
        self._sys_extra.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body.addWidget(self._sys_extra)
        return card

    def _build_memory_card(self) -> Card:
        card = Card("Memory insights")
        card.add_link("Graph  ›", self._open_graph).setToolTip(
            "Graphe mémoire : les faits, les conversations sauvegardées et leurs liens")
        row = QHBoxLayout()
        row.setSpacing(10)
        self._constellation = Constellation()
        row.addWidget(self._constellation, stretch=1)
        figures = QVBoxLayout()
        figures.setSpacing(0)
        self._mem_figures = {}
        for key, caption in (("facts", "Facts"), ("tokens", "Tokens today"),
                             ("tasks", "Tasks this session")):
            cap = _text_label(7, C.TEXT_DIM, caption)
            val = _caps(13, C.WHITE, spacing=0.5)
            val.setText("--")
            figures.addWidget(cap)
            figures.addWidget(val)
            figures.addSpacing(2)
            self._mem_figures[key] = val
        figures.addStretch()
        row.addLayout(figures)
        card.body.addLayout(row, stretch=1)
        return card

    def _build_llm_card(self) -> Card:
        card = Card("LLM status")
        self._llm_count = _caps(7, C.GREEN, spacing=1.2)
        card.head.addWidget(self._llm_count)
        grid = QGridLayout()
        grid.setSpacing(8)
        self._llm_tiles = {
            "gemini": Tile("wave", "Gemini", "…"),
            "claude": Tile("spark", "Claude", "…"),
            "gateway": Tile("wifi", "Gateway", "…"),
            "images": Tile("sliders", "Images", "…"),
        }
        self._llm_tiles["gemini"].setToolTip("Gemini Live: the voice, and the fallback for text")
        self._llm_tiles["claude"].setToolTip("Claude Code: text calls, projects and agents")
        self._llm_tiles["gateway"].setToolTip("A free LLM gateway for the fast text calls")
        self._llm_tiles["images"].setToolTip("Pollinations: image generation")
        for i, t in enumerate(self._llm_tiles.values()):
            t.clicked.connect(self._open_claude_panel)
            grid.addWidget(t, i // 2, i % 2)
        card.body.addLayout(grid)
        card.body.addStretch()
        return card

    def _tick_clock(self):
        self._clock_lbl.setText(time.strftime("%H:%M:%S"))
        self._date_lbl.setText(time.strftime("%A %d %B %Y").capitalize())

    # ── Dashboard data ───────────────────────────────────────────────────────

    def _sync_live(self) -> None:
        """Every 200 ms: the state on the status pill, the voice card and the
        TALK button, repainted only when it changed."""
        label, colour = self.hud._status()
        key = (label, colour, self._muted)
        if key == self._live_key:
            return
        self._live_key = key
        word, word_col = {
            "MUTED": ("MIC OFF", C.MUTED_C), "CONNECTING": ("CONNECTING", C.ACC2),
            "INITIALISING": ("STARTING", C.ACC2), "SLEEPING": ("STANDBY", C.TEXT_MED),
        }.get(label, ("ONLINE", C.GREEN))
        self._status_word.setText(word)
        self._status_word.setStyleSheet(f"color: {word_col}; background: transparent;")
        self._status_dot.setStyleSheet(f"color: {word_col}; background: transparent;")
        sub = {"LISTENING": "I am listening…", "SPEAKING": "Speaking…",
               "WORKING": "Working on it…", "MUTED": "Microphone off — click to talk",
               "CONNECTING": "Connecting…", "SLEEPING": "Asleep — say the wake word"
               }.get(label, label.capitalize())
        self._talk_btn.sub = sub
        self._talk_btn.colour = colour
        self._voice_state.setText(sub)
        self._voice_state.setStyleSheet(f"color: {colour}; background: transparent;")
        self._mic_big.muted = self._muted
        self._mic_big.update()
        self._mic_hint.setText("Tap to speak  ·  F4" if self._muted else "Tap to mute  ·  F4")
        # The voice tile says what the microphone and the speaker do, whatever
        # task runs meanwhile.
        voice = (("Muted", C.MUTED_C) if self._muted else
                 ("Speaking", "PRI") if self.hud.speaking else
                 {"LISTENING": ("Listening", C.GREEN), "SLEEPING": ("Asleep", C.TEXT_MED),
                  "CONNECTING": ("Connecting…", C.ACC2)}
                 .get(self.hud.state, (self.hud.state.capitalize(), C.TEXT_MED)))
        self._tile_voice.set(status=voice[0], colour=voice[1])
        # The wake word: installed and switched on are read by
        # _refresh_wake_btns (never here: the first check imports the engine,
        # two seconds); awake or asleep is the state itself.
        st = self._wake_cache
        if st is None:
            self._tile_wake.set(status="…", colour=C.TEXT_DIM)
        elif not st["ready"]:
            self._tile_wake.set(status="Not installed", colour=C.TEXT_DIM)
        elif st["enabled"]:
            self._tile_wake.set(status="On — asleep" if label == "SLEEPING" else "On — awake",
                                colour=C.TEXT_MED if label == "SLEEPING" else C.GREEN)
        else:
            self._tile_wake.set(status="Off", colour=C.TEXT_DIM)
        gem = self._llm_tiles["gemini"]
        if self._slow.get("gemini") is False:
            gem.set(status="No API key", colour=C.RED)
        elif label in ("CONNECTING", "INITIALISING"):
            gem.set(status="Connecting…", colour=C.ACC2)
        else:
            gem.set(status="Live · voice", colour=C.GREEN)

    def _refresh_slow(self) -> None:
        """Reads the slow figures in a thread; _apply_slow paints them."""
        def work():
            try:
                self._slow_sig.emit(self._gather_slow())
            except Exception as e:                 # noqa: BLE001 — a card stays as it was
                print(f"[UI] dashboard refresh failed: {e}")
        threading.Thread(target=work, daemon=True, name="dashboard-slow").start()

    @staticmethod
    def _gather_slow() -> dict:
        """Memory fields, engines and keys, the specialists, today's tokens
        and the disk: file reads, kept off the UI thread."""
        out: dict = {}
        cfg = _read_full_config()
        out["engine"] = (cfg.get("ai_engine") or "claude").lower()
        out["gemini"] = bool(cfg.get("gemini_api_key"))
        out["images"] = bool(cfg.get("pollinations_api_key"))
        out["gateway"] = bool(str(cfg.get("gateway_url") or "").strip())
        try:
            from memory.memory_manager import list_fields
            out["fields"] = [(f["key"], int(f["count"])) for f in list_fields()]
        except Exception:
            out["fields"] = []
        try:
            from memory import memory_graph
            out["talks"] = sum(1 for b in memory_graph.load()["blocks"] if b.get("kind") != "fact")
        except Exception:
            out["talks"] = None
        try:
            from core import claude
            out["claude"] = bool(claude.binary())
            out["claude_cool"] = bool(claude.cooling())
        except Exception:
            out["claude"], out["claude_cool"] = False, False
        try:
            from core import usage
            today = usage.day()
            out["tokens"] = sum(int(e.get("in", 0)) + int(e.get("out", 0)) for e in today.values())
        except Exception:
            out["tokens"] = None
        try:
            from core import spaces
            out["spaces"] = [(s.id, s.title, len(s.skills)) for s in spaces.all_spaces()]
        except Exception:
            out["spaces"] = []
        try:
            out["disk"] = psutil.disk_usage(str(Path.home())).percent
        except Exception:
            out["disk"] = None
        return out

    def _apply_slow(self, data: dict) -> None:
        self._slow = data or {}
        d = self._slow
        fields = d.get("fields") or []
        facts = sum(c for _k, c in fields)
        self._constellation.set_fields(fields)
        self._mem_figures["facts"].setText(str(facts))
        tok = d.get("tokens")
        self._mem_figures["tokens"].setText(
            "--" if tok is None else f"{tok / 1000:.1f}k" if tok >= 1000 else str(tok))
        talks = d.get("talks")
        self._tile_memory.set(status=f"{facts} faits" + (f" · {talks} conv." if talks is not None
                                                          else ""), colour=C.PURPLE)

        claude_on = d.get("engine") != "gemini"
        self._tile_engine.set(status="Gemini Live + Claude" if claude_on else "Gemini only",
                              colour="PRI")
        cl = self._llm_tiles["claude"]
        if not d.get("claude"):
            cl.set(status="Not installed", colour=C.TEXT_DIM)
        elif d.get("claude_cool"):
            cl.set(status="Cooling down", colour=C.ACC2)
        elif claude_on:
            cl.set(status="Active", colour=C.GREEN)
        else:
            cl.set(status="Standby", colour=C.ACC2)
        self._llm_tiles["gateway"].set(
            status="Linked" if d.get("gateway") else "Not linked",
            colour=C.GREEN if d.get("gateway") else C.TEXT_DIM)
        self._llm_tiles["images"].set(
            status="Pollinations" if d.get("images") else "Not linked",
            colour=C.GREEN if d.get("images") else C.TEXT_DIM)
        self._live_key = None                       # repaint Gemini's tile too
        self._sync_live()
        linked = sum(1 for t in self._llm_tiles.values() if t.colour == C.GREEN)
        self._llm_count.setText(f"{linked} CONNECTED")

        if self.get_plugins:
            try:
                plugins = self.get_plugins() or []
                on = sum(1 for p in plugins if p.get("enabled", True))
                self._plug_btn.setToolTip(f"Turn plugins on or off — {on} of {len(plugins)} on")
            except Exception:
                pass
        disk = d.get("disk")
        if disk is not None:
            self._ring_disk.set_value(disk, f"{disk:.0f}%")
        self._refresh_tasks()

    # Icons for the specialists of skill_spaces/, by id; the robot otherwise.
    _SPACE_ICONS = {"cyber": "shield", "legal": "doc", "data": "database",
                    "database": "database", "network": "wifi", "infra": "monitor",
                    "web": "monitor", "design": "sliders", "devops": "gear",
                    "cloud": "spark", "programming": "chip", "ml": "chip",
                    "ai-agents": "robot", "qa": "tasks", "mobile": "phone",
                    "desktop": "monitor", "architecture": "blocks"}

    def _refresh_tasks(self) -> None:
        """The agents card and the timeline, from the task bar: what runs
        now first, then the specialists waiting for a mission."""
        running = self._task_bar.running()
        self._tile_tasks.set(status=f"{len(running)} running" if running else "Idle",
                             colour=C.ACC2 if running else C.TEXT_MED)
        tiles = iter(self._agent_tiles)
        for (label, secs), tile in zip(running, tiles):
            # "WEB SEARCH — météo Bordeaux": the tool names the tile.
            name = label.split(" — ")[0].strip().capitalize()
            tile.set(icon="robot", title=name, status=f"Active · {secs:.0f}s",
                     colour=C.GREEN, active=True)
        spaces = sorted(self._slow.get("spaces") or [], key=lambda s: -s[2])
        used = min(len(running), len(self._agent_tiles))
        for (sid, title, n), tile in zip(spaces, self._agent_tiles[used:]):
            tile.set(icon=self._SPACE_ICONS.get(sid, "robot"), title=title,
                     status=f"Standby · {n} skill{'s' if n != 1 else ''}",
                     colour=C.ACC2, active=False)
        shown = used + min(len(spaces), len(self._agent_tiles) - used)
        for tile in self._agent_tiles[shown:]:
            tile.set(icon="robot", title="—", status="", colour=C.TEXT_DIM, active=False)

        history = self._task_bar.history
        self._timeline.set_rows(list(reversed(history[-4:])))
        self._timeline_count.setText(f"Today · {len(history)}")
        self._mem_figures["tasks"].setText(str(len(history)))

    def _tick_tasks(self) -> None:
        """Four times a second: the meters of the agents at work; each
        second while a task runs, its clock on the cards."""
        if not self._row_mid.isVisible() or self.isMinimized():
            return
        self._tasks_n = (self._tasks_n + 1) % 4
        if self._tasks_n == 0 and self._task_bar.busy:
            self._refresh_tasks()
        for tile in self._agent_tiles:
            tile.advance(0.25)

    def _show_agents(self) -> None:
        """The specialists of skill_spaces/, in the panel under the core.
        Read afresh (a few small files): a click before the first dashboard
        refresh must not say there are none."""
        try:
            from core import spaces as _spaces
            spaces = [(s.id, s.title, len(s.skills)) for s in _spaces.all_spaces()]
        except Exception:
            spaces = self._slow.get("spaces") or []
        if not spaces:
            self._show_content("Agents", "No specialist found in skill_spaces/.")
            return
        lines = [f"{title}  —  {n} skill{'s' if n != 1 else ''}  ({sid})"
                 for sid, title, n in sorted(spaces, key=lambda s: s[1].lower())]
        self._show_content("Agents — specialists",
                           "Ask for a team (« monte une équipe pour… ») or one specialist "
                           "(« demande à l'agent réseau… »).\n\n" + "\n".join(lines))

    def _toggle_focus(self) -> None:
        """FOCUS MODE: the core and the conversation, the cards put away."""
        self._focus = self._focus_btn.isChecked()
        self._apply_responsive()

    def _apply_responsive(self) -> None:
        """What fits: the sidebar's names, the overview, the two lower rows
        of cards. On a small window the lower rows go first, the conversation
        and the core always stay."""
        if not hasattr(self, "_row_low"):
            return
        W, H = self.width(), self.height()
        compact = W < 1360 or self._editor_wide()
        if compact != self._side_compact:
            self._set_side_compact(compact)
        # The voice card goes before it is squashed: the microphone is also
        # on TALK TO JARVIS and in the command bar.
        self._voice_card.setVisible(not compact and H >= 870)
        self._core_card.setVisible(not self._focus and W >= 1240)
        self._row_mid.setVisible(not self._focus and H >= 700)
        self._row_low.setVisible(not self._focus and H >= 840)

    def _toggle_menu_from_tile(self) -> None:
        self._menu_btn.setChecked(not self._menu_btn.isChecked())
        self._toggle_menu(self._menu_btn.isChecked())

    def _ask_briefing(self) -> None:
        if self.on_briefing:
            self.on_briefing()
        else:
            self._log.append_log("SYS: Briefing unavailable — the assistant is not connected yet.")

    def _ask_compact(self) -> None:
        if self.on_compact:
            self._log.append_log("You: /compact")
            self.on_compact()
        else:
            self._log.append_log("SYS: /compact unavailable — the assistant is not connected yet.")

    def _build_right_panel(self) -> QWidget:
        """The conversation: what was said, what is attached, and one bar to
        write, attach a file or mute the microphone."""
        w = Card("Conversation", pad=16)
        w.setFixedWidth(_RIGHT_W)
        live = _caps(7, C.GREEN, spacing=1.2)
        live.setText("● LIVE")
        w.head.addWidget(live)
        w.head.addSpacing(8)
        new = w.add_link("＋  NOUVELLE", self._new_conversation)
        new.setToolTip("Enregistrer cette conversation dans le graphe mémoire "
                       "et en commencer une nouvelle")
        lay = w.body
        lay.setSpacing(10)
        # The block of the memory graph this conversation is, once it has one.
        self._conv_name = _text_label(8, C.PRI)
        self._conv_name.setWordWrap(True)
        self._conv_name.hide()
        lay.addWidget(self._conv_name)

        self._log = LogWidget()
        lay.addWidget(self._log, stretch=1)

        self._lecture_info = QLabel()
        self._lecture_info.setFont(_font(7))
        self._lecture_info.setWordWrap(True)
        self._lecture_info.hide()
        lay.addWidget(self._lecture_info)

        # The attached file, shown only while there is one (or while a file
        # is dragged over the window).
        self._drop_zone = FileDropZone()
        self._drop_zone.file_selected.connect(self._on_file_selected)
        self._drop_zone.cleared.connect(self._on_file_cleared)
        self._drop_zone.hide()
        lay.addWidget(self._drop_zone)

        lay.addWidget(self._build_command_bar())
        return w

    # ── Conversations ────────────────────────────────────────────────────────

    def _new_conversation(self) -> None:
        """＋ NOUVELLE: Jarvis saves the conversation going on as a block of
        the memory graph and starts an empty one (_show_conversation follows)."""
        if self.on_new_conversation:
            self.on_new_conversation()
        else:
            self._log.append_log("SYS: Nouvelle conversation impossible — "
                                 "l'assistant n'est pas encore connecté.")

    def _open_conversation(self, block_id: str) -> None:
        """A conversation clicked in the memory graph: Jarvis carries it on."""
        if block_id == self._current_conv:
            return
        if self.on_open_conversation:
            self.on_open_conversation(block_id)
        else:
            self._log.append_log("SYS: Impossible de reprendre cette conversation — "
                                 "l'assistant n'est pas encore connecté.")

    def _show_conversation(self, block, note: str) -> None:
        """Another conversation is going on: `block` (reopened from the graph,
        with its turns) or a new one (None). The log shows what was said in
        it, the card its name, the graph which block it is."""
        block = block or {}
        turns = block.get("log") or []
        if block and not turns and block.get("summary"):
            # Saved before the turns were kept: its summary is all there is.
            note = f"{note}\nSYS: Résumé — {block['summary']}"
        self._log.show_turns(turns, note)
        self._set_current_conversation(block.get("id", ""), block.get("title", ""))
        pending, self._turn_to_show = self._turn_to_show, None
        if pending and pending[0] == block.get("id"):
            self._log.focus_text(pending[1], pending[2])

    def _open_turn(self, block_id: str, text: str, query: str) -> None:
        """A sentence found by the memory search: its conversation is
        reopened (unless it is the one going on) and the Conversation card
        shows that sentence, the words searched lit (#19)."""
        from memory.memory_graph import fold
        words = fold(query).split()
        if block_id == self._current_conv:
            self._log.focus_text(text, words)
            return
        self._turn_to_show = (block_id, text, words)  # for _show_conversation
        self._open_conversation(block_id)

    def _on_conversation_saved(self, block_id: str, title: str, current: bool) -> None:
        self._log.append_log(f"SYS: « {title} » est enregistrée dans le graphe mémoire.")
        if current:                  # a new conversation got its block: it is this one
            self._set_current_conversation(block_id, title)
        self._refresh_slow()

    def _set_current_conversation(self, block_id: str, title: str) -> None:
        self._current_conv = block_id
        self._conv_name.setText(f"« {_short(title, 60)} »  ·  graphe mémoire")
        self._conv_name.setToolTip(title)
        self._conv_name.setVisible(bool(block_id))
        if self._graph_page is not None:
            self._graph_page.set_current(block_id)

    def _build_menu(self) -> QWidget:
        """The settings, behind the gear of the top bar: the everyday
        switches, then setting the app up. The assistant's own panels are in
        the navigation column and the machine's figures on the dashboard."""
        w = _HudOverlay(self.centralWidget())
        w.setObjectName("Menu")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setStyleSheet(f"QWidget#Menu {{ background: {C.DARK}; "
                        f"border-left: 1px solid {C.BORDER_B}; }}")
        w.hide()
        outer = QVBoxLayout(w)
        outer.setContentsMargins(1, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background: {C.DARK}; border: none; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; }}
            QScrollBar::handle:vertical {{ background: {C.BORDER_B}; border-radius: 3px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        """)
        body = QWidget()
        body.setObjectName("MenuBody")
        body.setStyleSheet(f"QWidget#MenuBody {{ background: {C.DARK}; }}")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(26, 24, 26, 22)
        lay.setSpacing(0)

        def section(title: str) -> None:
            if lay.count():
                lay.addSpacing(26)
            lay.addWidget(_section_label(title))
            lay.addSpacing(4)

        def row(text: str, slot, state: bool | None = None,
                primary: bool = False, closes: bool = True) -> QPushButton:
            # A row that opens a panel closes the menu; a switch leaves it
            # open so the new state can be read.
            b = QPushButton(text)
            b.setFixedHeight(36)
            b.setFont(_font(8, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(_row_style(state, primary))
            if closes:
                b.clicked.connect(self._close_menu)
            b.clicked.connect(slot)
            lay.addWidget(b)
            return b

        section("CONTROLS")
        # Neutral until the real state lands from the background warm-up.
        self._wake_btn = row("WAKE WORD", self._toggle_wake_word, state=False, closes=False)
        self._wake_sleep_btn = row("", self._tap_wake_manual, closes=False)
        self._wake_sleep_btn.hide()
        self._ptt_btn = row("", self._toggle_ptt, closes=False)
        self._brief_btn = row("", self._toggle_brief, closes=False)
        self._captions_btn = row("", self._cycle_captions, closes=False)
        self._update_captions_btn()
        row("FULLSCREEN  ·  F11", self._toggle_fullscreen)
        self._refresh_talk_btns()

        section("SETUP")
        self._autostart_btn = row("AUTO-START: OFF", self._toggle_autostart,
                                  state=False, closes=False)
        row("CREATE DESKTOP SHORTCUT", self._create_desktop_shortcut)
        row("PLUGIN SETTINGS", self._open_plugin_settings)

        lay.addStretch()
        lay.addSpacing(28)
        keys = QLabel("F4  MUTE   ·   F11  FULLSCREEN   ·   ESC  STOP")
        keys.setFont(_font(7, QFont.Weight.Bold))
        keys.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        lay.addWidget(keys)
        lay.addSpacing(6)
        credit = QLabel(f"{APP_VERSION.title()} — by FatihMakes")
        credit.setFont(_display(10, QFont.Weight.Medium))
        credit.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        lay.addWidget(credit)

        scroll.setWidget(body)
        outer.addWidget(scroll)
        return w

    def _warm_wake_state(self) -> None:
        """Work out the wake-word state off the UI thread, once.

        It used to be resolved when the drawer opened, and that made opening the
        drawer take two seconds the first time — measured at 2.10s, all of it
        `import openwakeword` dragging in onnxruntime behind it. The button
        count had nothing to do with it; the Qt thread was simply waiting on an
        import. Afterwards the same check costs about a millisecond, so it only
        ever needed to happen somewhere other than in front of the user.
        """
        def work():
            try:
                self._wake_state()
            except Exception:
                pass
            self._wake_btns_sig.emit()
        threading.Thread(target=work, daemon=True, name="wake-state-warm").start()

    def _toggle_menu(self, checked: bool):
        if checked:
            self._refresh_wake_btns()   # cheap now: the state was warmed at boot
            self._position_menu()
            self._menu.show()
            self._menu.raise_()
        else:
            self._menu.hide()

    def _close_menu(self):
        if hasattr(self, "_menu"):
            self._menu.hide()
        if hasattr(self, "_menu_btn"):
            self._menu_btn.setChecked(False)

    def _position_menu(self):
        """The menu slides over the conversation, between the two bars."""
        if hasattr(self, "_menu"):
            cw = self.centralWidget()
            self._menu.setGeometry(cw.width() - _MENU_W, _HEADER_H,
                                   _MENU_W, cw.height() - _HEADER_H - _FOOTER_H)

    # ── Direction Projet ─────────────────────────────────────────────────────

    def _set_page(self, page: QWidget | None, label: str, btn: QPushButton) -> None:
        """Put `page` in the middle (None: the dashboard), name it under the
        brand and check its line in the navigation column, only that one."""
        stack = self._mode_stack
        old = stack.currentWidget()
        new = stack.widget(0) if page is None else page
        animate = (old is not new and self.isVisible() and not self._reduce_motion
                   and stack.width() > 0)
        before = old.grab() if animate else None     # the leaving page, as it is now
        stack.setCurrentWidget(new)
        self._sub_lbl.setText(label)
        for b in (self._home_btn, self._dir_btn, self._graph_btn, self._lab_btn,
                  self._editor_btn, self._journal_btn):
            b.setChecked(b is btn)
        self._apply_page_width()
        if animate:
            self._transition(before, new)

    def _transition(self, before: QPixmap, new: QWidget) -> None:
        """Play the change of page over the stack (#10, _PageTransition)."""
        if self._page_anim is not None:
            try:
                self._page_anim.deleteLater()        # a click during the last one
            except RuntimeError:
                pass                                 # it had already finished
        # The conversation column may just have come or gone (the editor in
        # PLEIN CADRE): settle the sizes now, so the picture is the right one.
        self.centralWidget().layout().activate()
        stack = self._mode_stack
        new.setGeometry(stack.contentsRect())
        cards = None
        if new is stack.widget(0):                   # the Command Center: its cards in turn
            cards = [QRect(c.mapTo(new, QPoint(0, 0)), c.size())
                     for c in self._dash_cards if c.isVisible()]
        self._page_anim = _PageTransition(stack, before, new.grab(), cards)

    def _editor_wide(self) -> bool:
        """The editor is on screen in PLEIN CADRE: the conversation column
        gives it its room, and the navigation shows icons only."""
        page = self._editor_page
        return (page is not None and page.wide
                and self._mode_stack.currentWidget() is page)

    def _apply_page_width(self) -> None:
        if not hasattr(self, "_right_panel"):
            return
        self._right_panel.setVisible(not self._editor_wide())
        self._apply_responsive()

    def _go_home(self):
        self._set_page(None, "COMMAND CENTER", self._home_btn)

    def _open_my_data(self):
        """MES DONNÉES over the window (AMELIORATIONS #24). Built each time,
        so the counts it reads are today's."""
        if self._my_data_overlay is not None:
            self._my_data_overlay.deleteLater()
        cw = self.centralWidget()
        ov = MyDataOverlay(parent=cw)
        h = min(720, cw.height() - 32)
        ov.setGeometry((cw.width() - ov.width()) // 2, (cw.height() - h) // 2, ov.width(), h)
        ov.show()
        ov.raise_()
        ov.setFocus()                        # Échap closes it
        self._my_data_overlay = ov

    def _after_erase(self):
        """Everything was erased: re-read what the cards and the graph show.
        main.py starts a new, unsaved conversation and says so in the log."""
        self._refresh_slow()
        if self._graph_page is not None:
            self._graph_page.after_erase()
        if self._journal_page is not None:
            self._journal_page.after_erase()

    def _toggle_direction(self, checked: bool):
        if checked:
            self._open_direction()
        else:
            self._go_home()

    def _open_direction(self):
        self._close_menu()
        if self._direction_page is None:
            # Built on first use: by then the actions it drives are loaded.
            try:
                self._direction_page = DirectionPage(self.player)
            except Exception as e:                      # noqa: BLE001 — logged, HUD stays
                self._log.append_log(f"ERR: Direction Projet unavailable — {e}")
                self._dir_btn.setChecked(False)
                return
            self._direction_page.back.connect(self._go_home)
            self._mode_stack.addWidget(self._direction_page)
        self._direction_page.player = self.player
        self._set_page(self._direction_page, "DIRECTION PROJET", self._dir_btn)

    # ── Graphe mémoire ───────────────────────────────────────────────────────

    def _toggle_graph(self, checked: bool):
        if checked:
            self._open_graph()
        else:
            self._go_home()

    def _open_graph(self):
        self._close_menu()
        if self._graph_page is None:
            try:
                self._graph_page = MemoryGraphPage()
            except Exception as e:                      # noqa: BLE001 — logged, HUD stays
                self._log.append_log(f"ERR: Memory graph unavailable — {e}")
                self._graph_btn.setChecked(False)
                return
            self._graph_page.back.connect(self._go_home)
            self._graph_page.message.connect(self._log.append_log)
            self._graph_page.conversation_picked.connect(self._open_conversation)
            self._graph_page.turn_picked.connect(self._open_turn)
            self._graph_page.my_data.connect(self._open_my_data)
            self._graph_page.assistant_name = self._assistant_name
            self._graph_page.set_current(self._current_conv)
            self._mode_stack.addWidget(self._graph_page)
        self._set_page(self._graph_page, "GRAPHE MÉMOIRE", self._graph_btn)

    # ── Laboratoire ──────────────────────────────────────────────────────────

    def _toggle_lab(self, checked: bool):
        if checked:
            self._open_lab()
        else:
            self._go_home()

    def _open_lab(self, key: str = ""):
        """The LABORATOIRE page; on the lab `key` when given (Jarvis's
        `lab` tool, action open)."""
        self._close_menu()
        if self._lab_page is None:
            try:
                self._lab_page = LabPage()
            except Exception as e:                      # noqa: BLE001 — logged, HUD stays
                self._log.append_log(f"ERR: Laboratoire unavailable — {e}")
                self._lab_btn.setChecked(False)
                return
            self._lab_page.back.connect(self._go_home)
            self._lab_page.message.connect(self._log.append_log)
            self._mode_stack.addWidget(self._lab_page)
        self._set_page(self._lab_page, "LABORATOIRE", self._lab_btn)
        if key:
            self._lab_page.open_lab(key)

    # ── Journal ──────────────────────────────────────────────────────────────

    def _toggle_journal(self, checked: bool):
        if checked:
            self._open_journal()
        else:
            self._go_home()

    def _open_journal(self):
        """The JOURNAL page (ui_journal.py, loaded the first time, #50)."""
        self._close_menu()
        if self._journal_page is None:
            try:
                from ui_journal import JournalPage
                self._journal_page = JournalPage()
            except Exception as e:                      # noqa: BLE001 — logged, HUD stays
                self._log.append_log(f"ERR: Journal unavailable — {e}")
                self._journal_btn.setChecked(False)
                return
            self._journal_page.back.connect(self._go_home)
            self._journal_page.message.connect(self._log.append_log)
            self._mode_stack.addWidget(self._journal_page)
        self._set_page(self._journal_page, "JOURNAL", self._journal_btn)

    # ── Éditeur ──────────────────────────────────────────────────────────────

    def _toggle_editor(self, checked: bool):
        if checked:
            self._open_editor()
        else:
            self._go_home()

    def _open_editor(self, path: str = "", request: str = "", mode: str = ""):
        """The ÉDITEUR page (ui_editor.py, loaded the first time); on `path`
        when given, and with `request` handed to Claude in `mode` (ask, edit,
        task) — what the `editor` voice tool sends."""
        self._close_menu()
        if self._editor_page is None:
            try:
                from ui_editor import EditorPage
                self._editor_page = EditorPage()
            except Exception as e:                      # noqa: BLE001 — logged, HUD stays
                self._log.append_log(f"ERR: Éditeur unavailable — {e}")
                self._editor_btn.setChecked(False)
                return
            self._editor_page.back.connect(self._go_home)
            self._editor_page.message.connect(self._log.append_log)
            self._editor_page.wide_changed.connect(lambda _on: self._apply_page_width())
            self._mode_stack.addWidget(self._editor_page)
        self._set_page(self._editor_page, "ÉDITEUR", self._editor_btn)
        if path:
            self._editor_page.open_path(path)
        if request:
            self._editor_page.claude_request(request, mode)

    def _build_command_bar(self) -> QWidget:
        """One field to talk to the assistant: attach a file, write, mute the
        microphone, send."""
        bar = QWidget()
        bar.setObjectName("CmdBar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bar.setFixedHeight(46)
        bar.setStyleSheet(f"QWidget#CmdBar {{ background: {C.INPUT}; "
                          f"border: 1px solid {C.PRI_DIM}; border-radius: 8px; }}")
        row = QHBoxLayout(bar)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(2)

        def _flat(icon: QIcon, tip: str) -> QPushButton:
            b = QPushButton()
            b.setIcon(icon)
            b.setIconSize(QSize(18, 18))
            b.setFixedSize(36, 36)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            b.setStyleSheet(f"QPushButton {{ background: transparent; border: none; "
                            f"border-radius: 6px; }}"
                            f"QPushButton:hover {{ background: {C.PRI_GHO}; }}")
            return b

        attach = _flat(_line_icon("plus", C.TEXT_MED),
                       "Attach a file — or drop it anywhere on the window")
        attach.clicked.connect(self._drop_zone._browse)
        row.addWidget(attach)

        self._input = QLineEdit()
        self._input.setPlaceholderText("Write a message…")
        self._input.setFont(_font(10))
        self._input.setStyleSheet(f"""
            QLineEdit {{
                background: transparent; color: {C.WHITE};
                border: none; padding: 0 6px;
                selection-background-color: {C.PRI_GHO};
            }}
        """)
        self._input.returnPressed.connect(self._send)
        row.addWidget(self._input, stretch=1)

        self._mute_btn = _flat(QIcon(), "")
        self._mute_btn.clicked.connect(self._toggle_mute)
        self._style_mute_btn()
        row.addWidget(self._mute_btn)

        # The one filled button of the conversation.
        send = QPushButton()
        send.setIcon(_line_icon("send", C.BG))
        send.setIconSize(QSize(18, 18))
        send.setFixedSize(36, 36)
        send.setCursor(Qt.CursorShape.PointingHandCursor)
        send.setToolTip("Send — Enter")
        send.setStyleSheet(f"""
            QPushButton {{
                background: {C.PRI}; color: {C.BG};
                border: 1px solid {C.PRI}; border-radius: 6px;
            }}
            QPushButton:hover {{ background: {C.WHITE}; border: 1px solid {C.WHITE}; }}
        """)
        send.clicked.connect(self._send)
        row.addWidget(send)
        return bar

    def _build_content_panel(self) -> QWidget:
        """
        Collapsible panel below the HUD — shows search results, news, briefings.
        Hidden by default; appears when show_content() is called.
        """
        w = QWidget()
        w.setObjectName("ContentPanel")
        w.setStyleSheet(f"""
            QWidget#ContentPanel {{
                background: {C.PANEL};
                border-top: 1px solid {C.BORDER_B};
            }}
        """)
        w.hide()

        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 7, 12, 8)
        lay.setSpacing(5)

        # ── header row ───────────────────────────────────────────────────────
        hdr = QHBoxLayout(); hdr.setSpacing(6)

        self._content_title_lbl = QLabel("BRIEFING")
        self._content_title_lbl.setFont(_display(14))
        self._content_title_lbl.setStyleSheet(
            f"color: {C.WHITE}; background: transparent;"
        )
        hdr.addWidget(self._content_title_lbl)
        hdr.addStretch()

        self._content_ts_lbl = QLabel("")
        self._content_ts_lbl.setFont(_font(7))
        self._content_ts_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        hdr.addWidget(self._content_ts_lbl)

        dismiss = QPushButton("DISMISS  ✕")
        dismiss.setFont(_font(7))
        dismiss.setFixedHeight(18)
        dismiss.setCursor(Qt.CursorShape.PointingHandCursor)
        dismiss.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_DIM};
                border: 1px solid {C.BORDER}; border-radius: 2px; padding: 0 5px;
            }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        dismiss.clicked.connect(w.hide)
        hdr.addWidget(dismiss)
        lay.addLayout(hdr)

        # ── separator ─────────────────────────────────────────────────────────
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER};"); lay.addWidget(sep)

        # ── text display ──────────────────────────────────────────────────────
        self._content_display = QTextEdit()
        self._content_display.setReadOnly(True)
        self._content_display.setFont(_font(8))
        self._content_display.setMinimumHeight(60)
        self._content_display.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._content_display.setStyleSheet(f"""
            QTextEdit {{
                background: {C.DARK};
                color: {C.TEXT};
                border: 1px solid {C.BORDER};
                border-radius: 3px;
                padding: 6px 8px;
                selection-background-color: {C.PRI_GHO};
            }}
            QScrollBar:vertical {{
                background: {C.BG}; width: 6px; border: none;
            }}
            QScrollBar::handle:vertical {{
                background: {C.BORDER_B}; border-radius: 3px; min-height: 16px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0; border: none;
            }}
        """)
        lay.addWidget(self._content_display)

        return w

    def _show_content(self, title: str, text: str):
        """Slot — runs on Qt main thread. Updates and shows the content panel."""
        import time as _time
        self._content_title_lbl.setText(title.upper()[:48])
        self._content_ts_lbl.setText(_time.strftime("%H:%M:%S"))
        self._content_display.setPlainText(text)
        self._content_display.moveCursor(
            self._content_display.textCursor().MoveOperation.Start
        )
        first_show = not self._content_panel.isVisible()
        self._content_panel.show()
        if first_show:
            total = self._center_split.height()
            self._center_split.setSizes([max(total - 220, 120), 220])

    # ── document review ──────────────────────────────────────────────────────
    # Rendered as rich text into the content panel that already exists, rather
    # than into a panel of its own. A review is read, not clicked, so QTextEdit
    # gives scrolling, selection and copy for nothing, and the HUD gains no
    # widget it has to lay out. Severity decides colour and order here because
    # that is presentation; the plugin supplies no styling and knows no palette,
    # which is also what lets a re-theme repaint a review correctly.

    # Severity is marked by a symbol and a colour, not by a word. The findings
    # themselves are in the user's language, and "[SERIOUS]" sitting inside a
    # Turkish sentence is the kind of seam this project tries not to have —
    # while translating the tag would mean a table per language, which is worse.
    # A shape carries it in every language, and shape plus colour still reads
    # for someone who cannot separate red from amber. What the marks mean
    # arrives the way everything else does: JARVIS says it out loud.
    _REVIEW_MARKS = {"serious": ("RED", "▲"), "caution": ("ACC2", "●"), "note": ("PRI_DIM", "·")}

    @staticmethod
    def _esc(s) -> str:
        return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;").replace("\n", "<br>"))

    def _show_review(self, title: str, summary: str, findings, unclear):
        """Slot — Qt main thread. Lays a document review into the content panel."""
        e = self._esc
        parts = [f'<div style="color:{C.TEXT}; font-family:Inter;">']

        if summary:
            parts.append(
                f'<div style="color:{C.WHITE}; border-left:2px solid {C.PRI};'
                f' padding-left:8px; margin-bottom:10px;">{e(summary)}</div>')

        for f in (findings or []):
            key, mark = self._REVIEW_MARKS.get(f.get("severity"), ("PRI_DIM", "·"))
            colour = getattr(C, key)
            parts.append(f'<div style="margin-bottom:11px;">')
            parts.append(
                f'<span style="color:{colour}; font-weight:bold;">{mark}</span> '
                f'<span style="color:{C.WHITE}; font-weight:bold;">'
                f'{e(f.get("heading"))}</span>')
            if f.get("detail"):
                parts.append(f'<div style="margin-left:12px;">{e(f["detail"])}</div>')
            if f.get("quote"):
                # The document's own wording, visually separated from the
                # explanation so the two are never mistaken for each other.
                parts.append(
                    f'<div style="margin-left:12px; color:{C.TEXT_DIM};'
                    f' border-left:1px solid {C.BORDER}; padding-left:7px;">'
                    f'&ldquo;{e(f["quote"])}&rdquo;</div>')
            if f.get("suggestion"):
                parts.append(
                    f'<div style="margin-left:12px; color:{C.PRI};">'
                    f'&rarr; {e(f["suggestion"])}</div>')
            parts.append('</div>')

        if unclear:
            parts.append(
                f'<div style="margin-top:6px; border-top:1px solid {C.BORDER};'
                f' padding-top:7px; color:{C.TEXT_MED};">'
                'The document does not settle:</div>')
            for u in unclear:
                parts.append(
                    f'<div style="margin-left:12px; color:{C.TEXT_MED};">'
                    f'&middot; {e(u)}</div>')
        parts.append('</div>')

        import time as _time
        # Left as written, not upper-cased. The other content-panel titles are
        # the app's own English labels, but this one is the document's name in
        # the user's language, and str.upper() applies English casing rules to
        # it: Turkish "Sözleşmesi" comes back "SÖZLEŞMESI", having lost the
        # dotted capital İ. Python has no locale-aware upper to reach for, and
        # imposing one language's rules on all of them is the bug, not the fix.
        self._content_title_lbl.setText((title or "Document")[:48])
        self._content_ts_lbl.setText(_time.strftime("%H:%M:%S"))
        self._content_display.setHtml("".join(parts))
        self._content_display.moveCursor(
            self._content_display.textCursor().MoveOperation.Start)
        first_show = not self._content_panel.isVisible()
        self._content_panel.show()
        if first_show:
            total = self._center_split.height()
            self._center_split.setSizes([max(total - 260, 120), 260, 0])

    # ── quiz panel ───────────────────────────────────────────────────────────
    # An interactive twin of the content panel. The plugin only ever hands over
    # questions; everything about asking, marking and reporting happens here,
    # and the finished result is pushed back into the conversation the same way
    # a dropped file is — as a message JARVIS reads and responds to. That keeps
    # the tool call short (it returns the moment the board is up) and leaves the
    # talking to the assistant, in the user's own language.

    def _quiz_btn(self, text: str, primary: bool = False) -> QPushButton:
        b = QPushButton(text)
        b.setFont(_font(8))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setMinimumHeight(24)
        edge = C.BORDER_B if primary else C.BORDER
        col = C.PRI if primary else C.TEXT_MED
        b.setStyleSheet(f"""
            QPushButton {{
                background: {C.PANEL2}; color: {col};
                border: 1px solid {edge}; border-radius: 2px;
                padding: 3px 9px; text-align: left;
            }}
            QPushButton:hover {{ color: {C.WHITE}; border-color: {C.PRI_DIM}; }}
            QPushButton:disabled {{ color: {C.TEXT_DIM}; border-color: {C.BORDER}; }}
        """)
        return b

    def _build_quiz_panel(self) -> QWidget:
        w = QWidget()
        w.setObjectName("QuizPanel")
        w.setStyleSheet(f"""
            QWidget#QuizPanel {{
                background: {C.PANEL};
                border-top: 1px solid {C.BORDER_B};
            }}
        """)
        w.hide()

        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 7, 12, 8)
        lay.setSpacing(6)

        hdr = QHBoxLayout(); hdr.setSpacing(6)
        self._quiz_title_lbl = QLabel("QUIZ")
        self._quiz_title_lbl.setFont(_display(14))
        self._quiz_title_lbl.setStyleSheet(
            f"color: {C.WHITE}; background: transparent;")
        hdr.addWidget(self._quiz_title_lbl)
        hdr.addStretch()

        self._quiz_count_lbl = QLabel("")
        self._quiz_count_lbl.setFont(_font(7))
        self._quiz_count_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        hdr.addWidget(self._quiz_count_lbl)

        quit_btn = QPushButton("DISMISS  ✕")
        quit_btn.setFont(_font(7))
        quit_btn.setFixedHeight(18)
        quit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quit_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_DIM};
                border: 1px solid {C.BORDER}; border-radius: 2px; padding: 0 5px;
            }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        quit_btn.clicked.connect(self._hide_quiz)
        hdr.addWidget(quit_btn)
        lay.addLayout(hdr)

        rule = QFrame(); rule.setFixedHeight(1)
        rule.setStyleSheet(f"background: {C.BORDER};")
        lay.addWidget(rule)

        self._quiz_q_lbl = QLabel("")
        self._quiz_q_lbl.setWordWrap(True)
        self._quiz_q_lbl.setFont(_font(9))
        self._quiz_q_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
        lay.addWidget(self._quiz_q_lbl)

        self._quiz_answers = QWidget()
        self._quiz_answers.setStyleSheet("background: transparent;")
        self._quiz_answers_lay = QVBoxLayout(self._quiz_answers)
        self._quiz_answers_lay.setContentsMargins(0, 2, 0, 0)
        self._quiz_answers_lay.setSpacing(4)
        lay.addWidget(self._quiz_answers)

        self._quiz_note_lbl = QLabel("")
        self._quiz_note_lbl.setWordWrap(True)
        self._quiz_note_lbl.setFont(_font(8))
        self._quiz_note_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        self._quiz_note_lbl.hide()
        lay.addWidget(self._quiz_note_lbl)

        foot = QHBoxLayout()
        foot.addStretch()
        self._quiz_next_btn = self._quiz_btn("NEXT  →", primary=True)
        self._quiz_next_btn.setFixedWidth(110)
        self._quiz_next_btn.clicked.connect(self._quiz_next)
        self._quiz_next_btn.hide()
        foot.addWidget(self._quiz_next_btn)
        lay.addLayout(foot)

        self._quiz = None
        return w

    def _show_quiz(self, topic: str, questions, grader=None):
        """Slot — Qt main thread. Puts a fresh quiz on the board."""
        if not questions:
            return
        self._quiz = {
            "topic": topic or "",
            "questions": list(questions),
            "grader": grader,
            "i": 0,
            "results": [],
            "answered": False,
        }
        self._quiz_title_lbl.setText((topic or "quiz").upper()[:48])
        first_show = not self._quiz_panel.isVisible()
        self._quiz_panel.show()
        if first_show:
            total = self._center_split.height()
            self._center_split.setSizes([max(total - 250, 120), 0, 250])
        self._quiz_render()

    def _hide_quiz(self):
        self._quiz = None
        self._quiz_panel.hide()

    def _quiz_clear_answers(self):
        while self._quiz_answers_lay.count():
            item = self._quiz_answers_lay.takeAt(0)
            child = item.widget()
            if child is not None:
                child.setParent(None)
                child.deleteLater()

    def _quiz_render(self):
        q = self._quiz["questions"][self._quiz["i"]]
        n, total = self._quiz["i"] + 1, len(self._quiz["questions"])
        self._quiz_count_lbl.setText(f"{n} / {total}")
        self._quiz_q_lbl.setText(q.get("question", ""))
        self._quiz_note_lbl.hide()
        self._quiz_next_btn.hide()
        self._quiz["answered"] = False
        self._quiz_clear_answers()

        opts = q.get("options") or []
        if opts:
            for text in opts:
                b = self._quiz_btn("   " + text)
                b.clicked.connect(lambda _=False, t=text: self._quiz_submit(t))
                self._quiz_answers_lay.addWidget(b)
        else:
            row = QWidget(); row.setStyleSheet("background: transparent;")
            h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6)
            field = QLineEdit()
            field.setFont(_font(9))
            field.setPlaceholderText("your answer")
            field.setStyleSheet(f"""
                QLineEdit {{
                    background: {C.PANEL2}; color: {C.WHITE};
                    border: 1px solid {C.BORDER}; border-radius: 2px; padding: 4px 7px;
                }}
                QLineEdit:focus {{ border-color: {C.PRI_DIM}; }}
            """)
            send = self._quiz_btn("ANSWER", primary=True)
            send.setFixedWidth(90)
            field.returnPressed.connect(lambda: self._quiz_submit(field.text()))
            send.clicked.connect(lambda: self._quiz_submit(field.text()))
            h.addWidget(field, stretch=1)
            h.addWidget(send)
            self._quiz_answers_lay.addWidget(row)
            field.setFocus()

    def _quiz_submit(self, given: str):
        if self._quiz is None or self._quiz["answered"]:
            return
        self._quiz["answered"] = True
        q = self._quiz["questions"][self._quiz["i"]]
        grader = self._quiz.get("grader")
        verdict = None
        if callable(grader):
            try:
                verdict = grader(q, given)
            except Exception:
                verdict = None
        self._quiz["results"].append({
            "question": q.get("question", ""),
            "type": q.get("type", ""),
            "given": str(given or "").strip(),
            "answer": q.get("answer", ""),
            "correct": verdict,
        })

        for i in range(self._quiz_answers_lay.count()):
            wdg = self._quiz_answers_lay.itemAt(i).widget()
            if wdg is not None:
                wdg.setEnabled(False)

        if verdict is True:
            mark, colour = "✓  correct", C.GREEN
        elif verdict is False:
            mark, colour = "✕  " + str(q.get("answer", "")), C.RED
        else:
            # Open answers and near-miss gap-fills are JARVIS's to judge. Saying
            # so is honest; marking it wrong here would be a guess.
            mark, colour = "…  noted — I'll go over this one with you", C.ACC2
        note = q.get("note") or ""
        self._quiz_note_lbl.setText(mark + (("\n" + note) if note else ""))
        self._quiz_note_lbl.setStyleSheet(f"color: {colour}; background: transparent;")
        self._quiz_note_lbl.show()

        last = self._quiz["i"] >= len(self._quiz["questions"]) - 1
        self._quiz_next_btn.setText("FINISH  →" if last else "NEXT  →")
        self._quiz_next_btn.show()
        self._quiz_next_btn.setFocus()

    def _quiz_next(self):
        if self._quiz is None:
            return
        if self._quiz["i"] >= len(self._quiz["questions"]) - 1:
            self._quiz_finish()
        else:
            self._quiz["i"] += 1
            self._quiz_render()

    def _quiz_finish(self):
        if self._quiz is None:
            return
        topic = self._quiz["topic"]
        results = self._quiz["results"]
        right = sum(1 for r in results if r["correct"] is True)
        unsure = sum(1 for r in results if r["correct"] is None)
        total = len(results)
        self._quiz_panel.hide()
        self._quiz = None

        self._log.append_log(f"QUIZ: {topic or 'quiz'} — {right}/{total} correct")

        # Hand it back to JARVIS as a message, not as a tool return: the tool
        # call ended minutes ago. This is the same channel a dropped file uses.
        lines = [f"[QUIZ_DONE] topic={topic or 'general'} | "
                 f"auto-marked {right}/{total} correct"
                 + (f", {unsure} still need your marking" if unsure else "")]
        for i, r in enumerate(results, 1):
            state = ("correct" if r["correct"] is True
                     else "wrong" if r["correct"] is False else "NEEDS MARKING")
            lines.append(
                f"{i}. [{r['type']}] {r['question']} | they answered: "
                f"{r['given'] or '(blank)'} | expected: {r['answer']} | {state}")
        lines.append(
            "Mark every question flagged NEEDS MARKING yourself — accept an answer "
            "that means the same thing. Then tell them how they did in their own "
            "language: the score, what they got wrong and why, in a couple of "
            "sentences. Offer another round only if it fits. "
            "Remember something only if it would still matter next week — that they "
            "are working through a subject, or keep missing the same thing. A score "
            "from one session is not worth a memory, and a memory per quiz would "
            "bury the things that are.")
        msg = "\n".join(lines)
        if self.on_text_command:
            threading.Thread(target=self.on_text_command, args=(msg,), daemon=True).start()

    def _sync_stop_btn(self) -> None:
        """STOP shows only while there is something to stop."""
        live = bool(self.hud.speaking or self.hud.busy)
        if live != self._interrupt_btn.isVisible():
            self._interrupt_btn.setVisible(live)

    # ── Files: attach with +, or drop anywhere on the window ─────────────────

    @staticmethod
    def _dropped_file(e) -> str:
        urls = e.mimeData().urls() if e.mimeData().hasUrls() else []
        path = urls[0].toLocalFile() if urls else ""
        return path if path and Path(path).is_file() else ""

    def dragEnterEvent(self, e: QDragEnterEvent):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._drop_zone._drag_over = True
            self._drop_zone.show()
            self._drop_zone._canvas.update()

    def dragLeaveEvent(self, e):
        # Also sent when the drag passes over the message field, which takes
        # text drops itself: only a drag that left the window hides the card.
        if self.rect().contains(self.mapFromGlobal(QCursor.pos())):
            return
        self._drop_zone._drag_over = False
        self._drop_zone.setVisible(bool(self._drop_zone.current_file()))
        self._drop_zone._canvas.update()

    def dropEvent(self, e: QDropEvent):
        self._drop_zone._drag_over = False
        path = self._dropped_file(e)
        if path:
            self._drop_zone._set_file(path)
        self._drop_zone.setVisible(bool(self._drop_zone.current_file()))
        self._drop_zone._canvas.update()

    def _on_file_cleared(self):
        self._current_file = None
        self._drop_zone.hide()

    def _on_file_selected(self, path: str):
        self._current_file = path
        self._drop_zone.show()
        p    = Path(path)
        size = _fmt_size(p.stat().st_size)
        self._log.append_log(f"FILE: {p.name} ({size}) loaded")
        if self.on_text_command:
            msg = (
                f"[FILE_UPLOADED] path={path} | name={p.name} | "
                f"type={p.suffix.lstrip('.')} | size={size} | "
                f"Briefly tell the user you can see the file '{p.name}' "
                f"({size}) has been uploaded and ask what they'd like to do with it."
            )
            threading.Thread(target=self.on_text_command, args=(msg,), daemon=True).start()

    def notify_phone_connected(self) -> None:
        if self._remote_overlay and self._remote_overlay.isVisible():
            self._remote_overlay.mark_connected()

    def _open_remote(self):
        if not self.on_remote_clicked:
            self._log.append_log("SYS: Dashboard not running — remote unavailable.")
            return
        result = self.on_remote_clicked()
        if not result:
            self._log.append_log("SYS: Could not generate remote key.")
            return
        url    = result[0]
        key    = result[1]
        auto   = result[2] if len(result) >= 3 else ""
        manual = result[3] if len(result) >= 4 else url
        if self._remote_overlay:
            self._remote_overlay._do_close()
        cw  = self.centralWidget()
        ow, oh = RemoteKeyOverlay._OW, RemoteKeyOverlay._OH
        ov  = RemoteKeyOverlay(url, key, auto_login_url=auto, manual_url=manual,
                               expiry_secs=600, parent=cw)
        ov.set_new_key_callback(self.on_remote_clicked)
        ov.set_forget_callback(self.on_forget_devices)
        ov.setGeometry(
            (cw.width()  - ow) // 2,
            (cw.height() - oh) // 2,
            ow, oh,
        )
        ov.closed.connect(lambda: setattr(self, '_remote_overlay', None))
        ov.show()
        self._remote_overlay = ov
        self._log.append_log(f"SYS: Remote key generated — manual: {manual or url}")

    # ── Auto-start ──────────────────────────────────────────────────────────────

    def _check_autostart(self) -> bool:
        """Returns True if auto-start is currently registered on this OS."""
        try:
            if _OS == "Windows":
                import winreg
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ)
                try:
                    winreg.QueryValueEx(key, "JARVIS_AI")
                    return True
                except FileNotFoundError:
                    return False
                finally:
                    winreg.CloseKey(key)
            elif _OS == "Darwin":
                return (Path.home() / "Library" / "LaunchAgents"
                        / "com.jarvis.assistant.plist").exists()
            else:
                return (Path.home() / ".config" / "autostart" / "jarvis.desktop").exists()
        except Exception:
            return False

    def _toggle_autostart(self):
        currently_on = self._check_autostart()
        try:
            script = str(Path(__file__).resolve().parent / "main.py")
            if _OS == "Windows":
                import winreg
                reg = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_ALL_ACCESS)
                if currently_on:
                    winreg.DeleteValue(reg, "JARVIS_AI")
                else:
                    pythonw = Path(sys.executable).parent / "pythonw.exe"
                    exe = str(pythonw if pythonw.exists() else sys.executable)
                    winreg.SetValueEx(reg, "JARVIS_AI", 0, winreg.REG_SZ,
                                      f'"{exe}" "{script}"')
                winreg.CloseKey(reg)
            elif _OS == "Darwin":
                plist_dir = Path.home() / "Library" / "LaunchAgents"
                plist_dir.mkdir(parents=True, exist_ok=True)
                plist = plist_dir / "com.jarvis.assistant.plist"
                if currently_on:
                    plist.unlink(missing_ok=True)
                else:
                    plist.write_text(
                        '<?xml version="1.0" encoding="UTF-8"?>\n'
                        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
                        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                        '<plist version="1.0"><dict>\n'
                        '  <key>Label</key><string>com.jarvis.assistant</string>\n'
                        '  <key>ProgramArguments</key><array>\n'
                        f'    <string>{sys.executable}</string>\n'
                        f'    <string>{script}</string>\n'
                        '  </array>\n'
                        '  <key>RunAtLoad</key><true/>\n'
                        '</dict></plist>\n'
                    )
            else:
                desk_dir = Path.home() / ".config" / "autostart"
                desk_dir.mkdir(parents=True, exist_ok=True)
                desk = desk_dir / "jarvis.desktop"
                if currently_on:
                    desk.unlink(missing_ok=True)
                else:
                    # Same Exec quoting as the desktop shortcut: unquoted, a
                    # path with a space never started at login.
                    desk.write_text(self._desktop_entry(
                        self._assistant_name, sys.executable, [script],
                        workdir=str(Path(script).parent),
                        extra="X-GNOME-Autostart-enabled=true\n"), encoding="utf-8")
            enabled = not currently_on
            self._update_autostart_btn(enabled)
            self._log.append_log(
                f"SYS: Auto-start {'enabled' if enabled else 'disabled'}.")
        except Exception as e:
            self._log.append_log(f"ERR: Auto-start failed — {e}")

    def _update_autostart_btn(self, enabled: bool):
        if not hasattr(self, '_autostart_btn'):
            return
        self._autostart_btn.setText("AUTO-START: ON" if enabled else "AUTO-START: OFF")
        self._autostart_btn.setStyleSheet(_row_style(bool(enabled)))

    def _toggle_brief(self):
        from memory.config_manager import get_brief_enabled, save_brief_enabled
        new_val = not get_brief_enabled()
        save_brief_enabled(new_val)
        self._update_brief_btn(new_val)

    # ── Wake word settings ───────────────────────────────────────────────────

    def _wake_state(self) -> dict:
        """Combined state for the two wake-word buttons. Readiness is a cheap,
        deterministic on-disk check now (see core.wake_word.is_ready), so there
        is nothing to cache — the button never flickers to a stale value."""
        if self.wake_get_state:
            try:
                s = self.wake_get_state()
                return {"ready": bool(s.get("ready")),
                        "enabled": bool(s.get("enabled")),
                        "awake": bool(s.get("awake"))}
            except Exception:
                pass
        # Before JarvisLive has wired its callback (drawer built at startup).
        ready, enabled = False, False
        try:
            from core.wake_word import is_ready
            from memory.config_manager import get_wake_word_enabled
            ready, enabled = is_ready(), get_wake_word_enabled()
        except Exception:
            pass
        return {"ready": ready, "enabled": enabled, "awake": True}

    def _refresh_wake_btns(self):
        if not hasattr(self, '_wake_btn'):
            return
        st = self._wake_state()
        self._wake_cache = st              # the dashboard's wake-word tile reads it
        self._live_key = None
        _on, _off = _row_style(True), _row_style(False)
        self._wake_btn.setEnabled(True)
        if not st["ready"]:
            self._wake_btn.setText("WAKE WORD: DOWNLOAD")
            self._wake_btn.setStyleSheet(_off)
            self._wake_sleep_btn.hide()
        elif st["enabled"]:
            self._wake_btn.setText("WAKE WORD: ON")
            self._wake_btn.setStyleSheet(_on)
            self._wake_sleep_btn.show()
            self._wake_sleep_btn.setText("SLEEP NOW" if st["awake"] else "WAKE NOW")
            self._wake_sleep_btn.setStyleSheet(_row_style())
        else:
            self._wake_btn.setText("WAKE WORD: OFF")
            self._wake_btn.setStyleSheet(_off)
            self._wake_sleep_btn.hide()

    def _refresh_talk_btns(self):
        """Repaint the push-to-talk row from the saved setting."""
        if not hasattr(self, "_ptt_btn"):
            return
        from core.hotkey import chord_label
        from memory.config_manager import get_push_to_talk_enabled
        _on, _off = _row_style(True), _row_style(False)

        ptt = get_push_to_talk_enabled()
        self._ptt_btn.setText(f"PUSH-TO-TALK: {chord_label()}" if ptt
                              else "PUSH-TO-TALK: OFF")
        self._ptt_btn.setStyleSheet(_on if ptt else _off)
        self._ptt_btn.setToolTip(
            "Microphone stays closed until you hold the key — nothing is sent "
            "while you are not holding it." if ptt
            else "Hold a key to talk instead of streaming the mic continuously.")


    def _toggle_ptt(self):
        from memory.config_manager import (get_push_to_talk_enabled,
                                           save_push_to_talk_enabled)
        want = not get_push_to_talk_enabled()
        save_push_to_talk_enabled(want)
        scope = None
        if self.on_push_to_talk:
            try:
                scope = self.on_push_to_talk(want)
            except Exception as e:
                self._log.append_log(f"ERR: Push-to-talk failed — {e}")
                save_push_to_talk_enabled(False)
                want = False
        self._apply_ptt_shortcut(want and scope != "global")
        self._refresh_talk_btns()

    def _apply_ptt_shortcut(self, needed: bool):
        """Bind the chord inside the window when no global hook is available.

        On macOS and Linux there is no dependency-free way to read global key
        state, so the chord is at least live whenever this window has focus.
        Qt gives no key-release for a QShortcut, so a press latches the mic open
        and a short timer closes it; held down, auto-repeat keeps pushing that
        timer out, which behaves like holding a key.
        """
        from PyQt6.QtGui import QKeySequence, QShortcut
        from core.hotkey import qt_sequence

        if not needed:
            sc = getattr(self, "_ptt_sc", None)
            if sc is not None:
                sc.setEnabled(False)
                self._ptt_sc = None
            self._ptt_hold(False)
            return
        if getattr(self, "_ptt_sc", None) is not None:
            return

        self._ptt_release = QTimer(self)
        self._ptt_release.setSingleShot(True)
        self._ptt_release.setInterval(420)
        self._ptt_release.timeout.connect(lambda: self._ptt_hold(False))

        def _press():
            self._ptt_hold(True)
            self._ptt_release.start()

        self._ptt_sc = QShortcut(QKeySequence(qt_sequence()), self)
        self._ptt_sc.setAutoRepeat(True)
        self._ptt_sc.activated.connect(_press)

    def _ptt_hold(self, held: bool):
        """Report a windowed press/release to whoever owns the microphone."""
        cb = getattr(self, "ptt_hold", None)
        if cb:
            try:
                cb(bool(held))
            except Exception:
                pass

    def _toggle_wake_word(self):
        st = self._wake_state()
        if not st["ready"]:
            # First time: download openwakeword + model in a worker thread.
            self._wake_btn.setText("DOWNLOADING… (one-time)")
            self._wake_btn.setEnabled(False)
            def _work():
                try:
                    from core.wake_word import install_and_download
                    ok, msg = install_and_download(
                        logger=lambda m: self._log_sig.emit(f"SYS: {m}"))
                except Exception as e:
                    ok, msg = False, str(e)
                if ok and self.on_wake_toggle:
                    try:
                        self.on_wake_toggle(True)   # auto-enable after a successful download
                    except Exception:
                        pass
                self._wake_dl_sig.emit(ok, msg)
            threading.Thread(target=_work, daemon=True).start()
            return
        # Already downloaded → just flip enabled/disabled through JarvisLive.
        if self.on_wake_toggle:
            try:
                self.on_wake_toggle(not st["enabled"])
            except Exception:
                pass
        self._refresh_wake_btns()

    def _on_wake_install_done(self, ok: bool, msg: str):
        self._log_sig.emit(f"SYS: {'Wake word ready.' if ok else 'Wake word setup failed: ' + msg}")
        self._refresh_wake_btns()

    def _tap_wake_manual(self):
        if self.on_wake_manual:
            try:
                self.on_wake_manual()
            except Exception:
                pass
        self._refresh_wake_btns()

    def _update_brief_btn(self, enabled: bool):
        if not hasattr(self, '_brief_btn'):
            return
        self._brief_btn.setText("MORNING BRIEF: ON" if enabled else "MORNING BRIEF: OFF")
        self._brief_btn.setStyleSheet(_row_style(bool(enabled)))

    # ── Live subtitles ───────────────────────────────────────────────────────

    _CAPTION_LABELS = {"normal": "NORMAL", "large": "GRAND", "off": "OFF"}

    def _cycle_captions(self) -> None:
        """SOUS-TITRES: NORMAL → GRAND (a demo, a noisy room) → OFF."""
        from memory.config_manager import CAPTION_MODES, get_captions, save_captions
        modes = list(CAPTION_MODES)
        mode = modes[(modes.index(get_captions()) + 1) % len(modes)]
        save_captions(mode)
        self._captions.set_mode(mode)
        self._update_captions_btn()

    def _update_captions_btn(self) -> None:
        from memory.config_manager import get_captions
        mode = get_captions()
        self._captions_btn.setText(f"SOUS-TITRES: {self._CAPTION_LABELS[mode]}")
        self._captions_btn.setStyleSheet(_row_style(mode != "off"))
        self._captions_btn.setToolTip(
            "Ce que vous dites et ce que l'assistant répond s'affiche mot à mot "
            "sous le cœur. GRAND pour une démo ou une salle bruyante.")

    # ── Customization ────────────────────────────────────────────────────────────

    def _open_customize(self):
        cfg = _read_full_config()
        if self._customize_overlay:
            self._customize_overlay.hide()
        cw = self.centralWidget()
        from core import persona
        from memory.config_manager import get_reduce_motion
        ov = CustomizeOverlay(
            cfg.get("assistant_name", "JARVIS") or "JARVIS",
            cfg.get("user_name", ""),
            cfg.get("ui_color", "") or DEFAULT_UI_COLOR,
            cfg.get("voice_name", ""),
            persona_key=persona.active(),
            reduce_motion=get_reduce_motion(),
            parent=cw,
        )
        ow, oh = CustomizeOverlay._OW, CustomizeOverlay._OH
        oh = min(oh, cw.height() - 16)
        ov.setGeometry(
            (cw.width()  - ow) // 2,
            (cw.height() - oh) // 2,
            ow, oh,
        )
        ov.on_preview = self._preview_ui_color
        ov.saved.connect(self._apply_name_update)
        ov.show()
        self._customize_overlay = ov

    def _preview_ui_color(self, hex_color: str):
        """Live preview — paints the whole interface the new colour (does NOT write to config)."""
        old = current_palette()
        if apply_ui_accent(hex_color):
            retheme_all_widgets(old, current_palette())
            self._recolour_accent()

    def _recolour_accent(self) -> None:
        """The icons and the clock's glow drawn in the accent, after the
        colour picker moved it; stylesheets follow retheme_all_widgets and
        painted widgets read C on their next frame."""
        for widget, icon, size in self._accent_icons:
            if isinstance(widget, QLabel):
                widget.setPixmap(_icon_pixmap(icon, C.PRI, size))
            else:
                widget.setIcon(_line_icon(icon, C.PRI, size))
        glow = self._clock_lbl.graphicsEffect()
        if glow is not None:
            glow.setColor(qcol(C.PRI, 170))
        if self._graph_page is not None:
            self._graph_page.repaint_blocks()      # its blocks are cached pictures
        self._live_key = None

    def _apply_name_update(self, name: str, user_name: str, ui_color: str = "",
                           voice: str = "", persona_key: str = "",
                           reduce_motion: bool | None = None):
        """Update all name/theme-dependent UI elements and persist to config."""
        if reduce_motion is not None:
            from memory.config_manager import save_reduce_motion
            save_reduce_motion(reduce_motion)
            self._reduce_motion = bool(reduce_motion)
            self.hud.reduce_motion = self._reduce_motion
        if persona_key:
            self._pick_persona(persona_key)     # no-op when unchanged
        self._assistant_name = name.strip() or "JARVIS"
        display = self._assistant_name.upper()
        self.setWindowTitle(f"{display} — {APP_VERSION}")
        self._title_lbl.setText(display)
        self._talk_btn.title = f"TALK TO {display}"
        self._talk_btn.update()
        self._set_user_label(user_name)
        self._log._ai_name_lc = self._assistant_name.lower()
        self.hud._assistant_name = display
        self._captions.assistant_name = display
        if self._graph_page is not None:
            self._graph_page.assistant_name = self._assistant_name

        color_changed = False
        if ui_color:
            old = current_palette()
            if apply_ui_accent(ui_color):
                # Live-paint the whole interface (panels, buttons, borders, HUD)
                retheme_all_widgets(old, current_palette())
                self._recolour_accent()
                color_changed = old["PRI"] != C.PRI

        # Voice change → persist and, if it actually changed, rebuild the Live
        # session so the new voice takes effect (it's fixed at connect time).
        voice_changed = False
        if voice:
            from memory.config_manager import get_voice, save_voice
            if voice != get_voice():
                save_voice(voice)
                voice_changed = True

        try:
            data = _read_full_config()
            data["assistant_name"] = self._assistant_name
            data["user_name"] = user_name.strip()
            if ui_color:
                data["ui_color"] = ui_color.strip().lower()
            API_FILE.write_text(json.dumps(data, indent=4), encoding="utf-8")
            self._log.append_log(f"SYS: Identity updated — {display}")
            if color_changed:
                self._log.append_log(f"SYS: UI colour applied — {ui_color}")
            if voice_changed:
                self._log.append_log(f"SYS: Voice set — {voice}")
        except Exception as e:
            self._log.append_log(f"ERR: Config save failed — {e}")

        if voice_changed and self.on_voice_change:
            self.on_voice_change()

    def _centre_overlay(self, ov) -> None:
        """Place a floating overlay in the middle of the HUD and show it."""
        cw = self.centralWidget()
        ov.adjustSize()
        ov.setGeometry(
            max(0, (cw.width()  - ov.width())  // 2),
            max(0, (cw.height() - ov.height()) // 2),
            ov.width(), ov.height(),
        )
        ov.show()
        ov.raise_()

    # ── Audio devices ────────────────────────────────────────────────────────

    def _open_audio_devices(self):
        ov = AudioDeviceOverlay(parent=self.centralWidget())
        ov.picked.connect(self._on_audio_devices_applied)
        self._centre_overlay(ov)
        self._audio_overlay = ov            # keep a reference so it isn't GC'd

    def _on_audio_devices_applied(self):
        self._log.append_log("SYS: Audio devices updated.")
        if self.on_audio_device_change:
            self.on_audio_device_change()

    # ── Claude ───────────────────────────────────────────────────────────────

    def _open_claude_panel(self):
        ov = ClaudeOverlay(parent=self.centralWidget())
        ov.engine_changed.connect(self._on_engine_changed)
        self._centre_overlay(ov)
        self._claude_overlay = ov

    def _on_engine_changed(self, engine: str):
        name = "Claude" if engine == "claude" else "Gemini only"
        self._log.append_log(f"SYS: AI engine — {name}.")
        # The engine is baked into the live session's prompt and tools.
        if self.on_engine_change:
            self.on_engine_change()

    # ── Irreversible-action confirmation ─────────────────────────────────────

    def _show_confirm_banner(self, title: str, detail: str):
        self._hide_confirm_banner()
        ov = ConfirmBanner(title, detail, parent=self.centralWidget())
        ov.answered.connect(self._on_confirm_answered)
        self._centre_overlay(ov)
        self._confirm_overlay = ov

    def _hide_confirm_banner(self):
        ov = getattr(self, "_confirm_overlay", None)
        if ov is not None:
            ov.hide()
            ov.deleteLater()
            self._confirm_overlay = None

    def _on_confirm_answered(self, accepted: bool):
        # Tear the banner down first: core.confirm.resolve() may be about to
        # shut the machine down, and a live widget mid-callback is not where you
        # want to be when that happens.
        self._hide_confirm_banner()
        try:
            from core.confirm import resolve
            resolve(bool(accepted))
        except Exception as e:
            self._log.append_log(f"ERR: Confirmation failed — {e}")

    # ── /compact ─────────────────────────────────────────────────────────────

    def _show_compact_banner(self, since: int):
        ov = self._compact_overlay
        if ov is not None:              # still up: only the count moves
            ov.set_count(since)
            ov.raise_()
            return
        from core import usage
        ov = CompactBanner(since, usage.compact_every() or usage.COMPACT_EVERY,
                           parent=self.centralWidget())
        ov.answered.connect(self._on_compact_answered)
        self._centre_overlay(ov)
        self._compact_overlay = ov

    def _on_compact_answered(self, compact: bool):
        ov = self._compact_overlay
        self._compact_overlay = None
        if ov is not None:
            ov.hide()
            ov.deleteLater()
        if compact and self.on_compact:
            self.on_compact()
        elif not compact:
            self._log.append_log("SYS: /compact postponed — type /compact anytime.")

    def _open_plugin_manager(self):
        plugins = self.get_plugins() if self.get_plugins else []
        cw = self.centralWidget()
        ov = PluginManagerOverlay(plugins, parent=cw)
        ov.adjustSize()
        ov.setGeometry(
            (cw.width()  - ov.width())  // 2,
            (cw.height() - ov.height()) // 2,
            ov.width(), ov.height(),
        )
        ov.show()
        ov.raise_()
        self._plugin_manager_overlay = ov   # keep a reference so it isn't GC'd

    def _open_plugin_settings(self):
        sections = self.get_plugin_settings() if self.get_plugin_settings else []
        cw = self.centralWidget()
        ov = PluginSettingsOverlay(sections, parent=cw)
        ow = PluginSettingsOverlay._OW
        oh = min(560, cw.height() - 16)
        ov.setGeometry(
            (cw.width()  - ow) // 2,
            (cw.height() - oh) // 2,
            ow, oh,
        )
        ov.show()
        ov.raise_()
        self._plugin_settings_overlay = ov   # keep a reference so it isn't GC'd

    # ── Clipboard intelligence ───────────────────────────────────────────────────

    def _on_clipboard_changed(self):
        try:
            text = QApplication.clipboard().text().strip()
            if len(text) >= 10:
                self._clipboard_sig.emit(text)
        except Exception:
            pass

    def _show_clipboard_panel(self, text: str):
        self._clipboard_panel.show_clipboard(text)
        self._position_clipboard_panel()

    def _position_clipboard_panel(self):
        cw = self.centralWidget()
        pw = ClipboardPanel._W
        ph = self._clipboard_panel.sizeHint().height() or ClipboardPanel._H
        x = (cw.width() - pw) // 2
        y = cw.height() - _FOOTER_H - ph - 6
        self._clipboard_panel.setGeometry(x, y, pw, ph)
        self._clipboard_panel.raise_()

    def _on_clipboard_action(self, cmd: str):
        if self.on_text_command:
            threading.Thread(target=self.on_text_command, args=(cmd,), daemon=True).start()

    # ────────────────────────────────────────────────────────────────────────────

    def _do_interrupt(self):
        if self.on_interrupt:
            self.on_interrupt()

    def _toggle_mute(self):
        # A deliberate press settles the question: whatever the video did, or is
        # about to do, the user has now said what they want.
        self._video_auto_muted = False
        self._set_muted(not self._muted)

    def _set_muted(self, muted: bool, note: str = ""):
        muted = bool(muted)
        if muted == self._muted:
            return
        self._muted = muted
        self.hud.muted = muted
        self._style_mute_btn()
        if muted:
            self._apply_state("MUTED")
            self._log.append_log("SYS: Microphone muted." + (f" {note}" if note else ""))
        else:
            self._apply_state("LISTENING")
            self._log.append_log("SYS: Microphone active." + (f" {note}" if note else ""))

    def _style_mute_btn(self):
        """The microphone in the message bar: a gold mic while it listens, a
        struck-through garnet one on a garnet wash while it is off."""
        muted = self._muted
        self._mute_btn.setIcon(_line_icon("mic_off" if muted else "mic",
                                          C.MUTED_C if muted else C.PRI))
        self._mute_btn.setToolTip("Microphone off — click or F4 to turn it on" if muted
                                  else "Microphone on — click or F4 to mute")
        self._mute_btn.setStyleSheet(f"""
            QPushButton {{ background: {C.BAD_BG if muted else 'transparent'};
                border: none; border-radius: 6px; }}
            QPushButton:hover {{ background: {C.BAD_BG_H if muted else C.PRI_GHO}; }}
        """)
        # The voice card and the TALK button follow on the next _sync_live.
        self._live_key = None

    # ── « Écoute le cours » ──────────────────────────────────────────────────
    # The Live microphone is muted while a lecture is heard: the Live model
    # would otherwise hear the whole lecture, answer it and bill every minute
    # of it. The chat stays open. The previous mute state comes back after.

    def _style_lecture_btn(self, on: bool):
        """A line of the navigation column; while a lecture is heard it turns
        red, framed, and shows the time (see _tick_lecture)."""
        compact = self._side_compact
        if on:
            self._lecture_btn.setToolTip("Arrêter l'écoute et faire la synthèse PDF")
            self._lecture_btn.setIcon(_line_icon("headset", C.RED))
            self._lecture_btn.setStyleSheet(
                _side_style(C.RED, compact).replace(
                    "border: 1px solid transparent", f"border: 1px solid {C.RED}"))
            if compact:
                self._lecture_btn.setText("")
            return
        self._lecture_btn.setText("" if compact else "Écoute le cours")
        self._lecture_btn.setIcon(_line_icon("headset", C.TEXT_MED))
        self._lecture_btn.setToolTip("Jarvis écoute le cours en fond et, à l'arrêt, Gemini en "
                                     "fait une synthèse PDF — seule la synthèse est gardée, ni "
                                     "l'audio ni la transcription")
        self._lecture_btn.setStyleSheet(_side_style(compact=compact))

    def _toggle_lecture(self):
        if self._lecture is None:
            self._start_lecture()
        else:
            self._stop_lecture()

    def _start_lecture(self):
        from actions.lecture import SEGMENT_SECONDS, Lecture
        lec = Lecture()
        try:
            lec.listen()
        except Exception as e:                       # noqa: BLE001 — said, never fatal
            self._log.append_log(f"ERR: Écoute du cours — {e}")
            return
        self._lecture = lec
        self._lecture_was_muted = self._muted
        self._set_muted(True, "— écoute du cours : Jarvis ne répond plus à la voix, "
                              "le chat reste ouvert.")
        self._log.append_log(
            f"SYS: Écoute du cours lancée — Gemini transcrit toutes les "
            f"{SEGMENT_SECONDS // 60} minutes et l'audio est effacé aussitôt ; à l'arrêt, seule "
            f"la synthèse est gardée, dans {lec.folder.parent}. Pense à demander l'accord de "
            f"l'enseignant avant d'enregistrer.")
        if self._lecture_timer is None:
            self._lecture_timer = QTimer(self)
            self._lecture_timer.setInterval(1000)
            self._lecture_timer.timeout.connect(self._tick_lecture)
        self._lecture_timer.start()
        self._style_lecture_btn(True)
        self._tick_lecture()

    def _tick_lecture(self):
        from actions.lecture import SEGMENT_SECONDS, _clock
        SEGMENT_MIN = SEGMENT_SECONDS // 60
        lec = self._lecture
        if lec is None:
            return
        self._lecture_btn.setText("" if self._side_compact
                                  else f"Arrêter l'écoute · {_clock(lec.elapsed())}")
        quiet = lec.quiet_for()
        if quiet > 60:
            text, colour = (f"⚠ Micro silencieux depuis {int(quiet)} s — vérifie le micro "
                            f"choisi dans MENU → AUDIO DEVICES.", C.ACC2)
        else:
            n = lec.transcribed
            text = (f"● Écoute en cours · {n} segment{'s' if n > 1 else ''} de "
                    f"{SEGMENT_MIN} min transcrit{'s' if n > 1 else ''} par Gemini")
            if lec.failed:
                text += f" · {lec.failed} à refaire à la fin"
            colour = C.TEXT_MED
        self._lecture_info.setText(text)
        self._lecture_info.setStyleSheet(f"color: {colour}; background: transparent;")
        self._lecture_info.show()

    def _stop_lecture(self, synthesize: bool = True):
        lec, self._lecture = self._lecture, None
        if lec is None:
            return
        if self._lecture_timer is not None:
            self._lecture_timer.stop()
        lec.stop()
        self._style_lecture_btn(False)
        self._lecture_info.hide()
        if not synthesize:
            return
        if not self._lecture_was_muted:
            self._set_muted(False, "— fin de l'écoute du cours.")
        from actions.lecture import _clock
        from core import jobs
        self._log.append_log(f"SYS: Écoute arrêtée après {_clock(lec.elapsed())} — synthèse "
                             f"en cours, le PDF s'ouvrira tout seul.")

        def work(progress) -> str:
            pdf = lec.finish(progress)
            return (f"The synthesis of the lecture the user just recorded is ready and open: "
                    f"{pdf.name}, in {pdf.parent}. Tell them in one short sentence, in their "
                    f"language.")
        jobs.start(self.player, "COURS — synthèse", work)

    def _send(self):
        txt = self._input.text().strip()
        if not txt: return
        self._input.clear()
        self._log.append_log(f"You: {txt}")
        if self.on_text_command:
            # typed=True: a turn of the conversation, kept in its memory block
            threading.Thread(target=self.on_text_command, args=(txt, True), daemon=True).start()

    def _apply_state(self, state: str):
        self.hud.state    = state
        self.hud.speaking = (state == "SPEAKING")

    def _check_config(self) -> bool:
        if not API_FILE.exists(): return False
        try:
            d = json.loads(API_FILE.read_text(encoding="utf-8"))
            return bool(d.get("gemini_api_key")) and bool(d.get("os_system"))
        except Exception:
            return False

    def _show_setup(self):
        ov = SetupOverlay(self.centralWidget())
        cw = self.centralWidget()
        ow, oh = 460, 390
        ov.setGeometry(
            (cw.width()  - ow) // 2,
            (cw.height() - oh) // 2,
            ow, oh,
        )
        ov.done.connect(self._on_setup_done)
        ov.show()
        self._overlay = ov

    def _on_setup_done(self, key: str, os_name: str):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        API_FILE.write_text(
            json.dumps({"gemini_api_key": key, "os_system": os_name}, indent=4),
            encoding="utf-8",
        )
        self._ready = True
        if self._overlay:
            self._overlay.hide()
            self._overlay = None
        self._apply_state("LISTENING")
        self._assistant_name = _read_full_config().get("assistant_name", "JARVIS") or "JARVIS"
        self._log.append_log(f"SYS: Initialised. OS={os_name.upper()}. {self._assistant_name} online.")


class _RootShim:
    def __init__(self, app: QApplication):
        self._app = app
    def mainloop(self):
        self._app.exec()
    def protocol(self, *_):
        pass


class JarvisUI:
    def __init__(self, size=None):
        self._app = QApplication.instance() or QApplication(sys.argv)
        self._app.setStyle("Fusion")
        # The window's app id on Wayland: GNOME matches it to jarvis.desktop
        # (CREATE DESKTOP SHORTCUT) and shows its icon on the dock.
        self._app.setDesktopFileName("jarvis")
        self._win = MainWindow()
        # Background jobs started from the window (Direction Projet) report
        # through this object, like the ones the voice tools start.
        self._win.player = self
        self.root = _RootShim(self._app)
        self._win.show()

    @property
    def muted(self) -> bool:
        return self._win._muted

    @muted.setter
    def muted(self, v: bool):
        if v != self._win._muted:
            self._win._toggle_mute()

    @property
    def current_file(self) -> str | None:
        return self._win._drop_zone.current_file()

    @property
    def on_text_command(self):
        return self._win.on_text_command

    @on_text_command.setter
    def on_text_command(self, cb):
        self._win.on_text_command = cb

    @property
    def on_remote_clicked(self):
        return self._win.on_remote_clicked

    @on_remote_clicked.setter
    def on_remote_clicked(self, cb):
        self._win.on_remote_clicked = cb

    @property
    def on_forget_devices(self):
        return self._win.on_forget_devices

    @on_forget_devices.setter
    def on_forget_devices(self, cb):
        self._win.on_forget_devices = cb

    @property
    def on_interrupt(self):
        return self._win.on_interrupt

    @on_interrupt.setter
    def on_interrupt(self, cb):
        self._win.on_interrupt = cb

    @property
    def on_voice_change(self):
        return self._win.on_voice_change

    @on_voice_change.setter
    def on_voice_change(self, cb):
        self._win.on_voice_change = cb

    @property
    def on_audio_device_change(self):
        return self._win.on_audio_device_change

    @on_audio_device_change.setter
    def on_audio_device_change(self, cb):
        self._win.on_audio_device_change = cb

    @property
    def on_new_conversation(self):
        return self._win.on_new_conversation

    @on_new_conversation.setter
    def on_new_conversation(self, cb):
        self._win.on_new_conversation = cb

    @property
    def on_open_conversation(self):
        return self._win.on_open_conversation

    @on_open_conversation.setter
    def on_open_conversation(self, cb):
        self._win.on_open_conversation = cb

    @property
    def on_quit(self):
        return self._win.on_quit

    @on_quit.setter
    def on_quit(self, cb):
        self._win.on_quit = cb

    def show_conversation(self, block: dict | None, note: str = "") -> None:
        """Thread-safe: another conversation is going on — `block` reopened
        from the memory graph (with its "log"), or a new one (None). The log
        shows its turns, after `note`."""
        self._win._conv_sig.emit(block, str(note or ""))

    def conversation_saved(self, block_id: str, title: str, current: bool) -> None:
        """Thread-safe: a conversation was saved as block `block_id`;
        `current` when it is the one still going on."""
        self._win._conv_saved_sig.emit(str(block_id), str(title or ""), bool(current))

    @property
    def on_engine_change(self):
        return self._win.on_engine_change

    @on_engine_change.setter
    def on_engine_change(self, cb):
        self._win.on_engine_change = cb

    @property
    def on_compact(self):
        return self._win.on_compact

    @on_compact.setter
    def on_compact(self, cb):
        self._win.on_compact = cb

    @property
    def on_persona_change(self):
        return self._win.on_persona_change

    @on_persona_change.setter
    def on_persona_change(self, cb):
        self._win.on_persona_change = cb

    @property
    def on_briefing(self):
        return self._win.on_briefing

    @on_briefing.setter
    def on_briefing(self, cb):
        self._win.on_briefing = cb

    def ask_compact(self, since: int) -> None:
        """Thread-safe: ask whether to /compact. core/usage calls it from
        whichever thread counted the tokens that crossed the line."""
        self._win._compact_sig.emit(int(since))

    def show_confirm(self, title: str, detail: str) -> None:
        """Thread-safe: raise the irreversible-action gate. Called from action
        handlers running in executor threads, so it goes through a signal."""
        self._win._confirm_sig.emit(str(title)[:120], str(detail)[:300])

    def hide_confirm(self) -> None:
        """Thread-safe: take the gate down."""
        self._win._confirm_hide_sig.emit()

    @property
    def get_plugins(self):
        return self._win.get_plugins

    @get_plugins.setter
    def get_plugins(self, cb):
        self._win.get_plugins = cb

    @property
    def get_plugin_settings(self):
        return self._win.get_plugin_settings

    @get_plugin_settings.setter
    def get_plugin_settings(self, cb):
        self._win.get_plugin_settings = cb

    @property
    def on_wake_toggle(self):
        return self._win.on_wake_toggle

    @on_wake_toggle.setter
    def on_wake_toggle(self, cb):
        self._win.on_wake_toggle = cb

    @property
    def on_wake_manual(self):
        return self._win.on_wake_manual

    @on_wake_manual.setter
    def on_wake_manual(self, cb):
        self._win.on_wake_manual = cb

    @property
    def wake_get_state(self):
        return self._win.wake_get_state

    @wake_get_state.setter
    def wake_get_state(self, cb):
        self._win.wake_get_state = cb

    def set_audio_level(self, level: float) -> None:
        """Thread-safe: feed a 0.0–1.0 live audio level to the HUD waveform.
        Called from the audio threads; a plain float store is atomic under the
        GIL, so no signal/lock is needed for this cosmetic value."""
        try:
            self._win.hud.set_audio_level(level)
        except Exception:
            pass

    @property
    def ptt_hold(self):
        return self._win.ptt_hold

    @ptt_hold.setter
    def ptt_hold(self, cb):
        self._win.ptt_hold = cb

    @property
    def on_push_to_talk(self):
        return self._win.on_push_to_talk

    @on_push_to_talk.setter
    def on_push_to_talk(self, cb):
        self._win.on_push_to_talk = cb

    def push_levels(self, levels, hop: float, at: float) -> None:
        """Thread-safe: post a schedule of 20 ms loudness values for JARVIS's
        own speech. `at` is the wall-clock time the batch begins to sound, not
        the time of the call. See HudCanvas.push_levels()."""
        try:
            self._win.hud.push_levels(levels, hop, at)
        except Exception:
            pass

    # ── Task bar: what is running right now ───────────────────────────────
    def task_start(self, task_id: str, label: str) -> None:
        """Thread-safe: show a task as running under the HUD."""
        self._win._task_start_sig.emit(str(task_id), str(label))

    def task_end(self, task_id: str, ok: bool = True) -> None:
        """Thread-safe: mark a task as finished (green tick, or red on failure)."""
        self._win._task_end_sig.emit(str(task_id), bool(ok))

    # ── Charts and generated images ───────────────────────────────────────
    def show_image(self, path: str, title: str = "") -> None:
        """Thread-safe: show a picture file where the HUD core sits."""
        self._win._image_sig.emit(str(path), str(title or ""))

    def open_lab(self, key: str = "") -> None:
        """Thread-safe: the LABORATOIRE page, on the lab `key` (its folder)."""
        self._win._open_lab_sig.emit(str(key or ""))

    # ── The globe (#7) ────────────────────────────────────────────────────
    # Thread-safe, and return at once: the name is looked up (core/geo.py)
    # on a short thread, and nothing happens if it is not a known place.
    def show_place(self, name: str, kind: str = "") -> None:
        """Light the town `name` on the globe, labelled `kind` ("Météo"…),
        and turn the globe to it for 20 s."""
        def work():
            from core import geo
            place = geo.locate(name)
            if place is not None:
                self._win._place_sig.emit(place, str(kind or ""))
        threading.Thread(target=work, daemon=True, name="geo-place").start()

    def show_places_in(self, text: str, kind: str = "") -> None:
        """The first town NAMED in `text` (a news result) on the globe —
        core.geo.find_places, careful by design: may light nothing."""
        def work():
            from core import geo
            found = geo.find_places(text, limit=1)
            if found:
                self._win._place_sig.emit(found[0], str(kind or ""))
        threading.Thread(target=work, daemon=True, name="geo-text").start()

    def show_route(self, a: str, b: str, kind: str = "") -> None:
        """An arc from town `a` to town `b` on the globe."""
        def work():
            from core import geo
            pa, pb = geo.locate(a), geo.locate(b)
            if pa is not None and pb is not None:
                self._win._route_sig.emit(pa, pb, str(kind or ""))
        threading.Thread(target=work, daemon=True, name="geo-route").start()

    def open_editor(self, path: str = "", request: str = "", mode: str = "") -> None:
        """Thread-safe: the ÉDITEUR page, on `path`, with `request` for Claude."""
        self._win._open_editor_sig.emit(str(path or ""), str(request or ""), str(mode or ""))

    def close_display(self) -> None:
        """Thread-safe: close any chart, image, video or camera in the centre."""
        self._win.close_display()

    def notify_phone_connected(self) -> None:
        self._win.notify_phone_connected()

    def set_state(self, state: str):
        self._win._state_sig.emit(state)

    def write_log(self, text: str):
        self._win._log_sig.emit(text)

    def caption(self, who: str, text: str, final: bool = False) -> None:
        """Thread-safe: live subtitles. `who` is "user" or "assistant", `text`
        everything they have said in this turn so far; `final` when the turn
        is over (the subtitle then fades out after 4 s)."""
        self._win._caption_sig.emit(str(who or ""), str(text or ""), bool(final))

    def clear_captions(self) -> None:
        """Thread-safe: take the subtitles down at once (an interruption)."""
        self._win._caption_clear_sig.emit()

    def wait_for_api_key(self):
        while not self._win._ready:
            time.sleep(0.1)

    def show_content(self, title: str, text: str):
        """Thread-safe: display content in the panel below the HUD."""
        self._win._content_sig.emit(title[:48], text[:4000])

    def show_quiz(self, topic: str, questions, grade=None) -> None:
        """Thread-safe: put an interactive quiz on the board.

        `grade(question, given)` decides each answer — the plugin supplies it so
        the marking rules live with the questions rather than being duplicated
        here. Returning None from it means "JARVIS should judge this one", which
        is how open answers and near-miss gap-fills are handled.

        Returns immediately: the user answers at their own pace and the finished
        result is delivered back through on_text_command.
        """
        self._win._quiz_sig.emit(str(topic or ""), list(questions or []), grade)

    def hide_quiz(self) -> None:
        """Thread-safe: clear any quiz currently on the board."""
        self._win._quiz_hide_sig.emit()

    def show_review(self, title: str, summary: str, findings, unclear=None) -> None:
        """Thread-safe: lay a document review into the panel below the HUD.

        `findings` is a list of {heading, detail, severity, quote, suggestion};
        severity is one of 'serious' / 'caution' / 'note' and decides colour and
        order here, so the caller supplies no styling of its own.
        """
        self._win._review_sig.emit(str(title or ""), str(summary or ""),
                                   list(findings or []), list(unclear or []))

    def prompt_reconfig(self):
        """Thread-safe: show the API key setup overlay (e.g. after an auth error)."""
        self._win._ready = False
        self._win._reconfig_sig.emit()

    def show_camera_frame(self, img_bytes: bytes):
        """Thread-safe: show a webcam frame in the small overlay (screen captures)."""
        self._win._camera_sig.emit(img_bytes)

    def show_video(self, source: str, title: str = "", muted: bool = True,
                   audio_source: str = "") -> None:
        """Thread-safe: play a video where the HUD core normally is.

        `source` is a local path or a direct media URL. `audio_source` is for
        the case where the sound arrives as its own stream — YouTube serves no
        combined format any more — and when it is given the two are played
        together and kept in step.

        Muted by default, and that is a decision rather than a default: a
        soundtrack talking over JARVIS is the one way this could make the
        assistant worse. The user turns sound on from the header button or by
        asking, and closes it the same two ways.
        """
        self._win._video_open_sig.emit(str(source or ""), str(title or ""),
                                       bool(muted), str(audio_source or ""))

    def stop_video(self) -> None:
        """Thread-safe: close the video and give the centre back to the HUD."""
        self._win._video_close_sig.emit()

    def set_video_muted(self, muted: bool) -> None:
        """Thread-safe: silence or unsilence whatever is playing."""
        self._win._video_mute_sig.emit(bool(muted))

    def video_is_playing(self) -> bool:
        return bool(self._win.video_is_playing())

    def start_camera_stream(self) -> None:
        """Thread-safe: start live camera feed in the full HUD area."""
        self._win.start_camera_stream()

    def stop_camera_stream(self) -> None:
        """Thread-safe: stop the live camera feed."""
        self._win.stop_camera_stream()

    @property
    def assistant_name(self) -> str:
        return self._win._assistant_name

    def start_speaking(self):
        self.set_state("SPEAKING")

    def stop_speaking(self):
        if not self.muted:
            self.set_state("LISTENING")