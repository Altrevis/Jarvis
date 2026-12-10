"""
ÉDITEUR — the code editor page: explorer, tabs, a terminal, and Claude.

actions/editor.py holds what the page shares with the `editor` voice tool:
the files, the search, the terminal's commands and every call to Claude.

    EXPLORER    the open folder as a tree: new file or folder, rename, to the
                bin (never deleted outright), copy the path. The magnifier
                (Ctrl+Shift+F) searches every file of the folder.
    TABS        one per open file, ● while it has changes not saved. A file
                changed on disk reloads by itself; one changed here too asks.
    EDITING     colours for about thirty languages, line numbers, the current
                line, matching brackets, the file's own indentation (Tab,
                Shift+Tab), pairs closed as they are typed, Ctrl+/ comments,
                Alt+↑/↓ moves lines, Ctrl+F / Ctrl+H find and replace, Ctrl+G
                a line, Ctrl+P a file of the folder.
    TERMINAL    F5 runs the file (with the project's .venv for Python); any
                command runs in the folder, and what is typed while it runs
                goes to its input.
    CLAUDE      ask / edit / task, see actions/editor.py. Ctrl+L asks about the
                selection, Ctrl+K changes it.

Changes not saved when the app quits are kept (config/editor_unsaved.json)
and come back as unsaved tabs.

Kept out of ui.py, which is the rest of the window and long enough already:
this module is imported the first time the page opens, once ui.py is loaded,
and takes its palette, fonts and small widgets from there.
"""
from __future__ import annotations

import difflib
import html
import itertools
import os
import re
import threading
import time
from pathlib import Path

from PyQt6.QtCore import (
    QDir, QEvent, QFile, QModelIndex, QPoint, QRect, QRegularExpression, QSize,
    QSortFilterProxyModel, Qt, QTimer, QUrl, pyqtSignal,
)
from PyQt6.QtGui import (
    QDesktopServices, QFileSystemModel, QFont, QFontMetricsF, QKeySequence, QPainter,
    QPixmap, QShortcut, QSyntaxHighlighter, QTextCharFormat, QTextCursor, QTextDocument,
    QTextFormat,
)
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QPushButton, QScrollArea,
    QSizePolicy, QSplitter, QStackedWidget, QTabBar, QTextBrowser, QTextEdit, QToolButton,
    QTreeView, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ui import (
    C, _GraphToast, _caps, _font, _ghost_style, _icon_pixmap, _line_icon, _mono,
    _text_label, qcol,
)
from actions import editor as api
from core import claude as _claude


# ── Styles ───────────────────────────────────────────────────────────────────

def _scroll_css() -> str:
    return f"""
        QScrollBar:vertical {{ background: transparent; width: 8px; border: none; }}
        QScrollBar::handle:vertical {{ background: {C.BORDER_B}; border-radius: 4px;
            min-height: 28px; }}
        QScrollBar::handle:vertical:hover {{ background: {C.PRI_DIM}; }}
        QScrollBar:horizontal {{ background: transparent; height: 8px; border: none; }}
        QScrollBar::handle:horizontal {{ background: {C.BORDER_B}; border-radius: 4px;
            min-width: 28px; }}
        QScrollBar::handle:horizontal:hover {{ background: {C.PRI_DIM}; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """


def _field_css() -> str:
    return f"""
        QLineEdit {{ background: {C.INPUT}; color: {C.TEXT};
            border: 1px solid {C.BORDER}; border-radius: 4px; padding: 2px 7px; }}
        QLineEdit:focus {{ border: 1px solid {C.PRI}; }}
    """


def _menu_css() -> str:
    return f"""
        QMenu {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER_B};
            padding: 4px; }}
        QMenu::item {{ padding: 5px 22px 5px 14px; border-radius: 4px; }}
        QMenu::item:selected {{ background: {C.PRI_GHO}; color: {C.WHITE}; }}
        QMenu::item:disabled {{ color: {C.TEXT_DIM}; }}
        QMenu::separator {{ height: 1px; background: {C.BORDER}; margin: 4px 6px; }}
    """


def _small_button(text: str, tip: str = "", colour: str = "", h: int = 26) -> QPushButton:
    b = QPushButton(text)
    b.setFixedHeight(h)
    b.setFont(_font(8, QFont.Weight.Bold))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setToolTip(tip)
    b.setStyleSheet(_ghost_style(colour).replace("text-align: left; padding: 0 12px",
                                                 "text-align: center; padding: 0 10px"))
    return b


def _primary_button(text: str, h: int = 26) -> QPushButton:
    b = QPushButton(text)
    b.setFixedHeight(h)
    b.setFont(_font(8, QFont.Weight.Bold))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setStyleSheet(f"""
        QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI};
            border-radius: 4px; padding: 0 12px; }}
        QPushButton:hover {{ background: {C.PRI}; color: {C.BG}; }}
        QPushButton:disabled {{ background: transparent; color: {C.TEXT_DIM};
            border-color: {C.BORDER}; }}
    """)
    return b


