"""LEAVE-ONE-REGION-OUT, ALL REGIONS IN ONE TABLE (СВІТ-22, for the GENIUS final)
What it does: the same check as loro_check.py (train on all other regions, test on this one),
  but every row also gets the number of fires / sleeping fires and a 95% bootstrap interval
  for both AUCs, so the jury sees how shaky each number is (few fires = wide interval).
  Main rows = database and season regions (same set as results/loro.json). Satellite-label
  (FIRMS) regions are tested with everything in the pool (same run as results/loro_inpe.json);
  below AUC 0.6 they stay "not in training".
Input:  results/regions/<region>/cells.csv (via loro_check.load).
Output: results/loro_all.json. Does NOT touch the model.
Run: python backend/research/loro_all.py

Одна таблиця «залиш-один-регіон» для всіх регіонів: AUC пожежі й сплячої, кількість пожеж,
95% бутстреп-інтервал.
"""
import json
import numpy as np
import pandas as pd
from sleeping_fire.model.train import fit, auc
from sleeping_fire.model.calibrate import boot_ci
from sleeping_fire import paths
from loro_check import load, TARGETS, MIN_AUC_NEW, FIRMS_WEIGHT

OUT = paths.RESULTS / "loro_all.json"


def scores(m, df):
    """Raw model score per cell (same maths as train.auc)."""
    z = (df[m["features"]].values - np.array(m["mean"])) / np.array(m["scale"])
    return z @ np.array(m["coef"]) + m["intercept"]


def check_region(test, parts, weight):
    """Train on every other region, measure this one with counts and a bootstrap interval."""
    train = [d for d in parts if d != test]
    df = pd.concat([parts[d] for d in train], ignore_index=True)
    w = np.concatenate([np.full(len(parts[d]), weight[d]) for d in train])
    t_df = parts[test]
    row = {"cells": len(t_df), "fires": int(t_df["fire"].sum()), "sleeping": int(t_df["holdover"].sum())}
    for t in TARGETS:
        if t_df[t].nunique() < 2:
            row[t], row[t + "_ci95"] = None, None
            continue
        m = fit(df, t, w=w)
        row[t] = auc(m, t_df, t)
        row[t + "_ci95"] = boot_ci(t_df[t].values, scores(m, t_df))
    row["trusted"] = bool(row["fire"] is not None and row["fire"] >= MIN_AUC_NEW)
    return row


def split(parts, weight):
    """Trusted training pool (database + season labels) vs satellite-only (FIRMS) regions."""
    keep = {d: parts[d] for d in parts if weight[d] >= 1}
    return keep, [d for d in parts if weight[d] < 1]


def main():
    parts, weight = load()
    pool, firms = split(parts, weight)
    out = {"firms_weight": FIRMS_WEIGHT, "min_auc": MIN_AUC_NEW, "n_boot": 500, "regions": {}}
    for test in pool:      # same set as results/loro.json
        out["regions"][test[8:]] = dict(check_region(test, pool, weight), in_training=True)
        print(test[8:], out["regions"][test[8:]], flush=True)
    for test in firms:     # same run as results/loro_inpe.json (satellite labels, weight 0.5)
        row = check_region(test, parts, weight)
        out["regions"][test[8:]] = dict(row, in_training=row["trusted"], label="firms")
        print(test[8:], out["regions"][test[8:]], flush=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("записано", OUT)


if __name__ == "__main__":
    main()
