"""ELEVATION x HUMIDITY FOR MOUNTAIN SLEEPERS (СВІТ-80, reads only, model.json NOT touched)
What it does: СВІТ-78 found that in the western mountains in 2021/2023 humidity after the storm
  has the opposite sign for sleeping fires, and sleepers stand higher up (elevation AUC 0.71/0.64).
  Two variants fixed in advance, each compared with the base sleeping-fire features:
    inter - base + elev_m + elev_m * rhmin_after (standardised product)
    split - rhmin_after replaced by two features: rhmin_after above / below 1800 m
  Leave-one-region-out over all trusted regions (weight 1); scores of every left-out region are
  pooled into groups (West, East US, Canada, East Canada) and into the mountain cells
  (lon <= -110) of west_2021 / west_2023. Paired bootstrap 200 of the AUC difference.
  Pass rule (fixed in advance): mountain AUC in BOTH west_2021 and west_2023 higher with the
  95% interval above 0, and no group worse by more than 0.01 -> new item to change train.py.
Input:  results/regions/<region>/cells.csv (via loro_check.load).
Output: results/elev_rh_interaction.json
Run:   python backend/research/elev_rh_interaction.py           (several minutes)
       python backend/research/elev_rh_interaction.py --selftest

Чи допоможе моделі «висота × вологість після грози» ловити сплячі пожежі в горах.
"""
import json, sys
import numpy as np
import pandas as pd

from sleeping_fire.model.train import FEATS_FOR
from sleeping_fire import paths
from research.loro_check import load
from research.model_compare import fast_auc
from research.feat_new import logit_score

OUT = paths.RESULTS / "elev_rh_interaction.json"
TARGET = "holdover"
SPLIT_M = 1800.0
MOUNT_LON = -110.0
MOUNT_SEASONS = ("west_2021", "west_2023")
GROUPS = {"west": "west", "east_us": "east_us", "canada": "canada", "canada_east": "canada_east"}
N_BOOT = 200
MAX_WORSE = 0.01
rng = np.random.default_rng(80)


def group_of(region):
    """west_2021 -> west, canada_east_2023 -> canada_east, east_us_2022 -> east_us."""
    for g in sorted(GROUPS, key=len, reverse=True):
        if region == g or region.startswith(g + "_"):
            return g
    return None


def add_feats(df):
    df = df.copy()
    df["elev_x_rh"] = df.elev_m * df.rhmin_after
    high = (df.elev_m >= SPLIT_M).astype(float)
    df["rh_high"], df["rh_low"] = df.rhmin_after * high, df.rhmin_after * (1 - high)
    return df


def variants():
    base = FEATS_FOR[TARGET]
    return {"base": base,
            "inter": base + ["elev_m", "elev_x_rh"],
            "split": [f for f in base if f != "rhmin_after"] + ["rh_high", "rh_low"]}


def loro_scores(parts):
    """Every trusted region scored by models trained on all the others, one column per variant."""
    out = []
    for test in parts:
        tr = pd.concat([parts[d] for d in parts if d != test], ignore_index=True)
        te = parts[test]
        rows = te[["lon", TARGET]].copy()
        rows["region"] = test[8:]
        for name, feats in variants().items():
            rows[name] = logit_score(tr, te, TARGET, feats)
        out.append(rows)
        print(test[8:], len(te), int(te[TARGET].sum()), flush=True)
    return pd.concat(out, ignore_index=True)


def paired(y, s0, s1, n_boot=N_BOOT):
    d = []
    for _ in range(n_boot):
        b = rng.integers(0, len(y), len(y))
        if 0 < y[b].sum() < len(b):
            d.append(fast_auc(y[b], s1[b]) - fast_auc(y[b], s0[b]))
    return (round(fast_auc(y, s0), 4), round(fast_auc(y, s1), 4),
            round(float(np.percentile(d, 2.5)), 4), round(float(np.percentile(d, 97.5)), 4))


def compare(sub, name):
    y = sub[TARGET].values
    a0, a1, lo, hi = paired(y, sub.base.values, sub[name].values)
    return {"cells": len(y), "sleeping": int(y.sum()), "auc_base": a0, "auc_with": a1,
            "diff_lo": lo, "diff_hi": hi}


def judge(rows):
    mount_ok = all(rows[f"mount_{s}"]["diff_lo"] > 0 for s in MOUNT_SEASONS)
    no_harm = all(rows[g]["auc_with"] - rows[g]["auc_base"] >= -MAX_WORSE for g in GROUPS)
    return bool(mount_ok and no_harm)


def evaluate(sc):
    sc["group"] = sc.region.map(group_of)
    res = {}
    for name in ("inter", "split"):
        rows = {g: compare(sc[sc.group == g], name) for g in GROUPS}
        for s in MOUNT_SEASONS:
            rows[f"mount_{s}"] = compare(sc[(sc.region == s) & (sc.lon <= MOUNT_LON)], name)
        rows["passes"] = judge(rows)
        res[name] = rows
        print(name, json.dumps(rows, ensure_ascii=False), flush=True)
    return res


def selftest():
    assert group_of("west_2021") == "west" and group_of("canada_east_2023") == "canada_east"
    assert group_of("east_us_2022") == "east_us" and group_of("canada") == "canada"
    d = add_feats(pd.DataFrame({"elev_m": [500.0, 2500.0], "rhmin_after": [40.0, 20.0]}))
    assert list(d.rh_high) == [0, 20] and list(d.rh_low) == [40, 0] and list(d.elev_x_rh) == [20000, 50000]
    y = np.r_[np.zeros(300), np.ones(60)]
    s0 = rng.normal(size=360)
    a0, a1, lo, _ = paired(y, s0, s0 + 3 * y)
    assert a1 > a0 and lo > 0
    print("selftest OK")


def main():
    parts, weight = load()
    parts = {k: add_feats(v.dropna(subset=["elev_m", "rhmin_after"]).reset_index(drop=True))
             for k, v in parts.items() if weight[k] >= 1}
    res = evaluate(loro_scores(parts))
    json.dump({"target": TARGET, "split_m": SPLIT_M, "mount_lon": MOUNT_LON, "n_boot": N_BOOT,
               "rule": "mountain AUC higher (95% CI > 0) in west_2021 AND west_2023, no group worse > 0.01",
               "variants": {k: v for k, v in variants().items()}, "results": res,
               "passed": [k for k in res if res[k]["passes"]]},
              open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("записано", OUT)


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
