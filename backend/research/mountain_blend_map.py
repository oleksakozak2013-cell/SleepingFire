"""MOUNTAIN BLEND AGAINST WHAT THE MAP REALLY SHOWS (СВІТ-85, reads only, model.json NOT touched)
Why: СВІТ-84 compared the blend with the general SLEEPING-fire model. But the map does not use that
  model: predict.cell_risk sets holdover = fire * holdover_share, so on the map the sleeping-fire
  order in the mountains is the order of the ANY-fire model. Before building a mountain branch
  into train.py + predict, check the blend against that real baseline.
What it does: for every western season (leave-one-season-out, like mountain_model.py) the
  mountain cells (lon <= -110, elev_m >= 1500) get
    map      - any-fire logit (FEATS_FOR["fire"]) trained on all other trusted regions
    mountain - sleeping-fire logit trained only on mountain cells of the other western seasons
    blend    - w * rank(mountain) + (1 - w) * rank(map), w = 0.25 / 0.5 / 0.75
  and the label is the sleeping fire. Paired bootstrap 200 of AUC(blend) - AUC(map).
  (The map's elevation-third calibration shift is left out: it is the same inside one third.)
  Pass rule (fixed in advance, same as СВІТ-84): some w better with the 95% interval above 0 in
  >= 4 of 7 seasons and west_2022 lower by <= 0.02 -> build the branch; otherwise WORLD.md.
Input:  results/regions/<region>/cells.csv (via loro_check.load).
Output: results/mountain_blend_map.json
Run:   python backend/research/mountain_blend_map.py           (a few minutes)
       python backend/research/mountain_blend_map.py --selftest
       python backend/research/mountain_blend_map.py --branch   (live code check -> results/mountain_branch_check.json)

Чи змішування з гірською моделлю покращує те, що мапа СПРАВДІ показує в горах.
"""
import json, sys
import pandas as pd

from sleeping_fire import paths
from sleeping_fire.model.train import FEATS_FOR, fit
from sleeping_fire.model import mountain
from research.loro_check import load
from research.feat_new import logit_score
from research.elev_rh_interaction import paired
from research.mountain_model import season_scores, is_mountain, is_west
from research.mountain_blend import blend, verdict, WEIGHTS, NEED_PASS, KEEP_SEASON, MAX_DROP, selftest

OUT = paths.RESULTS / "mountain_blend_map.json"


def map_score(parts, key):
    """Any-fire logit for the mountain cells of one season, trained on all other regions."""
    te = parts[key][is_mountain(parts[key])].reset_index(drop=True)
    tr = pd.concat([parts[k] for k in parts if k != key], ignore_index=True)
    return logit_score(tr, te, "fire", FEATS_FOR["fire"])


def season_rows(parts, key):
    y, _, s_mount, _ = season_scores(parts, key)
    if not 0 < y.sum() < len(y):
        return None
    s_map = map_score(parts, key)
    rows = {}
    for w in WEIGHTS:
        a0, a1, lo, hi = paired(y, s_map, blend(s_map, s_mount, w))
        rows[str(w)] = {"cells": len(y), "sleeping": int(y.sum()), "auc_general": a0,
                        "auc_blend": a1, "diff_lo": lo, "diff_hi": hi, "better": bool(lo > 0)}
    return rows


def evaluate(parts):
    by_season = {}
    for key in sorted(k for k in parts if is_west(k[8:])):
        rows = season_rows(parts, key)
        if rows:
            by_season[key[8:]] = rows
            print(key[8:], json.dumps(rows, ensure_ascii=False), flush=True)
    return by_season


def branch_check(parts):
    """--branch: the SAME check through the live code (model/mountain.py: quantile tables built
    on the other seasons, not ranks inside the tested season). Should match w = 0.25 above."""
    out = {}
    for key in sorted(k for k in parts if is_west(k[8:])):
        te = parts[key][is_mountain(parts[key])].reset_index(drop=True)
        y = te["holdover"].values
        if not 0 < y.sum() < len(y):
            continue
        others = {k: p for k, p in parts.items() if k != key}
        fire = fit(pd.concat(others.values(), ignore_index=True), "fire", feats=FEATS_FOR["fire"])
        br = mountain.build(others, fire, fit, FEATS_FOR["holdover"])
        z_map = mountain.raw_z(fire, te[fire["features"]].values)
        z_new = mountain.mix(br, z_map, mountain.raw_z(br["model"], te[br["model"]["features"]].values))
        a0, a1, lo, hi = paired(y, z_map, z_new)
        out[key[8:]] = {"auc_map": a0, "auc_branch": a1, "diff_lo": lo, "diff_hi": hi}
        print(key[8:], out[key[8:]], flush=True)
    return out


def main():
    parts, weight = load()
    parts = {k: v.dropna(subset=["elev_m"]).reset_index(drop=True)
             for k, v in parts.items() if weight[k] >= 1}
    if "--branch" in sys.argv:
        json.dump(branch_check(parts), open(paths.RESULTS / "mountain_branch_check.json", "w",
                                            encoding="utf-8"), indent=1)
        return
    v = verdict(evaluate(parts))
    json.dump({"baseline": "any-fire logit (what the map ranks by)", "weights": list(WEIGHTS),
               "rule": f"blend AUC higher (95% CI > 0) in >= {NEED_PASS} seasons and "
                       f"{KEEP_SEASON} lower by <= {MAX_DROP}",
               "verdict": v, "passed": any(x["passed"] for x in v.values())},
              open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps(v, ensure_ascii=False), "записано", OUT)


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
