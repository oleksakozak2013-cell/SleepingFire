"""DATA FOR THE HOME CANVAS AND THE MAP PAGE

What: prepares everything the pages draw: land and state borders (packed small), the outline
  of the Americas for the home animation, today's flashes over land, the regions where the
  model learned, and the "caught live" log (NASA fire inside one of our zones 1-12 days later).
Input: frontend/data/*.json (zones.py, fires_live.py), results/forecast/flashes.json,
  data/common/*.geojson (Natural Earth), results/lift_boot.csv
Output: Python lists and dicts that site/build.py puts into the pages as JSON
Run: not run by itself, site/build.py imports it
"""
import glob
import json
import os
import shutil
from datetime import datetime

from sleeping_fire import paths

D = str(paths.SITE_DATA)


REGION = (-130.0, 31.0, -103.0, 55.0)


def load(name, default=None):
    p = os.path.join(D, name)
    return json.load(open(p)) if os.path.exists(p) else default


def trains():
    """Рамки «де модель вчилась»: захід США + кожен регіон, для якого вже є клітинки (як у predict.py)."""
    from sleeping_fire.config import REGIONS, DIRS, glm_box
    from sleeping_fire.config import FIRMS_REGIONS, TRAIN_FIRMS
    boxes = [glm_box(k, v[0]) for k, v in REGIONS.items()
             if k == "west" or os.path.exists(paths.results_dir(DIRS[k][1]) / "cells.csv")]
    # СВІТ-6: satellite-labelled regions the model learned on too (Mexico and Central America)
    return boxes + [FIRMS_REGIONS[k][0] for k in TRAIN_FIRMS if (paths.results_dir(k) / "cells.csv").exists()]


def reversed_boxes():
    """Boxes of satellite regions where the model ranks fires backwards (СВІТ-101):
    `reversed` rows of results/accuracy_table.csv. The "untested" card warns there."""
    import csv
    from sleeping_fire.config import FIRMS_REGIONS
    path = paths.RESULTS / "accuracy_table.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        names = [r["region"] for r in csv.DictReader(f) if r.get("reversed") == "True"]
    return [FIRMS_REGIONS[k][0] for k in names if k in FIRMS_REGIONS]


def thin():
    """Region boxes in the same order zones.py uses (first matching box wins), with the number of
    sleeping fires behind them and whether the x2 lift is proven (lower 95% bound > 1, lift_boot.py).
    The map warns in a zone card when its region is not proven."""
    from sleeping_fire.config import REGIONS, glm_box
    from sleeping_fire.map.zones import ORDER
    f = os.path.join(paths.RESULTS, "lift_boot.csv")
    if not os.path.exists(f):
        return []
    import csv
    lb = {row["region"]: row for row in csv.DictReader(open(f, encoding="utf-8")) if row["level"] == "2"}
    out = []
    for r in ORDER:
        row = lb.get("results_" + r)
        if r in REGIONS and row:
            out.append([glm_box(r, REGIONS[r][0]), int(row["fires"]), float(row["lo95"]) > 1])
        elif r in REGIONS:
            out.append([glm_box(r, REGIONS[r][0]), None, True])   # no check yet: other warnings cover it
    # СВІТ-6: regions learned from satellite fire marks (Mexico): -1 = "satellite labels" warning
    from sleeping_fire.config import FIRMS_REGIONS, TRAIN_FIRMS
    out += [[FIRMS_REGIONS[k][0], -1, False] for k in TRAIN_FIRMS]
    return out


def basemap():
    """Суходіл і кордони штатів (Natural Earth) — без чужих тайлів, тільки наш регіон, округлено до ~100 м."""
    W, S, E, N = REGION
    def near(ring):
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        return max(xs) > W - 3 and min(xs) < E + 3 and max(ys) > S - 3 and min(ys) < N + 3
    def rnd(c):
        return [round(c[0], 3), round(c[1], 3)] if isinstance(c[0], (int, float)) else [rnd(x) for x in c]
    land, lines = [], []
    for f in json.load(open(paths.COMMON / "ne_50m_admin_0_countries.geojson", encoding="utf-8"))["features"]:
        g = f["geometry"]
        for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
            if near(poly[0]):
                land.append(rnd(poly))
            else:                               # решта світу — грубіше (0,1°), щоб сторінка була легкою
                rings = []
                for ring in poly:
                    r = []
                    for x, y in ring:
                        p = [round(x, 1), round(y, 1)]
                        if not r or p != r[-1]:
                            r.append(p)
                    r = simplify(r, 0.05)       # half the 0.1 deg step: same look, ~45% fewer bytes (SVIT-110)
                    if len(r) >= 4:
                        rings.append(r)
                if rings:
                    land.append(rings)
    for f in json.load(open(paths.COMMON / "ne_50m_admin_1_states_provinces_lines.geojson", encoding="utf-8"))["features"]:
        g = f["geometry"]
        for ln in (g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]):
            if near(ln):
                lines.append(rnd(ln))
    return {"land": [[pack(r) for r in poly] for poly in land], "lines": [pack(ln) for ln in lines]}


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


