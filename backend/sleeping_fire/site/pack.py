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
from datetime import datetime


def pack(ring):
    """Shrink one ring for the page: [step, x0, y0, dx1, dy1, ...] as integers.
    Units are 0.001 deg * step (step 1 near our region, 100 for the coarse rest of the world);
    each point after the first is stored as the difference from the previous one.
    The map unpacks it back in JS (unpack in MAP_JS). Same look, about half the bytes."""
    step = 100 if all(abs(c * 10 - round(c * 10)) < 1e-6 for p in ring for c in p) else 1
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
    def geom(g):
        if g["type"] == "Polygon":
            g["coordinates"] = [pack(r) for r in g["coordinates"]]
        else:
            g["coordinates"] = [[pack(r) for r in poly] for poly in g["coordinates"]]
        g["packed"] = 1
    for key in ([] if keep_raw else ["zones"]) + ["untested"]:
        for f in (part.get(key) or {}).get("features", []):
            geom(f["geometry"])
    cells = part.get("cells") or {}
    times = [c[6] for c in cells.values() if isinstance(c[6], str) and len(c[6]) == 16]
    if not keep_raw and times and len(times) == len(cells):   # "2024-07-17T03:40" -> minutes after the first one
        t0 = datetime.fromisoformat(min(times))
        for c in cells.values():
            c[6] = int((datetime.fromisoformat(c[6]) - t0).total_seconds() // 60)
        part["cells_t0"] = min(times)
    fl = part.get("flashes") or []
    if fl and all(len(p) == 2 for p in fl):    # order of points does not matter; sorted, the steps are small
        part["flashes"] = {"packed": pack(sorted(fl))}
    return part
