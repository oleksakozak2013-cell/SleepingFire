"""feat_new.py - DO NEW FEATURES HELP? (СВ-ШІ2 b, reads only, model.json NOT touched)

Four new features made from data we already have (no new downloads):
  dry_after_d - days without rain (< 0.2 mm/h) after the strike, until the first rain
                (capped at 5 days). Long dry spell = a smouldering root is not put out.
  rh_night    - mean air humidity at NIGHT (local 0-6 h) in the 3 days after the strike.
                Dry nights = the ember does not get damp.
  slope_m_km  - how steep the ground is around the cell (elevation change per km,
                from the neighbour cells in terrain.csv).
  sun_face    - how much the slope faces the equator (south in the north, north in the
                south), in m/km. Sun-facing slopes are hotter and drier.
Honest test (same as model_compare.py): leave-one-region-out with the logistic model.
For every feature: base features vs base + this feature, AUC difference with a paired
95% bootstrap interval. A feature is KEPT only if the interval is above 0 for the
sleeping fire in >= 3 of 4 regions (PILOT.md rule "beyond noise").
Input:  results*/cells.csv (+ data*/ weather extras),
        data*/weather.csv and terrain.csv
Output: results/feat_new.csv, results/feat_new.json
Run:   python backend/research/feat_new.py           (minutes; run in background with a log)
       python backend/research/feat_new.py --selftest
"""
import json, os, sys
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from sleeping_fire.model.train import fit, FEATS_FOR
from research.loro_check import load
from research.model_compare import fast_auc
from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

NEW = ["dry_after_d", "rh_night", "slope_m_km", "sun_face"]
TARGETS = ("fire", "holdover")
RAIN_MM = 0.2
DRY_CAP_H = 120
N_BOOT = 200
KM_PER_DEG = 111.2
CELL_DEG = 0.1
rng = np.random.default_rng(7)


def weather_feats(cells, we):
    """dry_after_d and rh_night for every cell from the hourly weather table (UTC)."""
    pts = we[["glat", "glon"]].drop_duplicates().to_numpy()
    _, near = cKDTree(pts).query(np.c_[cells.lat, cells.lon])
    t_mid = pd.to_datetime(cells.t_mid, utc=True).dt.tz_localize(None).to_numpy()
    lon = cells.lon.to_numpy()
    dry = np.full(len(cells), np.nan)
    rh = np.full(len(cells), np.nan)
    groups = {k: g.sort_values("time") for k, g in we.groupby(["glat", "glon"], sort=False)}
    for p in np.unique(near):
        g = groups[tuple(pts[p])]
        t = g.time.to_numpy()
        rain = g.precipitation.to_numpy() >= RAIN_MM
        hum = g.relative_humidity_2m.to_numpy().astype(float)
        local_h = (g.time.dt.hour.to_numpy() + pts[p][1] / 15.0) % 24
        night = local_h < 6
        idx = np.where(near == p)[0]
        start = np.searchsorted(t, t_mid[idx], side="right")
        stop72 = np.searchsorted(t, t_mid[idx] + np.timedelta64(72, "h"), side="right")
        for i, a, b in zip(idx, start, stop72):
            seg = rain[a:a + DRY_CAP_H]
            if len(seg) == 0:
                continue
            first = np.argmax(seg) if seg.any() else len(seg)
            dry[i] = first / 24.0
            m = night[a:b]
            if m.any():
                rh[i] = hum[a:b][m].mean()
    return dry, rh


def terrain_feats(cells, ter):
    """slope (m/km) and equator-facing component (m/km) from the 4 neighbour cells."""
    z = dict(zip(zip(ter.cx, ter.cy), ter.elev_m))
    cx, cy, lat = cells.cx.to_numpy(), cells.cy.to_numpy(), cells.lat.to_numpy()
    get = np.vectorize(lambda a, b: z.get((a, b), np.nan), otypes=[float])
    dx_km = 2 * CELL_DEG * KM_PER_DEG * np.cos(np.radians(lat))
    dy_km = 2 * CELL_DEG * KM_PER_DEG
    dzdx = (get(cx + 1, cy) - get(cx - 1, cy)) / dx_km
    dzdy = (get(cx, cy + 1) - get(cx, cy - 1)) / dy_km      # + = ground rises to the north
    slope = np.hypot(dzdx, dzdy)
    # ground rising to the north faces south: in the north (lat > 0) that faces the sun
    sun = np.sign(lat) * dzdy
    return slope, sun


def add_new(df, data):
    we = pd.read_csv(os.path.join(data, "weather.csv"),
                     usecols=["time", "glat", "glon", "precipitation", "relative_humidity_2m"],
                     parse_dates=["time"])
    ter = pd.read_csv(os.path.join(data, "terrain.csv"))
    df = df.copy()
    df["dry_after_d"], df["rh_night"] = weather_feats(df, we)
    df["slope_m_km"], df["sun_face"] = terrain_feats(df, ter)
    return df


