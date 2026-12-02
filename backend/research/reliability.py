"""reliability.py - CAN WE TRUST THE PERCENTAGES IN EACH REGION? (СВ-ТОЧН1, reads only)
What: for every region (and extra season) a model that never saw it predicts its cells
  ("leave one region out", the same held-out predictions as calibrate.py, Platt numbers learned
  on the other regions). The cells are sorted by the promised chance into 5 equal baskets
  (lowest 20% ... riskiest 20%). In every basket: the average promised chance and the real
  share of cells that burned. An honest model has them equal (the diagonal of the picture).
  "Worst region" = the one whose riskiest basket is furthest from honest (promised / real,
  counted both ways), for the sleeping fire.
Input:  results/regions/*/cells.csv (via calibrate.live_pool), results/loo_z.npz (cache of
        calibrate.py; rebuilt if stale). backend/trained/model.json is NOT touched.
Output: results/reliability.json, results/reliability.png
Run:    python backend/research/reliability.py             (a few minutes with a fresh cache)
        python backend/research/reliability.py --selftest  (synthetic data, seconds)

Чи можна вірити відсоткам у кожному регіоні: обіцяний шанс → справжня частка, 5 кошиків.
"""
import json
import sys

import numpy as np

from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

BASKETS = 5
TARGETS = ("fire", "holdover")
NAMES = {"fire": ("any fire", "будь-яка пожежа"), "holdover": ("sleeping fire", "спляча пожежа")}


def baskets(p, y, k=BASKETS):
    """Sort cells by promised chance p into k equal-size baskets; promised vs real per basket."""
    order = np.argsort(p, kind="stable")
    out = []
    for idx in np.array_split(order, k):
        out.append({"cells": int(len(idx)), "fires": int(y[idx].sum()),
                    "promised": round(float(p[idx].mean()), 5), "real": round(float(y[idx].mean()), 5)})
    return out


def off_by(basket):
    """How many times the promise misses the truth, both ways (1 = honest, 2 = twice off).
    No fire at all in the basket -> infinite only if something was promised."""
    pr, re = basket["promised"], basket["real"]
    if re == 0:
        return float("inf") if pr > 0 else 1.0
    return max(pr / re, re / pr)


def held_out(t, h, held):
    """Calibrated held-out chance of one region, the same as calibrate.held_out_predictions."""
    p = h.calibrated(t, held)
    if t == "holdover":   # a sleeping fire can never be more likely than any fire
        p = np.minimum(p, h.calibrated("fire", held))
    return p


def per_region(h):
    """{region: {target: baskets}} for every held-out region."""
    out = {}
    for held in h.parts:
        name = paths.region_name(held)
        out[name] = {t: baskets(held_out(t, h, held), h.ys[t][held]) for t in TARGETS}
    return out


def worst(report, t="holdover"):
    """Region whose riskiest basket is furthest from honest (with at least one fire in it)."""
    rows = [(off_by(r[t][-1]), name) for name, r in report.items() if r[t][-1]["fires"] > 0]
    k, name = max(rows)
    top = report[name][t][-1]
    return {"region": name, "target": t, "off_by": round(k, 2), "promised": top["promised"],
            "real": top["real"], "too_high": top["promised"] > top["real"]}


def draw(report, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(report)
    cols = 4
    rows = -(-len(names) // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(3.2 * cols, 3.0 * rows), squeeze=False)
    for ax in axes.ravel()[len(names):]:
        ax.axis("off")
    for ax, name in zip(axes.ravel(), names):
        hi = 0
        for t, colour in (("fire", "#1971c2"), ("holdover", "#d9480f")):
            b = report[name][t]
            x, y = [100 * r["promised"] for r in b], [100 * r["real"] for r in b]
            hi = max(hi, *x, *y)
            ax.plot(x, y, "o-", color=colour, ms=4, label=NAMES[t][0])
        ax.plot([0, hi * 1.05], [0, hi * 1.05], ":", color="#868e96", lw=1)
        ax.set_title(name, fontsize=10)
        ax.set_xlabel("promised chance, %", fontsize=8)
        ax.set_ylabel("really burned, %", fontsize=8)
        ax.tick_params(labelsize=7)
    axes[0][0].legend(fontsize=7, loc="upper left")
    fig.suptitle("Can we trust the %? 5 baskets per region, model never saw the region (dotted = honest)",
                 fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=110)


def selftest():
    rng = np.random.default_rng(1)
    p = rng.uniform(0, 0.2, 200_000)
    y = (rng.uniform(size=p.size) < p).astype(float)
    b = baskets(p, y)
    assert len(b) == BASKETS and sum(r["cells"] for r in b) == p.size
    assert all(b[i]["promised"] < b[i + 1]["promised"] for i in range(BASKETS - 1))
    assert all(off_by(r) < 1.1 for r in b), b               # honest model -> about 1
    b2 = baskets(2 * p, y)                                   # promises twice too much
    assert all(1.8 < off_by(r) < 2.2 for r in b2), b2
    assert off_by({"promised": 0.01, "real": 0.0}) == float("inf")
    rep = {"a": {"holdover": b}, "b": {"holdover": b2}}
    w = worst(rep)
    assert w["region"] == "b" and w["too_high"], w
    print("selftest OK")


def main():
    from sleeping_fire.model.calibrate import HeldOut, live_pool
    h = HeldOut(live_pool())
    report = per_region(h)
    w = {t: worst(report, t) for t in TARGETS}
    for name, r in report.items():
        print(name, " | ".join(f"{t}: " + ", ".join(f"{100 * b['promised']:.2f}→{100 * b['real']:.2f}" for b in r[t])
                               for t in TARGETS), flush=True)
    json.dump({"baskets": BASKETS, "method": "leave one region out, Platt learned on the other regions "
               "(calibrate.HeldOut.calibrated); equal-size baskets by promised chance",
               "worst": w, "regions": report}, open(paths.RESULTS / "reliability.json", "w"), indent=1)
    draw(report, paths.RESULTS / "reliability.png")
    print("worst:", json.dumps(w))
    print("записано results/reliability.json, results/reliability.png")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
