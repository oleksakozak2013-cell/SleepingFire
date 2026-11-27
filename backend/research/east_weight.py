"""DOES EASTERN CANADA HELP OR HURT THE WEST? (read-only check, nothing is saved to model.json)
What it does: leave one western region out (west US, west Canada), train on the other
  regions with eastern Canada at weight 1 (as now), 0.5, 0.25 or 0 (left out), and
  compare the AUC on the held-out region. Same clamping as predict.py / calib.py.
Input:  results*/cells.csv.
Output: results/east_weight.json + printed table.
Run: python backend/research/east_weight.py
"""
import json
import os
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler
from sleeping_fire.model.train import FEATS, REGIONS
from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire import paths

EAST = "results_canada_east"
WEIGHTS = (1.0, 0.5, 0.25, 0.0)


def fit_w(df, target, w):
    # Same as train.fit, but every row has a weight (eastern Canada rows get w).
    sc = StandardScaler().fit(df[FEATS])
    lr = LogisticRegression(max_iter=2000).fit(sc.transform(df[FEATS]), df[target], sample_weight=w)
    return sc, lr


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
    report = {}
    for held in [d for d in parts if d != EAST]:
        for wt in WEIGHTS:
            names = [d for d in parts if d != held and (d != EAST or wt > 0)]
            train = pd.concat([parts[d] for d in names], ignore_index=True)
            w = np.concatenate([np.full(len(parts[d]), wt if d == EAST else 1.0) for d in names])
            q = train[FEATS].quantile([0.01, 0.99])
            test = parts[held].copy()
            test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
            row = {}
            for t in ("fire", "holdover"):
                sc, lr = fit_w(train, t, w)
                row[t] = round(float(roc_auc_score(test[t], lr.decision_function(sc.transform(test[FEATS])))), 4)
            report.setdefault(held, {})[str(wt)] = row
            print(held, "east weight", wt, row)
    os.makedirs("results", exist_ok=True)
    json.dump(report, open(paths.RESULTS / "east_weight.json", "w"), indent=1)


if __name__ == "__main__":
    main()
