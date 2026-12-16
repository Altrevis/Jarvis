"""
core/journal.py — what Jarvis did on this machine, kept on disk (#50).

WHY THIS EXISTS
    core/undo.py remembers the last ten reversible actions, in RAM, until the
    app closes. Nothing else did: what a voice command, an agent or the phone
    made Jarvis do was only ever printed to a console nobody reads. The page
    JOURNAL (ui.py) reads this file to answer "what did it do, when, from
    where, and did it work?".

WHERE
    memory/journal/<YYYY-MM>.jsonl — one JSON object per line, one file per
    month. Personal data: listed in .gitignore, copied by « Mes données →
    Exporter » and deleted by « Tout effacer » (memory/my_data.py).

ONE ENTRY
    {"t": "2026-12-15T14:03:12", "source": "voice", "tool": "file_controller",
     "args": {...}, "result": "Moved ...", "ok": true, "ms": 41, "undo": 7}

    source  voice | typed | phone | agent | ui — who asked for it
    args    cleaned by `clean()`: anything shaped like a password, key or
            token is masked, long texts and message bodies are cut
    result  the first 300 characters, cleaned the same way
    undo    the core/undo.py id this action pushed, or absent

WHAT IT NEVER HOLDS
    Secrets. The cleaning below is deliberately blunt: a field whose NAME looks
    like a secret is masked whatever its value, and a value whose SHAPE looks
    like one (long unbroken base64/hex, "sk-…", "password: …", a URL with
    user:pass@) is masked whatever its field. A journal that sometimes shows
    "••••" where it did not need to is fine; one that kept a password is not.

COST
    One short line appended per action behind a lock: well under a
    millisecond. Nothing is sent anywhere — no tokens.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Callable

if getattr(sys, "frozen", False):
    _BASE = Path(sys.executable).parent
else:
    _BASE = Path(__file__).resolve().parent.parent

# Where the month files live. A module attribute so tests (and memory/my_data)
# can point it elsewhere.
DIR = _BASE / "memory" / "journal"

SOURCES = ("voice", "typed", "phone", "agent", "ui")
RESULT_MAX = 300          # characters of a result kept
TEXT_MAX = 200            # characters of any other string argument
BODY_MAX = 80             # characters of a message body (mail, chat, note)
DEFAULT_DAYS = 90         # retention; config key "journal_days"

_lock = threading.Lock()
_listeners: list[Callable[[dict], None]] = []


# ── Cleaning ─────────────────────────────────────────────────────────────────

MASK = "••••"

# A field named like this is masked whatever it holds. Matched on the key with
# separators removed, so "api_key", "apiKey" and "API-KEY" all hit.
_SECRET_KEY = re.compile(
    r"(pass(word|wd|phrase)?$|pwd|mdp|motdepasse|secret|token|apikey|"
    r"privatekey|accesskey|auth(?!or)|cookie|credential|otp$|^pin$|cvv|iban)",
    re.I)

# Fields that carry the body of a message: kept short, the journal says THAT a
# message was sent, not what it said.
_BODY_KEYS = {"body", "message", "content", "text", "msg", "html", "draft"}

# A secret written inside free text. The value (group 2) is masked.
#  - words that only ever introduce a password, with or without ":" —
#    "password: hunter2", "mot de passe hunter2", "mdp est hunter2";
#  - words that also occur in ordinary sentences ("la clé USB", "a secret
#    plan") only when followed by ":" or "=" — "--token=abc", "API_KEY=abc";
#  - "Bearer abc" after an Authorization header.
_INLINE = (
    re.compile(r"(?i)((?<![a-z])(?:password|passwd|passphrase|pwd|mdp|mot\s+de\s+passe)"
               r"[\"']?\s*(?:[:=]|\bis\b|\best\b)?\s*[\"']?)([^\s\"',;]{3,})"),
    re.compile(r"(?i)((?<![a-z])(?:secret|token|api[\s_-]?key|access[_-]?key|cl[ée]"
               r"(?:\s+d['’]api)?|authorization|cookie)[\"']?\s*[:=]\s*[\"']?)"
               r"(?!bearer\b)([^\s\"',;]{3,})"),
    re.compile(r"(?i)(\bbearer\s+)(\S{3,})"),
)

# Values that are secrets by shape alone.
_SHAPES = (
    re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{12,}"),          # OpenAI / Stripe / Anthropic
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}"),                    # Google API key
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),                # GitHub token
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),              # Slack
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]*"),  # JWT
    re.compile(r"\b[A-Fa-f0-9]{32,}\b"),                        # long hex
    # Long base64 with letters AND digits, not part of a path or a file name:
    # "/home/leo/projects/my_app/src/components" must survive.
    re.compile(r"(?<![/\w.-])(?=[A-Za-z0-9+_-]*\d)(?=[A-Za-z0-9+_-]*[A-Za-z])"
               r"[A-Za-z0-9+_-]{40,}={0,2}(?![/\w.])"),
)
# user:password@host in a URL.
_URL_CRED = re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*://[^/\s:@]+:)([^@\s/]+)(@)")
# mysql -pSECRET (glued: "mkdir -p dir" is left alone) and sshpass -p SECRET.
_DASH_P = (re.compile(r"((?:^|\s)-p)([^\s-]\S{2,})"),
           re.compile(r"(?i)(\bsshpass\s+-p\s+)(\S+)"))


def _scrub(text: str) -> str:
    """Mask every secret-looking part of a free text."""
    text = _URL_CRED.sub(lambda m: m.group(1) + MASK + m.group(3), text)
    for rule in (*_INLINE, *_DASH_P):
        text = rule.sub(lambda m: m.group(1) + MASK, text)
    for shape in _SHAPES:
        text = shape.sub(MASK, text)
    return text


def _cut(text: str, limit: int) -> str:
    text = " ".join(str(text).split()) if limit <= BODY_MAX else str(text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def clean(value, key: str = "", depth: int = 0):
    """`value` ready to be written: secrets masked, long text cut. Any type."""
    folded = re.sub(r"[\s_.-]", "", key)
    if folded and _SECRET_KEY.search(folded) and value not in (None, "", [], {}):
        return MASK
    if depth > 4:                                    # deep structures: a summary
        return "…"
    if isinstance(value, dict):
        return {str(k)[:60]: clean(v, str(k), depth + 1)
                for k, v in list(value.items())[:40]}
    if isinstance(value, (list, tuple)):
        items = [clean(v, key, depth + 1) for v in list(value)[:20]]
        if len(value) > 20:
            items.append(f"… +{len(value) - 20}")
        return items
    if isinstance(value, (bool, int, float)) or value is None:
        return value
    text = _scrub(str(value))
    return _cut(text, BODY_MAX if key.lower() in _BODY_KEYS else TEXT_MAX)


# ── Writing ──────────────────────────────────────────────────────────────────

def days() -> int:
    """How many days an action is kept (config "journal_days", 90 by default)."""
    try:
        from memory.config_manager import load_api_keys
        return max(1, int(load_api_keys().get("journal_days") or DEFAULT_DAYS))
    except Exception:                                       # noqa: BLE001
        return DEFAULT_DAYS


def record(source: str, tool: str, args=None, result="", ok: bool = True,
           ms: float | None = None, undo: int | None = None, **extra) -> dict:
    """Append one action. Never raises: losing a journal line must not break
    the action it describes. Returns the entry as written. Any thread."""
    entry = {
        "t": _dt.datetime.now().isoformat(timespec="seconds"),
        "source": source if source in SOURCES else "ui",
        "tool": str(tool)[:60],
        "args": clean(args or {}),
        "result": _cut(_scrub(str(result or "")), RESULT_MAX),
        "ok": bool(ok),
    }
    if ms is not None:
        entry["ms"] = int(ms)
    if undo is not None:
        entry["undo"] = int(undo)
    for k, v in extra.items():
        entry[k] = clean(v, k)
    try:
        line = json.dumps(entry, ensure_ascii=False)
        with _lock:
            DIR.mkdir(parents=True, exist_ok=True)
            with open(DIR / f"{entry['t'][:7]}.jsonl", "a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception as e:                                  # noqa: BLE001
        print(f"[Journal] ⚠️ Could not write: {e}")
        return entry
    for fn in list(_listeners):
        try:
            fn(entry)
        except Exception:                                   # noqa: BLE001
            pass
    return entry


def subscribe(fn: Callable[[dict], None]) -> None:
    """`fn(entry)` after every write, from the writing thread."""
    if fn not in _listeners:
        _listeners.append(fn)


class Timer:
    """Measures one action:  t = Timer();  ...;  record(..., ms=t.ms())."""
    def __init__(self):
        self._t0 = time.monotonic()

    def ms(self) -> float:
        return (time.monotonic() - self._t0) * 1000


# ── Agents (core/claude.agent) ───────────────────────────────────────────────

def agent_tap(on_event: Callable[[dict], None] | None,
              who: str = "") -> Callable[[dict], None]:
    """Wrap an agent's `on_event` so each tool it runs is journaled once its
    result comes back: Bash, Write, Edit… with source "agent". `who` names
    the job ("Éditeur", "Scrum"…) for the detail panel."""
    started: dict[str, tuple[str, dict, float]] = {}

    def tap(ev: dict) -> None:
        try:
            kind = ev.get("type")
            blocks = (ev.get("message") or {}).get("content") or ()
            if kind == "assistant":
                for b in blocks:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        started[str(b.get("id"))] = (str(b.get("name") or "?"),
                                                     b.get("input") or {},
                                                     time.monotonic())
            elif kind == "user":
                for b in blocks:
                    if not (isinstance(b, dict) and b.get("type") == "tool_result"):
                        continue
                    name, inp, t0 = started.pop(str(b.get("tool_use_id")),
                                                ("?", {}, time.monotonic()))
                    out = b.get("content")
                    if isinstance(out, list):
                        out = " ".join(str(p.get("text", "")) for p in out
                                       if isinstance(p, dict))
                    record("agent", name, inp, out or "", ok=not b.get("is_error"),
                           ms=(time.monotonic() - t0) * 1000,
                           **({"job": who} if who else {}))
        except Exception:                                   # noqa: BLE001
            pass
        if on_event:
            on_event(ev)

    return tap


# ── Reading ──────────────────────────────────────────────────────────────────

def months() -> list[Path]:
    """The month files, oldest first."""
    return sorted(DIR.glob("????-??.jsonl")) if DIR.is_dir() else []


def read(since: _dt.datetime | None = None) -> list[dict]:
    """Every entry still within the retention, oldest first. Slow on a big
    journal (a few ms per thousand lines): call it from a worker thread."""
    cutoff = _dt.datetime.now() - _dt.timedelta(days=days())
    if since is None or since < cutoff:
        since = cutoff
    floor = since.isoformat(timespec="seconds")
    out: list[dict] = []
    with _lock:
        files = [f for f in months() if f.stem >= floor[:7]]
        for f in files:
            try:
                lines = f.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(e, dict) and str(e.get("t", "")) >= floor:
                    out.append(e)
    return out


def _time_of(line: str) -> str:
    try:
        return str(json.loads(line).get("t", ""))
    except (json.JSONDecodeError, AttributeError):
        return ""


def prune() -> int:
    """Drop what is older than the retention (config "journal_days", 90 by
    default): whole months at once, and the old lines of the boundary month.
    Returns the number of entries removed. Called once at startup, off the UI
    thread."""
    cutoff = (_dt.datetime.now() - _dt.timedelta(days=days())).isoformat(timespec="seconds")
    removed = 0
    with _lock:
        for f in months():
            if f.stem > cutoff[:7]:
                break                     # this month and later: all recent enough
            try:
                lines = f.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            keep = [ln for ln in lines if _time_of(ln) >= cutoff] \
                if f.stem == cutoff[:7] else []
            removed += len(lines) - len(keep)
            try:
                if keep:
                    tmp = f.with_suffix(".tmp")
                    tmp.write_text("\n".join(keep) + "\n", encoding="utf-8")
                    os.replace(tmp, f)
                else:
                    f.unlink()
            except OSError as e:
                print(f"[Journal] ⚠️ Could not prune {f.name}: {e}")
    if removed:
        print(f"[Journal] 🧹 {removed} entries older than {days()} days removed")
    return removed


# ── Export ───────────────────────────────────────────────────────────────────

CSV_FIELDS = ("t", "source", "tool", "ok", "ms", "undo", "args", "result")


def write_csv(entries: list[dict], path: Path) -> None:
    import csv
    with open(path, "w", encoding="utf-8-sig", newline="") as f:   # BOM: Excel
        w = csv.writer(f, delimiter=";")
        w.writerow(CSV_FIELDS)
        for e in entries:
            w.writerow([json.dumps(e.get(k), ensure_ascii=False)
                        if isinstance(e.get(k), (dict, list)) else
                        ("" if e.get(k) is None else e.get(k)) for k in CSV_FIELDS])


def write_json(entries: list[dict], path: Path) -> None:
    Path(path).write_text(json.dumps(entries, ensure_ascii=False, indent=1),
                          encoding="utf-8")
