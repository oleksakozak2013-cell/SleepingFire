"""Крок 1. Блискавки з супутника GOES-18 (прилад GLM) — відкриті дані NOAA, без реєстрації.

Файл кожні 20 секунд на всю Америку. Качаємо, лишаємо лише спалахи в нашій рамці
й зберігаємо в data/flashes.csv. Сирі файли не зберігаємо (їх гігабайти).
Перерваний запуск продовжується з тієї ж години.
Запуск: python get_lightning.py
"""
import io, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import h5netcdf
import numpy as np
import pandas as pd
import requests

from config import BBOX, STORM_START, STORM_END, DATA

BUCKET = "https://noaa-goes18.s3.amazonaws.com"
W, S, E, N = BBOX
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
                if not m.any():
                    return None
                energy = np.asarray(f.variables["flash_energy"][:], dtype=float)
                area = np.asarray(f.variables["flash_area"][:], dtype=float)
            # час файлу з назви: _sYYYYJJJHHMMSSt
            start = re.search(r"_s(\d{13})", key).group(1)
            t0 = pd.to_datetime(start, format="%Y%j%H%M%S", utc=True)
            return pd.DataFrame({"time": t0, "lat": lat[m], "lon": lon[m],
                                 "energy_fj": energy[m] * 1e15, "area_km2": area[m] / 1e6})
        except Exception as e:  # мережа інколи рветься — пробуємо ще
            err = e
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
