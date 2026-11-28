"""
season_algo.py - DOES THE TIME OF YEAR HELP? (СВІТ-9, reads only)

region_algo.py (СВІТ-4) found that the only gains came from another SEASON of the same land
(west_aug, canada_2023), not from another territory. So here the time of year is tried as a feature:
  a) pooled  - one model for all regions (what predict.py does now)
  b) +season - the same model plus two plain numbers per cell:
               day length in hours (from latitude and date - long days dry the fuel more)
               and days since 1 July (how deep into the thunderstorm season we are)
  c) +month  - pooled model + month one-hot x feature terms (July vs August may weigh
               dryness, rain etc. a bit differently) - partial pooling by season

Same two tests as region_algo.py, same noise rule (300 paired bootstrap resamples, a gain
counts only if its 95% interval is above 0). predict.py changes only if one method wins in >= 3 regions.

Input:  results*/cells.csv via loro_check.load()
Output: results/season_algo.json
Run:    python backend/research/season_algo.py
"""
import json
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import fit, FEATS_FOR
from research.loro_check import load
from research.region_algo import name, score, ok, boot_diff, weights, MIN_POS, BOOT
from sleeping_fire import paths

TARGETS = ("fire", "holdover")
SEASON_FEATS = ["day_len_h", "season_day"]
MONTHS = (7, 8)


def add_season(df):
    """Day length (hours, astronomical) and days since 1 July for every cell."""
    df = df.copy()
    d = pd.to_datetime(df["day"], utc=True)
    doy = d.dt.dayofyear.values
    decl = np.radians(23.44) * np.sin(2 * np.pi * (284 + doy) / 365)
    cos_h = np.clip(-np.tan(np.radians(df["lat"].values)) * np.tan(decl), -1, 1)
    df["day_len_h"] = 24 / np.pi * np.arccos(cos_h)
    df["season_day"] = (d - pd.to_datetime(d.dt.year.astype(str) + "-07-01", utc=True)).dt.days.values
    df["month"] = d.dt.month.values
    return df


def with_month(df, t):
    """Month one-hot x feature columns (c). Returns the frame and the feature list."""
    df = df.copy()
    feats = list(FEATS_FOR[t])
    for m in MONTHS[1:]:   # July is the base, August gets its own corrections
        on = (df["month"] == m).astype(float)
        df[f"m{m}"] = on
        feats.append(f"m{m}")
        for f in FEATS_FOR[t]:
            df[f"m{m}*{f}"] = on * df[f]
            feats.append(f"m{m}*{f}")
    return df, feats


def fit_variant(k, tr, t, w):
    if k == "a":
        return fit(tr, t, w=w)
    if k == "b":
        return fit(tr, t, feats=list(FEATS_FOR[t]) + SEASON_FEATS, w=w)
    tr2, feats = with_month(tr, t)
    return fit(tr2, t, feats=feats, w=w)


def score_variant(k, m, te, t):
    return score(m, with_month(te, t)[0] if k == "c" else te)


def strict_time(allc, t, r, wt):
    """Train on the other regions + one half of this region's days, test on the other half."""
    reg, rest = allc[allc["region"] == r], allc[allc["region"] != r]
    days = sorted(reg["d"].unique())
    cut = days[len(days) // 2]
    ys, S = [], {k: [] for k in "abc"}
    for tr_own, te in [(reg[reg["d"] < cut], reg[reg["d"] >= cut]), (reg[reg["d"] >= cut], reg[reg["d"] < cut])]:
        if not ok(te[t].values) or tr_own[t].sum() < MIN_POS:
            continue
        tr = pd.concat([rest, tr_own], ignore_index=True)
        ys.append(te[t].values)
        for k in "abc":
            S[k].append(score_variant(k, fit_variant(k, tr, t, weights(tr, wt)), te, t))
    if not ys:
        return None
    row = {"fires": int(reg[t].sum())}
    for k in "abc":
        row[k] = round(float(np.mean([roc_auc_score(y, s) for y, s in zip(ys, S[k])])), 4)
    for k in "bc":
        row[k + "_vs_a"] = list(boot_diff(ys, S["a"], S[k]))
        row[k + "_win"] = bool(row[k + "_vs_a"][0] > 0)
    return row


def leave_one_out(allc, t, r, wt):
    reg, rest = allc[allc["region"] == r], allc[allc["region"] != r]
    y = reg[t].values
    if not ok(y):
        return None
    S = {k: score_variant(k, fit_variant(k, rest, t, weights(rest, wt)), reg, t) for k in "abc"}
    row = {k: round(float(roc_auc_score(y, S[k])), 4) for k in "abc"}
    for k in "bc":
        row[k + "_vs_a"] = list(boot_diff([y], [S["a"]], [S[k]]))
        row[k + "_win"] = bool(row[k + "_vs_a"][0] > 0)
    return row


def main():
    parts, wt = load()
    allc = add_season(pd.concat([p.assign(region=name(d)) for d, p in parts.items()], ignore_index=True))
    allc["d"] = allc["day"].astype(str).str[:10]
    out = {"boot": BOOT, "season_feats": SEASON_FEATS, "strict_time": {}, "loro": {}}
    for t in TARGETS:
        out["strict_time"][t], out["loro"][t] = {}, {}
        for r in sorted(allc["region"].unique()):
            out["strict_time"][t][r] = strict_time(allc, t, r, wt)
            out["loro"][t][r] = leave_one_out(allc, t, r, wt)
            print(t, r, "strict", out["strict_time"][t][r], "loro", out["loro"][t][r], flush=True)
    st, lo = out["strict_time"]["fire"].values(), out["loro"]["fire"].values()
    out["wins_fire"] = {f"{k}_{n}": sum(bool(v and v[k + "_win"]) for v in vs)
                        for k in "bc" for n, vs in (("strict", st), ("loro", lo))}
    out["change_predict"] = any(v >= 3 for v in out["wins_fire"].values())
    json.dump(out, open(paths.RESULTS / "season_algo.json", "w"), indent=1, ensure_ascii=False)
    print("wins (fire):", out["wins_fire"], "-> change predict.py:", out["change_predict"])


if __name__ == "__main__":
    main()