def americas():
    """Coarse outline of the Americas for the home canvas: 0.1 deg points, a point kept only if it is
    at least 0.3 deg from the previous one, packed with pack() (step 100). Small islands drop out."""
    land = []
    for f in json.load(open(paths.COMMON / "ne_50m_admin_0_countries.geojson", encoding="utf-8"))["features"]:
        g = f["geometry"]
        for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
            xs = [p[0] for p in poly[0]]; ys = [p[1] for p in poly[0]]
            if min(xs) < -170 or max(xs) > -10 or min(ys) < -60:
                continue
            r = []
            for x, y in poly[0]:
                if not r or abs(x - r[-1][0]) + abs(y - r[-1][1]) >= 0.3:
                    r.append([round(x, 1), round(y, 1)])
            if len(r) >= 6:
                land.append(pack(r))
    return land


def home_data(st):
    """Data for the home canvas: up to 700 of today's flashes over land, centres of live zones, counters."""
    fl = land_flashes()
    step = max(1, len(fl) // 700)
    zl = load("zones_live.json") or {}
    cz = []
    for f in zl.get("features", []):
        g = f["geometry"]
        ring = (g["coordinates"][0][0] if g["type"] == "MultiPolygon" else g["coordinates"][0])
        cz.append([round(sum(p[1] for p in ring) / len(ring), 2), round(sum(p[0] for p in ring) / len(ring), 2),
                   f["properties"].get("level", 1)])
    lv = st.get("live", {})
    return dict(land=americas(), fl=[[round(a, 2), round(b, 2)] for a, b in fl[::step][:700]], zones=cz,
                n=[lv.get("flashes", 0), len(cz), st.get("caught", {}).get("n", 0)],
                t=(lv.get("window_end") or "")[:16].replace("T", " "))


def land_flashes():
    """Блискавки наживо — лише над суходолом: над морем пожежі не буває, а точки в океані лише плутають."""
    if not os.path.exists(paths.FLASHES):
        return []
    import numpy as np
    from sleeping_fire.geo import land
    fl = np.array(json.load(open(paths.FLASHES)))
    if not len(fl):
        return []
    land.REGION, land._paths = (-180, -60, -20, 75), None
    return fl[land.on_land(fl[:, 1], fl[:, 0])].round(3).tolist()


def caught_live():
    """Спіймані наживо (Олекса 08.11: «це вже не про сплячі»): вогонь NASA, що з'явився в нашій зоні ризику
    через 1–12 діб після удару блискавки. Зони кожного дня зберігаємо в site/data/history/."""
    zl = load("zones_live.json")
    if zl and zl.get("features"):
        day = (zl.get("properties", {}).get("generated") or "")[:10]
        if day:
            os.makedirs(os.path.join(D, "history"), exist_ok=True)
            shutil.copy(os.path.join(D, "zones_live.json"), os.path.join(D, "history", f"zones_{day}.json"))
    act = load("active_live.json", [])

    def inside(x, y, ring):
        c = False
        for i in range(len(ring)):
            x1, y1 = ring[i]; x2, y2 = ring[i - 1]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c
    best = {}
    for fn in sorted(glob.glob(os.path.join(D, "history", "zones_*.json")))[-12:]:
        for f in json.load(open(fn)).get("features", []):
            p, g = f["properties"], f["geometry"]
            rings = [q[0] for q in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]])]
            last = datetime.fromisoformat(p["last"][:19])
            for a in act:
                if not any(inside(a[1], a[0], r) for r in rings):
                    continue
                h = (datetime.fromisoformat(a[4]) - last).total_seconds() / 3600
                if 24 <= h <= 12 * 24:
                    k = (a[0], a[1])
                    if k not in best or p["level"] > best[k][5]:
                        best[k] = [a[0], a[1], a[3], a[4], p["id"], p["level"], p["last"][:16], round(h)]
    # FIRMS дає лише останню добу — тож спійманих накопичуємо в журналі, інакше вчорашні зникають (09.11)
    logf = os.path.join(D, "caught_log.json")
    log = load("caught_log.json", [])
    seen = {(c[0], c[1], c[4]) for c in log}
    log += [c for c in best.values() if (c[0], c[1], c[4]) not in seen]
    json.dump(log, open(logf, "w"), separators=(",", ":"))
    print("caught live: сьогодні", len(best), "| у журналі", len(log))
    return log


def caught_stats(log):
    """Для головної: у скількох місцях спіймано вогонь, у скількох зонах, з якого дня, і скільки днів зон зібрано."""
    days = sorted(os.path.basename(f)[6:16] for f in glob.glob(os.path.join(D, "history", "zones_*.json")))
    from sleeping_fire.map.places import caught_places  # the log keeps every sighting, the site counts places
    return dict(n=caught_places(log), zones=len({c[4] for c in log}), since=days[0] if days else "", days=len(days),
                fast=min((c[7] for c in log), default=0))
