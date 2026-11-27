"""IS THE ZONE LIFT REAL OR LUCK? (read-only check)
What it does: takes the map zones exactly as zone_threshold_blur.py builds them
  (simple model, leave-one-region-out, blur, levels from the region's own base),
  then resamples STORM DAYS with replacement 1000 times. Days, not cells, because
  cells of one storm day are not independent (one storm makes many cells).
  For each resample: lift = caught / area at levels x2 and x4.
  Prints the 95% interval (2.5% .. 97.5%) of the lift per region.
  If the lower end is above 1, zones catch more than chance even in unlucky resamples.
Input:  results*/cells.csv (via zone_threshold.loo, cached), own_base.json (via zones.OWN)
Output: results/lift_boot.csv
Run: python backend/research/lift_boot.py
"""
import os
import numpy as np
import pandas as pd
from sleeping_fire.map import zones
from research.zone_threshold import loo, BASE
from research.zone_threshold_blur import map_levels
from sleeping_fire import paths

N_BOOT = 1000
LEVELS = (2, 4)


def boot_lift(days, inz, y, rng):
    """Lift for N_BOOT resamples of storm days. Per day sums make each resample fast."""
    d = pd.DataFrame(dict(day=days, cells=1, area=inz.astype(float), fires=y, caught=y * inz))
    per = d.groupby("day").sum()
    n = len(per)
    v = per.values  # columns: cells, area, fires, caught
    lifts = []
    for _ in range(N_BOOT):
        s = v[rng.integers(0, n, n)].sum(axis=0)
        cells, area, fires, caught = s
        if area == 0 or fires == 0:
            continue
        lifts.append((caught / fires) / (area / cells))
    return np.array(lifts)


def main():
    rng = np.random.default_rng(42)
    parts, P, ys = loo()
    rows = []
    for held, df in parts.items():
        y = ys["holdover"][held]
        hold = P[held]["simple"]
        base = zones.OWN.get(held[len("results_"):], BASE)
        lv, _ = map_levels(df, hold, base=base)
        for L in LEVELS:
            inz = lv >= L
            area = inz.mean()
            lift = (y[inz].sum() / y.sum()) / area if area and y.sum() else np.nan
            b = boot_lift(df.day.values, inz, y, rng)
            lo, hi = (np.percentile(b, [2.5, 97.5]) if len(b) else (np.nan, np.nan))
            rows.append(dict(region=held, level=L, days=df.day.nunique(), fires=int(y.sum()),
                             area=round(area, 4), lift=round(lift, 2), lo95=round(lo, 2), hi95=round(hi, 2),
                             share_above_1=round(float((b > 1).mean()), 3) if len(b) else np.nan,
                             resamples=len(b)))
    out = pd.DataFrame(rows)
    os.makedirs("results", exist_ok=True)
    out.to_csv(os.path.join(paths.RESULTS, "lift_boot.csv"), index=False)
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
