"""STEP 0c - WHAT GROWS IN EVERY CELL (English summary for the GENIUS final)
What: reads the Copernicus Land Cover 100 m map (2019, open on Zenodo, no login) and counts,
  for every ~10 km cell of our grid (0.1 degree), which share of its land is
  forest       - classes 111-126, closed and open forests of every leaf type,
  grass        - classes 20 and 30, shrubs and herbaceous plants,
  jungle       - classes 112 and 122, evergreen broadleaf forest (tropical rainforest).
  Water (80, 200) and "unknown" (0) are not land and do not count.
Input:  cache/landcover/<the GeoTIFF>  (backend/jobs/download_forest.sh downloads it, 1.7 GB)
Output: data/common/forest_01.npz  (forest, grass, jungle shares 0..1 and land pixels,
        rows = cy from LAT0, columns = cx from LON0, same cx/cy as cells.csv)
Run:    python -m sleeping_fire forest   (reads the whole map once, about 30-60 min)

Що росте в кожній клітинці 0,1°: частка лісу, трави й тропічного дощового лісу (мапа Copernicus).
"""
import numpy as np

from sleeping_fire import paths
from sleeping_fire.config import CELL_DEG

TIF = paths.CACHE / "landcover" / "PROBAV_LC100_global_v3.0.1_2019-nrt_Discrete-Classification-map_EPSG-4326.tif"
OUT = paths.COMMON / "forest_01.npz"
KINDS = {
    "forest": lambda a: (a >= 111) & (a <= 126),
    "grass": lambda a: (a == 20) | (a == 30),
    "jungle": lambda a: (a == 112) | (a == 122),
}
NOT_LAND = (0, 80, 200)      # unknown, lakes, sea
ROWS_PER_READ = 202          # about two cells of map rows per read (keeps memory small)


def cell_index(coord_centres, n0, n):
    """Cell number (0..n-1) of every pixel centre along one axis, -1 outside the grid."""
    c = np.floor(coord_centres / CELL_DEG + 1e-9).astype(int) - n0
    return np.where((c >= 0) & (c < n), c, -1)


def sum_by(m, idx, axis):
    """Add the rows (axis 0) or columns (axis 1) of m that fall into the same cell."""
    keep = idx >= 0
    m, idx = np.compress(keep, m, axis=axis), idx[keep]
    if len(idx) == 0:
        return m, idx
    starts = np.r_[0, np.nonzero(np.diff(idx))[0] + 1]
    return np.add.reduceat(m, starts, axis=axis), idx[starts]


def block_counts(a, top, left, px, cx0, cy0, nx, ny):
    """Pixel counts of land and of every kind, per cell, for one block of map pixels.

    a: pixel classes; top/left: coordinates of the block's top-left corner; px: pixel size.
    Returns {"land": (ny, nx), "forest": ..., "grass": ..., "jungle": ...}.
    """
    cy = cell_index(top - (np.arange(a.shape[0]) + 0.5) * px, cy0, ny)
    cx = cell_index(left + (np.arange(a.shape[1]) + 0.5) * px, cx0, nx)
    land = ~np.isin(a, NOT_LAND)
    out = {}
    for name, m in [("land", land)] + [(k, f(a)) for k, f in KINDS.items()]:
        rows, ys = sum_by(m.astype(np.uint16), cy, axis=0)
        cells, xs = sum_by(rows.astype(np.uint32), cx, axis=1)
        grid = np.zeros((ny, nx), np.float64)
        if len(ys) and len(xs):
            np.add.at(grid, (ys[:, None], xs[None, :]), cells)
        out[name] = grid
    return out


