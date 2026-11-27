"""rh_night_aug.py - NIGHT HUMIDITY IN ANOTHER MONTH (СВ-ШІ4, reads only, model.json NOT touched)

rh_night_check.py (СВ-ШІ3) found the three night-humidity windows better for the sleeping
fire in the west, but worse beyond noise elsewhere, so none was kept. Here is a third,
independent test: a month the model never saw. Train on ALL July regions (base features
vs base + one window), test on the west in August 2024 (results_west_aug, config.SEASONS).
The same 3 windows as rh_night_check.py, fixed in advance - no tuning on August.
Keep rule, also fixed in advance: a window "holds in August" only if the paired 95%
AUC-difference interval on August is above 0. It is still NOT added to the model here:
the model changes only if a window passes all three tests (loro, strict_time, August).
Input:  results*/cells.csv (July regions, via loro_check.load), results_west_aug/cells.csv,
        data*/weather.csv, data*/weather_extra.csv
Output: results/rh_night_aug.json
Run:   python backend/research/rh_night_aug.py            (a few minutes)
       python backend/research/rh_night_aug.py --selftest
"""
import json, os, sys
import numpy as np
import pandas as pd

from sleeping_fire.model.train import FEATS, FEATS_FOR
from research.loro_check import load
from sleeping_fire.sources.weather_history import add_extra
from research.model_compare import fast_auc
from research.feat_new import logit_score
from research.rh_night_check import WINDOWS, TARGET, add_windows, selftest as night_selftest
from sleeping_fire import paths

N_BOOT = 1000
rng = np.random.default_rng(23)


def paired(y, s0, s1, n_boot=N_BOOT):
    """AUC base, AUC with, and the 95% paired bootstrap interval of the difference."""
    d = []
    for _ in range(n_boot):
        b = rng.integers(0, len(y), len(y))
        if 0 < y[b].sum() < len(b):
            d.append(fast_auc(y[b], s1[b]) - fast_auc(y[b], s0[b]))
    d = np.array(d)
    return fast_auc(y, s0), fast_auc(y, s1), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def selftest():
    night_selftest()
    y = np.r_[np.zeros(300), np.ones(60)]
    s0 = rng.normal(size=360)
    s1 = s0 + 3 * y                       # clearly better score
    a0, a1, lo, hi = paired(y, s0, s1, 200)
    assert a1 > a0 and lo > 0, (a0, a1, lo)
    a0, a1, lo, hi = paired(y, s0, s0.copy(), 200)
    assert lo == hi == 0.0, (lo, hi)
    print("selftest OK")


def main():
    parts, _ = load()   # July regions (FIRMS ones too, if analyze.py ever made them)
    tr = pd.concat([add_windows(v.reset_index(drop=True), paths.data_dir(k)) for k, v in parts.items()],
                   ignore_index=True).dropna(subset=list(WINDOWS))
    te = add_extra(pd.read_csv("results_west_aug/cells.csv"), "data_west_aug").dropna(subset=FEATS)
    te = add_windows(te.reset_index(drop=True), "data_west_aug").dropna(subset=list(WINDOWS)).reset_index(drop=True)
    y = te[TARGET].values
    print("train", len(tr), "cells,", int(tr[TARGET].sum()), "sleeping | August", len(te),
          "cells,", int(y.sum()), "sleeping", flush=True)
    base = FEATS_FOR[TARGET]
    s0 = logit_score(tr, te, TARGET, base)
    out = {}
    for w in WINDOWS:
        a0, a1, lo, hi = paired(y, s0, logit_score(tr, te, TARGET, base + [w]))
        out[w] = {"auc_base": round(a0, 4), "auc_with": round(a1, 4),
                  "diff_lo": round(lo, 4), "diff_hi": round(hi, 4),
                  "holds_in_august": bool(lo > 0), "worse_beyond_noise": bool(hi < 0)}
        print(w, out[w], flush=True)
    os.makedirs("results", exist_ok=True)
    json.dump({"target": TARGET, "train": "all July regions", "test": "west, 15-25 Aug 2024",
               "train_cells": len(tr), "test_cells": len(te), "test_positives": int(y.sum()),
               "n_boot": N_BOOT, "windows_fixed_in_advance": list(WINDOWS),
               "rule": "holds only if the paired 95% interval of the AUC difference on August is above 0",
               "windows": out, "holds": [w for w in out if out[w]["holds_in_august"]]},
              open(paths.RESULTS / "rh_night_aug.json", "w"), indent=1, ensure_ascii=False)
    print("записано results/rh_night_aug.json")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
