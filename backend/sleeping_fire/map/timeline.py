"""STORM PLAYER TIMELINE (English summary for the GENIUS final)
What: gives every lightning strike its minute inside the 24-hour demo window, and every
  zone the minute it appears (10th percentile of strike times inside the zone).
Input: frontend/data/zones_demo.json, data/oregon_2024/flashes.csv
Output: frontend/data/flashes_demo.json [lat, lon, minute], frontend/data/zones_t0.json {zone id: minute}
Run: python -m sleeping_fire timeline

СВ4: час удару для програвача грози. Пише frontend/data/flashes_demo.json як [lat, lon, хвилин від початку вікна]
і frontend/data/zones_t0.json {id_зони: хвилина появи} (10-й перцентиль часу ударів усередині зони). Запуск: python -m sleeping_fire timeline"""
import json
import os

import numpy as np
import pandas as pd
from matplotlib.path import Path
from sleeping_fire import paths

OUT = str(paths.SITE_DATA)


def demo_flashes(start, end):
    """Flashes of the 24 h demo window with their minute inside it (0..1439)."""
    fl = pd.read_csv(paths.DEMO_DATA / "flashes.csv", usecols=["time", "lat", "lon"], parse_dates=["time"])
    fl = fl[(fl.time > start) & (fl.time <= end)].copy()
    fl["m"] = ((fl.time - start).dt.total_seconds() // 60).astype(int).clip(0, 1439)
    return fl


def zone_start(zones, fl):
    """Minute each zone appears: the 10th percentile of strike times inside it."""
    pts = fl[["lon", "lat"]].values
    t0 = {}
    for z in zones:
        inside = Path(np.array(z["geometry"]["coordinates"][0])).contains_points(pts)
        t0[z["properties"]["id"]] = int(np.percentile(fl.m.values[inside], 10)) if inside.sum() else 0
    return t0


def main():
    demo = json.load(open(os.path.join(OUT, "zones_demo.json")))
    end = pd.Timestamp(demo["properties"]["window_end"])
    start = end - pd.Timedelta(hours=24)
    fl = demo_flashes(start, end)
    t0 = zone_start(demo["features"], fl)
    json.dump(t0, open(os.path.join(OUT, "zones_t0.json"), "w"))
    s = fl.sample(min(8000, len(fl)), random_state=1)
    json.dump(s[["lat", "lon", "m"]].round(3).values.tolist(), open(os.path.join(OUT, "flashes_demo.json"), "w"))
    print("window_start", start, "flashes", len(s), "zones", len(t0), "t0 range", min(t0.values()), max(t0.values()))


if __name__ == "__main__":
    main()
