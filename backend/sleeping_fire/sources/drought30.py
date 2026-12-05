"""drought30.py - RAIN AND SOIL IN THE 30 DAYS BEFORE THE STORM (СВІТ-83 -> СВІТ-91)

Why: our regional weather starts one day before the storms, so the model never sees a
  month-long drought. СВІТ-83 showed rain30_mm lifts the sleeping-fire AUC beyond noise
  in 6 of 11 regions and makes none worse.
Data: data/<region>/drought30.csv (date, rain_mm, soil, glat, glon) on a 0.5 degree grid,
  downloaded by `python backend/research/drought_before.py --fetch`.
Features for every cell (only days BEFORE its storm day count):
  rain30_mm - total rain in the 30 days before the storm day (mm)
  soil30    - mean soil moisture 7-28 cm deep in the same 30 days (m3/m3)
Missing file or point -> NaN (the caller decides what to drop).
Input:  cells (lat, lon, day) and data/<region>/drought30.csv
Output: rain30_mm and soil30 per cell (add_drought), share of covered cells (coverage)
Run:    a library, not run by itself: `from sleeping_fire.sources.drought30 import add_drought`
        (tested by: python backend/research/drought_before.py --selftest)
"""
import numpy as np
import pandas as pd

NEW = ["rain30_mm", "soil30"]
LOOKBACK = 30
STEP = 0.5
FILE = "drought30.csv"


def coarse(x):
    """Snap a latitude / longitude to the 0.5 degree grid of drought30.csv."""
    return np.round(np.round(np.asarray(x, float) / STEP) * STEP, 2)


def storm_days(cells):
    return pd.to_datetime(cells.day, utc=True).dt.tz_localize(None).dt.normalize()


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


def add_drought(cells, data_dir):
    """Copy of cells with rain30_mm and soil30 added (NaN everywhere if the region has no file)."""
    out = cells.reset_index(drop=True).copy()
    f = data_dir / FILE
    if not f.exists():
        out["rain30_mm"], out["soil30"] = np.nan, np.nan
        return out
    out["rain30_mm"], out["soil30"] = drought_feats(out, pd.read_csv(f))
    return out


def coverage(cells, data_dir):
    """Share of cells (0..1) that got a rain30_mm value - train.py uses only regions near 1."""
    return float(add_drought(cells, data_dir).rain30_mm.notna().mean()) if len(cells) else 0.0
