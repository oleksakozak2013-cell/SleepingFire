"""CAN WE TRUST THE PERCENTAGES? (calibration check, English summary for the GENIUS final)
What it does: for every region, trains the model on ALL OTHER regions, predicts the
  held-out region, then sorts the predictions into 10 bins (0-10%, 10-20%, ...).
  In each bin it compares the average predicted chance with the real share of fires.
  If the model is honest, "30%" cells really burn about 30% of the time.
Input:  results*/cells.csv (same data as train.py). Reads model.json only to print
  what the live model was trained on. Learns nothing permanent, writes no model.
Output: results/calibration.png (reliability curve) + Brier scores printed.
Brier score = average of (predicted - real)^2. Lower is better. We compare it with
  a "lazy" forecast that always says the base rate (the share of fires in training).
Run: python calib.py
"""
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from train import FEATS, REGIONS, fit
import os
from get_weather_extra import add_extra


def prob(m, df):
    # Same maths as predict.py: standardise, weighted sum, sigmoid.
    z = (df[FEATS].values - np.array(m["mean"])) / np.array(m["scale"])
    return 1 / (1 + np.exp(-(z @ np.array(m["coef"]) + m["intercept"])))


def main():
    parts = {d: add_extra(pd.read_csv(os.path.join(d, "cells.csv")), "data" + d[7:]).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(os.path.join(d, "cells.csv"))}
    print("live model trained on:", json.load(open("model.json"))["trained_on"])
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    bins = np.linspace(0, 1, 11)
    report = {}
    for ax, target in zip(axes, ("fire", "holdover")):
        p_all, y_all, lazy_all = [], [], []
        for held in parts:   # leave one region out
            train = pd.concat([parts[d] for d in parts if d != held], ignore_index=True)
            m = fit(train, target)
            # Exactly like predict.py: clamp to the 1%..99% range seen in training,
            # and a sleeping fire can never be more likely than any fire.
            q = train[FEATS].quantile([0.01, 0.99])
            test = parts[held].copy()
            test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
            p = prob(m, test)
            if target == "holdover":
                p = np.minimum(p, prob(fit(train, "fire"), test))
            p_all.append(p)
            y_all.append(parts[held][target].values.astype(float))
            lazy_all.append(np.full(len(parts[held]), m["base_rate"]))
        p, y, lazy = np.concatenate(p_all), np.concatenate(y_all), np.concatenate(lazy_all)
        brier, brier_lazy = float(np.mean((p - y) ** 2)), float(np.mean((lazy - y) ** 2))
        idx = np.clip(np.digitize(p, bins) - 1, 0, 9)
        rows = []
        for b in range(10):
            sel = idx == b
            if sel.sum() >= 5:   # tiny bins are pure noise, skip them
                rows.append((p[sel].mean(), y[sel].mean(), int(sel.sum())))
        report[target] = {"brier": round(brier, 4), "brier_lazy": round(brier_lazy, 4),
                          "skill": round(1 - brier / brier_lazy, 3), "cells": len(y),
                          "bins": [(round(a, 3), round(b, 3), n) for a, b, n in rows]}
        ax.plot([0, 1], [0, 1], "--", color="grey", label="perfectly honest")
        if rows:
            xs, ys, ns = zip(*rows)
            ax.plot(xs, ys, "o-", color="#d9480f", label="model (unseen region)")
            for x_, y_, n in rows:
                ax.annotate(str(n), (x_, y_), textcoords="offset points", xytext=(4, -10), fontsize=7)
        top = max(0.05, max(max(xs), max(ys)) * 1.15) if rows else 1
        ax.set_xlim(0, top); ax.set_ylim(0, top)
        ax.set_title(f"{target}: Brier {brier:.4f} (always-base-rate {brier_lazy:.4f})", fontsize=9)
        ax.set_xlabel("predicted chance"); ax.set_ylabel("real share that burned")
        ax.legend(fontsize=8)
    fig.suptitle("Can we trust the percentages? Train on other regions, test on the held-out one", fontsize=10)
    fig.tight_layout()
    os.makedirs("results", exist_ok=True)
    fig.savefig("results/calibration.png", dpi=120)
    json.dump(report, open("results/calibration.json", "w"), indent=1)
    for t, r in report.items():
        print(t, "Brier", r["brier"], "lazy", r["brier_lazy"], "skill", r["skill"], "bins", r["bins"])


if __name__ == "__main__":
    main()
