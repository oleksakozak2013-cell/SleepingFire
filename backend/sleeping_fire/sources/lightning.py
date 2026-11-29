"""STEP 1 - LIGHTNING (English summary for the GENIUS final)
What: downloads lightning flashes seen by the GOES-18 satellite (GLM instrument, open NOAA data,
  no sign-up); keeps only flashes inside our box. Raw files are not stored (gigabytes);
  an interrupted run resumes from the same hour.
Input: NOAA GOES-18 GLM files (one every 20 s for the whole Americas)
Output: data/flashes.csv
Run: python -m sleeping_fire lightning

Крок 1. Блискавки з супутника GOES-18 (прилад GLM) — відкриті дані NOAA, без реєстрації.

Файл кожні 20 секунд на всю Америку. Качаємо, лишаємо лише спалахи в нашій рамці
й зберігаємо в data/flashes.csv. Сирі файли не зберігаємо (їх гігабайти).
Перерваний запуск продовжується з тієї ж години.
Запуск: python -m sleeping_fire lightning
"""
import io, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

import h5netcdf
import numpy as np
import pandas as pd
import requests

from sleeping_fire.config import BBOX, STORM_START, STORM_END, DATA, BUCKET
W, S, E, N = BBOX
# Схід США (09.11): рамка зачіпає південь Онтаріо/Квебеку й Нью-Брансвік. Пожежі там у базі Канади, не WFIGS,
# тож удари звідти стали б «без пожежі» й навчили б модель неправди. Груба межа (кордон по Великих озерах).
CANADA = None
if os.environ.get("SF_REGION", "").startswith("east_us"):   # also east_us_2022
    from matplotlib.path import Path
    CANADA = Path([(-102, 49.0), (-95.15, 49.0), (-95.15, 49.38), (-94.8, 48.7), (-93.2, 48.6), (-90.8, 48.2),
                   (-89.6, 48.0), (-88.4, 48.3), (-84.8, 46.9), (-84.1, 46.5), (-83.6, 46.1), (-82.4, 45.3),
                   (-82.4, 43.0), (-82.55, 42.55), (-82.95, 42.35), (-83.1, 41.95), (-81.3, 42.6), (-79.0, 42.85), (-79.0, 43.3),
                   (-76.4, 43.6), (-76.3, 44.2), (-75.3, 44.8), (-74.7, 45.0), (-71.5, 45.0), (-71.1, 45.3),
                   (-70.3, 45.9), (-70.0, 46.7), (-69.2, 47.45), (-68.3, 47.35), (-67.8, 47.05), (-67.8, 45.7),
                   (-67.4, 45.6), (-67.0, 44.8), (-66.0, 44.6), (-60, 44.6), (-60, 52), (-102, 52)])
session = requests.Session()
COLS = ["time", "lat", "lon", "energy_fj", "area_km2"]


def hour_keys(t, bucket=None):
    prefix = f"GLM-L2-LCFA/{t:%Y}/{t.timetuple().tm_yday:03d}/{t:%H}/"
    for k in range(5):   # список файлів інколи рветься — пробуємо ще
        try:
            r = session.get((bucket or BUCKET) + "/?list-type=2&prefix=" + prefix, timeout=60)
            r.raise_for_status()
            break
        except Exception:
            if k == 4:
                raise
            time.sleep(5 * (k + 1))
    return re.findall(r"<Key>([^<]+\.nc)</Key>", r.text)


def flashes(key, bucket=None, box=None):
    """box=(W, S, E, N) — своя рамка (прогноз «зараз»); без неї — рамка з config."""
    w, s, e, n = box or (W, S, E, N)
    err = None
    for _ in range(3):
        try:
            raw = session.get(f"{bucket or BUCKET}/{key}", timeout=60).content
            with h5netcdf.File(io.BytesIO(raw), "r") as f:
                lat = np.asarray(f.variables["flash_lat"][:], dtype=float)
                lon = np.asarray(f.variables["flash_lon"][:], dtype=float)
                m = (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
                if CANADA is not None and box is None and m.any():   # схід США: канадські удари геть (там база пожеж не наша)
                    m &= ~CANADA.contains_points(np.c_[lon, lat])
                if not m.any():
                    return None
                energy = np.asarray(f.variables["flash_energy"][:], dtype=float)
                area = np.asarray(f.variables["flash_area"][:], dtype=float)
            # час файлу з назви: _sYYYYJJJHHMMSSt
            start = re.search(r"_s(\d{13})", key).group(1)
            t0 = pd.to_datetime(start, format="%Y%j%H%M%S", utc=True)
            return pd.DataFrame({"time": t0, "lat": lat[m], "lon": lon[m],
                                 "energy_fj": energy[m] * 1e15, "area_km2": area[m] / 1e6})
        except Exception as ex:  # мережа інколи рветься — пробуємо ще
            err = ex   # не «as e»: Python після except стирає e — і межу рамки «e» (схід) теж (баг до 09.11)
    print("  пропущено", key, err, file=sys.stderr)
    return None


def main():
    os.makedirs(DATA, exist_ok=True)
    out = os.path.join(DATA, "flashes.csv")
    done = set()
    if os.path.exists(out):
        done = set(pd.read_csv(out, usecols=["hour"])["hour"].unique())
    t = STORM_START
    with ThreadPoolExecutor(32) as pool:
        while t < STORM_END:
            tag = f"{t:%Y-%m-%d %H}"
            if tag not in done:
                parts = [p for p in pool.map(flashes, hour_keys(t)) if p is not None]
                df = pd.concat(parts) if parts else pd.DataFrame(columns=COLS)
                df["hour"] = tag
                df.to_csv(out, mode="a", header=not os.path.exists(out), index=False)
                print(tag, "спалахів у рамці:", len(df), flush=True)
            t += timedelta(hours=1)
    print("готово:", out)


if __name__ == "__main__":
    main()
