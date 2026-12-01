"""DOES THE MODEL CATCH BIG FIRES? AUC FOR SMALL AND LARGE FIRES (СВІТ-60, for the GENIUS final)
What it does: the same honest test as auc_by_delay.py (train on all OTHER regions, score this one),
  then splits the burned cells by the size of the fire: small (< 10 ha) and large (>= 10 ha).
  A cell with several fires counts by its LARGEST fire. For each group: AUC = how well the model
  ranks those burned cells above cells with no fire, with a 95% bootstrap interval.
  10 ha (24.71 acres) is used instead of the median: the median fire is only ~0.2 acres
  (most fires are caught tiny), so 10 ha splits off the fires that really grew.
Input:  results/regions/<region>/cells.csv and fires_matched.csv (column `acres`).
Output: results/auc_by_size.json. Does NOT touch the model.
Run: python backend/research/auc_by_size.py

Чи бачить модель великі пожежі? AUC окремо для малих (< 10 га) і великих (>= 10 га).
"""
import json
import numpy as np
import pandas as pd
from sleeping_fire.model.train import fit
from sleeping_fire.config import CELL_DEG
from sleeping_fire import paths
from loro_check import load, TARGETS
from loro_all import scores, split
from auc_by_delay import group_row

OUT = paths.RESULTS / "auc_by_size.json"
BIG_ACRES = 24.71  # 10 ha
GROUPS = (("small_under_10ha", 0, BIG_ACRES), ("large_10ha_plus", BIG_ACRES, np.inf))


def max_size(region):
    """Largest matched fire (acres) per strike cell (cx, cy, day) of this region."""
    f = pd.read_csv(paths.results_dir(region) / "fires_matched.csv").dropna(subset=["strike", "delay_h"])
    f["acres"] = pd.to_numeric(f.acres, errors="coerce")
    f["cx"] = np.floor(f.lon / CELL_DEG).astype(int)
    f["cy"] = np.floor(f.lat / CELL_DEG).astype(int)
    f["day"] = pd.to_datetime(f.strike, utc=True).dt.floor("D")
    return f.groupby(["cx", "cy", "day"]).acres.max().reset_index()


def region_scores(test, pool, weight):
    """Leave-one-region-out percentile scores for both targets + the largest fire in the cell."""
    train = [d for d in pool if d != test]
    df = pd.concat([pool[d] for d in train], ignore_index=True)
    w = np.concatenate([np.full(len(pool[d]), weight[d]) for d in train])
    t = pool[test].copy()
    t["day"] = pd.to_datetime(t.day, utc=True)
    for target in TARGETS:
        t["p_" + target] = pd.Series(scores(fit(df, target, w=w), t)).rank(pct=True).values
    t = t.merge(max_size(test), on=["cx", "cy", "day"], how="left")
    t["region"] = test[8:]
    # group_row splits on delay_h; here the split column is the fire size
    t["delay_h"] = t.acres
    return t[["region", "fire", "delay_h"] + ["p_" + x for x in TARGETS]]


def main():
    parts, weight = load()
    pool, _ = split(parts, weight)
    cells = pd.concat([region_scores(r, pool, weight) for r in pool], ignore_index=True)
    out = {"what": "LORO AUC by fire size (largest fire in the cell); percentile scores pooled over regions",
           "threshold_acres": BIG_ACRES, "threshold_ha": 10,
           "regions": sorted(c[8:] for c in pool), "no_fire_cells": int((cells.fire == 0).sum()),
           "fire_cells_without_size": int(((cells.fire == 1) & cells.delay_h.isna()).sum()), "groups": {}}
    for name, lo, hi in GROUPS:
        out["groups"][name] = group_row(cells, lo, hi)
        print(name, {k: v for k, v in out["groups"][name].items() if k != "regions"}, flush=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("записано", OUT)


if __name__ == "__main__":
    main()
