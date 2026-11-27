"""Unit test for zones.build() on small made-up cells (no real data, no network).

Why: zones.py turns risk numbers into the coloured areas on the map. This test
feeds it a picture where we KNOW the right answer, so anyone (the GENIUS jury
too) can see that the drawing step does what it says.

Made-up world (cells are 0.1 deg, ratio = sleeping-fire chance / region base):
  - land, Nevada: a 2 x 2 deg square of LOW risk (ratio 0.5)
    with a 0.4 x 0.4 deg HIGH-risk spot in the middle (ratio 10);
  - sea, Pacific: a 0.5 x 0.5 deg block of HIGH risk (ratio 10).
Expected:
  1. at least one zone; every spot cell is in a zone (edges are blurred) and
     the middle of the spot gets the top map level (x8);
  2. no zone in the sea (sea cells keep level 0) - the sea does not burn;
  3. low-risk cells far from the spot keep level 0;
  4. zone area is sensible: the top-level zone is 0.3x .. 3x the spot area,
     and all zones together are at most 3x the spot area;
  5. a world with only low risk gives no zones at all.
zones.py itself is not changed.
Input:  no region data (the made-up world above)
Output: "zone build OK ..." or the failed checks
Exit code: 0 if all checks pass, 1 otherwise.
Run: python backend/tests/test_zone_build.py
"""
import sys
import numpy as np
import pandas as pd
from sleeping_fire.map import zones


def cell(cx, cy, ratio):
    """One cell given by its lower-left corner in tenths of a degree."""
    lon, lat = cx / 10 + .05, cy / 10 + .05  # centre, as zones.load_cells makes it
    return dict(cx=cx, cy=cy, lon=lon, lat=lat, ratio=ratio, hold=ratio * 0.003, fire=0.01, n=3,
                rain=0.5, tmax=32.0, elev=1500, last="2024-07-20T00:00", trained=True, weather=True)


def world(spot_ratio=10.0, sea_ratio=10.0):
    rows, kind = [], []
    for cx in range(-1170, -1150):          # land: lon -117 .. -115
        for cy in range(390, 410):          # lat 39 .. 41
            spot = -1162 <= cx < -1158 and 398 <= cy < 402
            rows.append(cell(cx, cy, spot_ratio if spot else 0.5))
            kind.append("spot" if spot else "low")
    for cx in range(-1275, -1270):          # sea: lon -127.5 .. -127
        for cy in range(400, 405):
            rows.append(cell(cx, cy, sea_ratio))
            kind.append("sea")
    return pd.DataFrame(rows), np.array(kind)


def main():
    fails = []
    cells, kind = world()
    zs, level = zones.build(cells)
    top = max(zones.LEVELS)
    spot_km2 = 0.4 * 111.32 * np.cos(np.radians(40)) * 0.4 * 110.57

    print(f"zones: {len(zs)}, levels {sorted({z['properties']['level'] for z in zs})}")
    if not zs:
        fails.append("no zone over the high-risk spot")
    lv_spot = level[kind == "spot"]
    print(f"spot cells: min level {lv_spot.min():.0f}, max {lv_spot.max():.0f}")
    if not (lv_spot >= zones.LEVELS[0]).all():   # edge cells are blurred, but stay in a zone
        fails.append(f"spot cells level {lv_spot.min():.0f} < {zones.LEVELS[0]}")
    core = (kind == "spot") & (np.abs(cells.lon + 116.0) < 0.1) & (np.abs(cells.lat - 40.0) < 0.1)
    if not (level[core] >= top).all():          # the middle of the spot is the top level
        fails.append(f"spot core level {level[core].min():.0f} < {top}")

    lv_sea = level[kind == "sea"]
    print(f"sea cells: max level {lv_sea.max():.0f}")
    if lv_sea.max() > 0:
        fails.append("zone drawn in the sea")
    if any(z["properties"]["peak"][1] < -120 for z in zs):
        fails.append("a zone peak is in the sea")

    far = (kind == "low") & ((np.abs(cells.lon + 116.0) > 0.5) | (np.abs(cells.lat - 40.0) > 0.5))
    print(f"far low-risk cells: max level {level[far].max():.0f}")
    if level[far].max() > 0:
        fails.append("zone over far low-risk cells")

    a_top = sum(z["properties"]["area_km2"] for z in zs if z["properties"]["level"] == top)
    a_low = sum(z["properties"]["area_km2"] for z in zs if z["properties"]["level"] == zones.LEVELS[0])
    print(f"area: spot {spot_km2:.0f} km2, top zone x{top} {a_top} km2, "
          f"lowest level x{zones.LEVELS[0]} {a_low} km2")
    if not 0.3 * spot_km2 <= a_top <= 3 * spot_km2:
        fails.append(f"top zone area {a_top} km2 not in 0.3x..3x of {spot_km2:.0f}")
    if not a_low <= 3 * spot_km2:
        fails.append(f"lowest-level zone area {a_low} km2 > 3x spot")

    calm, _ = world(spot_ratio=0.5, sea_ratio=0.5)
    zc, _ = zones.build(calm)
    print(f"low-risk-only world: {len(zc)} zones")
    if zc:
        fails.append(f"{len(zc)} zones in a low-risk-only world")

    if fails:
        print("FAIL: " + "; ".join(fails))
        sys.exit(1)
    print("zone build OK (made-up cells: spot -> zone, sea and low risk -> none)")


if __name__ == "__main__":
    main()
