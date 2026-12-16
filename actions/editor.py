"""
ÉDITEUR — a code editor in the window, where Claude does the coding.

The page itself is EditorPage in ui.py: explorer, tabs, a terminal, and a
Claude panel on the right. This module is what the page and the `editor`
voice tool share: the files, the search, the commands of the terminal, and
every call to Claude.

CLAUDE ONLY
    Writing code here is Claude's job, never Gemini's: every call goes straight
    to core/claude.py, not through core/gemini.py (whose ladder hands a call to
    Gemini when Claude cannot answer). The "Gemini only" engine switch is not
    read either. When Claude is missing, signed out or over its limit, the panel
    says so and nothing answers in its place. The voice only routes: it passes
    the request word for word.

THREE WAYS TO ASK (the panel's modes)
    ask    a question about the open file or its selection: one call, no tools.
    edit   a change to the open file: one call, no tools. Claude answers with
           SEARCH/REPLACE blocks, only the lines that change, applied here and
           shown as a diff; nothing is written before the user applies it.
    task   Claude Code as an agent in the open folder: it reads, edits several
           files, runs the tests.

TOKENS (measured 2026-12-09, Claude Code 2.1.299)
    - An edit comes back as blocks, not as the whole file: the output, the
      dearest part of a call, is the size of the change.
    - A file over WHOLE_CHARS is not sent whole: its outline (definitions with
      their line numbers) and the lines round the selection or the cursor.
    - A selection inside a file that is sent whole is named by its lines,
      not sent a second time.
    - A task gets Read, Write, Edit, Glob, Grep and Bash only, and the PATH of
      the project (its .venv), never this app's Python. The other four
      of core/claude.AGENT_TOOLS (WebSearch, WebFetch, Skill, TodoWrite) are
      sent on every turn of an agent run: 11.8 k input tokens per turn with
      them, 7.9 k without, on the same trivial run (Haiku).
    - Every answer shows what it cost, from Claude Code's own count.
"""
from __future__ import annotations

import codecs
import difflib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from core import claude

if getattr(sys, "frozen", False):
    _BASE = Path(sys.executable).parent
else:
    _BASE = Path(__file__).resolve().parent.parent

STATE_FILE = _BASE / "config" / "editor.json"
# What was not saved when the app closed: given back as unsaved tabs.
BACKUP_FILE = _BASE / "config" / "editor_unsaved.json"

MAX_OPEN_BYTES = 5 * 1024 * 1024      # a bigger file is not opened as text
WHOLE_CHARS = 48_000                  # ~12 k tokens: above, a file is sent in part
WINDOW_LINES = 120                    # lines sent either side of the selection/cursor
_SEARCH_MAX_FILE = 1_000_000
_SEARCH_MAX_HITS = 2_000
_WALK_MAX = 20_000
_ASK_TIMEOUT = 240
_EDIT_TIMEOUT = 360
_TASK_TIMEOUT = 20 * 60

MODELS = (("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku"))

# Hidden in the explorer: nobody opens these by hand.
HIDDEN_NAMES = {".git", ".hg", ".svn", "__pycache__", ".mypy_cache", ".pytest_cache",
                ".ruff_cache", ".DS_Store", "Thumbs.db"}
# Also skipped by the search and the quick open: big, generated, or someone else's.
SKIP_DIRS = HIDDEN_NAMES | {"node_modules", ".venv", "venv", "env", ".tox", "dist", "build",
                            ".next", ".nuxt", ".svelte-kit", "target", ".gradle", ".cache",
                            "coverage", "site-packages", ".idea", ".eggs"}
_DOT_DIRS_KEPT = {".github", ".claude", ".vscode"}

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico"}


class EditorError(Exception):
    pass


# ── Languages ────────────────────────────────────────────────────────────────

_SUFFIX = {
    ".py": "python", ".pyw": "python", ".pyi": "python",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript",
    ".json": "json", ".jsonc": "json", ".ipynb": "json", ".webmanifest": "json",
    ".html": "html", ".htm": "html", ".vue": "html", ".svelte": "html",
    ".xml": "xml", ".svg": "xml", ".xaml": "xml", ".plist": "xml", ".csproj": "xml",
    ".css": "css", ".scss": "scss", ".sass": "scss", ".less": "scss",
    ".md": "markdown", ".markdown": "markdown",
    ".sh": "shell", ".bash": "shell", ".zsh": "shell",
    ".yml": "yaml", ".yaml": "yaml", ".toml": "toml",
    ".ini": "ini", ".cfg": "ini", ".conf": "ini", ".env": "ini", ".properties": "ini",
    ".sql": "sql",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp",
    ".hh": "cpp", ".cs": "csharp", ".java": "java", ".kt": "kotlin", ".kts": "kotlin",
    ".go": "go", ".rs": "rust", ".php": "php", ".rb": "ruby", ".lua": "lua",
    ".swift": "swift", ".dart": "dart", ".r": "r", ".pl": "perl",
    ".ps1": "powershell", ".bat": "batch", ".cmd": "batch",
}
_NAMES = {"dockerfile": "dockerfile", "makefile": "makefile", "gnumakefile": "makefile",
          ".gitignore": "ini", ".dockerignore": "ini", ".gitattributes": "ini",
          ".editorconfig": "ini", ".env": "ini"}