def _chip(text: str, tip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setCheckable(True)
    b.setFixedHeight(22)
    b.setFont(_font(7, QFont.Weight.Bold))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setToolTip(tip)
    b.setStyleSheet(f"""
        QPushButton {{ background: transparent; color: {C.TEXT_DIM};
            border: 1px solid {C.BORDER}; border-radius: 11px; padding: 0 9px; }}
        QPushButton:hover {{ color: {C.PRI}; border-color: {C.BORDER_B}; }}
        QPushButton:checked {{ background: {C.PRI_GHO}; color: {C.PRI}; border-color: {C.PRI}; }}
    """)
    return b


def _icon_button(icon: str, tip: str, size: int = 24) -> QToolButton:
    b = QToolButton()
    b.setIcon(_line_icon(icon, C.TEXT_MED, 16))
    b.setIconSize(QSize(16, 16))
    b.setFixedSize(size, size)
    b.setToolTip(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setStyleSheet(f"""
        QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 4px; }}
        QToolButton:hover {{ background: {C.PANEL2}; border-color: {C.BORDER}; }}
        QToolButton:checked {{ background: {C.PRI_GHO}; border-color: {C.PRI_DIM}; }}
    """)
    return b


def _shrinkable(w: QWidget) -> QWidget:
    """A one-line text that may be cut rather than widen the page."""
    w.setSizePolicy(QSizePolicy.Policy.Ignored, w.sizePolicy().verticalPolicy())
    w.setMinimumWidth(30)
    return w


def _takes_escape(e: QEvent) -> bool:
    """The window binds Escape to "stop talking"; a field that closes with
    Escape claims it first."""
    return e.type() == QEvent.Type.ShortcutOverride and e.key() == Qt.Key.Key_Escape


def _file_colour(name: str) -> str:
    lang = api.language(name)
    if api.is_image(name):
        return C.PURPLE
    return {"python": C.ACC2, "javascript": C.PRI, "typescript": C.PRI, "html": C.ACC,
            "xml": C.ACC, "css": C.PURPLE, "scss": C.PURPLE, "json": C.GREEN, "yaml": C.GREEN,
            "toml": C.GREEN, "ini": C.GREEN, "markdown": C.TEXT_MED, "shell": C.GREEN_D,
            "sql": C.ACC2}.get(lang, C.TEXT_DIM)


# ── Syntax colours ───────────────────────────────────────────────────────────

_W = lambda s: s.split()   # noqa: E731

_PY_KW = _W("and as assert async await break class continue def del elif else except finally "
            "for from global if import in is lambda nonlocal not or pass raise return try "
            "while with yield match case")
_PY_CONST = _W("True False None self cls __name__ __file__")
_PY_TYPES = _W("int float str bool bytes list dict set tuple object type print len range open "
               "isinstance super enumerate zip map filter sorted min max sum any all abs "
               "Exception ValueError TypeError KeyError IndexError RuntimeError OSError "
               "AttributeError NotImplementedError StopIteration Path")
_JS_KW = _W("break case catch class const continue debugger default delete do else export "
            "extends finally for from function if import in instanceof let new of return "
            "static super switch this throw try typeof var void while with yield async await "
            "as get set")
_JS_CONST = _W("true false null undefined NaN Infinity")
_JS_TYPES = _W("console document window Math JSON Object Array String Number Boolean Promise "
               "Map Set Date Error RegExp require module exports process")
_TS_KW = _W("interface type enum implements declare namespace abstract private public "
            "protected readonly keyof infer is never unknown any string number boolean")
_C_KW = _W("auto break case char const continue default do double else enum extern float for "
           "goto if inline int long register return short signed sizeof static struct switch "
           "typedef union unsigned void volatile while bool")
_CPP_KW = _W("class namespace template typename public private protected virtual override new "
             "delete this try catch throw using nullptr constexpr explicit friend operator "
             "noexcept std")
_JAVA_KW = _W("abstract assert boolean break byte case catch char class const continue default "
              "do double else enum extends final finally float for if implements import "
              "instanceof int interface long native new package private protected public "
              "return short static super switch synchronized this throw throws transient try "
              "void volatile while var record")
_CS_KW = _W("abstract as base bool break byte case catch char class const continue decimal "
            "default delegate do double else enum event explicit extern finally float for "
            "foreach if implicit in int interface internal is lock long namespace new object "
            "operator out override params private protected public readonly ref return sealed "
            "short static string struct switch this throw try typeof uint ulong using virtual "
            "void while var async await get set")
_GO_KW = _W("break case chan const continue default defer else fallthrough for func go goto if "
            "import interface map package range return select struct switch type var")
_RS_KW = _W("as async await break const continue crate dyn else enum extern fn for if impl in "
            "let loop match mod move mut pub ref return self Self static struct super trait "
            "type unsafe use where while")
_KT_KW = _W("as break class continue do else for fun if in interface is object package return "
            "super this throw try typealias val var when while catch constructor init finally "
            "override open private protected public internal data sealed suspend")
_PHP_KW = _W("abstract and array as break case catch class clone const continue declare default "
             "do echo else elseif empty extends final finally fn for foreach function global "
             "if implements include instanceof interface isset list match namespace new or "
             "print private protected public require require_once return static switch throw "
             "trait try unset use var while yield")
_RB_KW = _W("alias and begin break case class def defined do else elsif end ensure for if in "
            "module next not or redo rescue retry return super then undef unless until when "
            "while yield require")
_LUA_KW = _W("and break do else elseif end for function goto if in local not or repeat return "
             "then until while")
_SH_KW = _W("if then else elif fi for while until do done case esac function in select return "
            "exit local export readonly declare unset shift break continue source echo cd")
_SQL_KW = _W("select from where insert into values update set delete create table drop alter "
             "add column index primary key foreign references join inner left right outer on "
             "group by order having limit offset as and or not null is in like between "
             "distinct union all case when then else end exists view default unique check "
             "returning with")
_DOCKER_KW = _W("FROM RUN CMD LABEL EXPOSE ENV ADD COPY ENTRYPOINT VOLUME USER WORKDIR ARG "
                "ONBUILD STOPSIGNAL HEALTHCHECK SHELL AS")

_NUM = re.compile(r"\b(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d[\d_]*(?:\.\d[\d_]*)?"
                  r"(?:[eE][+-]?\d+)?)[jJlLuUfFnN]?\b")
_CALL = re.compile(r"\b([A-Za-z_]\w*)(?=\s*\()")
_DEF = re.compile(r"\b(?:def|class|function|func|fn|fun|struct|interface|enum|trait|impl|"
                  r"record|type)\s+([A-Za-z_$][\w$]*)")


def _words(words: list[str], flags: int = 0) -> re.Pattern:
    return re.compile(r"\b(?:" + "|".join(map(re.escape, words)) + r")\b", flags)


_SPECS: dict[str, dict] = {}


def _spec(lang: str) -> dict:
    """How a language is coloured: regular rules, then the strings and
    comments found by a scan (so a # in a string is not a comment), then the
    rules that must win over strings (JSON keys)."""
    if lang in _SPECS:
        return _SPECS[lang]
    s: dict = {"rules": [], "post": [], "line": (), "block": None, "quotes": "", "triple": False,
               "backtick": False, "markdown": False}
    clike = {"javascript": _JS_KW, "typescript": _JS_KW + _TS_KW, "c": _C_KW,
             "cpp": _C_KW + _CPP_KW, "csharp": _CS_KW, "java": _JAVA_KW, "kotlin": _KT_KW,
             "go": _GO_KW, "rust": _RS_KW, "php": _PHP_KW, "swift": _JAVA_KW + _W("func let guard"),
             "dart": _JAVA_KW + _W("final late required async await")}
    r = s["rules"]
    if lang == "python":
        s.update(line=("#",), quotes="\"'", triple=True)
        r += [(_NUM, "number", 0), (_CALL, "call", 1), (_words(_PY_TYPES), "type", 0),
              (_words(_PY_CONST), "const", 0), (_words(_PY_KW), "keyword", 0),
              (_DEF, "def", 1), (re.compile(r"^\s*(@[\w.]+)"), "deco", 1)]
    elif lang in clike:
        s.update(line=("//",), block=("/*", "*/"), quotes="\"'`" if lang in (
            "javascript", "typescript", "go") else "\"'",
                 backtick=lang in ("javascript", "typescript", "go"))
        if lang == "php":
            s["line"] = ("//", "#")
        r += [(_NUM, "number", 0), (_CALL, "call", 1),
              (_words(_JS_TYPES), "type", 0) if lang in ("javascript", "typescript")
              else (re.compile(r"\b[A-Z][a-zA-Z0-9_]*\b"), "type", 0),
              (_words(_JS_CONST + _W("True False None nil")), "const", 0),
              (_words(clike[lang]), "keyword", 0), (_DEF, "def", 1),
              (re.compile(r"(@[\w.]+)"), "deco", 1)]
        if lang == "php":
            r.append((re.compile(r"\$\w+"), "var", 0))
        if lang in ("c", "cpp"):
            r.append((re.compile(r"^\s*#\s*\w+"), "deco", 0))
    elif lang == "json":
        s.update(quotes="\"")
        r += [(_NUM, "number", 0), (_words(_W("true false null")), "const", 0)]
        s["post"] = [(re.compile(r"(\"(?:[^\"\\]|\\.)*\")\s*:"), "prop", 1)]
    elif lang in ("html", "xml"):
        s.update(block=("<!--", "-->"))
        r += [(re.compile(r"</?([\w:.-]+)"), "tag", 1), (re.compile(r"/?>"), "tag", 0),
              (re.compile(r"\s([\w:@.-]+)(?==)"), "attr", 1), (re.compile(r"&\w+;"), "const", 0),
              (re.compile(r"=\s*(\"[^\"]*\"|'[^']*')"), "string", 1),
              (re.compile(r"<!DOCTYPE[^>]*>", re.I), "keyword", 0)]
    elif lang in ("css", "scss"):
        s.update(block=("/*", "*/"), quotes="\"'")
        if lang == "scss":
            s["line"] = ("//",)
        r += [(re.compile(r"^\s*([^\s{}:;][^{};]*?)\s*(?=\{)"), "tag", 1),
              (re.compile(r"\b\d+(?:\.\d+)?(?:px|em|rem|%|vh|vw|s|ms|deg|fr)?\b"), "number", 0),
              (re.compile(r"#[0-9a-fA-F]{3,8}\b"), "number", 0),
              (re.compile(r"^\s*([\w-]+)\s*:(?!:)"), "prop", 1),
              (re.compile(r"@[\w-]+"), "keyword", 0), (re.compile(r"\$[\w-]+"), "var", 0),
              (re.compile(r"!important"), "keyword", 0)]
    elif lang == "markdown":
        s["markdown"] = True
    elif lang in ("shell", "dockerfile", "makefile", "perl", "r", "powershell"):
        s.update(line=("#",), quotes="\"'")
        r += [(_NUM, "number", 0), (re.compile(r"\$\{?[\w@#?*!-]+\}?|\$\([\w.]+\)"), "var", 0),
              (_words(_SH_KW), "keyword", 0)]
        if lang == "dockerfile":
            r.append((re.compile(r"^\s*([A-Za-z]+)\b"), "keyword", 1))
        if lang == "makefile":
            r.append((re.compile(r"^([\w./%-]+)\s*:(?!=)"), "def", 1))
        if lang == "powershell":
            s["block"] = ("<#", "#>")
    elif lang in ("yaml", "toml", "ini"):
        s.update(line=("#", ";") if lang == "ini" else ("#",), quotes="\"")
        r += [(_NUM, "number", 0), (_words(_W("true false null yes no on off")), "const", 0),
              (re.compile(r"^\s*\[[^\]]*\]"), "tag", 0), (re.compile(r"(?<=: )'[^']*'"), "string", 0),
              (re.compile(r"&\w+|\*\w+"), "var", 0)]
        s["post"] = [(re.compile(r"^\s*-?\s*([\w.\-\"' ]+?)\s*(?=:(?:\s|$)|\s*=)"), "prop", 1)]
    elif lang == "sql":
        s.update(line=("--",), block=("/*", "*/"), quotes="'\"")
        r += [(_NUM, "number", 0), (_CALL, "call", 1), (_words(_SQL_KW, re.I), "keyword", 0)]
    elif lang in ("ruby", "lua"):
        s.update(line=("#",) if lang == "ruby" else ("--",), quotes="\"'")
        r += [(_NUM, "number", 0), (_CALL, "call", 1),
              (_words(_W("true false nil self")), "const", 0),
              (_words(_RB_KW if lang == "ruby" else _LUA_KW), "keyword", 0), (_DEF, "def", 1)]
    elif lang == "batch":
        s.update(line=("::", "REM ", "rem "), quotes="\"")
        r += [(re.compile(r"%\w+%"), "var", 0)]
    _SPECS[lang] = s
    return s


_FENCE = re.compile(r"^\s*(```|~~~)")


class _Syntax(QSyntaxHighlighter):
    """Colours as the text is drawn. Block states carry what runs over a line
    end: 1 a block comment, 2 and 3 a triple-quoted string, 4 a template
    string, 5 a Markdown code fence."""

    def __init__(self, doc: QTextDocument, lang: str):
        super().__init__(doc)
        self.spec = _spec(lang)
        self._accent = ""
        self.refresh_colours(rehighlight=False)

    def refresh_colours(self, rehighlight: bool = True) -> None:
        def f(colour: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
            fmt = QTextCharFormat()
            fmt.setForeground(qcol(colour))
            if bold:
                fmt.setFontWeight(QFont.Weight.DemiBold)
            if italic:
                fmt.setFontItalic(True)
            return fmt
        self.F = {
            "keyword": f(C.PURPLE), "const": f(C.ACC), "type": f(C.ACC), "string": f(C.GREEN),
            "number": f(C.ACC2), "comment": f(C.TEXT_DIM, italic=True), "def": f(C.PRI, True),
            "call": f(C.PRI), "deco": f(C.ACC2), "tag": f(C.PRI), "attr": f(C.ACC2),
            "prop": f(C.PRI), "var": f(C.ACC2), "heading": f(C.PRI, True),
            "strong": f(C.WHITE, True), "code": f(C.GREEN), "link": f(C.PRI),
            "quote": f(C.TEXT_DIM, italic=True), "list": f(C.ACC2),
        }
        self._accent = C.PRI
        if rehighlight:
            self.rehighlight()

    def stale(self) -> bool:
        return self._accent != C.PRI

    def highlightBlock(self, text: str) -> None:
        s = self.spec
        if s["markdown"]:
            self._markdown(text)
            return
        for rx, name, group in s["rules"]:
            for m in rx.finditer(text):
                a, b = m.span(group)
                if b > a:
                    self.setFormat(a, b - a, self.F[name])
        self._scan(text)
        for rx, name, group in s["post"]:
            for m in rx.finditer(text):
                a, b = m.span(group)
                if b > a:
                    self.setFormat(a, b - a, self.F[name])

    def _scan(self, text: str) -> None:
        s = self.spec
        line, block, quotes = s["line"], s["block"], s["quotes"]
        com, st = self.F["comment"], self.F["string"]
        n = len(text)
        i = 0
        state = self.previousBlockState()
        self.setCurrentBlockState(0)
        if state == 1 and block:
            end = text.find(block[1])
            if end < 0:
                self.setFormat(0, n, com)
                self.setCurrentBlockState(1)
                return
            i = end + len(block[1])
            self.setFormat(0, i, com)
        elif state in (2, 3):
            q = '"""' if state == 2 else "'''"
            end = text.find(q)
            if end < 0:
                self.setFormat(0, n, st)
                self.setCurrentBlockState(state)
                return
            i = end + 3
            self.setFormat(0, i, st)
        elif state == 4:
            j = self._close(text, 0, "`")
            if j < 0:
                self.setFormat(0, n, st)
                self.setCurrentBlockState(4)
                return
            i = j + 1
            self.setFormat(0, i, st)
        while i < n:
            if block and text.startswith(block[0], i):
                end = text.find(block[1], i + len(block[0]))
                if end < 0:
                    self.setFormat(i, n - i, com)
                    self.setCurrentBlockState(1)
                    return
                self.setFormat(i, end + len(block[1]) - i, com)
                i = end + len(block[1])
                continue
            if line and any(text.startswith(p, i) for p in line):
                self.setFormat(i, n - i, com)
                return
            ch = text[i]
            if s["triple"] and text.startswith(('"""', "'''"), i):
                q = text[i:i + 3]
                end = text.find(q, i + 3)
                if end < 0:
                    self.setFormat(i, n - i, st)
                    self.setCurrentBlockState(2 if q == '"""' else 3)
                    return
                self.setFormat(i, end + 3 - i, st)
                i = end + 3
                continue
            if quotes and ch in quotes:
                j = self._close(text, i + 1, ch)
                if j < 0:
                    self.setFormat(i, n - i, st)
                    if ch == "`" and s["backtick"]:
                        self.setCurrentBlockState(4)
                    return
                self.setFormat(i, j + 1 - i, st)
                i = j + 1
                continue
            i += 1

    @staticmethod
    def _close(text: str, i: int, q: str) -> int:
        while i < len(text):
            c = text[i]
            if c == "\\":
                i += 2
                continue
            if c == q:
                return i
            i += 1
        return -1

    _MD = ((re.compile(r"^\s{0,3}#{1,6}\s.*"), "heading", 0),
           (re.compile(r"^\s*(?:[-*+]|\d+[.)])\s"), "list", 0),
           (re.compile(r"^\s*>.*"), "quote", 0),
           (re.compile(r"\*\*[^*]+\*\*|__[^_]+__"), "strong", 0),
           (re.compile(r"\[[^\]]+\]\([^)]+\)"), "link", 0),
           (re.compile(r"`[^`]+`"), "code", 0))

    def _markdown(self, text: str) -> None:
        inside = self.previousBlockState() == 5
        if _FENCE.match(text):
            self.setFormat(0, len(text), self.F["code"])
            self.setCurrentBlockState(0 if inside else 5)
            return
        if inside:
            self.setFormat(0, len(text), self.F["code"])
            self.setCurrentBlockState(5)
            return
        self.setCurrentBlockState(0)
        for rx, name, _g in self._MD:
            for m in rx.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), self.F[name])


class _DiffSyntax(QSyntaxHighlighter):
    """A diff: added lines green, removed red, the @@ markers dim."""

    def highlightBlock(self, text: str) -> None:
        if text.startswith("+"):
            f = QTextCharFormat()
            f.setForeground(qcol(C.GREEN))
            f.setBackground(qcol(C.GREEN, 26))
        elif text.startswith("-"):
            f = QTextCharFormat()
            f.setForeground(qcol(C.RED))
            f.setBackground(qcol(C.RED, 26))
        elif text.startswith("@@"):
            f = QTextCharFormat()
            f.setForeground(qcol(C.PRI_DIM))
        else:
            return
        self.setFormat(0, len(text), f)


# ── The code view ────────────────────────────────────────────────────────────

class _Gutter(QWidget):
    """The line numbers beside the text; a click there selects the line."""

    def __init__(self, view: "_CodeView"):
        super().__init__(view)
        self.view = view
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:
        return QSize(self.view.gutter_width(), 0)

    def paintEvent(self, e) -> None:
        self.view.paint_gutter(e)

    def mousePressEvent(self, e) -> None:
        self.view.select_line_at(int(e.position().y()))


class _CodeView(QPlainTextEdit):
    """A file's text: line numbers, the current line, matching brackets,
    colours, and the keys of a code editor."""

    save_asked = pyqtSignal()
    zoom_asked = pyqtSignal(int)        # +1, -1, 0 = back to the default
    cycle_asked = pyqtSignal(int)       # Ctrl+Tab: +1 next tab, -1 previous
    claude_asked = pyqtSignal(str)      # Ctrl+K here: on Linux the text edit would
                                        # take it for "delete to the end of the line"

    _OPEN = {"(": ")", "[": "]", "{": "}"}
    _QUOTES = "\"'`"

    def __init__(self, lang: str, indent: str, size: int, highlight: bool = True, parent=None):
        super().__init__(parent)
        self.lang = lang
        self.indent = indent
        self._marks: dict[str, list] = {"line": [], "find": [], "flash": [], "brackets": []}
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setFont(_mono(size))
        self._tab_width()
        self.setStyleSheet(f"""
            QPlainTextEdit {{ background: {C.INPUT}; color: {C.TEXT}; border: none;
                selection-background-color: {C.PRI_DIM}; selection-color: {C.WHITE};
                padding-left: 6px; }}
        """ + _scroll_css())
        self.syntax: _Syntax | None = _Syntax(self.document(), lang) if highlight else None
        self._gutter = _Gutter(self)
        self.blockCountChanged.connect(self._fit_gutter)
        self.updateRequest.connect(self._scroll_gutter)
        self.cursorPositionChanged.connect(self._on_cursor)
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(lambda: self.set_marks("flash", []))
        self._fit_gutter()
        self._on_cursor()

    # ── Setup ──
    def _tab_width(self) -> None:
        self.setTabStopDistance(QFontMetricsF(self.font()).horizontalAdvance(" ") * 4)

    def set_font_size(self, size: int) -> None:
        self.setFont(_mono(size))
        self._tab_width()
        self._fit_gutter()

    def set_wrap(self, on: bool) -> None:
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if on
                             else QPlainTextEdit.LineWrapMode.NoWrap)

    def set_language(self, lang: str) -> None:
        self.lang = lang
        if self.syntax is not None:
            self.syntax.setDocument(None)
            self.syntax = _Syntax(self.document(), lang)

    # ── The gutter ──
    def gutter_width(self) -> int:
        digits = max(3, len(str(self.blockCount())))
        return 18 + int(QFontMetricsF(self.font()).horizontalAdvance("9") * digits)

    def _fit_gutter(self, *_a) -> None:
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def _scroll_gutter(self, rect: QRect, dy: int) -> None:
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._fit_gutter()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        cr = self.contentsRect()
        self._gutter.setGeometry(QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

    def paint_gutter(self, e) -> None:
        p = QPainter(self._gutter)
        p.fillRect(e.rect(), qcol(C.INPUT))
        p.setPen(qcol(C.BORDER))
        x = self._gutter.width() - 1
        p.drawLine(x, e.rect().top(), x, e.rect().bottom())
        p.setFont(self.font())
        fm_h = int(QFontMetricsF(self.font()).height())
        cur = self.textCursor()
        doc = self.document()
        a = doc.findBlock(cur.selectionStart()).blockNumber()
        b = doc.findBlock(cur.selectionEnd()).blockNumber()
        block = self.firstVisibleBlock()
        n = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        w = self._gutter.width() - 10
        while block.isValid() and top <= e.rect().bottom():
            if block.isVisible() and bottom >= e.rect().top():
                p.setPen(qcol(C.PRI if a <= n <= b else C.TEXT_DIM))
                p.drawText(0, top, w, fm_h, int(Qt.AlignmentFlag.AlignRight), str(n + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            n += 1
        p.end()

    def select_line_at(self, y: int) -> None:
        cur = self.cursorForPosition(QPoint(4, y))
        cur.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        cur.movePosition(QTextCursor.MoveOperation.NextBlock, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cur)
        self.setFocus()

    # ── Marks: the current line, matches, brackets, what Claude changed ──
    def set_marks(self, kind: str, marks: list) -> None:
        self._marks[kind] = marks
        self.setExtraSelections(self._marks["line"] + self._marks["flash"]
                                + self._marks["find"] + self._marks["brackets"])

    def _mark(self, start: int, end: int, colour, full: bool = False) -> QTextEdit.ExtraSelection:
        sel = QTextEdit.ExtraSelection()
        fmt = QTextCharFormat()
        fmt.setBackground(colour)
        if full:
            fmt.setProperty(QTextFormat.Property.FullWidthSelection, True)
        sel.format = fmt
        cur = QTextCursor(self.document())
        cur.setPosition(start)
        cur.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        sel.cursor = cur
        return sel

    def mark_ranges(self, kind: str, ranges: list[tuple[int, int]], colour) -> None:
        self.set_marks(kind, [self._mark(a, b, colour) for a, b in ranges])

    def flash_lines(self, spans: list[tuple[int, int]]) -> None:
        """A green wash for a few seconds over the lines (0-based, inclusive)
        Claude just changed."""
        doc = self.document()
        marks = []
        for a, b in spans[:200]:
            ba, bb = doc.findBlockByNumber(a), doc.findBlockByNumber(min(b, doc.blockCount() - 1))
            if ba.isValid() and bb.isValid():
                for n in range(ba.blockNumber(), bb.blockNumber() + 1):
                    blk = doc.findBlockByNumber(n)
                    marks.append(self._mark(blk.position(), blk.position(), qcol(C.GREEN, 34), True))
        self.set_marks("flash", marks)
        self._flash_timer.start(3500)

    def _on_cursor(self) -> None:
        cur = self.textCursor()
        self._marks["line"] = [self._mark(cur.position(), cur.position(), qcol(C.PRI, 14), True)]
        self._marks["brackets"] = self._brackets()
        self.set_marks("line", self._marks["line"])
        self._gutter.update()

    def _brackets(self) -> list:
        doc = self.document()
        pos = self.textCursor().position()
        close = {v: k for k, v in self._OPEN.items()}
        for at in (pos, pos - 1):
            if at < 0:
                continue
            ch = doc.characterAt(at)
            if ch in self._OPEN:
                other = self._scan_bracket(at, ch, self._OPEN[ch], 1)
            elif ch in close:
                other = self._scan_bracket(at, ch, close[ch], -1)
            else:
                continue
            colour = qcol(C.PRI, 70) if other >= 0 else qcol(C.RED, 70)
            out = [self._mark(at, at + 1, colour)]
            if other >= 0:
                out.append(self._mark(other, other + 1, colour))
            return out
        return []

    def _scan_bracket(self, at: int, me: str, other: str, step: int) -> int:
        doc = self.document()
        depth, i, end = 0, at, doc.characterCount()
        for _ in range(30000):
            c = doc.characterAt(i)
            if c == me:
                depth += 1
            elif c == other:
                depth -= 1
                if depth == 0:
                    return i
            i += step
            if i < 0 or i >= end:
                break
        return -1

    # ── Lines ──
    def _line_span(self) -> tuple[int, int]:
        """The lines the cursor or the selection covers (0-based)."""
        cur = self.textCursor()
        doc = self.document()
        a = doc.findBlock(cur.selectionStart()).blockNumber()
        end_block = doc.findBlock(cur.selectionEnd())
        b = end_block.blockNumber()
        if cur.hasSelection() and b > a and cur.selectionEnd() == end_block.position():
            b -= 1
        return a, b

    def _select_lines(self, a: int, b: int) -> None:
        doc = self.document()
        cur = QTextCursor(doc.findBlockByNumber(a))
        last = doc.findBlockByNumber(b)
        cur.setPosition(last.position() + last.length() - 1, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cur)

    def _lines_cursor(self, a: int, b: int) -> QTextCursor:
        doc = self.document()
        cur = QTextCursor(doc.findBlockByNumber(a))
        last = doc.findBlockByNumber(b)
        cur.setPosition(last.position() + last.length() - 1, QTextCursor.MoveMode.KeepAnchor)
        return cur

    def _unit(self) -> int:
        return 4 if self.indent == "\t" else len(self.indent)

    def indent_lines(self, back: bool) -> None:
        a, b = self._line_span()
        keep = self.textCursor().hasSelection() or back
        doc = self.document()
        cur = self.textCursor()
        cur.beginEditBlock()
        for n in range(a, b + 1):
            blk = doc.findBlockByNumber(n)
            text = blk.text()
            c = QTextCursor(blk)
            if back:
                if text.startswith("\t"):
                    k = 1
                else:
                    k = min(self._unit(), len(text) - len(text.lstrip(" ")))
                if k:
                    c.movePosition(QTextCursor.MoveOperation.NextCharacter,
                                   QTextCursor.MoveMode.KeepAnchor, k)
                    c.removeSelectedText()
            elif text.strip() or a == b:
                c.insertText(self.indent)
        cur.endEditBlock()
        if keep and a != b:
            self._select_lines(a, b)

    def toggle_comment(self) -> None:
        mark, block = api.comment_marks(self.lang)
        a, b = self._line_span()
        doc = self.document()
        lines = [doc.findBlockByNumber(n).text() for n in range(a, b + 1)]
        cur = self.textCursor()
        if mark:
            filled = [t for t in lines if t.strip()]
            if not filled:
                return
            pad = min(len(t) - len(t.lstrip()) for t in filled)
            off = all(t.lstrip().startswith(mark) for t in filled)
            out = []
            for t in lines:
                if not t.strip():
                    out.append(t)
                elif off:
                    i = t.index(mark)
                    rest = t[i + len(mark):]
                    out.append(t[:i] + (rest[1:] if rest.startswith(" ") else rest))
                else:
                    out.append(t[:pad] + mark + " " + t[pad:])
        elif block:
            joined = "\n".join(lines)
            core = joined.strip()
            if core.startswith(block[0]) and core.endswith(block[1]):
                inner = core[len(block[0]):len(core) - len(block[1])].strip(" ")
                out = joined.replace(core, inner, 1).split("\n")
            else:
                lead = joined[:len(joined) - len(joined.lstrip())]
                out = (lead + block[0] + " " + joined.strip() + " " + block[1]).split("\n")
        else:
            return
        cur.beginEditBlock()
        c = self._lines_cursor(a, b)
        c.insertText("\n".join(out))
        cur.endEditBlock()
        self._select_lines(a, a + len(out) - 1)

    def move_lines(self, step: int) -> None:
        a, b = self._line_span()
        doc = self.document()
        if (step < 0 and a == 0) or (step > 0 and b >= doc.blockCount() - 1):
            return
        lines = [doc.findBlockByNumber(n).text() for n in range(a, b + 1)]
        cur = self.textCursor()
        cur.beginEditBlock()
        if step < 0:
            other = doc.findBlockByNumber(a - 1).text()
            self._lines_cursor(a - 1, b).insertText("\n".join(lines + [other]))
            a, b = a - 1, b - 1
        else:
            other = doc.findBlockByNumber(b + 1).text()
            self._lines_cursor(a, b + 1).insertText("\n".join([other] + lines))
            a, b = a + 1, b + 1
        cur.endEditBlock()
        self._select_lines(a, b)

    def copy_lines(self, step: int) -> None:
        a, b = self._line_span()
        doc = self.document()
        lines = [doc.findBlockByNumber(n).text() for n in range(a, b + 1)]
        cur = self.textCursor()
        cur.beginEditBlock()
        self._lines_cursor(a, b).insertText("\n".join(lines + lines))
        cur.endEditBlock()
        if step > 0:
            a, b = b + 1, b + 1 + (b - a)
        self._select_lines(a, b)

    def delete_lines(self) -> None:
        a, b = self._line_span()
        doc = self.document()
        cur = QTextCursor(doc.findBlockByNumber(a))
        if b + 1 < doc.blockCount():
            cur.setPosition(doc.findBlockByNumber(b + 1).position(), QTextCursor.MoveMode.KeepAnchor)
        else:
            if a > 0:
                prev = doc.findBlockByNumber(a - 1)
                cur.setPosition(prev.position() + prev.length() - 1)
            last = doc.findBlockByNumber(b)
            cur.setPosition(last.position() + last.length() - 1, QTextCursor.MoveMode.KeepAnchor)
        cur.removeSelectedText()
        self.setTextCursor(cur)

    # ── Keys ──
    def event(self, e) -> bool:
        if e.type() == QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) \
                and e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.cycle_asked.emit(-1 if e.key() == Qt.Key.Key_Backtab
                                  or e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
            return True
        return super().event(e)

    def wheelEvent(self, e) -> None:
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_asked.emit(1 if e.angleDelta().y() > 0 else -1)
            return
        super().wheelEvent(e)

    def keyPressEvent(self, e) -> None:
        key, mods = e.key(), e.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        alt = bool(mods & Qt.KeyboardModifier.AltModifier)
        cur = self.textCursor()
        if e.matches(QKeySequence.StandardKey.Save):
            self.save_asked.emit()
            return
        if ctrl and not shift and not alt and key == Qt.Key.Key_K:
            self.claude_asked.emit("edit")
            return
        if ctrl and key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_asked.emit(1)
            return
        if ctrl and key == Qt.Key.Key_Minus:
            self.zoom_asked.emit(-1)
            return
        if ctrl and key == Qt.Key.Key_0:
            self.zoom_asked.emit(0)
            return
        if ctrl and key in (Qt.Key.Key_Slash, Qt.Key.Key_Colon):
            self.toggle_comment()
            return
        if alt and key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            step = -1 if key == Qt.Key.Key_Up else 1
            (self.copy_lines if shift else self.move_lines)(step)
            return
        if ctrl and shift and key == Qt.Key.Key_K:
            self.delete_lines()
            return
        if key == Qt.Key.Key_Backtab:
            self.indent_lines(back=True)
            return
        if key == Qt.Key.Key_Tab and not ctrl:
            if cur.hasSelection() and self._line_span()[0] != self._line_span()[1]:
                self.indent_lines(back=False)
            else:
                cur.insertText(self.indent)
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._newline(cur, ctrl, shift)
            return
        if key == Qt.Key.Key_Backspace and not mods and not cur.hasSelection():
            if self._backspace(cur):
                return
        if key == Qt.Key.Key_Home and not ctrl:
            self._home(shift)
            return
        text = e.text()
        if text and not ctrl and not alt and self.lang not in ("text",):
            if self._pairs(cur, text):
                return
        super().keyPressEvent(e)

    def _newline(self, cur: QTextCursor, ctrl: bool, shift: bool) -> None:
        line = cur.block().text()
        indent = line[:len(line) - len(line.lstrip())]
        if ctrl:                                   # a new line below / above, not split
            cur.beginEditBlock()
            if shift:
                cur.movePosition(QTextCursor.MoveOperation.StartOfBlock)
                cur.insertText(indent + "\n")
                cur.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
            else:
                cur.movePosition(QTextCursor.MoveOperation.EndOfBlock)
                cur.insertText("\n" + indent)
            cur.endEditBlock()
            self.setTextCursor(cur)
            return
        before = line[:cur.positionInBlock()]
        after = line[cur.positionInBlock():]
        stripped = before.rstrip()
        opens = stripped.endswith(("{", "[", "("))
        more = opens or (self.lang in ("python", "yaml") and stripped.endswith(":"))
        cur.beginEditBlock()
        if opens and after.strip()[:1] == self._OPEN[stripped[-1]]:
            cur.insertText("\n" + indent + self.indent + "\n" + indent)
            cur.movePosition(QTextCursor.MoveOperation.PreviousBlock)
            cur.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        else:
            cur.insertText("\n" + indent + (self.indent if more else ""))
        cur.endEditBlock()
        self.setTextCursor(cur)
        self.ensureCursorVisible()

    def _backspace(self, cur: QTextCursor) -> bool:
        col = cur.positionInBlock()
        line = cur.block().text()
        before = line[:col]
        if col and self.indent != "\t" and before and not before.strip(" "):
            k = (col - 1) % self._unit() + 1
            cur.movePosition(QTextCursor.MoveOperation.PreviousCharacter,
                             QTextCursor.MoveMode.KeepAnchor, k)
            cur.removeSelectedText()
            return True
        if 0 < col < len(line):
            pair = line[col - 1] + line[col]
            if pair in ("()", "[]", "{}", '""', "''", "``"):
                cur.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
                cur.movePosition(QTextCursor.MoveOperation.NextCharacter,
                                 QTextCursor.MoveMode.KeepAnchor, 2)
                cur.removeSelectedText()
                return True
        return False

    def _home(self, shift: bool) -> None:
        cur = self.textCursor()
        line = cur.block().text()
        first = len(line) - len(line.lstrip())
        col = cur.positionInBlock()
        target = 0 if col == first else first
        mode = QTextCursor.MoveMode.KeepAnchor if shift else QTextCursor.MoveMode.MoveAnchor
        cur.setPosition(cur.block().position() + target, mode)
        self.setTextCursor(cur)

    def _pairs(self, cur: QTextCursor, t: str) -> bool:
        line = cur.block().text()
        col = cur.positionInBlock()
        nxt = line[col:col + 1]
        prev = line[col - 1:col] if col else ""
        closers = set(self._OPEN.values())
        if t in closers or (t in self._QUOTES and nxt == t and not cur.hasSelection()):
            if nxt == t:
                cur.movePosition(QTextCursor.MoveOperation.NextCharacter)
                self.setTextCursor(cur)
                return True
            return False
        closing = self._OPEN.get(t) or (t if t in self._QUOTES else "")
        if not closing:
            return False
        if t == "`" and self.lang not in ("javascript", "typescript", "markdown", "go", "shell"):
            return False
        if cur.hasSelection():
            text = cur.selectedText()
            cur.insertText(t + text + closing)
            return True
        if t in self._QUOTES:
            if (prev.isalnum() or prev in ("_", t)) or self.lang == "markdown":
                return False
        if nxt and not nxt.isspace() and nxt not in closers and nxt not in ",;:":
            return False
        cur.insertText(t + closing)
        cur.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
        self.setTextCursor(cur)
        return True


class _ImageView(QScrollArea):
    """A picture opened from the explorer."""

    def __init__(self, path: str):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setStyleSheet(f"QScrollArea {{ background: {C.INPUT}; border: none; }}"
                           + _scroll_css())
        box = QWidget()
        box.setStyleSheet(f"background: {C.INPUT};")
        lay = QVBoxLayout(box)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pic = QLabel()
        pm = QPixmap(path)
        info = _text_label(8, C.TEXT_DIM)
        if pm.isNull():
            pic.setText("Image illisible")
            pic.setStyleSheet(f"color: {C.TEXT_DIM};")
        else:
            pic.setPixmap(pm)
            info.setText(f"{pm.width()} × {pm.height()} px · "
                         f"{os.path.getsize(path) // 1024} Ko")
        lay.addWidget(pic, alignment=Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(info, alignment=Qt.AlignmentFlag.AlignCenter)
        self.setWidget(box)


class _Doc:
    """One tab: a file (or a file not saved yet) and its view."""

    def __init__(self, ident: int, path: str, kind: str, widget: QWidget):
        self.id = ident
        self.path = path              # absolute; '' while untitled
        self.kind = kind              # "text" | "image"
        self.widget = widget
        self.title = Path(path).name if path else ""
        self.lang = api.language(path) if path else "text"
        self.encoding = "utf-8"
        self.eol = "\n"
        self.mtime = 0.0
        self.gone = False             # deleted on disk
        self.conflict = False         # changed on disk while changed here too
        self.close_btn: "_TabClose | None" = None

    @property
    def view(self) -> _CodeView | None:
        return self.widget if self.kind == "text" else None

    def dirty(self) -> bool:
        return self.kind == "text" and self.widget.document().isModified()


class _TabClose(QToolButton):
    """The end of a tab: ✕ closes it; ● says it has changes not saved (and
    turns into ✕ under the mouse)."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(18, 18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Fermer (Ctrl+W)")
        self.dirty = False
        self._hover = False
        self.setStyleSheet("QToolButton { background: transparent; border: none; }")

    def set_dirty(self, on: bool) -> None:
        self.dirty = on
        self.update()

    def enterEvent(self, e) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, e) -> None:
        self._hover = False
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._hover:
            p.setBrush(qcol(C.PANEL2))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 4, 4)
        if self.dirty and not self._hover:
            p.setBrush(qcol(C.PRI))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(self.rect().center(), 4, 4)
        else:
            p.setPen(qcol(C.WHITE if self._hover else C.TEXT_DIM, 255))
            c = self.rect().center()
            p.drawLine(c.x() - 4, c.y() - 4, c.x() + 4, c.y() + 4)
            p.drawLine(c.x() - 4, c.y() + 4, c.x() + 4, c.y() - 4)
        p.end()


# ── Explorer ─────────────────────────────────────────────────────────────────

class _TreeFilter(QSortFilterProxyModel):
    """The folder's tree without what nobody opens by hand, folders first,
    with the editor's own icons (drawn here, on the window's thread)."""

    def __init__(self):
        super().__init__()
        self._icons: dict[str, object] = {}
        self.setDynamicSortFilter(True)

    def filterAcceptsRow(self, row: int, parent: QModelIndex) -> bool:
        m = self.sourceModel()
        return m.fileName(m.index(row, 0, parent)) not in api.HIDDEN_NAMES

    def lessThan(self, a: QModelIndex, b: QModelIndex) -> bool:
        m = self.sourceModel()
        da, db = m.isDir(a), m.isDir(b)
        if da != db:
            return da
        return m.fileName(a).lower() < m.fileName(b).lower()

    def icon_for(self, name: str, is_dir: bool):
        colour = C.PRI_DIM if is_dir else _file_colour(name)
        key = ("d" if is_dir else "f") + colour
        if key not in self._icons:
            self._icons[key] = _line_icon("folder" if is_dir else "doc", colour, 16)
        return self._icons[key]

    _DECORATION = (Qt.ItemDataRole.DecorationRole, Qt.ItemDataRole.DecorationRole.value)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if role in self._DECORATION and index.column() == 0:
            src = self.mapToSource(index)
            m = self.sourceModel()
            return self.icon_for(m.fileName(src), m.isDir(src))
        return super().data(index, role)


# ── Popups and bars ──────────────────────────────────────────────────────────

def _fuzzy(query: str, files: list[str], limit: int = 60) -> list[str]:
    """Files whose path holds the letters of `query` in order, the best
    first: the query whole in the file name, then letters close together."""
    q = query.strip().lower().replace("\\", "/").replace(" ", "")
    if not q:
        return files[:limit]
    rx = re.compile(".*?".join(map(re.escape, q)))
    scored = []
    for f in files:
        low = f.lower()
        m = rx.search(low)
        if not m:
            continue
        base = low.rsplit("/", 1)[-1]
        score = 0
        if q in base:
            score += 200 - len(base) + (50 if base.startswith(q) else 0)
        elif q in low:
            score += 80
        score -= (m.end() - m.start()) - len(q)
        scored.append((-score, len(f), f))
    scored.sort()
    return [f for *_, f in scored[:limit]]


class _Picker(QFrame):
    """The box at the top of the editor: a file of the folder (Ctrl+P), a
    line (Ctrl+G), or a choice from a list."""

    chosen = pyqtSignal(str, str)        # (mode, value)

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("EdPicker")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            QFrame#EdPicker {{ background: {C.PANEL2}; border: 1px solid {C.PRI_DIM};
                border-radius: 8px; }}
            QListWidget {{ background: transparent; color: {C.TEXT}; border: none; outline: 0; }}
            QListWidget::item {{ padding: 4px 8px; border-radius: 4px; }}
            QListWidget::item:selected {{ background: {C.PRI_GHO}; color: {C.WHITE}; }}
        """ + _field_css() + _scroll_css())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)
        self.field = QLineEdit()
        self.field.setFont(_font(9))
        self.field.setFixedHeight(30)
        self.field.installEventFilter(self)
        self.field.textChanged.connect(self._filter)
        self.field.returnPressed.connect(self._accept)
        lay.addWidget(self.field)
        self.list = QListWidget()
        self.list.setFont(_font(9))
        self.list.itemActivated.connect(lambda _i: self._accept())
        self.list.itemClicked.connect(lambda _i: self._accept())
        lay.addWidget(self.list)
        self.note = _text_label(8, C.TEXT_DIM)
        lay.addWidget(self.note)
        self._mode = ""
        self._items: list[tuple[str, str]] = []
        self._files: list[str] = []
        self.hide()

    def eventFilter(self, obj, e) -> bool:
        if obj is self.field:
            if _takes_escape(e):
                e.accept()
                return True
            if e.type() == QEvent.Type.KeyPress:
                if e.key() == Qt.Key.Key_Escape:
                    self.close_box()
                    return True
                if e.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up) and self.list.count():
                    r = self.list.currentRow() + (1 if e.key() == Qt.Key.Key_Down else -1)
                    self.list.setCurrentRow(max(0, min(self.list.count() - 1, r)))
                    return True
            if e.type() == QEvent.Type.FocusOut and not self.list.hasFocus():
                QTimer.singleShot(150, self._maybe_close)
        return super().eventFilter(obj, e)

    def _maybe_close(self) -> None:
        if not (self.field.hasFocus() or self.list.hasFocus()):
            self.close_box()

    def _place(self) -> None:
        par = self.parentWidget()
        w = min(560, par.width() - 40)
        rows = min(self.list.count(), 12) if self.list.isVisible() else 0
        h = 30 + 16 + (rows * 26 + 8 if rows else 0) + (22 if self.note.text() else 0)
        self.setGeometry((par.width() - w) // 2, 8, w, h)

    def open_files(self, files: list[str] | None, note: str = "") -> None:
        self._mode = "file"
        self._files = files or []
        self.field.setPlaceholderText("Ouvrir un fichier du dossier — tape une partie de son nom")
        self.note.setText(note)
        self.list.show()
        self._show()

    def set_files(self, files: list[str], note: str = "") -> None:
        if self._mode == "file" and self.isVisible():
            self._files = files
            self.note.setText(note)
            self._filter()

    def open_line(self, last: int) -> None:
        self._mode = "line"
        self.field.setPlaceholderText(f"Aller à la ligne (1 – {last})")
        self.note.setText("")
        self.list.hide()
        self._show()

    def open_list(self, items: list[tuple[str, str]], placeholder: str, mode: str) -> None:
        self._mode = mode
        self._items = items
        self.field.setPlaceholderText(placeholder)
        self.note.setText("")
        self.list.show()
        self._show()

    def _show(self) -> None:
        self.field.blockSignals(True)
        self.field.clear()
        self.field.blockSignals(False)
        self._filter()
        self.show()
        self.raise_()
        self.field.setFocus()

    def _filter(self) -> None:
        self.list.clear()
        q = self.field.text()
        if self._mode == "file":
            for rel in _fuzzy(q, self._files):
                name, _, folder = rel.rpartition("/")[::-1] if "/" in rel else (rel, "", "")
                it = QListWidgetItem(f"{name}      {folder}" if folder else name)
                it.setData(Qt.ItemDataRole.UserRole, rel)
                it.setToolTip(rel)
                self.list.addItem(it)
        elif self._mode != "line":
            low = q.lower()
            for text, value in self._items:
                if low in text.lower():
                    it = QListWidgetItem(text)
                    it.setData(Qt.ItemDataRole.UserRole, value)
                    self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._place()

    def _accept(self) -> None:
        if self._mode == "line":
            value = self.field.text().strip()
        else:
            it = self.list.currentItem()
            if it is None:
                return
            value = it.data(Qt.ItemDataRole.UserRole)
        mode = self._mode
        self.close_box()
        self.chosen.emit(mode, value)

    def close_box(self) -> None:
        self.hide()
        self._mode = ""


class _FindBar(QFrame):
    """Find (Ctrl+F) and replace (Ctrl+H) in the open file."""

    changed = pyqtSignal()
    step = pyqtSignal(bool)              # True: next
    replace_one = pyqtSignal()
    replace_all = pyqtSignal()
    closed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setObjectName("EdFind")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QFrame#EdFind {{ background: {C.PANEL}; "
                           f"border-bottom: 1px solid {C.BORDER}; }}" + _field_css())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(5)
        row = QHBoxLayout()
        row.setSpacing(5)
        self.field = QLineEdit()
        self.field.setPlaceholderText("Rechercher")
        self.field.setFont(_font(9))
        self.field.setFixedHeight(26)
        self.field.installEventFilter(self)
        self.field.textChanged.connect(self.changed.emit)
        self.field.returnPressed.connect(lambda: self.step.emit(
            not (QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)))
        row.addWidget(self.field, 1)
        self.case = _chip("Aa", "Respecter la casse")
        self.word = _chip("ab", "Mot entier")
        self.regex = _chip(".*", "Expression régulière")
        for c in (self.case, self.word, self.regex):
            c.toggled.connect(self.changed.emit)
            row.addWidget(c)
        self.count = _text_label(8, C.TEXT_DIM)
        self.count.setMinimumWidth(80)
        self.count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.count)
        up = _small_button("↑", "Précédent (Maj+Entrée, Maj+F3)", h=24)
        up.clicked.connect(lambda: self.step.emit(False))
        down = _small_button("↓", "Suivant (Entrée, F3)", h=24)
        down.clicked.connect(lambda: self.step.emit(True))
        self.toggle_btn = _small_button("⇄", "Remplacer (Ctrl+H)", h=24)
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.toggled.connect(self.set_replace)
        close = _small_button("✕", "Fermer (Échap)", h=24)
        close.clicked.connect(self.close_bar)
        for b in (up, down, self.toggle_btn, close):
            row.addWidget(b)
        lay.addLayout(row)
        self.rrow = QWidget()
        rr = QHBoxLayout(self.rrow)
        rr.setContentsMargins(0, 0, 0, 0)
        rr.setSpacing(5)
        self.rfield = QLineEdit()
        self.rfield.setPlaceholderText("Remplacer par  ($1 pour un groupe en mode .*)")
        self.rfield.setFont(_font(9))
        self.rfield.setFixedHeight(26)
        self.rfield.installEventFilter(self)
        self.rfield.returnPressed.connect(self.replace_one.emit)
        rr.addWidget(self.rfield, 1)
        one = _small_button("REMPLACER", "Remplacer celui-ci et aller au suivant", h=24)
        one.clicked.connect(self.replace_one.emit)
        every = _small_button("TOUT", "Tout remplacer (une seule annulation : Ctrl+Z)", h=24)
        every.clicked.connect(self.replace_all.emit)
        rr.addWidget(one)
        rr.addWidget(every)
        lay.addWidget(self.rrow)
        self.rrow.hide()
        self.hide()

    def eventFilter(self, obj, e) -> bool:
        if _takes_escape(e):
            e.accept()
            return True
        if e.type() == QEvent.Type.KeyPress and e.key() == Qt.Key.Key_Escape:
            self.close_bar()
            return True
        return super().eventFilter(obj, e)

    def set_replace(self, on: bool) -> None:
        self.rrow.setVisible(on)
        if self.toggle_btn.isChecked() != on:
            self.toggle_btn.setChecked(on)

    def set_count(self, text: str, bad: bool = False) -> None:
        self.count.setText(text)
        self.count.setStyleSheet(f"color: {C.RED if bad else C.TEXT_DIM}; background: transparent;")

    def close_bar(self) -> None:
        self.hide()
        self.closed.emit()


