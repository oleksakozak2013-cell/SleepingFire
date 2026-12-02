"""SATELLITE LABELS "PROBABLY LIGHTNING" (English summary for the GENIUS final)
What: outside the USA and Canada there is no fire database that says WHY a fire started.
  So we make our own (weaker) labels from NASA FIRMS hot spots:
  a 0.1 deg cell gets "fire probably from lightning" when
    1) a FIRMS hot spot appears <= 5 km from a GLM lightning strike,
    2) 0..12 days AFTER that strike (delay > 24 h = "sleeping" fire),
    3) and there were NO hot spots <= 5 km in the 7 days BEFORE the strike
       (this drops farm burning and fires that were already burning).
Input: data_<region>/flashes.csv (GLM strikes), FIRMS archive hot spots
  (data_<region>/firms_archive.csv, downloaded with a free MAP_KEY from .firms_key)
Output: data_<region>/fires_firms.csv: cx, cy, strike time, first hot spot time, delay_h
Run: SF_REGION=cerrado python -m sleeping_fire fires-satellite           (download if needed + label)
     python -m sleeping_fire fires-satellite --selftest                   (check the rules on made-up data)

Мітки «ймовірно від блискавки» без бази пожеж (СВ-АМ1). Ключ FIRMS (MAP_KEY) безкоштовний,
але його отримує Олекса (пошта) і кладе в .firms_key — без ключа скрипт лише каже, чого бракує.
"""
import math, os, sys
from datetime import timedelta

import pandas as pd

MATCH_KM = 5.0
AFTER_MIN_H, AFTER_MAX_D = 0, 12   # hot spot 0..12 days after the strike
CLEAN_BEFORE_D = 7                 # no hot spot nearby 7 days before the strike
CELL = 0.1
# FIRMS archive (standard processing). Area API gives at most 5 days per request.
API = "https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{src}/{box}/{days}/{date}"
SOURCES = ["VIIRS_SNPP_SP", "VIIRS_NOAA20_SP"]


def km(lat1, lon1, lat2, lon2):
    """Distance on Earth (km), good enough for 5 km."""
    dy = (lat2 - lat1) * 111.2
    dx = (lon2 - lon1) * 111.2 * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot(dx, dy)


