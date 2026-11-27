"""CAN WE DROP WEAK FEATURES? (English summary for the GENIUS final)
What it does: feat_importance.py (13.11) showed a few features barely help.
  Here we really REMOVE them and retrain, with the same honest test as calib.py:
  for every region, train on ALL OTHER regions, predict the held-out one.
  We compare AUC inside each region and the Brier skill (vs "always the base rate").
  Percentages are fixed with Platt (a, b) learned on the TRAINING regions only.
Input:  results*/cells.csv (same data and clamping as train.py). Does not touch model.json.
Output: results/drop_check.csv and a printed table.
Rule: keep a variant without a feature only if it is NOT worse in the west and in Canada.
Run: python backend/research/drop_check.py
"""
import os
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import FEATS, REGIONS, FEATS_FOR, fit
from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.calibrate import logit, sig, platt
from sleeping_fire import paths

# A region's AUC with only a handful of fires is noise (east US had 3 holdover fires):
# below this many fires we write "n<30" instead of a number that looks precise.
MIN_FIRES = 30

VARIANTS = {
    # log_flashes is already gone from both models (13.11), so the list is about what is left.
    "fire": {"now": [], "-vpd_after": ["vpd_after"]},
    "holdover": {"now": [], "-wind_after": ["wind_after"], "-log_energy": ["log_energy"],
                 "-both": ["wind_after", "log_energy"]},
}


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
    rows = []
    for t, variants in VARIANTS.items():
        for name, drop in variants.items():
            feats = [f for f in FEATS_FOR[t] if f not in drop]
            ys, ps, row = [], [], {"target": t, "variant": name}
            for held in parts:
                train = pd.concat([parts[d] for d in parts if d != held], ignore_index=True)
                q = train[FEATS].quantile([0.01, 0.99])   # clamp like predict.py
                train[FEATS] = train[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
                test = parts[held].copy()
                test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
                y = test[t].values
                m = fit(train, t, feats)
                a, b = platt(logit(m, train), train[t].values)
                z = logit(m, test)
                key = "auc_" + held.replace("results_", "")
                if MIN_FIRES <= y.sum() < len(y):
                    row[key] = round(float(roc_auc_score(y, z)), 4)
                else:
                    row[key] = f"n<{MIN_FIRES}"
                ys.append(y)
                ps.append(sig(a * z + b))
            y, p = np.concatenate(ys), np.concatenate(ps)
            brier, lazy = float(np.mean((p - y) ** 2)), float(np.mean((y.mean() - y) ** 2))
            row["auc_pooled"] = round(float(roc_auc_score(y, p)), 4)
            row["brier"] = round(brier, 6)
            row["skill"] = round(1 - brier / lazy, 4)
            rows.append(row)
            print(row)
    os.makedirs("results", exist_ok=True)
    pd.DataFrame(rows).to_csv(os.path.join(paths.RESULTS, "drop_check.csv"), index=False)


if __name__ == "__main__":
    main()
