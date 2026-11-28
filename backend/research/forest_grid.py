"""World forest map, made coarse: share of forest in every 0.5 degree cell.

Source: Copernicus Global Land Service, Land Cover 100 m, 2019 (PROBA-V, v3.0.1),
discrete classification map, open on Zenodo (record 3939050, no login, 1.7 GB GeoTIFF).
Forest = classes 111-126 (closed and open forests of every leaf type; open = 15-70 % trees).
Extent of the map: 180W-180E, 80N-60S; one pixel is 1/1008 degree, so 0.5 degree = 504 pixels.
Input:  cache/landcover/<the GeoTIFF>  (backend/jobs/download_forest.sh downloads it)
Output: data/common/forest_05.npz  (forest[lat, lon] share 0..1, lat from 90S up, lon from 180W)
Run:    python backend/research/forest_grid.py   (about 30-60 min, reads the whole map once)

Мапа лісів світу, огрублена до клітин 0,5°: частка лісу (класи 111-126 Copernicus LC100).
"""
import sys

import numpy as np

from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

STEP = 0.5
TIF_NAME = "PROBAV_LC100_global_v3.0.1_2019-nrt_Discrete-Classification-map_EPSG-4326.tif"
TIF = paths.CACHE / "landcover" / TIF_NAME
OUT = paths.COMMON / "forest_05.npz"
FOREST_MIN, FOREST_MAX = 111, 126
CLOSED_MAX = 116          # 111-116 closed forest (> 70 % trees), 121-126 open forest (15-70 %)


def forest_band(src, row0, rows, k):
    """Shares of closed and open forest pixels in each 0.5 degree cell of one band of `rows` rows."""
    import rasterio.windows
    a = src.read(1, window=rasterio.windows.Window(0, row0, src.width, rows))
    n_lon = src.width // k
    a = a[:, : n_lon * k].reshape(rows, n_lon, k)
    closed = ((a >= FOREST_MIN) & (a <= CLOSED_MAX)).mean(axis=(0, 2))
    open_ = ((a > CLOSED_MAX) & (a <= FOREST_MAX)).mean(axis=(0, 2))
    return closed.astype(np.float32), open_.astype(np.float32)


def coarse_forest():
    """Whole-world grids 360 x 720 (lat from 90S): closed and open forest share 0..1."""
    import rasterio
    closed = np.zeros((int(180 / STEP), int(360 / STEP)), np.float32)
    open_ = np.zeros_like(closed)
    with rasterio.open(TIF) as src:
        px = src.transform.a
        k = int(round(STEP / px))
        top, left = src.transform.f, src.transform.c
        lon0 = int(round((left + 180) / STEP))
        for b in range(src.height // k):
            lat_top = top - b * STEP
            i = int(round((lat_top - STEP + 90) / STEP))   # row of the cell's south edge
            c, o = forest_band(src, b * k, k, k)
            closed[i, lon0: lon0 + len(c)] = c
            open_[i, lon0: lon0 + len(o)] = o
            if b % 20 == 0:
                print(f"band {b + 1}/{src.height // k} (lat {lat_top:.1f})", flush=True)
    return closed, open_


def world_forest_mkm2(grid):
    """Forest area of the whole Earth, million km2 (cell area on the sphere)."""
    lats = np.arange(-90 + STEP / 2, 90, STEP)
    cell = (6371.0 * np.radians(STEP)) ** 2 * np.cos(np.radians(lats))
    return float((grid * cell[:, None]).sum() / 1e6)


def main():
    closed, open_ = coarse_forest()
    paths.COMMON.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, forest=closed + open_, closed=closed, open=open_,
                        step=STEP, source=TIF_NAME)
    print(f"forests of the Earth: {world_forest_mkm2(closed + open_):.1f} million km2 "
          f"(closed {world_forest_mkm2(closed):.1f}, open {world_forest_mkm2(open_):.1f}; "
          f"FAO 2020: 40.6)")
    print("written", OUT)


if __name__ == "__main__":
    main()