class _Banner(QFrame):
    """A question about one tab, over the text: changes not saved, a file
    changed or deleted on disk."""

    def __init__(self):
        super().__init__()
        self.setObjectName("EdBanner")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QFrame#EdBanner {{ background: {C.WARN_BG}; "
                           f"border-bottom: 1px solid {C.ACC2}; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 10, 6)
        lay.setSpacing(8)
        self.text = _text_label(9, C.TEXT)
        self.text.setWordWrap(True)
        lay.addWidget(self.text, 1)
        self.buttons = [_small_button("", h=24) for _ in range(3)]
        for b in self.buttons:
            lay.addWidget(b)
        self.doc: _Doc | None = None
        self.kind = ""
        self.hide()

    def ask(self, doc: _Doc, kind: str, text: str, actions: list[tuple[str, object]]) -> None:
        self.doc, self.kind = doc, kind
        self.text.setText(text)
        for b, act in itertools.zip_longest(self.buttons, actions):
            if b is None:
                break
            try:
                b.clicked.disconnect()
            except TypeError:
                pass
            if act is None:
                b.hide()
                continue
            b.setText(act[0])
            b.clicked.connect(act[1])
            b.show()
        self.show()

    def done(self) -> None:
        self.doc, self.kind = None, ""
        self.hide()


