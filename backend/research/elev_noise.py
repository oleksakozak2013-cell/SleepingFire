"""IS THE ELEVATION FIX'S AUC LOSS IN THE WEST REAL OR NOISE? (СВІТ-70)
What it does: after СВІТ-69 the elevation-third fix (СВІТ-52) is on in the west, and
calibration.json shows it lowers fire AUC of four western parts by 0.013-0.019.
Here, for every part of both groups, a PAIRED bootstrap (same resampled cells for both)
of AUC(fix) - AUC(old group Platt) gives a 95% interval of the change. A change is
"outside noise" when the whole interval is below zero.
We also try a smaller fix: shift only the mountain third (upper), leave lower and middle
as plain group Platt, and ask the same question plus whether it still keeps every third
within 0.67-1.5x (the reason the fix exists).
Input:  live pool + loo_z cache (same as calibrate.py). Does NOT touch the model.
Output: results/elev_noise.json and a printed table.
Run: python backend/research/elev_noise.py

Чи втрата AUC від поправки на висоту — шум, і чи вистачить поправки лише для гір.
"""
import json

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from sleeping_fire import paths
from sleeping_fire.config import group_of
from sleeping_fire.model.calibrate import ELEV_LIMITS, HeldOut, live_pool, paired_auc_ci, sig

OUT = paths.RESULTS / "elev_noise.json"
REPS = 400


def platt_mountain(z, third, y):
    """[a, b, c_up]: Platt plus a shift for the upper third only."""
    X = np.column_stack([z, third == 2]).astype(float)
    lr = LogisticRegression(C=1e6, max_iter=1000).fit(X, y)
    a, c_up = lr.coef_[0]
    return [float(a), float(lr.intercept_[0]), float(c_up)]


def mountain_only(h, held):
    """Group Platt + upper-third shift, learned on the group's other regions."""
    ds = h.same_group(held)
    a, b, c = platt_mountain(np.concatenate([h.zs["fire"][d] for d in ds]),
                             np.concatenate([h.thirds[d] for d in ds]),
                             np.concatenate([h.ys["fire"][d] for d in ds]))
    return sig(a * h.zs["fire"][held] + b + c * (h.thirds[held] == 2))


def part_row(h, d, preds):
    y = h.ys["fire"][d]
    old = preds["group"][d]
    row = {"group": group_of(d), "fires": int(y.sum())}
    for name in ("group_elev", "mountain"):
        change = roc_auc_score(y, preds[name][d]) - roc_auc_score(y, old)
        lo, hi = paired_auc_ci(y, old, preds[name][d], reps=REPS)
        row[name] = {"auc_change": round(float(change), 4), "ci95": [lo, hi], "worse_outside_noise": hi < 0}
    return row


def thirds_ratio(h, ds, p):
    y = np.concatenate([h.ys["fire"][d] for d in ds])
    t = np.concatenate([h.thirds[d] for d in ds])
    pa = np.concatenate([p[d] for d in ds])
    return {k: round(float(pa[t == i].mean() / max(y[t == i].mean(), 1e-9)), 2)
            for i, k in enumerate(("lower", "middle", "upper"))}


def summary(h, rows, preds):
    lo, hi = ELEV_LIMITS
    out = {}
    for g in ("east", "west"):
        ds = [d for d in rows if rows[d]["group"] == g]
        out[g] = {}
        for name in ("group_elev", "mountain"):
            ratio = thirds_ratio(h, ds, preds[name])
            out[g][name] = {"worse_outside_noise": sum(rows[d][name]["worse_outside_noise"] for d in ds),
                            "parts": len(ds), "ratio_by_third": ratio,
                            "thirds_ok": all(lo <= r <= hi for r in ratio.values())}
    return out


def main():
    h = HeldOut(live_pool())
    parts = [d for d in h.parts if 0 < h.ys["fire"][d].sum() < len(h.ys["fire"][d])]
    preds = {"group": {d: h.group_platt(d) for d in parts},
             "group_elev": {d: h.group_elev(d) for d in parts},
             "mountain": {d: mountain_only(h, d) for d in parts}}
    rows = {d: part_row(h, d, preds) for d in parts}
    report = {"by_part": rows, "summary": summary(h, rows, preds), "reps": REPS}
    json.dump(report, open(OUT, "w"), indent=1)
    for d, r in rows.items():
        print(d, r["group"], "fix", r["group_elev"], "mountain", r["mountain"])
    print(json.dumps(report["summary"], indent=1))


if __name__ == "__main__":
    main()
