"""WHY ARE THE WESTERN MOUNTAINS WEAK IN 2021 AND 2023? (СВІТ-78, for the GENIUS final)
What it does: СВІТ-76 found sleeping-fire AUC in the mountains of the West (west of -110 deg)
  only 0.565 (2021) and 0.520 (2023), but 0.793 in 2022. For the mountain cells of west_2021,
  west_2022 and west_2023 it compares two possible reasons:
  1. Different weather/sleepers: per feature, the median in sleeping cells vs all other cells
     and the single-feature AUC (how well this one feature alone separates sleepers),
     with a 95% bootstrap interval.
  2. Label noise: share of sleeping fires (delay >= 24 h) that would still find a strike by
     chance if all strike dates are moved +-7 days (same method as late_label_noise.py).
  A feature whose single AUC flips side or collapses only in the weak seasons -> other weather;
  a much higher chance share in the weak seasons -> noisy labels.
Input:  results/regions/<region>/cells.csv, fires_matched.csv, data/<region>/flashes.csv.
Output: results/mountain_seasons.json. Does NOT touch the model.
Run: python backend/research/mountain_seasons.py

Чому в горах заходу 2021 і 2023 модель майже навмання ловить сплячі пожежі: інша погода чи шум міток.
"""
import json
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.config import HOLDOVER_HOURS
from sleeping_fire import paths
from late_label_noise import region_table, chance_share

OUT = paths.RESULTS / "mountain_seasons.json"
SEASONS = ("west_2021", "west_2022", "west_2023")
MOUNT_LON = -110.0
FEATURES = ("elev_m", "relief_m", "rain_storm_mm", "soil_before", "rhmin_after",
            "vpd_after", "tmax_after", "log_flashes")
BOOT = 300
RNG = np.random.default_rng(78)


def ci(vals):
    vals = [v for v in vals if v is not None and not np.isnan(v)]
    return [round(float(np.percentile(vals, 2.5)), 3), round(float(np.percentile(vals, 97.5)), 3)]


def single_auc(y, x):
    return float(roc_auc_score(y, x)) if 0 < y.sum() < len(y) else np.nan


def feature_row(cells, f):
    y, x = cells.holdover.values, cells[f].values
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    boot = []
    for _ in range(BOOT):
        i = np.r_[RNG.choice(pos, len(pos)), RNG.choice(neg, len(neg))]
        boot.append(single_auc(y[i], x[i]))
    return {"median_sleep": round(float(np.median(x[pos])), 3),
            "median_other": round(float(np.median(x[neg])), 3),
            "auc": round(single_auc(y, x), 3), "auc_ci95": ci(boot)}


def mountain_cells(region):
    c = pd.read_csv(paths.results_dir(region) / "cells.csv", usecols=["lon", "holdover", *FEATURES])
    return c[c.lon <= MOUNT_LON].dropna()


def noise_row(region):
    fires = region_table(region)
    fires = fires[fires.lon <= MOUNT_LON]
    lo, hi = HOLDOVER_HOURS, 7 * 24
    boot = [chance_share(fires.iloc[RNG.integers(0, len(fires), len(fires))], lo, hi) for _ in range(BOOT)]
    return {"sleeping_fires": int(((fires.delay >= lo) & (fires.delay < hi)).sum()),
            "chance_share": round(float(chance_share(fires, lo, hi)), 3), "chance_share_ci95": ci(boot)}


def season_row(region):
    cells = mountain_cells(region)
    return {"cells": int(len(cells)), "sleeping_cells": int(cells.holdover.sum()),
            "features": {f: feature_row(cells, f) for f in FEATURES},
            "label_noise": noise_row(region)}


def main():
    out = {"what": "mountain cells (lon <= -110) of west_2021/2022/2023: feature separation of sleepers and label noise",
           "seasons": {}}
    for r in SEASONS:
        out["seasons"][r] = season_row(r)
        print(r, json.dumps(out["seasons"][r], ensure_ascii=False), flush=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("записано", OUT)


if __name__ == "__main__":
    main()
