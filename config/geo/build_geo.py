"""
config/geo/build_geo.py — turns Natural Earth's files into the two small ones
the globe reads (AMELIORATIONS.md #7). Run once, by hand; Jarvis itself never
downloads anything.

    python -I config/geo/build_geo.py ne_110m_coastline.geojson \
        ne_10m_populated_places.geojson

Sources (public domain, « Made with Natural Earth »):
    https://github.com/nvkelso/natural-earth-vector/raw/master/geojson/ne_110m_coastline.geojson
    https://github.com/nvkelso/natural-earth-vector/raw/master/geojson/ne_10m_populated_places.geojson

Writes, next to this script:
    coast.json   {"lines": [[lon, lat, lon, lat, …], …]}   coastlines, simplified
    places.json  {"countries": {iso2: name},
                  "places": [[name, [other names], lat, lon, iso2, population], …]}
                 most populous first

Standard library only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Douglas–Peucker tolerance in degrees. 0.25° is under 2 px on the largest
# globe the window draws (radius ~250 px): the shapes are unchanged, the
# point count roughly halved, and each frame projects fewer points.
TOLERANCE = 0.25
# The smallest town kept. `locate()` (the weather in a town) needs more than
# the 100 000 inhabitants `find_places()` (names in free text) asks for.
MIN_POPULATION = 50_000


def _simplify(pts: list[tuple[float, float]], tol: float) -> list[tuple[float, float]]:
    """Douglas–Peucker, iterative (some coastlines have thousands of points)."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = pts[a], pts[b]
        dx, dy = bx - ax, by - ay
        norm = (dx * dx + dy * dy) ** 0.5
        far, best = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            if norm == 0:
                d = ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
            else:
                d = abs(dy * px - dx * py + bx * ay - by * ax) / norm
            if d > far:
                far, best = d, i
        if best >= 0 and far > tol:
            keep[best] = True
            stack += [(a, best), (best, b)]
    return [p for p, k in zip(pts, keep) if k]


def build_coast(src: Path) -> dict:
    data = json.loads(src.read_text(encoding="utf-8"))
    lines, before, after = [], 0, 0
    for f in data["features"]:
        geom = f.get("geometry") or {}
        parts = ([geom["coordinates"]] if geom.get("type") == "LineString"
                 else geom.get("coordinates", []) if geom.get("type") == "MultiLineString"
                 else [])
        for part in parts:
            pts = [(float(x), float(y)) for x, y, *_ in part]
            before += len(pts)
            pts = _simplify(pts, TOLERANCE)
            if len(pts) < 2:
                continue
            after += len(pts)
            flat = []
            for x, y in pts:
                flat += [round(x, 2), round(y, 2)]
            lines.append(flat)
    print(f"coast: {len(lines)} lines, {before} → {after} points")
    return {"source": "Natural Earth 1:110m coastline (public domain)", "lines": lines}


def build_places(src: Path) -> dict:
    data = json.loads(src.read_text(encoding="utf-8"))
    places, countries = [], {}
    for f in data["features"]:
        q = f.get("properties") or {}
        pop = int(q.get("POP_MAX") or 0)
        if pop < MIN_POPULATION:
            continue
        name = str(q.get("NAME") or "").strip()
        if not name:
            continue
        other = []
        for key in ("NAME_FR", "NAME_EN", "NAMEASCII"):
            v = str(q.get(key) or "").strip()
            if v and v != name and v not in other:
                other.append(v)
        iso = str(q.get("ISO_A2") or "").strip()
        if iso in ("", "-99"):
            iso = str(q.get("ADM0_A3") or "")[:3]
        countries.setdefault(iso, str(q.get("ADM0NAME") or ""))
        places.append([name, other, round(float(q["LATITUDE"]), 3),
                       round(float(q["LONGITUDE"]), 3), iso, pop])
    places.sort(key=lambda p: -p[5])
    print(f"places: {len(places)} of at least {MIN_POPULATION:,} inhabitants, "
          f"{len(countries)} countries")
    return {"source": "Natural Earth 1:10m populated places (public domain)",
            "countries": countries, "places": places}


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    for name, payload in (("coast.json", build_coast(Path(argv[1]))),
                          ("places.json", build_places(Path(argv[2])))):
        out = HERE / name
        out.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                       encoding="utf-8")
        print(f"{out.name}: {out.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
