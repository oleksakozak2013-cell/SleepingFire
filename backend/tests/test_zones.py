"""Guard against silent breakage of zone ranking (read-only, no network).

Uses the same leave-one-region-out predictions as zone_threshold.py and
zone_threshold_region.py, then checks for the western US, for the "simple" sleeping-fire model the map draws:
  1. zone "sleeping-fire chance >= 2x base" catches more fires than its area (lift > 1)
     for the sleeping-fire target (zone_threshold.py rule);
  2. the same for the any-fire target (zone_threshold_region.py judges both);
  3. what the map actually draws: the LOWEST map level (zones.LEVELS[0], x2 since 13.11)
     counted from the region's OWN base (own_base.json) covers <= 40 % of struck cells
     and catches > 2x more sleeping fires than its area; warns if own_base.json is older
     than results_west/cells.csv (rerun python -m sleeping_fire base-rate);
  4. "top 15 % riskiest cells per day" covers 15 % +- 1 of struck cells
     (top_share_day in zone_threshold_region.py), and so does the whole-period version.
Input:  results*/cells.csv, own_base.json
Output: "zones OK ..." or "FAIL: ..."
Exit code: 0 if all checks pass, 1 otherwise.
Run: python backend/tests/test_zones.py
"""
import os
import sys
import pandas as pd
from sleeping_fire.map import zones
from research.zone_threshold import loo, BASE
from sleeping_fire import paths

REGION = "results_west"  # western US


def main():
    parts, P, ys = loo()
    if REGION not in parts:
        print(f"FAIL: region {REGION} not found in {list(parts)}")
        sys.exit(1)
    p = P[REGION]["simple"]  # the sleeping-fire model the map draws (since 13.11)
    day = parts[REGION]["day"].values
    fails, info = [], []

    inz = p >= 2 * BASE
    area = inz.mean()
    for target in ("holdover", "fire"):
        y = ys[target][REGION]
        lift = (y[inz].sum() / y.sum()) / area if area and y.sum() else float("nan")
        print(f"x2 zone, target {target}: area {area:.3f}, lift {lift:.2f}")
        info.append(f"lift {target} {lift:.2f}")
        if not lift > 1:
            fails.append(f"lift {target} = {lift:.2f} <= 1")

    # what the map draws: lowest level from the region's OWN base (zones.py, own_base.json)
    key = REGION[len("results_"):]
    cells = paths.results_dir(REGION) / "cells.csv"
    if not os.path.exists(paths.OWN_BASE):
        fails.append("own_base.json missing (run python -m sleeping_fire base-rate)")
    else:
        if os.path.exists(cells) and os.path.getmtime(paths.OWN_BASE) < os.path.getmtime(cells):
            print("WARNING: own_base.json is older than %s - rerun python -m sleeping_fire base-rate" % cells)
        own = zones.OWN.get(key)
        if own is None:
            fails.append(f"own_base.json has no '{key}'")
        else:
            lv = zones.LEVELS[0]
            inz = p >= lv * own
            a = inz.mean()
            y = ys["holdover"][REGION]
            lift = (y[inz].sum() / y.sum()) / a if a and y.sum() else float("nan")
            print(f"map x{lv} from own base {own}: area {a:.3f}, lift {lift:.2f}")
            info.append(f"map x{lv} own area {a:.2f} lift {lift:.2f}")
            if not a <= 0.40:
                fails.append(f"map x{lv} own-base area {a:.2f} > 0.40")
            if not lift > 2:
                fails.append(f"map x{lv} own-base lift {lift:.2f} <= 2")

    share_day = pd.Series(p).groupby(day).rank(ascending=False, pct=True).values
    share_all = pd.Series(p).rank(ascending=False, pct=True).values
    for name, share in (("day", share_day), ("period", share_all)):
        a = (share <= 0.15).mean() * 100
        print(f"top 15 % per {name}: area {a:.2f} %")
        info.append(f"top15 {name} {a:.1f}%")
        if abs(a - 15) > 1:
            fails.append(f"top 15 % per {name} covers {a:.2f} %")

    if fails:
        print("FAIL: " + "; ".join(fails))
        sys.exit(1)
    print("zones OK (western US, x2 area %.2f): " % area + ", ".join(info))


if __name__ == "__main__":
    main()
