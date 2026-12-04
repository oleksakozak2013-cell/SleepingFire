"""drought_before.py - DOES A LONG DROUGHT BEFORE THE STORM HELP? (СВІТ-83, model.json NOT touched)

Why: in canada_east_2023 the fires stood in drier soil (soil_before AUC 0.43, СВІТ-81), but
  our regional weather starts only one day before the storms, so the model never sees a
  month-long drought. Two new features from the Open-Meteo archive (0.5 degree points):
  rain30_mm - total rain in the 30 days before the storm day
  soil30    - mean soil moisture 7-28 cm deep in the same 30 days (m3/m3)
Honest test (same as feat_new.py): leave-one-region-out logistic model, base features vs
  base + one new feature, paired 95% bootstrap (200) of the AUC difference.
Rule (PILOT.md, СВІТ-83): KEEP a feature only if the sleeping fire AUC in canada_east_2023
  is higher beyond noise AND no region gets worse by more than 0.01.
Input:  results/regions/<r>/cells.csv, data/<r>/drought30.csv (made by --fetch)
Output: data/<r>/drought30.csv (download), results/drought_before.csv, .json
Run:   python backend/research/drought_before.py --fetch   (download, slow: background + log, resumable)
       python backend/research/drought_before.py           (the test, after the download)
       python backend/research/drought_before.py --selftest
"""
import json, sys, time
import numpy as np
import pandas as pd
import requests

from sleeping_fire import paths
from sleeping_fire.model.train import FEATS_FOR
from research.feat_new import logit_score
from research.model_compare import fast_auc

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

URL = "https://archive-api.open-meteo.com/v1/archive"
NEW = ["rain30_mm", "soil30"]
TARGETS = ("fire", "holdover")
LOOKBACK = 30
STEP = 0.5
BATCH = 40
N_BOOT = 200
KEY_REGION = "canada_east_2023"
MAX_LOSS = 0.01
rng = np.random.default_rng(83)


def coarse(x):
    return np.round(np.round(np.asarray(x, float) / STEP) * STEP, 2)


def storm_days(cells):
    return pd.to_datetime(cells.day, utc=True).dt.tz_localize(None).dt.normalize()


# ---------- download ----------

def fetch_batch(pts, start, end):
    """Daily rain and daily-mean soil moisture for a list of (lat, lon) points."""
    q = {"latitude": ",".join(str(p[0]) for p in pts), "longitude": ",".join(str(p[1]) for p in pts),
         "start_date": start, "end_date": end, "daily": "precipitation_sum",
         "hourly": "soil_moisture_7_to_28cm", "timezone": "GMT"}
    for wait in (0, 60, 300, 900):
        time.sleep(wait)
        r = requests.get(URL, params=q, timeout=120)
        if r.status_code == 200:
            js = r.json()
            return js if isinstance(js, list) else [js]
        print("  HTTP", r.status_code, r.text[:120], "- wait", flush=True)
    raise RuntimeError("Open-Meteo refused 4 times")


def to_rows(p, js):
    d = pd.DataFrame({"date": pd.to_datetime(js["daily"]["time"]), "rain_mm": js["daily"]["precipitation_sum"]})
    h = pd.DataFrame({"t": pd.to_datetime(js["hourly"]["time"]), "soil": js["hourly"]["soil_moisture_7_to_28cm"]})
    soil = h.groupby(h.t.dt.normalize()).soil.mean()
    d["soil"] = d.date.map(soil)
    d["glat"], d["glon"] = p
    return d


def fetch_region(region):
    """Download data/<region>/drought30.csv point by point; points already saved are skipped."""
    cells = pd.read_csv(paths.results_dir(region) / "cells.csv", usecols=["day", "lat", "lon"])
    days = storm_days(cells)
    start = (days.min() - pd.Timedelta(days=LOOKBACK)).strftime("%Y-%m-%d")
    end = days.max().strftime("%Y-%m-%d")
    pts = sorted(set(zip(coarse(cells.lat), coarse(cells.lon))))
    out = paths.data_dir(region) / "drought30.csv"
    done = set()
    if out.exists():
        old = pd.read_csv(out, usecols=["glat", "glon"])
        done = set(zip(old.glat.round(2), old.glon.round(2)))
    todo = [p for p in pts if p not in done]
    print(region, len(pts), "points,", len(todo), "to download,", start, "..", end, flush=True)
    for i in range(0, len(todo), BATCH):
        part = todo[i:i + BATCH]
        rows = pd.concat([to_rows(p, js) for p, js in zip(part, fetch_batch(part, start, end))])
        rows.to_csv(out, mode="a", header=not out.exists(), index=False)
        print(f"  {region}: {min(i + BATCH, len(todo))}/{len(todo)}", flush=True)
        time.sleep(2)


def fetch_all(regions):
    for r in regions:
        fetch_region(r)
    print("ГОТОВО", flush=True)


# ---------- features ----------