# ── The terminal ─────────────────────────────────────────────────────────────

class _CommandLine(QLineEdit):
    """The terminal's field: ↑/↓ go through the commands already typed."""

    def __init__(self, history: list[str]):
        super().__init__()
        self.history = history
        self._at = len(history)

    def keyPressEvent(self, e) -> None:
        if e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) and self.history:
            self._at = max(0, min(len(self.history), self._at + (-1 if e.key() == Qt.Key.Key_Up else 1)))
            self.setText(self.history[self._at] if self._at < len(self.history) else "")
            return
        super().keyPressEvent(e)

    def remember(self, line: str) -> None:
        if line and (not self.history or self.history[-1] != line):
            self.history.append(line)
            del self.history[:-60]
        self._at = len(self.history)


class _Terminal(QFrame):
    """Under the editor: what a command prints, and the field to type one."""

    closed = pyqtSignal()
    run_file = pyqtSignal()
    _chunk = pyqtSignal(str)
    _ended = pyqtSignal(int, float, bool)

    def __init__(self, history: list[str]):
        super().__init__()
        self.setObjectName("EdTerm")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QFrame#EdTerm {{ background: {C.PANEL}; "
                           f"border-top: 1px solid {C.BORDER}; }}")
        self.cwd = str(Path.home())
        self.home = self.cwd                 # where `cd` alone goes: the open folder
        self.run: api.Run | None = None
        self._after_note = False
        self._buf: list[str] = []
        self._lock = threading.Lock()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 8)
        lay.setSpacing(5)
        head = QHBoxLayout()
        head.setSpacing(6)
        t = _caps(8, C.PRI, spacing=1.6)
        t.setText("TERMINAL")
        head.addWidget(t)
        self.state = _shrinkable(_text_label(8, C.TEXT_DIM))
        head.addWidget(self.state, 1)
        self.run_btn = _small_button("▶  EXÉCUTER LE FICHIER", "Enregistrer et exécuter le fichier "
                                     "ouvert (F5)", h=24)
        self.run_btn.clicked.connect(self.run_file.emit)
        self.stop_btn = _small_button("■  ARRÊTER", "Arrêter la commande", C.MUTED_C, h=24)
        self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.setEnabled(False)
        clear = _small_button("EFFACER", "Vider le terminal", h=24)
        clear.clicked.connect(self.clear)
        close = _small_button("✕", "Masquer le terminal (Ctrl+J)", h=24)
        close.clicked.connect(self.closed.emit)
        for b in (self.run_btn, self.stop_btn, clear, close):
            head.addWidget(b)
        lay.addLayout(head)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setFont(_mono(9))
        self.out.setMaximumBlockCount(5000)
        self.out.setFrameShape(QFrame.Shape.NoFrame)
        self.out.setStyleSheet(f"QPlainTextEdit {{ background: {C.INPUT}; color: {C.TEXT}; "
                               f"border: 1px solid {C.BORDER}; border-radius: 4px; padding: 4px; }}"
                               + _scroll_css())
        lay.addWidget(self.out, 1)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.prompt = _text_label(8, C.PRI)
        self.prompt.setFont(_mono(9))
        row.addWidget(self.prompt)
        self.field = _CommandLine(history)
        self.field.setFont(_mono(9))
        self.field.setFixedHeight(26)
        self.field.setStyleSheet(_field_css())
        self.field.returnPressed.connect(self._enter)
        row.addWidget(self.field, 1)
        lay.addLayout(row)
        self._chunk.connect(self._take)
        self._ended.connect(self._on_end)
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._flush)
        self._timer.start()
        self.set_cwd(self.cwd)

    def set_cwd(self, path: str) -> None:
        self.cwd = path
        parts = Path(path).parts
        shown = "/".join(parts[-2:]) if len(parts) > 2 else path
        self.prompt.setText(f"{shown} $")
        self.prompt.setToolTip(path)
        self._idle_state()

    def _idle_state(self) -> None:
        if not (self.run and self.run.running):
            self.state.setText("Les commandes s'exécutent dans ce dossier. ↑ ↓ : les précédentes.")
            self.field.setPlaceholderText("Une commande, puis Entrée   (ex. pytest, npm run dev, git status)")

    def note(self, text: str, colour: str = "") -> None:
        """A line of the terminal's own (the command, how it ended), in colour,
        on a line of its own."""
        self._flush()
        cur = self.out.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        if cur.block().text():
            cur.insertBlock()
        fmt = QTextCharFormat()
        fmt.setForeground(qcol(colour or C.TEXT_DIM))
        cur.insertText(text, fmt)
        self._after_note = True
        self._bottom()

    def _bottom(self) -> None:
        sb = self.out.verticalScrollBar()
        sb.setValue(sb.maximum())

    def clear(self) -> None:
        self.out.clear()

    def busy(self) -> bool:
        return bool(self.run and self.run.running)

    def start(self, args: list[str], cwd: str, shown: str) -> bool:
        if self.busy():
            self.note("Une commande tourne encore : ■ ARRÊTER d'abord.", C.ACC2)
            return False
        self.note(f"$ {shown}", C.PRI)
        try:
            self.run = api.Run(args, cwd, self._chunk.emit,
                               lambda c, s, st: self._ended.emit(c, s, st))
        except api.EditorError as e:
            self.note(str(e), C.RED)
            return False
        self.stop_btn.setEnabled(True)
        self.state.setText(f"En cours : {shown}")
        self.field.setPlaceholderText("Ce que tu tapes ici va au programme (Entrée)")
        return True

    def _enter(self) -> None:
        line = self.field.text()
        self.field.clear()
        if self.busy():
            self.run.write(line + "\n")
            self._take(line + "\n")          # no terminal echoes it: shown here
            return
        line = line.strip()
        if not line:
            return
        self.field.remember(line)
        if line in ("clear", "cls"):
            self.clear()
            return
        m = re.match(r"^cd(?:\s+(.*))?$", line)
        if m:
            target = (m.group(1) or "").strip().strip("\"'")
            new = os.path.normpath(os.path.join(self.cwd, os.path.expanduser(target or self.home)))
            if os.path.isdir(new):
                self.set_cwd(new)
                self.note(f"$ cd {target}", C.PRI)
            else:
                self.note(f"cd : pas de dossier « {target} »", C.RED)
            return
        self.start(api.shell_command(line), self.cwd, line)

    def _take(self, text: str) -> None:
        with self._lock:
            self._buf.append(text)

    def _flush(self) -> None:
        with self._lock:
            if not self._buf:
                return
            text = "".join(self._buf)
            self._buf.clear()
        sb = self.out.verticalScrollBar()
        at_end = sb.value() >= sb.maximum() - 4
        cur = self.out.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        if self._after_note:
            cur.insertBlock()
            self._after_note = False
        cur.insertText(text, QTextCharFormat())
        if at_end:
            self._bottom()

    def _on_end(self, code: int, seconds: float, stopped: bool) -> None:
        self._flush()
        if stopped:
            self.note("— arrêté", C.ACC2)
        else:
            self.note(f"— terminé · code {code} · {seconds:.1f} s".replace(".", ","),
                      C.GREEN if code == 0 else C.RED)
        self.stop_btn.setEnabled(False)
        self._idle_state()

    def stop(self) -> None:
        if self.run:
            self.run.stop()


# ── Claude ───────────────────────────────────────────────────────────────────

def _inline_md(text: str) -> str:
    out, keep = [], []

    def hold(m):
        keep.append(m.group(1))
        return f"\x00{len(keep) - 1}\x00"
    text = re.sub(r"`([^`]+)`", hold, text)
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: f"<b>{m.group(1) or m.group(2)}</b>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?!\w)", r"<i>\1</i>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", text)
    mono = _mono(9).family()

    def back(m):
        return (f'<span style="color:{C.GREEN}; font-family:\'{mono}\'">'
                f"{html.escape(keep[int(m.group(1))])}</span>")
    out.append(re.sub(r"\x00(\d+)\x00", back, text))
    return "".join(out)


def _md_html(text: str, codes: list[str]) -> str:
    """Claude's Markdown as the panel shows it. Each code block is stored in
    `codes`, with links to copy it or put it in the file."""
    out: list[str] = []
    para: list[str] = []
    mono = _mono(9).family()

    def flush():
        if para:
            out.append(f"<p>{'<br>'.join(para)}</p>")
            para.clear()
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if _FENCE.match(line):
            flush()
            j, buf = i + 1, []
            while j < len(lines) and not _FENCE.match(lines[j]):
                buf.append(lines[j])
                j += 1
            n = len(codes)
            codes.append("\n".join(buf))
            out.append(
                f'<table width="100%" cellspacing="0" cellpadding="7" bgcolor="{C.INPUT}">'
                f'<tr><td><pre style="font-family:\'{mono}\'; color:{C.TEXT}; margin:0">'
                f"{html.escape(chr(10).join(buf))}</pre></td></tr></table>"
                f'<p style="margin-top:2px"><a href="copy:{n}">copier</a> &nbsp;·&nbsp; '
                f'<a href="insert:{n}">insérer au curseur</a></p>')
            i = j + 1
            continue
        h = re.match(r"^\s{0,3}#{1,6}\s+(.*)", line)
        b = re.match(r"^\s*[-*+]\s+(.*)", line)
        o = re.match(r"^\s*(\d+)[.)]\s+(.*)", line)
        if h:
            flush()
            out.append(f'<p><b style="color:{C.WHITE}">{_inline_md(h.group(1))}</b></p>')
        elif b:
            flush()
            out.append(f'<p style="margin:1px 0 1px 10px">•&nbsp; {_inline_md(b.group(1))}</p>')
        elif o:
            flush()
            out.append(f'<p style="margin:1px 0 1px 10px">{o.group(1)}.&nbsp; '
                       f"{_inline_md(o.group(2))}</p>")
        elif not line.strip():
            flush()
        else:
            para.append(_inline_md(line))
        i += 1
    flush()
    return "".join(out)


class _PromptEdit(QPlainTextEdit):
    """Where the request is written: Enter sends, Shift+Enter goes to the line."""

    submitted = pyqtSignal()

    def keyPressEvent(self, e) -> None:
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and \
                not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.submitted.emit()
            return
        super().keyPressEvent(e)


