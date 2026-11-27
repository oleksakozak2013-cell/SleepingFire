"""rh_night_check.py - SECOND CHECK OF NIGHT HUMIDITY (СВ-ШІ3, reads only, model.json NOT touched)

feat_new.py found rh_night (mean humidity at local 0-6 h, 3 days after the strike)
better beyond noise for the sleeping fire in only 2 of 4 regions - not enough.
Here we check it harder, with at most 3 night windows fixed IN ADVANCE (no tuning):
  n0_6_3d   - local 0-6 h, 3 days   (the feat_new.py version)
  n22_6_3d  - local 22-6 h, 3 days  (the whole night)
  n0_6_1d   - local 0-6 h, 1 day    (only the first night)
Two tests, both with the logistic model, base features vs base + window:
  loro        - train on the other regions, test on this one
  strict_time - train on the other regions and 15-20 July, test on this region 21-25 July
Keep rule (PILOT.md СВ-ШІ3): a window goes into the model only if, for the sleeping
fire, the paired 95% AUC-difference interval is above 0 in the west in BOTH tests and
below 0 (worse beyond noise) in no region in either test.
Input:  results*/cells.csv (+ data*/ weather extras),
        data*/weather.csv
Output: results/rh_night_check.csv, results/rh_night_check.json
Run:   python backend/research/rh_night_check.py            (minutes; run in background with a log)
       python backend/research/rh_night_check.py --selftest
"""
import json, os, sys
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from sleeping_fire.model.train import FEATS_FOR
from research.loro_check import load
from research.model_compare import fast_auc, SPLIT
from research.feat_new import logit_score
from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

WINDOWS = {  # name: (night hours test on local hour, hours after the strike)
    "n0_6_3d": (lambda h: h < 6, 72),
    "n22_6_3d": (lambda h: (h < 6) | (h >= 22), 72),
    "n0_6_1d": (lambda h: h < 6, 24),
}
TARGET = "holdover"
N_BOOT = 200
rng = np.random.default_rng(11)


def night_rh(cells, we):
    """One column per window: mean night humidity after the strike (nearest weather point)."""
    pts = we[["glat", "glon"]].drop_duplicates().to_numpy()
    _, near = cKDTree(pts).query(np.c_[cells.lat, cells.lon])
    t_mid = pd.to_datetime(cells.t_mid, utc=True).dt.tz_localize(None).to_numpy()
    out = {w: np.full(len(cells), np.nan) for w in WINDOWS}
    groups = {k: g.sort_values("time") for k, g in we.groupby(["glat", "glon"], sort=False)}
    for p in np.unique(near):
        g = groups[tuple(pts[p])]
        t = g.time.to_numpy()
        hum = g.relative_humidity_2m.to_numpy().astype(float)
        local_h = (g.time.dt.hour.to_numpy() + pts[p][1] / 15.0) % 24
        idx = np.where(near == p)[0]
        start = np.searchsorted(t, t_mid[idx], side="right")
        for w, (is_night, hours) in WINDOWS.items():
            night = is_night(local_h)
            stop = np.searchsorted(t, t_mid[idx] + np.timedelta64(hours, "h"), side="right")
            for i, a, b in zip(idx, start, stop):
                m = night[a:b]
                if m.any():
                    out[w][i] = hum[a:b][m].mean()
    return out


def add_windows(df, data):
    we = pd.read_csv(os.path.join(data, "weather.csv"),
                     usecols=["time", "glat", "glon", "relative_humidity_2m"], parse_dates=["time"])
    df = df.copy()
    for w, col in night_rh(df, we).items():
        df[w] = col
    return df


