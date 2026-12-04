"""WHY IS THE canada_east_2023 SEASON ALMOST A COIN TOSS? (СВІТ-81, for the GENIUS final)
What it does: СВІТ-79 showed that eastern Canada June 2023 (Quebec record start) has sleeping-fire
  AUC 0.578 and fire AUC 0.610, and that heat / dry air after the storm do not raise the chance there.
  Two questions:
  (a) are the labels noisy? Using raw NASA FIRMS hot spots (VIIRS, both satellites):
      - share of database fires >= 100 acres that FIRMS never sees within 5 km and -1..+5 days
        (a big fire must be visible from orbit, so "unseen" = wrong place or date in the database);
      - share of positive cells that ALREADY had a hot spot <= 5 km in the 7 days before the storm
        (the "new" fire was really an old one spreading) - and the same for negative cells;
      - recall / precision of the satellite lightning labels vs the database (like firms_vs_wfigs.py).
      The western US (has a FIRMS archive too) is the yardstick.
  (b) do the features behave differently there? One-feature AUC for fire and sleeping fire in
      canada_east_2023 vs all other database regions pooled (rain before the storm = soil_before).
Verdict: label noise found if >= 30 % of positives already burned or >= 30 % of big fires are unseen;
  odd feature found if its AUC is < 0.45 only there (>= 0.5 elsewhere), or > 0.55 only there.
Input:  results/regions/*/cells.csv, data/<region>/fires.csv, firms_archive.csv, fires_firms.csv
        (SF_REGION=canada_east_2023 python -m sleeping_fire fires-satellite downloads them).
Output: results/canada_east_2023_check.json. Does NOT touch the model.
Run: python backend/research/canada_east_2023_check.py   (--selftest: a tiny made-up check)

Чому сезон canada_east_2023 майже навмання: шум міток (FIRMS) і чи інакше там працюють ознаки.
"""
import json
import math
import sys
import numpy as np
import pandas as pd
from sleeping_fire import paths
from sleeping_fire.sources.fires_satellite import read_spots
from loro_check import load, TARGETS, FEATS
from model_compare import fast_auc
from firms_vs_wfigs import compare

OUT = paths.RESULTS / "canada_east_2023_check.json"
SEASON = "canada_east_2023"
YARDSTICK = "west"
KM = 5.0
BIG_ACRES = 100
NOISE_SHARE = 0.30
CELL = 0.1