class _ClaudePanel(QFrame):
    """The column on the right: Claude, and only Claude, codes here."""

    closed = pyqtSignal()
    _answered = pyqtSignal(object)
    _proposed = pyqtSignal(object, object)
    _finished = pyqtSignal(object)
    _failed = pyqtSignal(str)
    _working = pyqtSignal(str)

    MODES = (("ask", "DEMANDER", "Une question sur le fichier ou la sélection. Rien n'est modifié."),
             ("edit", "MODIFIER", "Claude prépare le changement du fichier ouvert : tu vois le "
                                  "diff, puis tu appliques ou non."),
             ("task", "TÂCHE", "Claude Code travaille dans le dossier : plusieurs fichiers, "
                               "commandes, tests. Les fichiers ouverts sont enregistrés avant."))
    _HINTS = {"ask": "Ta question…   (Entrée : envoyer · Maj+Entrée : à la ligne)",
              "edit": "Le changement à faire…   ex. « gère le cas où la liste est vide »",
              "task": "Le travail à faire…   ex. « ajoute des tests pour utils.py et lance-les »"}

    def __init__(self, page: "EditorPage"):
        super().__init__()
        self.page = page
        self.setObjectName("EdClaude")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QFrame#EdClaude {{ background: {C.PANEL}; "
                           f"border-left: 1px solid {C.BORDER}; }}")
        self.setMinimumWidth(280)
        self._mode = "edit"
        self._model = api.default_model()
        self._msgs: list[dict] = []
        self._codes: list[str] = []
        self._links: list[str] = []
        self._history: list[tuple[str, str]] = []
        self._cancel: threading.Event | None = None
        self._busy_since = 0.0
        self._proposal: api.Proposal | None = None
        self._proposal_doc: _Doc | None = None
        self._live: dict | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(6)
        icon = QLabel()
        icon.setPixmap(_icon_pixmap("spark", C.PURPLE, 16))
        head.addWidget(icon)
        t = _caps(10, C.WHITE, spacing=2.0)
        t.setText("CLAUDE")
        head.addWidget(t)
        self.dot = QLabel("●")
        self.dot.setFont(_font(8))
        head.addWidget(self.dot)
        head.addStretch()
        self.model_btns: dict[str, QPushButton] = {}
        for key, name in api.MODELS:
            b = _chip(name.upper(), {"opus": "Le plus capable — le plus de tokens",
                                     "sonnet": "Rapide et solide pour la plupart du code",
                                     "haiku": "Le plus léger — pour les petites questions"}[key])
            b.clicked.connect(lambda _c=False, k=key: self._set_model(k))
            head.addWidget(b)
            self.model_btns[key] = b
        lay.addLayout(head)
        top2 = QHBoxLayout()
        top2.setSpacing(6)
        self.note = _text_label(8, C.TEXT_DIM)
        self.note.setWordWrap(True)
        top2.addWidget(self.note, 1)
        new = QPushButton("NOUVELLE CONVERSATION")
        new.setFont(_font(7, QFont.Weight.Bold))
        new.setCursor(Qt.CursorShape.PointingHandCursor)
        new.setStyleSheet(f"QPushButton {{ background: transparent; color: {C.PRI}; border: none; }}"
                          f"QPushButton:hover {{ color: {C.WHITE}; }}")
        new.clicked.connect(self.reset)
        top2.addWidget(new, alignment=Qt.AlignmentFlag.AlignTop)
        hide = QPushButton("✕")
        hide.setToolTip("Masquer Claude (Ctrl+Maj+L)")
        hide.setFont(_font(8, QFont.Weight.Bold))
        hide.setCursor(Qt.CursorShape.PointingHandCursor)
        hide.setStyleSheet(f"QPushButton {{ background: transparent; color: {C.TEXT_DIM}; "
                           f"border: none; }} QPushButton:hover {{ color: {C.PRI}; }}")
        hide.clicked.connect(self.closed.emit)
        top2.addWidget(hide, alignment=Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top2)

        modes = QHBoxLayout()
        modes.setSpacing(6)
        self.mode_btns: dict[str, QPushButton] = {}
        for key, name, tip in self.MODES:
            b = _chip(name, tip)
            b.setFixedHeight(26)
            b.clicked.connect(lambda _c=False, k=key: self.set_mode(k))
            modes.addWidget(b, 1)
            self.mode_btns[key] = b
        lay.addLayout(modes)
        self.tip = _text_label(8, C.TEXT_MED)
        self.tip.setWordWrap(True)
        lay.addWidget(self.tip)

        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.setOpenExternalLinks(False)
        self.view.anchorClicked.connect(self._link)
        self.view.setFont(_font(9))
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setStyleSheet(f"QTextBrowser {{ background: transparent; color: {C.TEXT}; "
                                f"border: none; }}" + _scroll_css())
        self.view.document().setDefaultStyleSheet(
            f"a {{ color: {C.PRI}; text-decoration: none; }} p {{ margin: 3px 0; }}")
        lay.addWidget(self.view, 1)

        # The proposal of MODIFIER: the diff, and the choice.
        self.prop = QFrame()
        self.prop.setObjectName("EdProp")
        self.prop.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.prop.setStyleSheet(f"QFrame#EdProp {{ background: {C.PANEL2}; "
                                f"border: 1px solid {C.PRI_DIM}; border-radius: 6px; }}")
        pl = QVBoxLayout(self.prop)
        pl.setContentsMargins(8, 7, 8, 8)
        pl.setSpacing(6)
        self.prop_title = _text_label(8, C.WHITE)
        self.prop_title.setWordWrap(True)
        pl.addWidget(self.prop_title)
        self.diff = QPlainTextEdit()
        self.diff.setReadOnly(True)
        self.diff.setFont(_mono(8))
        self.diff.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.diff.setFrameShape(QFrame.Shape.NoFrame)
        self.diff.setStyleSheet(f"QPlainTextEdit {{ background: {C.INPUT}; color: {C.TEXT_MED}; "
                                f"border: none; border-radius: 4px; padding: 4px; }}" + _scroll_css())
        self.diff.setMinimumHeight(90)
        self.diff.setMaximumHeight(260)
        self._diff_syntax = _DiffSyntax(self.diff.document())
        pl.addWidget(self.diff)
        pr = QHBoxLayout()
        pr.setSpacing(6)
        self.apply_btn = _primary_button("✓  APPLIQUER")
        self.apply_btn.setToolTip("Mettre ces changements dans le fichier (Ctrl+Z pour revenir)")
        self.apply_btn.clicked.connect(self._apply)
        no = _small_button("✕  REJETER", "Ne rien changer")
        no.clicked.connect(self._reject)
        pr.addWidget(self.apply_btn, 1)
        pr.addWidget(no)
        pl.addLayout(pr)
        self.prop.hide()
        lay.addWidget(self.prop)

        self.context = _shrinkable(_text_label(8, C.TEXT_DIM))
        lay.addWidget(self.context)
        self.input = _PromptEdit()
        self.input.setFont(_font(9))
        self.input.setFixedHeight(76)
        self.input.setStyleSheet(f"QPlainTextEdit {{ background: {C.INPUT}; color: {C.TEXT}; "
                                 f"border: 1px solid {C.BORDER}; border-radius: 6px; padding: 4px; }}"
                                 f"QPlainTextEdit:focus {{ border: 1px solid {C.PRI}; }}"
                                 + _scroll_css())
        self.input.submitted.connect(self.send)
        lay.addWidget(self.input)
        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        self.cost = _text_label(7, C.TEXT_DIM)
        self.cost.setWordWrap(True)
        bottom.addWidget(self.cost, 1)
        self.stop_btn = _small_button("■  ARRÊTER", "Arrêter Claude", C.MUTED_C)
        self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.hide()
        bottom.addWidget(self.stop_btn)
        self.send_btn = _primary_button("ENVOYER")
        self.send_btn.clicked.connect(self.send)
        bottom.addWidget(self.send_btn)
        lay.addLayout(bottom)

        self._answered.connect(self._on_answer)
        self._proposed.connect(self._on_proposal)
        self._finished.connect(self._on_task)
        self._failed.connect(self._on_fail)
        self._working.connect(self._on_work)
        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self._tick)
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(250)
        self._render_timer.timeout.connect(self._render)
        self._set_model(self._model, save=False)
        self.set_mode("edit")
        self.refresh_state()
        self._render()

    # ── State ──
    def busy(self) -> bool:
        return self._cancel is not None

    def refresh_state(self) -> None:
        ok, why = api.claude_ready()
        if self.busy():
            colour = C.ACC2
        else:
            colour = C.GREEN if ok else C.RED
        self.dot.setStyleSheet(f"color: {colour}; background: transparent;")
        notes = []
        if not ok:
            notes.append(why)
        elif _claude.engine() == "gemini":
            notes.append("Le moteur général est sur « Gemini seul » ; l'éditeur reste sur Claude.")
        else:
            notes.append(f"Claude · {dict(api.MODELS)[self._model]} — via ton abonnement Claude Code.")
        self.note.setText(" ".join(notes))
        self.send_btn.setEnabled(ok and not self.busy())

    def _set_model(self, key: str, save: bool = True) -> None:
        self._model = key
        for k, b in self.model_btns.items():
            b.setChecked(k == key)
        if save:
            self.page.remember(model=key)
        self.refresh_state()
        self.page.update_status()

    def model_name(self) -> str:
        return dict(api.MODELS)[self._model]

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        for k, b in self.mode_btns.items():
            b.setChecked(k == mode)
        self.tip.setText(dict((k, t) for k, _n, t in self.MODES)[mode])
        self.input.setPlaceholderText(self._HINTS[mode])
        self.update_context()

    def update_context(self) -> None:
        """The line over the field: what Claude will be shown."""
        f = self.page.focus(with_text=False)
        folder = self.page.folder
        if self._mode == "task":
            if not folder:
                text = "Aucun dossier ouvert : la tâche a besoin d'un dossier."
            else:
                text = f"Dossier : {Path(folder).name}/" + (f" · {f.rel} ouvert" if f else "")
        elif f is None:
            text = ("Aucun fichier ouvert" + (" : la question sera générale." if self._mode == "ask"
                                              else " : ouvre un fichier à modifier."))
        elif f.sel_from == f.sel_to and f.sel_from:
            text = f"{f.rel} · ligne {f.sel_from} sélectionnée"
        elif f.sel_from:
            text = f"{f.rel} · lignes {f.sel_from}–{f.sel_to} sélectionnées"
        else:
            text = f"{f.rel} · curseur ligne {f.cursor_line}"
        view = self.page.current_view()
        if f is not None and view is not None and \
                view.document().characterCount() > api.WHOLE_CHARS and self._mode != "task":
            text += " — gros fichier : Claude en voit le plan et ce qui entoure ce point"
        self.context.setText(text)
        self.context.setToolTip(text)

    def focus_input(self, mode: str = "") -> None:
        if mode:
            self.set_mode(mode)
        self.input.setFocus()

    # ── Asking ──
    def send(self, text: str = "") -> None:
        text = (text or self.input.toPlainText()).strip()
        if not text or self.busy():
            return
        ok, why = api.claude_ready()
        if not ok:
            self._say("sys", why)
            return
        mode = self._mode
        focus = self.page.focus()
        doc = self.page.current_doc()
        folder = self.page.folder
        if mode == "edit" and (focus is None or doc is None):
            self._say("sys", "Ouvre d'abord le fichier à modifier, ou passe en mode TÂCHE pour "
                             "travailler sur le dossier.")
            return
        if mode == "task" and not folder:
            self._say("sys", "Ouvre d'abord un dossier (OUVRIR UN DOSSIER, en haut).")
            return
        if self._proposal is not None:
            self._reject(quiet=True)
        if mode == "task":
            saved = self.page.save_all_in(folder)
            if saved:
                self._say("sys", "Enregistré avant de lancer Claude : " + ", ".join(saved) + ".")
        self.input.clear()
        self._say("you", text, mode=mode)
        self._cancel = threading.Event()
        cancel, model, history = self._cancel, self._model, list(self._history)
        self._busy_since = time.monotonic()
        if mode == "task":
            self._live = {"who": "work", "lines": []}
            self._msgs.append(self._live)
        self._set_busy(True)

        def work():
            try:
                if mode == "ask":
                    self._answered.emit((text, api.ask(text, focus, history, model, cancel)))
                elif mode == "edit":
                    self._proposed.emit(api.propose_edit(text, focus, model, cancel), doc)
                else:
                    self._finished.emit(api.run_task(text, folder, focus, model,
                                                     self._working.emit, cancel))
            except Exception as e:                 # noqa: BLE001 — shown in the panel
                self._failed.emit(api.explain(e))
        threading.Thread(target=work, daemon=True, name="editor-claude").start()

    def stop(self) -> None:
        if self._cancel is not None:
            self._cancel.set()

    def _set_busy(self, on: bool) -> None:
        if not on:
            self._cancel = None
            self._clock.stop()
            if self._live is not None and not self._live["lines"]:
                self._msgs.remove(self._live)
            self._live = None
        else:
            self._clock.start()
            self._tick()
        self.stop_btn.setVisible(on)
        self.refresh_state()

    def _tick(self) -> None:
        s = int(time.monotonic() - self._busy_since)
        what = {"ask": "réfléchit", "edit": "prépare le changement",
                "task": "travaille dans le dossier"}[self._mode]
        self.cost.setText(f"Claude {what}… {s} s")

    def _on_answer(self, pair) -> None:
        question, reply = pair
        self._set_busy(False)
        self._history.append((question, reply.text))
        del self._history[:-6]
        self._say("claude", reply.text, cost=api.fmt_cost(reply.cost))

    def _on_proposal(self, prop: api.Proposal, doc: _Doc) -> None:
        self._set_busy(False)
        cost = api.fmt_cost(prop.cost)
        if not prop.blocks:
            self._say("claude", prop.summary or "Claude n'a proposé aucun changement.", cost=cost)
            return
        lines, plus, minus = api.diff_lines(prop.base, prop.new_text)
        applied = len(prop.blocks) - len(prop.failed)
        if not applied or not lines:
            self._say("claude", (prop.summary + "\n\n" if prop.summary else "")
                      + "Ses changements ne trouvent pas leur place dans le fichier : rien à "
                        "appliquer. Reformule ou sélectionne la partie visée.", cost=cost)
            return
        self._say("claude", prop.summary or "Voici le changement.", cost=cost)
        self._proposal, self._proposal_doc = prop, doc
        name = doc.title or "le fichier"
        title = f"PROPOSITION · {name} · +{plus} −{minus}"
        if prop.failed:
            title += (f"\n⚠ {len(prop.failed)} changement(s) sur {len(prop.blocks)} n'ont pas "
                      f"trouvé leur place : seuls les autres sont dans ce diff.")
        self.prop_title.setText(title)
        self.prop_title.setStyleSheet(f"color: {C.ACC2 if prop.failed else C.WHITE}; "
                                      f"background: transparent;")
        self.diff.setPlainText("\n".join(lines))
        self.prop.show()

    def _apply(self) -> None:
        if self._proposal is None:
            return
        err = self.page.apply_proposal(self._proposal_doc, self._proposal)
        if err:
            self._say("sys", err)
            return
        self._say("sys", "Appliqué dans l'éditeur — Ctrl+Z pour revenir, Ctrl+S pour enregistrer.")
        self._proposal = self._proposal_doc = None
        self.prop.hide()

    def _reject(self, quiet: bool = False) -> None:
        if self._proposal is not None and not quiet:
            self._say("sys", "Proposition rejetée : rien n'a changé.")
        self._proposal = self._proposal_doc = None
        self.prop.hide()

    def _on_task(self, res: api.TaskResult) -> None:
        self._set_busy(False)
        text = res.text or "Claude a terminé."
        links = []
        for p in res.changed:
            n = len(self._links)
            self._links.append(p)
            links.append(f'<a href="open:{n}">{html.escape(self.page.rel(p))}</a>')
        self._say("claude", text, cost=api.fmt_cost(res.cost) + f" · {res.turns} tours",
                  links=links)
        self.page.files_changed(res.changed)

    def _on_fail(self, why: str) -> None:
        self._set_busy(False)
        self._say("sys", why)

    def _on_work(self, line: str) -> None:
        if self._live is not None:
            self._live["lines"].append(line)
            del self._live["lines"][:-14]
            self._render_timer.start()

    # ── The transcript ──
    def _say(self, who: str, text: str, **extra) -> None:
        self._msgs.append(dict(who=who, text=text, **extra))
        del self._msgs[:-40]
        if who == "claude":
            self.cost.setText("Dernier appel : " + extra.get("cost", ""))
        self._render()

    def reset(self) -> None:
        if self.busy():
            return
        self._msgs.clear()
        self._history.clear()
        self._codes.clear()
        self._links.clear()
        self._reject(quiet=True)
        self.cost.setText("")
        self._render()

    def _render(self) -> None:
        self._codes.clear()
        parts = []
        if not self._msgs:
            parts.append(
                f'<p style="color:{C.TEXT_MED}">Ici, c\'est Claude qui code — pas Gemini.</p>'
                f'<p style="color:{C.TEXT_DIM}"><b style="color:{C.PRI}">DEMANDER</b> : une '
                f"question sur le code ; rien n'est modifié.<br>"
                f'<b style="color:{C.PRI}">MODIFIER</b> : Claude écrit le changement du fichier '
                f"ouvert, tu le vois en diff avant de l'appliquer.<br>"
                f'<b style="color:{C.PRI}">TÂCHE</b> : Claude Code travaille sur tout le dossier '
                f"(plusieurs fichiers, commandes, tests).</p>"
                f'<p style="color:{C.TEXT_DIM}">Sélectionne du code puis <b>Ctrl+K</b> pour le '
                f"modifier, <b>Ctrl+L</b> pour poser une question dessus. Claude ne voit que le "
                f"fichier ouvert (ou son plan s'il est très long) : c'est ce qui garde les "
                f"appels légers.</p>")
        for m in self._msgs:
            who = m["who"]
            if who == "you":
                label = dict((k, n) for k, n, _t in self.MODES)[m["mode"]]
                parts.append(f'<p style="margin-top:10px"><span style="color:{C.PRI}; '
                             f'font-size:7pt"><b>TOI · {label}</b></span><br>'
                             f'<span style="color:{C.TEXT_MED}">'
                             f'{html.escape(m["text"]).replace(chr(10), "<br>")}</span></p>')
            elif who == "claude":
                body = _md_html(m["text"], self._codes)
                links = m.get("links") or []
                if links:
                    body += ("<p><b>Fichiers modifiés :</b><br>" + "<br>".join(links) + "</p>")
                parts.append(f'<p style="margin-top:10px"><span style="color:{C.PURPLE}; '
                             f'font-size:7pt"><b>CLAUDE</b></span></p>{body}'
                             f'<p style="color:{C.TEXT_DIM}; font-size:7pt">{m.get("cost", "")}</p>')
            elif who == "work":
                rows = "<br>".join("· " + html.escape(x) for x in m["lines"])
                parts.append(f'<p style="color:{C.TEXT_DIM}; font-size:8pt">{rows}</p>')
            else:
                parts.append(f'<p style="color:{C.ACC2}; margin-top:8px">'
                             f'{html.escape(m["text"])}</p>')
        sb = self.view.verticalScrollBar()
        at_end = sb.value() >= sb.maximum() - 8
        self.view.setHtml("".join(parts))
        if at_end or self.busy():
            sb.setValue(sb.maximum())

    def _link(self, url: QUrl) -> None:
        kind, _, n = url.toString().partition(":")
        try:
            n = int(n)
        except ValueError:
            return
        if kind == "copy" and n < len(self._codes):
            QApplication.clipboard().setText(self._codes[n])
            self.page.toast("Code copié.")
        elif kind == "insert" and n < len(self._codes):
            self.page.insert_text(self._codes[n])
        elif kind == "open" and n < len(self._links):
            self.page.open_path(self._links[n])


# ── The page ─────────────────────────────────────────────────────────────────

