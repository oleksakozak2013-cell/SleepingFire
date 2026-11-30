"""
region_algo.py - ONE MODEL FOR THE WORLD, OR AN ALGORITHM PER TERRITORY? (СВІТ-4, reads only)

Four ways to handle different territories, compared on the SAME cells:
  a) pooled  - one model for all regions, each region keeps its own base rate (what predict.py does now)
  b) own     - a separate model trained only on that region
  c) partial - partial pooling: own coefficients pulled towards the pooled ones;
               the fewer fires a region has, the more it trusts the pooled model
               (w = fires / (fires + K), coef = w*own + (1-w)*pooled)
  d) zone    - pooled model + climate zone as a feature (zone x feature terms,
               so each zone may weigh dryness, rain etc. a bit differently)

Two tests (AUC: 0.5 = coin toss, 1 = perfect ranking of burned over unburned cells):
  STRICT TIME: inside every region the days are cut in half by date; train on one half,
    test on the other (both ways, AUC averaged). Pooled models also see all other regions.
  LEAVE-ONE-REGION-OUT: the region is never seen. Only a) and d) can work here
    (b and c need the region's own fires), so this answers "what if the territory is new".
Noise: 300 paired bootstrap resamples of the test cells; a gain counts only if its
  95% interval is above 0 ("win"). predict.py changes only if one method wins in >= 3 regions.

Input:  results*/cells.csv via loro_check.load()
Output: results/region_algo.json, results/region_algo.png
Run:    python backend/research/region_algo.py
"""
import json
import os
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import fit, FEATS_FOR
from research.loro_check import load
from sleeping_fire import paths

TARGETS = ("fire", "holdover")
K = 100        # partial pooling strength: a region with 100 fires trusts itself half-way
BOOT = 300
MIN_POS = 5    # fewer positives in a test half -> AUC too noisy, skip
# Climate zone of each territory (Köppen, rough): the world map will use the same 3 groups.
ZONE = {"west": "arid", "west_aug": "arid", "west_2021": "arid", "west_2023": "arid",
        "canada": "boreal", "canada_2023": "boreal", "canada_2021": "boreal", "canada_east": "boreal",
        "east_us": "humid"}
ZONES = sorted(set(ZONE.values()))
rng = np.random.default_rng(0)


def name(d):
    return d[len("results_"):]


def score(m, df):
    z = (df[m["features"]].values - np.array(m["mean"])) / np.array(m["scale"])
    return z @ np.array(m["coef"]) + m["intercept"]


def with_zone(df, t):
    """Add zone one-hot x feature columns (d). Returns the frame and the feature list."""
    df = df.copy()
    feats = list(FEATS_FOR[t])
    for z in ZONES:
        on = (df["region"].map(lambda r: ZONE.get(r)) == z).astype(float)
        for f in FEATS_FOR[t]:
            df[f"{z}*{f}"] = on * df[f]
            feats.append(f"{z}*{f}")
    return df, feats


def fit_zone(tr, t, w):
    tr2, feats = with_zone(tr, t)
    return fit(tr2, t, feats=feats, w=w)


def score_zone(m, te, t):
    return score(m, with_zone(te, t)[0])


def partial(own, pooled, n_pos):
    """Shrink own coefficients towards pooled ones (on the original feature scale)."""
    w = n_pos / (n_pos + K)
    co = np.array(own["coef"]) / np.array(own["scale"])
    cp = np.array(pooled["coef"]) / np.array(pooled["scale"])
    return {"features": own["features"], "mean": [0.0] * len(co), "scale": [1.0] * len(co),
            "coef": (w * co + (1 - w) * cp).tolist(), "intercept": 0.0}


def ok(y):
    return MIN_POS <= y.sum() < len(y)


def boot_diff(ys, sa, sb):
    """ys/sa/sb: lists over test halves. Mean-AUC difference b-a with a 95% interval."""
    d = []
    for _ in range(BOOT):
        va, vb = [], []
        for y, a, b in zip(ys, sa, sb):
            i = rng.integers(0, len(y), len(y))
            if 0 < y[i].sum() < len(i):
                va.append(roc_auc_score(y[i], a[i]))
                vb.append(roc_auc_score(y[i], b[i]))
        if va:
            d.append(np.mean(vb) - np.mean(va))
    lo, hi = np.percentile(d, [2.5, 97.5])
    return round(float(lo), 4), round(float(hi), 4)


def weights(df, wt):
    return df["region"].map(lambda r: wt["results_" + r]).values


