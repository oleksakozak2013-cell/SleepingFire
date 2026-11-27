"""LIVE FIRES NOW - ALL CAUSES (English summary for the GENIUS final)
What: NASA FIRMS hot spots from VIIRS satellites (Suomi NPP, NOAA-20), open 24 h CSVs,
  no key; 375 m points grouped into 0.1 deg cells; low-confidence points are dropped.
  FRP (fire radiative power, MW) - the bigger, the stronger it burns.
Input: NASA FIRMS open CSV (last 24 h)
Output: site/data/active_live.json: [lat, lon, points, FRP MW, time UTC]
Run: python -m sleeping_fire fires-live

Пожежі зараз — з усіх причин (Олекса 08.11: «хай бере дані про пожежі не від блискавок»).
NASA FIRMS, супутники VIIRS (Suomi NPP і NOAA-20), відкриті CSV за останні 24 год, без ключа.
Гарячі точки 375 м зводимо в клітинки 0,1° → site/data/active_live.json: [широта, довгота, точок, FRP МВт, час UTC].
FRP (потужність вогню) — чим більша, тим сильніше горить. Низьку впевненість відкидаємо.

Запуск: python -m sleeping_fire fires-live
"""
import csv, io, json, os
from collections import defaultdict

import requests
from sleeping_fire import paths

SRC = {
    "snpp": "https://firms.modaps.eosdis.nasa.gov/data/active_fire/suomi-npp-viirs-c2/csv/SUOMI_VIIRS_C2_Global_24h.csv",
    "noaa20": "https://firms.modaps.eosdis.nasa.gov/data/active_fire/noaa-20-viirs-c2/csv/J1_VIIRS_C2_Global_24h.csv",
}
BOX = (-170.0, -60.0, -30.0, 75.0)   # Америка: захід, південь, схід, північ
CELL = 0.1
OUT = os.path.join(paths.SITE_DATA, "active_live.json")


def main():
    cells = defaultdict(lambda: [0, 0.0, "", 0.0, 0.0])   # точок, FRP, останній час, сума широт, сума довгот
    for name, url in SRC.items():
        try:
            r = requests.get(url, timeout=120)
            r.raise_for_status()
        except Exception as e:
            print(name, "failed:", e)
            continue
        n = 0
        for row in csv.DictReader(io.StringIO(r.text)):
            lat, lon = float(row["latitude"]), float(row["longitude"])
            if not (BOX[0] <= lon <= BOX[2] and BOX[1] <= lat <= BOX[3]):
                continue
            if row.get("confidence", "n").lower() in ("l", "low"):
                continue
            k = (int(lat // CELL), int(lon // CELL))
            c = cells[k]
            t = f'{row["acq_date"]}T{row["acq_time"].zfill(4)[:2]}:{row["acq_time"].zfill(4)[2:]}'
            c[0] += 1; c[1] += float(row.get("frp") or 0); c[2] = max(c[2], t); c[3] += lat; c[4] += lon
            n += 1
        print(name, "points in Americas:", n)
    out = [[round(c[3] / c[0], 3), round(c[4] / c[0], 3), c[0], round(c[1], 1), c[2]] for c in cells.values()]
    out.sort(key=lambda x: -x[3])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
    print("cells:", len(out), "->", OUT, "| max FRP:", out[0][3] if out else "-")


if __name__ == "__main__":
    main()
