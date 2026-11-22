"""CAN WE TRUST THE PERCENTAGES? (calibration check, English summary for the GENIUS final)
What it does: for every region, trains the model on ALL OTHER regions, predicts the
  held-out region, then sorts the predictions into 10 bins (0-10%, 10-20%, ...).
  In each bin it compares the average predicted chance with the real share of fires.
  If the model is honest, "30%" cells really burn about 30% of the time.
Input:  results*/cells.csv (same data as train.py). Reads model.json and adds only
  the two calibration numbers per target; the model weights are not touched.
Output: results/calibration.png (reliability curve, raw vs recalibrated), Brier scores,
  and the recalibration numbers a, b saved into model.json as fire.calib / holdover.calib.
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
from config import keep_own_country, SEASONS
import os
from sklearn.linear_model import LogisticRegression
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score
from get_weather_extra import add_extra


def logit(m, df):
    # Same maths as predict.py: standardise, weighted sum -> z (before the sigmoid).
    z = (df[m["features"]].values - np.array(m["mean"])) / np.array(m["scale"])
    return z @ np.array(m["coef"]) + m["intercept"]


def sig(z):
    return 1 / (1 + np.exp(-z))


LOO_CACHE = os.path.join("results", "loo_z.npz")


def loo_key(parts, targets):
    # Fingerprint of everything the leave-one-region-out models depend on:
    # the data itself (features + answers), the feature list and train.py's code.
    import hashlib
    h = hashlib.sha256(json.dumps([FEATS, list(targets)]).encode())
    h.update(open("train.py", "rb").read())
    for d in sorted(parts):
        cols = [c for c in dict.fromkeys(FEATS + list(targets)) if c in parts[d]]
        h.update(d.encode())
        h.update(pd.util.hash_pandas_object(parts[d][cols], index=False).values.tobytes())
    return h.hexdigest()


def loo_z(parts, targets=("fire", "holdover")):
    """Leave one region out: raw z and base rate for every held-out cell.

    Training 2 models x 8 regions is the slow part, so the result is cached in
    results/loo_z.npz and reused while the data and code are unchanged
    (calib.py and platt_by_region.py share it)."""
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
        train = pd.concat([parts[d] for d in parts if d != held], ignore_index=True)
        # Exactly like predict.py: clamp to the 1%..99% range seen in training.
        q = train[FEATS].quantile([0.01, 0.99])
        test = parts[held].copy()
        test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
        for t in targets:
            m = fit(train, t)
            zs[t][held] = logit(m, test)
            lazy[t][held] = np.full(len(test), m["base_rate"])
    os.makedirs("results", exist_ok=True)
    arrays = {f"z|{t}|{d}": zs[t][d] for t in targets for d in parts}
    arrays.update({f"b|{t}|{d}": lazy[t][d] for t in targets for d in parts})
    np.savez(LOO_CACHE, key=np.array(key), **arrays)
    print("loo cache: saved", LOO_CACHE)
    return zs, lazy


def boot_ci(y, p, reps=500, seed=0):
    # BOOTSTRAP: is a 0.01 AUC difference real or just luck? Draw the region's cells
    # WITH replacement 500 times, recompute AUC each time; the middle 95% of those
    # AUCs is the interval. Wide interval = few fires = the number is shaky.
    # Speed: sort the predictions ONCE. A resample is just "how many times each cell
    # was drawn" (weights), so AUC = weighted share of (fire, no-fire) pairs ranked
    # correctly, ties count half - the same number roc_auc_score gives, in O(n).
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


def platt(z, y):
    # RECALIBRATION (Platt scaling): one more tiny logistic regression with ONE input,
    # the model's own z. It learns two numbers a, b so that sigmoid(a*z + b) matches
    # how often cells really burned. It keeps the ORDER of cells, only fixes the %.
    lr = LogisticRegression(C=1e6, max_iter=1000).fit(z.reshape(-1, 1), y)
    return float(lr.coef_[0][0]), float(lr.intercept_[0])


def season_holdout(parts):
    # DOES IT HOLD IN ANOTHER TIME? Like "leave one region out", but leave one MONTH
    # out: train on all other months, test on it. The second month is August 2024 in the
    # western US (config.SEASONS); it is used here only, the live model never sees it.
    # With one month of data we say so and, as a weaker stand-in, leave one WEEK out.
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
        for t in ("fire", "holdover"):
            m = fit(tr, t)
            z = logit(m, tr)
            a, b = platt(z, tr[t].values.astype(float))   # recalibration learned on training weeks only
            p = sig(a * logit(m, te) + b)
            y = te[t].values.astype(float)
            lazy = float(np.mean((m["base_rate"] - y) ** 2))
            brier = float(np.mean((p - y) ** 2))
            per, ci = {}, {}
            for d in parts:
                here = (te["region"] == d).values
                if 0 < y[here].sum() < here.sum():
                    per[d] = float(roc_auc_score(y[here], p[here]))
                    ci[d] = boot_ci(y[here], p[here])
            top = np.argsort(p)[-max(1, len(p) // 100):]   # the 1% of cells the map would paint brightest
            row[t] = {"fires": int(y.sum()), "brier": round(brier, 5), "brier_lazy": round(lazy, 5),
                      "skill": round(1 - brier / lazy, 4) if lazy else None,
                      "auc_region_mean": round(float(np.mean(list(per.values()))), 4) if per else None,
                      "forecast_mean": round(float(p.mean()), 5), "burned_share": round(float(y.mean()), 5),
                      "top1pct_forecast": round(float(p[top].mean()), 5), "top1pct_burned": round(float(y[top].mean()), 5),
                      "auc_by_region": {d: round(v, 4) for d, v in per.items()}, "auc_ci95_by_region": ci}
        res[k] = row
    out["by_period"] = res
    return out


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(os.path.join(d, "cells.csv"))), "data" + d[7:]).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(os.path.join(d, "cells.csv"))}
    print("live model trained on:", json.load(open("model.json"))["trained_on"])
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    bins = np.linspace(0, 1, 11)
    report = {}
    # 1) Leave one region out: raw z for every held-out cell, fire and holdover.
    zs, lazy = loo_z(parts)
    ys = {t: {d: parts[d][t].values.astype(float) for d in parts} for t in zs}

    def calibrated(t, held):
        # 2) Honest test of the fix: a, b are learned on the OTHER regions' held-out
        # predictions, then used on this region (it never helped choose a, b).
        others = [d for d in parts if d != held]
        a, b = platt(np.concatenate([zs[t][d] for d in others]), np.concatenate([ys[t][d] for d in others]))
        return sig(a * zs[t][held] + b)

    def simple(held):
        # SIMPLER SLEEPING-FIRE MODEL: chance of any fire x the share of fires that were
        # "sleeping" (holdover) in the OTHER regions. No separate holdover model at all.
        others = [d for d in parts if d != held]
        share = sum(ys["holdover"][d].sum() for d in others) / max(1.0, sum(ys["fire"][d].sum() for d in others))
        return calibrated("fire", held) * share

    def region_level(t, d):
        # How "hot" the model thinks a whole region is: logit of its mean predicted chance.
        # Uses NO labels of that region, so it is fair to use on a held-out region.
        m = float(np.clip(sig(zs[t][d]).mean(), 1e-6, 1 - 1e-6))
        return np.full(len(zs[t][d]), np.log(m / (1 - m)))

    def platt_region(t, held):
        # ALTERNATIVE FIX A: Platt with a third number c * region_level, learned on others.
        others = [d for d in parts if d != held]
        X = np.column_stack([np.concatenate([zs[t][d] for d in others]), np.concatenate([region_level(t, d) for d in others])])
        lr = LogisticRegression(C=1e6, max_iter=1000).fit(X, np.concatenate([ys[t][d] for d in others]))
        return lr.predict_proba(np.column_stack([zs[t][held], region_level(t, held)]))[:, 1]

    def isotonic(t, held):
        # ALTERNATIVE FIX B: isotonic regression (a staircase that only goes up) on others.
        others = [d for d in parts if d != held]
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(
            np.concatenate([zs[t][d] for d in others]), np.concatenate([ys[t][d] for d in others]))
        return iso.predict(zs[t][held])

    CAPS = np.round(np.arange(0.02, 0.301, 0.01), 2)

    def best_cap(p, y):
        # The ceiling c with the lowest Brier for min(p, c). c = 0.30 means "no real cap".
        return float(CAPS[int(np.argmin([np.mean((np.minimum(p, c) - y) ** 2) for c in CAPS]))])

    def capped(t, held):
        # ALTERNATIVE FIX C: a hard ceiling on the shown %. Platt a, b AND the ceiling c are
        # learned only on the other regions, then p_show = min(p, c) on the held-out one.
        others = [d for d in parts if d != held]
        z_o, y_o = np.concatenate([zs[t][d] for d in others]), np.concatenate([ys[t][d] for d in others])
        a, b = platt(z_o, y_o)
        return np.minimum(sig(a * zs[t][held] + b), best_cap(sig(a * z_o + b), y_o))

    def platt_sq(t, held):
        # ALTERNATIVE FIX D: a "soft" ceiling, Platt with z and z^2 (the curve can bend down).
        others = [d for d in parts if d != held]
        z_o = np.concatenate([zs[t][d] for d in others])
        lr = LogisticRegression(C=1e6, max_iter=1000).fit(np.column_stack([z_o, z_o ** 2]),
                                                          np.concatenate([ys[t][d] for d in others]))
        return lr.predict_proba(np.column_stack([zs[t][held], zs[t][held] ** 2]))[:, 1]

    calib = {t: platt(np.concatenate(list(zs[t].values())), np.concatenate(list(ys[t].values()))) for t in zs}
    # IS THE FIX WORTH IT? (14.11: after east US joined, raw fire % beat Platt.) Compare
    # Brier of raw vs honestly-calibrated inside each held-out region; if raw wins in at
    # least 3 regions, the map shows raw fire % (a, b = 1, 0 means "no change").
    raw_wins = {}
    for d in parts:
        y_d = ys["fire"][d]
        raw_wins[d] = bool(np.mean((sig(zs["fire"][d]) - y_d) ** 2) < np.mean((calibrated("fire", d) - y_d) ** 2))
    fire_fix_off = sum(raw_wins.values()) >= 3
    if fire_fix_off:
        calib["fire"] = (1.0, 0.0)
    # SAME TEST FOR THE SLEEPING-FIRE MODEL (holdover.calib). Both sides are clamped
    # "sleeping <= any fire", with the fire % exactly as the map shows it (raw if the
    # fire fix is off). "simple" (what the map draws) is listed per region for reference.
    ho_wins, ho_brier = {}, {}
    for d in parts:
        y_d = ys["holdover"][d]
        pf = sig(zs["fire"][d]) if fire_fix_off else calibrated("fire", d)
        b_raw = float(np.mean((np.minimum(sig(zs["holdover"][d]), pf) - y_d) ** 2))
        b_cal = float(np.mean((np.minimum(calibrated("holdover", d), pf) - y_d) ** 2))
        b_simple = float(np.mean((simple(d) - y_d) ** 2))
        ho_wins[d] = bool(b_raw < b_cal)
        ho_brier[d] = {"sleeping": int(y_d.sum()), "raw": round(b_raw, 7), "calibrated": round(b_cal, 7),
                       "simple": round(b_simple, 7), "lazy": round(float(np.mean((lazy["holdover"][d] - y_d) ** 2)), 7)}
    holdover_fix_off = sum(ho_wins.values()) >= 3
    if holdover_fix_off:
        calib["holdover"] = (1.0, 0.0)
    report = {}
    for ax, target in zip(axes, ("fire", "holdover")):
        res = {}
        names = ("raw", "calibrated") + (("simple",) if target == "holdover" else ("platt_region", "isotonic", "capped", "platt_sq"))
        alt = {"platt_region": platt_region, "isotonic": isotonic, "capped": capped, "platt_sq": platt_sq}
        for name in names:
            p_all = []
            for held in parts:
                if name == "simple":
                    p_all.append(simple(held))
                    continue
                if name in alt:
                    p_all.append(alt[name](target, held))
                    continue
                p = sig(zs[target][held]) if name == "raw" else calibrated(target, held)
                if target == "holdover":   # a sleeping fire can never be more likely than any fire
                    pf = sig(zs["fire"][held]) if name == "raw" else calibrated("fire", held)
                    p = np.minimum(p, pf)
                p_all.append(p)
            res[name] = np.concatenate(p_all)
        y = np.concatenate([ys[target][d] for d in parts])
        lz = np.concatenate([lazy[target][d] for d in parts])
        brier_lazy = float(np.mean((lz - y) ** 2))
        ax.plot([0, 1], [0, 1], "--", color="grey", label="perfectly honest")
        tops = [0.05]
        report[target] = {"brier_lazy": round(brier_lazy, 5), "cells": len(y),
                          "calib_a_b": [round(v, 4) for v in calib[target]]}
        if target == "fire":
            report[target]["raw_beats_platt_by_region"] = raw_wins
            report[target]["platt_off"] = fire_fix_off
        else:
            report[target]["raw_beats_platt_by_region"] = ho_wins
            report[target]["platt_off"] = holdover_fix_off
            report[target]["brier_by_region"] = ho_brier
        for name, colour in (("raw", "#adb5bd"), ("calibrated", "#d9480f"), ("simple", "#1971c2"),
                             ("platt_region", None), ("isotonic", None), ("capped", None), ("platt_sq", None)):
            if name not in res:
                continue
            p = res[name]
            brier = float(np.mean((p - y) ** 2))
            # AUC INSIDE EACH REGION: the pooled AUC mixes regions with different base
            # rates (Platt shifts each region's %), so it can drop even though the order
            # inside a region never changes. Per-region AUC is the fair number.
            per, ci, start = {}, {}, 0
            for d in parts:
                n_d = len(ys[target][d]); yd = ys[target][d]; pd_ = p[start:start + n_d]; start += n_d
                if 0 < yd.sum() < n_d:
                    per[d] = round(float(roc_auc_score(yd, pd_)), 4)
                    ci[d] = boot_ci(yd, pd_)
            # AUC: does the model put real fires ABOVE non-fires? 0.5 = coin toss.
            auc = float(roc_auc_score(y, p)) if 0 < y.sum() < len(y) else float("nan")
            idx = np.clip(np.digitize(p, bins) - 1, 0, 9)
            rows = []
            for b in range(10):
                sel = idx == b
                if sel.sum() >= 5:   # tiny bins are pure noise, skip them
                    rows.append((p[sel].mean(), y[sel].mean(), int(sel.sum())))
            # Regions with < 30 fires: the AUC is still stored (README cites it with a warning),
            # but listed in "auc_few_fires" so nobody reads it as a solid number.
            few = [d for d in parts if 0 < ys[target][d].sum() < 30]
            report[target][name] = {"auc_few_fires": few, "brier": round(brier, 5), "skill": round(1 - brier / brier_lazy, 4), "auc": round(auc, 4),
                                    "auc_by_region": per, "auc_ci95_by_region": ci, "auc_region_mean": round(float(np.mean(list(per.values()))), 4) if per else None,
                                    "bins": [(round(a, 4), round(b, 4), n) for a, b, n in rows]}
            if target == "fire" and name == "calibrated":
                # WHO IS IN THE 10-20% BIN? It is over-confident, so check whether these rare
                # high-% cells come from one region or one stormy day (then the bin is noise).
                allc = pd.concat([parts[d].assign(region=d) for d in parts], ignore_index=True)
                sel = (p >= 0.1) & (p < 0.2)
                b = allc[sel]
                dry = [c for c in ("dry_days", "dry_days_before") if c in b.columns]
                report[target]["bin_10_20"] = {
                    "cells": int(sel.sum()), "burned": int(y[sel].sum()),
                    "by_region": {r: [int(n), int(b[b.region == r]["fire"].sum())] for r, n in b.region.value_counts().items()},
                    "days": int(b["day"].nunique()),
                    "top_days": {str(k)[:10]: int(v) for k, v in b["day"].value_counts().head(5).items()},
                    "mean_flashes": round(float(np.expm1(b["log_flashes"]).mean()), 1),
                    "mean_flashes_all": round(float(np.expm1(allc["log_flashes"]).mean()), 1),
                    "mean_dry_days": round(float(b[dry[0]].mean()), 1) if dry else None,
                    "mean_dry_days_all": round(float(allc[dry[0]].mean()), 1) if dry else None}
                # IS IT A FEW BIG DAYS? Per day: cells, burned, mean forecast. Then drop
                # each of the top-5 days one at a time and recompute forecast vs burned.
                yb, pb = y[sel], p[sel]
                dkey = b["day"].astype(str).str[:10].values
                per_day = {}
                for dd in sorted(set(dkey)):
                    m_ = dkey == dd
                    per_day[dd] = [int(m_.sum()), int(yb[m_].sum()), round(float(pb[m_].mean()), 4)]
                drop = {}
                for dd in list(report[target]["bin_10_20"]["top_days"]):
                    m_ = dkey != dd
                    drop[dd] = {"cells": int(m_.sum()), "forecast": round(float(pb[m_].mean()), 4),
                                "burned_share": round(float(yb[m_].mean()), 4)}
                report[target]["bin_10_20"].update({
                    "forecast": round(float(pb.mean()), 4), "burned_share": round(float(yb.mean()), 4),
                    "months": {k: int(v) for k, v in pd.Series(dkey).str[:7].value_counts().items()},
                    "per_day": per_day, "drop_one_top_day": drop})
            if rows and colour:   # alternatives are only reported, not drawn
                xs, yv, ns = zip(*rows)
                ax.plot(xs, yv, "o-", color=colour, label=f"{name}: Brier {brier:.5f}, AUC {auc:.2f}")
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
    os.makedirs("results", exist_ok=True)
    fig.savefig("results/calibration.png", dpi=120)
    # Other months of the same places: only for the month test, never for training the live model.
    seasons = {d: add_extra(pd.read_csv(os.path.join(d, "cells.csv")), "data" + d[7:]).dropna(subset=FEATS)
               for d in ("results_" + name for name in SEASONS)
               if os.path.exists(os.path.join(d, "cells.csv")) and os.path.exists(os.path.join("data" + d[7:], "weather_extra.csv"))}
    report["season_holdout"] = season_holdout({**parts, **seasons})
    # 3) Save a, b (learned on ALL held-out predictions) into model.json; predict.py
    # applies them. train.py rewrites model.json, so run calib.py again after training.
    model = json.load(open("model.json"))
    # Which weights these numbers belong to: test_calib.py compares this, not file times.
    from test_calib import model_fingerprint
    report["model_fingerprint"] = model_fingerprint(model)
    json.dump(report, open("results/calibration.json", "w"), indent=1)
    for t in calib:
        model[t]["calib"] = report[t]["calib_a_b"]
    # The map uses the SIMPLE sleeping-fire model (13.11: as good as the own model by
    # per-region AUC, 0.684 vs 0.682, and far easier to explain): sleeping chance =
    # chance of any fire x share of fires that were sleeping (here: all regions).
    model["holdover_share"] = round(float(sum(ys["holdover"][d].sum() for d in parts)
                                          / max(1.0, sum(ys["fire"][d].sum() for d in parts))), 4)
    json.dump(model, open("model.json", "w"), indent=1)
    print("season holdout:", json.dumps(report["season_holdout"]))
    for t, r in report.items():
        if t not in ("fire", "holdover"):
            continue
        print(t, "lazy", r["brier_lazy"], "a,b", r["calib_a_b"])
        for name in ("raw", "calibrated", "simple", "platt_region", "isotonic", "capped", "platt_sq"):
            if name in r:
                print("  ", name, "Brier", r[name]["brier"], "skill", r[name]["skill"], "AUC", r[name]["auc"], "AUC by region", r[name]["auc_by_region"], "n<30 (noise):", r[name].get("auc_few_fires"), "95% CI", r[name]["auc_ci95_by_region"], "mean", r[name]["auc_region_mean"], "bins", r[name]["bins"])


if __name__ == "__main__":
    main()
