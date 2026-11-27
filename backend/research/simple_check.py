"""
STEP — is a SIMPLER model just as good?

coef_boot.py (12.11) showed some weights are unstable (sign not sure):
elevation in both models, heat and VPD in the holdover model.
Here we drop them and check whether the model gets worse.

Input:  results*/cells.csv (same data and clamping as calib.py).
Output: results/simple_check.csv — AUC per region, "leave one region out"
        (train on the other regions, test on this one), full vs simple model.
Read-only: model.json is NOT touched, train.py is NOT changed.
Run: python backend/research/simple_check.py
"""
import os

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.train import FEATS, REGIONS
from sleeping_fire import paths

DROP = {"fire": ["elev_m"], "holdover": ["elev_m", "tmax_after", "vpd_after"]}


def fit_score(train, test, target, feats):
    # Same recipe as train.fit: standardise -> logistic regression; return z for test cells.
    sc = StandardScaler().fit(train[feats])
    lr = LogisticRegression(max_iter=2000).fit(sc.transform(train[feats]), train[target])
    return lr.decision_function(sc.transform(test[feats]))


parts = {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
         for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
missing = [f for fs in DROP.values() for f in fs if f not in FEATS]
assert not missing, f"unknown features {missing}"

rows = []
for held in parts:
    train = pd.concat([parts[d] for d in parts if d != held], ignore_index=True)
    q = train[FEATS].quantile([0.01, 0.99])          # clamp like predict.py
    test = parts[held].copy()
    test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
    for target, drop in DROP.items():
        y = test[target].values
        if not 0 < y.sum() < len(y):
            continue
        simple_feats = [f for f in FEATS if f not in drop]
        full = roc_auc_score(y, fit_score(train, test, target, FEATS))
        simple = roc_auc_score(y, fit_score(train, test, target, simple_feats))
        rows.append({"model": target, "region": held, "positives": int(y.sum()),
                     "auc_full": round(full, 4), "auc_simple": round(simple, 4),
                     "diff": round(simple - full, 4)})

out = pd.DataFrame(rows)
mean = out.groupby("model")[["auc_full", "auc_simple", "diff"]].mean().round(4).reset_index()
mean["region"] = "MEAN"
out = pd.concat([out, mean], ignore_index=True)
out.to_csv(paths.RESULTS / "simple_check.csv", index=False)
print(out.to_string(index=False))
for _, r in mean.iterrows():
    verdict = "simple is NOT worse -> drop " + ",".join(DROP[r.model]) if r["diff"] > -0.01 else "keep full model"
    print(r.model, verdict)
