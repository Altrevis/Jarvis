"""
lsp — the diagnostics of the ÉDITEUR (idea #34): what is wrong in a file,
underlined in the code and listed in PROBLÈMES.

A LANGUAGE SERVER, when the user has one, speaks the Language Server Protocol
(JSON-RPC over its standard input and output):
    Python                  pyright-langserver (MIT), basedpyright, or pylsp
    JavaScript, TypeScript  TypeScript 7's own `tsc --lsp` (Apache-2.0), or
                            typescript-language-server (MIT) with TypeScript 6
                            or older (TypeScript 7 has no tsserver.js for it)
It is looked for in the project (its venv, node_modules/.bin), then in the
user's own tools (PATH without this app's venv, ~/.local/bin, the npm global
folders) — never in Jarvis's .venv. A server starts when the first file of
its language opens, and stops when the folder closes (Manager.set_root).
Diagnostics come both ways a server may give them: pushed
(textDocument/publishDiagnostics, pyright) or asked for after each change
(textDocument/diagnostic, LSP 3.17, tsc --lsp). A server that fails to start
or ends is noted (Manager.note) and its files fall back to the check below.

WITHOUT ONE, Python still gets a check of its own (quick_check): ruff when it
is installed; otherwise the syntax (compile) and the names used but never
defined (symtable) — `pritn("x")` is underlined. install_hint() says what to
install for the full analysis, and where: in the user's tools or the
project, never in Jarvis.

No Qt here: ui_editor.py calls Manager from the interface's thread; the
diagnostics come back through on_diagnostics(path, list[Diag]) from a thread.
"""
from __future__ import annotations

import ast
import builtins
import glob
import itertools
import json
import os
import shutil
import subprocess
import symtable
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from actions import editor

# (name shown, executable, arguments) in the order they are preferred.
SERVERS = {
    "python": (("pyright", "pyright-langserver", ["--stdio"]),
               ("basedpyright", "basedpyright-langserver", ["--stdio"]),
               ("pylsp", "pylsp", [])),
    "javascript": (("typescript", "tsc", ["--lsp", "--stdio"]),
                   ("typescript-language-server", "typescript-language-server", ["--stdio"])),
    "typescript": (("typescript", "tsc", ["--lsp", "--stdio"]),
                   ("typescript-language-server", "typescript-language-server", ["--stdio"])),
}
_LANGUAGE_ID = {".jsx": "javascriptreact", ".tsx": "typescriptreact"}
_SEVERITY = {1: "error", 2: "warning", 3: "info", 4: "info"}
_JARVIS_VENV = (Path(__file__).resolve().parent.parent / ".venv").resolve()


@dataclass(frozen=True)
class Diag:
    """One problem: where (0-based line and column, end excluded), how bad
    (error, warning, info), what, and who said it."""
    line: int
    col: int
    end_line: int
    end_col: int
    severity: str
    message: str
    source: str = ""


def _uri(path: str | Path) -> str:
    return Path(path).resolve().as_uri()


def _path(uri: str) -> str:
    p = urlparse(uri)
    return url2pathname(unquote(p.path)) if sys.platform == "win32" else unquote(p.path)


# ── Finding a server ─────────────────────────────────────────────────────────

def _search_dirs(folder: str) -> list[str]:
    """Where a server may be: the project, then the user's tools."""
    dirs: list[str] = []
    vb = editor.venv_bin(folder) if folder else None
    if vb is not None and vb.parent.resolve() != _JARVIS_VENV:
        dirs.append(str(vb))
    if folder:
        dirs.append(str(Path(folder) / "node_modules" / ".bin"))
    dirs += editor.project_path(folder or ".")["PATH"].split(os.pathsep)
    home = Path.home()
    dirs += [str(home / ".local" / "bin"), str(home / ".npm-global" / "bin")]
    dirs += sorted(glob.glob(str(home / ".nvm" / "versions" / "node" / "*" / "bin")), reverse=True)
    if sys.platform == "win32":
        dirs.append(str(Path(os.environ.get("APPDATA", "")) / "npm"))
    out = []
    for d in dirs:
        if d and d not in out and Path(d).resolve() != _JARVIS_VENV / "bin":
            out.append(d)
    return out


