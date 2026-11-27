"""explain_lift.py - one picture "what does lift x3.7 mean" for the GENIUS jury.

Input:  results/lift_boot.csv (written by lift_boot.py) - only READ, nothing is trained.
Output: results/lift_explained.png

Idea in plain words: draw the western US as 100 cells. The map paints the riskiest
cells as zones ("x2" = at least twice the region's base chance). Zones cover only a
small part of the land, yet they hold a much bigger part of the real fires.
Lift = (share of fires inside zones) / (share of land inside zones).
1 = no better than painting cells at random.
Run: python backend/figures/explain_lift.py
"""
import csv
import os

import matplotlib
from sleeping_fire import paths
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = str(paths.ROOT)
SRC = os.path.join(paths.RESULTS, "lift_boot.csv")
OUT = os.path.join(paths.RESULTS, "lift_explained.png")

REGION = "results_west"
LEVEL = "2"
N_FIRES = 20         # fire dots drawn on the picture

ZONE = "#f4a259"     # cell inside a risk zone
PLAIN = "#e6e9ed"    # cell outside zones
FIRE = "#c0392b"


def read_lift():
    """Area share, lift and 95% interval for the chosen region and level."""
    with open(SRC, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["region"] == REGION and row["level"] == LEVEL:
                return (float(row["area"]), float(row["lift"]), float(row["lo95"]),
                        float(row["hi95"]), int(row["fires"]))
    raise SystemExit(f"no row {REGION} x{LEVEL} in {SRC}; run python backend/research/lift_boot.py")


def main():
    area, lift, lo, hi, fires = read_lift()
    n_zone = max(1, round(area * 100))                    # zone cells out of 100
    fire_share = min(1.0, area * lift)                    # share of fires inside zones
    fires_in = round(fire_share * N_FIRES)
    fires_random = area * N_FIRES                         # expected if zones were random

    # Fixed, readable layout: zones as two clusters (like a real map), not random noise.
    zone_cells = []
    for start in ((2, 2), (6, 6)):
        for k in range(100):
            r, c = start[0] + k // 3, start[1] + k % 3
            if len(zone_cells) >= n_zone or len([z for z in zone_cells
                                                 if abs(z[0] - start[0]) < 4]) >= (n_zone + 1) // 2:
                break
            if r < 10 and c < 10 and (r, c) not in zone_cells:
                zone_cells.append((r, c))
    for r in range(10):                                   # top up if clusters were short
        for c in range(10):
            if len(zone_cells) < n_zone and (r, c) not in zone_cells:
                zone_cells.append((r, c))
    zone_set = set(zone_cells)
    plain = [(r, c) for r in range(10) for c in range(10) if (r, c) not in zone_set]

    # Deterministic spread of fire dots: fires_in inside zones, the rest outside.
    fire_cells = [zone_cells[i * len(zone_cells) // max(1, fires_in)] for i in range(fires_in)]
    rest = N_FIRES - fires_in
    fire_cells += [plain[(i * 37 + 5) % len(plain)] for i in range(rest)]

    fig, ax = plt.subplots(figsize=(12, 7.2), dpi=150)
    ax.set_xlim(-0.5, 22)
    ax.set_ylim(-2.6, 11.6)
    ax.set_aspect("equal")
    ax.axis("off")

    ax.text(10.75, 11.0, f"What does lift x{lift:.1f} mean?", ha="center", fontsize=24,
            fontweight="bold")
    for r in range(10):
        for c in range(10):
            ax.add_patch(FancyBboxPatch((c, 9 - r), 0.86, 0.86,
                                        boxstyle="round,pad=0.0,rounding_size=0.12",
                                        fc=ZONE if (r, c) in zone_set else PLAIN, ec="white"))
    for r, c in fire_cells:
        ax.plot(c + 0.43, 9 - r + 0.43, "o", ms=11, color=FIRE, mec="white", mew=1.5)

    tx = 11.2
    lines = [
        ("Western US as 100 cells.", 14, "normal"),
        (f"Orange = risk zone x{LEVEL}: {n_zone} cells ({area:.0%} of the land).", 14, "normal"),
        (f"Red dots = {N_FIRES} real lightning fires (scaled from {fires}).", 14, "normal"),
        ("", 10, "normal"),
        (f"If zones were painted at random: ~{fires_random:.0f} of {N_FIRES} fires inside.", 14, "normal"),
        (f"Our zones: {fires_in} of {N_FIRES} fires inside ({fire_share:.0%}).", 14, "bold"),
        ("", 10, "normal"),
        (f"Lift = {fire_share:.0%} / {area:.0%} = x{lift:.1f}", 18, "bold"),
        (f"95% interval (1000 resamples of storm days): x{lo:.1f} - x{hi:.1f}", 12, "normal"),
        ("x1 = no better than random", 12, "normal"),
    ]
    y = 8.9
    for text, size, weight in lines:
        ax.text(tx, y, text, fontsize=size, fontweight=weight, va="top")
        y -= 0.9 if text else 0.4

    ax.text(10.75, -1.6, "Data: results/lift_boot.csv (python backend/research/lift_boot.py), "
            "15-25 July 2024, tested day by day", ha="center", fontsize=11, color="#555")

    fig.tight_layout()
    fig.savefig(OUT)
    print(f"saved {OUT}: area {area:.3f}, lift {lift:.2f} ({lo:.2f}-{hi:.2f}), "
          f"fires in zones {fires_in}/{N_FIRES}, random ~{fires_random:.1f}")


if __name__ == "__main__":
    main()
