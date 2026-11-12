"""
STEP — how stable are the model weights?

Input:  results*/cells.csv (same data and same fit() as train.py).
Output: results/coef_boot.csv — for every feature and both models (fire, holdover):
        the weight on all data, the 95% range over 200 bootstrap re-fits,
        and "stable" (range does not cross 0) or "unstable" (sign is not sure).

Bootstrap = draw the same number of cells again with replacement, re-train, repeat.
If a weight jumps from + to - between draws, we cannot say which way that feature pushes.
Read-only: model.json is NOT touched.
"""
import os
import sys

import numpy as np
import pandas as pd

from config import keep_own_country
from get_weather_extra import add_extra
from train import FEATS, REGIONS, fit

N_BOOT = int(sys.argv[1]) if len(sys.argv) > 1 else 200
rng = np.random.default_rng(42)

parts = [add_extra(keep_own_country(d, pd.read_csv(os.path.join(d, "cells.csv"))), "data" + d[7:]).dropna(subset=FEATS)
         for d in REGIONS if os.path.exists(os.path.join(d, "cells.csv"))]
df = pd.concat(parts, ignore_index=True)
print("cells", len(df), "fires", int(df.fire.sum()), "holdover", int(df.holdover.sum()))

rows = []
for target in ("fire", "holdover"):
    full = fit(df, target, FEATS)["coef"]   # all features: this script compares every weight
    draws = []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(df), len(df))
        draws.append(fit(df.iloc[idx], target, FEATS)["coef"])
    draws = np.array(draws)
    lo, hi = np.percentile(draws, [2.5, 97.5], axis=0)
    for i, f in enumerate(FEATS):
        rows.append({"model": target, "feature": f, "coef": round(full[i], 3),
                     "lo95": round(lo[i], 3), "hi95": round(hi[i], 3),
                     "verdict": "stable" if lo[i] > 0 or hi[i] < 0 else "unstable"})

out = pd.DataFrame(rows)
out.to_csv("results/coef_boot.csv", index=False)
print(out.to_string(index=False))