def label(flashes, spots):
    """flashes: DataFrame time, lat, lon; spots: DataFrame time, lat, lon (UTC, tz-aware).
    Returns one row per 0.1 deg cell with a lightning-like fire (earliest match)."""
    f = flashes.copy()
    f["hour"] = f["time"].dt.floor("h")
    f["cx"] = (f["lon"] // CELL).astype(int)
    f["cy"] = (f["lat"] // CELL).astype(int)
    # one strike per cell per hour (mean position) - GLM gives many flashes per storm
    f = f.groupby(["cx", "cy", "hour"], as_index=False)[["lat", "lon"]].mean()
    s = spots.copy()
    s["cx"] = (s["lon"] // CELL).astype(int)
    s["cy"] = (s["lat"] // CELL).astype(int)
    by_cell = {k: g[["time", "lat", "lon"]].to_numpy() for k, g in s.groupby(["cx", "cy"])}
    out = {}
    for r in f.sort_values("hour").itertuples(index=False):
        near = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for t, la, lo in by_cell.get((r.cx + dx, r.cy + dy), ()):
                    if km(r.lat, r.lon, la, lo) <= MATCH_KM:
                        near.append((t, la, lo))
        if not near:
            continue
        lo_t, hi_t = r.hour - timedelta(days=CLEAN_BEFORE_D), r.hour
        if any(lo_t <= t < hi_t for t, _, _ in near):
            continue   # something already burned here before the strike
        after = [p for p in near if r.hour + timedelta(hours=AFTER_MIN_H) <= p[0] <= r.hour + timedelta(days=AFTER_MAX_D)]
        if not after:
            continue
        first, la, lo = min(after, key=lambda p: p[0])
        key = (r.cx, r.cy)
        if key not in out:   # earliest strike that explains the fire
            out[key] = (r.cx, r.cy, r.hour, first, (first - r.hour).total_seconds() / 3600, la, lo)
    return pd.DataFrame(list(out.values()),
                        columns=["cx", "cy", "strike", "first_spot", "delay_h", "lat", "lon"])


def as_fires(got):
    """Labels in fires.csv columns, so cells.py (step 4) can use them like a fire database."""
    return pd.DataFrame({"name": "hotspot", "state": "", "lat": got["lat"], "lon": got["lon"],
                         "found": got["first_spot"], "acres": 0.0})


def download(cfg, key, path):
    """FIRMS archive for the region box, 5-day chunks, both VIIRS satellites."""
    import io, requests
    w, s, e, n = cfg.BBOX
    box = f"{w},{s},{e},{n}"
    start = cfg.STORM_START.date() - timedelta(days=CLEAN_BEFORE_D)
    end = pd.Timestamp(cfg.FIRES_TO).date()
    parts = []
    for src in SOURCES:
        d = start
        while d <= end:
            days = min(5, (end - d).days + 1)
            url = API.format(key=key, src=src, box=box, days=days, date=d.isoformat())
            r = requests.get(url, timeout=180)
            r.raise_for_status()
            if r.text.startswith("latitude"):
                parts.append(pd.read_csv(io.StringIO(r.text)))
            else:
                print(src, d, "->", r.text[:120])
            d += timedelta(days=days)
    df = pd.concat(parts, ignore_index=True)
    df = df[df["confidence"].astype(str).str.lower() != "l"]   # drop low confidence
    df.to_csv(path, index=False)
    print("FIRMS hot spots:", len(df), "->", path)


def read_spots(path):
    df = pd.read_csv(path)
    if "type" in df:  # 0 = vegetation fire; 2 = static land source (gas flares, plants), 3 = offshore, 1 = volcano
        df = df[df["type"] == 0]
    hhmm = df["acq_time"].astype(int).astype(str).str.zfill(4)
    df["time"] = pd.to_datetime(df["acq_date"] + " " + hhmm, format="%Y-%m-%d %H%M", utc=True)
    return df.rename(columns={"latitude": "lat", "longitude": "lon"})[["time", "lat", "lon"]]


def selftest():
    T = pd.Timestamp("2024-07-15 18:00", tz="UTC")
    fl = pd.DataFrame({"time": [T, T, T, T], "lat": [40.0, 41.0, 42.0, 43.0], "lon": [-120.0] * 4})
    sp = pd.DataFrame({
        "time": [T + timedelta(days=3),                       # A: sleeping fire 3 days later -> yes
                 T + timedelta(days=2), T - timedelta(days=2),  # B: burned before -> no
                 T + timedelta(days=20),                        # C: too late -> no
                 T + timedelta(hours=5)],                       # D: 8 km away -> no
        "lat": [40.01, 41.0, 41.0, 42.0, 43.072],
        "lon": [-120.0] * 5})
    got = label(fl, sp)
    assert len(got) == 1, got
    assert abs(got.iloc[0]["delay_h"] - 72) < 1, got
    print("selftest OK: 1 of 4 strikes labelled (sleeping, 72 h)")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    from sleeping_fire import config as cfg
    if cfg.FIRES != "firms":
        print("region", cfg.REGION_NAME, "has a cause database; FIRMS labels are for checking only")
    path = os.path.join(cfg.DATA, "firms_archive.csv")
    if not os.path.exists(path):
        from sleeping_fire.sources import fires_inpe
        if os.path.exists(".firms_key"):
            download(cfg, open(".firms_key").read().strip(), path)
        elif fires_inpe.covers(cfg.BBOX):   # South America: open INPE hot spots, no key (СВІТ-14)
            fires_inpe.download(cfg, path)
        else:
            print("no .firms_key: ask Oleksa for a free FIRMS MAP_KEY (firms.modaps.eosdis.nasa.gov/api/map_key)")
            return
    fl = pd.read_csv(os.path.join(cfg.DATA, "flashes.csv"), usecols=["time", "lat", "lon"])
    fl["time"] = pd.to_datetime(fl["time"], utc=True)
    got = label(fl, read_spots(path))
    out = os.path.join(cfg.DATA, "fires_firms.csv")
    got.to_csv(out, index=False)
    if cfg.FIRES == "firms":   # no fire database here: the labels ARE the fires
        as_fires(got).to_csv(os.path.join(cfg.DATA, "fires.csv"), index=False)
    print(f"{len(got)} cells, sleeping (>24 h) {int((got['delay_h'] > 24).sum())} -> {out}")


if __name__ == "__main__":
    main()
