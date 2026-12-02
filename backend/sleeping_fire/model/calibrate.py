"""CAN WE TRUST THE PERCENTAGES? (calibration check, English summary for the GENIUS final)
What it does: for every region, trains the model on ALL OTHER regions, predicts the
  held-out region, then sorts the predictions into 10 bins (0-10%, 10-20%, ...).
  In each bin it compares the average predicted chance with the real share of fires.
  If the model is honest, "30%" cells really burn about 30% of the time.
Input:  results/regions/<region>/cells.csv (same data as train.py). Reads model.json and adds
  only the two calibration numbers per target; the model weights are not touched.
Output: results/calibration.png (reliability curve, raw vs recalibrated), results/calibration.json
  (Brier scores, AUC by region with 95% intervals) and the recalibration numbers a, b saved
  into backend/trained/model.json as fire.calib / holdover.calib, plus fire.calib_group =
  one Platt pair for the east (east US + east Canada) and one for the west; predict.py
  uses the pair of the cell's place (config.calib_group). СВІТ-52: if the honest check passes,
  also fire.calib_elev = [a, b, c_mid, c_up] per group and fire.elev_edges = 33/67% elevation
  of every region, so lowlands and mountains of a region get honest % (predict.py).
Brier score = average of (predicted - real)^2. Lower is better. We compare it with
  a "lazy" forecast that always says the base rate (the share of fires in training).
СВІТ-69: the held-out pool is the live model's whole pool (base regions + seasons, as train.py);
  a held-out part never learns from its twin "same place, same year" (place_year), and the
  group pairs come from all parts of the group (research/calib_seasons.py --fix: 7/10 checks).
Run: python -m sleeping_fire calibrate
"""
import hashlib
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from sleeping_fire import paths
from sleeping_fire.config import SEASONS, group_of
from sleeping_fire.model.train import FEATS, fit, load_regions, load_seasons
from sleeping_fire.sources.weather_history import add_extra

TARGETS = ("fire", "holdover")
LOO_CACHE = paths.RESULTS / "loo_z.npz"
TRAIN_CODE = paths.ROOT / "backend" / "sleeping_fire" / "model" / "train.py"
CAPS = np.round(np.arange(0.02, 0.301, 0.01), 2)      # ceilings tried by the "capped" fix
BINS = np.linspace(0, 1, 11)                         # 0-10 %, 10-20 % ... of the reliability curve
COLOURS = {"raw": "#adb5bd", "calibrated": "#d9480f", "simple": "#1971c2"}   # the rest is not drawn
FIX_NAMES = ("raw", "calibrated", "simple", "platt_region", "isotonic", "capped", "platt_sq")
BASE_YEAR = 2024                                     # the base regions are July 2024


# ---------- small maths ----------

def place_year(d):
    """'results_west_aug' -> ('west', 2024): which place and year a part covers.
    Two parts with the same place_year are twins: one never learns from the other."""
    name = paths.region_name(d)
    if name in SEASONS:
        return SEASONS[name][0], SEASONS[name][1].year
    return name, BASE_YEAR


def live_pool():
    """Everything the live model learns on (train.main): base regions + seasons."""
    return {**load_regions(), **load_seasons()}


def logit(m, df):
    """Same maths as predict.py: standardise, weighted sum -> z (before the sigmoid)."""
    z = (df[m["features"]].values - np.array(m["mean"])) / np.array(m["scale"])
    return z @ np.array(m["coef"]) + m["intercept"]


def sig(z):
    return 1 / (1 + np.exp(-z))


def brier(p, y):
    """Average of (predicted - real)^2. Lower is better."""
    return float(np.mean((p - y) ** 2))


def platt(z, y):
    """RECALIBRATION (Platt scaling): one more tiny logistic regression with ONE input,
    the model's own z. It learns two numbers a, b so that sigmoid(a*z + b) matches how
    often cells really burned. It keeps the ORDER of cells, only fixes the %."""
    lr = LogisticRegression(C=1e6, max_iter=1000).fit(z.reshape(-1, 1), y)
    return float(lr.coef_[0][0]), float(lr.intercept_[0])


