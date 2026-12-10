"""Build the base geometry the game draws on.

Reads the vendored TopoJSON boundary files in ``pipeline/geo`` and writes one
compact JSON per geography to ``frontend/public/basemaps``. Each region gets a
ready-to-use SVG path plus a label anchor, so neither the web client nor the
static renderer needs a projection or geometry library.

Boundary sources
  us-states  us-atlas 3.0.1 ``states-albers-10m`` - U.S. Census Bureau
             cartographic boundary files, pre-projected to Albers USA.
  world      world-atlas 2.0.2 ``countries-50m`` - Natural Earth 1:50m
             admin-0 countries (public domain), projected here to Equal Earth.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GEO_DIR = ROOT / "pipeline" / "geo"
OUT_DIR = ROOT / "frontend" / "public" / "basemaps"

Ring = list[tuple[float, float]]


# --------------------------------------------------------------------------- #
# TopoJSON decoding
# --------------------------------------------------------------------------- #

def _decode_arcs(topo: dict) -> list[Ring]:
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)
    return arcs


def _ring(arcs: list[Ring], refs: list[int]) -> Ring:
    out: Ring = []
    for ref in refs:
        pts = arcs[ref] if ref >= 0 else arcs[~ref][::-1]
        out.extend(pts[1:] if out else pts)
    return out


def _polygons(arcs: list[Ring], geom: dict) -> list[list[Ring]]:
    """Return a list of polygons, each a list of rings (exterior first)."""
    if geom["type"] == "Polygon":
        polys = [geom["arcs"]]
    elif geom["type"] == "MultiPolygon":
        polys = geom["arcs"]
    else:
        return []
    return [[_ring(arcs, r) for r in poly] for poly in polys]


# --------------------------------------------------------------------------- #
# Geometry helpers
# --------------------------------------------------------------------------- #

def _area(ring: Ring) -> float:
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def _inside(px: float, py: float, ring: Ring) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _dist_to_ring(px: float, py: float, ring: Ring) -> float:
    best = float("inf")
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        dx, dy = x2 - x1, y2 - y1
        if dx or dy:
            t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
            x1, y1 = x1 + t * dx, y1 + t * dy
        best = min(best, (px - x1) ** 2 + (py - y1) ** 2)
    return math.sqrt(best)


def _label_point(ring: Ring) -> tuple[float, float, float]:
    """Approximate pole of inaccessibility: the interior point farthest from
    the boundary. Returns (x, y, clearance radius)."""
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    # Thin the ring so the distance search stays cheap on detailed coastlines.
    step = max(1, len(ring) // 400)
    coarse = ring[::step]
    best = (sum(xs) / len(xs), sum(ys) / len(ys), 0.0)
    span = max(x1 - x0, y1 - y0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    for _ in range(4):  # coarse grid, then refine around the best cell
        n = 14
        cell = span / n
        for i in range(n + 1):
            for j in range(n + 1):
                px = cx - span / 2 + i * cell
                py = cy - span / 2 + j * cell
                if not _inside(px, py, coarse):
                    continue
                d = _dist_to_ring(px, py, coarse)
                if d > best[2]:
                    best = (px, py, d)
        cx, cy = best[0], best[1]
        span = cell * 2
    return best


def _simplify(ring: Ring, tol: float) -> Ring:
    """Drop points closer than ``tol`` to the previously kept point."""
    if len(ring) < 4:
        return ring
    out = [ring[0]]
    for p in ring[1:]:
        if abs(p[0] - out[-1][0]) >= tol or abs(p[1] - out[-1][1]) >= tol:
            out.append(p)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out


def _path(polys: list[list[Ring]], tol: float, min_area: float) -> str:
    parts = []
    for poly in polys:
        if _area(poly[0]) < min_area:
            continue
        for ring in poly:
            ring = _simplify(ring, tol)
            if len(ring) < 3:
                continue
            x, y = round(ring[0][0], 1), round(ring[0][1], 1)
            seg = [f"M{x:g},{y:g}"]
            for px, py in ring[1:]:
                px, py = round(px, 1), round(py, 1)
                if px == x and py == y:
                    continue
                # relative line-tos keep the file small
                seg.append(f"l{round(px - x, 1):g},{round(py - y, 1):g}")
                x, y = px, py
            seg.append("z")
            parts.append("".join(seg))
    return "".join(parts)


def _region(rid: str, name: str, polys: list[list[Ring]], tol: float, min_area: float) -> dict | None:
    if not polys:
        return None
    d = _path(polys, tol, min_area)
    if not d:
        # Keep microstates visible: fall back to drawing everything.
        d = _path(polys, tol, 0)
    biggest = max(polys, key=lambda p: _area(p[0]))[0]
    x, y, r = _label_point(biggest)
    return {"id": rid, "name": name, "d": d, "c": [round(x, 1), round(y, 1)], "r": round(r, 1)}


# --------------------------------------------------------------------------- #
# United States
# --------------------------------------------------------------------------- #

US_ABBR = {
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE",
    "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA",
    "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
    "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM",
    "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
    "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
    "54": "WV", "55": "WI", "56": "WY",
}

# States too small to hold a value label get one in an offshore column,
# joined to the state by a leader line.
US_CALLOUT_MIN_R = 13.0
US_CALLOUT_X = 932.0


def build_us_states() -> dict:
    topo = json.loads((GEO_DIR / "states-albers-10m.json").read_text())
    arcs = _decode_arcs(topo)
    regions = []
    for geom in topo["objects"]["states"]["geometries"]:
        reg = _region(geom["id"], geom["properties"]["name"], _polygons(arcs, geom), tol=0.35, min_area=0)
        if reg:
            reg["abbr"] = US_ABBR[geom["id"]]
            regions.append(reg)

    # Hawaii: its biggest island is too small for a label, park it beside the chain.
    small = [r for r in regions if r["r"] < US_CALLOUT_MIN_R and r["abbr"] != "HI"]
    small.sort(key=lambda r: r["c"][1])
    y = 150.0
    for r in small:
        y = max(y, r["c"][1] + 4)
        r["callout"] = [US_CALLOUT_X, round(y, 1)]
        y += 24
    for r in regions:
        if r["abbr"] == "HI":
            r["callout"] = [round(r["c"][0] + 20, 1), round(r["c"][1] + 20, 1)]

    regions.sort(key=lambda r: r["id"])
    return {
        "id": "us-states",
        "label": "United States",
        "unit": "state",
        "viewBox": [0, 0, 1000, 610],
        "boundary": "U.S. Census Bureau cartographic boundaries (via us-atlas)",
        "regions": regions,
    }


# --------------------------------------------------------------------------- #
# World (Equal Earth projection)
# --------------------------------------------------------------------------- #

_A1, _A2, _A3, _A4 = 1.340264, -0.081106, 0.000893, 0.003796
_M = math.sqrt(3) / 2


def equal_earth(lon: float, lat: float) -> tuple[float, float]:
    lam, phi = math.radians(lon), math.radians(lat)
    t = math.asin(_M * math.sin(phi))
    t2 = t * t
    t6 = t2 * t2 * t2
    x = lam * math.cos(t) / (_M * (_A1 + 3 * _A2 * t2 + t6 * (7 * _A3 + 9 * _A4 * t2)))
    y = t * (_A1 + _A2 * t2 + t6 * (_A3 + _A4 * t2))
    return x, y


WORLD_W = 1000.0
_X_MAX = equal_earth(180, 0)[0]
_Y_TOP = equal_earth(0, 84)[1]      # crop: nothing but ice above
_Y_BOTTOM = equal_earth(0, -58)[1]  # crop: drops Antarctica
_K = WORLD_W / (2 * _X_MAX)
WORLD_H = round((_Y_TOP - _Y_BOTTOM) * _K, 1)


def _project(lon: float, lat: float) -> tuple[float, float]:
    x, y = equal_earth(max(-180.0, min(180.0, lon)), lat)
    return (x + _X_MAX) * _K, (_Y_TOP - y) * _K


def _clip_lon(ring: Ring, limit: float, keep_below: bool) -> Ring:
    """Sutherland-Hodgman clip of a lon/lat ring against the meridian ``limit``."""
    def inside(p):
        return p[0] <= limit if keep_below else p[0] >= limit

    out: Ring = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if inside(a):
            out.append(a)
        if inside(a) != inside(b):
            t = (limit - a[0]) / (b[0] - a[0])
            out.append((limit, a[1] + t * (b[1] - a[1])))
    return out


def _split_antimeridian(poly: list[Ring]) -> list[list[Ring]]:
    """Polygons that straddle 180 degrees (Russia, Fiji, the Aleutians) are stored
    with longitudes that jump from +180 to -180. Unwrap them into one
    continuous shape, then cut it in two at the antimeridian."""
    def crosses(ring):
        return any(abs(a[0] - b[0]) > 180 for a, b in zip(ring, ring[1:] + ring[:1]))

    if not any(crosses(r) for r in poly):
        return [poly]
    unwrapped = [[(lon + 360 if lon < 0 else lon, lat) for lon, lat in ring] for ring in poly]
    east = [r for r in (_clip_lon(ring, 180.0, True) for ring in unwrapped) if len(r) >= 3]
    west = [
        [(lon - 360, lat) for lon, lat in r]
        for r in (_clip_lon(ring, 180.0, False) for ring in unwrapped)
        if len(r) >= 3
    ]
    return [p for p in (east, west) if p]


def _line(points: list[tuple[float, float]]) -> str:
    return "M" + "L".join(f"{round(x, 1):g},{round(y, 1):g}" for x, y in points)


# world-atlas leaves these without an ISO numeric id; give them stable keys.
WORLD_EXTRA_IDS = {"Kosovo": "XKX", "Somaliland": "SOL", "N. Cyprus": "CYN"}
WORLD_NAMES = {
    "COD": "DR Congo", "COG": "Republic of the Congo", "RUS": "Russia", "PRK": "North Korea", "LAO": "Laos",
    "FSM": "Micronesia", "VGB": "British Virgin Islands", "VIR": "U.S. Virgin Islands", "BRN": "Brunei",
    "SYR": "Syria", "TUR": "Turkey", "CIV": "Ivory Coast", "SXM": "Sint Maarten", "CZE": "Czechia",
}
WORLD_SKIP = {"Antarctica", "Siachen Glacier", "Indian Ocean Ter.", "Fr. S. Antarctic Lands"}


def build_world() -> dict:
    import pycountry

    topo = json.loads((GEO_DIR / "countries-50m.json").read_text())
    arcs = _decode_arcs(topo)
    regions = []
    for geom in topo["objects"]["countries"]["geometries"]:
        name = geom["properties"]["name"]
        if name in WORLD_SKIP:
            continue
        if geom.get("id") is not None:
            rec = pycountry.countries.get(numeric=str(geom["id"]).zfill(3))
            if rec is None:
                continue
            # Prefer the everyday name; fall back to Natural Earth's when the ISO
            # one is the inverted official form ("Congo, The Democratic Republic of the").
            iso_name = getattr(rec, "common_name", rec.name)
            rid, name = rec.alpha_3, WORLD_NAMES.get(rec.alpha_3) or (name if "," in iso_name else iso_name)
        elif name in WORLD_EXTRA_IDS:
            rid = WORLD_EXTRA_IDS[name]
        else:
            continue
        polys = [
            [[_project(lon, lat) for lon, lat in ring] for ring in part]
            for poly in _polygons(arcs, geom)
            for part in _split_antimeridian(poly)
        ]
        reg = _region(rid, name, polys, tol=0.45, min_area=0.6)
        if reg:
            regions.append(reg)
    # Natural Earth lists some dependencies separately under the parent's ISO
    # code (Ashmore and Cartier Islands carry Australia's). Fold them into one
    # region, keeping the name and label anchor of the larger piece.
    merged: dict[str, dict] = {}
    for reg in sorted(regions, key=lambda r: -r["r"]):
        if reg["id"] in merged:
            merged[reg["id"]]["d"] += reg["d"]
        else:
            merged[reg["id"]] = reg
    regions = sorted(merged.values(), key=lambda r: r["id"])

    lats = [y / 2 for y in range(-116, 169)]
    graticule = []
    for lon in range(-150, 180, 30):
        graticule.append(_line([_project(lon, lat) for lat in lats]))
    for lat in (-30, 0, 30, 60):
        graticule.append(_line([_project(lon, lat) for lon in range(-180, 181, 3)]))
    sphere = _line(
        [_project(-180, lat) for lat in lats] + [_project(180, lat) for lat in reversed(lats)]
    ) + "Z"

    return {
        "id": "world",
        "label": "World",
        "unit": "country",
        "viewBox": [0, 0, WORLD_W, WORLD_H],
        "boundary": "Natural Earth 1:50m admin-0 countries (via world-atlas), Equal Earth projection",
        "sphere": sphere,
        "graticule": "".join(graticule),
        "regions": regions,
    }


BUILDERS = {"us-states": build_us_states, "world": build_world}


def load(basemap_id: str) -> dict:
    return json.loads((OUT_DIR / f"{basemap_id}.json").read_text())


def build_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for bid, builder in BUILDERS.items():
        data = builder()
        path = OUT_DIR / f"{bid}.json"
        path.write_text(json.dumps(data, separators=(",", ":")))
        print(f"  {bid}: {len(data['regions'])} regions, {path.stat().st_size / 1024:.0f} KB -> {path.relative_to(ROOT)}")
