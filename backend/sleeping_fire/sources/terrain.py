"""STEP 3c - TERRAIN (English summary for the GENIUS final)
What: mean height and relief (steepness) of every ~10 km struck cell, from 25 points (5x5)
  on open AWS Terrain Tiles (Terrarium, no key). Lets the model tell "forested mountains"
  from "dry grassy plains" (version 1 wrongly learned "wet soil -> more fires").
Input: struck cells from <DATA>/flashes.csv
Output: <DATA>/terrain.csv
Run: python -m sleeping_fire terrain

Крок 3б. Рельєф: висота кожної клітинки ~10 км, де били блискавки.

Навіщо: у першій версії модель казала «вологий ґрунт → більше пожеж». Найімовірніше, це
гори: там і ґрунт вологіший, і ліс густіший. Висота дає моделі розрізнити «гори з лісом»
і «суху рівнину з травою».

Джерело — відкриті тайли висот AWS Terrain Tiles (формат Terrarium, без ключа й без ліміту):
картинка 256×256, де колір пікселя кодує висоту. Масштаб 8 — піксель ~450 м на наших широтах.
(Перша спроба через API Open-Meteo вперлась у денний ліміт: 28 тис. клітинок — забагато.)
Для кожної клітинки — 25 точок сіткою 5×5 → середня висота й перепад (крутість рельєфу).
Запуск: python -m sleeping_fire terrain  →  <DATA>/terrain.csv
"""
import io, math, os
from concurrent.futures import ThreadPoolExecutor
import sys
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
import pandas as pd
import requests
from PIL import Image

from sleeping_fire.config import CELL_DEG, DATA

Z = 8
TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
CACHE = os.path.join(paths.CACHE, "terrain")
_tiles = {}


def tile(x, y):
    if (x, y) not in _tiles:
        os.makedirs(CACHE, exist_ok=True)
        f = os.path.join(CACHE, f"{Z}_{x}_{y}.png")
        if not os.path.exists(f):
            r = requests.get(TILE_URL.format(z=Z, x=x, y=y), timeout=60)
            r.raise_for_status()
            open(f, "wb").write(r.content)
        a = np.asarray(Image.open(f).convert("RGB"), dtype=float)
        _tiles[(x, y)] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768   # формула Terrarium
    return _tiles[(x, y)]


def pixel(lat, lon):
    """Тайл і піксель для точки (проєкція Web Mercator)."""
    n = 2 ** Z
    fx = (lon + 180) / 360 * n
    fy = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return int(fx), int(fy), min(255, int((fx % 1) * 256)), min(255, int((fy % 1) * 256))


def elevation(lat, lon):
    x, y, px, py = pixel(lat, lon)
    return float(tile(x, y)[py, px])


OFFS = [(a, b) for a in (.1, .3, .5, .7, .9) for b in (.1, .3, .5, .7, .9)]


def cells_terrain(cells, k=CELL_DEG):
    """[(cx, cy)] → DataFrame cx, cy, elev_m, relief_m."""
    need = {pixel((cy + oy) * k, (cx + ox) * k)[:2] for cx, cy in cells for ox, oy in OFFS}
    with ThreadPoolExecutor(16) as pool:          # спершу скачати всі потрібні тайли паралельно
        list(pool.map(lambda t: tile(*t), sorted(need)))
    rows = []
    for cx, cy in cells:
        # тайли містять і глибину океану — над морем «висота» 0 (Долина Смерті −86 м лишається)
        e = np.maximum(np.array([elevation((cy + oy) * k, (cx + ox) * k) for ox, oy in OFFS]), -100)
        rows.append((cx, cy, round(e.mean()), round(e.max() - e.min())))
    return pd.DataFrame(rows, columns=["cx", "cy", "elev_m", "relief_m"])


def main():
    fl = pd.read_csv(os.path.join(DATA, "flashes.csv"), usecols=["lat", "lon"])
    cells = sorted(set(zip(np.floor(fl.lon / CELL_DEG).astype(int), np.floor(fl.lat / CELL_DEG).astype(int))))
    print("клітинок:", len(cells))
    df = cells_terrain(cells)
    df.to_csv(os.path.join(DATA, "terrain.csv"), index=False)
    print("готово:", len(df), "· висота від", df.elev_m.min(), "до", df.elev_m.max(), "м")


if __name__ == "__main__":
    main()
