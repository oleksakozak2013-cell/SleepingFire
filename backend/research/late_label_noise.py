"""ARE LATE FIRES (4+ DAYS) PARTLY LABEL NOISE? (СВІТ-72, for the GENIUS final)
What it does: a fire is "from this strike" if a strike hit <= MATCH_KM away within MAX_DELAY_DAYS
  before the fire was found (the same rule as cells.match_fires). The longer the window, the
  easier it is for an UNRELATED strike to land near a fire by chance. Two checks per delay group
  (day 1 < 24 h, days 2-3, day 4+, delay = from the LAST nearby strike):
  1. How close and how many: median distance to the nearest strike and median number of strikes
     within MATCH_KM, compared between groups (95% bootstrap interval of the median).
  2. Shuffled time: move every strike +7 days and -7 days and match again. Strikes keep their
     places, so a fire that still "finds" a strike in the same delay group found it by chance.
     chance share = shifted matches / real matches in that group (mean of +7 and -7 days),
     95% bootstrap over fires. Edges of the season lose a few shifted strikes, so the share is
     a slight UNDER-estimate.
Input:  data/<region>/flashes.csv and results/regions/<region>/fires_matched.csv (strike regions).
Output: results/late_label_noise.json. Does NOT touch the model.
Run: python backend/research/late_label_noise.py   (--selftest: a tiny made-up check)

Чи пізні пожежі (4+ доби) часто «знаходять» чужий удар випадково? Зсуваємо дати ударів на ±7 діб.
"""
import json
import sys
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sleeping_fire.config import MATCH_KM, MAX_DELAY_DAYS
from sleeping_fire import paths
from auc_by_delay import GROUPS

OUT = paths.RESULTS / "late_label_noise.json"
NEAR_KM = 30.0          # look this far for the nearest strike
SHIFT_DAYS = (7, -7)
BOOT = 500
RNG = np.random.default_rng(72)


def to_km(lat, lon, lat0):
    """Flat km coordinates (good enough for 30 km)."""
    return np.c_[lon * 111.32 * np.cos(np.radians(lat0)), lat * 110.57]


def match(fires, strikes, shift_h=0.0):
    """Per fire: delay to the last strike within MATCH_KM (nan if none), count within MATCH_KM,
    nearest strike distance within NEAR_KM inside the same time window."""
    lat0 = fires.lat.mean()
    tree = cKDTree(to_km(strikes.lat.values, strikes.lon.values, lat0))
    t = strikes.t.values + shift_h
    pts = to_km(fires.lat.values, fires.lon.values, lat0)
    delay, count, near = [], [], []
    for p, found, idx in zip(pts, fires.t.values, tree.query_ball_point(pts, NEAR_KM)):
        idx = np.asarray(idx, dtype=int)
        ok = idx[(t[idx] <= found) & (t[idx] >= found - MAX_DELAY_DAYS * 24)]
        d = np.hypot(*(tree.data[ok] - p).T) if len(ok) else np.array([])
        close = ok[d <= MATCH_KM]
        delay.append(found - t[close].max() if len(close) else np.nan)
        count.append(len(close))
        near.append(d.min() if len(d) else np.nan)
    return np.array(delay), np.array(count), np.array(near)


def hours(s):
    return pd.to_datetime(s, utc=True).astype("int64").values / 3.6e12


def region_table(region):
    """All fires of one region with real and shifted delays."""
    fl = pd.read_csv(paths.data_dir(region) / "flashes.csv", usecols=["time", "lat", "lon"]).dropna()
    fl["t"] = hours(fl.time)
    fi = pd.read_csv(paths.results_dir(region) / "fires_matched.csv", usecols=["found", "lat", "lon"]).dropna()
    fi["t"] = hours(fi.found)
    out = fi[["lat", "lon"]].copy()
    out["delay"], out["count"], out["near"] = match(fi, fl)
    for s in SHIFT_DAYS:
        out[f"delay_{s:+d}"] = match(fi, fl, s * 24.0)[0]
    out["region"] = region
    return out


def strike_regions():
    return sorted(p.parent.name for p in paths.RESULTS.glob("regions/*/fires_matched.csv")
                  if (paths.data_dir(p.parent.name) / "flashes.csv").exists())


def in_group(delay, lo, hi):
    return (delay >= lo) & (delay < hi)


def chance_share(df, lo, hi):
    real = in_group(df.delay, lo, hi).sum()
    fake = np.mean([in_group(df[f"delay_{s:+d}"], lo, hi).sum() for s in SHIFT_DAYS])
    return fake / real if real else np.nan


def boot(df, fn):
    vals = [fn(df.iloc[RNG.integers(0, len(df), len(df))]) for _ in range(BOOT)]
    return [round(float(np.nanpercentile(vals, 2.5)), 3), round(float(np.nanpercentile(vals, 97.5)), 3)]


def group_row(df, lo, hi):
    g = df[in_group(df.delay, lo, hi)]
    return {"fires": int(len(g)),
            "median_count": float(g["count"].median()), "median_count_ci95": boot(g, lambda x: x["count"].median()),
            "median_near_km": round(float(g.near.median()), 2), "median_near_km_ci95": boot(g, lambda x: x.near.median()),
            "chance_share": round(float(chance_share(df, lo, hi)), 3),
            "chance_share_ci95": boot(df, lambda x: chance_share(x, lo, hi))}


def summary(df):
    return {name: group_row(df, lo, hi) for name, lo, hi in GROUPS}


def selftest():
    """One fire sits under a storm 2 h before discovery, another gets one stray strike 5 days before."""
    st = pd.DataFrame({"lat": [40.0] * 5 + [41.0], "lon": [-110.0] * 5 + [-111.0],
                       "t": [98.0] * 5 + [0.0]})
    fi = pd.DataFrame({"lat": [40.01, 41.0], "lon": [-110.0, -111.0], "t": [100.0, 120.0]})
    d, c, n = match(fi, st)
    assert abs(d[0] - 2) < 1e-9 and c[0] == 5 and n[0] < 2, (d, c, n)
    assert abs(d[1] - 120) < 1e-9 and c[1] == 1
    assert np.isnan(match(fi, st, 7 * 24.0)[0]).all()     # strikes moved after discovery: no match
    print("selftest OK")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    regions = strike_regions()
    df = pd.concat([region_table(r) for r in regions], ignore_index=True)
    out = {"what": "label noise by delay group: strikes near fires, and chance matches with strike dates shifted +-7 days",
           "regions": regions, "all_fires": int(len(df)), "match_km": MATCH_KM, "max_delay_days": MAX_DELAY_DAYS,
           "groups": summary(df),
           "by_region_chance_4plus": {r: round(float(chance_share(g, 72, np.inf)), 3) for r, g in df.groupby("region")}}
    for k, v in out["groups"].items():
        print(k, v, flush=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("записано", OUT)


if __name__ == "__main__":
    main()
