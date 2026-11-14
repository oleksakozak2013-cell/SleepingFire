"""STEP 3b - LONGER WEATHER HISTORY (English summary for the GENIUS final)
What it does: for every lightning point, downloads daily weather around the storm
  and makes two extra features for the model:
  - dry_days: how many days passed since the last real rain (>= 1 mm) before the
    lightning day, up to 21. Grass and pine needles dry out over weeks, not hours,
    so many dry days = fuel that catches fire easily.
  - wind_after: the strongest wind in the 2 days after the lightning. A "sleeping"
    fire smoulders in a tree or roots; strong wind can wake it up into a real fire.
  Uses a coarse 0.5 degree grid (these change smoothly) to stay inside the free
  Open-Meteo daily limit.
Input:  lightning cells from get_lightning.py (via config DATA, STORM_START/END)
Output: <DATA>/weather_extra.csv; add_extra() joins the two features into cells.
Run: python get_weather_extra.py

Крок 3б (дослід). Довша історія погоди: дні без дощу до грози і вітер після неї.

Сухість палива (трава, хвоя) залежить від тижнів без дощу, а не від однієї доби; вітер
після грози роздуває тліюче. Щоб не з'їсти денний ліміт Open-Meteo, беремо грубу сітку
0,5° (такі речі змінюються плавно) і денні значення: опади за добу і найсильніший вітер.
Запуск: python get_weather_extra.py  →  <DATA>/weather_extra.csv (після get_lightning.py)
"""
import os, time
import numpy as np
import pandas as pd
import requests
import sys
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

from config import DATA, STORM_START, STORM_END

URL = "https://archive-api.open-meteo.com/v1/archive"
STEP = 0.5
DRY_LOOKBACK = 21   # скільки діб до грози дивимось
START = (STORM_START - pd.Timedelta(days=DRY_LOOKBACK)).strftime("%Y-%m-%d")
END = (STORM_END + pd.Timedelta(days=3)).strftime("%Y-%m-%d")


def coarse(x):
    return np.round(np.round(np.asarray(x) / STEP) * STEP, 2)


EXTRA = ["dry_days", "wind_after"]


def feats_at(g, day):
    """Дві ознаки для клітинки з денної погоди g (time, precipitation_sum, wind_speed_10m_max):
    скільки діб до дня грози не було дощу ≥ 1 мм (не більше 21) і найсильніший вітер у день грози й 2 доби після."""
    before = g[g.time < day]
    wet = before.time[before.precipitation_sum >= 1.0]
    dry = float((day - wet.max()).days) if len(wet) else float(len(before))
    aft = g[(g.time >= day) & (g.time <= day + pd.Timedelta(days=2))]
    return min(dry, DRY_LOOKBACK), aft.wind_speed_10m_max.max()


DAY_NS = 86_400 * 10**9


