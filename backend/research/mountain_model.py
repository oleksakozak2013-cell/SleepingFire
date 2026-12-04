"""SEPARATE MODEL FOR THE MOUNTAINS (СВІТ-82, reads only, model.json NOT touched)
What it does: СВІТ-78/80 found the general model almost random for sleeping fires in the
  western mountains in 2021/2023, and elevation features did not help. Here a logistic model
  is trained ONLY on mountain cells (lon <= -110 and elev_m >= 1500) of the western seasons.
  Leave-one-season-out: for every western season its mountain cells are scored by
    general  - the usual sleeping-fire features trained on ALL other trusted regions (all cells)
    mountain - the same features trained only on mountain cells of the OTHER western seasons
  Paired bootstrap 200 of the AUC difference (mountain - general) on the same cells.
  Pass rule (fixed in advance): mountain AUC higher with the 95% interval above 0 in >= 4 of 6
  seasons -> new item for a mountain branch in train.py; otherwise "mountains are a data limit".
Input:  results/regions/<region>/cells.csv (via loro_check.load).
Output: results/mountain_model.json
Run:   python backend/research/mountain_model.py           (a few minutes)
       python backend/research/mountain_model.py --selftest

Чи краще ловить сплячі пожежі в горах окрема «гірська» модель, ніж загальна.
"""
import json, sys
import numpy as np
import pandas as pd

from sleeping_fire.model.train import FEATS_FOR
from sleeping_fire import paths
from research.loro_check import load
from research.feat_new import logit_score
from research.elev_rh_interaction import paired

OUT = paths.RESULTS / "mountain_model.json"
TARGET = "holdover"
MOUNT_LON = -110.0
MOUNT_ELEV = 1500.0
NEED_PASS = 4


def is_mountain(df):
    return (df.lon <= MOUNT_LON) & (df.elev_m >= MOUNT_ELEV)


def is_west(name):
    return name == "west" or name.startswith("west_")


def season_scores(parts, key):
    """Mountain cells of one western season scored by the general and the mountain model."""
    feats = FEATS_FOR[TARGET]
    te = parts[key][is_mountain(parts[key])].reset_index(drop=True)
    general_tr = pd.concat([parts[k] for k in parts if k != key], ignore_index=True)
    mount_tr = pd.concat([parts[k][is_mountain(parts[k])] for k in parts
                          if k != key and is_west(k[8:])], ignore_index=True)
    return te[TARGET].values, logit_score(general_tr, te, TARGET, feats), \
        logit_score(mount_tr, te, TARGET, feats), len(mount_tr)


def season_row(parts, key):
    y, s_gen, s_mount, n_train = season_scores(parts, key)
    if not 0 < y.sum() < len(y):
        return {"cells": len(y), "sleeping": int(y.sum()), "skipped": "no sleepers"}
    a0, a1, lo, hi = paired(y, s_gen, s_mount)
    return {"cells": len(y), "sleeping": int(y.sum()), "mountain_train_cells": n_train,
            "auc_general": a0, "auc_mountain": a1, "diff_lo": lo, "diff_hi": hi,
            "better": bool(lo > 0)}


def evaluate(parts):
    rows = {}
    for key in sorted(k for k in parts if is_west(k[8:])):
        rows[key[8:]] = season_row(parts, key)
        print(key[8:], json.dumps(rows[key[8:]], ensure_ascii=False), flush=True)
    return rows


def selftest():
    d = pd.DataFrame({"lon": [-120.0, -120.0, -100.0], "elev_m": [2000.0, 900.0, 2000.0]})
    assert list(is_mountain(d)) == [True, False, False]
    assert is_west("west") and is_west("west_2021") and not is_west("east_us")
    print("selftest OK")


def main():
    parts, weight = load()
    parts = {k: v.dropna(subset=["elev_m"]).reset_index(drop=True)
             for k, v in parts.items() if weight[k] >= 1}
    rows = evaluate(parts)
    tested = [r for r in rows.values() if "better" in r]
    n_better = sum(r["better"] for r in tested)
    json.dump({"target": TARGET, "mount_lon": MOUNT_LON, "mount_elev": MOUNT_ELEV,
               "rule": f"mountain AUC higher (95% CI > 0) in >= {NEED_PASS} seasons",
               "seasons": rows, "seasons_better": n_better, "seasons_tested": len(tested),
               "passed": n_better >= NEED_PASS},
              open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("краще в", n_better, "з", len(tested), "записано", OUT)


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
