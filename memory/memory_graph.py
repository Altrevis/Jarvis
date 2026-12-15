"""The memory graph: everything Jarvis remembers as blocks, and the links the
user draws between them by hand.

Two kinds of block:

  * a FACT — each fact Jarvis saved (save_memory; long_term.json: a field,
    a key, a value). It is read from long_term.json every time, never
    copied, and a fact saved in the middle of a conversation is on the graph
    a second later.
  * a CONVERSATION — each conversation main.py saved: a title, a summary,
    and its turns. long_term.json keeps at most three summaries, and the
    start-up briefing consumes them (pop_last_session); this file is their
    archive, kept until the user deletes one. A conversation reopened from
    the graph and carried on keeps its block (update_conversation).

    memory/memory_graph.json
    {
      "blocks": [{"id", "date", "time", "title", "summary", "language", "x", "y"}],
      "places": {"fact:<field>/<key>": [x, y]},
      "links":  [{"a": id, "b": id, "date"}]
    }

    memory/conversations/<id>.json — the turns of one conversation, apart
    so the graph file stays small (it is rewritten on every drag):
    [{"who": "you" | "ai", "at": "HH:MM", "text"}]

"blocks" are the conversations; a fact's id is "fact:<field>/<key>" and its
place in the page is kept under "places". A link has no direction: "a" is
only the block the user started dragging from, kept so the message reads in
the order it was drawn. A block can be linked to any number of others, of
either kind, and the same pair is never linked twice. A link to a fact that
is no longer in the MEMORY panel is hidden, not erased: a long_term.json that
fails to read once must not cost the user their links.

Read by the page (ui.py, MemoryGraphPage) and by recall_memory (search(),
linked_to()), written by both threads — every change is one read-modify-write
under _lock, and the file is replaced atomically so a crash never leaves half
of it."""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime
from threading import Lock

from memory import memory_manager as _mm

GRAPH_PATH  = _mm.BASE_DIR / "memory" / "memory_graph.json"
BACKUP_PATH = GRAPH_PATH.with_name("memory_graph.backup.json")
TITLE_MAX   = 60
LOG_MAX     = 400                # turns kept with a conversation, the latest
FACT        = "fact:"            # the start of a fact's id
_lock       = Lock()


# ── File ─────────────────────────────────────────────────────────────────────

def _empty() -> dict:
    return {"blocks": [], "places": {}, "links": []}


def _imported_sessions() -> dict:
    """The first time: the session summaries long_term.json still holds, so
    the conversations saved before this file existed are not lost."""
    graph = _empty()
    try:
        old = json.loads(_mm.MEMORY_PATH.read_text(encoding="utf-8"))
        sessions = old.get("sessions", []) if isinstance(old, dict) else []
    except Exception:
        sessions = []
    for s in sessions if isinstance(sessions, list) else []:
        if isinstance(s, dict) and str(s.get("summary", "")).strip():
            graph["blocks"].append(_new_block(s["summary"], "", s.get("language", ""),
                                              s.get("date", "")))
    return graph


