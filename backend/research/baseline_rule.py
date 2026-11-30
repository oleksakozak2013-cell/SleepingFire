"""IS THE MODEL BETTER THAN A SIMPLE RULE? (СВІТ-35, for the GENIUS final)
What it does: an honest comparison on the same leave-one-region-out (LORO) regions as
  loro_all.py. Three scores for every test region:
  - model: the real model (all its features), trained on the other regions;
  - rule:  "drought + lightning" with NO training at all: rank of the strike count plus
           rank of soil dryness (dry soil = high rank), each inside the test region;
  - rule2: the same two features (strike count, soil moisture) but as a logistic
           regression trained on the other regions (the best a 2-feature rule can do).
  Each AUC gets a 95% bootstrap interval, and "model - rule" gets a PAIRED bootstrap
  interval (same resampled cells for both), so we can say if the gain is real.
Input:  results/regions/<region>/cells.csv (via loro_check.load).
Output: results/baseline_rule.json. Does NOT touch the model.
Run: python backend/research/baseline_rule.py

Чи краща модель за просте правило «посуха + блискавка» на тих самих регіонах LORO.
"""
import json
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import fit
from sleeping_fire.model.calibrate import boot_ci
from sleeping_fire import paths
from loro_check import load, TARGETS
from loro_all import scores, split

OUT = paths.RESULTS / "baseline_rule.json"
RULE_FEATS = ["log_flashes", "soil_before"]
N_BOOT = 500


def rule_score(df):
    """No training: more strikes and drier soil -> higher score (ranks, so units don't matter)."""
    return rankdata(df["log_flashes"]) + rankdata(-df["soil_before"])


def paired_gap(y, a, b, reps=N_BOOT, seed=0):
    """95% interval of AUC(a) - AUC(b) on the SAME resampled cells."""
    rng = np.random.default_rng(seed)
    n, gaps = len(y), []
    for _ in range(reps):
        i = rng.integers(0, n, n)
        if y[i].min() == y[i].max():
            continue
        gaps.append(roc_auc_score(y[i], a[i]) - roc_auc_score(y[i], b[i]))
    return [round(float(np.percentile(gaps, q)), 3) for q in (2.5, 97.5)]


def check_target(train_df, w, t_df, target):
    """AUC of model / rule / rule2 for one target with intervals."""
    y = t_df[target].values
    s = {"model": scores(fit(train_df, target, w=w), t_df),
         "rule": rule_score(t_df),
         "rule2": scores(fit(train_df, target, feats=RULE_FEATS, w=w), t_df)}
    row = {k: round(float(roc_auc_score(y, v)), 3) for k, v in s.items()}
    row.update({k + "_ci95": boot_ci(y, v) for k, v in s.items()})
    row["model_minus_rule_ci95"] = paired_gap(y, s["model"], s["rule"])
    row["model_minus_rule2_ci95"] = paired_gap(y, s["model"], s["rule2"])
    return row


def check_region(test, pool, weight):
    """Train on every other region, compare the three scores on this one."""
    train = [d for d in pool if d != test]
    df = pd.concat([pool[d] for d in train], ignore_index=True)
    w = np.concatenate([np.full(len(pool[d]), weight[d]) for d in train])
    t_df = pool[test]
    row = {"cells": len(t_df), "fires": int(t_df["fire"].sum()), "sleeping": int(t_df["holdover"].sum())}
    for t in TARGETS:
        row[t] = check_target(df, w, t_df, t) if t_df[t].nunique() > 1 else None
    return row


def summary(regions):
    """How many regions the model clearly beats the rule (whole paired interval above 0)."""
    out = {}
    for t in TARGETS:
        rows = [r[t] for r in regions.values() if r[t]]
        out[t] = {"regions": len(rows),
                  "model_wins_clearly": sum(r["model_minus_rule_ci95"][0] > 0 for r in rows),
                  "rule_wins_clearly": sum(r["model_minus_rule_ci95"][1] < 0 for r in rows),
                  "mean_model": round(float(np.mean([r["model"] for r in rows])), 3),
                  "mean_rule": round(float(np.mean([r["rule"] for r in rows])), 3),
                  "mean_rule2": round(float(np.mean([r["rule2"] for r in rows])), 3)}
    return out


def main():
    parts, weight = load()
    pool, _ = split(parts, weight)
    regions = {}
    for test in pool:
        regions[test[8:]] = check_region(test, pool, weight)
        print(test[8:], {t: regions[test[8:]][t] and {k: regions[test[8:]][t][k] for k in ("model", "rule", "rule2")} for t in TARGETS}, flush=True)
    out = {"rule_features": RULE_FEATS, "n_boot": N_BOOT, "summary": summary(regions), "regions": regions}
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps(out["summary"], ensure_ascii=False), "\nзаписано", OUT)


if __name__ == "__main__":
    main()