def drought_feats(cells, dr):
    """rain30_mm and soil30 for every cell: the 30 days BEFORE its storm day at its 0.5 degree point."""
    dr = dr.assign(glat=dr.glat.round(2), glon=dr.glon.round(2), date=pd.to_datetime(dr.date))
    keys = pd.DataFrame({"glat": coarse(cells.lat), "glon": coarse(cells.lon), "day": storm_days(cells).values})
    uniq = keys.drop_duplicates().reset_index(drop=True)
    vals = np.full((len(uniq), 2), np.nan)
    groups = {k: g.sort_values("date") for k, g in dr.groupby(["glat", "glon"], sort=False)}
    for k, idx in uniq.groupby(["glat", "glon"], sort=False).indices.items():
        g = groups.get(k)
        if g is None:
            continue
        t = g.date.values
        for i in idx:
            day = uniq.day.values[i]
            m = (t < day) & (t >= day - np.timedelta64(LOOKBACK, "D"))
            if m.sum() >= LOOKBACK - 2:
                vals[i] = [g.rain_mm.values[m].sum(), np.nanmean(g.soil.values[m])]
    v = keys.merge(uniq.assign(rain30_mm=vals[:, 0], soil30=vals[:, 1]), how="left", on=["glat", "glon", "day"])
    return v.rain30_mm.values, v.soil30.values


def load_parts():
    from research.loro_check import load
    parts, _ = load()
    out = {}
    for k, v in parts.items():
        f = paths.data_dir(k) / "drought30.csv"
        if not f.exists():
            print("no drought30.csv for", k, "- skipped", flush=True)
            continue
        v = v.reset_index(drop=True).copy()
        v["rain30_mm"], v["soil30"] = drought_feats(v, pd.read_csv(f))
        out[k] = v.dropna(subset=NEW).reset_index(drop=True)
        print(k, len(out[k]), "cells", {f_: round(float(out[k][f_].mean()), 3) for f_ in NEW}, flush=True)
    return out


# ---------- test ----------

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
                d = np.array([fast_auc(y[b], s1[b]) for b in boots]) - b0
                rows.append({"region": paths.region_name(test), "target": t, "feature": f, "cells": len(y),
                             "positives": int(y.sum()), "auc_base": round(fast_auc(y, s0), 4),
                             "auc_with": round(fast_auc(y, s1), 4),
                             "diff_lo": round(float(np.nanpercentile(d, 2.5)), 4),
                             "diff_hi": round(float(np.nanpercentile(d, 97.5)), 4)})
                print(rows[-1], flush=True)
    return pd.DataFrame(rows)


def verdict(df):
    out = {}
    h = df[df.target == "holdover"]
    for f in NEW:
        d = h[h.feature == f]
        key = d[d.region == KEY_REGION]
        worst = float((d.auc_with - d.auc_base).min()) if len(d) else float("nan")
        out[f] = {"key_better_beyond_noise": bool(len(key) and key.diff_lo.iloc[0] > 0),
                  "worst_diff": round(worst, 4), "regions": len(d),
                  "regions_better_beyond_noise": int((d.diff_lo > 0).sum()),
                  "regions_worse_beyond_noise": int((d.diff_hi < 0).sum())}
        out[f]["keep"] = out[f]["key_better_beyond_noise"] and worst >= -MAX_LOSS
    return out


def selftest():
    dates = pd.date_range("2024-06-01", periods=40, freq="D")
    dr = pd.DataFrame({"glat": 45.0, "glon": -80.0, "date": dates, "rain_mm": 1.0, "soil": 0.2})
    dr.loc[dr.date >= "2024-07-01", "rain_mm"] = 50.0        # rain ON/after the storm day must not count
    cells = pd.DataFrame({"lat": [45.1], "lon": [-80.2], "day": ["2024-07-01 00:00:00+00:00"]})
    r, s = drought_feats(cells, dr)
    assert abs(r[0] - 30.0) < 1e-9 and abs(s[0] - 0.2) < 1e-9, (r, s)
    cells.loc[0, "lat"] = 50.0                                # no weather point -> NaN
    assert np.isnan(drought_feats(cells, dr)[0][0])
    print("selftest OK")


def main():
    parts = load_parts()
    df = evaluate(parts)
    df.to_csv(paths.RESULTS / "drought_before.csv", index=False)
    v = verdict(df)
    json.dump({"n_boot": N_BOOT, "lookback_days": LOOKBACK, "rule": f"{KEY_REGION} holdover diff beyond noise "
               f"and no region worse than -{MAX_LOSS}", "verdict": v},
              open(paths.RESULTS / "drought_before.json", "w"), indent=1)
    print(json.dumps(v, indent=1))


def fetch_main():
    from research.loro_check import load
    regions = [paths.region_name(k) for k in load()[0]]
    fetch_all(sorted(regions, key=lambda r: r != KEY_REGION))      # the key region first


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--fetch" in sys.argv:
        fetch_main()
    else:
        main()
