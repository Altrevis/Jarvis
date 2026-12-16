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
      "links":  [{"a": id, "b": id, "date"}],
      "groups": [{"id", "name", "color", "rect": [x, y, w, h], "collapsed",
                  "members": [id, …]}],                    # AMELIORATIONS #21
      "rejected": [[id, id], …]                            # #20: never suggest again
    }

A block belongs to one group at most. A group is a frame the user draws round
blocks; deleting it leaves its blocks where they are.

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
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime
from threading import Lock

from memory import memory_manager as _mm

GRAPH_PATH  = _mm.BASE_DIR / "memory" / "memory_graph.json"
BACKUP_PATH = GRAPH_PATH.with_name("memory_graph.backup.json")
TITLE_MAX   = 60
LOG_MAX     = 400                # turns kept with a conversation, the latest
FACT        = "fact:"            # the start of a fact's id
# A group's colour is one of the interface's own (ui.py, class C), by name, so
# it follows the theme and the accent picked in Customise.
GROUP_COLOURS = ("PRI", "PURPLE", "GREEN", "ACC", "ACC2", "RED")
_lock       = Lock()


# ── File ─────────────────────────────────────────────────────────────────────

def _empty() -> dict:
    return {"blocks": [], "places": {}, "links": [], "groups": [], "rejected": []}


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
    groups, seen = [], set()                 # a block in one group at most
    for g in data.get("groups", []) if isinstance(data.get("groups"), list) else []:
        if not isinstance(g, dict) or not g.get("id"):
            continue
        rect = g.get("rect")
        if not (isinstance(rect, list) and len(rect) == 4
                and all(isinstance(v, (int, float)) for v in rect)):
            continue
        members = [m for m in g.get("members", []) if known(m) and m not in seen]
        seen.update(members)
        groups.append({"id": str(g["id"]), "name": str(g.get("name") or "Groupe")[:TITLE_MAX],
                       "color": g.get("color") if g.get("color") in GROUP_COLOURS else "PRI",
                       "rect": [float(v) for v in rect], "collapsed": bool(g.get("collapsed")),
                       "members": members})
    rejected = [[a, b] for a, b in (p for p in data.get("rejected", [])
                                    if isinstance(p, list) and len(p) == 2)
                if known(a) and known(b)] if isinstance(data.get("rejected"), list) else []
    return {"blocks": blocks, "places": places, "links": links,
            "groups": groups, "rejected": rejected}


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
    """Every block — the facts, then the conversations — the links between
    blocks that are both there, and the groups with the members that are
    there: {"blocks": [...], "links": [...], "groups": [...]}."""
    with _lock:
        graph = _read()
    facts = _facts(graph["places"])
    blocks = [*facts, *graph["blocks"]]
    ids = {b["id"] for b in blocks}
    links = [l for l in graph["links"] if l["a"] in ids and l["b"] in ids]
    groups = [{**g, "members": [m for m in g["members"] if m in ids]} for g in graph["groups"]]
    return {"blocks": blocks, "links": links, "groups": groups}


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
    """A fact got a new key: its links, its place, its group and the
    suggestions turned down follow it."""
    for l in graph["links"]:
        for end in ("a", "b"):
            if l[end] == old:
                l[end] = new
    if old in graph["places"]:
        graph["places"][new] = graph["places"].pop(old)
    for g in graph["groups"]:
        g["members"] = [new if m == old else m for m in g["members"]]
    graph["rejected"] = [[new if x == old else x for x in pair] for pair in graph["rejected"]]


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
        for g in graph["groups"]:
            g["members"] = [m for m in g["members"] if m != block_id]
        graph["rejected"] = [p for p in graph["rejected"] if block_id not in p]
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


# ── Groups (AMELIORATIONS #21) ───────────────────────────────────────────────
# A named, coloured frame round blocks. The page moves a group's members with
# it; a collapsed group shows as one block, and the links of its members end
# on it. Deleting a group never deletes its blocks.

def _clean_rect(rect) -> list[float]:
    x, y, w, h = (round(float(v), 1) for v in rect)
    return [x, y, max(200.0, w), max(120.0, h)]


