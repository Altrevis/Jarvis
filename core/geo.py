"""
core/geo.py — places on the globe (AMELIORATIONS.md #7).

The core of the window is a wireframe Earth with its coastlines. When Jarvis
talks about a place (the weather in a town, a news story), a point lights up
there with its name and the globe turns to bring it in front.

DATA
    config/geo/coast.json and config/geo/places.json, made once from Natural
    Earth (public domain) by config/geo/build_geo.py. Read from disk the first
    time they are needed; nothing is ever downloaded.

WHAT IS HERE
    locate(name)       one place from a name: "Tokyo", "londres", "Saint Etienne"
    find_places(text)  places NAMED in a free text (a news result), carefully
    project(...)       a latitude/longitude on the turned and tilted globe
    coast_vectors()    every coastline point as a 3D unit vector, for the HUD

COST
    No network, no tokens. Loading both files takes ~30 ms, once. locate() is
    a dictionary lookup, then a fuzzy pass over the names with the same first
    letter if nothing matched exactly.
"""
from __future__ import annotations

import json
import math
import re
import sys
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from core.fuzzy_find import Query, normalize, score

if getattr(sys, "frozen", False):
    _BASE = Path(sys.executable).parent
else:
    _BASE = Path(__file__).resolve().parent.parent

GEO_DIR = _BASE / "config" / "geo"

# find_places() only believes a capitalised name of a town this large:
# below it, too many towns are also words or surnames.
FIND_MIN_POP = 100_000
FUZZY_MIN = 0.86          # fuzzy score locate() accepts (core/fuzzy_find)


@dataclass(frozen=True)
class Place:
    name: str             # as Natural Earth writes it: "London", "Tokyo"
    label: str            # what to show: the French name when there is one
    lat: float
    lon: float
    country: str          # "United Kingdom"
    population: int
    iso: str = ""         # "GB"


_lock = threading.Lock()
_places: list[Place] | None = None
_index: dict[str, list[Place]] = {}      # normalised name or variant → places
_by_letter: dict[str, list[tuple[str, Place]]] = {}
_coast = None                            # (vectors (N, 3), starts) once built


