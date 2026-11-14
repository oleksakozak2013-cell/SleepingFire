"""STEP 3 - WEATHER AND SOIL DRYNESS (English summary for the GENIUS final)
What: hourly temperature, air humidity, rain, top-7 cm soil moisture and vapour pressure
  deficit (how hard the air "pulls" water) from Open-Meteo (ERA5 archive, no key),
  0.25 deg grid, only at points where lightning struck.
Input: <DATA>/flashes.csv (after get_lightning.py)
Output: <DATA>/weather.csv
Run: python get_weather.py

Крок 3. Погода й сухість ґрунту — Open-Meteo (архів ERA5), без ключа.

Сітка 0.25° (така в самого ERA5), лише точки, де були блискавки (версія 2: увесь захід США
по сітці — 10 тис. точок, забагато для безплатного API), щогодини: температура, вологість
повітря, опади, вологість верхніх 7 см ґрунту, дефіцит пари (наскільки повітря «тягне» воду).
Запуск: python get_weather.py  →  <DATA>/weather.csv (після get_lightning.py)
"""
import os, time
import numpy as np
import pandas as pd
import requests
import sys
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

from config import BBOX, FIRES_FROM, FIRES_TO, DATA

URL = "https://archive-api.open-meteo.com/v1/archive"
VARS = "temperature_2m,relative_humidity_2m,precipitation,soil_moisture_0_to_7cm,vapour_pressure_deficit"
STEP = 0.25
W, S, E, N = BBOX
# лише те, що потрібно моделі: доба до першої грози … 3 доби після останньої (менше — швидше й у межах ліміту API)
from config import STORM_START, STORM_END
START = (STORM_START - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
END = (STORM_END + pd.Timedelta(days=3)).strftime("%Y-%m-%d")


def main():
    fl = pd.read_csv(os.path.join(DATA, "flashes.csv"), usecols=["lat", "lon"])
    glat = np.round(S + np.round((fl.lat - S) / STEP) * STEP, 2)
    glon = np.round(W + np.round((fl.lon - W) / STEP) * STEP, 2)
    pts = sorted(set(zip(glat, glon)))
    out = os.path.join(DATA, "weather.csv")
    done = set()
    if os.path.exists(out):
        d = pd.read_csv(out, usecols=["glat", "glon"]).drop_duplicates()
        done = set(zip(d.glat, d.glon))
    todo = [p for p in pts if p not in done]
    print("точок погоди:", len(pts), "лишилось:", len(todo))
    for i in range(0, len(todo), 40):
        batch = todo[i:i + 40]
        r = None
        for attempt in range(5):
            try:
                r = requests.get(URL, timeout=120, params=dict(
                    latitude=",".join(str(p[0]) for p in batch), longitude=",".join(str(p[1]) for p in batch),
                    start_date=START, end_date=END, hourly=VARS, timezone="UTC"))
            except requests.RequestException as e:   # тайм-аут чи обрив (12.11 саме так упав схід США)
                print("  мережа:", type(e).__name__, flush=True)
                r = None
            if r is not None and r.status_code == 200:
                break
            time.sleep(30 * (attempt + 1))   # ліміт безплатного API — чекаємо
        if r is None:
            raise SystemExit("мережа не відповідає — докачаю наступного разу (зроблене збережено)")
        r.raise_for_status()
        js = r.json()
        js = js if isinstance(js, list) else [js]
        frames = []
        for (la, lo), j in zip(batch, js):
            h = pd.DataFrame(j["hourly"])
            h["glat"], h["glon"] = la, lo
            h["grid_elev"] = j.get("elevation")
            frames.append(h)
        pd.concat(frames).to_csv(out, mode="a", header=not os.path.exists(out), index=False)
        print(f"  {min(i + 40, len(todo))}/{len(todo)}", flush=True)
    print("готово:", out)


if __name__ == "__main__":
    main()