# label, line comment, block comment, default indent
LANGS: dict[str, tuple[str, str, tuple[str, str] | None, str]] = {
    "python": ("Python", "#", None, "    "),
    "javascript": ("JavaScript", "//", ("/*", "*/"), "  "),
    "typescript": ("TypeScript", "//", ("/*", "*/"), "  "),
    "json": ("JSON", "", None, "  "),
    "html": ("HTML", "", ("<!--", "-->"), "  "),
    "xml": ("XML", "", ("<!--", "-->"), "  "),
    "css": ("CSS", "", ("/*", "*/"), "  "),
    "scss": ("SCSS", "//", ("/*", "*/"), "  "),
    "markdown": ("Markdown", "", ("<!--", "-->"), "  "),
    "shell": ("Shell", "#", None, "  "),
    "yaml": ("YAML", "#", None, "  "),
    "toml": ("TOML", "#", None, "  "),
    "ini": ("Config", "#", None, "    "),
    "sql": ("SQL", "--", ("/*", "*/"), "  "),
    "c": ("C", "//", ("/*", "*/"), "    "),
    "cpp": ("C++", "//", ("/*", "*/"), "    "),
    "csharp": ("C#", "//", ("/*", "*/"), "    "),
    "java": ("Java", "//", ("/*", "*/"), "    "),
    "kotlin": ("Kotlin", "//", ("/*", "*/"), "    "),
    "go": ("Go", "//", ("/*", "*/"), "\t"),
    "rust": ("Rust", "//", ("/*", "*/"), "    "),
    "php": ("PHP", "//", ("/*", "*/"), "    "),
    "ruby": ("Ruby", "#", None, "  "),
    "lua": ("Lua", "--", None, "  "),
    "swift": ("Swift", "//", ("/*", "*/"), "    "),
    "dart": ("Dart", "//", ("/*", "*/"), "  "),
    "r": ("R", "#", None, "  "),
    "perl": ("Perl", "#", None, "    "),
    "powershell": ("PowerShell", "#", ("<#", "#>"), "    "),
    "batch": ("Batch", "::", None, "    "),
    "dockerfile": ("Dockerfile", "#", None, "    "),
    "makefile": ("Makefile", "#", None, "\t"),
    "text": ("Texte", "", None, "    "),
}


def language(path: str | Path) -> str:
    p = Path(path)
    name = p.name.lower()
    if name in _NAMES:
        return _NAMES[name]
    if name.startswith("dockerfile"):
        return "dockerfile"
    return _SUFFIX.get(p.suffix.lower(), "text")


def label(lang: str) -> str:
    return LANGS.get(lang, LANGS["text"])[0]


def comment_marks(lang: str) -> tuple[str, tuple[str, str] | None]:
    info = LANGS.get(lang, LANGS["text"])
    return info[1], info[2]


def detect_indent(text: str, lang: str) -> str:
    """The indentation the file already uses (a tab, 2 or 4 spaces), or the
    language's habit for a file without any."""
    tabs = spaces = 0
    widths: dict[int, int] = {}
    prev = 0
    for line in text.splitlines()[:400]:
        if not line.strip():
            continue
        if line.startswith("\t"):
            tabs += 1
            continue
        n = len(line) - len(line.lstrip(" "))
        if n:
            spaces += 1
        d = n - prev
        if d in (2, 3, 4, 8):
            widths[d] = widths.get(d, 0) + 1
        prev = n
    if tabs > spaces:
        return "\t"
    if widths:
        return " " * max(widths, key=lambda k: (widths[k], k == 4))
    return LANGS.get(lang, LANGS["text"])[3]


# ── Files ────────────────────────────────────────────────────────────────────

@dataclass
class Loaded:
    text: str
    encoding: str = "utf-8"
    eol: str = "\n"
    mtime: float = 0.0


def is_image(path: str | Path) -> bool:
    return Path(path).suffix.lower() in IMAGE_SUFFIXES


def read_text(path: str | Path) -> Loaded:
    """A text file as the editor shows it: line ends made \\n (the ones it had
    are put back on save), UTF-8 or else Latin-1. Raises EditorError for a
    file that is too big or is not text."""
    p = Path(path)
    try:
        st = p.stat()
    except OSError as e:
        raise EditorError(f"introuvable : {p.name} ({e.strerror or e})")
    if st.st_size > MAX_OPEN_BYTES:
        raise EditorError(f"{p.name} fait {st.st_size // (1024 * 1024)} Mo — trop gros pour "
                          f"l'éditeur (5 Mo au plus)")
    data = p.read_bytes()
    if b"\0" in data[:8192]:
        raise EditorError(f"{p.name} n'est pas un fichier texte")
    encoding = "utf-8"
    if data.startswith(codecs.BOM_UTF8):
        encoding, data = "utf-8-sig", data[len(codecs.BOM_UTF8):]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        encoding, text = "latin-1", data.decode("latin-1")
    eol = "\r\n" if "\r\n" in text[:20000] else "\n"
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return Loaded(text, encoding, eol, st.st_mtime)