def boot_ci(y, p, reps=500, seed=0):
    """BOOTSTRAP: is a 0.01 AUC difference real or just luck? Draw the region's cells
    WITH replacement 500 times, recompute AUC each time; the middle 95% of those AUCs
    is the interval. Wide interval = few fires = the number is shaky.
    Speed: sort the predictions ONCE. A resample is just "how many times each cell was
    drawn" (weights), so AUC = weighted share of (fire, no-fire) pairs ranked correctly,
    ties count half - the same number roc_auc_score gives, in O(n)."""
    rng = np.random.default_rng(seed)
    n, aucs = len(y), []
    y = np.asarray(y, dtype=float)
    u, inv = np.unique(p, return_inverse=True)
    for _ in range(reps):
        i = rng.integers(0, n, n)
        w = np.bincount(i, minlength=n)
        pos = np.bincount(inv, weights=w * y, minlength=len(u))
        neg = np.bincount(inv, weights=w * (1 - y), minlength=len(u))
        P, N = pos.sum(), neg.sum()
        if P > 0 and N > 0:
            below = np.cumsum(neg) - neg
            aucs.append(float((pos * (below + 0.5 * neg)).sum() / (P * N)))
    lo, hi = np.percentile(aucs, [2.5, 97.5])
    return [round(float(lo), 3), round(float(hi), 3)]


# ---------- elevation third inside a region (СВІТ-49/51/52) ----------
# The model promised too little in a region's lowlands (0.45x) and too much in its mountains
# (1.45x). Fix: Platt that also knows the cell's elevation third INSIDE its own region:
#     chance = sigmoid(a*z + b + c_mid*[middle third] + c_up*[upper third])
ELEV_LIMITS = (1 / 1.5, 1.5)     # every third must promise 0.67x..1.5x of the real fire share
ELEV_MAX_AUC_DROP = 0.02         # and no region's fire AUC may fall more than this (noise level)
# СВІТ-70: a fall of 0.013-0.019 in four western parts was NOT noise (paired bootstrap,
# backend/research/elev_noise.py). So also: no part may lose more than ELEV_REAL_DROP
# of AUC with the whole 95% interval of the change below zero.
ELEV_REAL_DROP = 0.01


def paired_auc_ci(y, p_old, p_new, reps=200, seed=0):
    """95% interval of AUC(new) - AUC(old), both scored on the SAME resampled cells."""
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(reps):
        i = rng.integers(0, len(y), len(y))
        if 0 < y[i].sum() < len(i):
            diffs.append(roc_auc_score(y[i], p_new[i]) - roc_auc_score(y[i], p_old[i]))
    return [round(float(v), 4) for v in np.percentile(diffs, [2.5, 97.5])]


def elev_edges(parts):
    """33% and 67% elevation of every region, {"west": [m, m], ...}; predict.py uses them."""
    return {paths.region_name(d): [round(float(x), 1) for x in np.percentile(df["elev_m"], [100 / 3, 200 / 3])]
            for d, df in parts.items()}


def third_of(elev, edges):
    """0 = lower, 1 = middle, 2 = upper third of the region's elevation."""
    return np.digitize(np.asarray(elev, float), edges)


def platt_elev(z, third, y):
    """Four numbers [a, b, c_mid, c_up] (the lower third is the baseline)."""
    X = np.column_stack([z, third == 1, third == 2]).astype(float)
    lr = LogisticRegression(C=1e6, max_iter=1000).fit(X, y)
    a, c_mid, c_up = lr.coef_[0]
    return [float(a), float(lr.intercept_[0]), float(c_mid), float(c_up)]


def apply_elev(coef, z, third):
    a, b, c_mid, c_up = coef
    return sig(a * z + b + c_mid * (third == 1) + c_up * (third == 2))


WEIGHT_KEYS = ("features", "mean", "scale", "coef", "intercept")


def model_fingerprint(model):
    """sha256 of the parts of model.json that train.py sets (not calib, not dates):
    tells which weights the calibration belongs to (test_calib.py compares it, not file times)."""
    part = {t: {k: model.get(t, {}).get(k) for k in WEIGHT_KEYS} for t in TARGETS}
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()[:16]


# ---------- leave one region out ----------

