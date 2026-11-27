"""Poster picture: how zones.py turns cells into map zones (made-up world, no real data).

Uses the same made-up world as test_zone_build.py:
  - land (Nevada): low risk (ratio 0.5) with a small high-risk spot (ratio 10);
  - sea (Pacific): a high-risk block (ratio 10) - the sea does not burn.
Three panels:
  1. cells       - risk ratio of each 0.1 deg cell (chance / region base);
  2. blurred     - the normalised blur zones.py makes (same STEP and SIGMA);
  3. zones       - the x2 / x4 / x8 zones zones.build() really returns.
Input:  no region data (the made-up world from test_zone_build.py)
Output: results/zones_demo.png
Run: python backend/figures/zones_demo.py
"""
import os
import numpy as np
import matplotlib
from sleeping_fire import paths
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon
from scipy.ndimage import gaussian_filter
from sleeping_fire.map import zones
from tests.test_zone_build import world

COLORS = {2: "#f4c542", 4: "#f08a24", 8: "#c62828"}   # same order as the map legend: x2 yellow, x4 orange, x8 red


def blurred(cells):
    """The normalised blur from zones.build(), before the land mask (to show the sea too)."""
    W, S = cells.lon.min() - .5, cells.lat.min() - .5
    E, N = cells.lon.max() + .5, cells.lat.max() + .5
    xs, ys = np.arange(W, E, zones.STEP), np.arange(S, N, zones.STEP)
    val, has = np.zeros((len(ys), len(xs))), np.zeros((len(ys), len(xs)))
    for r in cells.itertuples():
        i0, j0 = int((r.lat - .05 - S) / zones.STEP + .5), int((r.lon - .05 - W) / zones.STEP + .5)
        val[i0:i0 + 2, j0:j0 + 2] = r.ratio
        has[i0:i0 + 2, j0:j0 + 2] = 1
    sm = gaussian_filter(has, zones.SIGMA)
    field = gaussian_filter(val, zones.SIGMA) / np.maximum(sm, 1e-9)
    field[sm < .2] = np.nan
    return xs, ys, field


def frame(ax, title):
    ax.set_title(title, fontsize=11)
    ax.set_xlim(-128, -114.5)
    ax.set_ylim(38.5, 41.5)
    ax.set_aspect(1 / np.cos(np.radians(40)))
    ax.set_xlabel("longitude")
    ax.text(-127.25, 41.1, "sea", ha="center", fontsize=9, color="#1565c0")
    ax.text(-116, 41.1, "land", ha="center", fontsize=9, color="#2e7d32")


def main():
    cells, kind = world()
    zs, level = zones.build(cells)
    cmap, norm = plt.get_cmap("YlOrRd"), matplotlib.colors.LogNorm(0.3, 12)

    fig, axs = plt.subplots(1, 3, figsize=(15, 4.4))
    ax = axs[0]
    for r in cells.itertuples():
        ax.add_patch(Rectangle((r.cx / 10, r.cy / 10), .1, .1, color=cmap(norm(r.ratio)), lw=0))
    frame(ax, "1. Cells: risk / region base")
    ax.set_ylabel("latitude")

    ax = axs[1]
    xs, ys, field = blurred(cells)
    im = ax.pcolormesh(xs, ys, field, cmap=cmap, norm=norm, shading="auto")
    frame(ax, "2. Blurred field (normalised)")
    fig.colorbar(im, ax=axs[:2], shrink=.8, label="risk ratio (x base)")

    ax = axs[2]
    for z in sorted(zs, key=lambda z: z["properties"]["level"]):
        ring = np.array(z["geometry"]["coordinates"][0])
        L = z["properties"]["level"]
        ax.add_patch(Polygon(ring, color=COLORS[L], alpha=.85, lw=.5, ec="k", label=f"x{L}"))
    ax.add_patch(Rectangle((-127.5, 40), .5, .5, fill=False, ls="--", ec="#1565c0"))
    ax.text(-127.25, 39.6, "no zone:\nsea", ha="center", fontsize=8, color="#1565c0")
    handles, labels = ax.get_legend_handles_labels()
    uniq = dict(zip(labels, handles))
    ax.legend(uniq.values(), uniq.keys(), loc="lower right", fontsize=8, title="zone level")
    frame(ax, "3. Zones x2 / x4 / x8 (land only)")

    fig.suptitle("Sleeping Fire: from cells to map zones (made-up test world)", fontsize=13)
    os.makedirs("results", exist_ok=True)
    out = os.path.join(paths.RESULTS, "zones_demo.png")
    fig.savefig(out, dpi=150, bbox_inches="tight")
    print(f"saved {out}: {len(zs)} zones, levels {sorted({z['properties']['level'] for z in zs})}, "
          f"sea cells max level {level[kind == 'sea'].max():.0f}")


if __name__ == "__main__":
    main()