def count_window(cx0, cx1, cy0, cy1, progress=False):
    """Read the part of the map over cells cx0..cx1, cy0..cy1 and count pixels per cell."""
    import rasterio
    import rasterio.windows
    nx, ny = cx1 - cx0 + 1, cy1 - cy0 + 1
    total = {k: np.zeros((ny, nx)) for k in ["land", *KINDS]}
    with rasterio.open(TIF) as src:
        px, left0, top0 = src.transform.a, src.transform.c, src.transform.f
        col0 = max(int(np.floor((cx0 * CELL_DEG - left0) / px)), 0)
        col1 = min(int(np.ceil(((cx1 + 1) * CELL_DEG - left0) / px)), src.width)
        row0 = max(int(np.floor((top0 - (cy1 + 1) * CELL_DEG) / px)), 0)
        row1 = min(int(np.ceil((top0 - cy0 * CELL_DEG) / px)), src.height)
        for r in range(row0, row1, ROWS_PER_READ):
            n = min(ROWS_PER_READ, row1 - r)
            a = src.read(1, window=rasterio.windows.Window(col0, r, col1 - col0, n))
            for k, v in block_counts(a, top0 - r * px, left0 + col0 * px, px, cx0, cy0, nx, ny).items():
                total[k] += v
            if progress and (r - row0) % (ROWS_PER_READ * 50) == 0:
                print(f"рядки {r - row0}/{row1 - row0}", flush=True)
    return total, px


def shares(total):
    """Pixel counts -> shares of the cell's land (0..1)."""
    land = np.maximum(total["land"], 1)
    return {k: (total[k] / land).astype(np.float32) for k in KINDS}


def region_table(cells):
    """forest_share, grass_share, jungle_share for every (cx, cy) a region's cells.csv has."""
    import pandas as pd
    cx0, cx1, cy0, cy1 = int(cells.cx.min()), int(cells.cx.max()), int(cells.cy.min()), int(cells.cy.max())
    total, _ = count_window(cx0, cx1, cy0, cy1)
    s = shares(total)
    ny, nx = total["land"].shape
    df = pd.DataFrame({"cx": np.tile(np.arange(nx) + cx0, ny), "cy": np.repeat(np.arange(ny) + cy0, nx),
                       **{k + "_share": s[k].ravel() for k in KINDS}})
    return df[total["land"].ravel() > 0].round(4)


class Grid:
    """The saved world grid: shares at any (lat, lon); NaN where the map has no land."""

    def __init__(self, path=OUT):
        z = np.load(path)
        self.cx0, self.cy0 = int(z["cx0"]), int(z["cy0"])
        self.land = z["land"]
        self.kinds = {k: z[k] for k in KINDS}

    def at(self, lat, lon, kind):
        lat, lon = np.asarray(lat, float), np.asarray(lon, float)
        cy = np.floor(lat / CELL_DEG + 1e-9).astype(int) - self.cy0
        cx = np.floor(lon / CELL_DEG + 1e-9).astype(int) - self.cx0
        ok = (cy >= 0) & (cy < self.land.shape[0]) & (cx >= 0) & (cx < self.land.shape[1])
        out = np.full(lat.shape, np.nan, np.float32)
        y, x = cy[ok], cx[ok]
        out[ok] = np.where(self.land[y, x] > 0, self.kinds[kind][y, x], np.nan)
        return out


def load_grid():
    """The world grid, or None if `python -m sleeping_fire forest` has not run yet."""
    return Grid() if OUT.exists() else None


def main():
    """Whole map (180W-180E, 60S-80N) -> data/common/forest_01.npz."""
    cx0, cx1 = int(round(-180 / CELL_DEG)), int(round(180 / CELL_DEG)) - 1
    cy0, cy1 = int(round(-60 / CELL_DEG)), int(round(80 / CELL_DEG)) - 1
    total, px = count_window(cx0, cx1, cy0, cy1, progress=True)
    np.savez_compressed(OUT, cx0=cx0, cy0=cy0, land=total["land"].astype(np.float32), **shares(total))
    lat = (np.arange(cy1 - cy0 + 1) + cy0 + 0.5) * CELL_DEG
    pixel_km2 = (111.2 * px) ** 2 * np.cos(np.radians(lat))[:, None]
    print("ліси Землі, млн км²:", round(float((total["forest"] * pixel_km2).sum()) / 1e6, 1))
    print("записано", OUT)


if __name__ == "__main__":
    main()