def loo_key(parts, targets):
    """Fingerprint of everything the leave-one-region-out models depend on:
    the data itself (features + answers), the feature list and train.py's code."""
    h = hashlib.sha256(json.dumps([FEATS, list(targets)]).encode())
    h.update(open(TRAIN_CODE, "rb").read())
    for d in sorted(parts):
        cols = [c for c in dict.fromkeys(FEATS + list(targets)) if c in parts[d]]
        h.update(d.encode())
        h.update(pd.util.hash_pandas_object(parts[d][cols], index=False).values.tobytes())
    return h.hexdigest()


def loo_z(parts, targets=TARGETS):
    """Leave one region out: raw z and base rate for every held-out cell.

    Training 2 models x 8 regions is the slow part, so the result is cached in
    results/loo_z.npz and reused while the data and code are unchanged
    (calibrate.py and platt_by_region.py share it)."""
    key = loo_key(parts, targets)
    if os.path.exists(LOO_CACHE):
        c = np.load(LOO_CACHE, allow_pickle=False)
        if str(c["key"]) == key:
            print("loo cache: reuse", LOO_CACHE)
            zs = {t: {d: c[f"z|{t}|{d}"] for d in parts} for t in targets}
            lazy = {t: {d: c[f"b|{t}|{d}"] for d in parts} for t in targets}
            return zs, lazy
    zs = {t: {} for t in targets}
    lazy = {t: {} for t in targets}
    for held in parts:
        train = pd.concat([parts[d] for d in parts if place_year(d) != place_year(held)], ignore_index=True)
        # Exactly like predict.py: clamp to the 1%..99% range seen in training.
        q = train[FEATS].quantile([0.01, 0.99])
        test = parts[held].copy()
        test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
        for t in targets:
            m = fit(train, t)
            zs[t][held] = logit(m, test)
            lazy[t][held] = np.full(len(test), m["base_rate"])
    os.makedirs(paths.RESULTS, exist_ok=True)
    arrays = {f"z|{t}|{d}": zs[t][d] for t in targets for d in parts}
    arrays.update({f"b|{t}|{d}": lazy[t][d] for t in targets for d in parts})
    np.savez(LOO_CACHE, key=np.array(key), **arrays)
    print("loo cache: saved", LOO_CACHE)
    return zs, lazy