def add_group(name: str, colour: str, rect, members=()) -> dict:
    """A new group. Its members leave the group they were in. Any thread."""
    group = {"id": f"g-{uuid.uuid4().hex[:8]}",
             "name": (" ".join(str(name or "").split()) or "Nouveau groupe")[:TITLE_MAX],
             "color": colour if colour in GROUP_COLOURS else "PRI",
             "rect": _clean_rect(rect), "collapsed": False, "members": []}
    with _lock:
        graph = _read()
        graph["groups"].append(group)
        _set_members(graph, group["id"], list(members))
        _write(graph)
        return dict(next(g for g in graph["groups"] if g["id"] == group["id"]))


def _set_members(graph: dict, gid: str, members: list[str]) -> None:
    """`members` become the group's, and nobody else's. Call with _lock held."""
    wanted = list(dict.fromkeys(members))
    for g in graph["groups"]:
        if g["id"] == gid:
            g["members"] = wanted
        else:
            g["members"] = [m for m in g["members"] if m not in wanted]


def update_group(gid: str, *, name: str | None = None, colour: str | None = None,
                 rect=None, collapsed: bool | None = None,
                 members: list[str] | None = None) -> dict | None:
    """Change what is given; None when the group is gone. Any thread."""
    with _lock:
        graph = _read()
        group = next((g for g in graph["groups"] if g["id"] == gid), None)
        if group is None:
            return None
        if name is not None:
            group["name"] = (" ".join(str(name).split()) or group["name"])[:TITLE_MAX]
        if colour in GROUP_COLOURS:
            group["color"] = colour
        if rect is not None:
            group["rect"] = _clean_rect(rect)
        if collapsed is not None:
            group["collapsed"] = bool(collapsed)
        if members is not None:
            _set_members(graph, gid, members)
        _write(graph)
        return dict(group)


def set_group_of(block_id: str, gid: str) -> None:
    """A block dropped into a group's frame (gid), or out of every frame ('')."""
    with _lock:
        graph = _read()
        for g in graph["groups"]:
            inside = block_id in g["members"]
            if g["id"] == gid and not inside:
                g["members"].append(block_id)
            elif g["id"] != gid and inside:
                g["members"].remove(block_id)
        _write(graph)


def delete_group(gid: str) -> bool:
    """The frame goes; its blocks stay where they are."""
    with _lock:
        graph = _read()
        kept = [g for g in graph["groups"] if g["id"] != gid]
        if len(kept) == len(graph["groups"]):
            return False
        graph["groups"] = kept
        _write(graph)
    return True


def group_of(graph: dict, block_id: str) -> dict | None:
    return next((g for g in graph.get("groups", []) if block_id in g["members"]), None)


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


def _group_note(graph: dict, block_id: str) -> str:
    """' [group « Ydays »]' when the user put the block in a group: context
    for the model, a few tokens."""
    g = group_of(graph, block_id)
    return f" [group « {g['name']} »]" if g else ""


