"""CAN WE FIX THE LOWLAND/MOUNTAIN BIAS? (СВІТ-51)
What it does: calib_by_elev.py found that the model promises too little in the lowlands of a
region and too much in its mountains. Here we try the cheap fix (b): Platt calibration that
also knows the elevation third of the cell inside its region, i.e.
    chance = sigmoid(a*z + b + c_third)
a, b and the three c's are learned on the OTHER regions only (honest "leave one region out"),
then applied to the held-out region. We compare with plain Platt:
  - predicted / real fire share per third (goal: every third within 0.67-1.5x),
  - fire AUC of every region (the fix may reorder cells between thirds; must not get worse).
Input:  same cells as calib_by_elev.py (loo_z cache).
Output: results/elev_fix.json and a printed table. Does NOT touch the model.
Run: python backend/research/elev_fix.py

Чи виправляє поправка на третину висоти перекіс «низини мало, гори забагато».
"""
import json

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from sleeping_fire import paths
from sleeping_fire.model.calibrate import loo_z, sig

from calib_by_elev import THIRDS, load_parts

OUT = paths.RESULTS / "elev_fix.json"
LOW, HIGH = 1 / 1.5, 1.5


def design(z, third):
    """Columns: z and one-hot of the elevation third (lower third is the baseline)."""
    return np.column_stack([z, third == 1, third == 2]).astype(float)


def frame(parts):
    """Per cell: region, elevation third inside region, plain Platt and third-aware Platt chance."""
    zs = loo_z(parts)[0]["fire"]
    thirds = {d: pd.qcut(df["elev_m"].rank(method="first"), 3, labels=False).values
              for d, df in parts.items()}
    ys = {d: df["fire"].values.astype(float) for d, df in parts.items()}
    rows, coefs = [], {}
    for held in parts:
        others = [d for d in parts if d != held]
        z_o = np.concatenate([zs[d] for d in others])
        t_o = np.concatenate([thirds[d] for d in others])
        y_o = np.concatenate([ys[d] for d in others])
        plain = LogisticRegression(C=1e6, max_iter=1000).fit(z_o.reshape(-1, 1), y_o)
        aware = LogisticRegression(C=1e6, max_iter=1000).fit(design(z_o, t_o), y_o)
        coefs[held] = [round(float(x), 3) for x in [*aware.coef_[0], aware.intercept_[0]]]
        z, t = zs[held], thirds[held]
        rows.append(pd.DataFrame({
            "region": held, "third": t, "fire": ys[held],
            "plain": sig(plain.coef_[0][0] * z + plain.intercept_[0]),
            "aware": sig(design(z, t) @ aware.coef_[0] + aware.intercept_[0])}))
    return pd.concat(rows, ignore_index=True), coefs


def ratios(q, kind):
    """Predicted / real fire share in each elevation third."""
    return {THIRDS[t]: round(float(q[q.third == t][kind].mean() / q[q.third == t].fire.mean()), 2)
            for t in range(3)}


def aucs(q, kind):
    """Fire AUC inside every region (only regions with both fires and no-fire cells)."""
    return {d: round(float(roc_auc_score(g.fire, g[kind])), 3)
            for d, g in q.groupby("region") if 0 < g.fire.sum() < len(g)}


def main():
    q, coefs = frame(load_parts())
    out = {"ratio_by_third": {k: ratios(q, k) for k in ("plain", "aware")},
           "auc_by_region": {k: aucs(q, k) for k in ("plain", "aware")},
           "aware_coefs_z_mid_up_b": coefs}
    a = out["auc_by_region"]
    out["auc_change"] = {d: round(a["aware"][d] - a["plain"][d], 3) for d in a["plain"]}
    out["all_thirds_ok"] = all(LOW <= r <= HIGH for r in out["ratio_by_third"]["aware"].values())
    out["worst_auc_drop"] = min(out["auc_change"].values())
    print(json.dumps({k: out[k] for k in ("ratio_by_third", "all_thirds_ok", "worst_auc_drop")}))
    json.dump(out, open(OUT, "w"), indent=1)


if __name__ == "__main__":
    main()
