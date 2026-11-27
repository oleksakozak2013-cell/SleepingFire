"""WHICH FEATURE MATTERS MOST? (permutation importance, English summary for the GENIUS final)
What it does: the same honest test as calib.py - for every region, train on ALL OTHER
  regions and predict the held-out one. Then, one feature at a time, SHUFFLE that
  feature's column inside the held-out region (so it carries no information any more)
  and measure how much the AUC inside that region drops. Big drop = the model really
  leans on that feature. Drop near 0 = the model does fine without it.
  Shuffling is repeated 10 times and averaged, so luck evens out.
Input:  results*/cells.csv (same data and clamping as train.py / calib.py). Learns
  nothing new and does not touch model.json.
Output: results/feat_importance.csv (target, feature, mean AUC drop, per-region drops)
  and results/feat_importance.png (bar chart for the poster).
Run: python backend/research/feat_importance.py
"""
import os
import numpy as np
import pandas as pd
import matplotlib
from sleeping_fire import paths
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import FEATS, REGIONS, fit
from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.calibrate import logit

REPEATS = 10


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
    rng = np.random.default_rng(0)
    rows = []
    for t in ("fire", "holdover"):
        drops = {}   # feature -> {region: mean AUC drop}
        for held in parts:
            train = pd.concat([parts[d] for d in parts if d != held], ignore_index=True)
            q = train[FEATS].quantile([0.01, 0.99])          # clamp exactly like predict.py
            test = parts[held].copy()
            test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
            y = test[t].values
            if not 0 < y.sum() < len(y):
                continue
            m = fit(train, t)
            base = roc_auc_score(y, logit(m, test))
            for f in m["features"]:
                d = []
                for _ in range(REPEATS):
                    shuf = test.copy()
                    shuf[f] = rng.permutation(shuf[f].values)
                    d.append(base - roc_auc_score(y, logit(m, shuf)))
                drops.setdefault(f, {})[held] = float(np.mean(d))
            print(f"{t:8s} {held:22s} fires={int(y.sum()):5d} AUC={base:.3f}")
        for f, per in drops.items():
            rows.append({"target": t, "feature": f, "auc_drop_mean": round(float(np.mean(list(per.values()))), 4),
                         **{"drop_" + r.replace("results_", ""): round(v, 4) for r, v in per.items()}})
    df = pd.DataFrame(rows).sort_values(["target", "auc_drop_mean"], ascending=[True, False])
    os.makedirs("results", exist_ok=True)
    df.to_csv(os.path.join(paths.RESULTS, "feat_importance.csv"), index=False)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8))
    for ax, t, title in zip(axes, ("fire", "holdover"), ("Any lightning fire", "Sleeping (holdover) fire")):
        s = df[df["target"] == t].sort_values("auc_drop_mean")
        ax.barh(s["feature"], s["auc_drop_mean"], color=["#c0392b" if v > 0 else "#95a5a6" for v in s["auc_drop_mean"]])
        ax.axvline(0, color="#333", lw=0.8)
        ax.set_title(title)
        ax.set_xlabel("AUC drop when the feature is shuffled\n(unseen region, mean of regions)")
    fig.tight_layout()
    fig.savefig(os.path.join(paths.RESULTS, "feat_importance.png"), dpi=130)
    for t in ("fire", "holdover"):
        print(f"\nTop-5 {t}:")
        print(df[df["target"] == t].head(5)[["feature", "auc_drop_mean"]].to_string(index=False))


if __name__ == "__main__":
    main()
