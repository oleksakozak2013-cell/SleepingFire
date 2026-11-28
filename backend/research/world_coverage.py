"""How much of the world's land does Sleeping Fire cover? One honest number for the jury.

Counts on a 0.5 degree grid (cells weighted by their real area, cos of latitude), land only:
  (a) "lightning seen" - land the GOES GLM sensors see (GOES-East 75.2W, GOES-West 137.2W;
      edge measured in results/glm_coverage.json: about 56 degrees of latitude, about 58 degrees
      of arc from the point under the satellite). Meteosat LI is not counted: no key yet.
  (b) "trained and checked" - land inside regions that passed leave-one-region-out
      (results/loro.json, fire AUC >= 0.6), cut to what GLM sees (config.glm_box).
  (c) "no check" - (a) minus (b): lightning is there, but the model was never tested there.
Forests: if data/common/forest_05.npz exists (backend/research/forest_grid.py), also the share
of the world's forests inside (a)/(b)/(c).
Input:  data/ne_50m_admin_0_countries.geojson, results/loro.json, results/glm_coverage.json
Output: results/world_coverage.json (shares of all land and of land without Antarctica)
Run:    python backend/research/world_coverage.py

Скільки суші світу покриває Сплячий вогонь: (а) де є блискавки GLM, (б) де модель навчена
й перевірена «залиш-один-регіон», (в) блискавки є, а перевірки немає. Ліси ще не рахуються.
"""
import json
import math
import os
import sys
from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
from matplotlib.path import Path

from sleeping_fire import config

HERE = str(paths.ROOT)
STEP = 0.5
GOES_LON = (-75.2, -137.2)   # GOES-East (16/19), GOES-West (17/18)
GLM_MAX_ARC = 58.0           # degrees of arc from the sub-satellite point (canada edge 56.2N)
GLM_MAX_LAT = 56.0           # measured flash_lat_max in results/glm_coverage.json
AUC_MIN = 0.6


def grid():
    lats = np.arange(-90 + STEP / 2, 90, STEP)
    lons = np.arange(-180 + STEP / 2, 180, STEP)
    lon, lat = np.meshgrid(lons, lats)
    return lon.ravel(), lat.ravel()


def land_mask(lon, lat):
    """True where the cell centre is inside a Natural Earth country outline."""
    gj = json.load(open(paths.COMMON / "ne_50m_admin_0_countries.geojson", encoding="utf-8"))
    pts = np.column_stack([lon, lat])
    land = np.zeros(len(lon), bool)
    for f in gj["features"]:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            ring = np.array(poly[0])
            x0, y0 = ring.min(0)
            x1, y1 = ring.max(0)
            near = ~land & (lon >= x0) & (lon <= x1) & (lat >= y0) & (lat <= y1)
            if near.any():
                land[near] |= Path(ring).contains_points(pts[near])
    return land


def glm_seen(lon, lat):
    """True where at least one GOES GLM sees the cell (central angle and latitude edge)."""
    seen = np.zeros(len(lon), bool)
    for slon in GOES_LON:
        c = np.cos(np.radians(lat)) * np.cos(np.radians(lon - slon))
        seen |= np.degrees(np.arccos(np.clip(c, -1, 1))) <= GLM_MAX_ARC
    return seen & (np.abs(lat) <= GLM_MAX_LAT)


def checked_regions():
    """Base regions (REGIONS keys) whose own or season row passed loro with fire AUC >= 0.6."""
    rows = json.load(open(os.path.join(paths.RESULTS, "loro.json"), encoding="utf-8"))["regions"]
    out = {}
    for name, r in rows.items():
        base = config.SEASONS[name][0] if name in config.SEASONS else name
        if base in config.REGIONS and r.get("fire", 0) >= AUC_MIN:
            out.setdefault(base, []).append(name)
    return out


def forest_shares(w, km2, seen, checked, nocheck):
    """Forest area of the world and its shares in (a)/(b)/(c); None if data/common/forest_05.npz is missing."""
    f_path = paths.COMMON / "forest_05.npz"
    if not f_path.exists():
        return None
    data = np.load(f_path)

    def layer(key):
        fw = data[key].ravel() * w   # same 360 x 720 grid, lat from 90S, lon from 180W
        total = fw.sum()

        def part(mask):
            return {"of_forests": round(float(fw[mask].sum() / total), 4),
                    "mkm2": round(float(fw[mask].sum() * km2 / 1e6), 2)}

        return {"world_mkm2": round(float(total * km2 / 1e6), 1),
                "lightning_seen": part(seen), "trained_checked": part(checked), "no_check": part(nocheck)}

    out = layer("forest")   # all LC100 forest (closed + open, classes 111-126)
    if "closed" in data.files:
        out["closed"] = layer("closed")   # closed forest only (>70 % trees), close to FAO's 40.6
    return out


def main():
    lon, lat = grid()
    w = np.cos(np.radians(lat))
    land = land_mask(lon, lat)
    seen = glm_seen(lon, lat) & land
    regs = checked_regions()
    checked = np.zeros(len(lon), bool)
    for base in regs:
        W, S, E, N = config.glm_box(base, config.REGIONS[base][0])
        checked |= (lon >= W) & (lon <= E) & (lat >= S) & (lat <= N)
    checked &= seen
    nocheck = seen & ~checked
    no_ant = land & (lat > -60)

    def share(mask, of):
        return round(float(w[mask & of].sum() / w[of].sum()), 4)

    km2 = 4 * math.pi * 6371.0 ** 2 / w.sum()   # area of one weight unit on the sphere
    forests = forest_shares(w, km2, seen, checked, nocheck)
    res = {
        "grid_deg": STEP,
        "land_mkm2": round(float(w[land].sum() * km2 / 1e6), 1),
        "checked_regions": regs,
        "lightning_seen": {"of_land": share(seen, land), "of_land_no_antarctica": share(seen, no_ant),
                           "mkm2": round(float(w[seen].sum() * km2 / 1e6), 2)},
        "trained_checked": {"of_land": share(checked, land), "of_land_no_antarctica": share(checked, no_ant),
                            "mkm2": round(float(w[checked].sum() * km2 / 1e6), 2)},
        "no_check": {"of_land": share(nocheck, land), "of_land_no_antarctica": share(nocheck, no_ant),
                     "mkm2": round(float(w[nocheck].sum() * km2 / 1e6), 2)},
        "forests": forests,
        "note": "GLM only (Meteosat LI not counted, no key); "
                + ("forests: Copernicus LC100 2019, classes 111-126" if forests else "no forest map yet"),
    }
    os.makedirs(str(paths.RESULTS), exist_ok=True)
    with open(os.path.join(paths.RESULTS, "world_coverage.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    for k in ("lightning_seen", "trained_checked", "no_check"):
        print(k, res[k])
    print("land, million km2:", res["land_mkm2"], "| checked:", regs)
    print("written results/world_coverage.json")


if __name__ == "__main__":
    main()