def _read() -> dict:
    """The file as stored. With no file yet, the imported sessions — written
    at once, so their ids stay the same from one read to the next. Call with
    _lock held."""
    if not GRAPH_PATH.exists():
        graph = _imported_sessions()
        if graph["blocks"]:
            _write(graph)
        return graph
    try:
        data = json.loads(GRAPH_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[MemoryGraph] ⚠️ Load error: {e}")
        return _empty()
    if not isinstance(data, dict):
        return _empty()
    blocks = [b for b in data.get("blocks", []) if isinstance(b, dict) and b.get("id")]
    ids = {b["id"] for b in blocks}

    def known(i) -> bool:
        return isinstance(i, str) and (i in ids or i.startswith(FACT))

    places = data.get("places")
    places = {k: v for k, v in places.items()
              if isinstance(v, list) and len(v) == 2} if isinstance(places, dict) else {}
    links = [l for l in data.get("links", [])
             if isinstance(l, dict) and known(l.get("a")) and known(l.get("b"))]
    return {"blocks": blocks, "places": places, "links": links}


def _write(graph: dict) -> None:
    """Call with _lock held."""
    GRAPH_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = GRAPH_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(graph, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, GRAPH_PATH)


def _mtime(path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def stamp() -> tuple[float, float]:
    """When the graph or the facts' file last changed: the page reads
    everything again when this moves, so a fact or a conversation saved while
    it is open shows up by itself."""
    return _mtime(GRAPH_PATH), _mtime(_mm.MEMORY_PATH)


# ── Facts, read from long_term.json ──────────────────────────────────────────

def fact_id(category: str, key: str) -> str:
    return f"{FACT}{category}/{key}"


def _split_fact(block_id: str) -> tuple[str, str]:
    category, _, key = block_id[len(FACT):].partition("/")
    return category, key


def _fact_title(key: str) -> str:
    text = key.replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def _facts(places: dict) -> list[dict]:
    """Every fact Jarvis saved, as a block."""
    out = []
    for row in _mm.all_entries_for_ui():
        bid = fact_id(row["category"], row["key"])
        block = {"id": bid, "kind": "fact", "category": row["category"], "key": row["key"],
                 "field": _mm.field_label(row["category"]), "date": row.get("updated", ""),
                 "time": "", "title": _fact_title(row["key"]), "summary": row["value"]}
        if bid in places:
            block["x"], block["y"] = places[bid]
        out.append(block)
    return out


def load() -> dict:
    """Every block — the facts, then the conversations — and the links
    between blocks that are both there: {"blocks": [...], "links": [...]}."""
    with _lock:
        graph = _read()
    facts = _facts(graph["places"])
    blocks = [*facts, *graph["blocks"]]
    ids = {b["id"] for b in blocks}
    links = [l for l in graph["links"] if l["a"] in ids and l["b"] in ids]
    return {"blocks": blocks, "links": links}


# ── Conversations ────────────────────────────────────────────────────────────

def _title_from(summary: str) -> str:
    """A title when the model gave none: the summary's first words."""
    words = re.sub(r"^(the user|l'utilisateur|l’utilisateur)\s+", "",
                   summary.strip(), flags=re.I).split()
    title = " ".join(words[:6])[:TITLE_MAX - 1].rstrip(" .,;:")
    return title[:1].upper() + title[1:] + ("…" if len(words) > 6 else "")


def _new_block(summary: str, title: str = "", language: str = "", date: str = "") -> dict:
    now = datetime.now()
    summary = " ".join(str(summary).split())
    return {
        "id":       f"c{now:%Y%m%d}-{uuid.uuid4().hex[:6]}",
        "date":     date or now.strftime("%Y-%m-%d"),
        "time":     "" if date else now.strftime("%H:%M"),
        "title":    (" ".join(str(title).split()) or _title_from(summary))[:TITLE_MAX],
        "summary":  summary,
        "language": language,
    }


def _log_path(block_id: str):
    """Where the turns of one conversation are kept. Read from GRAPH_PATH
    each time, so a test that moves the graph moves these too."""
    return GRAPH_PATH.with_name("conversations") / f"{block_id}.json"


def _clean_log(log) -> list[dict]:
    out = []
    for e in log or []:
        if isinstance(e, dict) and e.get("who") in ("you", "ai") and str(e.get("text", "")).strip():
            out.append({"who": e["who"], "at": str(e.get("at", ""))[:5], "text": str(e["text"])})
    return out[-LOG_MAX:]


def _write_log(block_id: str, log) -> None:
    path = _log_path(block_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(_clean_log(log), indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def read_log(block_id: str) -> list[dict]:
    """The turns of a conversation; [] for one saved before they were kept."""
    try:
        return _clean_log(json.loads(_log_path(block_id).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return []


def conversation(block_id: str) -> dict | None:
    """One conversation's block with its turns under "log", or None when
    there is no such conversation (deleted, or a fact's id)."""
    with _lock:
        block = next((dict(b) for b in _read()["blocks"] if b["id"] == block_id), None)
    if block is not None:
        block["log"] = read_log(block_id)
    return block


def add_conversation(summary: str, title: str = "", language: str = "",
                     log: list[dict] | None = None) -> dict | None:
    """A conversation that was just saved becomes a new block, its turns
    kept beside it. Any thread."""
    if not str(summary or "").strip():
        return None
    block = _new_block(summary, title, language)
    if log:
        _write_log(block["id"], log)
    with _lock:
        graph = _read()
        graph["blocks"].append(block)
        _write(graph)
    print(f"[MemoryGraph] ➕ {block['title']}")
    return block


def update_conversation(block_id: str, summary: str, log: list[dict] | None = None,
                        language: str = "") -> dict | None:
    """A conversation reopened from the graph and carried on: the same
    block, with the summary and the turns of now and today's date. Its
    title (the user may have changed it), its place and its links stay.
    None when the block is gone — deleted while it was going on."""
    summary = " ".join(str(summary or "").split())
    now = datetime.now()
    with _lock:
        graph = _read()
        block = next((b for b in graph["blocks"] if b["id"] == block_id), None)
        if block is None:
            return None
        if summary:
            block["summary"] = summary
        if language:
            block["language"] = language
        block["date"], block["time"] = now.strftime("%Y-%m-%d"), now.strftime("%H:%M")
        _write(graph)
        block = dict(block)
    if log is not None:
        _write_log(block_id, log)
    print(f"[MemoryGraph] ✏️ {block['title']}")
    return block


# ── Any block ────────────────────────────────────────────────────────────────

def _rename_id(graph: dict, old: str, new: str) -> None:
    """A fact got a new key: its links and its place follow it."""
    for l in graph["links"]:
        for end in ("a", "b"):
            if l[end] == old:
                l[end] = new
    if old in graph["places"]:
        graph["places"][new] = graph["places"].pop(old)


def rename(block_id: str, title: str) -> tuple[str, str]:
    """A new title. For a fact, its key in the MEMORY panel changes too, and
    so does its id. Returns (the block's id now, the title kept); raises
    ValueError."""
    title = " ".join(str(title or "").split())[:TITLE_MAX]
    if not title:
        raise ValueError("Donne un titre à ce souvenir.")
    if block_id.startswith(FACT):
        category, key = _split_fact(block_id)
        new_key = _mm.field_key(title)
        if new_key == key:
            return block_id, _fact_title(key)
        memory = _mm.load_memory()
        items = memory.get(category)
        if not isinstance(items, dict) or key not in items:
            raise ValueError("Ce fait n'est plus dans la mémoire.")
        if new_key in items:
            raise ValueError(f"Il y a déjà un fait « {_fact_title(new_key)} » "
                             f"dans {_mm.field_label(category)}.")
        new_key = _mm.set_fact(category, title, _mm._entry_value(items[key]),
                               old=(category, key))
        new_id = fact_id(category, new_key)
        with _lock:
            graph = _read()
            _rename_id(graph, block_id, new_id)
            _write(graph)
        return new_id, _fact_title(new_key)
    with _lock:
        graph = _read()
        block = next((b for b in graph["blocks"] if b["id"] == block_id), None)
        if block is None:
            raise ValueError("Ce souvenir n'existe plus.")
        block["title"] = title
        _write(graph)
    return block_id, title


def place(positions: dict[str, tuple[float, float]]) -> None:
    """Where blocks sit in the page, {id: (x, y)}: after a drag, or the
    first time a block is laid out."""
    if not positions:
        return
    with _lock:
        graph = _read()
        for b in graph["blocks"]:
            if b["id"] in positions:
                b["x"], b["y"] = (round(float(v), 1) for v in positions[b["id"]])
        for bid, xy in positions.items():
            if bid.startswith(FACT):
                graph["places"][bid] = [round(float(v), 1) for v in xy]
        _write(graph)


def delete(block_id: str) -> int:
    """Forget one block, and its links. A fact goes from long_term.json; a
    conversation's turns go with it. Returns how many links went with it.
    The graph file before is kept as memory_graph.backup.json."""
    if block_id.startswith(FACT):
        category, key = _split_fact(block_id)
        _mm.forget(key, category)
    with _lock:
        graph = _read()
        if not block_id.startswith(FACT) and not any(b["id"] == block_id
                                                     for b in graph["blocks"]):
            return 0
        if GRAPH_PATH.exists():
            BACKUP_PATH.write_bytes(GRAPH_PATH.read_bytes())
        before = len(graph["links"])
        graph["blocks"] = [b for b in graph["blocks"] if b["id"] != block_id]
        graph["places"].pop(block_id, None)
        graph["links"] = [l for l in graph["links"] if block_id not in (l["a"], l["b"])]
        _write(graph)
    if not block_id.startswith(FACT):
        _log_path(block_id).unlink(missing_ok=True)
    return before - len(graph["links"])


def reset() -> int:
    """RESET ALL in the MEMORY panel: every conversation and every link goes
    too. Returns how many conversations there were; the file before is kept
    as memory_graph.backup.json."""
    with _lock:
        if not GRAPH_PATH.exists():
            return 0
        count = len(_read()["blocks"])
        BACKUP_PATH.write_bytes(GRAPH_PATH.read_bytes())
        _write(_empty())
    return count


# ── Links ────────────────────────────────────────────────────────────────────

def _pair(link: dict) -> frozenset:
    return frozenset((link["a"], link["b"]))


def link(a: str, b: str) -> bool:
    """Link two blocks. False when they already are (either way round) or
    when one is missing; raises ValueError for a block linked to itself."""
    if a == b:
        raise ValueError("Un souvenir ne peut pas être relié à lui-même.")
    facts = {fact_id(r["category"], r["key"]) for r in _mm.all_entries_for_ui()}
    with _lock:
        graph = _read()
        ids = {x["id"] for x in graph["blocks"]} | facts
        if a not in ids or b not in ids:
            return False
        if any(_pair(l) == {a, b} for l in graph["links"]):
            return False
        graph["links"].append({"a": a, "b": b, "date": datetime.now().strftime("%Y-%m-%d")})
        _write(graph)
    return True


def unlink(a: str, b: str) -> bool:
    with _lock:
        graph = _read()
        kept = [l for l in graph["links"] if _pair(l) != {a, b}]
        if len(kept) == len(graph["links"]):
            return False
        graph["links"] = kept
        _write(graph)
    return True


def neighbours(graph: dict, block_id: str) -> list[str]:
    """The ids linked to `block_id`, in the order the links were drawn."""
    out = []
    for l in graph["links"]:
        if block_id in (l["a"], l["b"]):
            other = l["b"] if l["a"] == block_id else l["a"]
            if other not in out:
                out.append(other)
    return out


# ── Recall ───────────────────────────────────────────────────────────────────

def _linked_line(block: dict) -> str:
    what = "fact" if block.get("kind") == "fact" else f"conversation {block.get('date', '')}"
    return (f"  ↳ linked by the user to {what} « {block.get('title', '')} »: "
            f"{block.get('summary', '')[:200]}")


def linked_to(category: str, key: str, graph: dict | None = None, limit: int = 3) -> list[str]:
    """Lines for what the user linked to one fact, for recall_memory."""
    graph = load() if graph is None else graph
    blocks = {b["id"]: b for b in graph["blocks"]}
    return [_linked_line(blocks[o]) for o in neighbours(graph, fact_id(category, key))[:limit]
            if o in blocks]


def search(words: list[str], limit: int = 4, graph: dict | None = None) -> list[str]:
    """Conversations matching `words` (all of them, newest first, when there
    are none), each followed by the blocks the user linked to it — those
    links are the point of the graph: asking about one conversation brings
    back what the user said belongs with it. Lines for recall_memory; local
    and instant. Facts are searched by memory_manager itself."""
    graph = load() if graph is None else graph
    blocks = {b["id"]: b for b in graph["blocks"]}
    scored = []
    for b in graph["blocks"]:
        if b.get("kind") == "fact":
            continue
        hay = f"{b.get('title', '')} {b.get('summary', '')}".lower()
        score = sum(3 if w in b.get("title", "").lower() else 1
                    for w in words if w in hay) if words else 1
        if score:
            scored.append((score, b.get("date", ""), b["id"]))
    scored.sort(key=lambda s: s[1], reverse=True)       # newest first…
    scored.sort(key=lambda s: -s[0])                    # …within the same score
    lines, shown, found = [], set(), 0
    for _s, _d, bid in scored:
        if found >= max(1, limit):
            break
        if bid in shown:                     # already listed, linked to an earlier one
            continue
        found += 1
        b = blocks[bid]
        shown.add(bid)
        lines.append(f"conversation {b.get('date', '')} « {b.get('title', '')} »: "
                     f"{b.get('summary', '')}")
        for other in neighbours(graph, bid)[:3]:
            o = blocks.get(other)
            if o and other not in shown:
                shown.add(other)
                lines.append(_linked_line(o))
    return lines
