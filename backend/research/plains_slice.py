"""DOES THE MODEL KNOW THE PLAINS PART OF THE WEST? (СВІТ-76, for the GENIUS final)
What it does: for every western-US season region (west*), train on all OTHER trusted regions
  (leave-one-region-out, same pool as loro_all.py), score this region's cells, then split them
  into "plains" (east of -110 deg: eastern Montana, Wyoming, Colorado) and "mountains" (the rest).
  AUC of fire and of sleeping fire is computed for both parts, per season and pooled over all
  west seasons, with a 95% bootstrap interval of the difference plains - mountains
  (each part resampled on its own, 500 times).
  Gap outside the noise (interval does not cross 0) -> the plains need their own feature/weight.
Input:  results/regions/<region>/cells.csv (via loro_check.load).
Output: results/plains_slice.json. Does NOT touch the model.
Run: python backend/research/plains_slice.py

Чи модель бачить рівнинну частину заходу (на схід від −110°) так само добре, як гори.
"""
import json
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import fit
from sleeping_fire import paths
from loro_check import load, TARGETS
from loro_all import scores, split

OUT = paths.RESULTS / "plains_slice.json"
PLAINS_LON = -110.0
N_BOOT = 500


def safe_auc(y, s):
    return float(roc_auc_score(y, s)) if 0 < y.sum() < len(y) else None


def diff_ci(a, b, reps=N_BOOT, seed=0):
    """95% interval of AUC(a) - AUC(b); a, b = (labels, scores), resampled independently."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(reps):
        i = rng.integers(0, len(a[0]), len(a[0]))
        j = rng.integers(0, len(b[0]), len(b[0]))
        da, db = safe_auc(a[0][i], a[1][i]), safe_auc(b[0][j], b[1][j])
        if da is not None and db is not None:
            out.append(da - db)
    return [round(float(np.percentile(out, 2.5)), 3), round(float(np.percentile(out, 97.5)), 3)] if out else None


def compare(df, t):
    """AUC plains vs mountains for target t on already-scored cells."""
    pl, mo = df[df["lon"] > PLAINS_LON], df[df["lon"] <= PLAINS_LON]
    a = (pl[t].values, pl["s_" + t].values)
    b = (mo[t].values, mo["s_" + t].values)
    row = {"plains_cells": len(pl), "plains_pos": int(a[0].sum()),
           "mount_cells": len(mo), "mount_pos": int(b[0].sum()),
           "plains_auc": safe_auc(*a), "mount_auc": safe_auc(*b)}
    if row["plains_auc"] is not None and row["mount_auc"] is not None:
        row["diff_ci95"] = diff_ci(a, b)
    return row


def score_west(pool):
    """Leave-one-region-out scores for every west* region, one frame."""
    frames = []
    for test in [d for d in pool if d.startswith("results_west")]:
        train = [d for d in pool if d != test]
        df = pd.concat([pool[d] for d in train], ignore_index=True)
        t_df = pool[test].copy()
        for t in TARGETS:
            t_df["s_" + t] = scores(fit(df, t), t_df)
        t_df["region"] = test[8:]
        frames.append(t_df)
    return pd.concat(frames, ignore_index=True)


def main():
    parts, weight = load()
    pool, _ = split(parts, weight)
    cells = score_west(pool)
    out = {"plains_lon": PLAINS_LON, "n_boot": N_BOOT, "seasons": {}, "pooled": {}}
    for r, g in cells.groupby("region"):
        out["seasons"][r] = {t: compare(g, t) for t in TARGETS}
        print(r, out["seasons"][r], flush=True)
    out["pooled"] = {t: compare(cells, t) for t in TARGETS}
    print("pooled", out["pooled"])
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("записано", OUT)


if __name__ == "__main__":
    main()
