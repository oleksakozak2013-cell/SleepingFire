"""LAND MASK - THE SEA DOES NOT BURN (English summary for the GENIUS final)
What: GOES-18 also sees lightning over the ocean, but the model does not know that.
  Keeps only cells that are at least a quarter land (Natural Earth 1:50M country outlines,
  the same as on the map).
Input: results/forecast/risk.json, results/forecast/demo.json
Output: the same files without sea cells
Run: python -m sleeping_fire land

Маска суходолу: море не горить.

GOES-18 бачить блискавки й над океаном, а модель про це не знає — вона рахує шанс для будь-якої
клітинки. Тому перед мапою лишаємо лише клітинки, де хоч чверть площі — суходіл
(контури країн Natural Earth 1:50 млн, ті самі, що на мапі).
Запуск: python -m sleeping_fire land  →  прибирає морські клітинки з уже готових risk.json і demo.json
"""
import json, os
import sys
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
from matplotlib.path import Path

REGION = (-130.0, 31.0, -103.0, 55.0)
_paths = None


def land_paths():
    """Усі кільця суходолу поруч із регіоном як matplotlib Path (швидка перевірка «точка всередині»)."""
    global _paths
    if _paths is None:
        W, S, E, N = REGION
        gj = json.load(open(paths.COMMON / "ne_50m_admin_0_countries.geojson", encoding="utf-8"))
        _paths = []
        for f in gj["features"]:
            g = f["geometry"]
            polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            for poly in polys:
                ring = np.array(poly[0])           # зовнішній контур; дірок (озер) у цьому наборі майже немає
                if ring[:, 0].max() > W - 2 and ring[:, 0].min() < E + 2 and ring[:, 1].max() > S - 2 and ring[:, 1].min() < N + 2:
                    _paths.append(Path(ring))
    return _paths


OFFS = [(a, b) for a in (.1, .3, .5, .7, .9) for b in (.1, .3, .5, .7, .9)]


def on_land(lons, lats):
    """Векторно: які точки на суходолі (для десятків тисяч клітинок за секунди)."""
    pts = np.c_[lons, lats]
    on = np.zeros(len(pts), bool)
    for p in land_paths():
        bb = p.get_extents()
        near = (pts[:, 0] >= bb.x0) & (pts[:, 0] <= bb.x1) & (pts[:, 1] >= bb.y0) & (pts[:, 1] <= bb.y1)
        if near.any():
            on[near] |= p.contains_points(pts[near])
    return on


def land_share(lon, lat, size=0.1):
    """Частка клітинки (лівий нижній кут lon, lat), що лежить на суходолі: 25 точок сіткою 5×5."""
    pts = np.array([[lon + ox * size, lat + oy * size] for ox, oy in OFFS])
    on = np.zeros(len(pts), bool)
    for p in land_paths():
        on |= p.contains_points(pts)
    return on.mean()


def is_land(lon, lat, size=0.1, need=0.25):
    return land_share(lon, lat, size) >= need


def clean(path):
    if not os.path.exists(path):
        return
    gj = json.load(open(path))
    before = len(gj["features"])
    gj["features"] = [f for f in gj["features"] if is_land(*f["geometry"]["coordinates"][0][0])]
    json.dump(gj, open(path, "w"), separators=(",", ":"))
    print(path, before, "→", len(gj["features"]), "клітинок (решта — море)")


def main():
    for p in (paths.RISK, paths.DEMO):
        clean(p)


if __name__ == "__main__":
    main()