def main():
    parts, wt = load()
    allc = pd.concat([p.assign(region=name(d)) for d, p in parts.items()], ignore_index=True)
    allc["d"] = allc["day"].astype(str).str[:10]
    out = {"K": K, "boot": BOOT, "zones": ZONE, "strict_time": {}, "loro": {}}
    for t in TARGETS:
        out["strict_time"][t], out["loro"][t] = {}, {}
        for r in sorted(allc["region"].unique()):
            reg = allc[allc["region"] == r]
            rest = allc[allc["region"] != r]
            days = sorted(reg["d"].unique())
            cut = days[len(days) // 2]
            halves = [(reg[reg["d"] < cut], reg[reg["d"] >= cut]), (reg[reg["d"] >= cut], reg[reg["d"] < cut])]
            ys, S = [], {k: [] for k in "abcd"}
            for tr_own, te in halves:
                y = te[t].values
                if not ok(y) or tr_own[t].sum() < MIN_POS:
                    continue
                tr = pd.concat([rest, tr_own], ignore_index=True)
                pooled = fit(tr, t, w=weights(tr, wt))
                own = fit(tr_own, t)
                ys.append(y)
                S["a"].append(score(pooled, te))
                S["b"].append(score(own, te))
                S["c"].append(score(partial(own, pooled, tr_own[t].sum()), te))
                S["d"].append(score_zone(fit_zone(tr, t, weights(tr, wt)), te, t))
            if not ys:
                out["strict_time"][t][r] = None
                print("strict", t, r, "- too few fires")
                continue
            row = {"fires": int(reg[t].sum())}
            for k in "abcd":
                row[k] = round(float(np.mean([roc_auc_score(y, s) for y, s in zip(ys, S[k])])), 4)
            for k in "bcd":
                lo, hi = boot_diff(ys, S["a"], S[k])
                row[k + "_vs_a"] = [lo, hi]
                row[k + "_win"] = bool(lo > 0)
            out["strict_time"][t][r] = row
            print("strict", t, r, row, flush=True)
            # leave-one-region-out: only a) and d) can score an unseen territory
            y = reg[t].values
            if ok(y):
                ws = weights(rest, wt)
                sa = score(fit(rest, t, w=ws), reg)
                sd = score_zone(fit_zone(rest, t, ws), reg, t)
                lo, hi = boot_diff([y], [sa], [sd])
                out["loro"][t][r] = {"a": round(float(roc_auc_score(y, sa)), 4), "d": round(float(roc_auc_score(y, sd)), 4),
                                     "d_vs_a": [lo, hi], "d_win": bool(lo > 0)}
                print("loro", t, r, out["loro"][t][r], flush=True)
    wins = {k: sum(bool(v and v.get(k + "_win")) for v in out["strict_time"]["fire"].values()) for k in "bcd"}
    wins["d_loro"] = sum(v["d_win"] for v in out["loro"]["fire"].values())
    out["wins_fire"] = wins
    out["change_predict"] = any(v >= 3 for v in wins.values())
    os.makedirs("results", exist_ok=True)
    json.dump(out, open(paths.RESULTS / "region_algo.json", "w"), indent=1, ensure_ascii=False)
    print("wins (fire):", wins, "-> change predict.py:", out["change_predict"])
    plot(out)


def plot(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    st = {r: v for r, v in out["strict_time"]["fire"].items() if v}
    regs = list(st)
    lab = {"a": "one model (now)", "b": "own model", "c": "partial pooling", "d": "+ climate zone"}
    col = {"a": "#7a7a7a", "b": "#d9822b", "c": "#2b7bd9", "d": "#3a9a5b"}
    x = np.arange(len(regs))
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for i, k in enumerate("abcd"):
        ax.bar(x + (i - 1.5) * 0.2, [st[r][k] for r in regs], 0.2, label=lab[k], color=col[k])
    ax.axhline(0.5, color="#bbb", lw=1, ls="--")
    ax.set_xticks(x)
    ax.set_xticklabels(regs, rotation=20)
    ax.set_ylim(0.45, max(0.85, max(st[r][k] for r in regs for k in "abcd") + 0.03))
    ax.set_ylabel("AUC, any fire (later/earlier days)")
    ax.set_title("One model for all territories vs an algorithm per territory")
    ax.legend(fontsize=8, ncol=4, loc="upper center")
    fig.tight_layout()
    fig.savefig(paths.RESULTS / "region_algo.png", dpi=130)


if __name__ == "__main__":
    main()
