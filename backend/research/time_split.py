"""
time_split.py - DOES THE MODEL DEPEND ON WHICH DAYS IT LEARNED FROM? (reads only, saves no model)

Our storms are only 15-25 July 2024. Here the days are split in two halves:
  A) train on 15-20 July (all regions)  -> test on 21-25 July (western USA)
  B) train on 21-25 July (all regions)  -> test on 15-20 July (western USA)
If the AUC (how well burned cells are ranked above unburned ones; 0.5 = coin toss)
stays similar both ways, the model did not just memorise particular storm days.

STRICT mode (the hardest test): the training set has NEITHER the test region
NOR the test days. E.g. train on 15-20 July in all OTHER regions -> test on
21-25 July in the held region, and the other way round. Every region with
data is held out in turn.

Input:  results*/cells.csv (+ data*/ weather extras), same as calib.py
Output: results/time_split.json and a short print-out. model.json is NOT touched.
Run: python backend/research/time_split.py
"""
import json
import os
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import FEATS, REGIONS, fit
from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.calibrate import logit
from sleeping_fire import paths

HELD = "results_west"
SPLIT = "2024-07-21"   # first day of the second half


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
    allc = pd.concat([p.assign(region=d) for d, p in parts.items()], ignore_index=True)
    allc["d"] = allc["day"].astype(str).str[:10]
    early = allc["d"] < SPLIT
    out = {}
    for name, tr_mask in (("train_15-20_test_21-25", early), ("train_21-25_test_15-20", ~early)):
        tr = allc[tr_mask]
        te = allc[~tr_mask & (allc["region"] == HELD)].copy()
        q = tr[FEATS].quantile([0.01, 0.99])            # clamp like predict.py
        te[FEATS] = te[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
        row = {"train_cells": int(len(tr)), "test_cells": int(len(te))}
        for t in ("fire", "holdover"):
            y = te[t].values
            auc = roc_auc_score(y, logit(fit(tr, t), te)) if 0 < y.sum() < len(y) else float("nan")
            row[t] = {"train_fires": int(tr[t].sum()), "test_fires": int(y.sum()), "auc": round(float(auc), 4)}
        out[name] = row
        print(name, row)
    out["strict"] = {}
    for held in parts:
        for name, tr_mask in (("train_15-20_test_21-25", early), ("train_21-25_test_15-20", ~early)):
            tr = allc[tr_mask & (allc["region"] != held)]
            te = allc[~tr_mask & (allc["region"] == held)].copy()
            q = tr[FEATS].quantile([0.01, 0.99])
            te[FEATS] = te[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
            row = {"train_cells": int(len(tr)), "test_cells": int(len(te))}
            for t in ("fire", "holdover"):
                y = te[t].values
                auc = roc_auc_score(y, logit(fit(tr, t), te)) if 0 < y.sum() < len(y) and tr[t].sum() > 0 else float("nan")
                row[t] = {"test_fires": int(y.sum()), "auc": round(float(auc), 4)}
            out["strict"].setdefault(held, {})[name] = row
            print("strict", held, name, row["fire"], row["holdover"])
    os.makedirs("results", exist_ok=True)
    json.dump(out, open(paths.RESULTS / "time_split.json", "w"), indent=1)


if __name__ == "__main__":
    main()
