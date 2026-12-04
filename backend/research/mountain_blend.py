"""MOUNTAIN BLEND WITHOUT LOSING 2022 (СВІТ-84, reads only, model.json NOT touched)
What it does: СВІТ-82 found a separate mountain model (lon <= -110, elev_m >= 1500) better than
  the general one in 5 of 7 western seasons, but in 2022 it drops 0.740 -> 0.604. Here the two
  scores are mixed: blend = w * rank(mountain) + (1 - w) * rank(general), ranks inside the season,
  for w = 0.25 / 0.5 / 0.75. Leave-one-season-out exactly as in mountain_model.py; paired
  bootstrap 200 of the AUC difference (blend - general) on the same cells.
  Pass rule (fixed in advance): some w gives blend AUC higher with the 95% interval above 0 in
  >= 4 of 7 seasons AND in west_2022 lower by no more than 0.02 -> new item "mountain branch in
  train.py + predict"; otherwise a line in WORLD.md.
Input:  results/regions/<region>/cells.csv (via loro_check.load).
Output: results/mountain_blend.json
Run:   python backend/research/mountain_blend.py           (a few minutes)
       python backend/research/mountain_blend.py --selftest

Чи можна змішати гірську й загальну модель так, щоб гори стали кращими, а 2022 не впав.
"""
import json, sys
import numpy as np
from scipy.stats import rankdata

from sleeping_fire import paths
from research.loro_check import load
from research.elev_rh_interaction import paired
from research.mountain_model import season_scores, is_west

OUT = paths.RESULTS / "mountain_blend.json"
WEIGHTS = (0.25, 0.5, 0.75)
NEED_PASS = 4
KEEP_SEASON = "west_2022"
MAX_DROP = 0.02


def blend(s_gen, s_mount, w):
    n = len(s_gen)
    return w * rankdata(s_mount) / n + (1 - w) * rankdata(s_gen) / n


def season_rows(parts, key):
    y, s_gen, s_mount, _ = season_scores(parts, key)
    if not 0 < y.sum() < len(y):
        return None
    rows = {}
    for w in WEIGHTS:
        a0, a1, lo, hi = paired(y, s_gen, blend(s_gen, s_mount, w))
        rows[str(w)] = {"cells": len(y), "sleeping": int(y.sum()), "auc_general": a0,
                        "auc_blend": a1, "diff_lo": lo, "diff_hi": hi, "better": bool(lo > 0)}
    return rows


def verdict(by_season):
    out = {}
    for w in map(str, WEIGHTS):
        rows = {s: r[w] for s, r in by_season.items()}
        keep = rows.get(KEEP_SEASON)
        drop = round(keep["auc_general"] - keep["auc_blend"], 4) if keep else None
        n_better = int(sum(r["better"] for r in rows.values()))
        drop = None if drop is None else float(drop)
        out[w] = {"seasons_better": n_better, "seasons_tested": len(rows), "drop_2022": drop,
                  "passed": bool(n_better >= NEED_PASS and drop is not None and drop <= MAX_DROP)}
    return out


def evaluate(parts):
    by_season = {}
    for key in sorted(k for k in parts if is_west(k[8:])):
        rows = season_rows(parts, key)
        if rows:
            by_season[key[8:]] = rows
            print(key[8:], json.dumps(rows, ensure_ascii=False), flush=True)
    return by_season


def selftest():
    b = blend(np.array([0.1, 0.2, 0.3]), np.array([0.3, 0.2, 0.1]), 0.5)
    assert np.allclose(b, b[0])
    assert np.allclose(blend(np.array([1.0, 2.0]), np.array([5.0, 0.0]), 0.0), [0.5, 1.0])
    print("selftest OK")


def main():
    parts, weight = load()
    parts = {k: v.dropna(subset=["elev_m"]).reset_index(drop=True)
             for k, v in parts.items() if weight[k] >= 1}
    by_season = evaluate(parts)
    v = verdict(by_season)
    json.dump({"weights": list(WEIGHTS),
               "rule": f"blend AUC higher (95% CI > 0) in >= {NEED_PASS} seasons and "
                       f"{KEEP_SEASON} lower by <= {MAX_DROP}",
               "seasons": by_season, "verdict": v, "passed": any(x["passed"] for x in v.values())},
              open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps(v, ensure_ascii=False), "записано", OUT)


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