class EditorPage(QWidget):
    """ÉDITEUR: the folder on the left, the files in the middle with the
    terminal under them, Claude on the right."""

    back = pyqtSignal()
    message = pyqtSignal(str)            # one line for the activity log
    wide_changed = pyqtSignal(bool)      # the conversation column gives its room, or not
    _searched = pyqtSignal(int, object)
    _listed = pyqtSignal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = api.load_state()
        self.folder = ""
        self._docs: list[_Doc] = []
        self._ids = itertools.count(1)
        self._untitled = itertools.count(1)
        self._font_size = int(self._state.get("font") or 10)
        self._wrap = bool(self._state.get("wrap"))
        self.wide = bool(self._state.get("wide", True))
        self._files_cache: tuple[str, float, list[str], bool] | None = None
        self._search_id = 0
        self._name_job: tuple[str, str] | None = None     # (kind, folder or path) of the name field
        self._restoring = False
        self.setObjectName("EditorPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#EditorPage {{ background: {C.BG}; }}")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_top())
        self._main = QSplitter(Qt.Orientation.Horizontal)
        self._main.setHandleWidth(1)
        self._main.setStyleSheet(f"QSplitter::handle {{ background: {C.BORDER}; }}"
                                 f"QSplitter::handle:hover {{ background: {C.PRI_DIM}; }}")
        self._side = self._build_side()
        self._centre = QSplitter(Qt.Orientation.Vertical)
        self._centre.setHandleWidth(1)
        self._centre.setStyleSheet(self._main.styleSheet())
        self._centre.addWidget(self._build_editor())
        self._term = _Terminal(list(self._state.get("history") or []))
        self._term.closed.connect(lambda: self._show_panel("terminal", False))
        self._term.run_file.connect(self.run_current)
        self._centre.addWidget(self._term)
        self._centre.setCollapsible(0, False)
        self._claude = _ClaudePanel(self)
        self._claude.closed.connect(lambda: self._show_panel("claude", False))
        self._main.addWidget(self._side)
        self._main.addWidget(self._centre)
        self._main.addWidget(self._claude)
        self._main.setCollapsible(1, False)
        self._main.setStretchFactor(1, 1)
        outer.addWidget(self._main, 1)
        self._toast = _GraphToast(self)
        self._picker = _Picker(self._editor_col)
        self._picker.chosen.connect(self._picked)

        sizes = self._state.get("sizes") or {}
        self._main.setSizes(sizes.get("main") or [240, 760, 380])
        self._centre.setSizes(sizes.get("centre") or [560, 200])
        self._main.splitterMoved.connect(lambda *_: self._save_soon())
        self._centre.splitterMoved.connect(lambda *_: self._save_soon())

        self._searched.connect(self._on_searched)
        self._listed.connect(self._on_listed)
        self._build_shortcuts()
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._poll)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(700)
        self._save_timer.timeout.connect(self._save_state)
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.setInterval(60)
        self._status_timer.timeout.connect(self._cursor_settled)
        self._find_timer = QTimer(self)
        self._find_timer.setSingleShot(True)
        self._find_timer.setInterval(250)
        self._find_timer.timeout.connect(self._find_refresh)
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._on_quit)

        panels = self._state.get("panels") or {}
        for key in ("explorer", "terminal", "claude"):
            self._show_panel(key, bool(panels.get(key, True)), save=False)
        self._restore()

    # ── Building ──
    def _build_top(self) -> QWidget:
        w = QWidget()
        w.setObjectName("EdTop")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setStyleSheet(f"QWidget#EdTop {{ background: {C.DARK}; "
                        f"border-bottom: 1px solid {C.BORDER}; }}")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(16, 8, 12, 8)
        lay.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(1)
        title = _caps(12, C.PRI, spacing=2.4)
        title.setText("ÉDITEUR")
        col.addWidget(title)
        self._path_lbl = _shrinkable(_text_label(8, C.TEXT_DIM, "Aucun dossier ouvert"))
        col.addWidget(self._path_lbl)
        lay.addLayout(col, 1)
        b = _small_button("OUVRIR UN DOSSIER", "Choisir le dossier du projet (Ctrl+Maj+O)")
        b.clicked.connect(self._choose_folder)
        lay.addWidget(b)
        self._recent_btn = _small_button("RÉCENTS  ▾", "Les derniers dossiers ouverts")
        self._recent_btn.clicked.connect(self._recent_menu)
        lay.addWidget(self._recent_btn)
        b = _small_button("OUVRIR UN FICHIER", "Ouvrir un fichier (Ctrl+O)")
        b.clicked.connect(self._choose_file)
        lay.addWidget(b)
        sep = QFrame()
        sep.setFixedSize(1, 22)
        sep.setStyleSheet(f"background: {C.BORDER};")
        lay.addWidget(sep)
        self._panel_btns: dict[str, QPushButton] = {}
        for key, text, tip in (("explorer", "FICHIERS", "Explorateur et recherche (Ctrl+B)"),
                               ("terminal", "TERMINAL", "Terminal (Ctrl+J)"),
                               ("claude", "CLAUDE", "Claude (Ctrl+Maj+L)")):
            c = _chip(text, tip)
            c.setFixedHeight(24)
            c.clicked.connect(lambda on, k=key: self._show_panel(k, on))
            lay.addWidget(c)
            self._panel_btns[key] = c
        self._wide_btn = _chip("PLEIN CADRE", "La conversation laisse sa place à l'éditeur")
        self._wide_btn.setFixedHeight(24)
        self._wide_btn.setChecked(self.wide)
        self._wide_btn.clicked.connect(self._set_wide)
        lay.addWidget(self._wide_btn)
        back = QPushButton("✕  RETOUR")
        back.setFont(_font(8, QFont.Weight.Bold))
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.setStyleSheet(f"QPushButton {{ color: {C.TEXT_DIM}; background: transparent; "
                           f"border: none; padding: 2px 6px; }} "
                           f"QPushButton:hover {{ color: {C.PRI}; }}")
        back.clicked.connect(self.back.emit)
        lay.addWidget(back)
        return w

    def _build_side(self) -> QWidget:
        side = QFrame()
        side.setObjectName("EdSide")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        side.setStyleSheet(f"QFrame#EdSide {{ background: {C.PANEL}; }}")
        side.setMinimumWidth(170)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(8, 8, 6, 8)
        lay.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(2)
        self._files_tab = _icon_button("files", "Explorateur (Ctrl+Maj+E)")
        self._search_tab = _icon_button("search", "Rechercher dans le dossier (Ctrl+Maj+F)")
        for b in (self._files_tab, self._search_tab):
            b.setCheckable(True)
            head.addWidget(b)
        self._files_tab.clicked.connect(lambda: self._side_page(0))
        self._search_tab.clicked.connect(lambda: self._side_page(1))
        self._side_title = _shrinkable(_caps(8, C.TEXT, spacing=1.4))
        head.addSpacing(4)
        head.addWidget(self._side_title, 1)
        head.addSpacing(4)
        self._tree_tools = QWidget()
        tl = QHBoxLayout(self._tree_tools)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        for icon, tip, slot in (("file_plus", "Nouveau fichier", lambda: self._ask_name("file")),
                                ("folder_plus", "Nouveau dossier", lambda: self._ask_name("dir")),
                                ("refresh", "Relire le dossier", self._refresh_tree),
                                ("collapse", "Tout replier", lambda: self._tree.collapseAll())):
            b = _icon_button(icon, tip, 22)
            b.clicked.connect(slot)
            tl.addWidget(b)
        head.addWidget(self._tree_tools)
        lay.addLayout(head)

        self._side_stack = QStackedWidget()
        # The explorer.
        ex = QWidget()
        el = QVBoxLayout(ex)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(5)
        self._name_lbl = _text_label(8, C.TEXT_MED)
        self._name_lbl.setWordWrap(True)
        self._name_field = QLineEdit()
        self._name_field.setFont(_font(9))
        self._name_field.setFixedHeight(26)
        self._name_field.setStyleSheet(_field_css())
        self._name_field.installEventFilter(self)
        self._name_field.returnPressed.connect(self._name_done)
        self._name_lbl.hide()
        self._name_field.hide()
        el.addWidget(self._name_lbl)
        el.addWidget(self._name_field)
        self._fs = QFileSystemModel(self)
        self._fs.setReadOnly(True)
        # Dot files too (.gitignore, .env): they are part of a project.
        self._fs.setFilter(QDir.Filter.AllEntries | QDir.Filter.AllDirs | QDir.Filter.Hidden
                           | QDir.Filter.NoDotAndDotDot)
        self._proxy = _TreeFilter()
        self._proxy.setSourceModel(self._fs)
        self._proxy.sort(0, Qt.SortOrder.AscendingOrder)
        self._tree = QTreeView()
        self._tree.setModel(self._proxy)
        self._tree.setHeaderHidden(True)
        for c in (1, 2, 3):
            self._tree.hideColumn(c)
        self._tree.setIndentation(14)
        self._tree.setExpandsOnDoubleClick(False)       # one click opens a folder already
        self._tree.setUniformRowHeights(True)
        self._tree.setAnimated(False)
        self._tree.setIconSize(QSize(16, 16))
        self._tree.setFont(_font(9))
        self._tree.setFrameShape(QFrame.Shape.NoFrame)
        self._tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._tree_menu)
        self._tree.clicked.connect(self._tree_clicked)
        self._tree.setStyleSheet(f"""
            QTreeView {{ background: {C.PANEL}; color: {C.TEXT_MED}; border: none; outline: 0; }}
            QTreeView::item {{ padding: 2px 0; border: none; }}
            QTreeView::item:hover {{ background: {C.PANEL2}; color: {C.WHITE}; }}
            QTreeView::item:selected {{ background: {C.PRI_GHO}; color: {C.WHITE}; }}
        """ + _scroll_css())
        el.addWidget(self._tree, 1)
        self._empty = QWidget()
        eml = QVBoxLayout(self._empty)
        eml.setContentsMargins(6, 20, 6, 6)
        eml.setSpacing(10)
        t = _text_label(9, C.TEXT_DIM, "Aucun dossier ouvert.")
        t.setWordWrap(True)
        eml.addWidget(t)
        b = _primary_button("OUVRIR UN DOSSIER", 30)
        b.clicked.connect(self._choose_folder)
        eml.addWidget(b)
        eml.addStretch()
        el.addWidget(self._empty)
        self._side_stack.addWidget(ex)
        # The search.
        se = QWidget()
        sl = QVBoxLayout(se)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(5)
        self._sfield = QLineEdit()
        self._sfield.setPlaceholderText("Rechercher dans le dossier")
        self._sfield.setFont(_font(9))
        self._sfield.setFixedHeight(28)
        self._sfield.setStyleSheet(_field_css())
        self._sfield.returnPressed.connect(self._run_search)
        sl.addWidget(self._sfield)
        opts = QHBoxLayout()
        opts.setSpacing(4)
        self._s_case = _chip("Aa", "Respecter la casse")
        self._s_word = _chip("ab", "Mot entier")
        self._s_regex = _chip(".*", "Expression régulière")
        for c in (self._s_case, self._s_word, self._s_regex):
            opts.addWidget(c)
        opts.addStretch()
        go = _small_button("CHERCHER", "Entrée", h=22)
        go.clicked.connect(self._run_search)
        opts.addWidget(go)
        sl.addLayout(opts)
        self._s_state = _text_label(8, C.TEXT_DIM)
        self._s_state.setWordWrap(True)
        sl.addWidget(self._s_state)
        self._results = QTreeWidget()
        self._results.setHeaderHidden(True)
        self._results.setFont(_font(8))
        self._results.setFrameShape(QFrame.Shape.NoFrame)
        self._results.setIndentation(10)
        self._results.itemClicked.connect(self._hit_clicked)
        self._results.setStyleSheet(self._tree.styleSheet().replace("QTreeView", "QTreeWidget"))
        sl.addWidget(self._results, 1)
        self._side_stack.addWidget(se)
        lay.addWidget(self._side_stack, 1)
        self._side_page(0)
        return side

    def _build_editor(self) -> QWidget:
        col = QFrame()
        col.setObjectName("EdCol")
        col.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        col.setStyleSheet(f"QFrame#EdCol {{ background: {C.INPUT}; }}")
        self._editor_col = col
        lay = QVBoxLayout(col)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QWidget()
        bar.setObjectName("EdTabs")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bar.setStyleSheet(f"QWidget#EdTabs {{ background: {C.DARK}; "
                          f"border-bottom: 1px solid {C.BORDER}; }}")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        self._tabs = QTabBar()
        self._tabs.setDocumentMode(True)
        self._tabs.setExpanding(False)
        self._tabs.setMovable(True)
        self._tabs.setUsesScrollButtons(True)
        self._tabs.setElideMode(Qt.TextElideMode.ElideNone)
        self._tabs.setFont(_font(9))
        self._tabs.setIconSize(QSize(14, 14))
        self._tabs.setStyleSheet(f"""
            QTabBar {{ background: {C.DARK}; border: none; }}
            QTabBar::tab {{ background: {C.DARK}; color: {C.TEXT_DIM}; border: none;
                border-right: 1px solid {C.BORDER}; border-top: 2px solid transparent;
                padding: 6px 6px 6px 10px; min-height: 20px; }}
            QTabBar::tab:selected {{ background: {C.INPUT}; color: {C.WHITE};
                border-top: 2px solid {C.PRI}; }}
            QTabBar::tab:hover:!selected {{ background: {C.PANEL}; color: {C.TEXT}; }}
            QTabBar QToolButton {{ background: {C.DARK}; border: none; color: {C.TEXT}; }}
        """)
        self._tabs.currentChanged.connect(self._tab_changed)
        self._tabs.tabBarDoubleClicked.connect(lambda i: self.new_file() if i < 0 else None)
        bl.addWidget(self._tabs)
        bl.addStretch()
        new = _icon_button("plus", "Nouveau fichier (Ctrl+N)", 26)
        new.clicked.connect(self.new_file)
        bl.addWidget(new)
        bl.addSpacing(4)
        lay.addWidget(bar)
        self._banner = _Banner()
        lay.addWidget(self._banner)
        self._find = _FindBar()
        self._find.changed.connect(self._find_refresh)
        self._find.step.connect(self._find_step)
        self._find.replace_one.connect(self._replace_one)
        self._find.replace_all.connect(self._replace_all)
        self._find.closed.connect(self._find_closed)
        lay.addWidget(self._find)
        self._stack = QStackedWidget()
        self._welcome = self._build_welcome()
        self._stack.addWidget(self._welcome)
        lay.addWidget(self._stack, 1)
        lay.addWidget(self._build_status())
        return col

    def _build_welcome(self) -> QWidget:
        w = QWidget()
        w.setStyleSheet(f"background: {C.INPUT};")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(40, 30, 40, 30)
        lay.addStretch(1)
        box = QVBoxLayout()
        box.setSpacing(10)
        t = _caps(20, C.PRI, spacing=4)
        t.setText("ÉDITEUR")
        box.addWidget(t, alignment=Qt.AlignmentFlag.AlignHCenter)
        sub = _text_label(10, C.TEXT_MED, "Tes fichiers, un terminal, et Claude pour coder avec toi.")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)
        box.addWidget(sub)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch()
        for text, slot in (("OUVRIR UN DOSSIER", self._choose_folder),
                           ("OUVRIR UN FICHIER", self._choose_file),
                           ("NOUVEAU FICHIER", self.new_file)):
            b = _primary_button(text, 30) if text.startswith("OUVRIR UN D") else _small_button(text, h=30)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch()
        box.addSpacing(6)
        box.addLayout(row)
        self._welcome_recent = QVBoxLayout()
        self._welcome_recent.setSpacing(2)
        box.addSpacing(8)
        box.addLayout(self._welcome_recent)
        keys = (("Ctrl+P", "ouvrir un fichier du dossier"), ("Ctrl+Maj+F", "chercher partout"),
                ("Ctrl+K", "Claude modifie la sélection"), ("Ctrl+L", "demander à Claude"),
                ("F5", "exécuter le fichier"), ("Ctrl+/", "commenter"),
                ("Ctrl+F · Ctrl+H", "chercher · remplacer"), ("Alt+↑ ↓", "déplacer des lignes"))
        grid = QHBoxLayout()
        grid.addStretch()
        for half in (keys[:4], keys[4:]):
            c = QVBoxLayout()
            c.setSpacing(3)
            for k, what in half:
                lbl = QLabel(f'<span style="color:{C.PRI}">{k}</span>&nbsp;&nbsp;'
                             f'<span style="color:{C.TEXT_DIM}">{what}</span>')
                lbl.setFont(_font(8))
                lbl.setStyleSheet("background: transparent;")
                c.addWidget(lbl)
            grid.addLayout(c)
            grid.addSpacing(28)
        grid.addStretch()
        box.addSpacing(14)
        box.addLayout(grid)
        lay.addLayout(box)
        lay.addStretch(2)
        return w

    def _fill_welcome_recent(self) -> None:
        while self._welcome_recent.count():
            it = self._welcome_recent.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        recent = [p for p in (self._state.get("recent") or []) if os.path.isdir(p)][:5]
        if not recent:
            return
        head = _caps(8, C.TEXT_DIM, spacing=1.6)
        head.setText("RÉCENTS")
        head.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._welcome_recent.addWidget(head)
        for p in recent:
            b = QPushButton(f"{Path(p).name}   —   {p}")
            b.setFont(_font(8))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QPushButton {{ background: transparent; color: {C.PRI}; border: none; "
                            f"padding: 2px; }} QPushButton:hover {{ color: {C.WHITE}; }}")
            b.clicked.connect(lambda _c=False, path=p: self.set_folder(path))
            self._welcome_recent.addWidget(b, alignment=Qt.AlignmentFlag.AlignHCenter)

    def _build_status(self) -> QWidget:
        w = QWidget()
        w.setObjectName("EdStatus")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setFixedHeight(24)
        w.setStyleSheet(f"QWidget#EdStatus {{ background: {C.DARK}; "
                        f"border-top: 1px solid {C.BORDER}; }}")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(10, 0, 10, 0)
        lay.setSpacing(14)
        self._st_left = _shrinkable(_text_label(8, C.TEXT_DIM))
        lay.addWidget(self._st_left, 1)
        self._st = {}
        for key in ("pos", "indent", "enc", "eol", "lang", "claude"):
            lbl = _text_label(8, C.PURPLE if key == "claude" else C.TEXT_MED)
            lay.addWidget(lbl)
            self._st[key] = lbl
        return w

    def _build_shortcuts(self) -> None:
        def sc(keys: str, slot) -> None:
            s = QShortcut(QKeySequence(keys), self)
            s.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            s.activated.connect(slot)
        sc("Ctrl+S", self.save_current)
        sc("Ctrl+Shift+S", lambda: self._doc_do(self._save_as))
        sc("Ctrl+N", self.new_file)
        sc("Ctrl+O", self._choose_file)
        sc("Ctrl+Shift+O", self._choose_folder)
        sc("Ctrl+W", lambda: self._doc_do(self._close_doc))
        sc("Ctrl+P", self.quick_open)
        sc("Ctrl+Shift+F", self._open_search)
        sc("Ctrl+Shift+E", lambda: (self._show_panel("explorer", True), self._side_page(0)))
        sc("Ctrl+B", lambda: self._show_panel("explorer", self._side.isHidden()))
        sc("Ctrl+J", lambda: self._show_panel("terminal", self._term.isHidden()))
        sc("Ctrl+`", self._focus_terminal)
        sc("Ctrl+Shift+L", lambda: self._show_panel("claude", self._claude.isHidden()))
        sc("Ctrl+F", lambda: self._find_open(False))
        sc("Ctrl+H", lambda: self._find_open(True))
        sc("F3", lambda: self._find_step(True))
        sc("Shift+F3", lambda: self._find_step(False))
        sc("Ctrl+G", self._goto_line)
        sc("F5", self.run_current)
        sc("Ctrl+L", lambda: self.ask_claude("ask"))
        sc("Ctrl+K", lambda: self.ask_claude("edit"))
        sc("Ctrl+I", lambda: self.ask_claude("edit"))
        sc("Ctrl+PgDown", lambda: self._cycle(1))
        sc("Ctrl+PgUp", lambda: self._cycle(-1))
        sc("Alt+Z", self._toggle_wrap)

    # ── Panels and state ──
    def _show_panel(self, key: str, on: bool, save: bool = True) -> None:
        w = {"explorer": self._side, "terminal": self._term, "claude": self._claude}[key]
        w.setVisible(on)
        self._panel_btns[key].setChecked(on)
        if on and key == "claude":
            self._claude.update_context()
        if save:
            self._save_soon()

    def _side_page(self, i: int) -> None:
        self._side_stack.setCurrentIndex(i)
        self._files_tab.setChecked(i == 0)
        self._search_tab.setChecked(i == 1)
        self._tree_tools.setVisible(i == 0 and bool(self.folder))
        self._side_title.setText("EXPLORATEUR" if i == 0 else "RECHERCHE")
        if i == 0 and self.folder:
            self._side_title.setText(Path(self.folder).name.upper())
        self._side_title.setToolTip(self.folder)

    def _set_wide(self, on: bool) -> None:
        self.wide = bool(on)
        self._wide_btn.setChecked(self.wide)
        self.wide_changed.emit(self.wide)
        self._save_soon()

    def remember(self, **values) -> None:
        self._state.update(values)
        self._save_soon()

    def _save_soon(self) -> None:
        if not self._restoring:
            self._save_timer.start()

    def _save_state(self) -> None:
        st = self._state
        st["folder"] = self.folder
        st["files"] = [d.path for d in self._ordered_docs() if d.path][:30]
        cur = self.current_doc()
        st["active"] = cur.path if cur else ""
        st["font"] = self._font_size
        st["wrap"] = self._wrap
        st["wide"] = self.wide
        st["panels"] = {"explorer": not self._side.isHidden(),
                        "terminal": not self._term.isHidden(),
                        "claude": not self._claude.isHidden()}
        st["sizes"] = {"main": self._main.sizes(), "centre": self._centre.sizes()}
        st["history"] = self._term.field.history[-60:]
        api.save_state(st)

    def _restore(self) -> None:
        self._restoring = True
        try:
            folder = self._state.get("folder") or ""
            if folder and os.path.isdir(folder):
                self.set_folder(folder)
            else:
                self._empty.show()
                self._tree.hide()
                self._fill_welcome_recent()
            for p in self._state.get("files") or []:
                if os.path.isfile(p):
                    self.open_path(p, quiet=True)
            for buf in api.take_unsaved():
                self._restore_buffer(buf)
            active = self._state.get("active") or ""
            for d in self._docs:
                if d.path == active:
                    self._select(d)
        finally:
            self._restoring = False
        self.update_status()

    def _restore_buffer(self, buf: dict) -> None:
        path = str(buf.get("path") or "")
        doc = self._find_doc(path) if path else None
        if doc is None and path and os.path.isfile(path):
            self.open_path(path, quiet=True)
            doc = self._find_doc(path)
        if doc is None:
            doc = self.new_file(str(buf.get("title") or ""))
            if path:                       # deleted since: saving puts it back
                doc.path, doc.title, doc.lang = path, Path(path).name, api.language(path)
                doc.view.set_language(doc.lang)
        if doc.kind != "text":
            return
        cur = QTextCursor(doc.view.document())
        cur.select(QTextCursor.SelectionType.Document)
        cur.insertText(buf["text"])
        doc.view.document().setModified(True)
        self._update_tab(doc)
        self.toast(f"Modifications non enregistrées retrouvées : {doc.title}.", C.ACC2)

    def _on_quit(self) -> None:
        bufs = [{"path": d.path, "title": d.title, "text": d.view.toPlainText()}
                for d in self._docs if d.dirty()]
        api.save_unsaved(bufs)
        self._save_state()
        self._term.stop()
        self._claude.stop()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self._poll_timer.start()
        self._poll()
        for d in self._docs:
            if d.view and d.view.syntax and d.view.syntax.stale():
                d.view.syntax.refresh_colours()
        self._claude.refresh_state()
        self.wide_changed.emit(self.wide)

    def hideEvent(self, e) -> None:
        super().hideEvent(e)
        self._poll_timer.stop()
        self._save_state()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        if self._picker.isVisible():
            self._picker._place()
        if self._toast.isVisible():
            self._toast.place()

    def toast(self, text: str, colour: str = "") -> None:
        self._toast.show_message(html.escape(text), colour or C.PRI, "code")

    # ── Folder ──
    def set_folder(self, path: str) -> None:
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isdir(path):
            self.toast(f"Pas de dossier ici : {path}", C.RED)
            return
        self.folder = path
        self._term.home = path
        src = self._fs.setRootPath(path)
        self._tree.setRootIndex(self._proxy.mapFromSource(src))
        self._empty.hide()
        self._tree.show()
        self._path_lbl.setText(path)
        self._path_lbl.setToolTip(path)
        self._term.set_cwd(path)
        recent = [path] + [p for p in (self._state.get("recent") or []) if p != path]
        self._state["recent"] = recent[:10]
        self._files_cache = None
        self._side_page(self._side_stack.currentIndex())
        self._fill_welcome_recent()
        self._results.clear()
        self._s_state.setText("")
        self._claude.update_context()
        self._save_soon()

    def _choose_folder(self) -> None:
        start = self.folder or str(Path.home())
        path = QFileDialog.getExistingDirectory(self, "Ouvrir un dossier", start)
        if path:
            self.set_folder(path)

    def _choose_file(self) -> None:
        start = self.folder or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir un fichier", start)
        if path:
            self.open_path(path)

    def _recent_menu(self) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(_menu_css())
        recent = [p for p in (self._state.get("recent") or []) if os.path.isdir(p)]
        if not recent:
            a = menu.addAction("Aucun dossier récent")
            a.setEnabled(False)
        for p in recent:
            menu.addAction(f"{Path(p).name}   —   {p}", lambda path=p: self.set_folder(path))
        menu.exec(self._recent_btn.mapToGlobal(QPoint(0, self._recent_btn.height() + 2)))

    def rel(self, path: str) -> str:
        if self.folder and path:
            try:
                return Path(path).resolve().relative_to(Path(self.folder).resolve()).as_posix()
            except ValueError:
                pass
        return Path(path).name if path else ""

    def _refresh_tree(self) -> None:
        if self.folder:
            root = self.folder
            self._fs.setRootPath("")
            src = self._fs.setRootPath(root)
            self._tree.setRootIndex(self._proxy.mapFromSource(src))
            self._files_cache = None

    # ── Explorer ──
    def _path_at(self, pidx: QModelIndex) -> str:
        return self._fs.filePath(self._proxy.mapToSource(pidx)) if pidx.isValid() else ""

    def _tree_clicked(self, pidx: QModelIndex) -> None:
        path = self._path_at(pidx)
        if os.path.isdir(path):
            self._tree.setExpanded(pidx, not self._tree.isExpanded(pidx))
        elif path:
            self.open_path(path)

    def _target_dir(self) -> str:
        path = self._path_at(self._tree.currentIndex())
        if path and os.path.isdir(path):
            return path
        if path:
            return os.path.dirname(path)
        return self.folder

    def _tree_menu(self, pos: QPoint) -> None:
        pidx = self._tree.indexAt(pos)
        path = self._path_at(pidx) or self.folder
        if not path:
            return
        if pidx.isValid():
            self._tree.setCurrentIndex(pidx)
        is_dir = os.path.isdir(path)
        menu = QMenu(self)
        menu.setStyleSheet(_menu_css())
        if not is_dir:
            menu.addAction("Ouvrir", lambda: self.open_path(path))
        menu.addAction("Nouveau fichier…", lambda: self._ask_name("file"))
        menu.addAction("Nouveau dossier…", lambda: self._ask_name("dir"))
        if pidx.isValid():
            menu.addAction("Renommer…", lambda: self._ask_name("rename", path))
            menu.addAction("Mettre à la corbeille", lambda: self._trash(path))
        menu.addSeparator()
        menu.addAction("Copier le chemin", lambda: QApplication.clipboard().setText(path))
        menu.addAction("Copier le chemin relatif",
                       lambda: QApplication.clipboard().setText(self.rel(path)))
        menu.addAction("Ouvrir dans le gestionnaire de fichiers",
                       lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(
                           path if is_dir else os.path.dirname(path))))
        menu.addAction("Terminal dans ce dossier",
                       lambda: (self._term.set_cwd(path if is_dir else os.path.dirname(path)),
                                self._show_panel("terminal", True)))
        menu.exec(self._tree.viewport().mapToGlobal(pos))

    def eventFilter(self, obj, e) -> bool:
        if obj is self._name_field:
            if _takes_escape(e):
                e.accept()
                return True
            if e.type() == QEvent.Type.KeyPress and e.key() == Qt.Key.Key_Escape:
                self._name_cancel()
                return True
        return super().eventFilter(obj, e)

    def _ask_name(self, kind: str, path: str = "") -> None:
        if not self.folder:
            self.toast("Ouvre d'abord un dossier.", C.ACC2)
            return
        self._show_panel("explorer", True)
        self._side_page(0)
        if kind == "rename":
            self._name_job = (kind, path)
            self._name_lbl.setText(f"Nouveau nom pour « {Path(path).name} » :")
            self._name_field.setText(Path(path).name)
            stem = len(Path(path).stem) if os.path.isfile(path) else len(Path(path).name)
            self._name_field.setSelection(0, stem)
        else:
            where = self._target_dir()
            self._name_job = (kind, where)
            rel = self.rel(where) or Path(where).name
            what = "Nouveau fichier" if kind == "file" else "Nouveau dossier"
            self._name_lbl.setText(f"{what} dans « {rel if rel != '.' else Path(where).name} » "
                                   f"(un/chemin/est possible) :")
            self._name_field.clear()
        self._name_lbl.show()
        self._name_field.show()
        self._name_field.setFocus()

    def _name_cancel(self) -> None:
        self._name_job = None
        self._name_lbl.hide()
        self._name_field.hide()

    def _name_done(self) -> None:
        if not self._name_job:
            return
        kind, where = self._name_job
        name = self._name_field.text().strip().replace("\\", "/")
        if not name or name in (".", "..") or name.startswith("/") or ".." in name.split("/"):
            self.toast("Ce nom n'est pas possible.", C.RED)
            return
        try:
            if kind == "rename":
                if "/" in name:
                    raise OSError("un nom seulement, sans dossier")
                new = os.path.join(os.path.dirname(where), name)
                if os.path.exists(new):
                    raise OSError("ce nom existe déjà")
                os.rename(where, new)
                for d in self._docs:
                    if d.path == where or d.path.startswith(where + os.sep):
                        d.path = new + d.path[len(where):]
                        d.title = Path(d.path).name
                        self._update_tab(d)
                self.toast(f"Renommé : {name}")
            else:
                target = Path(where) / name
                if target.exists():
                    raise OSError("ce nom existe déjà")
                if kind == "dir":
                    target.mkdir(parents=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.touch()
                    self.open_path(str(target))
                self._files_cache = None
        except OSError as e:
            self.toast(f"Impossible : {e.strerror or e}", C.RED)
            return
        self._name_cancel()

    def _trash(self, path: str) -> None:
        dirty = [d.title for d in self._docs
                 if d.path and (d.path == path or d.path.startswith(path + os.sep)) and d.dirty()]
        if dirty:
            self.toast("Enregistre ou ferme d'abord : " + ", ".join(dirty), C.ACC2)
            return
        res = QFile.moveToTrash(path)
        ok = res[0] if isinstance(res, tuple) else bool(res)
        if not ok:
            self.toast("Impossible de le mettre à la corbeille — rien n'a été supprimé.", C.RED)
            return
        for d in list(self._docs):
            if d.path == path or d.path.startswith(path + os.sep):
                self._close_doc(d, force=True)
        self._files_cache = None
        self.toast(f"« {Path(path).name} » est dans la corbeille (récupérable).")

    # ── Search in the folder ──
    def _open_search(self) -> None:
        self._show_panel("explorer", True)
        self._side_page(1)
        view = self.current_view()
        if view is not None:
            sel = view.textCursor().selectedText()
            if sel and "\u2029" not in sel and len(sel) < 120:
                self._sfield.setText(sel)
        self._sfield.setFocus()
        self._sfield.selectAll()

    def _run_search(self) -> None:
        q = self._sfield.text()
        if not q:
            return
        if not self.folder:
            self._s_state.setText("Ouvre d'abord un dossier.")
            return
        self._search_id += 1
        sid, folder = self._search_id, self.folder
        opts = (self._s_regex.isChecked(), self._s_case.isChecked(), self._s_word.isChecked())
        self._s_state.setText("Recherche…")

        def work():
            try:
                res = api.search(folder, q, *opts)
            except api.EditorError as e:
                res = str(e)
            except Exception as e:                 # noqa: BLE001 — shown under the field
                res = f"erreur : {e}"
            self._searched.emit(sid, res)
        threading.Thread(target=work, daemon=True, name="editor-search").start()

    def _on_searched(self, sid: int, res) -> None:
        if sid != self._search_id:
            return
        self._results.clear()
        if isinstance(res, str):
            self._s_state.setText(res)
            return
        hits, cut, read = res
        groups: dict[str, QTreeWidgetItem] = {}
        for h in hits:
            top = groups.get(h.rel)
            if top is None:
                top = QTreeWidgetItem([h.rel])
                top.setForeground(0, qcol(C.TEXT))
                top.setIcon(0, self._proxy.icon_for(h.rel, False))
                self._results.addTopLevelItem(top)
                groups[h.rel] = top
            it = QTreeWidgetItem([f"{h.line}:  {h.text.strip()[:160]}"])
            it.setData(0, Qt.ItemDataRole.UserRole, (h.rel, h.line, h.col, h.length))
            it.setToolTip(0, h.text)
            top.addChild(it)
        for i, top in enumerate(groups.values()):
            top.setText(0, f"{top.text(0)}   ({top.childCount()})")
            top.setExpanded(i < 40)
        if not hits:
            self._s_state.setText(f"Aucun résultat ({read} fichiers lus).")
        else:
            self._s_state.setText(f"{len(hits)} résultat{'s' if len(hits) > 1 else ''} dans "
                                  f"{len(groups)} fichier{'s' if len(groups) > 1 else ''}"
                                  + (" — limité aux 2 000 premiers" if cut else "") + ".")

    def _hit_clicked(self, item: QTreeWidgetItem) -> None:
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        rel, line, col, length = data
        self.open_path(os.path.join(self.folder, rel), line, col, length)

    # ── Quick open, a line ──
    def quick_open(self) -> None:
        if not self.folder:
            self._choose_file()
            return
        cache = self._files_cache
        if cache and cache[0] == self.folder and time.monotonic() - cache[1] < 20:
            self._picker.open_files(cache[2], self._files_note(cache[3]))
            return
        self._picker.open_files([], "Lecture du dossier…")
        folder = self.folder
        threading.Thread(target=lambda: self._listed.emit(folder, api.walk_files(folder)),
                         daemon=True, name="editor-walk").start()

    @staticmethod
    def _files_note(cut: bool) -> str:
        return "Seuls les 20 000 premiers fichiers sont proposés." if cut else ""

    def _on_listed(self, folder: str, res) -> None:
        files, cut = res
        self._files_cache = (folder, time.monotonic(), files, cut)
        if folder == self.folder:
            self._picker.set_files(files, self._files_note(cut))

    def _goto_line(self) -> None:
        view = self.current_view()
        if view is not None:
            self._picker.open_line(view.blockCount())

    def _picked(self, mode: str, value: str) -> None:
        if mode == "file":
            self.open_path(os.path.join(self.folder, value))
        elif mode == "line":
            view, doc = self.current_view(), self.current_doc()
            try:
                n = int(value.split(":")[0])
            except ValueError:
                return
            if view is not None:
                self._goto(doc, n)

    # ── Tabs ──
    def _ordered_docs(self) -> list[_Doc]:
        out = []
        for i in range(self._tabs.count()):
            d = self._doc_by_id(self._tabs.tabData(i))
            if d:
                out.append(d)
        return out

    def _doc_by_id(self, ident) -> _Doc | None:
        return next((d for d in self._docs if d.id == ident), None)

    def _find_doc(self, path: str) -> _Doc | None:
        key = os.path.normcase(os.path.abspath(path))
        return next((d for d in self._docs
                     if d.path and os.path.normcase(os.path.abspath(d.path)) == key), None)

    def _tab_index(self, doc: _Doc) -> int:
        for i in range(self._tabs.count()):
            if self._tabs.tabData(i) == doc.id:
                return i
        return -1

    def current_doc(self) -> _Doc | None:
        i = self._tabs.currentIndex()
        return self._doc_by_id(self._tabs.tabData(i)) if i >= 0 else None

    def current_view(self) -> _CodeView | None:
        d = self.current_doc()
        return d.view if d else None

    def _doc_do(self, fn) -> None:
        d = self.current_doc()
        if d is not None:
            fn(d)

    def _select(self, doc: _Doc) -> None:
        i = self._tab_index(doc)
        if i >= 0:
            self._tabs.setCurrentIndex(i)

    def _cycle(self, step: int) -> None:
        n = self._tabs.count()
        if n > 1:
            self._tabs.setCurrentIndex((self._tabs.currentIndex() + step) % n)

    def _add_tab(self, doc: _Doc) -> None:
        self._docs.append(doc)
        self._stack.addWidget(doc.widget)
        # The first tab becomes current inside addTab, before it has its data:
        # the change is announced once the tab is whole.
        self._tabs.blockSignals(True)
        i = self._tabs.addTab(doc.title)
        self._tabs.setTabData(i, doc.id)
        btn = _TabClose()
        btn.clicked.connect(lambda _c=False, d=doc: self._close_doc(d))
        self._tabs.setTabButton(i, QTabBar.ButtonPosition.RightSide, btn)
        doc.close_btn = btn
        self._tabs.setCurrentIndex(i)
        self._tabs.blockSignals(False)
        self._update_tab(doc)
        self._tab_changed(i)

    def _update_tab(self, doc: _Doc) -> None:
        i = self._tab_index(doc)
        if i < 0:
            return
        self._tabs.setTabText(i, doc.title + ("  (supprimé)" if doc.gone else ""))
        self._tabs.setTabToolTip(i, doc.path or "Pas encore enregistré")
        self._tabs.setTabIcon(i, self._proxy.icon_for(doc.title or "x.txt", False))
        if doc.close_btn:
            doc.close_btn.set_dirty(doc.dirty())

    def _tab_changed(self, i: int) -> None:
        doc = self.current_doc()
        if doc is None:
            self._stack.setCurrentWidget(self._welcome)
            self._fill_welcome_recent()
            self._find.hide()
        else:
            self._stack.setCurrentWidget(doc.widget)
            if doc.view:
                doc.view.setFocus()
                if not self._find.isHidden():
                    self._find_refresh()
            else:
                self._find.hide()
        if self._banner.doc is not None and self._banner.doc is not doc:
            self._banner.hide()
        elif self._banner.doc is doc and doc is not None:
            self._banner.show()
        if doc is not None and doc.conflict and self._banner.doc is not doc:
            self._ask_conflict(doc)
        self.update_status()
        self._claude.update_context()
        self._save_soon()

    def _wire(self, doc: _Doc) -> None:
        v = doc.view
        v.document().modificationChanged.connect(lambda _m, d=doc: self._update_tab(d))
        v.cursorPositionChanged.connect(self._status_timer.start)
        v.selectionChanged.connect(self._status_timer.start)
        v.save_asked.connect(self.save_current)
        v.zoom_asked.connect(self._zoom)
        v.cycle_asked.connect(self._cycle)
        v.claude_asked.connect(self.ask_claude)
        v.textChanged.connect(lambda: self._find_timer.start() if not self._find.isHidden() else None)

    def _make_view(self, lang: str, text: str) -> _CodeView:
        v = _CodeView(lang, api.detect_indent(text, lang), self._font_size,
                      highlight=len(text) < 2_000_000)
        v.setPlainText(text)
        v.document().setModified(False)
        v.set_wrap(self._wrap)
        return v

    def open_path(self, path: str, line: int = 0, col: int = 0, length: int = 0,
                  quiet: bool = False) -> bool:
        p = os.path.abspath(os.path.expanduser(path))
        if os.path.isdir(p):
            self.set_folder(p)
            return True
        if not os.path.isfile(p):
            if not quiet:
                self.toast(f"Introuvable : {p}", C.RED)
            return False
        doc = self._find_doc(p)
        if doc is None:
            if api.is_image(p):
                doc = _Doc(next(self._ids), p, "image", _ImageView(p))
            else:
                try:
                    loaded = api.read_text(p)
                except (api.EditorError, OSError) as e:
                    if not quiet:
                        self.toast(str(e), C.RED)
                    return False
                lang = api.language(p)
                doc = _Doc(next(self._ids), p, "text", self._make_view(lang, loaded.text))
                doc.encoding, doc.eol, doc.mtime, doc.lang = (loaded.encoding, loaded.eol,
                                                               loaded.mtime, lang)
                self._wire(doc)
            self._add_tab(doc)
        else:
            self._select(doc)
        if line:
            self._goto(doc, line, col, length)
        self._save_soon()
        return True

    def new_file(self, title: str = "") -> _Doc:
        n = next(self._untitled)
        doc = _Doc(next(self._ids), "", "text", self._make_view("text", ""))
        doc.title = title or f"Sans titre-{n}"
        self._wire(doc)
        self._add_tab(doc)
        return doc

    def _goto(self, doc: _Doc | None, line: int, col: int = 0, length: int = 0) -> None:
        if doc is None or doc.view is None:
            return
        v = doc.view
        blk = v.document().findBlockByNumber(max(0, min(line, v.blockCount()) - 1))
        cur = QTextCursor(blk)
        cur.setPosition(blk.position() + min(col, max(0, blk.length() - 1)))
        if length:
            cur.setPosition(min(cur.position() + length, blk.position() + blk.length() - 1),
                            QTextCursor.MoveMode.KeepAnchor)
        v.setTextCursor(cur)
        v.centerCursor()
        v.setFocus()

    def _close_doc(self, doc: _Doc, force: bool = False) -> bool:
        if not force and doc.dirty():
            self._select(doc)
            self._banner.ask(doc, "close", f"« {doc.title} » a des modifications non enregistrées.",
                             [("ENREGISTRER", lambda: self._save(doc) and self._close_doc(doc)),
                              ("NE PAS ENREGISTRER", lambda: self._close_doc(doc, force=True)),
                              ("ANNULER", self._banner.done)])
            return False
        i = self._tab_index(doc)
        if self._banner.doc is doc:
            self._banner.done()
        if doc in self._docs:
            self._docs.remove(doc)
        if i >= 0:
            self._tabs.removeTab(i)
        self._stack.removeWidget(doc.widget)
        doc.widget.deleteLater()
        self._save_soon()
        return True

    # ── Saving, the disk ──
    def save_current(self) -> None:
        d = self.current_doc()
        if d is not None:
            self._save(d)

    def _save(self, doc: _Doc) -> bool:
        if doc.kind != "text":
            return True
        if not doc.path:
            return self._save_as(doc)
        text = doc.view.toPlainText()
        try:
            try:
                doc.mtime = api.write_text(doc.path, text, doc.encoding, doc.eol)
            except UnicodeEncodeError:
                doc.encoding = "utf-8"
                doc.mtime = api.write_text(doc.path, text, doc.encoding, doc.eol)
                self.toast(f"{doc.title} contenait des caractères hors Latin-1 : enregistré en UTF-8.",
                           C.ACC2)
        except OSError as e:
            self.toast(f"Pas enregistré : {e.strerror or e}", C.RED)
            return False
        doc.view.document().setModified(False)
        doc.gone = doc.conflict = False
        if self._banner.doc is doc and self._banner.kind in ("disk", "gone"):
            self._banner.done()
        self._update_tab(doc)
        self._flash_status(f"Enregistré : {doc.title}")
        self._files_cache = None
        return True

    def _save_as(self, doc: _Doc) -> bool:
        if doc.kind != "text":
            return False
        start = doc.path or os.path.join(self.folder or str(Path.home()), doc.title)
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer sous", start)
        if not path:
            return False
        doc.path = os.path.abspath(path)
        doc.title = Path(path).name
        lang = api.language(path)
        if lang != doc.lang:
            doc.lang = lang
            doc.view.set_language(lang)
        return self._save(doc)

    def save_all_in(self, folder: str) -> list[str]:
        """Saves every changed file under `folder` (before Claude works on it);
        returns their names."""
        out = []
        for d in self._docs:
            if d.dirty() and d.path and (d.path + os.sep).startswith(folder + os.sep):
                if self._save(d):
                    out.append(d.title)
        return out

    def _poll(self) -> None:
        for doc in list(self._docs):
            if doc.kind != "text" or not doc.path:
                continue
            try:
                m = os.stat(doc.path).st_mtime
            except FileNotFoundError:
                if not doc.gone:
                    doc.gone = True
                    self._update_tab(doc)
                continue
            except OSError:
                continue
            if doc.gone:
                doc.gone = False
                self._update_tab(doc)
            if m == doc.mtime:
                continue
            if not doc.dirty():
                self._reload(doc, m)
            elif not doc.conflict:
                doc.conflict = True
                if doc is self.current_doc():
                    self._ask_conflict(doc)

    def _ask_conflict(self, doc: _Doc) -> None:
        def keep():
            try:
                doc.mtime = os.stat(doc.path).st_mtime
            except OSError:
                pass
            doc.conflict = False
            self._banner.done()

        def reload():
            doc.conflict = False
            self._banner.done()
            self._reload(doc)
        self._banner.ask(doc, "disk", f"« {doc.title} » a changé sur le disque, et tu l'as aussi "
                                      f"modifié ici.",
                         [("RECHARGER", reload), ("GARDER MA VERSION", keep), None])

    def _reload(self, doc: _Doc, mtime: float = 0.0) -> None:
        """The file as it is on disk now, as one step Ctrl+Z can undo, the
        cursor and the scroll where they were."""
        try:
            loaded = api.read_text(doc.path)
        except (api.EditorError, OSError):
            return
        v = doc.view
        if v.toPlainText() == loaded.text:
            doc.mtime = loaded.mtime
            v.document().setModified(False)
            return
        line, col = v.textCursor().blockNumber(), v.textCursor().positionInBlock()
        sb = v.verticalScrollBar().value()
        cur = QTextCursor(v.document())
        cur.beginEditBlock()
        cur.select(QTextCursor.SelectionType.Document)
        cur.insertText(loaded.text)
        cur.endEditBlock()
        v.document().setModified(False)
        doc.encoding, doc.eol, doc.mtime = loaded.encoding, loaded.eol, loaded.mtime
        blk = v.document().findBlockByNumber(min(line, v.blockCount() - 1))
        c = QTextCursor(blk)
        c.setPosition(blk.position() + min(col, blk.length() - 1))
        v.setTextCursor(c)
        v.verticalScrollBar().setValue(sb)
        self._update_tab(doc)

    def files_changed(self, paths: list[str]) -> None:
        """Claude's task wrote these: what is open shows them now."""
        self._files_cache = None
        self._poll()

    # ── Run ──
    def run_current(self) -> None:
        doc = self.current_doc()
        self._show_panel("terminal", True)
        if doc is None or doc.kind != "text":
            self._term.note("Ouvre d'abord le fichier à exécuter.", C.ACC2)
            return
        if not doc.path or doc.dirty():
            if not self._save(doc):
                return
        lang = api.language(doc.path)
        if lang in api.OPEN_INSTEAD:
            QDesktopServices.openUrl(QUrl.fromLocalFile(doc.path))
            self._term.note(f"{doc.title} ouvert avec l'application de l'ordinateur.", C.TEXT_DIM)
            return
        inside = self.folder and (doc.path + os.sep).startswith(self.folder + os.sep)
        cwd = self.folder if inside else os.path.dirname(doc.path)
        try:
            args = api.file_command(doc.path, cwd)
        except api.EditorError as e:
            self._term.note(str(e), C.RED)
            return
        self._term.start(args, cwd, f"{Path(args[0]).name} {self.rel(doc.path)}")

    def _focus_terminal(self) -> None:
        self._show_panel("terminal", True)
        self._term.field.setFocus()

    # ── Find in the file ──
    def _find_open(self, replace: bool) -> None:
        view = self.current_view()
        if view is None:
            return
        sel = view.textCursor().selectedText()
        if sel and "\u2029" not in sel:
            self._find.field.setText(sel)
        self._find.set_replace(replace)
        self._find.show()
        (self._find.rfield if replace and self._find.field.text() else self._find.field).setFocus()
        self._find.field.selectAll()
        self._find_refresh()

    def _find_closed(self) -> None:
        view = self.current_view()
        if view is not None:
            view.set_marks("find", [])
            view.setFocus()

    def _find_rx(self) -> QRegularExpression | None:
        text = self._find.field.text()
        if not text:
            return None
        pat = text if self._find.regex.isChecked() else QRegularExpression.escape(text)
        if self._find.word.isChecked():
            pat = rf"\b(?:{pat})\b"
        opts = (QRegularExpression.PatternOption.NoPatternOption if self._find.case.isChecked()
                else QRegularExpression.PatternOption.CaseInsensitiveOption)
        rx = QRegularExpression(pat, opts)
        return rx if rx.isValid() else None

    def _matches(self, view: _CodeView, rx: QRegularExpression, cap: int = 3000
                 ) -> list[tuple[int, int]]:
        doc = view.document()
        out = []
        cur = QTextCursor(doc)
        end = doc.characterCount() - 1
        while len(out) < cap:
            cur = doc.find(rx, cur)
            if cur.isNull():
                break
            a, b = cur.selectionStart(), cur.selectionEnd()
            if a == b:
                if a + 1 > end:
                    break
                cur = QTextCursor(doc)
                cur.setPosition(a + 1)
                continue
            out.append((a, b))
        return out

    def _find_refresh(self) -> None:
        view = self.current_view()
        if view is None or self._find.isHidden():
            return
        if self._find.field.text() and self._find_rx() is None:
            view.set_marks("find", [])
            self._find.set_count("expression invalide", bad=True)
            return
        rx = self._find_rx()
        if rx is None:
            view.set_marks("find", [])
            self._find.set_count("")
            return
        found = self._matches(view, rx)
        view.mark_ranges("find", found, qcol(C.ACC2, 70))
        pos = view.textCursor().selectionStart()
        idx = next((i for i, (a, _b) in enumerate(found) if a >= pos), 0)
        if not found:
            self._find.set_count("aucun résultat", bad=True)
        else:
            more = "+" if len(found) >= 3000 else ""
            self._find.set_count(f"{idx + 1} sur {len(found)}{more}")

    def _find_step(self, forward: bool = True) -> None:
        view = self.current_view()
        if view is None:
            return
        if self._find.isHidden():
            self._find_open(False)
            return
        rx = self._find_rx()
        if rx is None:
            return
        doc = view.document()
        cur = view.textCursor()
        flags = QTextDocument.FindFlag(0) if forward else QTextDocument.FindFlag.FindBackward
        start = QTextCursor(doc)
        start.setPosition(cur.selectionEnd() if forward else cur.selectionStart())
        hit = doc.find(rx, start, flags)
        if hit.isNull():
            wrap = QTextCursor(doc)
            if not forward:
                wrap.movePosition(QTextCursor.MoveOperation.End)
            hit = doc.find(rx, wrap, flags)
        if hit.isNull() or hit.selectionStart() == hit.selectionEnd():
            return
        view.setTextCursor(hit)
        view.centerCursor()
        self._find_refresh()

    def _replacement(self, matched: str) -> str:
        rep = self._find.rfield.text()
        if not self._find.regex.isChecked():
            return rep
        flags = 0 if self._find.case.isChecked() else re.IGNORECASE
        pat = self._find.field.text()
        if self._find.word.isChecked():
            pat = rf"\b(?:{pat})\b"
        try:
            py_rep = re.sub(r"\$(\d+)", r"\\g<\1>", rep)
            return re.sub(pat, py_rep, matched, count=1, flags=flags)
        except re.error:
            return rep

    def _replace_one(self) -> None:
        view = self.current_view()
        rx = self._find_rx()
        if view is None or rx is None:
            return
        cur = view.textCursor()
        sel = cur.selectedText()
        if sel and rx.match(sel).hasMatch() and rx.match(sel).capturedLength() == len(sel):
            cur.insertText(self._replacement(sel))
        self._find_step(True)

    def _replace_all(self) -> None:
        view = self.current_view()
        rx = self._find_rx()
        if view is None or rx is None:
            return
        found = self._matches(view, rx, cap=100_000)
        if not found:
            return
        doc = view.document()
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        for a, b in reversed(found):
            c = QTextCursor(doc)
            c.setPosition(a)
            c.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
            c.insertText(self._replacement(c.selectedText()))
        edit.endEditBlock()
        self._find_refresh()
        self._flash_status(f"{len(found)} remplacement{'s' if len(found) > 1 else ''} "
                           f"(Ctrl+Z pour annuler)")

    # ── View settings ──
    def _zoom(self, step: int) -> None:
        self._font_size = 10 if step == 0 else max(7, min(24, self._font_size + step))
        for d in self._docs:
            if d.view:
                d.view.set_font_size(self._font_size)
        self._flash_status(f"Taille du texte : {self._font_size}")
        self._save_soon()

    def _toggle_wrap(self) -> None:
        self._wrap = not self._wrap
        for d in self._docs:
            if d.view:
                d.view.set_wrap(self._wrap)
        self._flash_status("Retour à la ligne automatique " + ("activé" if self._wrap else "désactivé"))
        self._save_soon()

    # ── The status bar ──
    def _cursor_settled(self) -> None:
        self.update_status()
        if not self._claude.isHidden():
            self._claude.update_context()

    def _flash_status(self, text: str) -> None:
        self._st_left.setText(text)
        self._st_left.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        QTimer.singleShot(2500, self._status_left)

    def _status_left(self) -> None:
        self._st_left.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        doc = self.current_doc()
        self._st_left.setText((self.rel(doc.path) if doc and doc.path else
                               (doc.title if doc else "")))

    def update_status(self) -> None:
        if not hasattr(self, "_st"):
            return
        doc = self.current_doc()
        st = self._st
        st["claude"].setText(f"✦ Claude · {self._claude.model_name()}"
                             if hasattr(self, "_claude") else "")
        if doc is None or doc.view is None:
            for k in ("pos", "indent", "enc", "eol", "lang"):
                st[k].setText("")
            self._status_left()
            return
        v = doc.view
        cur = v.textCursor()
        pos = f"Ln {cur.blockNumber() + 1}, Col {cur.positionInBlock() + 1}"
        n = len(cur.selectedText())
        if n:
            pos += f"  ({n} sélectionné{'s' if n > 1 else ''})"
        st["pos"].setText(pos)
        st["indent"].setText("Tabulations" if v.indent == "\t" else f"Espaces : {len(v.indent)}")
        st["enc"].setText({"utf-8": "UTF-8", "utf-8-sig": "UTF-8 BOM",
                           "latin-1": "Latin-1"}.get(doc.encoding, doc.encoding))
        st["eol"].setText("CRLF" if doc.eol == "\r\n" else "LF")
        st["lang"].setText(api.label(doc.lang))
        self._status_left()

    # ── For Claude ──
    def focus(self, with_text: bool = True) -> api.Focus | None:
        """Where the developer is, for Claude. Without the text when only the
        position is wanted (the line over Claude's field, on every move)."""
        doc = self.current_doc()
        if doc is None or doc.view is None:
            return None
        v = doc.view
        cur = v.textCursor()
        f = api.Focus(path=doc.path, rel=self.rel(doc.path) if doc.path else doc.title,
                      lang=doc.lang, text=v.toPlainText() if with_text else "",
                      cursor_line=cur.blockNumber() + 1, dirty=doc.dirty())
        if cur.hasSelection():
            a, b = v._line_span()
            f.sel_from, f.sel_to = a + 1, b + 1
            f.selection = cur.selectedText().replace("\u2029", "\n")
        return f

    def ask_claude(self, mode: str) -> None:
        self._show_panel("claude", True)
        self._claude.focus_input(mode)

    def claude_request(self, request: str, mode: str) -> None:
        """From the voice: the request goes in as typed, and is sent."""
        self._show_panel("claude", True)
        self._claude.set_mode(mode if mode in ("ask", "edit", "task") else "edit")
        if self._claude.busy():
            self._claude.input.setPlainText(request)
            self.toast("Claude travaille encore : ta demande attend dans son champ.", C.ACC2)
            return
        self._claude.send(request)

    def insert_text(self, text: str) -> None:
        view = self.current_view()
        if view is None:
            doc = self.new_file()
            view = doc.view
        view.textCursor().insertText(text)
        view.setFocus()

    def apply_proposal(self, doc: _Doc | None, prop: api.Proposal) -> str:
        """Puts Claude's change in the file (not on disk); '' or what went wrong."""
        if doc is None or doc not in self._docs or doc.view is None:
            return "Le fichier n'est plus ouvert : rien n'a été appliqué."
        v = doc.view
        now = v.toPlainText()
        new = prop.new_text
        if now != prop.base:
            new, failed = api.apply_blocks(now, prop.blocks)
            if failed:
                return ("Le fichier a changé depuis la proposition et une partie ne trouve plus sa "
                        "place : redemande à Claude.")
        self._select(doc)
        line = v.textCursor().blockNumber()
        sb = v.verticalScrollBar().value()
        cur = QTextCursor(v.document())
        cur.beginEditBlock()
        cur.select(QTextCursor.SelectionType.Document)
        cur.insertText(new)
        cur.endEditBlock()
        spans = []
        sm = difflib.SequenceMatcher(None, now.split("\n"), new.split("\n"), autojunk=False)
        for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
            if tag != "equal":
                spans.append((j1, max(j1, j2 - 1)))
        blk = v.document().findBlockByNumber(min(line, v.blockCount() - 1))
        v.setTextCursor(QTextCursor(blk))
        v.verticalScrollBar().setValue(sb)
        if spans:
            first = v.document().findBlockByNumber(spans[0][0])
            v.setTextCursor(QTextCursor(first))
            v.centerCursor()
        v.flash_lines(spans)
        v.setFocus()
        return ""