def spot_index(spots):
    """hot spots grouped by 0.1 deg cell -> arrays (time ns, lat, lon)."""
    s = spots.assign(cx=(spots.lon // CELL).astype(int), cy=(spots.lat // CELL).astype(int))
    return {k: (g.time.astype("int64").to_numpy(), g.lat.to_numpy(), g.lon.to_numpy()) for k, g in s.groupby(["cx", "cy"])}


def any_spot(idx, lat, lon, t, lo_h, hi_h):
    """is there a hot spot <= KM from (lat, lon) between t+lo_h and t+hi_h hours?"""
    t0, t1 = t.value + int(lo_h * 3.6e12), t.value + int(hi_h * 3.6e12)
    cx, cy = int(lon // CELL), int(lat // CELL)
    kx = 111.2 * math.cos(math.radians(lat))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            g = idx.get((cx + dx, cy + dy))
            if g is None:
                continue
            ts, la, lo = g
            m = (ts >= t0) & (ts <= t1)
            if m.any() and (np.hypot((lo[m] - lon) * kx, (la[m] - lat) * 111.2) <= KM).any():
                return True
    return False


def unseen_big(fires, idx):
    big = fires[fires.acres >= BIG_ACRES]
    seen = [any_spot(idx, r.lat, r.lon, r.found, -24, 120) for r in big.itertuples()]
    return {"big_fires": int(len(big)), "unseen_share": round(1 - float(np.mean(seen)), 3) if len(big) else None}


def burned_before(cells, idx):
    """share of positive / negative cells with a hot spot <= 5 km in the 7 days before the storm."""
    out = {}
    for t in TARGETS:
        for name, sub in (("pos", cells[cells[t] == 1]), ("neg", cells[cells[t] == 0].sample(min(2000, (cells[t] == 0).sum()), random_state=81))):
            hit = [any_spot(idx, r.lat, r.lon, r.t_mid, -7 * 24, 0) for r in sub.itertuples()]
            out[f"{t}_{name}"] = {"cells": int(len(sub)), "burned_before_share": round(float(np.mean(hit)), 3) if len(sub) else None}
    return out


def label_noise(region):
    d, res = paths.data_dir(region), paths.results_dir(region)
    fires = pd.read_csv(d / "fires.csv")
    fires["found"] = pd.to_datetime(fires["found"], utc=True)
    cells = pd.read_csv(res / "cells.csv")
    cells["t_mid"] = pd.to_datetime(cells["t_mid"], utc=True)
    idx = spot_index(read_spots(d / "firms_archive.csv"))
    lab = pd.read_csv(d / "fires_firms.csv")
    for c in ("strike", "first_spot"):
        lab[c] = pd.to_datetime(lab[c], utc=True)
    return {"unseen": unseen_big(fires, idx), "burned_before": burned_before(cells, idx),
            "firms_labels_vs_database": compare(fires, lab)}


def feature_auc(parts):
    """one-feature AUC per target: the season vs all other database regions pooled."""
    key = next(k for k in parts if paths.region_name(k) == SEASON)
    rest = pd.concat([d for k, d in parts.items() if k != key], ignore_index=True)
    out = {}
    for t in TARGETS:
        out[t] = {f: {"season": round(fast_auc(parts[key][t].values, parts[key][f].values), 3),
                      "others": round(fast_auc(rest[t].values, rest[f].values), 3)} for f in FEATS}
    return out


def odd_features(fa):
    odd = []
    for t, rows in fa.items():
        for f, v in rows.items():
            if (v["season"] < 0.45 and v["others"] >= 0.5) or (v["season"] > 0.55 and v["others"] <= 0.5):
                odd.append(f"{t}:{f}")
    return odd


def verdict(noise, odd):
    n = noise[SEASON]
    shares = [n["unseen"]["unseen_share"] or 0] + [n["burned_before"][f"{t}_pos"]["burned_before_share"] or 0 for t in TARGETS]
    return {"label_noise": bool(max(shares) >= NOISE_SHARE), "max_noise_share": max(shares), "odd_features": odd,
            "cause_found": bool(max(shares) >= NOISE_SHARE or odd)}


def selftest():
    T = pd.Timestamp("2023-06-05 18:00", tz="UTC")
    idx = spot_index(pd.DataFrame({"time": [T - pd.Timedelta(days=2), T + pd.Timedelta(days=1)],
                                   "lat": [50.0, 52.0], "lon": [-75.0, -70.0]}))
    assert any_spot(idx, 50.02, -75.0, T, -168, 0)          # 2 km away, 2 days before -> yes
    assert not any_spot(idx, 50.2, -75.0, T, -168, 0)       # 22 km away -> no
    assert not any_spot(idx, 52.0, -70.0, T, -168, 0)       # after the storm -> not "before"
    fa = {"fire": {"soil_before": {"season": 0.40, "others": 0.52}, "tmax_after": {"season": 0.50, "others": 0.60}}}
    assert odd_features(fa) == ["fire:soil_before"], odd_features(fa)
    noise = {SEASON: {"unseen": {"unseen_share": 0.1}, "burned_before": {"fire_pos": {"burned_before_share": 0.35},
                                                                          "holdover_pos": {"burned_before_share": 0.2}}}}
    assert verdict(noise, [])["label_noise"]
    print("selftest OK")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    noise = {r: label_noise(r) for r in (SEASON, YARDSTICK)}
    sys.argv.append("--no-firms")
    parts, _ = load()
    fa = feature_auc(parts)
    res = {"label_noise": noise, "feature_auc": fa, "verdict": verdict(noise, odd_features(fa))}
    json.dump(res, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps(res, ensure_ascii=False, indent=1), "\nзаписано", OUT)


if __name__ == "__main__":
    main()