class HeldOut:
    """Predictions for every region made by a model that never saw that region,
    and the ways to turn them into percentages. Every fix learns its numbers on the
    OTHER regions only, so the held-out region never helps choose them."""

    def __init__(self, parts):
        self.parts = parts
        self.zs, self.lazy = loo_z(parts)
        self.ys = {t: {d: parts[d][t].values.astype(float) for d in parts} for t in self.zs}
        self.edges = elev_edges(parts)
        self.thirds = {d: third_of(parts[d]["elev_m"].values, self.edges[paths.region_name(d)]) for d in parts}

    def others(self, held):
        return [d for d in self.parts if place_year(d) != place_year(held)]

    def same_group(self, held):
        """Other regions of the held-out region's calibration group (all others if it is alone)."""
        return [o for o in self.others(held) if group_of(o) == group_of(held)] or self.others(held)

    def group_platt(self, held):
        """What the map did before СВІТ-52: the group's Platt pair, learned on the group's other regions."""
        a, b = platt(*self.z_y("fire", self.same_group(held)))
        return sig(a * self.zs["fire"][held] + b)

    def group_elev(self, held):
        """СВІТ-52: the group's Platt with the elevation-third shift, learned on the group's other regions."""
        ds = self.same_group(held)
        coef = platt_elev(np.concatenate([self.zs["fire"][d] for d in ds]),
                          np.concatenate([self.thirds[d] for d in ds]),
                          np.concatenate([self.ys["fire"][d] for d in ds]))
        return apply_elev(coef, self.zs["fire"][held], self.thirds[held])

    def z_y(self, t, regions):
        return (np.concatenate([self.zs[t][d] for d in regions]),
                np.concatenate([self.ys[t][d] for d in regions]))

    def raw(self, t, held):
        return sig(self.zs[t][held])

    def calibrated(self, t, held):
        """Platt a, b learned on the other regions, used on this one."""
        a, b = platt(*self.z_y(t, self.others(held)))
        return sig(a * self.zs[t][held] + b)

    def simple(self, held):
        """SIMPLER SLEEPING-FIRE MODEL: chance of any fire x the share of fires that were
        "sleeping" (holdover) in the OTHER regions. No separate holdover model at all."""
        others = self.others(held)
        share = (sum(self.ys["holdover"][d].sum() for d in others)
                 / max(1.0, sum(self.ys["fire"][d].sum() for d in others)))
        return self.calibrated("fire", held) * share

    def region_level(self, t, d):
        """How "hot" the model thinks a whole region is: logit of its mean predicted chance.
        Uses NO labels of that region, so it is fair to use on a held-out region."""
        m = float(np.clip(sig(self.zs[t][d]).mean(), 1e-6, 1 - 1e-6))
        return np.full(len(self.zs[t][d]), np.log(m / (1 - m)))

    def platt_region(self, t, held):
        """ALTERNATIVE FIX A: Platt with a third number c * region_level."""
        others = self.others(held)
        z_o, y_o = self.z_y(t, others)
        X = np.column_stack([z_o, np.concatenate([self.region_level(t, d) for d in others])])
        lr = LogisticRegression(C=1e6, max_iter=1000).fit(X, y_o)
        return lr.predict_proba(np.column_stack([self.zs[t][held], self.region_level(t, held)]))[:, 1]

    def isotonic(self, t, held):
        """ALTERNATIVE FIX B: isotonic regression (a staircase that only goes up)."""
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(*self.z_y(t, self.others(held)))
        return iso.predict(self.zs[t][held])

    def capped(self, t, held):
        """ALTERNATIVE FIX C: a hard ceiling on the shown %. Platt a, b AND the ceiling c are
        learned on the other regions, then p_show = min(p, c) on the held-out one."""
        z_o, y_o = self.z_y(t, self.others(held))
        a, b = platt(z_o, y_o)
        p_o = sig(a * z_o + b)
        cap = float(CAPS[int(np.argmin([brier(np.minimum(p_o, c), y_o) for c in CAPS]))])
        return np.minimum(sig(a * self.zs[t][held] + b), cap)

    def platt_sq(self, t, held):
        """ALTERNATIVE FIX D: a "soft" ceiling, Platt with z and z^2 (the curve can bend down)."""
        z_o, y_o = self.z_y(t, self.others(held))
        lr = LogisticRegression(C=1e6, max_iter=1000).fit(np.column_stack([z_o, z_o ** 2]), y_o)
        z = self.zs[t][held]
        return lr.predict_proba(np.column_stack([z, z ** 2]))[:, 1]


# ---------- which fix the map uses ----------

def choose_fixes(h):
    """Platt numbers learned on ALL held-out predictions, then the honest question:
    IS THE FIX WORTH IT? (14.11: after east US joined, raw fire % beat Platt.) Compare the
    Brier of raw vs honestly-calibrated inside each held-out region; if raw wins in at least
    3 regions, the map shows raw % (a, b = 1, 0 means "no change").
    For sleeping fires both sides are clamped "sleeping <= any fire", with the fire %
    exactly as the map shows it; "simple" (what the map draws) is listed for reference."""
    calib = {t: platt(*h.z_y(t, h.parts)) for t in h.zs}
    fire_wins = {d: bool(brier(h.raw("fire", d), h.ys["fire"][d]) < brier(h.calibrated("fire", d), h.ys["fire"][d]))
                 for d in h.parts}
    fire_off = sum(fire_wins.values()) >= 3
    if fire_off:
        calib["fire"] = (1.0, 0.0)
    ho_wins, ho_brier = {}, {}
    for d in h.parts:
        y = h.ys["holdover"][d]
        pf = h.raw("fire", d) if fire_off else h.calibrated("fire", d)
        b_raw = brier(np.minimum(h.raw("holdover", d), pf), y)
        b_cal = brier(np.minimum(h.calibrated("holdover", d), pf), y)
        ho_wins[d] = bool(b_raw < b_cal)
        ho_brier[d] = {"sleeping": int(y.sum()), "raw": round(b_raw, 7), "calibrated": round(b_cal, 7),
                       "simple": round(brier(h.simple(d), y), 7),
                       "lazy": round(brier(h.lazy["holdover"][d], y), 7)}
    ho_off = sum(ho_wins.values()) >= 3
    if ho_off:
        calib["holdover"] = (1.0, 0.0)
    checks = {"fire": {"raw_beats_platt_by_region": fire_wins, "platt_off": fire_off,
                       "group_brier_by_region": group_brier(h)},
              "holdover": {"raw_beats_platt_by_region": ho_wins, "platt_off": ho_off, "brier_by_region": ho_brier}}
    return calib, checks


