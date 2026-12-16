"""
ui_journal.py — the JOURNAL page (AMELIORATIONS.md #50): what Jarvis did on
this machine, read from core/journal.py.

    ┌ JOURNAL · 214 actions · 3 échecs           [EXPORTER…] [✕ RETOUR] ┐
    │ [7 jours ▾] [Toutes sources ▾] [Tous types ▾] [Échecs] [recherche…] │
    │ Voix      ·  ·   ·      ·  ·                                        │
    │ Écrit        ·        ·                     ← the frise: one lane   │
    │ Téléphone          ·                          per source, one tick  │
    │ Agent     ||| |||     ||||                     per action, red when │
    │ Fenêtre        ·                               it failed            │
    ├──────────────────────────────────────┬──────────────────────────────┤
    │ 14:03:12  VOIX   file_controller …  ✓│ FILE_CONTROLLER              │
    │ 14:02:40  AGENT  Bash  npm test     ✕│ 15/12/2026 14:03:12 · Voix    │
    │ …                                    │ ARGUMENTS { … }  RÉSULTAT …   │
    │                                      │ [↶ ANNULER CETTE ACTION]      │
    └──────────────────────────────────────┴──────────────────────────────┘

« Annuler » is only offered on the action at the top of the undo stack, the
one saying « annule » would reverse: the stack unwinds in order, and it
starts empty at each launch.

Kept out of ui.py, which is long enough already: imported the first time the
page opens, it takes its palette, fonts and small widgets from there. The
journal is read on a worker thread; new lines arrive through
journal.subscribe() and a Qt signal.
"""
from __future__ import annotations

import datetime as _dt
import html
import json
import threading
import unicodedata
from pathlib import Path

from PyQt6.QtCore import (
    QAbstractListModel, QModelIndex, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal,
)
from PyQt6.QtGui import QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLineEdit, QListView,
    QPlainTextEdit, QPushButton, QSplitter, QStyledItemDelegate, QStyle, QToolTip,
    QVBoxLayout, QWidget,
)

from ui import C, _GraphToast, _caps, _font, _ghost_style, _mono, _text_label, qcol
from core import journal, undo

# What the page calls each source, and its colour (an attribute of C, read at
# paint time like everywhere else in the window).
_SOURCES = (("voice", "Voix", "PRI"), ("typed", "Écrit", "GREEN"),
            ("phone", "Téléphone", "ACC"), ("agent", "Agent", "PURPLE"),
            ("ui", "Fenêtre", "TEXT_MED"))
_SOURCE_NAME = {k: n for k, n, _c in _SOURCES}
_SOURCE_COL = {k: c for k, _n, c in _SOURCES}

# The type filter: tools grouped by what they touch. A tool not listed here
# (a plugin, a new action) is under « Autres » until it is added.
_TYPES = {
    "Fichiers": {"file_controller", "file_processor", "code_helper", "editor",
                 "create_document", "generate_chart", "generate_image",
                 "create_motion_video", "Write", "Edit", "MultiEdit", "NotebookEdit"},
    "Commandes": {"Bash", "computer_control", "browser_control", "open_app", "lab",
                  "command", "git"},
    "Réglages": {"computer_settings", "video_player"},
    "Messages": {"send_message", "reminder"},
    "Recherche": {"web_search", "weather_report", "recall_memory", "screen_process",
                  "Read", "Grep", "Glob", "WebSearch", "WebFetch"},
    "Mémoire": {"save_memory", "my_data", "undo"},
    "Projets et agents": {"ask_claude", "agents", "project", "scrum", "manage_skills",
                          "Task", "Skill", "TodoWrite"},
}
_TYPE_OF = {tool: kind for kind, tools in _TYPES.items() for tool in tools}

# The arguments that say most about an action, in the order they are tried
# for the one-line summary of a row.
_SUMMARY_KEYS = ("action", "command", "file_path", "path", "query", "url", "app_name",
                 "name", "title", "city", "receiver", "text", "prompt", "request")

_PERIODS = (("Aujourd'hui", 0), ("7 derniers jours", 7), ("30 derniers jours", 30),
            ("Tout", None))
_KEEP = ((30, "30 jours"), (90, "90 jours"), (180, "6 mois"), (365, "1 an"))