def logit_score(tr, te, target, feats, w=None):
    m = fit(tr, target, feats=feats, w=w)
    return (te[feats].values - np.array(m["mean"])) / np.array(m["scale"]) @ np.array(m["coef"])


def evaluate(parts):
    rows = []
    for test in parts:
        te = parts[test]
        tr = pd.concat([parts[d] for d in parts if d != test], ignore_index=True)
        for t in TARGETS:
            y = te[t].values
            if y.sum() == 0 or tr[t].sum() == 0:
                continue
            base = FEATS_FOR[t]
            s0 = logit_score(tr, te, t, base)
            boots = [rng.integers(0, len(y), len(y)) for _ in range(N_BOOT)]
            b0 = np.array([fast_auc(y[b], s0[b]) for b in boots])
            for f in NEW:
                s1 = logit_score(tr, te, t, base + [f])
                b1 = np.array([fast_auc(y[b], s1[b]) for b in boots])
                d = b1 - b0
                rows.append({"region": test[8:], "target": t, "feature": f, "cells": len(y),
                             "positives": int(y.sum()), "auc_base": round(fast_auc(y, s0), 4),
                             "auc_with": round(fast_auc(y, s1), 4),
                             "diff_lo": round(float(np.nanpercentile(d, 2.5)), 4),
                             "diff_hi": round(float(np.nanpercentile(d, 97.5)), 4)})
                print(rows[-1], flush=True)
    return pd.DataFrame(rows)


def verdict(df):
    out = {}
    for t in TARGETS:
        out[t] = {}
        for f in NEW:
            d = df[(df.target == t) & (df.feature == f)]
            out[t][f] = {"regions_better_beyond_noise": int((d.diff_lo > 0).sum()),
                         "regions_worse_beyond_noise": int((d.diff_hi < 0).sum()),
                         "regions": len(d), "mean_diff": round(float((d.auc_with - d.auc_base).mean()), 4)}
    keep = [f for f in NEW if out["holdover"][f]["regions_better_beyond_noise"] >= 3]
    return out, keep


def selftest():
    # one weather point, strike at 10:00 UTC, rain starts 30 h later
    t = pd.date_range("2024-07-01", periods=200, freq="h")
    we = pd.DataFrame({"time": t, "glat": 40.0, "glon": -120.0, "precipitation": 0.0,
                       "relative_humidity_2m": 50.0})
    we.loc[40:, "precipitation"] = 1.0          # 10 + 30 = hour 40 -> first rain
    local = (t.hour - 8) % 24                    # lon -120 -> local = UTC - 8 h
    we.loc[local < 6, "relative_humidity_2m"] = 80.0
    cells = pd.DataFrame({"lat": [40.01], "lon": [-120.01], "t_mid": ["2024-07-01 10:00:00+00:00"],
                          "cx": [0], "cy": [0]})
    dry, rh = weather_feats(cells, we)
    assert abs(dry[0] - 29 / 24) < 1e-9, dry   # hours 11..39 dry = 29 h
    assert rh[0] == 80.0, rh
    # ground rises 100 m to the north over 2 cells -> faces south (sun in the north hemisphere)
    ter = pd.DataFrame({"cx": [0, 0, 1, -1], "cy": [1, -1, 0, 0], "elev_m": [100, 0, 50, 50]})
    slope, sun = terrain_feats(cells, ter)
    assert sun[0] > 0 and abs(slope[0] - sun[0]) < 1e-9, (slope, sun)
    cells.loc[0, "lat"] = -40.0                  # same slope in the south faces away from the sun
    _, sun_s = terrain_feats(cells, ter)
    assert sun_s[0] < 0
    print("selftest OK")


def main():
    parts, _ = load()
    parts = {k: add_new(v.reset_index(drop=True), paths.data_dir(k)).dropna(subset=NEW).reset_index(drop=True)
             for k, v in parts.items()}
    for k, v in parts.items():
        print(k, len(v), "cells", {f: round(float(v[f].mean()), 2) for f in NEW}, flush=True)
    df = evaluate(parts)
    os.makedirs("results", exist_ok=True)
    df.to_csv(paths.RESULTS / "feat_new.csv", index=False)
    v, keep = verdict(df)
    json.dump({"n_boot": N_BOOT, "rule": ">=3 of 4 regions, paired 95% diff interval above 0 (holdover)",
               "verdict": v, "keep": keep}, open(paths.RESULTS / "feat_new.json", "w"), indent=1)
    print(json.dumps(v, indent=1))
    print("keep:", keep, "| записано results/feat_new.csv, .json")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