def group_pairs(h):
    """СВІТ-35: one Platt pair per calibration group (east / west), learned on ALL held-out
    predictions of that group. predict.py picks the pair by the cell's place. Why not the
    raw %: in the top 20 % risk cells raw expects 370 fires in the west (real 477) and 148 in
    the east US (real 3); the group pairs make that 488 and 116 (calib_bins.py --live)."""
    pairs = {}
    for g in ("east", "west"):
        ds = [d for d in h.parts if group_of(d) == g]
        if ds:
            pairs[g] = [round(float(v), 4) for v in platt(*h.z_y("fire", ds))]
    return pairs


def group_brier(h):
    """Honest Brier of the group fix per region (pair learned on the OTHER regions of the same
    group) next to raw, so calibration.json shows what the group pairs cost or win."""
    out = {}
    for d in h.parts:
        ds = [o for o in h.others(d) if group_of(o) == group_of(d)] or h.others(d)
        a, b = platt(*h.z_y("fire", ds))
        y = h.ys["fire"][d]
        out[d] = {"group": group_of(d), "raw": round(brier(h.raw("fire", d), y), 7),
                  "group_platt": round(brier(sig(a * h.zs["fire"][d] + b), y), 7)}
    return out


def elev_check(h):
    """Honest test of the elevation fix: every region gets the numbers learned on the OTHER
    regions of its group. Ratio predicted/real per third (all regions together) and fire AUC
    per region, old group Platt vs group Platt + third. Decided per group (east / west):
    use_groups = the groups where the fix passes both rules (all thirds 0.67-1.5x AND both
    better than or equal to the old pair's worst third, no region's AUC down > 0.02,
    СВІТ-70: no region losing > 0.01 AUC outside bootstrap noise)."""
    old = {d: h.group_platt(d) for d in h.parts}
    new = {d: h.group_elev(d) for d in h.parts}
    out, use = {}, []
    for g in ("east", "west"):
        ds = [d for d in h.parts if group_of(d) == g]
        if not ds:
            continue
        y = np.concatenate([h.ys["fire"][d] for d in ds])
        t = np.concatenate([h.thirds[d] for d in ds])
        res = {}
        for name, p in (("group", old), ("group_elev", new)):
            p_all = np.concatenate([p[d] for d in ds])
            res[name] = {"ratio_by_third": {k: round(float(p_all[t == i].mean() / max(y[t == i].mean(), 1e-9)), 2)
                                            for i, k in enumerate(("lower", "middle", "upper"))},
                         "auc_by_region": {d: round(float(roc_auc_score(h.ys["fire"][d], p[d])), 4) for d in ds
                                           if 0 < h.ys["fire"][d].sum() < len(p[d])}}
        drop = {d: round(res["group_elev"]["auc_by_region"][d] - res["group"]["auc_by_region"][d], 4)
                for d in res["group"]["auc_by_region"]}
        lo, hi = ELEV_LIMITS
        ok = all(lo <= r <= hi for r in res["group_elev"]["ratio_by_third"].values())
        ci = {d: paired_auc_ci(h.ys["fire"][d], old[d], new[d]) for d in drop}
        real = [d for d in drop if drop[d] < -ELEV_REAL_DROP and ci[d][1] < 0]
        res.update({"auc_change": drop, "auc_change_ci95": ci, "real_auc_loss": real, "thirds_ok": ok,
                    "use": bool(ok and not real and min(drop.values(), default=0) >= -ELEV_MAX_AUC_DROP)})
        out[g] = res
        if res["use"]:
            use.append(g)
    out["use_groups"] = use
    return out


def group_elev_pairs(h):
    """[a, b, c_mid, c_up] per group, learned on ALL held-out predictions of that group."""
    out = {}
    for g in ("east", "west"):
        ds = [d for d in h.parts if group_of(d) == g]
        if ds:
            coef = platt_elev(np.concatenate([h.zs["fire"][d] for d in ds]),
                              np.concatenate([h.thirds[d] for d in ds]),
                              np.concatenate([h.ys["fire"][d] for d in ds]))
            out[g] = [round(v, 4) for v in coef]
    return out


