"""MOUNTAIN BRANCH FOR SLEEPING FIRES (СВІТ-85)
Why: in the western mountains (lon <= -110, elevation >= 1500 m) the usual order of the map is
  weak for sleeping fires. A model trained ONLY on mountain cells of the western seasons knows
  them better, but alone it breaks 2022. Mixed 1 : 3 with the usual order it is better in 4 of 7
  seasons and 2022 loses only 0.005 (research/mountain_blend.py, mountain_blend_map.py).
How it works (all plain numbers in model.json["mountain"], no ML library at map time):
  1) two scores for a mountain cell: the any-fire logit the map already uses, and the
     mountain sleeping-fire logit;
  2) each turns into a percentile (0..1) among the training mountain cells (quantile tables);
  3) blend = 0.25 * percentile(mountain) + 0.75 * percentile(map);
  4) the blend's own percentile is turned BACK into an any-fire logit with the map's quantile
     table. So only the ORDER of mountain cells changes; the spread of values stays the one the
     calibration was fitted on, and the percentages stay honest.
Input:  training cells (train.py passes them), model.json["mountain"] at map time.
Output: model.json["mountain"] (build) and one raw score per mountain cell (blended_z).
Run:    python backend/sleeping_fire/model/mountain.py --selftest   (normally train.py / predict.py call it)

Гірська гілка: у горах заходу спляча пожежа = суміш звичайного бала (3/4) і гірської моделі (1/4).
"""
import numpy as np
import pandas as pd

LON_MAX = -110.0
ELEV_MIN = 1500.0
WEIGHT = 0.25
GRID = np.linspace(0.0, 1.0, 201)   # percentiles of the quantile tables


def is_mountain(lon, elev_m):
    """Works for one cell (numbers) and for whole columns (pandas)."""
    return (lon <= LON_MAX) & (elev_m >= ELEV_MIN)


def raw_z(m, X):
    """Logit of model m (no calibration) for rows X in m["features"] order."""
    return (np.asarray(X, float) - np.array(m["mean"])) / np.array(m["scale"]) @ np.array(m["coef"]) + m["intercept"]


def table(v):
    return np.quantile(np.asarray(v, float), GRID).tolist()


def pct(q, v):
    """Percentile of value v among the training cells (from the quantile table q)."""
    return np.interp(v, q, GRID)


def mix(br, z_map, z_mount):
    """Steps 2-4: two logits -> the any-fire logit that gives the blended order."""
    b = br["weight"] * pct(br["q_mount"], z_mount) + (1 - br["weight"]) * pct(br["q_map"], z_map)
    return np.interp(pct(br["q_blend"], b), GRID, br["q_map"])


def mountain_cells(parts):
    """Mountain cells of every western season (keys "results_west", "results_west_2020" ...)."""
    west = [p[is_mountain(p.lon, p.elev_m)] for k, p in parts.items()
            if k[8:] == "west" or k[8:].startswith("west_")]
    return pd.concat(west, ignore_index=True) if west else pd.DataFrame()


def build(parts, fire_model, fit, feats):
    """Train the mountain model and the three quantile tables. fit = train.fit."""
    df = mountain_cells(parts)
    if len(df) == 0 or not 0 < df["holdover"].sum() < len(df):
        return None
    mount = fit(df, "holdover", feats=feats)
    z_map = raw_z(fire_model, df[fire_model["features"]].values)
    z_m = raw_z(mount, df[feats].values)
    br = {"lon_max": LON_MAX, "elev_min": ELEV_MIN, "weight": WEIGHT, "cells": len(df),
          "model": mount, "q_map": table(z_map), "q_mount": table(z_m)}
    br["q_blend"] = table(WEIGHT * pct(br["q_mount"], z_m) + (1 - WEIGHT) * pct(br["q_map"], z_map))
    return br


def blended_z(br, z_map, x):
    """predict.py: one mountain cell, x = {feature: value}."""
    z_m = raw_z(br["model"], [x[f] for f in br["model"]["features"]])
    return float(mix(br, z_map, z_m))


def selftest():
    br = {"weight": WEIGHT, "q_map": table(np.arange(100.0)), "q_mount": table(np.arange(100.0)),
          "q_blend": table(np.linspace(0, 1, 100))}
    assert abs(float(mix(br, 50.0, 50.0)) - 50.0) < 1.0            # same order -> same score
    assert float(mix(br, 50.0, 99.0)) > float(mix(br, 50.0, 0.0))   # mountain model moves it
    assert bool(is_mountain(-120.0, 2000.0)) and not bool(is_mountain(-100.0, 2000.0))
    print("selftest OK")


if __name__ == "__main__":
    import sys
    selftest() if "--selftest" in sys.argv else print(__doc__)
