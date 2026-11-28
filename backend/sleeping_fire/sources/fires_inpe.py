"""OPEN SOUTH AMERICA HOT SPOTS (English summary for the GENIUS final)
What: Brazil's space agency INPE (Programa Queimadas) publishes every satellite hot spot of
  South America as open monthly CSV files - no account, no key. We keep only the VIIRS
  satellites (Suomi NPP, NOAA-20, NOAA-21; 375 m, the same sensors as NASA FIRMS) inside the
  region box and dates, and save them in FIRMS columns, so fires_satellite.py labels them
  exactly like FIRMS hot spots. This unlocks Cerrado and Patagonia without the FIRMS key.
Input: dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/mensal/America_Sul/focos_mensal_YYYYMM.csv
Output: <DATA>/firms_archive.csv (latitude, longitude, acq_date, acq_time, satellite)
Run: SF_REGION=cerrado python -m sleeping_fire fires-inpe

Відкриті гарячі точки INPE (Бразилія) для всієї Південної Америки, без ключа (СВІТ-14).
"""
import os
import shutil
import tempfile
from datetime import timedelta

import pandas as pd
import requests

URL = ("https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/mensal/"
       "America_Sul/focos_mensal_{ym}.csv")
VIIRS = {"NPP-375", "NOAA-20", "NOAA-21"}   # 375 m VIIRS, as in FIRMS; NPP-375D = day-only duplicate
CLEAN_BEFORE_D = 7                          # same as fires_satellite.py: 7 days before the storm
SOUTH_AMERICA = (-82.0, -56.0, -34.0, 13.0)


def covers(bbox):
    """INPE files hold South America only."""
    w, s, e, n = bbox
    W, S, E, N = SOUTH_AMERICA
    return w >= W and e <= E and s >= S and n <= N


def months(start, end):
    """'YYYYMM' for every month from start to end (dates)."""
    out, d = [], start.replace(day=1)
    while d <= end:
        out.append(f"{d.year}{d.month:02d}")
        d = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return out


def fetch(ym, tmp):
    """Download one monthly file to tmp (streamed: files are 0.1-0.7 GB)."""
    path = os.path.join(tmp, ym + ".csv")
    with requests.get(URL.format(ym=ym), stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            shutil.copyfileobj(r.raw, f, 1 << 20)
    return path


def keep(path, bbox, t0, t1):
    """VIIRS hot spots in the box and the time window, in FIRMS columns."""
    w, s, e, n = bbox
    parts = []
    for c in pd.read_csv(path, usecols=["lat", "lon", "data_hora_gmt", "satelite"], chunksize=500_000):
        c = c[c.satelite.isin(VIIRS) & c.lon.between(w, e) & c.lat.between(s, n)]
        t = pd.to_datetime(c.data_hora_gmt, utc=True)
        c = c[(t >= t0) & (t < t1)]
        t = t[c.index]
        parts.append(pd.DataFrame({"latitude": c.lat, "longitude": c.lon,
                                   "acq_date": t.dt.strftime("%Y-%m-%d"),
                                   "acq_time": t.dt.strftime("%H%M"), "satellite": c.satelite}))
    return pd.concat(parts, ignore_index=True)


def download(cfg, out):
    """All months of the region window -> one FIRMS-like csv."""
    t0 = pd.Timestamp(cfg.STORM_START) - pd.Timedelta(days=CLEAN_BEFORE_D)
    t1 = pd.Timestamp(cfg.FIRES_TO, tz="UTC") + pd.Timedelta(days=1)
    tmp = tempfile.mkdtemp(prefix="inpe_")
    try:
        parts = []
        for ym in months(t0.date(), t1.date()):
            print("INPE", ym, "...", flush=True)
            parts.append(keep(fetch(ym, tmp), cfg.BBOX, t0, t1))
            print("  kept", len(parts[-1]), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    df = pd.concat(parts, ignore_index=True)
    df.to_csv(out, index=False)
    print("INPE VIIRS hot spots:", len(df), "->", out)
    return df


def main():
    from sleeping_fire import config as cfg
    if not covers(cfg.BBOX):
        print("region", cfg.REGION_NAME, "is outside South America: INPE has no hot spots there")
        return
    download(cfg, os.path.join(cfg.DATA, "firms_archive.csv"))


if __name__ == "__main__":
    main()