def write_text(path: str | Path, text: str, encoding: str = "utf-8", eol: str = "\n") -> float:
    """Writes the editor's text with the file's own line ends and encoding.
    Through a temporary file in the same folder, so a crash mid-write leaves
    the old file whole; the old file's permissions are kept. Returns the new
    modification time."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if eol != "\n":
        text = text.replace("\n", eol)
    data = text.encode("utf-8-sig" if encoding == "utf-8-sig" else encoding, errors="strict")
    fd, tmp = tempfile.mkstemp(prefix=f".{p.name}.", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if p.exists():
            shutil.copymode(p, tmp)
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return p.stat().st_mtime


def _skip_dir(name: str) -> bool:
    return name in SKIP_DIRS or (name.startswith(".") and name not in _DOT_DIRS_KEPT)


def walk_files(root: str | Path, limit: int = _WALK_MAX) -> tuple[list[str], bool]:
    """Every file under `root` worth opening, as paths relative to it with /,
    and whether the list was cut at `limit`."""
    root = Path(root)
    out: list[str] = []
    for here, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not _skip_dir(d))
        rel = Path(here).relative_to(root)
        for f in sorted(files):
            if f in HIDDEN_NAMES:
                continue
            out.append((rel / f).as_posix())
            if len(out) >= limit:
                return out, True
    return out, False


@dataclass
class Hit:
    rel: str
    line: int          # 1-based
    start: int         # where the match is in `text`
    end: int
    text: str          # the line, cut round the match when long
    col: int = 0       # where it is in the whole line
    length: int = 0


def search(root: str | Path, query: str, regex: bool = False, case: bool = False,
           word: bool = False, cancel: threading.Event | None = None
           ) -> tuple[list[Hit], bool, int]:
    """Every match of `query` in the text files under `root`: (hits, cut at
    the limit, files read). Raises EditorError for a bad pattern."""
    if not query:
        return [], False, 0
    pat = query if regex else re.escape(query)
    if word:
        pat = rf"\b(?:{pat})\b"
    try:
        rx = re.compile(pat, 0 if case else re.IGNORECASE)
    except re.error as e:
        raise EditorError(f"expression invalide : {e}")
    files, _ = walk_files(root)
    hits: list[Hit] = []
    read = 0
    for rel in files:
        if cancel is not None and cancel.is_set():
            break
        p = Path(root) / rel
        try:
            if p.stat().st_size > _SEARCH_MAX_FILE or is_image(p):
                continue
            data = p.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:4096]:
            continue
        read += 1
        text = data.decode("utf-8", errors="replace")
        if not rx.search(text):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for m in rx.finditer(line):
                if m.end() == m.start():
                    continue
                s, e, shown = m.start(), m.end(), line
                if len(line) > 220:
                    a = max(0, s - 80)
                    shown = ("…" if a else "") + line[a:a + 200]
                    s, e = s - a + (1 if a else 0), min(e - a + (1 if a else 0), len(shown))
                hits.append(Hit(rel, n, s, e, shown, m.start(), m.end() - m.start()))
                if len(hits) >= _SEARCH_MAX_HITS:
                    return hits, True, read
    return hits, False, read


_OUTLINE = {
    "python": re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+\w+"),
    "javascript": re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\*?\s+\w+"
                             r"|class\s+\w+|(?:const|let|var)\s+\w+\s*=\s*(?:async\s*)?"
                             r"(?:function|\([^)]*\)\s*=>|\w+\s*=>))"),
    "markdown": re.compile(r"^#{1,6}\s"),
    "html": re.compile(r"^\s*<(?:h[1-6]|section|header|footer|main|nav|script|style|form)\b"),
    "css": re.compile(r"^[^\s{}][^{]*\{"),
}
_OUTLINE["typescript"] = _OUTLINE["javascript"]
_OUTLINE["scss"] = _OUTLINE["css"]
_OUTLINE_GENERIC = re.compile(r"^\S.*[({:]\s*$")


def outline(text: str, lang: str, limit: int = 250) -> list[tuple[int, str]]:
    """The lines that define something: (line number, the line)."""
    rx = _OUTLINE.get(lang, _OUTLINE_GENERIC)
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if rx.match(line):
            out.append((n, line.rstrip()[:160]))
            if len(out) >= limit:
                break
    return out


# ── State ────────────────────────────────────────────────────────────────────

def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def load_state() -> dict:
    return _read_json(STATE_FILE)


def save_state(state: dict) -> None:
    try:
        _write_json(STATE_FILE, state)
    except OSError as e:
        print(f"[Editor] state not saved: {e}")


def save_unsaved(buffers: list[dict]) -> None:
    """[{path, text, encoding, eol}] — the tabs with changes not saved."""
    try:
        if buffers:
            _write_json(BACKUP_FILE, {"buffers": buffers})
        else:
            BACKUP_FILE.unlink(missing_ok=True)
    except OSError as e:
        print(f"[Editor] unsaved changes not kept: {e}")


def take_unsaved() -> list[dict]:
    data = _read_json(BACKUP_FILE).get("buffers") or []
    BACKUP_FILE.unlink(missing_ok=True)
    return [b for b in data if isinstance(b, dict) and isinstance(b.get("text"), str)]


# ── Claude ───────────────────────────────────────────────────────────────────

def claude_ready() -> tuple[bool, str]:
    """(usable, why not) — installed is all that is checked; a signed-out or
    rested Claude says so itself on the first call."""
    if claude.binary() is None:
        return False, ("Claude Code n'est pas installé sur cet ordinateur — "
                       "l'éditeur ne travaille qu'avec Claude.")
    return True, ""


def default_model() -> str:
    m = str(load_state().get("model") or "").lower()
    if m in dict(MODELS):
        return m
    m = claude.model_for(claude.SMART).lower()
    return m if m in dict(MODELS) else "opus"


def explain(e: BaseException) -> str:
    """What went wrong, for the panel, in French."""
    if isinstance(e, claude.ClaudeCancelled):
        return "Arrêté."
    msg = str(e)
    low = msg.lower()
    if "not installed" in low:
        return claude_ready()[1]
    if any(s in low for s in ("not logged in", "/login", "oauth", "authentication",
                              "401", "unauthorized", "invalid api key")):
        return ("Claude n'est pas connecté : lance `claude setup-token` et colle le jeton "
                "dans ⚙ SETUP → CLAUDE.")
    if any(s in low for s in ("usage limit", "rate limit", "limit reached", "429",
                              "overloaded", "credit balance")):
        return ("Claude a atteint sa limite d'utilisation : réessaie plus tard. L'éditeur "
                "ne passe pas la main à Gemini.")
    if "did not answer within" in low:
        return "Claude n'a pas répondu à temps."
    if "slot" in low or "already running" in low:
        return "Claude est déjà occupé par d'autres tâches : réessaie dans un instant."
    return f"Claude : {msg[:300]}"


@dataclass
class Focus:
    """What the editor shows when Claude is asked: the file and where the
    developer is in it."""
    path: str = ""            # absolute ('' = no file open)
    rel: str = ""             # as Claude is shown it
    lang: str = "text"
    text: str = ""
    sel_from: int = 0         # selected lines, 1-based, 0 = no selection
    sel_to: int = 0
    selection: str = ""
    cursor_line: int = 1
    dirty: bool = False


@dataclass
class Cost:
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_cached: int = 0
    seconds: float = 0.0

    def add(self, res: claude.Result) -> None:
        self.tokens_in += res.tokens_in
        self.tokens_out += res.tokens_out
        self.tokens_cached += res.tokens_cached
        self.seconds += res.duration_s


@dataclass
class Reply:
    text: str
    cost: Cost


@dataclass
class Proposal:
    summary: str                 # Claude's words before the blocks
    base: str                    # the text the blocks were made for
    new_text: str
    blocks: list[tuple[str, str]]
    failed: list[int]            # numbers (1-based) of the blocks that matched nothing
    cost: Cost


@dataclass
class TaskResult:
    text: str
    changed: list[str]           # files Claude wrote or edited (absolute)
    cost: Cost
    turns: int = 0


_ASK_SYSTEM = (
    "You are Claude, the coding assistant built into a code editor. The developer's file "
    "(or the part of it that matters) is given, then their question. Answer it directly: "
    "the answer first, then only what supports it; no preamble, no closing offer. "
    "Markdown is fine; put code in fenced blocks with the language. Point at code by its "
    "line numbers. Reply in the language of the question."
)

_EDIT_SYSTEM = """You edit one file in a code editor. Reply with:
1. One or two sentences saying what you change, in the language of the request.
2. Then the edit blocks, and nothing after them:

<<<<<<< SEARCH
lines copied exactly from the file
=======
the lines that replace them
>>>>>>> REPLACE

Rules:
- SEARCH must match the file character for character, indentation included, and
  contain enough lines to be unique in the file.
- Keep each block small: the lines that change plus one or two around them. Never
  repeat the whole file when a few blocks do.
- To insert, put the line before the insertion in SEARCH and repeat it in REPLACE.
- To delete, leave REPLACE empty.
- For an empty file, leave SEARCH empty and put the whole content in REPLACE.
- Blocks in the order they appear in the file. Keep the file's style.
- If the request cannot be done in this file, say why and give no block."""

_TASK_TOOLS = ("Read", "Write", "Edit", "Glob", "Grep", "Bash")
_TASK_BASH = ("npm run *", "npm test", "npm test *", "pytest", "pytest *",
              "git status", "git diff", "git diff *", "git log *")
# A project without its own .venv: a Python package would land in the
# computer's Python or in ~/.local, so none is installed.
_NO_PIP = ("pip install *", "pip3 install *", "python3 -m pip *", "python -m pip *",
           "* --break-system-packages*")


def _task_system(folder: str, has_venv: bool) -> str:
    pip = ("" if has_venv else
           " This project has no virtual environment (.venv): do not install Python "
           "packages; if one is missing, name it in your final message instead.")
    return (
        f"\n\nYou are working inside a code editor, on the folder {folder} (your current "
        f"directory). The developer cannot answer questions while you work: make sensible "
        f"choices and finish the job. Change only what the request needs, in the project's "
        f"existing style; leave untouched code as it is. Run the tests or the script only "
        f"when that is quick and checks your change.{pip} Your final message: at most four "
        f"sentences in the developer's language, on what you changed and anything they "
        f"must do, then each file you created or changed, one path per line."
    )


def _numbered(text: str, first: int = 1) -> str:
    return "\n".join(f"{n:>5}  {line}" for n, line in enumerate(text.split("\n"), first))


def _file_block(f: Focus, for_edit: bool) -> str:
    """The file as Claude is shown it: whole when it is small enough, else its
    outline and the lines round the selection or the cursor. Line numbers go
    in for a question (so the answer can point at them), not for an edit
    (SEARCH must be copied from the text, and a number would come with it)."""
    lines = f.text.split("\n")
    head = f"FILE: {f.rel or 'untitled'} ({label(f.lang)}, {len(lines)} lines"
    head += ", with changes not saved yet)" if f.dirty else ")"
    if len(f.text) <= WHOLE_CHARS:
        body = f.text if for_edit else _numbered(f.text)
        out = f"{head}\n<file>\n{body}\n</file>"
        shown = (1, len(lines))
    else:
        centre_a = f.sel_from or f.cursor_line
        centre_b = f.sel_to or f.cursor_line
        a = max(1, centre_a - WINDOW_LINES)
        b = min(len(lines), centre_b + WINDOW_LINES)
        part = "\n".join(lines[a - 1:b])
        body = part if for_edit else _numbered(part, a)
        marks = "\n".join(f"{n}: {t}" for n, t in outline(f.text, f.lang))
        out = (f"{head} — too long to send whole: its outline, then lines {a}–{b}."
               + (" Copy SEARCH text from these lines only." if for_edit else "")
               + f"\n<outline>\n{marks}\n</outline>\n<lines from=\"{a}\" to=\"{b}\">\n"
               + f"{body}\n</lines>")
        shown = (a, b)
    if f.sel_from:
        where = (f"line {f.sel_from}" if f.sel_from == f.sel_to
                 else f"lines {f.sel_from}–{f.sel_to}")
        out += f"\nSELECTED: {where} — the request is about this part."
        inside = shown[0] <= f.sel_from and f.sel_to <= shown[1]
        if f.selection and (not inside or len(f.selection) <= 300):
            out += f"\n<selection>\n{f.selection}\n</selection>"
    elif f.path or f.text:
        out += f"\nCURSOR: line {f.cursor_line}."
    return out


def ask(question: str, focus: Focus | None, history: list[tuple[str, str]] = (),
        model: str = "", cancel: threading.Event | None = None) -> Reply:
    """One question to Claude about the open file. `history` is the panel's
    last exchanges, (question, answer), oldest first."""
    parts = [_file_block(focus, False) if focus and (focus.path or focus.text)
             else "No file is open."]
    if history:
        lines = []
        for q, a in list(history)[-3:]:
            lines.append(f"Q: {q[:800]}\nA: {a[:1500]}")
        parts.append("EARLIER IN THIS CONVERSATION:\n" + "\n\n".join(lines))
    parts.append(f"QUESTION:\n{question}")
    cost = Cost()
    res = claude.ask_full("\n\n".join(parts), claude.SMART, system=_ASK_SYSTEM,
                          timeout=_ASK_TIMEOUT, model=model, cancel=cancel)
    cost.add(res)
    return Reply(res.text, cost)


_BLOCK = re.compile(r"^<{5,9} ?SEARCH[^\n]*\n(.*?)^={5,9}[ \t]*\n(.*?)^>{5,9} ?REPLACE[^\n]*$",
                    re.S | re.M)


def parse_blocks(reply: str) -> tuple[str, list[tuple[str, str]]]:
    """(Claude's words, [(search, replace)]) from an edit reply."""
    blocks = [(m.group(1), m.group(2)) for m in _BLOCK.finditer(reply)]
    first = _BLOCK.search(reply)
    words = reply[:first.start()] if first else reply
    words = re.sub(r"```[\w+-]*\s*$", "", words.strip()).strip()
    return words, blocks


def _lines(s: str) -> list[str]:
    if s.endswith("\n"):
        s = s[:-1]
    return s.split("\n") if s else []


def _find(hay: list[str], want: list[str], start: int, key) -> int:
    n = len(want)
    if not n:
        return -1
    w = [key(x) for x in want]
    for i in list(range(start, len(hay) - n + 1)) + list(range(0, min(start, len(hay) - n + 1))):
        if key(hay[i]) == w[0] and all(key(hay[i + k]) == w[k] for k in range(1, n)):
            return i
    return -1


def apply_blocks(text: str, blocks: list[tuple[str, str]]) -> tuple[str, list[int]]:
    """The text with every block applied, and the numbers of the blocks whose
    SEARCH was found nowhere. A SEARCH is looked for as written, then without
    the spaces at the ends of its lines, then without its indentation — in
    which case REPLACE is moved to the file's indentation."""
    hay = text.split("\n")
    failed: list[int] = []
    pos = 0
    for n, (search, replace) in enumerate(blocks, 1):
        want, put = _lines(search), _lines(replace)
        if not want:
            if not "".join(hay).strip():
                hay = put[:] if put else [""]
            else:
                if hay and hay[-1] == "":
                    hay = hay[:-1] + put + [""]
                else:
                    hay = hay + put
            continue
        i = _find(hay, want, pos, lambda s: s)
        if i < 0:
            i = _find(hay, want, pos, str.rstrip)
        if i < 0:
            i = _find(hay, want, pos, str.strip)
            if i >= 0:
                had = hay[i][:len(hay[i]) - len(hay[i].lstrip())]
                was = want[0][:len(want[0]) - len(want[0].lstrip())]
                put = [(had + line[len(was):] if line.startswith(was) else had + line.lstrip())
                       if line.strip() else line for line in put]
        if i < 0:
            failed.append(n)
            continue
        hay[i:i + len(want)] = put
        pos = i + len(put)
    return "\n".join(hay), failed


def diff_lines(old: str, new: str) -> tuple[list[str], int, int]:
    """A unified diff of the two texts (no file header), lines added, removed."""
    out = list(difflib.unified_diff(old.split("\n"), new.split("\n"), lineterm="", n=2))[2:]
    plus = sum(1 for x in out if x.startswith("+"))
    minus = sum(1 for x in out if x.startswith("-"))
    return out, plus, minus


def propose_edit(request: str, focus: Focus, model: str = "",
                 cancel: threading.Event | None = None) -> Proposal:
    """Claude's change to the open file, as a proposal: nothing is written.
    When a block matches nothing, Claude is asked once more for all of them."""
    prompt = f"{_file_block(focus, True)}\n\nREQUEST:\n{request}"
    cost = Cost()
    res = claude.ask_full(prompt, claude.SMART, system=_EDIT_SYSTEM, timeout=_EDIT_TIMEOUT,
                          model=model, cancel=cancel)
    cost.add(res)
    words, blocks = parse_blocks(res.text)
    new, failed = apply_blocks(focus.text, blocks)
    if blocks and failed and not (cancel is not None and cancel.is_set()):
        again = (f"{prompt}\n\nYOUR ANSWER:\n{res.text}\n\nThe SEARCH of block "
                 f"{', '.join(map(str, failed))} matches nothing in the file. Answer again "
                 f"with ALL the blocks, each SEARCH copied exactly from the file.")
        res2 = claude.ask_full(again, claude.SMART, system=_EDIT_SYSTEM, timeout=_EDIT_TIMEOUT,
                               model=model, cancel=cancel)
        cost.add(res2)
        words2, blocks2 = parse_blocks(res2.text)
        new2, failed2 = apply_blocks(focus.text, blocks2)
        if blocks2 and len(failed2) < len(failed):
            words, blocks, new, failed = words2 or words, blocks2, new2, failed2
    return Proposal(words, focus.text, new, blocks, failed, cost)


def run_task(request: str, folder: str, focus: Focus | None = None, model: str = "",
             on_line: Callable[[str], None] | None = None,
             cancel: threading.Event | None = None) -> TaskResult:
    """Claude Code as an agent in `folder`, for work over several files."""
    changed: list[str] = []

    def on_event(ev: dict) -> None:
        if ev.get("type") != "assistant":
            return
        what = claude.tool_activity(ev)
        if what and on_line:
            on_line(what)
        for b in (ev.get("message") or {}).get("content") or ():
            if b.get("type") == "tool_use" and b.get("name") in ("Write", "Edit", "MultiEdit",
                                                                   "NotebookEdit"):
                fp = str((b.get("input") or {}).get("file_path") or "")
                if fp:
                    fp = str((Path(folder) / fp).resolve()) if not os.path.isabs(fp) else fp
                    if fp not in changed:
                        changed.append(fp)

    where = ""
    if focus and focus.rel:
        where = f"Open in the editor: {focus.rel}, cursor at line {focus.cursor_line}"
        if focus.sel_from:
            where += f", lines {focus.sel_from}–{focus.sel_to} selected"
        where += ".\n\n"
    has_venv = venv_bin(folder) is not None
    res = claude.agent(f"{where}REQUEST:\n{request}",
                       append_system=_task_system(folder, has_venv),
                       model=model, cwd=Path(folder), allow_bash=True, timeout=_TASK_TIMEOUT,
                       on_event=on_event, extra_bash=_TASK_BASH, cancel=cancel,
                       slot_wait=30, tools=_TASK_TOOLS, env=project_path(folder),
                       deny_bash=() if has_venv else _NO_PIP)
    cost = Cost()
    cost.add(res)
    return TaskResult(res.text, changed, cost, res.turns)


def fmt_cost(c: Cost) -> str:
    def k(n: int) -> str:
        return f"{n / 1000:.1f} k".replace(".", ",") if n >= 1000 else str(n)
    out = f"{k(c.tokens_in)} tokens en entrée · {k(c.tokens_out)} en sortie"
    if c.tokens_cached:
        out += f" · {k(c.tokens_cached)} relus du cache"
    return out + f" · {c.seconds:.1f} s".replace(".", ",")


# ── The terminal ─────────────────────────────────────────────────────────────

_RUNNERS = {"javascript": ["node"], "shell": ["bash"], "ruby": ["ruby"], "php": ["php"],
            "lua": ["lua"], "perl": ["perl"], "go": ["go", "run"], "r": ["Rscript"],
            "powershell": ["pwsh", "-File"], "typescript": ["npx", "--yes", "tsx"]}
# Opened with the computer's own app rather than run.
OPEN_INSTEAD = {"html", "markdown", "xml"}
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-_]")


