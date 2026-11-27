"""Does the Platt fix (fire.calib) help or hurt, region by region?

What it does: the same "leave one region out" as calib.py step 1, then for every
held-out region compares the Brier score of
  raw        - sigmoid(z), the model as trained on the other regions
  calibrated - sigmoid(a*z + b), a, b learned on the OTHER regions' held-out z (honest)
  lazy       - always the training base rate
Lower Brier = better.
Input:  results*/cells.csv (+ data*/ weather extras).
Output: results/platt_by_region.json and a printed table.
Nothing is trained into model.json.

Usage:  python backend/research/platt_by_region.py
"""
import json
import os

import numpy as np
import pandas as pd

from sleeping_fire.model.calibrate import loo_z, platt, sig
from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.train import FEATS, REGIONS, fit
from sleeping_fire import paths


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
    # Same leave-one-region-out models as calib.py, read from its cache when fresh.
    z_all, b_all = loo_z(parts)
    zs = z_all["fire"]
    lazy = {d: float(b_all["fire"][d][0]) for d in parts}
    ys = {d: parts[d]["fire"].values.astype(float) for d in parts}
    out, raw_wins = {}, 0
    for held in parts:
        others = [d for d in parts if d != held]
        a, b = platt(np.concatenate([zs[d] for d in others]), np.concatenate([ys[d] for d in others]))
        y, z = ys[held], zs[held]
        br = lambda p: round(float(np.mean((p - y) ** 2)), 6)
        row = {"cells": len(y), "fires": int(y.sum()), "a": round(a, 3), "b": round(b, 3),
               "brier_raw": br(sig(z)), "brier_calibrated": br(sig(a * z + b)),
               "brier_lazy": br(np.full(len(y), lazy[held])),
               "mean_raw": round(float(sig(z).mean()), 5), "mean_calibrated": round(float(sig(a * z + b).mean()), 5),
               "burned_share": round(float(y.mean()), 5)}
        row["raw_better"] = row["brier_raw"] < row["brier_calibrated"]
        raw_wins += row["raw_better"]
        out[held] = row
        print(held, row)
    verdict = {"regions": len(parts), "raw_better_in": raw_wins, "turn_off_fire_calib": raw_wins >= 3}
    print(verdict)
    os.makedirs("results", exist_ok=True)
    json.dump({"by_region": out, "verdict": verdict}, open(os.path.join(paths.RESULTS, "platt_by_region.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