def find_server(lang: str, folder: str) -> tuple[str, list[str]] | None:
    """(name, argv) of the server for `lang`, or None when none is installed."""
    where = os.pathsep.join(_search_dirs(folder))
    for name, exe, args in SERVERS.get(lang, ()):
        found = shutil.which(exe, path=where)
        if found and exe == "tsc" and _typescript_major(found) < 7:
            continue                                  # an older tsc has no --lsp
        if found:
            return name, [found, *args]
    return None


def _typescript_major(tsc: str) -> int:
    """The major version of the TypeScript a `tsc` belongs to (0 if unknown)."""
    p = Path(tsc)
    for pkg in (p.resolve().parent.parent,                           # a link to …/typescript/bin/tsc
                p.parent / "node_modules" / "typescript",            # npm's Windows shims
                p.parent.parent / "typescript"):                     # node_modules/.bin/tsc.cmd
        major = _package_major(pkg)
        if major >= 0:
            return major
    return 0


def _package_major(folder: Path) -> int:
    """The major version of the `typescript` package in this folder, -1 if it is not one."""
    try:
        data = json.loads((folder / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return -1
    if data.get("name") != "typescript":
        return -1
    try:
        return int(str(data.get("version", "0")).split(".")[0])
    except ValueError:
        return 0


def _node_bin_dir() -> str:
    node = shutil.which("node", path=os.pathsep.join(_search_dirs("")))
    return str(Path(node).parent) if node else ""


def install_hint(lang: str, folder: str) -> tuple[str, str]:
    """(what to install, the command to type in the terminal — '' when the
    user has to do something first). Into the user's tools (npm -g) or the
    project's own venv; never into Jarvis."""
    npm = shutil.which("npm", path=os.pathsep.join(_search_dirs(folder)))
    if lang in ("javascript", "typescript"):
        if not npm:
            return "typescript", ""
        own = _package_major(Path(folder) / "node_modules" / "typescript") if folder else -1
        if 0 <= own < 7:          # the project's TypeScript 6 or older: the server uses it
            return "typescript-language-server", "npm install -g typescript-language-server"
        return "typescript", "npm install -g typescript@latest"   # TypeScript 7 brings its server
    if lang == "python":
        if npm:
            return "pyright", "npm install -g pyright"
        vb = editor.venv_bin(folder) if folder else None
        if vb is not None and vb.parent.resolve() != _JARVIS_VENV:
            py = vb / ("python.exe" if sys.platform == "win32" else "python")
            return "pylsp", f'"{py}" -m pip install python-lsp-server'
        return "pyright", ""
    return "", ""


# ── Talking to a server ──────────────────────────────────────────────────────

class _Client:
    """One language server, for one folder. Requests go out as JSON-RPC
    messages with a Content-Length header; its answers and notifications
    are read on a thread."""

    def __init__(self, name: str, argv: list[str], root: str,
                 on_diag: Callable[[str, list[Diag]], None], on_gone: Callable[[str, str], None]):
        self.name, self.root = name, root
        self.on_diag, self.on_gone = on_diag, on_gone
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._answers: dict[int, Callable[[dict], None]] = {}
        self._queue: list[dict] = []           # what waits for the end of initialize
        self._wanted: set[str] = set()         # files to ask about once it is ready
        self.ready = False
        self.pull = False                      # it answers textDocument/diagnostic (asked for)
        self.stopping = False
        self.versions: dict[str, int] = {}
        kw: dict = {}
        if sys.platform == "win32":
            kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        else:
            kw["start_new_session"] = True
        env = editor.run_env(root)
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, cwd=root, env=env, **kw)
        threading.Thread(target=self._read, daemon=True, name=f"lsp-{name}").start()
        self._request("initialize", {
            "processId": os.getpid(),
            "rootUri": _uri(root), "rootPath": root,
            "workspaceFolders": [{"uri": _uri(root), "name": Path(root).name}],
            "clientInfo": {"name": "Jarvis"},
            "capabilities": {
                "textDocument": {"synchronization": {"didSave": True},
                                 "publishDiagnostics": {"relatedInformation": False}},
                "workspace": {"configuration": True, "workspaceFolders": True},
            },
        }, self._initialized)

    # The wire.
    def _send(self, msg: dict) -> None:
        body = json.dumps(msg, ensure_ascii=False).encode("utf-8")
        with self._lock:
            try:
                self.proc.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
                self.proc.stdin.flush()
            except (OSError, ValueError):
                pass

    def _request(self, method: str, params: dict | None, then=None) -> None:
        """then(message) gets the whole answer: its 'result', or its 'error'."""
        ident = next(self._ids)
        if then:
            self._answers[ident] = then
        msg = {"jsonrpc": "2.0", "id": ident, "method": method}
        if params is not None:                 # `shutdown` takes none, not even {}
            msg["params"] = params
        self._send(msg)

    def notify(self, method: str, params: dict) -> None:
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if self.ready:
            self._send(msg)
        else:
            self._queue.append(msg)

    def _initialized(self, answer: dict) -> None:
        if "error" in answer:                  # e.g. no TypeScript for typescript-language-server
            why = str((answer["error"] or {}).get("message") or "erreur au démarrage")
            self.stop()
            self.on_gone(self.name, why)
            return
        caps = (answer.get("result") or {}).get("capabilities") or {}
        self.pull = bool(caps.get("diagnosticProvider"))
        self._send({"jsonrpc": "2.0", "method": "initialized", "params": {}})
        self.ready = True
        for msg in self._queue:
            self._send(msg)
        self._queue.clear()
        for path in list(self._wanted):
            self.ask(path)
        self._wanted.clear()

    def ask(self, path: str) -> None:
        """For a server that does not push its diagnostics: ask for this
        file's, after it opened or changed. The answer is dropped when the
        file changed again meanwhile (a newer question is on its way)."""
        if not self.ready:
            self._wanted.add(path)
            return
        if not self.pull:
            return
        version = self.versions.get(path)

        def then(answer: dict) -> None:
            report = answer.get("result") or {}
            if self.versions.get(path) == version and report.get("kind", "full") == "full":
                self.on_diag(path, self._diags(report.get("items") or []))

        self._request("textDocument/diagnostic", {"textDocument": {"uri": _uri(path)}}, then)

    def _diags(self, items: list) -> list[Diag]:
        out = []
        for d in items:
            r = d.get("range") or {}
            a, b = r.get("start") or {}, r.get("end") or {}
            out.append(Diag(a.get("line", 0), a.get("character", 0), b.get("line", 0),
                            b.get("character", 0), _SEVERITY.get(d.get("severity", 1), "info"),
                            str(d.get("message", "")).strip(), str(d.get("source") or self.name)))
        return out

    def _read(self) -> None:
        out = self.proc.stdout
        while True:
            length = 0
            while True:                                  # the header, to a blank line
                line = out.readline()
                if not line:
                    if not self.stopping:            # ended by itself: a crash
                        code = self.proc.poll()
                        self.on_gone(self.name, "s'est arrêté" + (f" (code {code})"
                                                                   if code else ""))
                    return
                line = line.strip()
                if not line:
                    break
                if line.lower().startswith(b"content-length:"):
                    length = int(line.split(b":")[1])
            try:
                msg = json.loads(out.read(length))
            except ValueError:
                continue
            try:
                self._handle(msg)
            except Exception:                            # noqa: BLE001 — one bad message
                pass

    def _handle(self, msg: dict) -> None:
        method = msg.get("method")
        if method and "id" in msg:                       # the server asks something
            self._send({"jsonrpc": "2.0", "id": msg["id"], "result": self._reply(method, msg)})
        elif "id" in msg:                                # an answer to us
            then = self._answers.pop(msg["id"], None)
            if then:
                then(msg)
        elif method == "textDocument/publishDiagnostics":
            p = msg.get("params") or {}
            self.on_diag(_path(p.get("uri", "")), self._diags(p.get("diagnostics") or []))

    def _reply(self, method: str, msg: dict):
        """What the server asks: its settings (only open files are analysed,
        with the project's Python), the folder; anything else gets null."""
        if method == "workspace/configuration":
            vb = editor.venv_bin(self.root)
            items = (msg.get("params") or {}).get("items") or []
            out = []
            for item in items:
                section = item.get("section") or ""
                if section == "python" and vb is not None:
                    out.append({"pythonPath": str(vb / ("python.exe" if sys.platform == "win32"
                                                         else "python"))})
                elif section.endswith("analysis"):
                    out.append({"diagnosticMode": "openFilesOnly"})
                else:
                    out.append({})
            return out
        if method == "workspace/workspaceFolders":
            return [{"uri": _uri(self.root), "name": Path(self.root).name}]
        return None

    def stop(self) -> None:
        self.stopping = True
        try:
            self._request("shutdown", None)
            self._send({"jsonrpc": "2.0", "method": "exit"})
            self.proc.wait(timeout=2)
        except Exception:
            pass
        if self.proc.poll() is None:
            self.proc.kill()


# ── What the editor uses ─────────────────────────────────────────────────────

class Manager:
    """The servers of the open folder, and the files they watch. open(),
    change() and close() follow the editor's tabs; set_root() a new folder
    (the servers of the old one stop)."""

    def __init__(self, on_diagnostics: Callable[[str, list[Diag]], None]):
        self.on_diagnostics = on_diagnostics
        self.root = ""
        self._clients: dict[str, _Client] = {}         # server name → client
        self._docs: dict[str, tuple[str, str]] = {}     # path → (language, server name or 'quick')
        self._text: dict[str, str] = {}                 # path → its last text (for a fallback)
        self._gen: dict[str, int] = {}                  # path → the last quick check asked
        self.failures: dict[str, str] = {}              # server name → why it is not used
        self._lock = threading.Lock()

    def set_root(self, folder: str) -> None:
        """A new folder: its servers stop; one that failed is tried again."""
        self.close_all()
        self.failures.clear()
        self.root = folder

    def checker(self, path: str) -> str:
        """Who checks this file: a server's name, 'quick' (Python without a
        server), or '' (nothing)."""
        return self._docs.get(path, ("", ""))[1]

    def note(self, path: str, lang: str) -> str:
        """Why the server meant for this file is not the one checking it
        ('' when it is, or when none is installed)."""
        if self.checker(path) not in ("quick", ""):
            return ""
        found = find_server(lang, self.root or str(Path(path).parent))
        if found and found[0] in self.failures:
            return f"{found[0]} n'a pas démarré : {self.failures[found[0]]}"
        return ""

    def open(self, path: str, lang: str, text: str) -> str:
        """Start watching a file; returns who checks it (see checker)."""
        if lang not in SERVERS or not path:
            return ""
        self._text[path] = text
        found = find_server(lang, self.root or str(Path(path).parent))
        client = None
        if found and found[0] not in self.failures:
            name, argv = found
            with self._lock:
                client = self._clients.get(name)
                if client is None or client.proc.poll() is not None:
                    try:
                        client = _Client(name, argv, self.root or str(Path(path).parent),
                                         self.on_diagnostics, self._gone)
                    except OSError as e:
                        self.failures[name] = str(e)
                        client = None
                    if client is not None:
                        self._clients[name] = client
            if client is not None:
                self._docs[path] = (lang, name)
                client.versions[path] = 1
                client.notify("textDocument/didOpen", {"textDocument": {
                    "uri": _uri(path), "version": 1, "text": text,
                    "languageId": _LANGUAGE_ID.get(Path(path).suffix.lower(), lang)}})
                client.ask(path)
                if name in self.failures:                # it died while we were at it
                    return self._fallback(path, lang)
                return name
        return self._fallback(path, lang)

    def _fallback(self, path: str, lang: str) -> str:
        """No server for this file: the quick check for Python, else nothing."""
        if lang == "python":
            self._docs[path] = (lang, "quick")
            self._quick(path, self._text.get(path, ""))
            return "quick"
        self._docs[path] = (lang, "")
        self.on_diagnostics(path, [])
        return ""

    def change(self, path: str, text: str) -> None:
        lang, name = self._docs.get(path, ("", ""))
        self._text[path] = text
        if name == "quick":
            self._quick(path, text)
            return
        client = self._clients.get(name)
        if client is None:
            return
        client.versions[path] = client.versions.get(path, 1) + 1
        client.notify("textDocument/didChange", {
            "textDocument": {"uri": _uri(path), "version": client.versions[path]},
            "contentChanges": [{"text": text}]})
        client.ask(path)

    def close(self, path: str) -> None:
        lang, name = self._docs.pop(path, ("", ""))
        self._text.pop(path, None)
        client = self._clients.get(name)
        if client is not None:
            client.versions.pop(path, None)
            client.notify("textDocument/didClose", {"textDocument": {"uri": _uri(path)}})
        self.on_diagnostics(path, [])

    def close_all(self) -> None:
        with self._lock:
            clients, self._clients = list(self._clients.values()), {}
        self._docs.clear()
        self._text.clear()
        for c in clients:
            c.stopping = True
            threading.Thread(target=c.stop, daemon=True, name="lsp-stop").start()

    def _gone(self, name: str, why: str) -> None:
        """A server failed to start or ended by itself (from its thread): it
        is noted, and its files fall back to the quick check."""
        with self._lock:
            self._clients.pop(name, None)
            self.failures[name] = why
            mine = [(p, lang) for p, (lang, n) in self._docs.items() if n == name]
        for path, lang in mine:
            self._fallback(path, lang)

    def _quick(self, path: str, text: str) -> None:
        gen = self._gen[path] = self._gen.get(path, 0) + 1

        def work():
            diags = quick_check(text, path, self.root)
            if self._gen.get(path) == gen and path in self._docs:
                self.on_diagnostics(path, diags)

        threading.Thread(target=work, daemon=True, name="lsp-quick").start()


# ── Python without a server ──────────────────────────────────────────────────

_MODULE_NAMES = {"__file__", "__name__", "__doc__", "__builtins__", "__spec__", "__loader__",
                 "__package__", "__path__", "__annotations__", "__dict__", "__debug__"}


def quick_check(text: str, path: str = "<fichier>", folder: str = "") -> list[Diag]:
    """ruff's findings when it is installed; else the syntax error, if any,
    and the names used but defined nowhere (a typo, an import forgotten)."""
    ruff = shutil.which("ruff", path=os.pathsep.join(_search_dirs(folder)))
    if ruff:
        found = _ruff(ruff, text, path)
        if found is not None:
            return found
    try:
        compile(text, path, "exec", dont_inherit=True)
        tree = ast.parse(text)
    except SyntaxError as e:
        line = max(0, (e.lineno or 1) - 1)
        col = max(0, (e.offset or 1) - 1)
        end_line = max(line, (getattr(e, "end_lineno", None) or e.lineno or 1) - 1)
        end_col = max(col + 1, (getattr(e, "end_offset", None) or 0) - 1)
        return [Diag(line, col, end_line, end_col, "error", f"Erreur de syntaxe : {e.msg}",
                     "python")]
    except (ValueError, RecursionError):
        return []
    return _undefined(text, tree)


def _undefined(text: str, tree: ast.AST) -> list[Diag]:
    if any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names)
           for n in ast.walk(tree)):
        return []                                    # `from x import *`: anything may exist
    try:
        top = symtable.symtable(text, "<fichier>", "exec")
    except SyntaxError:
        return []
    defined = {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported()}
    wanted: set[str] = {s.get_name() for s in top.get_symbols()
                        if s.is_referenced() and not s.is_assigned() and not s.is_imported()}
    todo = list(top.get_children())
    while todo:
        table = todo.pop()
        todo += table.get_children()
        for s in table.get_symbols():
            if s.is_declared_global() and s.is_assigned():
                defined.add(s.get_name())            # `global x; x = …` in a function
            elif s.is_referenced() and s.is_global() and not s.is_assigned():
                wanted.add(s.get_name())
    unknown = wanted - defined - set(dir(builtins)) - _MODULE_NAMES
    lines = text.splitlines()

    def chars(line: int, offset: int) -> int:
        """ast counts columns in UTF-8 bytes, the editor in characters."""
        src = lines[line] if 0 <= line < len(lines) else ""
        return len(src.encode("utf-8")[:offset].decode("utf-8", "ignore"))

    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in unknown:
            line = node.lineno - 1
            col = chars(line, node.col_offset)
            out.append(Diag(line, col, line, col + len(node.id), "error",
                            f"« {node.id} » n'est défini nulle part (faute de frappe, ou "
                            f"import oublié ?)", "jarvis"))
            if len(out) >= 100:
                break
    return sorted(out, key=lambda d: (d.line, d.col))


def _ruff(ruff: str, text: str, path: str) -> list[Diag] | None:
    try:
        r = subprocess.run([ruff, "check", "--output-format", "json", "--stdin-filename", path,
                            "-"], input=text, capture_output=True, text=True, timeout=10)
        items = json.loads(r.stdout or "[]")
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    out = []
    for it in items:
        a, b = it.get("location") or {}, it.get("end_location") or {}
        code = it.get("code") or ""
        out.append(Diag(a.get("row", 1) - 1, a.get("column", 1) - 1, b.get("row", 1) - 1,
                        b.get("column", 1) - 1, "error" if not code or code[0] in "EF" else "warning",
                        f"{code} {it.get('message', '')}".strip(), "ruff"))
    return out