def venv_bin(folder: str | Path) -> Path | None:
    """The bin (Scripts) folder of the project's own virtual environment."""
    for name in (".venv", "venv", "env"):
        d = Path(folder) / name / ("Scripts" if sys.platform == "win32" else "bin")
        if (d / ("python.exe" if sys.platform == "win32" else "python")).exists():
            return d
    return None


def project_path(folder: str | Path) -> dict:
    """PATH and VIRTUAL_ENV for work in the user's project: the project's own
    venv first when it has one, and never this app's Python. Without this, a
    `pip install` from the terminal or from Claude's task went into MARK LV's
    own .venv (seen 2026-12-09: a task installed pytest there)."""
    mine = {os.path.normcase(str(Path(sys.executable).parent)),
            os.path.normcase(str(_BASE / ".venv" / ("Scripts" if sys.platform == "win32"
                                                    else "bin")))}
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep)
             if p and os.path.normcase(p) not in mine]
    vb = venv_bin(folder)
    if vb is not None:
        return {"PATH": os.pathsep.join([str(vb)] + parts), "VIRTUAL_ENV": str(vb.parent)}
    return {"PATH": os.pathsep.join(parts), "VIRTUAL_ENV": None}


def run_env(folder: str | Path) -> dict:
    """The environment of a command: the app's own, without what a parent
    Claude Code session set for its children, with the project's venv in
    place of the app's (as an activated terminal would have it)."""
    env = {k: v for k, v in os.environ.items() if k not in claude._SESSION_VARS}
    env.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", NO_COLOR="1", TERM="dumb")
    for k, v in project_path(folder).items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    return env


