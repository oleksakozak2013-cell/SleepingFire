"""Does the Platt fix (fire.calib) help or hurt, region by region?

What it does: the same "leave one region out" as calib.py step 1, then for every
held-out region compares the Brier score of
  raw        - sigmoid(z), the model as trained on the other regions
  calibrated - sigmoid(a*z + b), a, b learned on the OTHER regions' held-out z (honest)
  lazy       - always the training base rate
Lower Brier = better. Reads only results*/cells.csv; writes results/platt_by_region.json.
Nothing is trained into model.json.

Usage:  python platt_by_region.py
"""
import json
import os

import numpy as np
import pandas as pd

from calib import logit, platt, sig
from config import keep_own_country
from get_weather_extra import add_extra
from train import FEATS, REGIONS, fit


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(os.path.join(d, "cells.csv"))), "data" + d[7:]).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(os.path.join(d, "cells.csv"))}
    zs, lazy = {}, {}
    for held in parts:
        train = pd.concat([parts[d] for d in parts if d != held], ignore_index=True)
        q = train[FEATS].quantile([0.01, 0.99])          # clamp exactly like predict.py
        test = parts[held].copy()
        test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
        m = fit(train, "fire")
        zs[held], lazy[held] = logit(m, test), m["base_rate"]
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
    json.dump({"by_region": out, "verdict": verdict}, open(os.path.join("results", "platt_by_region.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