def evaluate(parts, mode):
    rows = []
    for test in parts:
        te = parts[test]
        tr = pd.concat([parts[d] for d in parts if d != test], ignore_index=True)
        if mode == "strict_time":
            tr = tr[tr["day"].astype(str).str[:10] < SPLIT].reset_index(drop=True)
            te = te[te["day"].astype(str).str[:10] >= SPLIT].reset_index(drop=True)
        y = te[TARGET].values
        if y.sum() == 0 or tr[TARGET].sum() == 0:
            continue
        base = FEATS_FOR[TARGET]
        s0 = logit_score(tr, te, TARGET, base)
        boots = [rng.integers(0, len(y), len(y)) for _ in range(N_BOOT)]
        b0 = np.array([fast_auc(y[b], s0[b]) for b in boots])
        for w in WINDOWS:
            s1 = logit_score(tr, te, TARGET, base + [w])
            d = np.array([fast_auc(y[b], s1[b]) for b in boots]) - b0
            rows.append({"mode": mode, "region": test[8:], "window": w, "cells": len(y),
                         "positives": int(y.sum()), "auc_base": round(fast_auc(y, s0), 4),
                         "auc_with": round(fast_auc(y, s1), 4),
                         "diff_lo": round(float(np.nanpercentile(d, 2.5)), 4),
                         "diff_hi": round(float(np.nanpercentile(d, 97.5)), 4)})
            print(rows[-1], flush=True)
    return rows


def verdict(df):
    out, keep = {}, []
    for w in WINDOWS:
        d = df[df.window == w]
        west = {m: d[(d["mode"] == m) & (d.region == "west")] for m in ("loro", "strict_time")}
        west_ok = {m: bool(len(west[m]) and (west[m].diff_lo > 0).all()) for m in west}
        worse = d[d.diff_hi < 0][["mode", "region"]].to_dict("records")
        better = d[d.diff_lo > 0][["mode", "region"]].to_dict("records")
        ok = all(west_ok.values()) and not worse
        out[w] = {"west_beyond_noise": west_ok, "better_beyond_noise": better,
                  "worse_beyond_noise": worse, "keep": ok}
        if ok:
            keep.append(w)
    return out, keep


def selftest():
    t = pd.date_range("2024-07-01", periods=120, freq="h")
    we = pd.DataFrame({"time": t, "glat": 40.0, "glon": -120.0, "relative_humidity_2m": 50.0})
    local = (t.hour - 8) % 24                      # lon -120 -> local = UTC - 8 h
    we.loc[local < 6, "relative_humidity_2m"] = 80.0
    we.loc[local >= 22, "relative_humidity_2m"] = 60.0
    # strike 10 UTC 01.07 = 02 local; the 1-day window ends 10 UTC 02.07.
    # make the night after that (local 0-6 = UTC 8-14 of 03.07) much wetter:
    # the 1-day window must not see it, the 3-day one must
    wet = (t >= "2024-07-03 08:00") & (t < "2024-07-03 14:00")
    we.loc[wet, "relative_humidity_2m"] = 100.0
    cells = pd.DataFrame({"lat": [40.01], "lon": [-120.01], "t_mid": ["2024-07-01 10:00:00+00:00"]})
    r = night_rh(cells, we)
    assert r["n0_6_1d"][0] == 80.0, r
    assert r["n0_6_3d"][0] > 80.0, r
    assert 60.0 < r["n22_6_3d"][0] < r["n0_6_3d"][0], r   # 22-24 h at 60 pulls the mean down
    print("selftest OK")


def main():
    parts, _ = load()
    parts = {k: add_windows(v.reset_index(drop=True), paths.data_dir(k)).dropna(subset=list(WINDOWS))
             .reset_index(drop=True) for k, v in parts.items()}
    for k, v in parts.items():
        print(k, len(v), "cells", {w: round(float(v[w].mean()), 1) for w in WINDOWS}, flush=True)
    df = pd.DataFrame(evaluate(parts, "loro") + evaluate(parts, "strict_time"))
    os.makedirs("results", exist_ok=True)
    df.to_csv(paths.RESULTS / "rh_night_check.csv", index=False)
    v, keep = verdict(df)
    json.dump({"n_boot": N_BOOT, "target": TARGET, "windows_fixed_in_advance": list(WINDOWS),
               "rule": "west beyond noise in loro AND strict_time, worse beyond noise nowhere",
               "verdict": v, "keep": keep}, open(paths.RESULTS / "rh_night_check.json", "w"),
              indent=1, ensure_ascii=False)
    print(json.dumps(v, indent=1))
    print("keep:", keep, "| записано results/rh_night_check.csv, .json")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