def _load() -> list[Place]:
    global _places
    with _lock:
        if _places is not None:
            return _places
        try:
            raw = json.loads((GEO_DIR / "places.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            print(f"[Geo] ⚠️ places.json unreadable: {e}")
            _places = []
            return _places
        countries = raw.get("countries") or {}
        out = []
        for name, other, lat, lon, iso, pop in raw.get("places") or ():
            fr = other[0] if other else ""
            label = fr if fr and normalize(fr) != normalize(name) else name
            p = Place(name, label, float(lat), float(lon), countries.get(iso, iso),
                      int(pop), iso)
            out.append(p)
            for n in {name, *other}:
                key = normalize(n)
                if not key:
                    continue
                _index.setdefault(key, []).append(p)
                _by_letter.setdefault(key[0], []).append((key, p))
        _places = out          # most populous first (build_geo.py sorts them)
        return _places


@lru_cache(maxsize=1)
def home_country() -> str:
    """The computer's country code from its language settings ("fr_FR" →
    "FR"), or "". Windows names its locale differently: asked directly."""
    import locale
    import os
    names = [os.environ.get("LC_ALL", ""), os.environ.get("LANG", "")]
    try:
        names.append(locale.getlocale()[0] or "")
    except ValueError:
        pass
    if sys.platform == "win32":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(85)
            if ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85):
                names.insert(0, buf.value)                  # "fr-FR"
        except Exception:                                   # noqa: BLE001
            pass
    for n in names:
        m = re.match(r"^[a-z]{2,3}[_-]([A-Z]{2})\b", n)
        if m:
            return m.group(1)
    return ""


def _pick(found: list[Place]) -> Place:
    """Among towns of the same name, the most populous — unless one is in
    this computer's country and not tiny next to it: for a French user
    "Brest" is in Brittany, though Brest in Belarus is larger."""
    home = home_country()
    if home:
        top = found[0].population
        for p in found:
            if p.iso == home and p.population * 10 >= top:
                return p
    return found[0]


def locate(name: str) -> Place | None:
    """The place `name` most likely means: an exact name first (the most
    populous town of that name, the user's own country first — see _pick),
    else the closest spelling. "Brest, Belarus" / "Brest Belarus" pick by
    country."""
    _load()
    text = str(name or "").strip()
    if not text:
        return None
    town, _sep, hint = text.partition(",")
    hint = normalize(hint)
    key = normalize(town)
    found = _index.get(key)
    if not found and not hint:
        # "Brest Belarus": the last words may be the country.
        words = key.split()
        for cut in range(len(words) - 1, 0, -1):
            found = _index.get(" ".join(words[:cut]))
            if found:
                hint = " ".join(words[cut:])
                break
    if found:
        if hint:
            for p in found:
                if hint in normalize(p.country):
                    return p
        return _pick(found)
    if not key:
        return None
    q = Query(key)
    best, best_s = None, FUZZY_MIN
    for cand, p in _by_letter.get(key[0], ()):
        if abs(len(cand) - len(key)) > 3:
            continue
        s = score(q, cand)
        if s > best_s or (s == best_s and best and p.population > best.population):
            best, best_s = p, s
    return best


# A capitalised name, possibly in several words: "Rio de Janeiro", "New York",
# "Saint-Étienne", "Le Caire".
_UP = r"[A-ZÀ-ÖØ-Þ][\w'’.-]*"
_NAME = re.compile(rf"{_UP}(?:[ -](?:{_UP}|de|du|des|la|le|les|di|da|del|do|dos|el|sur|on)(?=[ -]{_UP}|\b))*"
                   rf"(?:[ -]{_UP})?")
# A word that may open a sentence before a place without being part of it.
_LEAD = {"a", "au", "aux", "en", "dans", "depuis", "pour", "vers", "pres", "in", "at",
         "from", "to", "near", "the", "selon", "apres", "avant"}
# Towns that are also ordinary words: only believed in the middle of a
# sentence, never as its first word ("Nice to meet you").
_AMBIGUOUS = {"nice", "mobile", "reading", "split", "male", "bath", "victoria",
              "orange", "florence", "lincoln", "santa", "hope", "university"}


def find_places(text: str, limit: int = 1) -> list[Place]:
    """Places NAMED in `text`, in the order they appear — at most `limit`.

    Careful, because a wrong point on the globe is worse than none: only a
    capitalised name, matched exactly (no fuzzy matching), of a town of at
    least FIND_MIN_POP inhabitants. A longer capitalised name is not cut down
    to a town ("Paris Hilton" is no Paris)."""
    _load()
    out: list[Place] = []
    text = str(text or "")
    for m in _NAME.finditer(text):
        words = m.group(0).split(" ")
        sentence_start = m.start() == 0 or bool(
            re.search(r"[.!?:\n«\"]\s*$", text[:m.start()]))
        hit, used = None, []
        # The whole name, or what follows a word that is not part of it:
        # "À Tokyo" → "Tokyo", "Tempête sur Brest" → "Brest". Never what
        # precedes: "Paris Hilton" stays a person.
        for i in range(len(words)):
            if i and not (words[i - 1][:1].islower()
                          or all(normalize(w) in _LEAD for w in words[:i])):
                continue
            if not words[i][:1].isupper():
                continue
            big = [p for p in _index.get(normalize(" ".join(words[i:])), ())
                   if p.population >= FIND_MIN_POP]
            if big:
                hit, used = _pick(big), words[i:]
                sentence_start = sentence_start and i == 0
                break
        if hit is None:
            continue
        if sentence_start and len(used) == 1 and normalize(used[0]) in _AMBIGUOUS:
            continue
        if hit not in out:
            out.append(hit)
            if len(out) >= limit:
                break
    return out


def project(lat: float, lon: float, rotation: float = 0.0,
            tilt: float = 18.0) -> tuple[float, float, float]:
    """A point of the unit globe as the HUD draws it: x to the right, y up,
    z towards the viewer (> 0: on the visible side). `rotation` turns the
    globe about its axis (degrees added to the longitude), `tilt` leans the
    north pole towards the viewer. Same convention as HudCanvas._point."""
    la, lo, t = math.radians(lat), math.radians(lon + rotation), math.radians(tilt)
    x = math.cos(la) * math.sin(lo)
    y = math.sin(la)
    z = math.cos(la) * math.cos(lo)
    return x, y * math.cos(t) - z * math.sin(t), y * math.sin(t) + z * math.cos(t)


def vector(lat: float, lon: float):
    """The unturned unit vector of a point (numpy), for coast_vectors' frame."""
    import numpy as np
    la, lo = math.radians(lat), math.radians(lon)
    return np.array([math.cos(la) * math.sin(lo), math.sin(la), math.cos(la) * math.cos(lo)])


def coast_vectors():
    """(V, starts): every coastline point as a row of V, a (N, 3) float array
    of unit vectors (x right, y up, z towards the viewer at longitude 0), and
    the index in V where each line starts. Built once."""
    global _coast
    with _lock:
        if _coast is not None:
            return _coast
        import numpy as np
        try:
            raw = json.loads((GEO_DIR / "coast.json").read_text(encoding="utf-8"))
            lines = raw.get("lines") or []
        except (OSError, json.JSONDecodeError) as e:
            print(f"[Geo] ⚠️ coast.json unreadable: {e}")
            lines = []
        starts, flat = [], []
        for line in lines:
            starts.append(len(flat) // 2)
            flat += line
        ll = np.radians(np.asarray(flat, dtype=np.float64).reshape(-1, 2)) if flat \
            else np.zeros((0, 2))
        lon, lat = ll[:, 0], ll[:, 1]
        V = np.stack([np.cos(lat) * np.sin(lon), np.sin(lat), np.cos(lat) * np.cos(lon)], axis=1)
        _coast = (V, np.asarray(starts, dtype=np.int64))
        return _coast
