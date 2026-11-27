"""region_gap.py - why is the model weaker in eastern Canada?

Input:  results*/cells.csv (same data as train.py). Read only, nothing is trained.
Output: results/region_gap.csv - per region: number of cells, fire share,
        mean of every feature, and the AUC of each feature alone for "fire"
        inside that region (0.5 = useless). If a feature that works in the west
        is near 0.5 in the east, that is where the gap comes from.
Run: python backend/research/region_gap.py
"""
import os
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import FEATS, REGIONS
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire import paths


def main():
    rows = []
    for d in REGIONS:
        p = paths.results_dir(d) / "cells.csv"
        if not os.path.exists(p):
            continue
        df = add_extra(pd.read_csv(p), paths.data_dir(d)).dropna(subset=FEATS)
        row = {"region": d, "cells": len(df), "fires": int(df.fire.sum()),
               "fire_share_pct": round(100 * df.fire.mean(), 3),
               "sleeping_of_fires_pct": round(100 * df.holdover.sum() / max(df.fire.sum(), 1), 1),
               "lat_mean": round(df.lat.mean(), 1)}
        for f in FEATS:
            row[f"mean_{f}"] = round(df[f].mean(), 3)
            row[f"auc_{f}"] = round(roc_auc_score(df.fire, df[f]), 3) if df.fire.nunique() == 2 else None
        rows.append(row)
    out = pd.DataFrame(rows)
    out.to_csv(paths.RESULTS / "region_gap.csv", index=False)
    print(out.set_index("region").T.to_string())


if __name__ == "__main__":
    main()