def held_out_predictions(h, target):
    """Every fix's percentage for every held-out cell, regions one after another."""
    names = ("raw", "calibrated") + (("simple",) if target == "holdover"
                                     else ("platt_region", "isotonic", "capped", "platt_sq"))
    res = {}
    for name in names:
        p_all = []
        for held in h.parts:
            if name == "simple":
                p = h.simple(held)
            elif name in ("raw", "calibrated"):
                p = getattr(h, name)(target, held)
                if target == "holdover":   # a sleeping fire can never be more likely than any fire
                    p = np.minimum(p, getattr(h, name)("fire", held))
            else:
                p = getattr(h, name)(target, held)
            p_all.append(p)
        res[name] = np.concatenate(p_all)
    return res


def score(h, target, p, y, brier_lazy):
    """Brier, AUC (pooled and inside each region with 95% interval) and the reliability bins."""
    b = brier(p, y)
    # AUC INSIDE EACH REGION: the pooled AUC mixes regions with different base rates
    # (Platt shifts each region's %), so it can drop even though the order inside a
    # region never changes. Per-region AUC is the fair number.
    per, ci, start = {}, {}, 0
    for d in h.parts:
        yd = h.ys[target][d]
        pd_ = p[start:start + len(yd)]
        start += len(yd)
        if 0 < yd.sum() < len(yd):
            per[d] = round(float(roc_auc_score(yd, pd_)), 4)
            ci[d] = boot_ci(yd, pd_)
    # AUC: does the model put real fires ABOVE non-fires? 0.5 = coin toss.
    auc = float(roc_auc_score(y, p)) if 0 < y.sum() < len(y) else float("nan")
    idx = np.clip(np.digitize(p, BINS) - 1, 0, 9)
    rows = [(p[idx == k].mean(), y[idx == k].mean(), int((idx == k).sum()))
            for k in range(10) if (idx == k).sum() >= 5]      # tiny bins are pure noise, skip them
    # Regions with < 30 fires: the AUC is still stored (README cites it with a warning),
    # but listed in "auc_few_fires" so nobody reads it as a solid number.
    few = [d for d in h.parts if 0 < h.ys[target][d].sum() < 30]
    entry = {"auc_few_fires": few, "brier": round(b, 5), "skill": round(1 - b / brier_lazy, 4), "auc": round(auc, 4),
             "auc_by_region": per, "auc_ci95_by_region": ci,
             "auc_region_mean": round(float(np.mean(list(per.values()))), 4) if per else None,
             "bins": [(round(a, 4), round(c, 4), n) for a, c, n in rows]}
    return entry, rows, b, auc


def bin_10_20(h, p, y):
    """WHO IS IN THE 10-20% BIN? It is over-confident, so check whether these rare high-%
    cells come from one region or one stormy day (then the bin is noise). Then drop each
    of the top-5 days one at a time and recompute forecast vs burned."""
    allc = pd.concat([h.parts[d].assign(region=d) for d in h.parts], ignore_index=True)
    sel = (p >= 0.1) & (p < 0.2)
    b = allc[sel]
    dry = [c for c in ("dry_days", "dry_days_before") if c in b.columns]
    out = {"cells": int(sel.sum()), "burned": int(y[sel].sum()),
           "by_region": {r: [int(n), int(b[b.region == r]["fire"].sum())] for r, n in b.region.value_counts().items()},
           "days": int(b["day"].nunique()),
           "top_days": {str(k)[:10]: int(v) for k, v in b["day"].value_counts().head(5).items()},
           "mean_flashes": round(float(np.expm1(b["log_flashes"]).mean()), 1),
           "mean_flashes_all": round(float(np.expm1(allc["log_flashes"]).mean()), 1),
           "mean_dry_days": round(float(b[dry[0]].mean()), 1) if dry else None,
           "mean_dry_days_all": round(float(allc[dry[0]].mean()), 1) if dry else None}
    yb, pb = y[sel], p[sel]
    dkey = b["day"].astype(str).str[:10].values
    per_day = {dd: [int((dkey == dd).sum()), int(yb[dkey == dd].sum()), round(float(pb[dkey == dd].mean()), 4)]
               for dd in sorted(set(dkey))}
    drop = {dd: {"cells": int((dkey != dd).sum()), "forecast": round(float(pb[dkey != dd].mean()), 4),
                 "burned_share": round(float(yb[dkey != dd].mean()), 4)}
            for dd in out["top_days"]}
    out.update({"forecast": round(float(pb.mean()), 4), "burned_share": round(float(yb.mean()), 4),
                "months": {k: int(v) for k, v in pd.Series(dkey).str[:7].value_counts().items()},
                "per_day": per_day, "drop_one_top_day": drop})
    return out


