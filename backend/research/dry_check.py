"""DOES THE MODEL OVER-SHOOT AFTER LONG DROUGHT / MANY STRIKES? (English summary for GENIUS)
What it does: the same "leave one region out" test as calib.py (train on the other
  regions, predict the held-out one, Platt fix learned on the other regions too).
  Then it splits the held-out cells into groups:
    dry days before the storm <= 10 vs > 10, and lightning strikes <= 20 vs > 20,
  and in each group compares the average predicted chance with the real share that
  burned. If only the "long drought / many strikes" groups are over-confident, a cap
  on that feature (an upper limit, like the 1%..99% clamp) might help, so the script
  also re-runs the test with dry_days capped at 10 and 15 and compares AUC per region.
Input:  results*/cells.csv (same data as train.py). Reads nothing else, trains only
  temporary models, writes nothing into model.json.
Output: results/dry_check.json and a printed table.
Run: python backend/research/dry_check.py
"""
import json
import os
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import FEATS, REGIONS, fit
from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.calibrate import logit, sig, platt
from sleeping_fire import paths


def held_out(parts, cap=None):
    # Raw z for every held-out cell (clamped exactly like predict.py), optional dry-day cap.
    zs, ys = {}, {}
    for held in parts:
        train = pd.concat([parts[d] for d in parts if d != held], ignore_index=True)
        test = parts[held].copy()
        if cap is not None:
            train["dry_days"] = train["dry_days"].clip(upper=cap)
            test["dry_days"] = test["dry_days"].clip(upper=cap)
        q = train[FEATS].quantile([0.01, 0.99])
        test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
        zs[held] = logit(fit(train, "fire"), test)
        ys[held] = parts[held]["fire"].values.astype(float)
    # Platt fix for each region learned only on the OTHER regions (honest).
    p = {}
    for held in parts:
        others = [d for d in parts if d != held]
        a, b = platt(np.concatenate([zs[d] for d in others]), np.concatenate([ys[d] for d in others]))
        p[held] = sig(a * zs[held] + b)
    return p, ys


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
    p, ys = held_out(parts)
    allc = pd.concat([parts[d] for d in parts], ignore_index=True)
    pp = np.concatenate([p[d] for d in parts])
    yy = np.concatenate([ys[d] for d in parts])
    flashes = np.expm1(allc["log_flashes"].values)
    dry = allc["dry_days"].values
    groups = {"dry<=10": dry <= 10, "dry>10": dry > 10, "strikes<=20": flashes <= 20, "strikes>20": flashes > 20,
              "dry>10 & strikes>20": (dry > 10) & (flashes > 20)}
    report = {"groups": {}}
    for name, sel in groups.items():
        n = int(sel.sum())
        pred, real = float(pp[sel].mean()), float(yy[sel].mean())
        report["groups"][name] = {"cells": n, "fires": int(yy[sel].sum()), "pred_pct": round(100 * pred, 3),
                                  "burned_pct": round(100 * real, 3), "ratio": round(pred / real, 2) if real else None}
    # Same split, but only among cells the model is most sure about (>= 10%).
    hi = pp >= 0.1
    for name, sel in groups.items():
        s = sel & hi
        if s.sum() >= 5:
            report["groups"][name]["in_10pct_plus"] = [int(s.sum()), round(100 * float(pp[s].mean()), 2), round(100 * float(yy[s].mean()), 2)]
    # Does capping dry days change ranking (AUC inside each region)?
    report["auc_by_region"] = {}
    for cap in (None, 15, 10):
        pc, yc = held_out(parts, cap)
        per = {d: round(float(roc_auc_score(yc[d], pc[d])), 4) for d in parts if 0 < yc[d].sum() < len(yc[d])}
        per["mean"] = round(float(np.mean(list(per.values()))), 4)
        ppc, yyc = np.concatenate([pc[d] for d in parts]), np.concatenate([yc[d] for d in parts])
        per["brier"] = round(float(np.mean((ppc - yyc) ** 2)), 6)
        report["auc_by_region"]["cap_" + str(cap)] = per
    os.makedirs("results", exist_ok=True)
    json.dump(report, open(paths.RESULTS / "dry_check.json", "w"), indent=1)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