def linked_to(category: str, key: str, graph: dict | None = None, limit: int = 3) -> list[str]:
    """Lines for what the user linked to one fact, for recall_memory — and
    the group the user put it in. Suggested links (#20) are not links: only
    what the user accepted is followed."""
    graph = load() if graph is None else graph
    blocks = {b["id"]: b for b in graph["blocks"]}
    fid = fact_id(category, key)
    group = group_of(graph, fid)
    lines = [f"  ↳ in the user's group « {group['name']} »"] if group else []
    return lines + [_linked_line(blocks[o]) for o in neighbours(graph, fid)[:limit]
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
        lines.append(f"conversation {b.get('date', '')} « {b.get('title', '')} »"
                     f"{_group_note(graph, bid)}: {b.get('summary', '')}")
        for other in neighbours(graph, bid)[:3]:
            o = blocks.get(other)
            if o and other not in shown:
                shown.add(other)
                lines.append(_linked_line(o))
    return lines


# ── Search in the memories (AMELIORATIONS #19) ───────────────────────────────
# What the search field of the GRAPHE MÉMOIRE page asks: the facts, the
# titles, the summaries and the exact sentences of the conversations, with
# where each one is, so the page can go there. Local, no model, zero tokens.
#
# The index keeps every block's text folded (lower case, no accents). It is
# rebuilt when stamp() moves; the turns of a conversation are read the first
# time a search needs them, then kept until their file changes. Built to be
# reused by the suggested links (#20), which compare the same texts.

_COMBINING = dict.fromkeys(c for c in range(0x300, 0x370))   # accents, once split off


def fold(text: str) -> str:
    """Lower case, without accents: 'Ydays', 'YDAYS' and 'ydays' are one word,
    'Mémoire' and 'memoire' too."""
    return unicodedata.normalize("NFKD", str(text or "").lower()).translate(_COMBINING)


def fold_map(text: str) -> tuple[str, list[int]]:
    """fold(text), and for each of its characters the index of the character
    of `text` it comes from: what is found in the folded text can be shown,
    or lit, in the original. (One character can fold into two: 'ﬁ' → 'fi'.)"""
    out, origin = [], []
    for i, ch in enumerate(str(text or "")):
        f = fold(ch)
        out.append(f)
        origin.extend([i] * len(f))
    return "".join(out), origin


@dataclass(frozen=True)
class Hit:
    """One thing found. `where` is "title", "summary" or "turn"; for a turn,
    `turn` is its place in the conversation's log and `text` the whole
    sentence (the page finds it again in the Conversation card)."""
    block_id: str
    kind: str            # "fact" | "conversation"
    where: str
    title: str
    date: str
    excerpt: str
    turn: int = -1
    who: str = ""        # a turn's speaker: "you" | "ai"
    text: str = ""


@dataclass
class _Entry:
    """A block as the index keeps it."""
    id: str
    kind: str
    title: str
    summary: str
    date: str
    f_title: str
    f_summary: str


class _Index:
    def __init__(self):
        self.stamp: tuple | None = None
        self.entries: list[_Entry] = []
        self.turns: dict[str, tuple[float, list[tuple[str, dict]]]] = {}


_index = _Index()
_index_lock = Lock()


def _refresh_index() -> None:
    """Call with _index_lock held."""
    now = stamp()
    if _index.stamp == now:
        return
    entries = []
    for b in load()["blocks"]:
        kind = "fact" if b.get("kind") == "fact" else "conversation"
        title, summary = str(b.get("title", "")), str(b.get("summary", ""))
        entries.append(_Entry(b["id"], kind, title, summary, str(b.get("date", "")),
                              fold(title), fold(summary)))
    ids = {e.id for e in entries}
    for gone in [k for k in _index.turns if k not in ids]:
        del _index.turns[gone]
    _index.entries, _index.stamp = entries, now


def _turns(block_id: str) -> list[tuple[str, dict]]:
    """A conversation's turns, each with its folded text; read again only
    when its file changed. Call with _index_lock held."""
    path = _log_path(block_id)
    when = _mtime(path)
    cached = _index.turns.get(block_id)
    if cached is not None and cached[0] == when:
        return cached[1]
    turns = [(fold(t["text"]), t) for t in read_log(block_id)]
    _index.turns[block_id] = (when, turns)
    return turns


def index_entries() -> list[_Entry]:
    """The blocks as the index has them (folded texts), up to date."""
    with _index_lock:
        _refresh_index()
        return list(_index.entries)


def _excerpt(text: str, words: list[str], width: int = 110) -> str:
    """The words round the first match of `text`, about `width` long."""
    text = " ".join(text.split())
    folded, origin = fold_map(text)
    at = min((folded.find(w) for w in words if w in folded), default=0)
    start = origin[at] if at < len(origin) else 0
    a = max(0, start - width // 3)
    if a:
        space = text.find(" ", a)
        a = space + 1 if 0 <= space < start else a
    piece = text[a:a + width]
    if a + width < len(text):
        piece = piece.rsplit(" ", 1)[0] + " …"
    return ("… " if a else "") + piece


def find(query: str, limit: int = 80, per_conversation: int = 5) -> list[Hit]:
    """Everything that says every word of `query` (case and accents
    ignored): the titles first, then the summaries and the facts' values,
    then the sentences of the conversations; the newest first in each.
    At most `per_conversation` sentences of one conversation. Any thread."""
    words = fold(query).split()
    if not words:
        return []

    def has_all(text: str) -> bool:
        return all(w in text for w in words)

    # (rank, entry, turn number, turn) — the excerpts are cut only for the
    # hits kept: building them for all is what made a common word slow.
    found: list[tuple[int, _Entry, int, dict | None]] = []
    with _index_lock:
        _refresh_index()
        for e in _index.entries:
            if has_all(e.f_title):
                found.append((0, e, -1, None))
            elif has_all(e.f_summary):
                found.append((1, e, -1, None))
            if e.kind != "conversation":
                continue
            n = 0
            for i, (folded, turn) in enumerate(_turns(e.id)):
                if has_all(folded):
                    found.append((2, e, i, turn))
                    n += 1
                    if n >= per_conversation:
                        break
    found.sort(key=lambda f: f[1].date, reverse=True)   # newest first…
    found.sort(key=lambda f: f[0])                      # …within each kind of match
    hits = []
    for rank, e, i, turn in found[:limit]:
        if rank == 0:
            hits.append(Hit(e.id, e.kind, "title", e.title, e.date, e.title))
        elif rank == 1:
            hits.append(Hit(e.id, e.kind, "summary", e.title, e.date,
                            _excerpt(e.summary, words)))
        else:
            hits.append(Hit(e.id, e.kind, "turn", e.title, e.date,
                            _excerpt(turn["text"], words), i, turn["who"], turn["text"]))
    return hits


def forget_index() -> None:
    """Drop everything the index holds — after « Tout effacer » (#24)."""
    with _index_lock:
        _index.stamp, _index.entries, _index.turns = None, [], {}


def warm_index() -> None:
    """Read every conversation's turns now — from a worker thread, when the
    search field is opened — so the first search is as quick as the next."""
    with _index_lock:
        _refresh_index()
        for e in _index.entries:
            if e.kind == "conversation":
                _turns(e.id)


# ── Suggested links (AMELIORATIONS #20) ──────────────────────────────────────
# Pairs of blocks that talk about the same things, shown dashed in the page.
# A suggestion is never a link: only the user's ✓ makes one (link()), and
# recall_memory follows links only. A pair turned down with ✕ is kept under
# "rejected" and never suggested again. Local, no model, zero tokens.

SUGGEST_PER_BLOCK = 3
SUGGEST_MIN = 0.22               # the default threshold; config key graph_suggest_min

# Words that say nothing about a subject — French and English, folded (no
# accents), three letters or more (shorter words are never counted).
_STOP = frozenset("""
les des une aux est sont etait etaient ete etre avoir avait avaient ont eu fait
faire fais peut peuvent pouvoir doit doivent devoir faut veut veulent vouloir
que qui quoi dont quand comment pourquoi parce car mais donc puis ainsi alors
aussi bien tres trop plus moins peu beaucoup tout tous toute toutes autre autres
meme memes cela ceci celui celle ceux celles cet cette ces son ses leur leurs mon
mes ton tes notre nos votre vos lui elles ils nous vous moi toi soi
avec sans pour par sur sous dans entre vers chez depuis pendant avant apres
encore deja jamais toujours souvent ici oui non pas rien chose choses
comme selon contre lors deux trois premier premiere dernier derniere
fois jour jours aujourd hui demain hier semaine mois annee
utilisateur utilisatrice jarvis assistant conversation session parle parler
discute discuter demande demander demandes question questions reponse
reponses explique expliquer veut souhaite souhaiter voulait propose proposer
the and for with that this from are was were has have had about into what which
when where who how not but you your they them their its also can will would
should could been being there here then than more most some such only just like
user assistant asked ask asks talked talk discussed discuss wants wanted said
says told tell help helped using used use make made get got new one two
""".split())

_TOKEN = re.compile(r"[a-z0-9]+")
_CAPITAL = re.compile(r"[A-ZÀ-ÖØ-Þ][\w'’-]{2,}")


def _content_words(folded: str) -> list[str]:
    return [w for w in _TOKEN.findall(folded)
            if len(w) >= 3 and w not in _STOP and not w.isdigit()]


def _proper_nouns(text: str) -> set[str]:
    """Words with a capital that do not start a sentence: 'Ydays', 'Docker',
    'YDAYS' — folded, so two blocks can be compared."""
    out = set()
    for m in _CAPITAL.finditer(text):
        before = text[:m.start()].rstrip()
        if before and before[-1] not in ".!?:«\"\n":
            word = fold(m.group())
            if word not in _STOP:
                out.add(word)
    return out


def rejected_pairs() -> set[frozenset]:
    with _lock:
        return {frozenset(p) for p in _read()["rejected"]}


def reject(a: str, b: str) -> bool:
    """✕ on a suggestion: this pair is never suggested again, even after a
    restart. False when it already was turned down."""
    if a == b:
        return False
    with _lock:
        graph = _read()
        if any(set(p) == {a, b} for p in graph["rejected"]):
            return False
        graph["rejected"].append([a, b])
        _write(graph)
    return True


@dataclass(frozen=True)
class Suggestion:
    a: str
    b: str
    score: float
    words: tuple[str, ...]       # what they have in common, the strongest first


def suggest(per_block: int = SUGGEST_PER_BLOCK, threshold: float | None = None) -> list[Suggestion]:
    """At most `per_block` suggestions per block, the closest pairs first,
    none for a pair already linked or turned down. TF-IDF over each block's
    title (counted twice) and summary or value, compared by cosine; a pair of
    conversations of the same day, and each proper noun they share, earn a
    little more. Reads the index of the search (#19). Any thread; meant for
    a worker — about 190 ms for 300 blocks (measured on 2026-12-16)."""
    import numpy as np
    if threshold is None:
        try:
            threshold = float(_mm_config().get("graph_suggest_min", SUGGEST_MIN))
        except (TypeError, ValueError):
            threshold = SUGGEST_MIN
    entries = index_entries()
    n = len(entries)
    if n < 2:
        return []
    docs = [_content_words(f"{e.f_title} {e.f_title} {e.f_summary}") for e in entries]
    df: dict[str, int] = {}
    for words in docs:
        for w in set(words):
            df[w] = df.get(w, 0) + 1
    vocab = {w: i for i, w in enumerate(w for w, k in df.items() if k >= 2)}   # shared words only
    if not vocab:
        return []
    m = np.zeros((n, len(vocab)), dtype=np.float32)
    for row, words in enumerate(docs):
        for w in words:
            col = vocab.get(w)
            if col is not None:
                m[row, col] += 1.0
    np.log1p(m, out=m)
    idf = np.array([np.log((n + 1) / (df[w] + 1)) + 1.0 for w in vocab], dtype=np.float32)
    m *= idf
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    m /= np.where(norms == 0, 1.0, norms)
    sim = m @ m.T
    np.fill_diagonal(sim, 0.0)

    nouns = [_proper_nouns(f"{e.title}. {e.summary}") for e in entries]
    graph = load()
    linked = {frozenset((l["a"], l["b"])) for l in graph["links"]}
    turned_down = rejected_pairs()
    words_of = list(vocab)
    candidates = []
    rows, cols = np.nonzero(np.triu(sim > threshold * 0.6, 1))   # the bonus may lift a pair
    for i, j in zip(rows.tolist(), cols.tolist()):
        a, b = entries[i], entries[j]
        pair = frozenset((a.id, b.id))
        if pair in linked or pair in turned_down:
            continue
        score = float(sim[i, j])
        if a.kind == b.kind == "conversation" and a.date and a.date == b.date:
            score += 0.05
        score += 0.05 * min(2, len(nouns[i] & nouns[j]))
        if score < threshold:
            continue
        both = m[i] * m[j]
        top = [words_of[k] for k in np.argsort(both)[::-1][:3] if both[k] > 0]
        candidates.append(Suggestion(a.id, b.id, round(score, 3), tuple(top)))
    candidates.sort(key=lambda s: -s.score)
    count: dict[str, int] = {}
    kept = []
    for s in candidates:
        if count.get(s.a, 0) < per_block and count.get(s.b, 0) < per_block:
            kept.append(s)
            count[s.a] = count.get(s.a, 0) + 1
            count[s.b] = count.get(s.b, 0) + 1
    return kept


def _mm_config() -> dict:
    from memory.config_manager import load_api_keys
    return load_api_keys()