def _fold(text: str) -> str:
    """Lower case without accents: « reglage » finds « Réglages »."""
    text = unicodedata.normalize("NFKD", str(text).lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _summary(e: dict) -> str:
    args = e.get("args") if isinstance(e.get("args"), dict) else {}
    parts = []
    for k in _SUMMARY_KEYS:
        v = args.get(k)
        if isinstance(v, (list, tuple)):
            v = ", ".join(map(str, v))
        if isinstance(v, (str, int, float)) and str(v).strip():
            parts.append(" ".join(str(v).split()))
        if len(parts) == 2:
            break
    if not parts and args:
        parts = [" ".join(str(v).split()) for v in list(args.values())[:2]]
    return " · ".join(parts)


def _prepare(entries: list[dict]) -> list[dict]:
    """Add what the page needs to each entry (keys starting with "_", never
    exported): its time as a number, its type, its summary, its search text."""
    out = []
    for e in entries:
        try:
            ts = _dt.datetime.fromisoformat(str(e.get("t"))).timestamp()
        except ValueError:
            continue
        e["_ts"] = ts
        e["_type"] = _TYPE_OF.get(str(e.get("tool")), "Autres")
        e["_sum"] = _summary(e)
        e["_hay"] = _fold(" ".join((str(e.get("tool")), e["_sum"],
                                    json.dumps(e.get("args"), ensure_ascii=False),
                                    str(e.get("result", "")), str(e.get("job", "")))))
        out.append(e)
    return out


def _public(e: dict) -> dict:
    return {k: v for k, v in e.items() if not k.startswith("_")}


# ── The list ─────────────────────────────────────────────────────────────────

class _Model(QAbstractListModel):
    """The filtered entries, newest first. The delegate paints them."""

    def __init__(self):
        super().__init__()
        self.rows: list[dict] = []

    def set_rows(self, rows: list[dict]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        e = self.rows[index.row()]
        if role == Qt.ItemDataRole.UserRole:
            return e
        if role == Qt.ItemDataRole.ToolTipRole:
            return html.escape(str(e.get("result") or ""))[:300] or None
        return None


class _Row(QStyledItemDelegate):
    """One action: time · source · tool · what it was about · duration · ✓/✕.
    A ↶ on the right says it can still be undone."""

    H = 34

    def __init__(self, page: "JournalPage"):
        super().__init__(page)
        self._page = page

    def sizeHint(self, option, index) -> QSize:
        return QSize(200, self.H)

    def paint(self, p: QPainter, option, index) -> None:
        e = index.data(Qt.ItemDataRole.UserRole)
        if not e:
            return
        r = QRectF(option.rect)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if selected:
            p.fillRect(r, qcol(C.PRI_GHO))
            p.fillRect(QRectF(r.left(), r.top() + 4, 3, r.height() - 8), qcol(C.PRI))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            p.fillRect(r, qcol(C.PANEL2))
        p.setPen(QPen(qcol(C.BORDER), 1))
        p.drawLine(QPointF(r.left() + 10, r.bottom()), QPointF(r.right() - 10, r.bottom()))

        x, cy = r.left() + 14, r.center().y()
        # Time: the hour today, the day and hour before.
        when = _dt.datetime.fromtimestamp(e["_ts"])
        stamp = (when.strftime("%H:%M:%S") if when.date() == _dt.date.today()
                 else when.strftime("%d/%m %H:%M"))
        p.setFont(_mono(8))
        p.setPen(qcol(C.TEXT_DIM))
        p.drawText(QRectF(x, r.top(), 84, r.height()), Qt.AlignmentFlag.AlignVCenter, stamp)
        x += 88
        # Source: a small framed word in its colour.
        src = str(e.get("source"))
        col = getattr(C, _SOURCE_COL.get(src, "TEXT_MED"))
        f = _font(7, QFont.Weight.Bold)
        p.setFont(f)
        word = _SOURCE_NAME.get(src, src).upper()
        pill = QRectF(x, cy - 9, 74, 18)
        p.setPen(QPen(qcol(col, 160), 1))
        p.setBrush(qcol(col, 26))
        p.drawRoundedRect(pill, 9, 9)
        p.setPen(qcol(col))
        p.drawText(pill, Qt.AlignmentFlag.AlignCenter, word)
        x += 84
        # Right side, from the edge inwards: ↶, ✓/✕, duration.
        right = r.right() - 12
        if self._page.can_undo(e):
            p.setFont(_font(11, QFont.Weight.Bold))
            p.setPen(qcol(C.PRI))
            p.drawText(QRectF(right - 18, r.top(), 18, r.height()),
                       Qt.AlignmentFlag.AlignCenter, "↶")
        right -= 22
        ok = e.get("ok", True)
        p.setFont(_font(9, QFont.Weight.Bold))
        p.setPen(qcol(C.GREEN if ok else C.RED))
        p.drawText(QRectF(right - 16, r.top(), 16, r.height()),
                   Qt.AlignmentFlag.AlignCenter, "✓" if ok else "✕")
        right -= 22
        ms = e.get("ms")
        if isinstance(ms, (int, float)):
            p.setFont(_mono(8))
            p.setPen(qcol(C.TEXT_DIM))
            dur = f"{ms / 1000:.1f} s" if ms >= 1000 else f"{int(ms)} ms"
            p.drawText(QRectF(right - 64, r.top(), 64, r.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, dur)
        right -= 72
        # Tool, then what it was about, cut to what is left.
        f = _font(9, QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(qcol(C.WHITE if selected else C.TEXT))
        tool = str(e.get("tool"))
        fm = QFontMetricsF(f)
        tw = min(fm.horizontalAdvance(tool), 170)
        p.drawText(QRectF(x, r.top(), tw + 2, r.height()), Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(tool, Qt.TextElideMode.ElideRight, 170))
        x += tw + 12
        if right > x + 20 and e.get("_sum"):
            f = _font(8)
            p.setFont(f)
            p.setPen(qcol(C.TEXT_MED))
            p.drawText(QRectF(x, r.top(), right - x, r.height()), Qt.AlignmentFlag.AlignVCenter,
                       QFontMetricsF(f).elidedText(e["_sum"], Qt.TextElideMode.ElideRight,
                                                   right - x))
        p.restore()


# ── The frise ────────────────────────────────────────────────────────────────

class _Frise(QWidget):
    """The period on one line per source: a tick per action, red when it
    failed, the selected one marked. Click a tick to open it."""

    picked = pyqtSignal(object)

    LABEL_W = 84
    LANE_H = 14
    AXIS_H = 18

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setFixedHeight(len(_SOURCES) * self.LANE_H + self.AXIS_H + 14)
        self._rows: list[dict] = []
        self._start = self._end = 0.0
        self.selected: dict | None = None

    def set_data(self, rows: list[dict], start: float, end: float) -> None:
        self._rows, self._start, self._end = rows, start, max(end, start + 60)
        self.update()

    def _plot(self) -> QRectF:
        return QRectF(self.LABEL_W, 6, self.width() - self.LABEL_W - 14,
                      len(_SOURCES) * self.LANE_H)

    def _x(self, ts: float, plot: QRectF) -> float:
        return plot.left() + (ts - self._start) / (self._end - self._start) * plot.width()

    def _lane(self, src: str) -> int:
        for i, (k, _n, _c) in enumerate(_SOURCES):
            if k == src:
                return i
        return len(_SOURCES) - 1

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        plot = self._plot()
        p.setFont(_font(7, QFont.Weight.Bold))
        for i, (_k, name, col) in enumerate(_SOURCES):
            y = plot.top() + i * self.LANE_H
            p.setPen(qcol(getattr(C, col)))
            p.drawText(QRectF(12, y, self.LABEL_W - 18, self.LANE_H),
                       Qt.AlignmentFlag.AlignVCenter, name.upper())
            p.fillRect(QRectF(plot.left(), y + self.LANE_H / 2 - 0.5, plot.width(), 1),
                       qcol(C.BORDER))
        # Time marks: hours, days or weeks, whichever leaves ~70 px between them.
        span = self._end - self._start
        steps = (3600, 3 * 3600, 6 * 3600, 86400, 2 * 86400, 7 * 86400, 30 * 86400)
        step = next((s for s in steps if plot.width() * s / span >= 70), steps[-1])
        first = _dt.datetime.fromtimestamp(self._start)
        if step < 86400:
            first = first.replace(minute=0, second=0, microsecond=0)
        else:
            first = first.replace(hour=0, minute=0, second=0, microsecond=0)
        t = first.timestamp()
        p.setFont(_font(7))
        while t <= self._end:
            if t >= self._start:
                x = self._x(t, plot)
                p.setPen(QPen(qcol(C.BORDER_B, 120), 1, Qt.PenStyle.DotLine))
                p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
                d = _dt.datetime.fromtimestamp(t)
                label = d.strftime("%Hh") if step < 86400 else d.strftime("%d/%m")
                p.setPen(qcol(C.TEXT_DIM))
                p.drawText(QRectF(x - 30, plot.bottom() + 3, 60, self.AXIS_H - 4),
                           Qt.AlignmentFlag.AlignCenter, label)
            t += step
        # The actions: failures last, so a red tick is never hidden.
        for fail in (False, True):
            for e in self._rows:
                if (not e.get("ok", True)) != fail:
                    continue
                x = self._x(e["_ts"], plot)
                y = plot.top() + self._lane(str(e.get("source"))) * self.LANE_H
                col = C.RED if fail else getattr(C, _SOURCE_COL.get(str(e.get("source")), "TEXT_MED"))
                p.setPen(QPen(qcol(col, 230 if fail else 170), 2 if fail else 1.4))
                p.drawLine(QPointF(x, y + 2), QPointF(x, y + self.LANE_H - 2))
        if self.selected is not None and "_ts" in self.selected:
            x = self._x(self.selected["_ts"], plot)
            p.setPen(QPen(qcol(C.WHITE), 1.4))
            p.setBrush(qcol(C.PRI))
            p.drawLine(QPointF(x, plot.top() - 2), QPointF(x, plot.bottom() + 2))
            p.drawEllipse(QPointF(x, plot.top() - 2), 3.5, 3.5)
        p.end()

    def _nearest(self, pos) -> dict | None:
        plot = self._plot()
        lane = int((pos.y() - plot.top()) // self.LANE_H)
        best, dist = None, 7.0
        for e in self._rows:
            if lane in range(len(_SOURCES)) and self._lane(str(e.get("source"))) != lane:
                continue
            d = abs(self._x(e["_ts"], plot) - pos.x())
            if d < dist:
                best, dist = e, d
        return best

    def mousePressEvent(self, ev) -> None:
        e = self._nearest(ev.position())
        if e is not None:
            self.picked.emit(e)

    def mouseMoveEvent(self, ev) -> None:
        e = self._nearest(ev.position())
        if e is None:
            QToolTip.hideText()
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        when = _dt.datetime.fromtimestamp(e["_ts"]).strftime("%d/%m %H:%M:%S")
        QToolTip.showText(ev.globalPosition().toPoint(),
                          f"{when} · {_SOURCE_NAME.get(str(e.get('source')), '')} · "
                          f"{html.escape(str(e.get('tool')))}", self)


# ── The page ─────────────────────────────────────────────────────────────────

class JournalPage(QWidget):
    """JOURNAL: every action, filtered, searched, opened, undone, exported."""

    back = pyqtSignal()
    message = pyqtSignal(str)                   # one line for the activity log
    _loaded = pyqtSignal(object)                # journal.read() from a worker
    _new = pyqtSignal(object)                   # journal.subscribe() → the Qt thread
    _undone = pyqtSignal(str, bool)             # (what undo_last said, it worked)
    _pruned = pyqtSignal()                      # a shorter retention was applied

    def __init__(self, parent=None):
        super().__init__(parent)
        self._all: list[dict] = []              # every entry within the retention
        self._rows: list[dict] = []             # those the filters let through
        self._current: dict | None = None
        self._top = undo.top_id()
        self._undid: set[int] = set()           # ids already undone (from the journal)
        self._loading = False
        self.setObjectName("JournalPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#JournalPage {{ background: {C.BG}; }}")
        self._combo_css = (
            f"QComboBox {{ background: {C.INPUT}; color: {C.TEXT}; "
            f"border: 1px solid {C.BORDER}; border-radius: 4px; padding: 3px 8px; }}"
            f"QComboBox:hover {{ border-color: {C.BORDER_B}; }}"
            f"QComboBox QAbstractItemView {{ background: {C.INPUT}; color: {C.TEXT}; "
            f"selection-background-color: {C.PRI_GHO}; border: 1px solid {C.BORDER}; }}")
        self._scroll_css = (
            f"QScrollBar:vertical {{ background: {C.BG}; width: 6px; border: none; }}"
            f"QScrollBar::handle:vertical {{ background: {C.BORDER_B}; border-radius: 3px; "
            f"min-height: 24px; }}"
            f"QScrollBar::handle:vertical:hover {{ background: {C.PRI}; }}"
            f"QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; }}")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_top())
        self._stage = QWidget()
        outer.addWidget(self._stage, stretch=1)
        body = QVBoxLayout(self._stage)
        body.setContentsMargins(16, 12, 16, 12)
        body.setSpacing(10)
        body.addLayout(self._build_filters())
        self._frise = _Frise()
        self._frise.picked.connect(self._pick)
        frame = QFrame()
        frame.setObjectName("JournalFrise")
        frame.setStyleSheet(f"QFrame#JournalFrise {{ background: {C.PANEL}; "
                            f"border: 1px solid {C.BORDER}; border-radius: 8px; }}")
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(0, 4, 0, 0)
        fl.addWidget(self._frise)
        body.addWidget(frame)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setHandleWidth(10)
        split.setStyleSheet("QSplitter::handle { background: transparent; }")
        self._model = _Model()
        self._list = QListView()
        self._list.setModel(self._model)
        self._list.setItemDelegate(_Row(self))
        self._list.setMouseTracking(True)
        self._list.setUniformItemSizes(True)
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._list.setStyleSheet(
            f"QListView {{ background: {C.PANEL}; border: 1px solid {C.BORDER}; "
            f"border-radius: 8px; outline: none; }}" + self._scroll_css)
        self._list.selectionModel().currentChanged.connect(
            lambda cur, _prev: self._show(cur.data(Qt.ItemDataRole.UserRole)))
        split.addWidget(self._list)
        split.addWidget(self._build_detail())
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([620, 380])
        body.addWidget(split, stretch=1)
        self._empty = _text_label(9, C.TEXT_DIM, "")
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setParent(self._list.viewport())
        self._toast = _GraphToast(self._stage)

        # New lines: the list follows at most every 400 ms, whatever the rate.
        self._refilter_timer = QTimer(self)
        self._refilter_timer.setSingleShot(True)
        self._refilter_timer.setInterval(400)
        self._refilter_timer.timeout.connect(self._refilter)
        self._loaded.connect(self._on_loaded)
        self._new.connect(self._on_new)
        self._undone.connect(self._on_undone)
        self._pruned.connect(self.reload)
        journal.subscribe(self._new.emit)
        self._show(None)
        self.reload()

    # ── Building ──
    def _button(self, text: str, tip: str, slot) -> QPushButton:
        b = QPushButton(text)
        b.setFixedHeight(28)
        b.setFont(_font(8, QFont.Weight.Bold))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip(tip)
        b.setStyleSheet(_ghost_style().replace("text-align: left", "text-align: center")
                        + f"QPushButton:disabled {{ color: {C.TEXT_DIM}; "
                          f"border-color: {C.BORDER}; background: transparent; }}")
        b.clicked.connect(slot)
        return b

    def _combo(self, items, tip: str) -> QComboBox:
        box = QComboBox()
        box.setFont(_font(8))
        box.setFixedHeight(28)
        box.setToolTip(tip)
        box.setStyleSheet(self._combo_css)
        for text, data in items:
            box.addItem(text, data)
        return box

    def _build_top(self) -> QWidget:
        w = QWidget()
        w.setObjectName("JournalTop")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setStyleSheet(f"QWidget#JournalTop {{ background: {C.DARK}; "
                        f"border-bottom: 1px solid {C.BORDER}; }}")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(16, 8, 12, 8)
        lay.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(2)
        row = QHBoxLayout()
        row.setSpacing(12)
        title = _caps(12, C.PRI, spacing=2.4)
        title.setText("JOURNAL")
        row.addWidget(title)
        self._count = _caps(8, C.TEXT_MED, QFont.Weight.DemiBold, spacing=1.2)
        row.addWidget(self._count)
        row.addStretch()
        col.addLayout(row)
        hint = _text_label(8, C.TEXT_DIM, "Tout ce que Jarvis a fait sur cet ordinateur — "
                                          "à la voix, au clavier, depuis le téléphone ou "
                                          "par un agent. Les secrets n'y sont jamais écrits.")
        hint.setWordWrap(True)
        col.addWidget(hint)
        lay.addLayout(col, stretch=1)
        self._keep = self._combo([(f"Garder {t}", d) for d, t in _KEEP],
                                 "Combien de temps le journal garde chaque action")
        days = journal.days()
        known = [d for d, _t in _KEEP]
        if days not in known:
            self._keep.addItem(f"Garder {days} jours", days)
        self._keep.setCurrentIndex(self._keep.findData(days))
        self._keep.currentIndexChanged.connect(self._set_keep)
        lay.addWidget(self._keep)
        lay.addWidget(self._button("EXPORTER…", "Les actions affichées, en CSV ou en JSON",
                                   self._export))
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

    def _build_filters(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self._period = self._combo(_PERIODS, "La période montrée")
        self._period.setCurrentIndex(1)
        self._source = self._combo([("Toutes les sources", "")]
                                   + [(n, k) for k, n, _c in _SOURCES], "Qui l'a demandé")
        self._type = self._combo([("Tous les types", "")]
                                 + [(t, t) for t in (*_TYPES, "Autres")], "Ce que l'action touche")
        self._fails = QPushButton("ÉCHECS SEULEMENT")
        self._fails.setCheckable(True)
        self._fails.setFixedHeight(28)
        self._fails.setFont(_font(8, QFont.Weight.Bold))
        self._fails.setCursor(Qt.CursorShape.PointingHandCursor)
        self._fails.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.TEXT_MED}; "
            f"border: 1px solid {C.BORDER}; border-radius: 4px; padding: 0 10px; }}"
            f"QPushButton:hover {{ border-color: {C.BORDER_B}; color: {C.WHITE}; }}"
            f"QPushButton:checked {{ background: {C.BAD_BG}; color: {C.RED}; "
            f"border-color: {C.RED}; }}")
        self._search = QLineEdit()
        self._search.setPlaceholderText("Chercher un outil, un fichier, une commande…")
        self._search.setClearButtonEnabled(True)
        self._search.setFont(_font(9))
        self._search.setFixedHeight(28)
        self._search.setStyleSheet(
            f"QLineEdit {{ background: {C.INPUT}; color: {C.TEXT}; "
            f"border: 1px solid {C.BORDER}; border-radius: 4px; padding: 3px 8px; }}"
            f"QLineEdit:focus {{ border: 1px solid {C.PRI}; }}")
        for box in (self._period, self._source, self._type):
            box.currentIndexChanged.connect(self._refilter)
            row.addWidget(box)
        self._fails.toggled.connect(self._refilter)
        row.addWidget(self._fails)
        self._search.textChanged.connect(lambda _t: self._refilter_timer.start(150))
        row.addWidget(self._search, stretch=1)
        return row

    def _build_detail(self) -> QWidget:
        w = QFrame()
        w.setObjectName("JournalDetail")
        w.setStyleSheet(f"QFrame#JournalDetail {{ background: {C.PANEL}; "
                        f"border: 1px solid {C.BORDER}; border-radius: 8px; }}")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(6)
        self._d_tool = _caps(11, C.WHITE, spacing=1.6)
        lay.addWidget(self._d_tool)
        self._d_meta = _text_label(8, C.TEXT_MED)
        self._d_meta.setTextFormat(Qt.TextFormat.RichText)
        self._d_meta.setWordWrap(True)
        lay.addWidget(self._d_meta)

        def box(title: str) -> QPlainTextEdit:
            lay.addSpacing(4)
            cap = _caps(8, C.PRI, spacing=1.4)
            cap.setText(title)
            lay.addWidget(cap)
            t = QPlainTextEdit()
            t.setReadOnly(True)
            t.setFont(_mono(8))
            t.setStyleSheet(f"QPlainTextEdit {{ background: {C.INPUT}; color: {C.TEXT}; "
                            f"border: 1px solid {C.BORDER}; border-radius: 4px; "
                            f"padding: 4px; }}" + self._scroll_css)
            lay.addWidget(t, stretch=1)
            return t

        self._d_args = box("ARGUMENTS")
        self._d_result = box("RÉSULTAT")
        self._d_undo = self._button("↶  ANNULER CETTE ACTION", "", self._undo)
        lay.addSpacing(4)
        lay.addWidget(self._d_undo)
        self._d_why = _text_label(8, C.TEXT_DIM)
        self._d_why.setWordWrap(True)
        lay.addWidget(self._d_why)
        return w

    # ── Data ──
    def reload(self) -> None:
        """Read the journal again, on a worker thread."""
        if self._loading:
            return
        self._loading = True

        def work():
            try:
                rows = _prepare(journal.read())
            except Exception as e:                          # noqa: BLE001
                print(f"[Journal] ⚠️ Could not read: {e}")
                rows = []
            self._loaded.emit(rows)

        threading.Thread(target=work, daemon=True, name="journal-read").start()

    def _on_loaded(self, rows: list[dict]) -> None:
        self._loading = False
        self._all = rows
        self._undid = {int(e["undid"]) for e in rows if isinstance(e.get("undid"), int)}
        self._refilter()

    def _on_new(self, entry: dict) -> None:
        e = _prepare([dict(entry)])
        if not e:
            return
        self._all.append(e[0])
        if isinstance(entry.get("undid"), int):
            self._undid.add(int(entry["undid"]))
        if self.isVisible():
            self._refilter_timer.start()

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self._refilter()

    def _period_start(self) -> float:
        days = self._period.currentData()
        now = _dt.datetime.now()
        if days == 0:
            return now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        if days is None:
            first = min((e["_ts"] for e in self._all), default=now.timestamp() - 86400)
            return min(first, now.timestamp() - 3600)
        return (now - _dt.timedelta(days=days)).timestamp()

    def _refilter(self, *_a) -> None:
        self._top = undo.top_id()
        start = self._period_start()
        src, kind = self._source.currentData(), self._type.currentData()
        fails = self._fails.isChecked()
        words = _fold(self._search.text()).split()
        rows = [e for e in self._all
                if e["_ts"] >= start
                and (not src or e.get("source") == src)
                and (not kind or e["_type"] == kind)
                and (not fails or not e.get("ok", True))
                and all(w in e["_hay"] for w in words)]
        # Newest first. Times are to the second: within one second the line
        # written last must still come first, hence a stable sort, reversed.
        rows.sort(key=lambda e: e["_ts"])
        rows.reverse()
        keep = self._current
        self._rows = rows
        self._model.set_rows(rows)
        self._frise.set_data(rows, start, _dt.datetime.now().timestamp())
        n_fail = sum(1 for e in rows if not e.get("ok", True))
        self._count.setText(f"{len(rows)} ACTION{'S' if len(rows) != 1 else ''}"
                            + (f"  ·  {n_fail} ÉCHEC{'S' if n_fail != 1 else ''}" if n_fail else ""))
        if not self._all:
            self._empty.setText("Le journal est vide : rien n'a encore été fait.")
        elif not rows:
            self._empty.setText("Aucune action ne correspond à ces filtres.")
        else:
            self._empty.setText("")
        self._place_empty()
        if keep is not None and keep in rows:
            self._select(keep)
        else:
            self._show(None)

    def _place_empty(self) -> None:
        vp = self._list.viewport()
        self._empty.setGeometry(0, 0, vp.width(), min(vp.height(), 120))
        self._empty.setVisible(bool(self._empty.text()))

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._place_empty()
        if self._toast.isVisible():
            self._toast.place()

    # ── Selection and detail ──
    def _select(self, e: dict) -> None:
        try:
            i = self._rows.index(e)
        except ValueError:
            return
        idx = self._model.index(i)
        self._list.setCurrentIndex(idx)
        self._list.scrollTo(idx, QAbstractItemView.ScrollHint.EnsureVisible)
        self._show(e)

    def _pick(self, e: dict) -> None:
        self._select(e)

    def can_undo(self, e: dict) -> bool:
        """The ↶ of a row: its undo entry is the top of the stack, now."""
        u = e.get("undo")
        return isinstance(u, int) and u == self._top and u not in self._undid

    def _show(self, e: dict | None) -> None:
        self._current = e
        self._frise.selected = e
        self._frise.update()
        if e is None:
            self._d_tool.setText("—")
            self._d_meta.setText("Choisis une action dans la liste ou sur la frise.")
            self._d_args.setPlainText("")
            self._d_result.setPlainText("")
            self._d_undo.setEnabled(False)
            self._d_undo.setVisible(False)
            self._d_why.setText("")
            return
        when = _dt.datetime.fromtimestamp(e["_ts"]).strftime("%d/%m/%Y %H:%M:%S")
        src = str(e.get("source"))
        col = getattr(C, _SOURCE_COL.get(src, "TEXT_MED"))
        ok = e.get("ok", True)
        bits = [html.escape(when),
                f"<span style='color:{col}'>{html.escape(_SOURCE_NAME.get(src, src))}</span>",
                html.escape(e["_type"])]
        if isinstance(e.get("ms"), (int, float)):
            bits.append(f"{e['ms'] / 1000:.1f} s" if e["ms"] >= 1000 else f"{int(e['ms'])} ms")
        bits.append(f"<span style='color:{C.GREEN if ok else C.RED}'>"
                    f"{'réussi' if ok else 'échec'}</span>")
        if e.get("job"):
            bits.append(f"tâche « {html.escape(str(e['job']))} »")
        if isinstance(e.get("undid"), int):
            bits.append("a annulé l'action précédente")
        self._d_tool.setText(str(e.get("tool", "")).upper())
        self._d_meta.setText("  ·  ".join(bits))
        self._d_args.setPlainText(json.dumps(e.get("args") or {}, ensure_ascii=False, indent=2))
        self._d_result.setPlainText(str(e.get("result") or ""))
        u = e.get("undo")
        self._d_undo.setVisible(isinstance(u, int))
        self._d_undo.setEnabled(self.can_undo(e))
        if not isinstance(u, int):
            self._d_why.setText("")
        elif u in self._undid:
            self._d_why.setText("Déjà annulée.")
        elif self.can_undo(e):
            self._d_why.setText("C'est la dernière action réversible : l'annuler revient "
                                "à dire « annule » à Jarvis.")
        else:
            self._d_why.setText("Plus annulable d'ici : une action plus récente doit être "
                                "annulée avant, ou Jarvis a redémarré depuis (la pile "
                                "d'annulation repart vide à chaque lancement).")

    # ── Undo ──
    def _undo(self) -> None:
        e = self._current
        if e is None or not self.can_undo(e):
            return
        uid = int(e["undo"])
        self._d_undo.setEnabled(False)

        def work():
            msg = undo.undo_last(expect_id=uid)
            ok = msg.startswith("Undone")
            journal.record("ui", "undo", {"from": "journal"}, msg, ok=ok,
                           **({"undid": uid} if ok else {}))
            self._undone.emit(msg, ok)

        threading.Thread(target=work, daemon=True, name="journal-undo").start()

    def _on_undone(self, msg: str, ok: bool) -> None:
        self._top = undo.top_id()
        self.message.emit(f"SYS: Journal — {msg}")
        self._toast.show_message(html.escape(msg), C.GREEN if ok else C.ACC2, "journal")
        self._refilter()

    # ── Settings and export ──
    def _set_keep(self, _i: int) -> None:
        days = int(self._keep.currentData())
        from memory.config_manager import _patch_config
        _patch_config(journal_days=days)

        def work():
            journal.prune()
            self._pruned.emit()

        threading.Thread(target=work, daemon=True, name="journal-prune").start()
        self._toast.show_message(f"Le journal garde maintenant chaque action "
                                 f"<b>{html.escape(self._keep.currentText()[7:])}</b>.",
                                 C.PRI, "journal")

    def _export(self) -> None:
        from core.user_dirs import user_dir
        name = f"journal-jarvis-{_dt.date.today():%Y-%m-%d}.csv"
        path, chosen = QFileDialog.getSaveFileName(
            self, "Exporter le journal", str(user_dir("documents") / name),
            "CSV — tableur (*.csv);;JSON (*.json)")
        if path:
            self.export_to(Path(path), json_format=chosen.startswith("JSON")
                           or path.lower().endswith(".json"))

    def export_to(self, path: Path, json_format: bool = False) -> None:
        """Write the actions on screen (filters applied), oldest first."""
        rows = [_public(e) for e in reversed(self._rows)]
        try:
            if json_format:
                if path.suffix.lower() != ".json":
                    path = path.with_suffix(".json")
                journal.write_json(rows, path)
            else:
                if path.suffix.lower() != ".csv":
                    path = path.with_suffix(".csv")
                journal.write_csv(rows, path)
        except OSError as e:
            self._toast.show_message(html.escape(str(e)), C.RED, "journal")
            return
        self.message.emit(f"SYS: Journal — {len(rows)} actions exportées vers {path}")
        self._toast.show_message(f"{len(rows)} actions exportées vers "
                                 f"<b>{html.escape(path.name)}</b>.", C.PRI, "journal")

    def after_erase(self) -> None:
        """« Tout effacer » (#24) removed the journal folder."""
        self._all, self._undid, self._current = [], set(), None
        self._refilter()
