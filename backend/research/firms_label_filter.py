"""СВІТ-99: do FIRMS labels in South America lie because people burn the same place again?

Satellite (FIRMS) labels say "a hot spot appeared after the strike". In farmland of
Chaco, Cerrado and the Andes people burn fields over and over, so many "lightning fires"
may be the next human burn. Test: for every storm cell, was there a hot spot within
5 km in the 30 days BEFORE the storm? Then
  1) share of fire labels / of all cells in such "already burning" places;
  2) leave-one-region-out AUC of the region with and without those cells (95% bootstrap).
If the filter lifts Chaco / Andes to fire AUC >= 0.6 and Mexico does not get worse beyond
noise, the filter belongs in fires_satellite.py; otherwise the conclusion goes to WORLD.md.
Read-only check: model.json NOT changed.
Input: results/regions/<region>/cells.csv, data/<region>/firms_archive.csv and firms_before30.csv
Output: results/firms_label_filter.json

Run (from the repo root, PYTHONPATH=backend):
    python backend/research/firms_label_filter.py --fetch   # FIRMS 30..8 days before (needs .firms_key)
    python backend/research/firms_label_filter.py           # -> results/firms_label_filter.json
"""
import json, sys
from datetime import timedelta
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sleeping_fire import paths
from sleeping_fire.config import FIRMS_REGIONS
from sleeping_fire.model.train import fit
from sleeping_fire.model.calibrate import boot_ci
from sleeping_fire.sources.fires_satellite import API, SOURCES, CLEAN_BEFORE_D, MATCH_KM, read_spots
from loro_check import load, TARGETS
from loro_all import scores

REGIONS = ("chaco", "andes_chile", "cerrado", "mexico_ca")
BEFORE_D = 30
BEFORE_FILE = "firms_before30.csv"
OUT = paths.ROOT / "results" / "firms_label_filter.json"


def fetch(region):
    """FIRMS hot spots from 30 to 8 days before the storms (the archive already has the last 7)."""
    import requests, io
    (w, s, e, n), start = FIRMS_REGIONS[region][0], FIRMS_REGIONS[region][1].date()
    key = (paths.ROOT / ".firms_key").read_text().strip()
    d, end, parts = start - timedelta(days=BEFORE_D), start - timedelta(days=CLEAN_BEFORE_D + 1), []
    for src in SOURCES:
        day = d
        while day <= end:
            days = min(5, (end - day).days + 1)
            r = requests.get(API.format(key=key, src=src, box=f"{w},{s},{e},{n}", days=days,
                                        date=day.isoformat()), timeout=180)
            r.raise_for_status()
            if r.text.startswith("latitude"):
                parts.append(pd.read_csv(io.StringIO(r.text)))
            day += timedelta(days=days)
    df = pd.concat(parts, ignore_index=True)
    df = df[df["confidence"].astype(str).str.lower() != "l"]
    df.to_csv(paths.data_dir(region) / BEFORE_FILE, index=False)
    print(region, "hot spots before:", len(df), flush=True)


def xy(lat, lon, lat0):
    """Degrees -> km on a flat map around lat0 (good enough for 5 km)."""
    return np.c_[np.asarray(lon) * 111.2 * np.cos(np.radians(lat0)), np.asarray(lat) * 111.2]


def burned_before(cells, spots):
    """True for a cell with a hot spot within MATCH_KM in the BEFORE_D days before its storm."""
    lat0 = float(cells["lat"].mean())
    tree = cKDTree(xy(spots["lat"], spots["lon"], lat0))
    t = spots["time"].values
    near = tree.query_ball_point(xy(cells["lat"], cells["lon"], lat0), r=MATCH_KM)
    when = pd.to_datetime(cells["t_mid"], utc=True).values
    lo = when - np.timedelta64(BEFORE_D, "D")
    return np.array([bool(((t[i] >= a) & (t[i] < b)).any()) if i else False
                     for i, a, b in zip(near, lo, when)])


def spots_of(region):
    """Vegetation hot spots of the 30 days before the storms + the archive used for labels."""
    files = [paths.data_dir(region) / BEFORE_FILE, paths.data_dir(region) / "firms_archive.csv"]
    return pd.concat([read_spots(f) for f in files if f.exists()], ignore_index=True)


def measure(m, df, target):
    """AUC with a 95% bootstrap interval, None if the cells have no positives."""
    from sklearn.metrics import roc_auc_score
    if df[target].nunique() < 2:
        return None
    s = scores(m, df)
    return {"auc": round(float(roc_auc_score(df[target], s)), 3), "ci95": boot_ci(df[target].values, s)}


def check(region, parts, weight):
    test = "results_" + region
    cells = parts[test]
    hit = burned_before(cells, spots_of(region))
    train = [d for d in parts if d != test]
    df = pd.concat([parts[d] for d in train], ignore_index=True)
    w = pd.concat([pd.Series(weight[d], index=parts[d].index) for d in train], ignore_index=True).values
    row = {"cells": len(cells), "burned_before_share": round(float(hit.mean()), 3),
           "fires": int(cells["fire"].sum()),
           "fire_share_burned_before": round(float(hit[cells["fire"].values == 1].mean()), 3),
           "fire_rate_burned": round(float(cells["fire"].values[hit].mean()), 3) if hit.any() else None,
           "fire_rate_clean": round(float(cells["fire"].values[~hit].mean()), 3),
           "cells_after_filter": int((~hit).sum()), "fires_after_filter": int(cells["fire"].values[~hit].sum())}
    for t in TARGETS:
        m = fit(df, t, w=w)
        row[t] = {"all": measure(m, cells, t), "filtered": measure(m, cells[~hit], t)}
    print(region, json.dumps(row), flush=True)
    return row


def verdict(regions):
    """One line: does the filter lift any South American region to fire AUC >= 0.6?"""
    lifted = [r for r, v in regions.items() if r != "mexico_ca" and v["fire"]["filtered"]
              and v["fire"]["all"]["auc"] < 0.6 <= v["fire"]["filtered"]["auc"]]
    parts = [f"{r} {v['fire']['all']['auc']}->{v['fire']['filtered']['auc']}" for r, v in regions.items()]
    return ("filter helps: " + ", ".join(lifted) if lifted else "filter does not rescue: ") +         " fire AUC all->filtered " + "; ".join(parts)


def main():
    if "--fetch" in sys.argv:
        for r in REGIONS:
            fetch(r)
        return
    parts, weight = load()
    out = {"before_days": BEFORE_D, "radius_km": MATCH_KM,
           "regions": {r: check(r, parts, weight) for r in REGIONS if "results_" + r in parts}}
    out["verdict"] = verdict(out["regions"])
    OUT.write_text(json.dumps(out, indent=1))
    print("written", OUT)


if __name__ == "__main__":
    main()