def file_command(path: str | Path, folder: str | Path) -> list[str]:
    """How the terminal runs this file. Raises EditorError when it cannot."""
    p = Path(path)
    lang = language(p)
    where = project_path(folder)["PATH"]
    if lang == "python":
        vb = venv_bin(folder)
        if vb is not None:
            exe = str(vb / ("python.exe" if sys.platform == "win32" else "python"))
        else:
            exe = shutil.which("python3", path=where) or shutil.which("python", path=where) or ""
        if not exe:
            raise EditorError("Python n'est pas installé")
        return [exe, str(p)]
    if lang == "batch" and sys.platform == "win32":
        return ["cmd", "/c", str(p)]
    runner = _RUNNERS.get(lang)
    if not runner:
        raise EditorError(f"rien pour exécuter un fichier {label(lang)} — tape la commande "
                          f"dans le terminal")
    if not shutil.which(runner[0], path=where):
        raise EditorError(f"« {runner[0]} » n'est pas installé")
    return runner + [str(p)]


def shell_command(line: str) -> list[str]:
    if sys.platform == "win32":
        return ["cmd", "/c", line]
    return [shutil.which("bash") or "/bin/sh", "-c", line]


class Run:
    """One command of the terminal. Its output (stdout and stderr together)
    goes to `on_output` in pieces as it comes, from a thread; `on_exit(code,
    seconds, stopped)` when it ends. What is typed while it runs goes to its
    standard input."""

    def __init__(self, args: list[str], cwd: str | Path, on_output: Callable[[str], None],
                 on_exit: Callable[[int, float, bool], None], env: dict | None = None):
        self.on_output, self.on_exit = on_output, on_exit
        self.stopped = False
        self.t0 = time.monotonic()
        kw: dict = {}
        if sys.platform == "win32":
            kw["creationflags"] = (subprocess.CREATE_NO_WINDOW
                                   | subprocess.CREATE_NEW_PROCESS_GROUP)
        else:
            kw["start_new_session"] = True
        try:
            self.proc = subprocess.Popen(args, cwd=str(cwd), env=env or run_env(cwd),
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, **kw)
        except OSError as e:
            raise EditorError(f"impossible de lancer « {args[0]} » : {e.strerror or e}")
        threading.Thread(target=self._pump, daemon=True, name="editor-run").start()

    def _pump(self) -> None:
        dec = codecs.getincrementaldecoder("utf-8")("replace")
        fd = self.proc.stdout.fileno()
        while True:
            try:
                chunk = os.read(fd, 8192)
            except OSError:
                break
            if not chunk:
                break
            self._out(dec.decode(chunk))
        self._out(dec.decode(b"", final=True))
        code = self.proc.wait()
        try:
            self.on_exit(code, time.monotonic() - self.t0, self.stopped)
        except Exception:
            pass

    def _out(self, text: str) -> None:
        if text:
            text = _ANSI.sub("", text).replace("\r\n", "\n").replace("\r", "\n")
            try:
                self.on_output(text)
            except Exception:
                pass

    @property
    def running(self) -> bool:
        return self.proc.poll() is None

    def write(self, text: str) -> None:
        try:
            self.proc.stdin.write(text.encode("utf-8"))
            self.proc.stdin.flush()
        except (OSError, ValueError):
            pass

    def stop(self) -> None:
        if not self.running:
            return
        self.stopped = True
        try:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)],
                               capture_output=True, timeout=10)
            else:
                os.killpg(self.proc.pid, signal.SIGKILL)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


