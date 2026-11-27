"""
STEP — how stable are the model weights?

Input:  results*/cells.csv (same data, same features and same fit() as train.py).
Output: results/feat_corr.csv (feature correlations) and results/coef_boot.csv — for every feature and both models (fire, holdover):
        the weight on all data, the 95% range over 200 bootstrap re-fits,
        and "stable" (range does not cross 0) or "unstable" (sign is not sure).

Bootstrap = draw the same number of cells again with replacement, re-train, repeat.
If a weight jumps from + to - between draws, we cannot say which way that feature pushes.
Read-only: model.json is NOT touched.
Run: python backend/research/coef_boot.py [number of re-fits, default 200]
"""
import os
import sys

import numpy as np
import pandas as pd

from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.train import FEATS, FEATS_FOR, REGIONS, fit
from sleeping_fire import paths

N_BOOT = int(sys.argv[1]) if len(sys.argv) > 1 else 200
rng = np.random.default_rng(42)

parts = [add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
         for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")]
df = pd.concat(parts, ignore_index=True)
print("cells", len(df), "fires", int(df.fire.sum()), "holdover", int(df.holdover.sum()))

# Features that move together carry overlapping information; their weights can swap sign.
corr = df[FEATS].corr().round(2)
corr.to_csv(paths.RESULTS / "feat_corr.csv")
print("correlation with rhmin_after:")
print(corr["rhmin_after"].drop("rhmin_after").to_string())

rows = []
for target in ("fire", "holdover"):
    # "model" = exactly the features the map model uses (train.py FEATS_FOR);
    # "no_rhmin" = same minus afternoon humidity, to see if wind/heat signs flip because of it.
    sets = {"model": FEATS_FOR[target],
            "no_rhmin": [f for f in FEATS_FOR[target] if f != "rhmin_after"]}
    for name, feats in sets.items():
        full = fit(df, target, feats)["coef"]
        draws = []
        for _ in range(N_BOOT):
            idx = rng.integers(0, len(df), len(df))
            draws.append(fit(df.iloc[idx], target, feats)["coef"])
        draws = np.array(draws)
        lo, hi = np.percentile(draws, [2.5, 97.5], axis=0)
        for i, f in enumerate(feats):
            rows.append({"model": target, "set": name, "feature": f, "coef": round(full[i], 3),
                         "lo95": round(lo[i], 3), "hi95": round(hi[i], 3),
                         "verdict": "stable" if lo[i] > 0 or hi[i] < 0 else "unstable"})

out = pd.DataFrame(rows)
out.to_csv(paths.RESULTS / "coef_boot.csv", index=False)
print(out.to_string(index=False))