def feats_many(g, days):
    """Same two features as feats_at, but for many storm days of ONE weather point at once
    (numpy table days x weather-days instead of a pandas filter per day).

    In plain words: for each storm day we look back and find the last day with
    at least 1 mm of rain; dry_days = storm day minus that day (if it never rained
    in the window, all days before count as dry). Then we look 0-2 days ahead and
    take the strongest daily wind = wind_after."""
    t = g.time.values.astype("datetime64[ns]").astype(np.int64)
    rain = g.precipitation_sum.values >= 1.0          # NaN rain counts as dry, like feats_at
    wind = g.wind_speed_10m_max.values.astype(float)
    d = np.asarray(days).astype("datetime64[ns]").astype(np.int64)[:, None]
    before = t[None, :] < d
    wet_t = np.where(before & rain[None, :], t[None, :], np.iinfo(np.int64).min)
    last_wet = wet_t.max(axis=1)
    any_wet = last_wet != np.iinfo(np.int64).min
    dry = np.where(any_wet, (d[:, 0] - last_wet) // DAY_NS, before.sum(axis=1)).astype(float)
    aft = (t[None, :] >= d) & (t[None, :] <= d + 2 * DAY_NS) & ~np.isnan(wind)[None, :]
    w = np.where(aft, wind[None, :], -np.inf).max(axis=1)
    w[~aft.any(axis=1)] = np.nan                      # empty window -> NaN, like pandas .max()
    return np.column_stack([np.minimum(dry, DRY_LOOKBACK), w])


def add_extra(cells, data):
    """Add dry_days and wind_after to the cells table (cells.csv) from <data>/weather_extra.csv.

    Many cells share one coarse 0.5° point and one storm day, so the features are computed
    once per unique (glat, glon, day) and merged back - same numbers as a per-cell loop,
    but seconds instead of minutes on ~300k cells."""
    ex = pd.read_csv(os.path.join(data, "weather_extra.csv"))
    ex["time"] = pd.to_datetime(ex.time, utc=True)
    by_point = {k: g for k, g in ex.groupby(["glat", "glon"], sort=False)}
    keys = pd.DataFrame({"glat": coarse(cells.lat), "glon": coarse(cells.lon),
                         "kday": pd.DatetimeIndex(pd.to_datetime(cells.day, utc=True))})  # keeps UTC
    uniq = keys.drop_duplicates().reset_index(drop=True)
    vals = np.full((len(uniq), len(EXTRA)), np.nan)
    kdays = uniq.kday.values
    for (la, lo), idx in uniq.groupby(["glat", "glon"], sort=False).indices.items():
        if (la, lo) in by_point:
            vals[idx] = feats_many(by_point[(la, lo)], kdays[idx])
    uniq[EXTRA] = vals
    merged = keys.merge(uniq, on=["glat", "glon", "kday"], how="left")
    cells = cells.copy()
    cells[EXTRA] = merged[EXTRA].values
    return cells


def add_extra_slow(cells, data):
    """Old per-cell version, kept only to check that add_extra gives identical numbers."""
    ex = pd.read_csv(os.path.join(data, "weather_extra.csv"))
    ex["time"] = pd.to_datetime(ex.time, utc=True)
    ex = ex.set_index(["glat", "glon"]).sort_index()
    rows = []
    for la, lo, d in zip(coarse(cells.lat), coarse(cells.lon), pd.to_datetime(cells.day, utc=True)):
        try:
            rows.append(feats_at(ex.loc[(la, lo)], d))
        except KeyError:
            rows.append((np.nan, np.nan))
    cells = cells.copy()
    cells[EXTRA] = rows
    return cells


def main():
    fl = pd.read_csv(os.path.join(DATA, "flashes.csv"), usecols=["lat", "lon"])
    pts = sorted(set(zip(coarse(fl.lat), coarse(fl.lon))))
    out = os.path.join(DATA, "weather_extra.csv")
    done = set()
    if os.path.exists(out):
        d = pd.read_csv(out, usecols=["glat", "glon"]).drop_duplicates()
        done = set(zip(d.glat, d.glon))
    todo = [p for p in pts if p not in done]
    print("точок:", len(pts), "лишилось:", len(todo), flush=True)
    for i in range(0, len(todo), 40):
        batch = todo[i:i + 40]
        r = None
        for attempt in range(8):
            try:
                r = requests.get(URL, timeout=120, params=dict(
                    latitude=",".join(str(p[0]) for p in batch), longitude=",".join(str(p[1]) for p in batch),
                    start_date=START, end_date=END, daily="precipitation_sum,wind_speed_10m_max", timezone="UTC"))
            except requests.RequestException as e:   # тайм-аут чи обрив — не падати, повторити
                print("  мережа:", type(e).__name__, flush=True)
                r = None
            if r is not None and r.status_code == 200:
                break
            print("  чекаю, код", r.status_code if r is not None else "-", flush=True)
            time.sleep(60 * (attempt + 1))
        if r is None:
            raise SystemExit("мережа не відповідає — докачаю наступного разу (зроблене збережено)")
        r.raise_for_status()
        js = r.json()
        js = js if isinstance(js, list) else [js]
        frames = []
        for (la, lo), j in zip(batch, js):
            h = pd.DataFrame(j["daily"])
            h["glat"], h["glon"] = la, lo
            frames.append(h)
        pd.concat(frames).to_csv(out, mode="a", header=not os.path.exists(out), index=False)
        print(f"  {min(i + 40, len(todo))}/{len(todo)}", flush=True)
    print("готово:", out)


if __name__ == "__main__":
    main()
