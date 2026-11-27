"""model_compare.py - IS A "SMARTER" MODEL REALLY BETTER? (СВ-ШІ1, reads only, model.json NOT touched)

Four models, the SAME data and the SAME honest test:
  logistic  - our model now (train.fit: standardise -> logistic regression)
  boosting  - HistGradientBoosting (many small decision trees, sklearn)
  neural    - MLPClassifier, a small neural network (2 hidden layers)
  rule      - no training at all: dry days + lightning energy - storm rain (ranks)
Test 1 "leave one region out": train on all OTHER regions, test on this one.
Test 2 "strict time": train on OTHER regions AND only 15-20 July, test on this
  region on 21-25 July (neither the place nor the days were seen).
Measures per region: AUC for any fire and for sleeping fire (holdover) with a
  95% bootstrap interval, Brier score (lower = better probabilities), and
  "zone lift" = fire rate in the top 10% riskiest cells / average fire rate.
Noise rule (from PILOT.md): a model replaces logistic only if its AUC is higher
  with the paired-bootstrap 95% interval of the difference above 0 in >= 3 of 4
  regions. Otherwise logistic stays - "boosting is not better" is a result too.
Input:  results*/cells.csv (+ data*/ weather extras)
Output: results/model_compare.csv, results/model_compare.json, results/model_compare.png
Run:   python backend/research/model_compare.py   (a few minutes; ran in background with a log)
"""
import json, os, sys
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from sleeping_fire.model.train import fit, FEATS_FOR
from research.loro_check import load
from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

TARGETS = ("fire", "holdover")
MODELS = ("logistic", "boosting", "neural", "rule")
N_BOOT = 200
SPLIT = "2024-07-21"
rng = np.random.default_rng(42)


def fast_auc(y, s):
    # AUC = chance a burned cell scores above an unburned one (Mann-Whitney via ranks).
    pos = y == 1
    n1, n0 = pos.sum(), (~pos).sum()
    if n1 == 0 or n0 == 0:
        return np.nan
    r = rankdata(s)
    return (r[pos].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def scores(name, tr, te, target):
    """Return (score for ranking, probability or None) for the test cells."""
    feats = FEATS_FOR[target]
    X, y, Xt = tr[feats].values, tr[target].values, te[feats].values
    if name == "logistic":
        m = fit(tr, target)
        z = (Xt - np.array(m["mean"])) / np.array(m["scale"]) @ np.array(m["coef"]) + m["intercept"]
        return z, 1 / (1 + np.exp(-z))
    if name == "boosting":
        clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=15,
                                             l2_regularization=1.0, random_state=0).fit(X, y)
    elif name == "neural":
        clf = make_pipeline(StandardScaler(), MLPClassifier(hidden_layer_sizes=(16, 8), alpha=1e-3,
                            early_stopping=True, max_iter=200, random_state=0)).fit(X, y)
    else:  # rule: no learning, same direction everywhere
        s = rankdata(te["dry_days"]) + rankdata(te["log_energy"]) - rankdata(te["rain_storm_mm"])
        return s, None
    p = clf.predict_proba(Xt)[:, 1]
    return p, p


def lift_top10(y, s):
    k = max(1, int(len(s) * 0.10))
    top = np.argsort(-s)[:k]
    return float(y[top].mean() / y.mean()) if y.mean() > 0 else np.nan


