"""
season_split.py - WHICH SEASON NUMBER HELPS, AND WHICH ONE HURTS? (СВІТ-12, reads only)

season_algo.py (СВІТ-9) added day length and "days since 1 July" together: the fire model won in
3-4 regions but got worse beyond noise on west_2021 / west_2023, and the holdover AUC on west_2023
fell below 0.6. Suspects: "days since 1 July" mixes up the year with the season, and day length is
almost the same thing as latitude. So each number is tried alone:
  a)   pooled model (what predict.py does now)
  len) + day length in hours
  sd)  + days since 1 July
  rel) + day length minus day length on 21 June at the same latitude
       (how far past midsummer we are, without latitude inside it)

A variant may go into predict.py only if ALL hold (same noise rule as region_algo.py):
  - fire AUC wins beyond noise in >= 3 regions (strict time or leave-one-region-out),
  - no region gets worse beyond noise for fire in either test,
  - holdover AUC in leave-one-region-out stays >= 0.6 everywhere.

Input:  results*/cells.csv via loro_check.load()
Output: results/season_split.json
Run:    python backend/research/season_split.py
"""
import json
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import fit, FEATS_FOR
from research.loro_check import load
from research.region_algo import name, score, ok, boot_diff, weights, MIN_POS, BOOT
from research.season_algo import add_season
from sleeping_fire import paths

TARGETS = ("fire", "holdover")
VARIANTS = {"a": [], "len": ["day_len_h"], "sd": ["season_day"], "rel": ["day_len_rel"]}
MIN_HOLDOVER = 0.6
SOLSTICE_DOY = 172


def day_length(lat, doy):
    decl = np.radians(23.44) * np.sin(2 * np.pi * (284 + doy) / 365)
    cos_h = np.clip(-np.tan(np.radians(lat)) * np.tan(decl), -1, 1)
    return 24 / np.pi * np.arccos(cos_h)


def add_relative(df):
    """Day length minus the 21 June day length at the same latitude (<= 0 after midsummer)."""
    df = add_season(df)
    df["day_len_rel"] = df["day_len_h"] - day_length(df["lat"].values, SOLSTICE_DOY)
    return df


def fit_variant(k, tr, t, w):
    return fit(tr, t, feats=list(FEATS_FOR[t]) + VARIANTS[k], w=w)


def compare(row, ys, S):
    for k in VARIANTS:
        if k == "a":
            continue
        lo, hi = boot_diff(ys, S["a"], S[k])
        row[k + "_vs_a"] = [lo, hi]
        row[k + "_win"] = bool(lo > 0)
        row[k + "_loss"] = bool(hi < 0)
    return row


def strict_time(allc, t, r, wt):
    """Train on the other regions + one half of this region's days, test on the other half."""
    reg, rest = allc[allc["region"] == r], allc[allc["region"] != r]
    days = sorted(reg["d"].unique())
    cut = days[len(days) // 2]
    ys, S = [], {k: [] for k in VARIANTS}
    for tr_own, te in [(reg[reg["d"] < cut], reg[reg["d"] >= cut]), (reg[reg["d"] >= cut], reg[reg["d"] < cut])]:
        if not ok(te[t].values) or tr_own[t].sum() < MIN_POS:
            continue
        tr = pd.concat([rest, tr_own], ignore_index=True)
        ys.append(te[t].values)
        for k in VARIANTS:
            S[k].append(score(fit_variant(k, tr, t, weights(tr, wt)), te))
    if not ys:
        return None
    row = {k: round(float(np.mean([roc_auc_score(y, s) for y, s in zip(ys, S[k])])), 4) for k in VARIANTS}
    return compare(row, ys, S)


def leave_one_out(allc, t, r, wt):
    reg, rest = allc[allc["region"] == r], allc[allc["region"] != r]
    y = reg[t].values
    if not ok(y):
        return None
    S = {k: score(fit_variant(k, rest, t, weights(rest, wt)), reg) for k in VARIANTS}
    row = {k: round(float(roc_auc_score(y, S[k])), 4) for k in VARIANTS}
    return compare(row, [y], {k: [s] for k, s in S.items()})


def verdict(out):
    """Wins, losses and the holdover floor for every variant, and whether it may go into predict.py."""
    res = {}
    for k in VARIANTS:
        if k == "a":
            continue
        fire = [v for test in ("strict_time", "loro") for v in out[test]["fire"].values() if v]
        win_regions = {r for test in ("strict_time", "loro") for r, v in out[test]["fire"].items() if v and v[k + "_win"]}
        loss_regions = {r for test in ("strict_time", "loro") for r, v in out[test]["fire"].items() if v and v[k + "_loss"]}
        hold = {r: v[k] for r, v in out["loro"]["holdover"].items() if v}
        low = sorted(r for r, a in hold.items() if a < MIN_HOLDOVER)
        res[k] = {"win_regions": sorted(win_regions), "loss_regions": sorted(loss_regions),
                  "holdover_below_0_6": low, "n_fire_rows": len(fire),
                  "accept": len(win_regions) >= 3 and not loss_regions and not low}
    return res


def main():
    parts, wt = load()
    allc = add_relative(pd.concat([p.assign(region=name(d)) for d, p in parts.items()], ignore_index=True))
    allc["d"] = allc["day"].astype(str).str[:10]
    out = {"boot": BOOT, "variants": VARIANTS, "strict_time": {}, "loro": {}}
    for t in TARGETS:
        out["strict_time"][t], out["loro"][t] = {}, {}
        for r in sorted(allc["region"].unique()):
            out["strict_time"][t][r] = strict_time(allc, t, r, wt)
            out["loro"][t][r] = leave_one_out(allc, t, r, wt)
            print(t, r, "strict", out["strict_time"][t][r], "loro", out["loro"][t][r], flush=True)
    out["verdict"] = verdict(out)
    json.dump(out, open(paths.RESULTS / "season_split.json", "w"), indent=1, ensure_ascii=False)
    print("verdict:", json.dumps(out["verdict"], ensure_ascii=False))


if __name__ == "__main__":
    main()