# ── A real terminal: a shell in a pseudo-terminal (idea #34) ─────────────────
#
# ptyprocess (ISC) on Linux and macOS, pywinpty (MIT) on Windows give the
# shell a terminal of its own, so interactive programs work (python, npm
# init, git commit without -m, ssh). What it prints, escape codes included,
# goes to on_output; the page draws it with pyte (ui_editor._PtyView).

def pty_available() -> bool:
    """Can the editor have a real terminal here (the packages installed)?"""
    try:
        import pyte  # noqa: F401
        if sys.platform == "win32":
            import winpty  # noqa: F401
        else:
            import ptyprocess  # noqa: F401
        return True
    except ImportError:
        return False


def shell_argv() -> list[str]:
    """The user's shell: $SHELL (bash when unset), PowerShell on Windows."""
    if sys.platform == "win32":
        exe = shutil.which("pwsh") or shutil.which("powershell") or "powershell.exe"
        return [exe, "-NoLogo"]
    shell = os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh"
    return [shell, "-i"]


def pty_env(folder: str | Path) -> dict:
    """run_env() for a terminal that shows colours: the project's venv first,
    never this app's (project_path)."""
    env = run_env(folder)
    env.pop("NO_COLOR", None)
    env.update(TERM="xterm-256color", COLORTERM="truecolor")
    # A parent that runs git without a person (Claude Code sets GIT_EDITOR=true)
    # would make `git commit` without -m commit nothing here.
    for k in ("GIT_EDITOR", "EDITOR", "VISUAL"):
        if env.get(k, "").strip() in ("true", ":"):
            env.pop(k)
    return env


