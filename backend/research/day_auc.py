"""
day_auc.py - IS THE MODEL STABLE FROM DAY TO DAY? (reads only, trains nothing it saves)

Same honest test as calib.py ("leave one region out"): the model is trained on the
OTHER regions and tested on the western USA. Then the western cells are split by the
day of the storm and the AUC (how well the model ranks burned cells above unburned
ones) is computed for each day separately. Days with fewer than 3 fires are skipped,
because an AUC from 1-2 fires is just noise.

Input:  results*/cells.csv (+ data*/ weather extras), same as calib.py
Output: results/day_auc.csv and a short print-out (min / median / max).
Run: python backend/research/day_auc.py
"""
import os
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import FEATS, REGIONS, fit
from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.calibrate import logit
from sleeping_fire import paths

HELD = "results_west"
MIN_FIRES = 3


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
    train = pd.concat([parts[d] for d in parts if d != HELD], ignore_index=True)
    q = train[FEATS].quantile([0.01, 0.99])          # clamp exactly like predict.py
    test = parts[HELD].copy()
    test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
    test["d"] = test["day"].astype(str).str[:10]
    rows = []
    for t in ("fire", "holdover"):
        z = logit(fit(train, t), test)               # order of cells; Platt would not change it
        for day, g in test.assign(z=z).groupby("d"):
            n = int(g[t].sum())
            auc = roc_auc_score(g[t], g["z"]) if MIN_FIRES <= n < len(g) else np.nan
            rows.append({"target": t, "day": day, "cells": len(g), "fires": n,
                         "auc": round(float(auc), 3) if auc == auc else None})
    df = pd.DataFrame(rows)
    df.to_csv(paths.RESULTS / "day_auc.csv", index=False)
    for t in ("fire", "holdover"):
        s = df[df.target == t]
        ok = s.dropna(subset=["auc"])
        print(f"{t}: days {len(s)}, used {len(ok)}, skipped (<{MIN_FIRES} fires) {len(s) - len(ok)}; "
              f"AUC min {ok.auc.min():.3f} median {ok.auc.median():.3f} max {ok.auc.max():.3f}; "
              f"days below 0.5: {list(ok[ok.auc < 0.5].day)}")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
