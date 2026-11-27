"""Is the logistic regression over- or under-regularised?

Leave-one-region-out check (train on all other regions, test on the unseen one)
for several regularisation strengths C (sklearn default C=1 is what train.py uses).
Small C = stronger pull of weights to zero (simpler model), big C = weaker.
Only READS data; model.json is never touched.
Input:  results*/cells.csv (+ data*/ weather extras)
Output: results/reg_sweep.csv (region, target, C, auc).
Run: python backend/research/reg_sweep.py
"""
import os, sys
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler
from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.train import FEATS, FEATS_FOR, REGIONS

CS = [0.01, 0.1, 1.0, 10.0]


def loro_auc(parts, held, target, C):
    train = pd.concat([p for d, p in parts.items() if d != held], ignore_index=True)
    feats = FEATS_FOR[target]
    sc = StandardScaler().fit(train[feats])
    lr = LogisticRegression(C=C, max_iter=5000).fit(sc.transform(train[feats]), train[target])
    test = parts[held]
    return float(roc_auc_score(test[target], lr.decision_function(sc.transform(test[feats]))))


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
    rows = []
    for held in parts:
        for t in ("fire", "holdover"):
            for C in CS:
                rows.append({"region": held[8:], "target": t, "C": C, "auc": round(loro_auc(parts, held, t, C), 4)})
    out = pd.DataFrame(rows)
    os.makedirs("results", exist_ok=True)
    out.to_csv(paths.RESULTS / "reg_sweep.csv", index=False)
    table = out.pivot_table(index=["target", "region"], columns="C", values="auc")
    print(table.to_string())
    # Verdict: does some C beat C=1 by >= 0.01 in >= 2 regions for BOTH targets?
    for t in ("fire", "holdover"):
        tt = table.loc[t]
        for C in CS:
            if C == 1.0:
                continue
            wins = int(((tt[C] - tt[1.0]) >= 0.01).sum())
            print(f"{t}: C={C} better than C=1 by >=0.01 in {wins} regions; mean diff {round(float((tt[C] - tt[1.0]).mean()), 4)}")


if __name__ == "__main__":
    main()
