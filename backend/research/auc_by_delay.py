"""DOES THE MODEL SEE LATE FIRES? AUC BY DAYS AFTER THE STRIKE (СВІТ-56, for the GENIUS final)
What it does: the same honest test as loro_all.py (train on all OTHER regions, score this one),
  then splits the burned cells by how long the fire slept after the last nearby strike:
  day 1 (< 24 h), days 2-3 (24-72 h) and day 4+ (>= 72 h). For each group: AUC = how well the
  model ranks those burned cells above cells with no fire, with a 95% bootstrap interval.
  A cell with several fires counts by its EARLIEST fire (so "day 4+" really means only late fires).
  Scores are turned into a percentile inside each region before pooling, so one region's
  higher average score cannot fake a good ranking in another.
Input:  results/regions/<region>/cells.csv and fires_matched.csv (database + season regions).
Output: results/auc_by_delay.json. Does NOT touch the model.
Run: python backend/research/auc_by_delay.py

Чи бачить модель пожежу, що спала 4 доби? AUC окремо для пожеж 1-го, 2-3-го і 4+ дня.
"""
import json
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import fit
from sleeping_fire.model.calibrate import boot_ci
from sleeping_fire.config import CELL_DEG
from sleeping_fire import paths
from loro_check import load, TARGETS
from loro_all import scores, split

OUT = paths.RESULTS / "auc_by_delay.json"
GROUPS = (("day_1", 0, 24), ("days_2_3", 24, 72), ("day_4_plus", 72, np.inf))


def first_delay(region):
    """Earliest fire delay (hours) per strike cell (cx, cy, day) of this region."""
    f = pd.read_csv(paths.results_dir(region) / "fires_matched.csv").dropna(subset=["strike", "delay_h"])
    f["cx"] = np.floor(f.lon / CELL_DEG).astype(int)
    f["cy"] = np.floor(f.lat / CELL_DEG).astype(int)
    f["day"] = pd.to_datetime(f.strike, utc=True).dt.floor("D")
    return f.groupby(["cx", "cy", "day"]).delay_h.min().reset_index()


def region_scores(test, pool, weight):
    """Leave-one-region-out percentile scores for both targets + the earliest fire delay."""
    train = [d for d in pool if d != test]
    df = pd.concat([pool[d] for d in train], ignore_index=True)
    w = np.concatenate([np.full(len(pool[d]), weight[d]) for d in train])
    t = pool[test].copy()
    t["day"] = pd.to_datetime(t.day, utc=True)
    for target in TARGETS:
        t["p_" + target] = pd.Series(scores(fit(df, target, w=w), t)).rank(pct=True).values
    t = t.merge(first_delay(test), on=["cx", "cy", "day"], how="left")
    t["region"] = test[8:]
    return t[["region", "fire", "delay_h"] + ["p_" + x for x in TARGETS]]


def group_row(all_cells, lo, hi):
    """AUC of fire cells whose earliest delay is in [lo, hi) against all no-fire cells."""
    pos = all_cells[(all_cells.fire == 1) & (all_cells.delay_h >= lo) & (all_cells.delay_h < hi)]
    neg = all_cells[all_cells.fire == 0]
    both = pd.concat([pos, neg])
    y = np.r_[np.ones(len(pos)), np.zeros(len(neg))]
    row = {"fires": len(pos), "regions": pos.region.value_counts().to_dict()}
    for target in TARGETS:
        p = both["p_" + target].values
        row["auc_" + target + "_model"] = round(float(roc_auc_score(y, p)), 3)
        row["auc_" + target + "_model_ci95"] = boot_ci(y, p)
    return row


def main():
    parts, weight = load()
    pool, _ = split(parts, weight)
    cells = pd.concat([region_scores(r, pool, weight) for r in pool], ignore_index=True)
    out = {"what": "LORO AUC by delay after the last strike; percentile scores pooled over regions",
           "regions": sorted(c[8:] for c in pool), "no_fire_cells": int((cells.fire == 0).sum()),
           "fire_cells_without_delay": int(((cells.fire == 1) & cells.delay_h.isna()).sum()), "groups": {}}
    for name, lo, hi in GROUPS:
        out["groups"][name] = group_row(cells, lo, hi)
        print(name, {k: v for k, v in out["groups"][name].items() if k != "regions"}, flush=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("записано", OUT)


if __name__ == "__main__":
    main()