def reliability(h, calib, checks):
    """The report for both targets and the picture: one reliability curve per target."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    report = {}
    for ax, target in zip(axes, TARGETS):
        y = np.concatenate([h.ys[target][d] for d in h.parts])
        brier_lazy = brier(np.concatenate([h.lazy[target][d] for d in h.parts]), y)
        report[target] = {"brier_lazy": round(brier_lazy, 5), "cells": len(y),
                          "calib_a_b": [round(v, 4) for v in calib[target]], **checks[target]}
        ax.plot([0, 1], [0, 1], "--", color="grey", label="perfectly honest")
        tops = [0.05]
        for name, p in held_out_predictions(h, target).items():
            entry, rows, b, auc = score(h, target, p, y, brier_lazy)
            report[target][name] = entry
            if target == "fire" and name == "calibrated":
                report[target]["bin_10_20"] = bin_10_20(h, p, y)
            if rows and name in COLOURS:   # alternatives are only reported, not drawn
                xs, yv, _ = zip(*rows)
                ax.plot(xs, yv, "o-", color=COLOURS[name], label=f"{name}: Brier {b:.5f}, AUC {auc:.2f}")
                tops.append(max(max(xs), max(yv)) * 1.15)
                if name == "calibrated":
                    for x_, y_, n in rows:
                        ax.annotate(str(n), (x_, y_), textcoords="offset points", xytext=(4, -10), fontsize=7)
        top = max(tops)
        ax.set_xlim(0, top); ax.set_ylim(0, top)
        ax.set_title(f"{target} (always-base-rate Brier {brier_lazy:.5f})", fontsize=9)
        ax.set_xlabel("predicted chance"); ax.set_ylabel("real share that burned")
        ax.legend(fontsize=8)
    fig.suptitle("Can we trust the percentages? Train on other regions, test on the held-out one", fontsize=10)
    fig.tight_layout()
    return report, fig


# ---------- another month ----------

def season_holdout(parts):
    """DOES IT HOLD IN ANOTHER TIME? Like "leave one region out", but leave one MONTH out:
    train on all other months, test on it. Other months come from config.SEASONS; they are
    used here only, the live model never sees them. With one month of data we say so and,
    as a weaker stand-in, leave one WEEK out."""
    allc = pd.concat([p.assign(region=d) for d, p in parts.items()], ignore_index=True)
    day = allc["day"].astype(str).str[:10]
    months = sorted(day.str[:7].unique())
    out = {"months_in_data": months,
           "note": "only one month of data: season holdout impossible, week holdout used instead" if len(months) < 2 else ""}
    key = day.str[:7] if len(months) >= 2 else "w" + ((pd.to_datetime(day).dt.day - 1) // 7 + 1).astype(str)
    res = {}
    for k in sorted(key.unique()):
        tr, te = allc[key != k], allc[key == k].copy()
        q = tr[FEATS].quantile([0.01, 0.99])
        te[FEATS] = te[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
        row = {"cells": int(len(te)), "days": f"{day[key == k].min()}..{day[key == k].max()}"}
        for t in TARGETS:
            m = fit(tr, t)
            a, b = platt(logit(m, tr), tr[t].values.astype(float))   # learned on training months only
            p = sig(a * logit(m, te) + b)
            y = te[t].values.astype(float)
            lazy, b_ = brier(m["base_rate"], y), brier(p, y)
            per, ci = {}, {}
            for d in parts:
                here = (te["region"] == d).values
                if 0 < y[here].sum() < here.sum():
                    per[d] = float(roc_auc_score(y[here], p[here]))
                    ci[d] = boot_ci(y[here], p[here])
            top = np.argsort(p)[-max(1, len(p) // 100):]   # the 1% of cells the map would paint brightest
            row[t] = {"fires": int(y.sum()), "brier": round(b_, 5), "brier_lazy": round(lazy, 5),
                      "skill": round(1 - b_ / lazy, 4) if lazy else None,
                      "auc_region_mean": round(float(np.mean(list(per.values()))), 4) if per else None,
                      "forecast_mean": round(float(p.mean()), 5), "burned_share": round(float(y.mean()), 5),
                      "top1pct_forecast": round(float(p[top].mean()), 5), "top1pct_burned": round(float(y[top].mean()), 5),
                      "auc_by_region": {d: round(v, 4) for d, v in per.items()}, "auc_ci95_by_region": ci}
        res[k] = row
    out["by_period"] = res
    return out


def season_regions():
    """Other months of the same places (config.SEASONS) that already have cells and weather."""
    out = {}
    for d in ("results_" + name for name in SEASONS):
        cells, extra = paths.results_dir(d) / "cells.csv", paths.data_dir(d) / "weather_extra.csv"
        if cells.exists() and extra.exists():
            out[d] = add_extra(pd.read_csv(cells), paths.data_dir(d)).dropna(subset=FEATS)
    return out


# ---------- save ----------

def save(report, calib, h):
    """Save a, b (learned on ALL held-out predictions) into model.json; predict.py applies them.
    train.py rewrites model.json, so this step runs again after every training."""
    model = json.load(open(paths.MODEL))
    report["model_fingerprint"] = model_fingerprint(model)
    json.dump(report, open(paths.RESULTS / "calibration.json", "w"), indent=1)
    for t in calib:
        model[t]["calib"] = report[t]["calib_a_b"]
    model["fire"]["calib_group"] = report["fire"]["calib_group"] = group_pairs(h)
    # СВІТ-52: the elevation-third fix goes into model.json only if the honest check passed;
    # without "calib_elev" predict.py simply keeps using calib_group.
    model["fire"].pop("calib_elev", None)
    model["fire"].pop("elev_edges", None)
    use = report["fire"]["elev_check"]["use_groups"]
    if use:
        pairs = {g: c for g, c in group_elev_pairs(h).items() if g in use}
        model["fire"]["calib_elev"] = report["fire"]["calib_elev"] = pairs
        model["fire"]["elev_edges"] = h.edges
    # The map uses the SIMPLE sleeping-fire model (13.11: as good as the own model by
    # per-region AUC, 0.684 vs 0.682, and far easier to explain): sleeping chance =
    # chance of any fire x share of fires that were sleeping (here: all regions).
    model["holdover_share"] = round(float(sum(h.ys["holdover"][d].sum() for d in h.parts)
                                          / max(1.0, sum(h.ys["fire"][d].sum() for d in h.parts))), 4)
    json.dump(model, open(paths.MODEL, "w"), indent=1)


def print_report(report):
    print("season holdout:", json.dumps(report["season_holdout"]))
    for t in TARGETS:
        r = report[t]
        print(t, "lazy", r["brier_lazy"], "a,b", r["calib_a_b"])
        for name in FIX_NAMES:
            if name in r:
                e = r[name]
                print("  ", name, "Brier", e["brier"], "skill", e["skill"], "AUC", e["auc"], "AUC by region",
                      e["auc_by_region"], "n<30 (noise):", e.get("auc_few_fires"), "95% CI", e["auc_ci95_by_region"],
                      "mean", e["auc_region_mean"], "bins", e["bins"])


def main():
    parts = live_pool()
    print("live model trained on:", json.load(open(paths.MODEL))["trained_on"])
    h = HeldOut(parts)
    calib, checks = choose_fixes(h)
    report, fig = reliability(h, calib, checks)
    os.makedirs(paths.RESULTS, exist_ok=True)
    fig.savefig(paths.RESULTS / "calibration.png", dpi=120)
    report["fire"]["elev_check"] = elev_check(h)
    report["season_holdout"] = season_holdout({**parts, **season_regions()})
    save(report, calib, h)
    print("elevation fix:", json.dumps(report["fire"]["elev_check"]))
    print_report(report)


if __name__ == "__main__":
    main()
