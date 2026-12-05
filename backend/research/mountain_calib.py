"""ARE THE SLEEPING-FIRE PERCENTAGES HONEST IN THE WESTERN MOUNTAINS? (СВІТ-86)
Why: СВІТ-85 re-orders mountain cells (lon <= -110, elevation >= 1500 m) with the mountain
  blend. The blend is turned back into an any-fire logit with the map's own quantile table, so the
  percentages SHOULD stay as honest as before. This checks it with numbers.
How: "leave one season out" over the western seasons, like mountain_blend_map.py --branch:
  the fire model and the mountain branch are trained on the other seasons only; for the held-out
  season's mountain cells two sleeping-fire chances are made exactly as the map does
  (predict.prob with the live model.json calibration for the cell's group and elevation third,
  times holdover_share): before = usual logit, after = mountain blend. The calibration pair and
  holdover_share come from the live model (fitted on all regions; fine for a before/after test).
Rule: pooled Brier after not worse than before by > 0.0005 AND mean prediction after within
  x1.5 of the real sleeping-fire share -> honest; otherwise a separate Platt for the mountains.
Input:  results/regions/*/cells.csv (via research.loro_check.load), backend/trained/model.json.
Output: results/mountain_calib.json and a printed table. Does NOT touch the model.
Run:    python backend/research/mountain_calib.py

Чи чесні відсотки сплячої пожежі в горах заходу після гірської гілки.
"""
import json

import numpy as np
import pandas as pd

from sleeping_fire import paths
from sleeping_fire.config import calib_group
from sleeping_fire.model import mountain
from sleeping_fire.model.predict import prob
from sleeping_fire.model.train import FEATS_FOR, fit
from research.loro_check import load
from research.mountain_model import is_mountain, is_west

OUT = paths.RESULTS / "mountain_calib.json"
MAX_BRIER_LOSS = 0.0005
MAX_RATIO = 1.5


def map_chance(live, te, z):
    """Sleeping chance the map would show for each cell, from a ready raw fire score z."""
    share = live["holdover_share"]
    return np.array([prob(live["fire"], None, calib_group(r.lat, r.lon), (r.lat, r.lon, r.elev_m), z=float(zi))
                     for r, zi in zip(te.itertuples(), z)]) * share


def season_check(parts, key, live):
    """Before/after chances for the mountain cells of one held-out western season."""
    te = parts[key][is_mountain(parts[key])].reset_index(drop=True)
    others = {k: p for k, p in parts.items() if k != key}
    fire = fit(pd.concat(others.values(), ignore_index=True), "fire", feats=FEATS_FOR["fire"])
    br = mountain.build(others, fire, fit, FEATS_FOR["holdover"])
    z_map = mountain.raw_z(fire, te[fire["features"]].values)
    z_new = mountain.mix(br, z_map, mountain.raw_z(br["model"], te[br["model"]["features"]].values))
    return te["holdover"].values.astype(float), map_chance(live, te, z_map), map_chance(live, te, z_new)


def summary(y, before, after):
    real = float(y.mean())
    row = {"cells": int(len(y)), "sleeping": int(y.sum()), "real_pct": round(100 * real, 3)}
    for name, p in (("before", before), ("after", after)):
        row[name] = {"predicted_pct": round(100 * float(p.mean()), 3),
                     "predicted_to_real": round(float(p.mean()) / max(real, 1e-9), 2),
                     "brier": round(float(np.mean((p - y) ** 2)), 6)}
    return row


def verdict(pooled):
    loss = pooled["after"]["brier"] - pooled["before"]["brier"]
    ratio = pooled["after"]["predicted_to_real"]
    ok = loss <= MAX_BRIER_LOSS and 1 / MAX_RATIO <= ratio <= MAX_RATIO
    return {"brier_loss": round(loss, 6), "ratio_after": ratio, "honest": bool(ok),
            "next": "nothing: percentages honest" if ok else "separate Platt for mountains in calibrate.py"}


def main():
    parts, weight = load()
    parts = {k: v.dropna(subset=["elev_m"]).reset_index(drop=True) for k, v in parts.items() if weight[k] >= 1}
    live = json.load(open(paths.MODEL, encoding="utf-8"))
    by_season, ys, bs, afs = {}, [], [], []
    for key in sorted(k for k in parts if is_west(k[8:])):
        y, b, a = season_check(parts, key, live)
        if len(y) == 0:
            continue
        by_season[key[8:]] = summary(y, b, a)
        print(key[8:], by_season[key[8:]], flush=True)
        ys.append(y); bs.append(b); afs.append(a)
    pooled = summary(np.concatenate(ys), np.concatenate(bs), np.concatenate(afs))
    out = {"pooled": pooled, "by_season": by_season, "verdict": verdict(pooled)}
    print("pooled", pooled, "\n", out["verdict"])
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
