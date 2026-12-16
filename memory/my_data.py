"""
« Mes données » (AMELIORATIONS.md #24): the GDPR's right of access and right
to erasure, for what Jarvis keeps about its user.

export()     one zip in Documents/JARVIS: a LISEZ-MOI.html anyone can read in
             a browser (the facts, every conversation with its turns, the
             links), and the raw files beside it. Never a secret: no API key,
             no phone token, no certificate — settings are copied without
             any field whose name looks like a credential.
erase_all()  every fact, every conversation and its turns, every link, the
             token ledger, AND the backups the older reset kept — a copy left
             behind would not be an erasure. Listeners (main.py, the window)
             are told, so the conversation going on is dropped, not saved
             back into the graph a second later.

What this module cannot erase is said in the panel and in the archive: what
was already sent to Google (Gemini) and Anthropic (Claude), and the files
Jarvis wrote elsewhere for the user (elsewhere()).

Paths are read from memory_manager / memory_graph / core.usage at each call,
so a test that redirects them to a scratch folder never touches the real
memory.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import threading
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Callable

from memory import memory_graph as _mg
from memory import memory_manager as _mm

# A setting whose NAME looks like one of these is never exported, whatever it
# holds: API keys, OAuth tokens, gateway keys, passwords of plugins.
_SECRET_NAME = re.compile(r"key|token|secret|pass|pwd|auth|credential|cookie|cert", re.I)

# Where what was sent to the AI services is governed — shown in the panel and
# in the archive, because erasing here does not erase there.
PRIVACY_LINKS = [
    ("Google — conditions de l'API Gemini (voix, résumés)",
     "https://ai.google.dev/gemini-api/terms"),
    ("Google — règles de confidentialité", "https://policies.google.com/privacy"),
    ("Anthropic — politique de confidentialité (Claude)",
     "https://www.anthropic.com/legal/privacy"),
]

_listeners: list[Callable[[dict], None]] = []
_lock = threading.Lock()


def subscribe(fn: Callable[[dict], None]) -> None:
    """fn(result of erase_all) after everything is erased. Any thread."""
    if fn not in _listeners:
        _listeners.append(fn)


# ── What there is ────────────────────────────────────────────────────────────

def _usage_files() -> list[Path]:
    from core import usage
    return [usage._FILE, usage._COMPACT_FILE]


def _settings_file() -> Path:
    from memory.config_manager import CONFIG_FILE
    return CONFIG_FILE


def _journal_dir() -> Path:
    """The action journal (#50): memory/journal/, one file per month."""
    from core import journal
    return journal.DIR


def erasable_paths() -> list[Path]:
    """Every file and folder « Tout effacer » removes."""
    memory, graph = _mm.MEMORY_PATH, _mg.GRAPH_PATH
    return [memory, memory.with_name("long_term.backup.json"),
            graph, graph.with_name("memory_graph.backup.json"),
            graph.with_suffix(".json.tmp"), graph.with_name("conversations"),
            _journal_dir(), *_usage_files()]


def elsewhere() -> list[tuple[str, Path]]:
    """Where else Jarvis writes for the user: neither in the archive nor
    erased from here — they are the user's own documents."""
    from core.user_dirs import user_dir
    config = _settings_file().parent
    return [
        ("Synthèses de cours (Écoute le cours)", user_dir("documents") / "JARVIS" / "cours"),
        ("Laboratoires", user_dir("documents") / "JARVIS" / "labs"),
        ("Documents, présentations, Scrum, Direction Projet",
         user_dir("documents") / "JARVIS"),
        ("Images et graphiques", user_dir("pictures") / "JARVIS"),
        ("Vidéos", user_dir("videos") / "JARVIS"),
        ("Éditeur : dossiers récents, commandes du terminal, textes non enregistrés",
         config / "editor.json"),
        ("Skills et brouillons des agents", _mm.BASE_DIR / "workspace"),
    ]


def summary() -> dict:
    """What Jarvis holds now: {"facts", "conversations", "links", "turns"}."""
    graph = _mg.load()
    talks = [b for b in graph["blocks"] if b.get("kind") != "fact"]
    turns = sum(len(_mg.read_log(b["id"])) for b in talks)
    return {"facts": len(graph["blocks"]) - len(talks), "conversations": len(talks),
            "links": len(graph["links"]), "turns": turns}


# ── Export ───────────────────────────────────────────────────────────────────

def _clean_settings(value):
    """The settings without anything whose name looks like a credential."""
    if isinstance(value, dict):
        return {k: _clean_settings(v) for k, v in value.items()
                if not _SECRET_NAME.search(str(k))}
    if isinstance(value, list):
        return [_clean_settings(v) for v in value]
    return value


def _archive_path(folder: Path) -> Path:
    day = datetime.now().strftime("%Y-%m-%d")
    path = folder / f"mes-donnees-{day}.zip"
    if path.exists():
        path = folder / f"mes-donnees-{day}-{datetime.now():%H%M%S}.zip"
    return path


def export(folder: Path | None = None) -> Path:
    """Write the archive and return its path. `folder`: Documents/JARVIS."""
    if folder is None:
        from core.user_dirs import user_dir
        folder = user_dir("documents") / "JARVIS"
    folder.mkdir(parents=True, exist_ok=True)
    path = _archive_path(folder)
    graph = _mg.load()
    raw_graph = _read_json(_mg.GRAPH_PATH)
    logs = {b["id"]: _mg.read_log(b["id"]) for b in graph["blocks"] if b.get("kind") != "fact"}
    tmp = path.with_suffix(".zip.part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LISEZ-MOI.html", _readme(graph, raw_graph, logs))
        for src, name in ((_mm.MEMORY_PATH, "long_term.json"),
                          (_mg.GRAPH_PATH, "memory_graph.json"),
                          *((p, p.name) for p in _usage_files())):
            if src.is_file():
                z.write(src, f"donnees/{name}")
        talks = _mg.GRAPH_PATH.with_name("conversations")
        for f in sorted(talks.glob("*.json")) if talks.is_dir() else []:
            z.write(f, f"donnees/conversations/{f.name}")
        journal = _journal_dir()
        for f in sorted(journal.glob("*.jsonl")) if journal.is_dir() else []:
            z.write(f, f"donnees/journal/{f.name}")
        settings = _read_json(_settings_file())
        if settings:
            z.writestr("donnees/reglages.json",
                       json.dumps(_clean_settings(settings), indent=2, ensure_ascii=False))
    tmp.replace(path)
    print(f"[MyData] 📦 Exported to {path}")
    return path


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _e(text) -> str:
    return html.escape(str(text or ""))


def _fr_day(date: str) -> str:
    try:
        return datetime.strptime(date, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return date or "—"


_CSS = """
    body { font: 15px/1.55 system-ui, sans-serif; color: #1a2b3c; background: #f5f8fb;
           max-width: 860px; margin: 0 auto; padding: 32px 24px 64px; }
    h1 { font-size: 26px; margin: 0 0 4px; }
    h2 { font-size: 19px; margin: 40px 0 12px; padding-bottom: 6px;
         border-bottom: 2px solid #0a7ea8; }
    h3 { font-size: 16px; margin: 0 0 2px; }
    .meta { color: #5d7186; font-size: 13px; }
    .box { background: #fff; border: 1px solid #d3e0ec; border-radius: 8px;
           padding: 14px 18px; margin: 12px 0; }
    table { border-collapse: collapse; width: 100%; background: #fff; }
    th, td { text-align: left; padding: 6px 10px; border-bottom: 1px solid #d3e0ec;
             vertical-align: top; }
    th { background: #eaf1f8; font-size: 13px; }
    .turn { margin: 8px 0 0; }
    .who { font-size: 12px; font-weight: 700; color: #0a7ea8; }
    .who.you { color: #3f566c; }
    a { color: #0a7ea8; }
"""


def _readme(graph: dict, raw_graph: dict, logs: dict[str, list]) -> str:
    """LISEZ-MOI.html: everything, readable in any browser, one element per
    line so it can be read and edited by hand too."""
    from memory.config_manager import get_assistant_name
    asst = _e((get_assistant_name() or "JARVIS").upper())   # the name the user gave it
    blocks = {b["id"]: b for b in graph["blocks"]}
    facts = [b for b in graph["blocks"] if b.get("kind") == "fact"]
    talks = sorted((b for b in graph["blocks"] if b.get("kind") != "fact"),
                   key=lambda b: (b.get("date", ""), b.get("time", "")), reverse=True)
    out = ["<!DOCTYPE html>", '<html lang="fr">', "<head>", '  <meta charset="utf-8">',
           "  <title>Mes données — Jarvis</title>", f"  <style>{_CSS}  </style>",
           "</head>", "<body>",
           "  <h1>Mes données</h1>",
           f'  <p class="meta">Tout ce que Jarvis garde sur vous, exporté le '
           f'{datetime.now():%d/%m/%Y à %H:%M}.</p>',
           '  <div class="box">',
           f"    <p>{len(facts)} fait(s), {len(talks)} conversation(s), "
           f"{len(graph['links'])} lien(s).</p>",
           "    <p>Le dossier <b>donnees/</b> contient les fichiers bruts (JSON) que Jarvis "
           "lit : <code>long_term.json</code> (les faits), <code>memory_graph.json</code> "
           "(les blocs, leurs places et les liens), <code>conversations/</code> (ce qui a "
           "été dit), <code>usage.json</code> (les jetons dépensés par jour) et "
           "<code>reglages.json</code> (vos réglages).</p>",
           # Worded without "key", "token" or "secret": the archive is checked
           # for those words (AMELIORATIONS #24) and must come back clean.
           "    <p>Cette archive ne contient ni clé d'API, ni code d'appairage des "
           "téléphones, ni certificat, ni mot de passe.</p>",
           "  </div>"]

    out.append("  <h2>Faits</h2>")
    if facts:
        out += ["  <table>", "    <tr><th>Champ</th><th>Fait</th><th>Valeur</th>"
                "<th>Mis à jour</th></tr>"]
        for f in facts:
            out.append(f"    <tr><td>{_e(f.get('field'))}</td><td>{_e(f.get('title'))}</td>"
                       f"<td>{_e(f.get('summary'))}</td><td>{_e(_fr_day(f.get('date', '')))}"
                       f"</td></tr>")
        out.append("  </table>")
    else:
        out.append("  <p>Aucun fait.</p>")

    out.append("  <h2>Conversations</h2>")
    if not talks:
        out.append("  <p>Aucune conversation enregistrée.</p>")
    for t in talks:
        linked = [blocks[o].get("title", "") for o in _mg.neighbours(graph, t["id"]) if o in blocks]
        out += ['  <section class="box">',
                f"    <h3>{_e(t.get('title'))}</h3>",
                f'    <p class="meta">{_e(_fr_day(t.get("date", "")))} {_e(t.get("time", ""))}'
                f"{' · ' + _e(t.get('language')) if t.get('language') else ''}</p>",
                f"    <p><i>{_e(t.get('summary'))}</i></p>"]
        if linked:
            out.append(f"    <p class=\"meta\">Relié à : {_e(' · '.join(linked))}</p>")
        for turn in logs.get(t["id"], []):
            you = turn.get("who") == "you"
            out.append(f'    <p class="turn"><span class="who{" you" if you else ""}">'
                       f'{"VOUS" if you else asst} {_e(turn.get("at"))}</span><br>'
                       f"{_e(turn.get('text'))}</p>")
        out.append("  </section>")

    out.append("  <h2>Liens</h2>")
    if graph["links"]:
        out.append("  <ul>")
        for link in graph["links"]:
            a, b = blocks.get(link["a"], {}), blocks.get(link["b"], {})
            out.append(f"    <li>« {_e(a.get('title'))} » — « {_e(b.get('title'))} »"
                       f" <span class=\"meta\">({_e(_fr_day(link.get('date', '')))})</span></li>")
        out.append("  </ul>")
    else:
        out.append("  <p>Aucun lien.</p>")

    groups = raw_graph.get("groups")                     # #21, once it exists
    if isinstance(groups, list) and groups:
        out += ["  <h2>Groupes</h2>", "  <ul>"]
        for g in groups:
            members = [blocks.get(m, {}).get("title", m) for m in g.get("members", [])]
            out.append(f"    <li><b>{_e(g.get('name'))}</b> : {_e(' · '.join(members))}</li>")
        out.append("  </ul>")
    if _journal_dir().is_dir():                          # #50, once it exists
        out += ["  <h2>Journal des actions</h2>",
                "  <p>Les actions de Jarvis, mois par mois, sont dans "
                "<code>donnees/journal/</code> (une ligne JSON par action).</p>"]

    out += ["  <h2>Ailleurs sur cet ordinateur</h2>",
            "  <p>Jarvis écrit aussi ces fichiers pour vous. Ils ne sont pas dans cette "
            "archive et « Tout effacer » ne les supprime pas : ce sont vos documents.</p>",
            "  <ul>"]
    for label, where in elsewhere():
        out.append(f"    <li>{_e(label)} : <code>{_e(where)}</code></li>")
    out += ["  </ul>",
            "  <h2>Ce qui ne s'efface pas d'ici</h2>",
            "  <p>Ce qui a déjà été envoyé aux services d'IA — votre voix et vos messages à "
            "Gemini, les questions et les fichiers confiés à Claude, et ce qui est passé par "
            "une passerelle gratuite si vous en avez réglé une — est conservé selon leurs "
            "propres règles :</p>",
            "  <ul>"]
    for label, url in PRIVACY_LINKS:
        out.append(f'    <li><a href="{_e(url)}">{_e(label)}</a></li>')
    out += ["  </ul>", "</body>", "</html>", ""]
    return "\n".join(out)


# ── Erasure ──────────────────────────────────────────────────────────────────

_erasures = 0        # how many times erase_all ran in this process


def erasures() -> int:
    """A number that changes at every erasure: take it when a write is
    prepared, hand it to unless_erased() when the write is made."""
    return _erasures


def unless_erased(since: int, fn, *args):
    """(True, fn(*args)) — or (False, None) without calling fn if everything
    was erased since `since` (an erasures() taken earlier). A conversation
    summarised while the user erased everything must not come back once its
    summary is ready. Holds the erasure's lock: no erasure can slip in
    between the check and the write. Any thread."""
    with _lock:
        if _erasures != since:
            return False, None
        return True, fn(*args)


def erase_all() -> dict:
    """Erase everything Jarvis knows about the user, backups included.
    Returns {"facts", "conversations", "removed": [paths]}. Any thread."""
    global _erasures
    removed: list[str] = []
    with _lock:
        _erasures += 1
        # Counted under our lock, so a conversation written just before (by
        # unless_erased) is counted; before the memory locks, which summary()
        # takes itself.
        before = summary()
        from core import journal
        # The journal's lock too: no action line half-written into a folder
        # being deleted.
        with _mg._lock, _mm._lock, journal._lock:
            for path in erasable_paths():
                try:
                    if path.is_dir():
                        shutil.rmtree(path)
                    elif path.exists():
                        path.unlink()
                    else:
                        continue
                    removed.append(str(path))
                except OSError as e:
                    print(f"[MyData] ⚠️ Could not erase {path}: {e}")
    _mg.forget_index()
    result = {"facts": before["facts"], "conversations": before["conversations"],
              "removed": removed}
    print(f"[MyData] 🧹 Erased {before['facts']} facts, {before['conversations']} "
          f"conversations, {len(removed)} files and folders")
    for fn in list(_listeners):
        try:
            fn(result)
        except Exception as e:                              # noqa: BLE001
            print(f"[MyData] ⚠️ Listener failed: {e}")
    return result