def evaluate(parts, mode):
    rows, best = [], {}
    for test in parts:
        te = parts[test]
        tr = pd.concat([parts[d] for d in parts if d != test], ignore_index=True)
        if mode == "strict_time":
            tr = tr[tr["day"].astype(str).str[:10] < SPLIT]
            te = te[te["day"].astype(str).str[:10] >= SPLIT].reset_index(drop=True)
        reg = test[8:]
        for t in TARGETS:
            y = te[t].values
            if y.sum() == 0 or tr[t].sum() == 0:
                continue
            sc = {m: scores(m, tr, te, t) for m in MODELS}
            boots = [rng.integers(0, len(y), len(y)) for _ in range(N_BOOT)]
            bauc = {m: np.array([fast_auc(y[b], sc[m][0][b]) for b in boots]) for m in MODELS}
            for m in MODELS:
                s, p = sc[m]
                diff = bauc[m] - bauc["logistic"]
                rows.append({"mode": mode, "region": reg, "target": t, "model": m, "cells": len(y),
                             "positives": int(y.sum()), "auc": round(fast_auc(y, s), 3),
                             "auc_lo": round(float(np.nanpercentile(bauc[m], 2.5)), 3),
                             "auc_hi": round(float(np.nanpercentile(bauc[m], 97.5)), 3),
                             "diff_vs_logistic_lo": round(float(np.nanpercentile(diff, 2.5)), 3),
                             "diff_vs_logistic_hi": round(float(np.nanpercentile(diff, 97.5)), 3),
                             "brier": None if p is None else round(float(np.mean((p - y) ** 2)), 5),
                             "lift_top10": round(lift_top10(y, s), 2)})
            print(mode, reg, t, {m: r["auc"] for m, r in zip(MODELS, rows[-4:])}, flush=True)
    return rows


def verdict(df):
    out = {}
    loro = df[df["mode"] == "loro"]
    for t in TARGETS:
        out[t] = {}
        for m in ("boosting", "neural", "rule"):
            d = loro[(loro.target == t) & (loro.model == m)]
            wins = int((d["diff_vs_logistic_lo"] > 0).sum())
            out[t][m] = {"regions_better_beyond_noise": wins, "regions": len(d),
                         "replaces_logistic": bool(wins >= 3)}
    return out


def picture(df):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    loro = df[df["mode"] == "loro"]
    regs = list(dict.fromkeys(loro["region"]))
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), sharey=True)
    colors = {"logistic": "#FF7A1A", "boosting": "#4FD1FF", "neural": "#9B8CFF", "rule": "#9AA3B2"}
    for ax, t, title in zip(axes, TARGETS, ("Any lightning fire", "Sleeping (holdover) fire")):
        for i, m in enumerate(MODELS):
            d = loro[(loro.target == t) & (loro.model == m)].set_index("region").reindex(regs)
            x = np.arange(len(regs)) + (i - 1.5) * 0.2
            ax.bar(x, d["auc"] - 0.5, 0.19, bottom=0.5, color=colors[m], label=m)
            ax.errorbar(x, d["auc"], yerr=[d["auc"] - d["auc_lo"], d["auc_hi"] - d["auc"]],
                        fmt="none", ecolor="#222", lw=1, capsize=2)
        ax.axhline(0.5, color="#888", lw=0.8, ls="--")
        ax.set_xticks(np.arange(len(regs)), [r.replace("_", " ") for r in regs])
        ax.set_title(title)
        ax.set_ylim(0.45, 0.85)
    axes[0].set_ylabel("AUC on a region the model never saw (95% interval)")
    axes[0].legend(loc="upper left", fontsize=8, ncol=2)
    fig.suptitle("Same data, same honest test: does a smarter model win?")
    fig.tight_layout()
    fig.savefig(paths.RESULTS / "model_compare.png", dpi=130)


def main():
    parts, _ = load()   # database-labelled regions only (FIRMS regions not built yet)
    parts = {k: v.reset_index(drop=True) for k, v in parts.items()}
    rows = evaluate(parts, "loro") + evaluate(parts, "strict_time")
    df = pd.DataFrame(rows)
    os.makedirs("results", exist_ok=True)
    df.to_csv(paths.RESULTS / "model_compare.csv", index=False)
    v = verdict(df)
    json.dump({"n_boot": N_BOOT, "rule": ">=3 of 4 regions with paired 95% diff interval above 0",
               "verdict": v}, open(paths.RESULTS / "model_compare.json", "w"), indent=1)
    picture(df)
    print(json.dumps(v, indent=1))
    print("записано results/model_compare.csv, .json, .png")


if __name__ == "__main__":
    main()
