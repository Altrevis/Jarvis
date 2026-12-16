"""
ui_git.py — the GIT mode of the ÉDITEUR (idea #33): a visual Git client
beside the files, after the ergonomics of the graphical Git clients (its own
look and name).

    LEFT        GitSide — the branches (local, remote), tags and stashes.
                Double-click a branch: you are on it. Drag a branch onto
                another: merge or rebase. Right-click: everything else.
    CENTRE      GitView — the toolbar (FETCH, PULL, PUSH, BRANCHE, STASH, POP,
                ANNULER); the commit graph, one colour per lane, branches and
                tags on their commits; under it the diff of what was clicked,
                inline or side by side.
    RIGHT       the changes, not staged and staged — by file, or by block from
                the diff, as `git add -p` — the message with « ✦ RÉDIGER AVEC
                CLAUDE », RELIRE (offered, never imposed), VALIDER.
    CONFLICTS   a merge or a rebase that stops: three panes (ours, theirs, the
                result to edit); « ✦ PROPOSER » asks Claude, whose answer is
                shown as a diff, to apply or not.

Every git call runs on a thread (actions/git_client.py); answers come back
through a Qt signal. A destructive operation (abandon changes, delete a
branch, force a push, abort a merge, drop a stash) goes through a
confirmation bar first. Commits, branch changes and branch deletions go on
core/undo.py's stack (ANNULER here, or « annule » by voice). Every operation
is written in the journal (#50).

Loaded the first time the GIT mode opens, like ui_editor.py.
"""
from __future__ import annotations

