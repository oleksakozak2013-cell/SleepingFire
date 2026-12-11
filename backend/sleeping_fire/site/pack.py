"""SHRINKING MAP DATA FOR THE PHONE

What: three small tools that make the map page light enough for a phone on mobile data.
  pack(ring)     - a line of [lon, lat] points -> [step, x0, y0, dx1, dy1, ...] integers.
  simplify(pts)  - Douglas-Peucker: drop points that do not change the drawn shape.
  slim(part)     - applies pack() to the zones, untested zones and flashes of one data set.
Why this way: coordinates as text are long ("-121.4573,"), but neighbouring points are close,
  so small integer differences take 2-4 characters each. On the page js/unpack.js undoes it
  exactly (only rounding to 0.001 deg, ~100 m - far finer than a 20 km zone).
  Douglas-Peucker keeps every point that bends the line by more than eps degrees, so
  borders look the same at map zoom while long straight stretches cost almost nothing.
Input: Python lists of [lon, lat] points and map data dicts (no files)
Output: the same data packed small; used by site/map_data.py and site/build.py
Run: not run by itself
"""
import json
from datetime import datetime


def pack(ring, step=None):
    """Shrink one ring for the page: [step, x0, y0, dx1, dy1, ...] as integers.
    Units are 0.001 deg * step (step 1 near our region, 100 for the coarse rest of the world, 10 for flashes);
    each point after the first is stored as the difference from the previous one.
    The map unpacks it back in JS (unpack in MAP_JS). Same look, about half the bytes."""
    step = step or (100 if all(abs(c * 10 - round(c * 10)) < 1e-6 for p in ring for c in p) else 1)
    out, px, py = [step], 0, 0
    for x, y in ring:
        ix, iy = round(x * 1000 / step), round(y * 1000 / step)
        out += [ix - px, iy - py]
        px, py = ix, iy
    return out


def simplify(pts, eps):
    """Douglas-Peucker: drop points that lie closer than eps degrees to the line between kept ones."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    todo = [(0, len(pts) - 1)]
    while todo:
        i, j = todo.pop()
        (x1, y1), (x2, y2) = pts[i], pts[j]
        dx, dy = x2 - x1, y2 - y1
        L = (dx * dx + dy * dy) ** 0.5
        best, bk = 0.0, -1
        for k in range(i + 1, j):
            x, y = pts[k]
            d = abs(dy * (x - x1) - dx * (y - y1)) / L if L else ((x - x1) ** 2 + (y - y1) ** 2) ** 0.5
            if d > best:
                best, bk = d, k
        if best > eps:
            keep[bk] = True
            todo += [(i, bk), (bk, j)]
    return [p for p, f in zip(pts, keep) if f]


def slim(part, keep_raw=False):
    """Make one map data set (demo or live) lighter for the phone (SVIT-110): zone outlines and
    flashes become pack() lists, unpacked in the page by unpackData (js/unpack.js).
    keep_raw: leave zones as plain GeoJSON - caught_chance.py reads live zones back from old pages."""
    def ring(r):   # SVIT-113: drop points that move the outline < ZONE_EPS (~300 m; a zone is >= 10 km)
        s = simplify(r, ZONE_EPS)
        return pack(s if len(s) >= 4 else r)

    def geom(g):
        if g["type"] == "Polygon":
            g["coordinates"] = [ring(r) for r in g["coordinates"]]
        else:
            g["coordinates"] = [[ring(r) for r in poly] for poly in g["coordinates"]]
        g["packed"] = 1
    for key in ([] if keep_raw else ["zones"]) + ["untested"]:
        for f in (part.get(key) or {}).get("features", []):
            geom(f["geometry"])
        if part.get(key):
            columns(part[key])
    cells = part.get("cells") or {}
    times = [c[6] for c in cells.values() if isinstance(c[6], str) and len(c[6]) == 16]
    if not keep_raw and times and len(times) == len(cells):   # "2024-07-17T03:40" -> minutes after the first one
        t0 = datetime.fromisoformat(min(times))
        for c in cells.values():
            c[6] = int((datetime.fromisoformat(c[6]) - t0).total_seconds() // 60)
        part["cells_t0"] = min(times)
    fl = part.get("flashes") or []
    if fl and all(len(p) == 2 for p in fl):    # order of points does not matter; sorted, the steps are small
        # SVIT-113: GLM sees a flash in an ~8 km pixel, so 0.01 deg (~1 km) loses nothing real
        part["flashes"] = {"packed": pack(sorted([round(x, 2), round(y, 2)] for x, y in fl), 10)}
    if not keep_raw:
        pack_cells(part)
    return part


ZONE_EPS = 0.003   # deg, ~300 m: under one screen pixel up to zoom 8 (where goZone stops)


def columns(fc):
    """Zone properties as a table (SVIT-113): the same ~25 key names were written in every zone.
    features -> {"k": keys, "v": [one column per key, see shortest()], "g": [geometry...]};
    js/unpack.js rebuilds them.
    Only when every feature has the same keys in the same order, so nothing comes back changed."""
    feats = fc.get("features")
    if not isinstance(feats, list) or not feats:
        return
    keys = list(feats[0].get("properties", {}))
    if any(set(f) != {"type", "geometry", "properties"} or list(f["properties"]) != keys for f in feats):
        return
    cols = []
    for k in keys:
        col = [f["properties"][k] for f in feats]
        same = all(type(v) is type(col[0]) and v == col[0] for v in col)
        cols.append({"c": col[0]} if same else shortest(col))
    fc["features"] = {"k": keys, "v": cols, "g": [f["geometry"] for f in feats]}


def pack_cells(part):
    """Cells "lon10,lat10" -> [values] as columns (SVIT-113): keys sorted and stored as small
    differences, each value column as a list, a column with one value for all cells as {"c": value}.
    js/unpack.js rebuilds the same dict. Skipped if a key or a row does not fit the pattern."""
    cells = part.get("cells")
    if not isinstance(cells, dict) or not cells:
        return
    try:
        pts = {k: tuple(int(v) for v in k.split(",")) for k in cells}
    except ValueError:
        return
    rows = list(cells.values())
    n = len(rows[0]) if isinstance(rows[0], list) else -1
    if any(f"{x},{y}" != k for k, (x, y) in pts.items()) or any(not isinstance(r, list) or len(r) != n for r in rows):
        return
    order = sorted(cells, key=lambda k: pts[k])
    flat, px, py = [], 0, 0
    for k in order:
        x, y = pts[k]
        flat += [x - px, y - py]
        px, py = x, y
    cols = []
    for j in range(n):
        col = [cells[k][j] for k in order]
        same = all(type(v) is type(col[0]) and v == col[0] for v in col)
        cols.append({"c": col[0]} if same else shortest(col))
    part["cells"] = {"packed": {"k": flat, "v": cols}}


def shortest(col):
    """One value column in its shortest exact form: the list itself, or numbers times s (1, 10, 100)
    as integers {"s", "i"}, or those integers as steps from the previous cell {"s", "d"}
    (neighbour cells have close heights and temperatures). js/unpack.js divides back by s."""
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in col):
        return col
    s = next((s for s in (1, 10, 100) if all(abs(v * s - round(v * s)) < 1e-6 for v in col)), None)
    if s is None:
        return col
    iv = [round(v * s) for v in col]
    steps = [iv[0]] + [b - a for a, b in zip(iv, iv[1:])]
    forms = [col, {"s": s, "i": iv}, {"s": s, "d": steps}]
    return min(forms, key=lambda f: len(json.dumps(f, separators=(",", ":"))))