class Pty:
    """A shell in a pseudo-terminal. on_output(text) from a thread as it
    prints; on_exit(code) once it ended. write() what is typed, resize()
    when the view changes size."""

    def __init__(self, cwd: str | Path, on_output: Callable[[str], None],
                 on_exit: Callable[[int], None], rows: int = 24, cols: int = 80,
                 argv: list[str] | None = None, folder: str | Path | None = None):
        """cwd: where the shell starts; folder: the project whose venv it
        uses (the open folder: a shell opened in a sub-folder keeps it)."""
        self.on_output, self.on_exit = on_output, on_exit
        self.argv = argv or shell_argv()
        env = pty_env(folder or cwd)
        try:
            if sys.platform == "win32":
                from winpty import PtyProcess
                self.proc = PtyProcess.spawn(self.argv, cwd=str(cwd), env=env,
                                             dimensions=(rows, cols))
            else:
                from ptyprocess import PtyProcess
                self.proc = PtyProcess.spawn(self.argv, cwd=str(cwd), env=env,
                                             dimensions=(rows, cols))
        except Exception as e:                          # noqa: BLE001 — said, never fatal
            raise EditorError(f"impossible de lancer « {self.argv[0]} » : {e}")
        threading.Thread(target=self._pump, daemon=True, name="editor-pty").start()

    def _pump(self) -> None:
        dec = codecs.getincrementaldecoder("utf-8")("replace")
        while True:
            try:
                chunk = self.proc.read(65536)
            except (EOFError, OSError):
                break
            text = chunk if isinstance(chunk, str) else dec.decode(chunk)
            if text:
                try:
                    self.on_output(text)
                except Exception:
                    pass
        code = -1
        try:
            self.proc.wait() if sys.platform != "win32" else None
            code = self.proc.exitstatus if self.proc.exitstatus is not None else -1
        except Exception:
            pass
        try:
            self.on_exit(code)
        except Exception:
            pass

    @property
    def alive(self) -> bool:
        try:
            return self.proc.isalive()
        except Exception:
            return False

    def busy(self) -> bool:
        """Is a program running in the shell (rather than the shell waiting
        at its prompt)? The terminal's foreground process group tells, on
        Linux and macOS; on Windows it is not known (False)."""
        if sys.platform == "win32" or not self.alive:
            return False
        try:
            return os.tcgetpgrp(self.proc.fd) != self.proc.pid
        except OSError:
            return False

    def write(self, text: str) -> None:
        try:
            self.proc.write(text if sys.platform == "win32" else text.encode("utf-8"))
        except (OSError, EOFError, ValueError):
            pass

    def resize(self, rows: int, cols: int) -> None:
        try:
            self.proc.setwinsize(max(2, rows), max(10, cols))
        except Exception:
            pass

    def close(self) -> None:
        """The shell and what runs in it, ended (the tab closed, the app quits)."""
        try:
            if sys.platform == "win32":
                self.proc.terminate(True)
            else:
                self.proc.terminate(force=True)
        except Exception:
            pass


# ── The voice tool ───────────────────────────────────────────────────────────

def editor_tool(parameters: dict, player=None) -> str:
    p = parameters or {}
    action = str(p.get("action") or "open").strip().lower()
    path = os.path.expanduser(str(p.get("path") or "").strip())
    request = str(p.get("request") or "").strip()
    if player is None or not hasattr(player, "open_editor"):
        return "The editor page is not available (no window). Tell the user in one sentence."
    if path and os.path.isabs(path) and not os.path.exists(path):
        return (f"Nothing at {path}. Ask the user which file or folder they mean, in one "
                f"short sentence.")
    if action == "open":
        player.open_editor(path, "", "")
        return ("The ÉDITEUR page is open" + (f" on {path}" if path else "")
                + ". Say so in a few words.")
    if action in ("ask", "edit", "task"):
        if not request:
            return "The request is empty: ask the user what Claude should do."
        ok, why = claude_ready()
        if not ok:
            return f"{why} Tell the user in one short sentence, in their language."
        player.open_editor(path, request, action)
        what = {"ask": "Claude answers in the editor's panel.",
                "edit": "Claude prepares the change; the user applies it from the diff.",
                "task": "Claude Code works on the project folder in the background."}[action]
        return (f"Handed to Claude in the ÉDITEUR page. {what} Say so in one short sentence; "
                f"do not answer the request or write code yourself.")
    return f"Unknown action {action!r}: open | ask | edit | task."


TOOL = {
    "name": "editor",
    "description": (
        "The ÉDITEUR page: a code editor where Claude does the coding. open shows it (on a "
        "file or folder when given); ask, edit and task hand the user's request to Claude "
        "there — ask: a question about the open file; edit: a change to it, shown as a "
        "diff; task: work across the open folder. Never write the code yourself."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "open | ask | edit | task"},
            "path": {"type": "STRING", "description": "File or folder to open, if named"},
            "request": {"type": "STRING",
                        "description": "ask/edit/task: the user's request, word for word"},
        },
        "required": ["action"],
    },
    "handler": editor_tool,
}