import difflib
import os
import threading
import time
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QTextCursor, QTextFormat,
)
from PyQt6.QtWidgets import (
    QAbstractItemView, QAbstractScrollArea, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QPlainTextEdit, QPushButton, QSplitter, QStackedWidget, QTextEdit,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from actions import editor as api
from actions import git_client as gc
from core import journal, undo
from ui import C, _caps, _font, _mono, _text_label, qcol
from ui_editor import (
    _DiffSyntax, _primary_button, _scroll_css, _shrinkable, _small_button,
)

ROW_H = 24          # a line of the graph
LANE_W = 14         # a lane
MAX_LANES = 18      # wider graphs are cut (the text keeps its room)


def _lane_colours() -> list[QColor]:
    """One colour per lane, from the palette (read when painting: both themes)."""
    return [qcol(c) for c in (C.PRI, C.ACC2, C.GREEN, C.PURPLE, C.RED, C.ACC, C.TEXT_MED)]


def _when(ts: int) -> str:
    """'il y a 5 min', 'hier', '12 déc.', '12 déc. 2024'."""
    if not ts:
        return ""
    d = time.time() - ts
    if d < 60:
        return "à l'instant"
    if d < 3600:
        return f"il y a {int(d // 60)} min"
    if d < 86400:
        return f"il y a {int(d // 3600)} h"
    if d < 2 * 86400:
        return "hier"
    t = datetime.fromtimestamp(ts)
    months = "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()
    year = "" if t.year == datetime.now().year else f" {t.year}"
    return f"{t.day} {months[t.month - 1]}{year}"


# ── The graph ────────────────────────────────────────────────────────────────

class _Graph(QAbstractScrollArea):
    """The commits, one per line: the lanes on the left (gc.layout), the
    branches and tags as chips, the subject, the author, the date. Only the
    lines on view are painted, so a history of any length scrolls freely;
    near the end, need_more asks for the next page."""

    picked = pyqtSignal(object)            # the Commit clicked
    need_more = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.commits: list[gc.Commit] = []
        self.rows: list[gc.Row] = []
        self.remotes: set[str] = set()
        self.selected = ""
        self.head = ""
        self.more = False                  # another page exists
        self._hover = -1
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(f"QAbstractScrollArea {{ background: {C.INPUT}; border: none; }}"
                           + _scroll_css())
        self.verticalScrollBar().setSingleStep(ROW_H)

    def set_data(self, commits, rows, head: str, remotes: set[str], more: bool) -> None:
        self.commits, self.rows, self.head, self.remotes, self.more = commits, rows, head, remotes, more
        self._range()
        self.viewport().update()

    def append(self, commits, rows, more: bool) -> None:
        self.commits += commits
        self.rows += rows
        self.more = more
        self._range()
        self.viewport().update()

    def _range(self) -> None:
        sb = self.verticalScrollBar()
        sb.setRange(0, max(0, len(self.commits) * ROW_H - self.viewport().height()))
        sb.setPageStep(self.viewport().height())

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._range()

    def scrollContentsBy(self, dx: int, dy: int) -> None:
        self.viewport().update()
        sb = self.verticalScrollBar()
        if self.more and sb.value() >= sb.maximum() - 10 * ROW_H:
            self.more = False              # asked once; set again with the page
            self.need_more.emit()

    def select(self, sha: str, scroll: bool = True) -> None:
        self.selected = sha
        if scroll:
            i = self.index_of(sha)
            if i >= 0:
                sb = self.verticalScrollBar()
                y = i * ROW_H
                if not sb.value() <= y <= sb.value() + self.viewport().height() - ROW_H:
                    sb.setValue(y - self.viewport().height() // 3)
        self.viewport().update()

    def index_of(self, sha: str) -> int:
        for i, c in enumerate(self.commits):
            if c.sha == sha:
                return i
        return -1

    def _row_at(self, y: float) -> int:
        i = int((y + self.verticalScrollBar().value()) // ROW_H)
        return i if 0 <= i < len(self.commits) else -1

    def mousePressEvent(self, e) -> None:
        i = self._row_at(e.position().y())
        if i >= 0:
            self.selected = self.commits[i].sha
            self.viewport().update()
            self.picked.emit(self.commits[i])

    def mouseMoveEvent(self, e) -> None:
        i = self._row_at(e.position().y())
        if i != self._hover:
            self._hover = i
            self.viewport().update()

    def leaveEvent(self, e) -> None:
        self._hover = -1
        self.viewport().update()

    def keyPressEvent(self, e) -> None:
        step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(e.key())
        if step and self.commits:
            i = max(0, min(len(self.commits) - 1, self.index_of(self.selected) + step))
            self.select(self.commits[i].sha)
            self.picked.emit(self.commits[i])
            return
        super().keyPressEvent(e)

    # ── Painting ──
    def paintEvent(self, _e) -> None:
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.viewport().width(), self.viewport().height()
        p.fillRect(0, 0, w, h, qcol(C.INPUT))
        if not self.commits:
            p.setPen(qcol(C.TEXT_DIM))
            p.setFont(_font(9))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "Aucun commit pour l'instant.")
            return
        top = self.verticalScrollBar().value()
        first = top // ROW_H
        last = min(len(self.commits), (top + h) // ROW_H + 2)
        lanes = min(MAX_LANES, max((r.width for r in self.rows[first:last]), default=1))
        gx = 12 + lanes * LANE_W                       # where the text starts
        colours = _lane_colours()
        font, small = _font(9), _font(8)
        fm, fms = QFontMetricsF(font), QFontMetricsF(small)
        date_w, author_w = 92, min(150, max(80, w * 0.14))
        for i in range(first, last):
            c, r = self.commits[i], self.rows[i]
            y = i * ROW_H - top
            if c.sha == self.selected:
                p.fillRect(QRectF(0, y, w, ROW_H), qcol(C.PRI_GHO))
            elif i == self._hover:
                p.fillRect(QRectF(0, y, w, ROW_H), qcol(C.PANEL2))
            self._paint_lanes(p, r, y, colours)
            # The dot: a ring for HEAD, hollow for a merge.
            cx, cy = self._x(r.col), y + ROW_H / 2
            col = colours[r.col % len(colours)]
            if r.col < MAX_LANES:
                p.setPen(QPen(col, 2))
                p.setBrush(qcol(C.INPUT) if len(c.parents) > 1 else col)
                p.drawEllipse(QPointF(cx, cy), 4.2, 4.2)
                if c.sha == self.head:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(qcol(C.WHITE), 1.4))
                    p.drawEllipse(QPointF(cx, cy), 7, 7)
            # The chips, the subject, the author, the date.
            x = gx
            right = w - date_w - author_w - 12
            x = self._paint_chips(p, c, x, y, right, colours[r.col % len(colours)], fms, small)
            p.setFont(font)
            p.setPen(qcol(C.WHITE if c.sha == self.selected else C.TEXT))
            subject = fm.elidedText(c.subject, Qt.TextElideMode.ElideRight, max(20, right - x))
            p.drawText(QRectF(x, y, max(20, right - x), ROW_H),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, subject)
            p.setFont(small)
            p.setPen(qcol(C.TEXT_DIM))
            p.drawText(QRectF(w - date_w - author_w - 4, y, author_w - 6, ROW_H),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       fms.elidedText(c.author, Qt.TextElideMode.ElideRight, author_w - 8))
            p.drawText(QRectF(w - date_w - 4, y, date_w, ROW_H),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, _when(c.time))
        p.end()

    @staticmethod
    def _x(lane: int) -> float:
        return 12 + min(lane, MAX_LANES - 1) * LANE_W

    def _paint_lanes(self, p: QPainter, r: gc.Row, y: float, colours) -> None:
        mid, bottom = y + ROW_H / 2, y + ROW_H
        n = len(colours)

        def line(x1, y1, x2, y2, lane):
            p.setPen(QPen(colours[lane % n], 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            if x1 == x2:
                p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
            else:                                       # a soft bend between lanes
                path = QPainterPath(QPointF(x1, y1))
                ym = (y1 + y2) / 2
                path.cubicTo(QPointF(x1, ym), QPointF(x2, ym), QPointF(x2, y2))
                p.drawPath(path)

        for i in r.through:
            if i < MAX_LANES:
                line(self._x(i), y, self._x(i), bottom, i)
        for i in r.up:
            line(self._x(i), y, self._x(r.col), mid, i)
        for j in r.down:
            line(self._x(r.col), mid, self._x(j), bottom, j)

    def _paint_chips(self, p, c: gc.Commit, x, y, right, colour: QColor, fms, small) -> float:
        """Branches and tags on the commit: the one checked out filled, a
        remote one outlined, a tag with a diamond. At most 40 % of the room."""
        limit = x + max(80.0, (right - x) * 0.4)
        p.setFont(small)
        shown = 0
        for ref in c.refs:
            if ref.startswith("HEAD -> "):
                text, kind = ref[8:], "head"
            elif ref == "HEAD":
                text, kind = "HEAD", "head"
            elif ref.startswith("tag: "):
                text, kind = "◆ " + ref[5:], "tag"
            elif ref.split("/", 1)[0] in self.remotes:
                text, kind = ref, "remote"
            else:
                text, kind = ref, "local"
            tw = min(fms.horizontalAdvance(text) + 12, 170)
            if x + tw > limit and shown:
                rest = len(c.refs) - shown
                p.setPen(qcol(C.TEXT_DIM))
                p.drawText(QRectF(x, y, 30, ROW_H), Qt.AlignmentFlag.AlignVCenter, f"+{rest}")
                return x + 30
            rect = QRectF(x, y + 4, tw, ROW_H - 8)
            if kind == "head":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcol(C.PRI))
                fg = qcol(C.BG)
            elif kind == "local":
                p.setPen(QPen(colour, 1))
                p.setBrush(QColor(colour.red(), colour.green(), colour.blue(), 50))
                fg = qcol(C.WHITE)
            elif kind == "tag":
                p.setPen(QPen(qcol(C.ACC2), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                fg = qcol(C.ACC2)
            else:
                p.setPen(QPen(qcol(C.BORDER_B), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                fg = qcol(C.TEXT_MED)
            p.drawRoundedRect(rect, 4, 4)
            p.setPen(fg)
            p.drawText(rect.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter,
                       fms.elidedText(text, Qt.TextElideMode.ElideRight, tw - 10))
            x += tw + 4
            shown += 1
        return x + (6 if shown else 0)


# ── The diff ─────────────────────────────────────────────────────────────────

def _side_by_side(text: str) -> tuple[list, list, list]:
    """(left lines, right lines, the block of each line) of a diff: what was
    removed on the left, what was added on the right, facing each other."""
    left, right, block = [], [], []
    dels, adds = [], []
    ln = rn = 0
    hunk = -1
    started = in_hunk = False

    def flush():
        for i in range(max(len(dels), len(adds))):
            left.append(dels[i] if i < len(dels) else ("", "~"))
            right.append(adds[i] if i < len(adds) else ("", "~"))
            block.append(hunk)
        dels.clear()
        adds.clear()

    for line in text.split("\n"):
        if line.startswith(("diff --git", "diff --cc")):
            flush()
            started, in_hunk = True, False
            name = line.split(" b/", 1)[-1] if " b/" in line else line[10:]
            left.append((name, "f"))
            right.append((name, "f"))
            block.append(-1)
        elif line.startswith("@@"):
            flush()
            in_hunk = True
            hunk += 1
            try:
                a, b = line.split("@@")[1].split()[:2]
                ln, rn = abs(int(a.split(",")[0])), int(b.split(",")[0].lstrip("+"))
            except (IndexError, ValueError):
                pass
            left.append((line, "@"))
            right.append((line, "@"))
            block.append(hunk)
        elif not started:                           # a commit's header, its message
            left.append((line, "h"))
            right.append(("", "h"))
            block.append(-1)
        elif not in_hunk or line.startswith("\\"):
            continue
        elif line.startswith("-"):
            dels.append((f"{ln:>5}  {line[1:]}", "-"))
            ln += 1
        elif line.startswith("+"):
            adds.append((f"{rn:>5}  {line[1:]}", "+"))
            rn += 1
        else:
            flush()
            left.append((f"{ln:>5}  {line[1:]}", " "))
            right.append((f"{rn:>5}  {line[1:]}", " "))
            block.append(hunk)
            ln += 1
            rn += 1
    flush()
    return left, right, block


def _code_view() -> QPlainTextEdit:
    v = QPlainTextEdit()
    v.setReadOnly(True)
    v.setFont(_mono(9))
    v.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    v.setFrameShape(QFrame.Shape.NoFrame)
    v.setStyleSheet(f"QPlainTextEdit {{ background: {C.INPUT}; color: {C.TEXT}; border: none; "
                    f"selection-background-color: {C.PRI_GHO}; }}" + _scroll_css())
    return v


def _paint_kinds(view: QPlainTextEdit, kinds: list[str]) -> None:
    """Whole-line colours of a side of the side-by-side diff."""
    sels = []
    look = {"-": qcol(C.RED, 34), "+": qcol(C.GREEN, 34), "~": qcol(C.PANEL2),
            "@": qcol(C.PRI, 18), "f": qcol(C.PRI, 40)}
    doc = view.document()
    for n, k in enumerate(kinds):
        if k not in look:
            continue
        s = QTextEdit.ExtraSelection()
        s.format.setBackground(look[k])
        s.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        cur = QTextCursor(doc.findBlockByNumber(n))
        s.cursor = cur
        sels.append(s)
    view.setExtraSelections(sels)


class _Diff(QFrame):
    """What was clicked: a file's changes (with the buttons to stage, take
    back or abandon one block or the whole file) or a commit. Inline, or
    side by side."""

    def __init__(self):
        super().__init__()
        self.setObjectName("GitDiff")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QFrame#GitDiff {{ background: {C.PANEL}; border-top: 1px solid {C.BORDER}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 6)
        lay.setSpacing(4)
        head = QHBoxLayout()
        head.setSpacing(6)
        self.title = _shrinkable(_text_label(8, C.TEXT_MED))
        head.addWidget(self.title, 1)
        self._buttons = QHBoxLayout()
        self._buttons.setSpacing(6)
        head.addLayout(self._buttons)
        self.side_btn = _small_button("CÔTE À CÔTE", "Montrer l'avant et l'après face à face", h=22)
        self.side_btn.setCheckable(True)
        self.side_btn.toggled.connect(lambda _on: self._render())
        head.addWidget(self.side_btn)
        lay.addLayout(head)
        self.stack = QStackedWidget()
        self.inline = _code_view()
        self._syntax = _DiffSyntax(self.inline.document())
        self.stack.addWidget(self.inline)
        pair = QSplitter(Qt.Orientation.Horizontal)
        pair.setHandleWidth(1)
        self.left, self.right = _code_view(), _code_view()
        pair.addWidget(self.left)
        pair.addWidget(self.right)
        self.left.verticalScrollBar().valueChanged.connect(self.right.verticalScrollBar().setValue)
        self.right.verticalScrollBar().valueChanged.connect(self.left.verticalScrollBar().setValue)
        self.stack.addWidget(pair)
        lay.addWidget(self.stack, 1)
        self.text = ""
        self._blocks: list[int] = []           # side by side: the block of each line
        self._firsts: list[int] = []           # inline: the line of each block's header

    def show_text(self, title: str, text: str, buttons=(), keep_block: int = -1) -> None:
        """buttons: (label, tip, slot, colour)."""
        self.title.setText(title)
        self.title.setToolTip(title)
        self.text = text
        while self._buttons.count():
            w = self._buttons.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        for label, tip, slot, colour in buttons:
            b = _small_button(label, tip, colour, h=22)
            b.clicked.connect(slot)
            self._buttons.addWidget(b)
        self._firsts = [h.first for h in gc.split_diff(text)[1]]
        self._render()
        if keep_block >= 0 and self._firsts:
            self.goto_block(min(keep_block, len(self._firsts) - 1))

    def clear(self, note: str = "") -> None:
        self.show_text(note, "")

    def _render(self) -> None:
        side = self.side_btn.isChecked()
        self.stack.setCurrentIndex(1 if side else 0)
        if not side:
            self.inline.setPlainText(self.text)
            return
        left, right, self._blocks = _side_by_side(self.text)
        self.left.setPlainText("\n".join(t for t, _k in left))
        self.right.setPlainText("\n".join(t for t, _k in right))
        _paint_kinds(self.left, [k for _t, k in left])
        _paint_kinds(self.right, [k for _t, k in right])

    def block_at_cursor(self) -> int:
        """The block (hunk) the cursor is in — the first one if none."""
        if self.stack.currentIndex() == 1:
            n = self.left.textCursor().blockNumber()
            b = self._blocks[n] if n < len(self._blocks) else -1
            return max(b, 0)
        n = self.inline.textCursor().blockNumber()
        found = 0
        for i, first in enumerate(self._firsts):
            if first <= n:
                found = i
        return found

    def goto_block(self, i: int) -> None:
        if not 0 <= i < len(self._firsts):
            return
        cur = QTextCursor(self.inline.document().findBlockByNumber(self._firsts[i]))
        self.inline.setTextCursor(cur)
        self.inline.centerCursor()


# ── The changes and the commit ───────────────────────────────────────────────

_LETTER_COLOUR = {"M": "ACC2", "A": "GREEN", "D": "RED", "R": "PRI", "C": "PRI", "T": "ACC2",
                  "?": "GREEN", "!": "RED"}


class _Changes(QFrame):
    """The files changed: not staged, staged, in conflict; the message;
    ✦ RÉDIGER AVEC CLAUDE, RELIRE, VALIDER."""

    def __init__(self, view: "GitView"):
        super().__init__()
        self.view = view
        self.setObjectName("GitChanges")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QFrame#GitChanges {{ background: {C.PANEL}; border-left: 1px solid {C.BORDER}; }}")
        self.setMinimumWidth(230)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(5)
        self.conf_head, self.conf = self._section(lay, "CONFLITS", None)
        self.unst_head, self.unstaged = self._section(
            lay, "NON INDEXÉES", ("TOUT INDEXER", "Indexer tous les fichiers (git add -A)",
                                  lambda: view.stage_files(None)))
        self.st_head, self.staged = self._section(
            lay, "INDEXÉES", ("TOUT RETIRER", "Retirer tous les fichiers de l'index",
                              lambda: view.unstage_files(None)))
        msg = _caps(8, C.PRI, spacing=1.4)
        msg.setText("MESSAGE")
        lay.addWidget(msg)
        self.message = QPlainTextEdit()
        self.message.setPlaceholderText("Ce que fait ce commit…")
        self.message.setFont(_font(9))
        self.message.setFixedHeight(86)
        self.message.setStyleSheet(f"QPlainTextEdit {{ background: {C.INPUT}; color: {C.TEXT}; "
                                   f"border: 1px solid {C.BORDER}; border-radius: 4px; padding: 4px; }}"
                                   f"QPlainTextEdit:focus {{ border-color: {C.PRI_DIM}; }}")
        self.message.textChanged.connect(view.refresh_buttons)
        lay.addWidget(self.message)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.write_btn = _small_button("✦ RÉDIGER AVEC CLAUDE", "Claude lit ce qui est indexé et "
                                       "propose le message (Claude seulement)", C.PRI, h=24)
        self.write_btn.clicked.connect(view.write_message)
        self.review_btn = _small_button("RELIRE", "Claude relit ce qui est indexé avant le commit "
                                        "(facultatif)", h=24)
        self.review_btn.clicked.connect(view.review)
        row.addWidget(self.write_btn, 1)
        row.addWidget(self.review_btn)
        lay.addLayout(row)
        self.cost = _text_label(7, C.TEXT_DIM)
        self.cost.setWordWrap(True)
        lay.addWidget(self.cost)
        self.commit_btn = _primary_button("VALIDER (COMMIT)", h=30)
        self.commit_btn.clicked.connect(view.commit)
        lay.addWidget(self.commit_btn)

    def _section(self, lay, title: str, button) -> tuple[QWidget, QListWidget]:
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 2, 0, 0)
        hl.setSpacing(6)
        t = _caps(8, C.PRI, spacing=1.4)
        t.setText(title)
        hl.addWidget(t, 1)
        head.title = t
        if button:
            b = _small_button(button[0], button[1], h=22)
            b.clicked.connect(button[2])
            hl.addWidget(b)
        lay.addWidget(head)
        lst = QListWidget()
        lst.setFont(_font(8))
        lst.setFrameShape(QFrame.Shape.NoFrame)
        lst.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        lst.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        lst.setStyleSheet(f"QListWidget {{ background: {C.INPUT}; color: {C.TEXT}; "
                          f"border: 1px solid {C.BORDER}; border-radius: 4px; }}"
                          f"QListWidget::item {{ padding: 2px 4px; }}"
                          f"QListWidget::item:selected {{ background: {C.PRI_GHO}; color: {C.WHITE}; }}"
                          + _scroll_css())
        lst.itemClicked.connect(lambda item, l=lst: self._clicked(l, item))
        lst.itemDoubleClicked.connect(lambda item, l=lst: self._double(l, item))
        lst.customContextMenuRequested.connect(lambda pos, l=lst: self._menu(l, pos))
        lay.addWidget(lst, 1)
        return head, lst

    def fill(self, st: gc.Status) -> None:
        keep = {id(l): {i.data(Qt.ItemDataRole.UserRole).path for i in l.selectedItems()}
                for l in (self.unstaged, self.staged, self.conf)}
        groups = ((self.conf, [c for c in st.changes if c.kind == "conflict"], "!"),
                  (self.unstaged, [c for c in st.changes if c.unstaged], "y"),
                  (self.staged, [c for c in st.changes if c.staged], "x"))
        for lst, items, which in groups:
            lst.clear()
            for c in items:
                letter = "!" if which == "!" else ("?" if c.kind == "untracked" else
                                                   (c.x if which == "x" else c.y))
                shown = f"{letter}   {c.path}" + (f"   ← {c.orig}" if c.orig and which == "x" else "")
                it = QListWidgetItem(shown)
                it.setData(Qt.ItemDataRole.UserRole, c)
                it.setForeground(qcol(getattr(C, _LETTER_COLOUR.get(letter, "TEXT"))))
                it.setToolTip(c.path)
                lst.addItem(it)
                if c.path in keep[id(lst)]:
                    it.setSelected(True)
        n_conf = len(groups[0][1])
        self.conf_head.setVisible(bool(n_conf))
        self.conf.setVisible(bool(n_conf))
        self.conf_head.title.setText(f"CONFLITS ({n_conf})")
        self.unst_head.title.setText(f"NON INDEXÉES ({len(groups[1][1])})")
        self.st_head.title.setText(f"INDEXÉES ({len(groups[2][1])})")

    def picked(self, lst: QListWidget) -> list[gc.Change]:
        return [i.data(Qt.ItemDataRole.UserRole) for i in lst.selectedItems()]

    def _clicked(self, lst: QListWidget, item: QListWidgetItem) -> None:
        for other in (self.unstaged, self.staged, self.conf):
            if other is not lst:
                other.clearSelection()
        c = item.data(Qt.ItemDataRole.UserRole)
        if lst is self.conf:
            self.view.open_conflict(c)
        else:
            self.view.show_change(c, staged=lst is self.staged)

    def _double(self, lst: QListWidget, item: QListWidgetItem) -> None:
        c = item.data(Qt.ItemDataRole.UserRole)
        if lst is self.unstaged:
            self.view.stage_files([c])
        elif lst is self.staged:
            self.view.unstage_files([c])

    def _menu(self, lst: QListWidget, pos) -> None:
        item = lst.itemAt(pos)
        if item is None:
            return
        if not item.isSelected():
            lst.clearSelection()
            item.setSelected(True)
        changes = self.picked(lst)
        m = QMenu(self)
        if lst is self.unstaged:
            m.addAction("Indexer", lambda: self.view.stage_files(changes))
            m.addAction("Abandonner les modifications…", lambda: self.view.discard_files(changes))
        elif lst is self.staged:
            m.addAction("Retirer de l'index", lambda: self.view.unstage_files(changes))
        else:
            m.addAction("Résoudre…", lambda: self.view.open_conflict(changes[0]))
        if len(changes) == 1:
            m.addAction("Ouvrir le fichier", lambda: self.view.open_file(changes[0].path))
        m.exec(lst.viewport().mapToGlobal(pos))


# ── The bar that asks first ─────────────────────────────────────────────────

class _Ask(QFrame):
    """Above the graph: a question before a destructive operation (a red
    button), or a name to type (a new branch)."""

    def __init__(self):
        super().__init__()
        self.setObjectName("GitAsk")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(8)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setFont(_font(9))
        lay.addWidget(self.text, 1)
        self.field = QLineEdit()
        self.field.setFont(_font(9))
        self.field.setFixedWidth(220)
        self.field.setStyleSheet(f"QLineEdit {{ background: {C.INPUT}; color: {C.TEXT}; "
                                 f"border: 1px solid {C.BORDER}; border-radius: 4px; padding: 3px 6px; }}")
        self.field.returnPressed.connect(self._yes)
        lay.addWidget(self.field)
        self.yes = QPushButton()
        self.yes.setCursor(Qt.CursorShape.PointingHandCursor)
        self.yes.setFixedHeight(26)
        self.yes.clicked.connect(self._yes)
        lay.addWidget(self.yes)
        self.no = _small_button("ANNULER", "Ne rien faire", h=26)
        self.no.clicked.connect(self.hide)
        lay.addWidget(self.no)
        self._fn = None
        self.hide()

    def ask(self, text: str, yes: str, fn, danger: bool = True, field: str | None = None) -> None:
        """fn() — or fn(name) when `field` is given (its placeholder)."""
        colour = C.RED if danger else C.PRI
        self.setStyleSheet(f"QFrame#GitAsk {{ background: {C.BAD_BG if danger else C.PANEL2}; "
                           f"border-bottom: 1px solid {colour}; }}"
                           f"QLabel {{ color: {C.TEXT}; background: transparent; }}")
        self.yes.setText(yes)
        self.yes.setStyleSheet(f"QPushButton {{ background: {colour}; color: {C.BG}; border: none; "
                               f"border-radius: 4px; padding: 0 14px; font-weight: bold; }}"
                               f"QPushButton:hover {{ background: {C.WHITE}; }}")
        self.text.setText(text)
        self.field.setVisible(field is not None)
        self.field.clear()
        self.field.setPlaceholderText(field or "")
        self._fn = fn
        self.show()
        (self.field if field is not None else self.no).setFocus()

    def _yes(self) -> None:
        fn, wants = self._fn, self.field.isVisible()
        if wants and not self.field.text().strip():
            return
        self.hide()
        if fn is not None:
            fn(self.field.text().strip()) if wants else fn()


# ── Conflicts ────────────────────────────────────────────────────────────────

class _Conflict(QFrame):
    """One file in conflict: ours, theirs, and the result to edit (the file
    with git's markers at first). ✦ PROPOSER asks Claude for the whole file
    resolved, shown as a diff against the result: APPLIQUER or not."""

    def __init__(self, view: "GitView"):
        super().__init__()
        self.view = view
        self.path = ""
        self.setObjectName("GitConflict")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QFrame#GitConflict {{ background: {C.PANEL}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(6)
        head = QHBoxLayout()
        self.title = _shrinkable(_caps(8, C.RED, spacing=1.2))
        head.addWidget(self.title, 1)
        for label, tip, slot, colour in (
                ("PRENDRE LA NÔTRE", "Le résultat devient la version de la branche courante",
                 lambda: self._take(self.ours), ""),
                ("PRENDRE LA LEUR", "Le résultat devient la version de l'autre branche",
                 lambda: self._take(self.theirs), ""),
                ("✦ PROPOSER", "Claude propose le fichier résolu (montré en diff avant tout)",
                 lambda: view.propose(self.path), C.PRI),
                ("MARQUER RÉSOLU", "Enregistrer le résultat et l'indexer",
                 lambda: view.resolve(self.path, self.result.toPlainText()), C.GREEN),
                ("RETOUR", "Revenir au graphe", view.show_graph, "")):
            b = _small_button(label, tip, colour, h=24)
            b.clicked.connect(slot)
            head.addWidget(b)
        lay.addLayout(head)
        panes = QSplitter(Qt.Orientation.Horizontal)
        panes.setHandleWidth(4)
        self.ours_v, self.theirs_v = _code_view(), _code_view()
        self.result = _code_view()
        self.result.setReadOnly(False)
        for v, label in ((self.ours_v, "LA NÔTRE (branche courante)"),
                         (self.theirs_v, "LA LEUR (ce qui arrive)"), (self.result, "RÉSULTAT")):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(3)
            t = _caps(7, C.TEXT_MED, spacing=1.2)
            t.setText(label)
            bl.addWidget(t)
            bl.addWidget(v, 1)
            panes.addWidget(box)
        lay.addWidget(panes, 1)
        # Claude's proposal, as a diff against the result.
        self.proposal = QFrame()
        pl = QVBoxLayout(self.proposal)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(4)
        prow = QHBoxLayout()
        self.prop_title = _shrinkable(_text_label(8, C.PRI))
        prow.addWidget(self.prop_title, 1)
        apply_b = _small_button("✓ APPLIQUER", "Mettre la proposition dans le résultat (encore "
                                "modifiable, rien n'est enregistré)", C.GREEN, h=24)
        apply_b.clicked.connect(self._apply)
        drop_b = _small_button("REJETER", "Oublier la proposition", h=24)
        drop_b.clicked.connect(self.proposal.hide)
        prow.addWidget(apply_b)
        prow.addWidget(drop_b)
        pl.addLayout(prow)
        self.prop_view = _code_view()
        self.prop_view.setFixedHeight(200)
        _DiffSyntax(self.prop_view.document())
        pl.addWidget(self.prop_view)
        self.proposal.hide()
        lay.addWidget(self.proposal)
        self.ours = self.theirs = self._proposed = ""

    def load(self, path: str, ours: str, theirs: str, now: str) -> None:
        self.path, self.ours, self.theirs = path, ours, theirs
        self.title.setText(f"CONFLIT · {path}")
        self.ours_v.setPlainText(ours)
        self.theirs_v.setPlainText(theirs)
        self.result.setPlainText(now)
        self.proposal.hide()

    def _take(self, text: str) -> None:
        cur = self.result.textCursor()                  # one step, undone with Ctrl+Z
        cur.select(QTextCursor.SelectionType.Document)
        cur.insertText(text)

    def show_proposal(self, text: str, cost: str) -> None:
        self._proposed = text
        now = self.result.toPlainText()
        d = "".join(difflib.unified_diff(now.splitlines(True), text.splitlines(True),
                                         "résultat", "proposition", n=2))
        self.prop_title.setText(f"Proposition de Claude · {cost}")
        self.prop_view.setPlainText(d or "(la proposition est identique au résultat)")
        self.proposal.show()

    def _apply(self) -> None:
        self._take(self._proposed)
        self.proposal.hide()


# ── The left column ──────────────────────────────────────────────────────────

class _RefTree(QTreeWidget):
    """The tree of the refs, where a branch can be dragged onto another."""

    dropped = pyqtSignal(object, object)          # Ref dragged, Ref under it

    def __init__(self):
        super().__init__()
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)

    @staticmethod
    def _ref(item) -> gc.Ref | None:
        data = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        return data if isinstance(data, gc.Ref) and data.kind in ("local", "remote") else None

    def dragMoveEvent(self, e) -> None:
        src, dst = self._ref(self.currentItem()), self._ref(self.itemAt(e.position().toPoint()))
        if src and dst and src.name != dst.name:
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e) -> None:
        # Nothing moves in the tree: the drop only asks what to do.
        src, dst = self._ref(self.currentItem()), self._ref(self.itemAt(e.position().toPoint()))
        e.setDropAction(Qt.DropAction.IgnoreAction)
        e.accept()
        if src and dst and src.name != dst.name:
            self.dropped.emit(src, dst)


class GitSide(QWidget):
    """Branches (local, remote by remote), tags, stashes. A click shows the
    commit; a double-click checks the branch out; right-click for the rest."""

    def __init__(self, view: "GitView"):
        super().__init__()
        self.view = view
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)
        self.repo_lbl = _text_label(8, C.TEXT_MED)
        self.repo_lbl.setWordWrap(True)
        lay.addWidget(self.repo_lbl)
        self.tree = _RefTree()
        self.tree.setHeaderHidden(True)
        self.tree.setFont(_font(9))
        self.tree.setFrameShape(QFrame.Shape.NoFrame)
        self.tree.setIndentation(12)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.setStyleSheet(f"QTreeWidget {{ background: transparent; color: {C.TEXT}; border: none; }}"
                                f"QTreeWidget::item {{ padding: 2px 0; }}"
                                f"QTreeWidget::item:selected {{ background: {C.PRI_GHO}; color: {C.WHITE}; }}"
                                f"QTreeWidget::item:hover {{ background: {C.PANEL2}; }}" + _scroll_css())
        self.tree.itemClicked.connect(self._clicked)
        self.tree.itemDoubleClicked.connect(self._double)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.dropped.connect(view.dropped)
        lay.addWidget(self.tree, 1)
        self._open: dict[str, bool] = {}

    def fill(self, repo: str, refs: list[gc.Ref], stashes: list[tuple]) -> None:
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            self._open[it.text(0).split(" (")[0]] = it.isExpanded()
        self.tree.clear()
        self.repo_lbl.setText(f"Dépôt : {Path(repo).name}" if repo else "")

        def group(title: str, n: int, default: bool) -> QTreeWidgetItem:
            g = QTreeWidgetItem([f"{title} ({n})"])
            g.setFont(0, _font(8, QFont.Weight.Bold))
            g.setForeground(0, qcol(C.PRI))
            g.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.tree.addTopLevelItem(g)
            g.setExpanded(self._open.get(title, default))
            return g

        def leaf(parent, text: str, data, colour: str = "", tip: str = "") -> QTreeWidgetItem:
            it = QTreeWidgetItem([text])
            it.setData(0, Qt.ItemDataRole.UserRole, data)
            if colour:
                it.setForeground(0, qcol(colour))
            it.setToolTip(0, tip or text)
            flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            if isinstance(data, gc.Ref) and data.kind in ("local", "remote"):
                flags |= Qt.ItemFlag.ItemIsDragEnabled | Qt.ItemFlag.ItemIsDropEnabled
            it.setFlags(flags)
            parent.addChild(it)
            return it

        local = [r for r in refs if r.kind == "local"]
        g = group("BRANCHES", len(local), True)
        for r in local:
            it = leaf(g, ("● " if r.head else "   ") + r.name, r, C.PRI if r.head else "",
                      f"{r.name}" + (f" — suit {r.upstream}" if r.upstream else "") +
                      ("\n(la branche courante)" if r.head else "\nDouble-clic : passer dessus"))
            if r.head:
                it.setFont(0, _font(9, QFont.Weight.Bold))
        remote = [r for r in refs if r.kind == "remote"]
        g = group("DISTANTES", len(remote), True)
        by_remote: dict[str, QTreeWidgetItem] = {}
        for r in remote:
            name, _, rest = r.name.partition("/")
            if name not in by_remote:
                sub = QTreeWidgetItem([name])
                sub.setForeground(0, qcol(C.TEXT_MED))
                sub.setFlags(Qt.ItemFlag.ItemIsEnabled)
                g.addChild(sub)
                sub.setExpanded(True)
                by_remote[name] = sub
            leaf(by_remote[name], rest, r, C.TEXT_MED, f"{r.name}\nDouble-clic : une branche locale qui la suit")
        tags = [r for r in refs if r.kind == "tag"]
        g = group("ÉTIQUETTES", len(tags), False)
        for r in tags:
            leaf(g, "◆ " + r.name, r, C.ACC2)
        g = group("REMISES", len(stashes), True)
        for ref, sha, msg in stashes:
            leaf(g, f"{ref} · {msg}", ("stash", ref, sha), C.TEXT_MED,
                 f"{ref}\n{msg}\nDouble-clic : la reprendre (pop)")

    def _clicked(self, item, _col) -> None:
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(data, gc.Ref):
            self.view.show_commit_sha(data.sha)
        elif isinstance(data, tuple):
            self.view.show_stash(data[1], data[2])

    def _double(self, item, _col) -> None:
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(data, gc.Ref) and not data.head:
            self.view.switch_to(data)
        elif isinstance(data, tuple):
            self.view.stash_pop(data[1])

    def _menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        data = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        v = self.view
        head = v.status.branch if v.status else ""
        m = QMenu(self)
        if isinstance(data, gc.Ref):
            if data.kind == "local":
                if not data.head:
                    m.addAction("Passer sur cette branche", lambda: v.switch_to(data))
                    if head:
                        m.addAction(f"Fusionner dans {head}", lambda: v.merge(data.name))
                        m.addAction(f"Rebaser {head} sur {data.name}", lambda: v.rebase(data.name))
                m.addAction("Nouvelle branche depuis ici…", lambda: v.new_branch(data.name))
                if not data.head:
                    m.addSeparator()
                    m.addAction("Supprimer la branche…", lambda: v.delete_branch(data.name))
            elif data.kind == "remote":
                m.addAction("Passer dessus (branche locale qui la suit)", lambda: v.switch_to(data))
                if head:
                    m.addAction(f"Fusionner dans {head}", lambda: v.merge(data.name))
                    m.addAction(f"Rebaser {head} sur {data.name}", lambda: v.rebase(data.name))
                m.addAction("Nouvelle branche depuis ici…", lambda: v.new_branch(data.name))
            else:
                m.addAction("Aller sur ce commit (hors branche)", lambda: v.switch_to(data))
                m.addAction("Nouvelle branche depuis ici…", lambda: v.new_branch(data.name))
        elif isinstance(data, tuple):
            m.addAction("Reprendre (pop)", lambda: v.stash_pop(data[1]))
            m.addAction("Voir", lambda: v.show_stash(data[1], data[2]))
            m.addSeparator()
            m.addAction("Supprimer la remise…", lambda: v.stash_drop(data[1]))
        else:
            return
        m.exec(self.tree.viewport().mapToGlobal(pos))


# ── The page ─────────────────────────────────────────────────────────────────

class GitView(QFrame):
    """The centre of the GIT mode, and the owner of everything Git on the
    page: the side (GitSide) and the conflict view call it."""

    _ran = pyqtSignal(object, object, object, object)    # then, fail, result, error

    def __init__(self, page):
        super().__init__()
        self.page = page                       # the EditorPage: folder, toast, open_path
        self.repo = ""
        self.status: gc.Status | None = None
        self._refs: list[gc.Ref] = []
        self._lanes: list = []
        self._sig: tuple = ()
        self._loading = self._again = False
        self._polling = False
        self._busy = 0                         # operations under way
        self._shown: tuple = ()                # what the diff shows, to show it again
        self._keep_block = -1                  # the block the cursor was on, kept across a reload
        self._undo_ids: list[int] = []         # ours, on core/undo.py's stack
        self.load_seconds = 0.0                # the last full read (status, refs, log, layout)
        self._ran.connect(self._on_ran)
        self.side = GitSide(self)

        self.setObjectName("GitView")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QFrame#GitView {{ background: {C.INPUT}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.ask = _Ask()
        lay.addWidget(self.ask)
        lay.addWidget(self._build_bar())
        self.banner = QFrame()                 # a merge or rebase under way
        self.banner.setObjectName("GitBanner")
        self.banner.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.banner.setStyleSheet(f"QFrame#GitBanner {{ background: {C.WARN_BG}; "
                                  f"border-bottom: 1px solid {C.ACC2}; }}")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(10, 5, 10, 5)
        self.banner_text = _text_label(9, C.TEXT)
        self.banner_text.setWordWrap(True)
        bl.addWidget(self.banner_text, 1)
        go = _small_button("CONTINUER", "Une fois les conflits résolus : valider la fusion, ou "
                           "l'étape suivante du rebase", C.GREEN, h=24)
        go.clicked.connect(self.proceed)
        stop = _small_button("ABANDONNER…", "Revenir à l'état d'avant la fusion ou le rebase", C.RED, h=24)
        stop.clicked.connect(self.abort)
        bl.addWidget(go)
        bl.addWidget(stop)
        self.banner.hide()
        lay.addWidget(self.banner)

        self.body = QStackedWidget()
        # 0: nothing to show (no folder, not a repository)
        empty = QWidget()
        el = QVBoxLayout(empty)
        el.addStretch(1)
        self.empty_text = _text_label(10, C.TEXT_DIM)
        self.empty_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_text.setWordWrap(True)
        el.addWidget(self.empty_text)
        self.init_btn = _primary_button("INITIALISER UN DÉPÔT ICI", h=32)
        self.init_btn.clicked.connect(self.init_repo)
        el.addWidget(self.init_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        el.addStretch(2)
        self.body.addWidget(empty)
        # 1: the graph and the diff | the changes
        main = QSplitter(Qt.Orientation.Horizontal)
        main.setHandleWidth(1)
        self.centre = QStackedWidget()
        gd = QSplitter(Qt.Orientation.Vertical)
        gd.setHandleWidth(1)
        self.graph = _Graph()
        self.graph.picked.connect(self.show_commit)
        self.graph.need_more.connect(self._more)
        self.diff = _Diff()
        self.diff.clear("Clique un commit, une branche ou un fichier pour voir ses changements.")
        gd.addWidget(self.graph)
        gd.addWidget(self.diff)
        gd.setSizes([420, 320])
        self.centre.addWidget(gd)
        self.conflict = _Conflict(self)
        self.centre.addWidget(self.conflict)
        main.addWidget(self.centre)
        self.changes = _Changes(self)
        main.addWidget(self.changes)
        main.setStretchFactor(0, 1)
        main.setSizes([760, 300])
        self.body.addWidget(main)
        lay.addWidget(self.body, 1)
        self.note = _shrinkable(_text_label(8, C.TEXT_DIM))     # the last result
        note_box = QFrame()
        note_box.setObjectName("GitNote")
        note_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        note_box.setStyleSheet(f"QFrame#GitNote {{ background: {C.PANEL}; border-top: 1px solid {C.BORDER}; }}")
        nl = QHBoxLayout(note_box)
        nl.setContentsMargins(10, 3, 10, 3)
        nl.addWidget(self.note, 1)
        lay.addWidget(note_box)

        self._timer = QTimer(self)             # the repository changed outside? (terminal, editor)
        self._timer.setInterval(3000)
        self._timer.timeout.connect(self._poll)
        self.refresh_buttons()

    # ── The toolbar ──
    def _build_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("GitBar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bar.setStyleSheet(f"QFrame#GitBar {{ background: {C.DARK}; border-bottom: 1px solid {C.BORDER}; }}")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(10, 5, 10, 5)
        lay.setSpacing(6)
        t = _caps(9, C.PRI, spacing=1.6)
        t.setText("GIT")
        lay.addWidget(t)
        lay.addSpacing(6)
        self.btn: dict[str, QPushButton] = {}
        for key, label, tip, slot in (
                ("fetch", "FETCH", "Lire les nouveautés du dépôt distant (sans rien changer ici)", self.fetch),
                ("pull", "PULL", "Récupérer et intégrer les commits du distant", self.pull),
                ("push", "PUSH", "Envoyer tes commits au distant", self.push),
                (None, None, None, None),
                ("branch", "BRANCHE", "Nouvelle branche depuis le commit courant", lambda: self.new_branch("")),
                ("stash", "STASH", "Mettre de côté les modifications en cours", self.stash),
                ("pop", "POP", "Reprendre la dernière remise", lambda: self.stash_pop("stash@{0}")),
                (None, None, None, None),
                ("undo", "↶ ANNULER", "", self.undo_last)):
            if key is None:
                sep = QFrame()
                sep.setFixedSize(1, 18)
                sep.setStyleSheet(f"background: {C.BORDER};")
                lay.addWidget(sep)
                continue
            b = _small_button(label, tip, h=24)
            b.clicked.connect(slot)
            self.btn[key] = b
            lay.addWidget(b)
        self.state = _shrinkable(_text_label(8, C.TEXT_MED))
        lay.addWidget(self.state, 1)
        again = _small_button("↻", "Relire le dépôt", h=24)
        again.clicked.connect(self.reload)
        lay.addWidget(again)
        return bar

    # ── Threads ──
    def _bg(self, fn, then, *args, fail=None) -> None:
        def work():
            try:
                res, err = fn(*args), None
            except Exception as e:             # noqa: BLE001 — shown, never raised in Qt
                res, err = None, e
            self._ran.emit(then, fail, res, err)
        threading.Thread(target=work, daemon=True, name="git").start()

    def _on_ran(self, then, fail, res, err) -> None:
        if err is not None:
            (fail or self._failed)(err)
        elif then is not None:
            then(res)

    def _failed(self, err: Exception) -> None:
        self.say(str(err), C.RED, getattr(err, "detail", ""))

    def say(self, text: str, colour: str = "", detail: str = "") -> None:
        self.note.setText(text)
        self.note.setToolTip(detail or text)
        self.note.setStyleSheet(f"color: {colour or C.TEXT_DIM}; background: transparent;")

    # ── The folder, the repository ──
    def set_folder(self, folder: str) -> None:
        self.repo, self.status = "", None
        self._sig = ()
        if not folder:
            self._empty("Ouvre un dossier pour voir son dépôt Git.", False)
            return
        self._empty("Lecture du dépôt…", False)
        self._bg(gc.root_of, lambda root: self._rooted(folder, root), folder)

    def _rooted(self, folder: str, root: str) -> None:
        if folder != self.page.folder:
            return                              # another folder since
        if not root:
            self._empty(f"« {Path(folder).name} » n'est pas un dépôt Git.", True)
            self.side.fill("", [], [])
            return
        self.repo = root
        self.reload()

    def _empty(self, text: str, offer_init: bool) -> None:
        self.empty_text.setText(text)
        self.init_btn.setVisible(offer_init)
        self.body.setCurrentIndex(0)
        self.refresh_buttons()

    def init_repo(self) -> None:
        folder = self.page.folder

        def work():
            gc.run(folder, "init")
            return f"Dépôt Git créé dans {Path(folder).name}", None

        self._op("init", work, after=lambda: self.set_folder(folder))

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self._timer.start()
        if self.repo:
            self._poll()

    def hideEvent(self, e) -> None:
        super().hideEvent(e)
        self._timer.stop()

    def reload(self) -> None:
        if not self.repo:
            self.set_folder(self.page.folder)
            return
        if self._loading:
            self._again = True
            return
        self._loading = True
        repo = self.repo

        def work():
            t0 = time.monotonic()
            st = gc.status(repo)
            refs, stashes = gc.refs(repo), gc.stashes(repo)
            commits = gc.log(repo, 0, gc.PAGE)
            rows, lanes = gc.layout(commits)
            return repo, st, refs, stashes, commits, rows, lanes, gc.signature(repo), time.monotonic() - t0

        self._bg(work, self._loaded, fail=self._load_failed)

    def _load_failed(self, err: Exception) -> None:
        self._loading = False
        self._failed(err)

    def _loaded(self, res) -> None:
        self._loading = False
        repo, st, refs, stashes, commits, rows, lanes, sig, took = res
        if repo != self.repo:
            return
        self.status, self._refs, self._lanes, self._sig = st, refs, lanes, sig
        self.load_seconds = took
        remotes = {r.name.split("/", 1)[0] for r in refs if r.kind == "remote"}
        self.graph.set_data(commits, rows, st.head, remotes, len(commits) == gc.PAGE)
        if not self.graph.selected and st.head:
            self.graph.select(st.head, scroll=False)
        self.side.fill(repo, refs, stashes)
        self._fill_status(st)
        self.body.setCurrentIndex(1)
        self._show_again()
        if self._again:
            self._again = False
            self.reload()

    def _fill_status(self, st: gc.Status) -> None:
        self.changes.fill(st)
        where = st.branch or f"HEAD détaché ({st.head[:7]})"
        parts = [where]
        if st.upstream:
            parts.append(f"↑{st.ahead} ↓{st.behind} avec {st.upstream}")
        elif st.branch:
            parts.append("pas de branche distante")
        n = len(st.changes)
        parts.append(f"{n} fichier{'s' if n > 1 else ''} modifié{'s' if n > 1 else ''}" if n
                     else "rien à valider")
        self.state.setText("  ·  ".join(parts))
        self.state.setToolTip(self.state.text())
        if st.state:
            what = {"merge": "Fusion en cours", "rebase": "Rebase en cours",
                    "cherry-pick": "Cherry-pick en cours", "revert": "Revert en cours"}[st.state]
            c = len(st.conflicts)
            self.banner_text.setText(f"{what} : " + (f"{c} conflit{'s' if c > 1 else ''} à résoudre "
                                                     f"(colonne de droite)." if c else
                                                     "les conflits sont résolus — CONTINUER pour finir."))
            self.banner.show()
        else:
            self.banner.hide()
        self.refresh_buttons()

    def _poll(self) -> None:
        """Every 3 s while on view: the whole history again if a ref, HEAD or
        the index moved (a commit in the terminal…); else the files only."""
        if not self.repo or self._loading or self._polling or self._busy:
            return
        try:
            sig = gc.signature(self.repo)
        except gc.GitError:
            return
        if sig != self._sig:
            self.reload()
            return
        self._polling = True
        repo = self.repo

        def done(st):
            self._polling = False
            if repo == self.repo and self.status is not None and st.changes != self.status.changes:
                self.status = st
                self._fill_status(st)
                if self._shown and self._shown[0] == "file":
                    self._show_again()

        def fail(_e):
            self._polling = False

        self._bg(gc.status, done, repo, fail=fail)

    def _more(self) -> None:
        repo, skip, lanes = self.repo, len(self.graph.commits), self._lanes

        def work():
            commits = gc.log(repo, skip, gc.PAGE)
            rows, new_lanes = gc.layout(commits, lanes)
            return repo, commits, rows, new_lanes

        def then(res):
            r, commits, rows, new_lanes = res
            if r == self.repo and len(self.graph.commits) == skip:
                self._lanes = new_lanes
                self.graph.append(commits, rows, len(commits) == gc.PAGE)

        self._bg(work, then)

    def refresh_buttons(self) -> None:
        st = self.status
        ready = bool(self.repo and st) and not self._busy
        for key in ("fetch", "pull", "push", "branch", "stash", "pop"):
            self.btn[key].setEnabled(ready)
        if st is not None:
            self.btn["push"].setText(f"PUSH ↑{st.ahead}" if st.ahead else "PUSH")
            self.btn["pull"].setText(f"PULL ↓{st.behind}" if st.behind else "PULL")
        top = undo.top_id()
        mine = bool(self._undo_ids) and top == self._undo_ids[-1]
        self.btn["undo"].setEnabled(mine and not self._busy)
        self.btn["undo"].setToolTip(f"Annuler : {undo.peek()}" if mine else
                                    "Rien à annuler ici (commit, changement ou suppression de "
                                    "branche faits depuis cette page).")
        staged = bool(st and any(c.staged for c in st.changes))
        has_msg = bool(self.changes.message.toPlainText().strip())
        conflicts = bool(st and st.conflicts)
        self.changes.commit_btn.setEnabled(ready and staged and has_msg and not conflicts)
        self.changes.write_btn.setEnabled(ready and staged)
        self.changes.review_btn.setEnabled(ready and staged)

    # ── Operations ──
    def _op(self, what: str, work, after=None, journal_args: dict | None = None) -> None:
        """Run work() on a thread — it returns (message, (undo label, undo
        function) or None) — then: the note, the undo stack, the journal,
        and the repository read again."""
        self._busy += 1
        self.refresh_buttons()
        self.say(f"{what}…", C.PRI)
        t0 = time.monotonic()
        args = {"action": what, "repo": Path(self.repo or self.page.folder).name, **(journal_args or {})}

        def done(res):
            self._busy -= 1
            msg, back = res
            uid = None
            if back:
                uid = undo.push_undo(back[0], back[1])
                if uid is not None:
                    self._undo_ids.append(uid)
            journal.record("ui", "git", args, result=msg, ok=True,
                           ms=(time.monotonic() - t0) * 1000, undo=uid)
            self.say(msg, C.GREEN)
            if after:
                after()
            else:
                self.reload()

        def fail(err):
            self._busy -= 1
            journal.record("ui", "git", args, result=str(err), ok=False,
                           ms=(time.monotonic() - t0) * 1000)
            self._failed(err)
            self._offer_after_failure(what, err, args)
            self.reload()

        self._bg(work, done, fail=fail)

    def _offer_after_failure(self, what: str, err: Exception, args: dict | None = None) -> None:
        """Some refusals have a way through, always asked for again: a branch
        not merged can be deleted anyway, a rejected push can be forced."""
        kind = getattr(err, "kind", "")
        if what == "delete branch" and kind == "unmerged" and args and not args.get("force"):
            self.delete_branch(args["name"], force=True)
        elif what == "push" and kind == "rejected":
            self.ask.ask("Le distant a des commits que tu n'as pas. Un push forcé les effacerait du "
                         "distant (--force-with-lease : refusé si quelqu'un a poussé depuis ton "
                         "dernier FETCH). D'habitude, on fait PULL d'abord.",
                         "PUSH FORCÉ", lambda: self.push(force=True))

    def fetch(self) -> None:
        self._op("fetch", lambda: (gc.fetch(self.repo), None))

    def pull(self) -> None:
        self._op("pull", lambda: (gc.pull(self.repo), None))

    def push(self, force: bool = False) -> None:
        self._op("push", lambda: (gc.push(self.repo, force), None), journal_args={"force": force})

    def stash(self) -> None:
        self._op("stash", lambda: (gc.stash(self.repo), None))

    def stash_pop(self, ref: str) -> None:
        self._op("stash pop", lambda: (gc.stash_pop(self.repo, ref), None), journal_args={"ref": ref})

    def stash_drop(self, ref: str) -> None:
        self.ask.ask(f"Supprimer la remise {ref} ? Ses modifications seront perdues.",
                     "SUPPRIMER", lambda: self._op("stash drop", lambda: (gc.stash_drop(self.repo, ref), None),
                                                   journal_args={"ref": ref}))

    def stage_files(self, changes) -> None:
        paths = [c.path for c in changes] if changes else ["."]
        self._op("stage", lambda: (gc.stage(self.repo, paths), None), journal_args={"files": paths[:20]})

    def unstage_files(self, changes) -> None:
        if changes is None:
            changes = [c for c in (self.status.changes if self.status else []) if c.staged]
        paths = [c.path for c in changes] + [c.orig for c in changes if c.orig]
        if paths:
            self._op("unstage", lambda: (gc.unstage(self.repo, paths), None),
                     journal_args={"files": paths[:20]})

    def discard_files(self, changes) -> None:
        names = ", ".join(c.path for c in changes[:3]) + ("…" if len(changes) > 3 else "")
        new = any(c.kind == "untracked" for c in changes)
        self.ask.ask(f"Abandonner les modifications non indexées de {names} ? Elles seront perdues"
                     + (" (les fichiers nouveaux vont à la corbeille)." if new else "."),
                     "ABANDONNER", lambda: self._op("discard", lambda: (gc.discard(self.repo, changes), None),
                                                    journal_args={"files": [c.path for c in changes][:20]}))

    def hunk(self, change: gc.Change, staged: bool, action: str) -> None:
        """Stage, take back or abandon the block under the cursor."""
        i = self.diff.block_at_cursor()
        self._keep_block = i
        if action == "discard":
            self.ask.ask(f"Abandonner ce bloc de {change.path} ? Il sera perdu.", "ABANDONNER",
                         lambda: self._op("discard hunk", lambda: (gc.discard_hunk(self.repo, change, i), None),
                                          journal_args={"file": change.path, "hunk": i + 1}))
            return
        self._op("unstage hunk" if staged else "stage hunk",
                 lambda: (gc.stage_hunk(self.repo, change, i, unstage=staged), None),
                 journal_args={"file": change.path, "hunk": i + 1})

    def commit(self) -> None:
        msg = self.changes.message.toPlainText()
        repo = self.repo

        def work():
            before = gc.head_sha(repo)
            text = gc.commit(repo, msg)
            after = gc.head_sha(repo)
            return text, (f"commit {after[:7]}", lambda: gc.undo_commit(repo, before, after))

        def after():
            self.changes.message.clear()
            self.changes.cost.setText("")
            self.graph.selected = ""
            self.reload()

        self._op("commit", work, after=after, journal_args={"message": msg.strip()[:120]})

    def switch_to(self, ref: gc.Ref) -> None:
        repo = self.repo

        def work():
            branch, sha = gc.current_branch(repo), gc.head_sha(repo)
            text = gc.switch(repo, ref)
            return text, (f"passage sur {ref.name}", lambda: gc.undo_switch(repo, branch, sha))

        self._op("switch", work, journal_args={"to": ref.name})

    def new_branch(self, start: str) -> None:
        where = f"depuis {start}" if start else "depuis le commit courant"
        self.ask.ask(f"Nouvelle branche {where} — son nom :", "CRÉER ET Y PASSER",
                     lambda name: self._op("branch", lambda: (gc.create_branch(self.repo, name, start), None),
                                           journal_args={"name": name, "from": start}),
                     danger=False, field="ex. correction-menu")

    def delete_branch(self, name: str, force: bool = False) -> None:
        repo = self.repo

        def work():
            text, sha = gc.delete_branch(repo, name, force)
            return text, (f"suppression de {name}", lambda: gc.undo_delete(repo, name, sha))

        def go():
            self._op("delete branch", work, journal_args={"name": name, "force": force})

        if force:
            self.ask.ask(f"La branche {name} n'est fusionnée nulle part : la supprimer quand même ? "
                         f"Ses commits ne seront plus visibles (ANNULER la recrée tant que Jarvis tourne).",
                         "SUPPRIMER QUAND MÊME", go)
        else:
            self.ask.ask(f"Supprimer la branche {name} ?", "SUPPRIMER", go)

    def merge(self, name: str) -> None:
        self._op("merge", lambda: (gc.merge(self.repo, name), None), journal_args={"branch": name})

    def rebase(self, onto: str) -> None:
        self._op("rebase", lambda: (gc.rebase(self.repo, onto), None), journal_args={"onto": onto})

    def dropped(self, src: gc.Ref, dst: gc.Ref) -> None:
        """A branch dragged onto another: what to do with them."""
        head = self.status.branch if self.status else ""
        m = QMenu(self)
        if dst.kind == "local" and dst.name == head:
            m.addAction(f"Fusionner {src.name} dans {dst.name}", lambda: self.merge(src.name))
        if src.kind == "local" and src.name == head:
            m.addAction(f"Rebaser {src.name} sur {dst.name}", lambda: self.rebase(dst.name))
        if dst.kind == "local" and dst.name != head:
            m.addAction(f"Passer sur {dst.name}, puis y fusionner {src.name}",
                        lambda: self._then(dst, lambda: self.merge(src.name)))
        if src.kind == "local" and src.name != head:
            m.addAction(f"Passer sur {src.name}, puis le rebaser sur {dst.name}",
                        lambda: self._then(src, lambda: self.rebase(dst.name)))
        if m.isEmpty():
            return
        m.exec(self.cursor().pos())

    def _then(self, ref: gc.Ref, next_step) -> None:
        repo = self.repo

        def work():
            branch, sha = gc.current_branch(repo), gc.head_sha(repo)
            text = gc.switch(repo, ref)
            return text, (f"passage sur {ref.name}", lambda: gc.undo_switch(repo, branch, sha))

        self._op("switch", work, after=lambda: (self.reload(), next_step()),
                 journal_args={"to": ref.name})

    def abort(self) -> None:
        what = {"merge": "la fusion", "rebase": "le rebase"}.get(self.status.state if self.status else "",
                                                                 "l'opération")
        self.ask.ask(f"Abandonner {what} ? Les conflits déjà résolus seront perdus ; tout redevient "
                     f"comme avant.", "ABANDONNER", lambda: self._op("abort", lambda: (gc.abort(self.repo), None)))

    def proceed(self) -> None:
        self._op("continue", lambda: (gc.proceed(self.repo), None))

    def undo_last(self) -> None:
        if not self._undo_ids or undo.top_id() != self._undo_ids[-1]:
            self.refresh_buttons()
            return
        uid = self._undo_ids.pop()

        def work():
            # core/undo.py answers "Undone: <label>. <what the undo said>".
            out = undo.undo_last(expect_id=uid)
            if out.startswith("Undone:"):
                return "Annulé — " + out.split(". ", 1)[-1], None
            raise gc.GitError("Impossible d'annuler : " + out.split(": ", 1)[-1])

        self._op("undo", work)

    # ── What the diff shows ──
    def show_change(self, change: gc.Change, staged: bool) -> None:
        self.show_graph()
        self._shown = ("file", change.path, staged)
        self._keep_block = -1
        self._show_file(change, staged)

    def _show_file(self, change: gc.Change, staged: bool, block: int = -1) -> None:
        repo = self.repo

        def then(text):
            if self._shown[:3] != ("file", change.path, staged):
                return
            where = "indexées" if staged else "non indexées"
            if change.kind == "untracked":
                buttons = [("INDEXER LE FICHIER", "git add", lambda: self.stage_files([change]), C.PRI),
                           ("À LA CORBEILLE…", "Supprimer ce fichier nouveau (corbeille)",
                            lambda: self.discard_files([change]), C.RED)]
            elif staged:
                buttons = [("RETIRER LE BLOC", "Retirer de l'index le bloc où est le curseur",
                            lambda: self.hunk(change, True, "unstage"), ""),
                           ("RETIRER LE FICHIER", "git restore --staged",
                            lambda: self.unstage_files([change]), "")]
            else:
                buttons = [("INDEXER LE BLOC", "Indexer le bloc où est le curseur (comme git add -p)",
                            lambda: self.hunk(change, False, "stage"), C.PRI),
                           ("INDEXER LE FICHIER", "git add", lambda: self.stage_files([change]), ""),
                           ("ABANDONNER LE BLOC…", "Perdre les changements de ce bloc",
                            lambda: self.hunk(change, False, "discard"), C.RED)]
            self.diff.show_text(f"{change.path} — modifications {where}", text or "(aucune différence)",
                                buttons, keep_block=block)

        self._bg(gc.diff, then, repo, change, staged)

    def _show_again(self) -> None:
        """After a reload: the same file (its changes moved) or commit."""
        if not self._shown or self.status is None:
            return
        if self._shown[0] == "file":
            _k, path, staged = self._shown
            c = next((c for c in self.status.changes if c.path == path and
                      (c.staged if staged else c.unstaged)), None)
            if c is None:
                self.diff.clear("")
                self._shown = ()
            else:
                self._show_file(c, staged, getattr(self, "_keep_block", -1))

    def show_commit(self, c: gc.Commit) -> None:
        self.show_commit_sha(c.sha, c.subject)

    def show_commit_sha(self, sha: str, subject: str = "") -> None:
        self.show_graph()
        self.graph.select(sha)
        self._shown = ("commit", sha)

        def then(text):
            if self._shown == ("commit", sha):
                self.diff.show_text(f"Commit {sha[:7]}" + (f" — {subject}" if subject else ""), text)

        self._bg(gc.show, then, self.repo, sha)

    def show_stash(self, ref: str, sha: str) -> None:
        self.show_graph()
        self._shown = ("stash", ref)

        def then(text):
            if self._shown == ("stash", ref):
                self.diff.show_text(f"Remise {ref}", text,
                                    [("REPRENDRE (POP)", "git stash pop", lambda: self.stash_pop(ref), C.PRI)])

        self._bg(lambda: gc.run(self.repo, "stash", "show", "-p", "--include-untracked",
                                "--no-color", ref), then)

    def show_graph(self) -> None:
        self.centre.setCurrentIndex(0)

    def open_file(self, path: str) -> None:
        self.page.open_path(os.path.join(self.repo, path))

    # ── Conflicts ──
    def open_conflict(self, change: gc.Change) -> None:
        repo = self.repo

        def then(res):
            self.conflict.load(change.path, *res)
            self.centre.setCurrentIndex(1)

        self._bg(gc.conflict_versions, then, repo, change.path)

    def resolve(self, path: str, text: str) -> None:
        self._op("resolve", lambda: (gc.resolve(self.repo, path, text), None),
                 after=lambda: (self.show_graph(), self.reload()), journal_args={"file": path})

    def propose(self, path: str) -> None:
        ok, why = api.claude_ready()
        if not ok:
            self.say(why, C.RED)
            return
        c = self.conflict
        self.say("Claude lit le conflit…", C.PRI)
        self._bg(gc.propose_resolution,
                 lambda res: (c.show_proposal(res[0], api.fmt_cost(res[1])), self.say("Proposition prête.")),
                 path, c.ours, c.theirs, c.result.toPlainText())

    # ── Claude for the commit ──
    def write_message(self) -> None:
        ok, why = api.claude_ready()
        if not ok:
            self.say(why, C.RED)
            return
        self.changes.write_btn.setEnabled(False)
        self.changes.cost.setText("Claude lit ce qui est indexé…")

        def then(res):
            text, cost = res
            cur = self.changes.message.textCursor()     # Ctrl+Z gives the old message back
            cur.select(QTextCursor.SelectionType.Document)
            cur.insertText(text)
            self.changes.cost.setText(f"✦ Message rédigé par Claude · {api.fmt_cost(cost)}")
            self.refresh_buttons()

        def fail(err):
            self.changes.cost.setText("")
            self._failed(err)
            self.refresh_buttons()

        self._bg(gc.commit_message, then, self.repo, fail=fail)

    def review(self) -> None:
        ok, why = api.claude_ready()
        if not ok:
            self.say(why, C.RED)
            return
        self.changes.review_btn.setEnabled(False)
        self.changes.cost.setText("Claude relit…")

        def then(res):
            text, cost = res
            self._shown = ("review",)
            self.show_graph()
            self.diff.show_text("Relecture de Claude (ce qui est indexé)", text)
            self.changes.cost.setText(f"✦ Relecture · {api.fmt_cost(cost)}")
            self.refresh_buttons()

        def fail(err):
            self.changes.cost.setText("")
            self._failed(err)
            self.refresh_buttons()

        self._bg(gc.review, then, self.repo, fail=fail)

    def sizeHint(self) -> QSize:
        return QSize(900, 600)
