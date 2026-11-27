"""explain_fig.py - one picture "how the model works" for the GENIUS final.

Input:  results/calibration.json (written by calib.py) - AUC per region with 95% interval.
Output: results/how_it_works.png - 5 steps left to right, big English captions,
        readable on a phone. No new data, nothing is trained here.
Run: python backend/figures/explain_fig.py
"""
import json
import os

import matplotlib
from sleeping_fire import paths
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

HERE = str(paths.ROOT)
CAL = os.path.join(paths.RESULTS, "calibration.json")
OUT = os.path.join(paths.RESULTS, "how_it_works.png")

NAMES = {"results_west": "WEST USA", "results_canada": "WEST CANADA", "results_canada_east": "EAST CANADA"}


def auc_lines():
    # Numbers come from the file, not typed by hand: the slide stays true after retraining.
    try:
        fire = json.load(open(CAL, encoding="utf-8"))["fire"]["calibrated"]
    except (OSError, KeyError, ValueError):
        return ["AUC: run calib.py first"]
    lines = []
    for key, auc in fire["auc_by_region"].items():
        lo, hi = fire["auc_ci95_by_region"].get(key, [None, None])
        span = f" ({lo:.2f}-{hi:.2f})" if lo is not None else ""
        lines.append(f"{NAMES.get(key, key)}: {auc:.2f}{span}")
    return lines


def main():
    steps = [
        ("1", "LIGHTNING\nSTRIKE", "satellite GOES\nsees every flash", "#f2c94c"),
        ("2", "WEATHER\nBEFORE /\nAFTER", "dry days, rain,\nheat, wind, soil", "#6fcf97"),
        ("3", "LOGISTIC\nREGRESSION", "10 numbers in\none % chance", "#56ccf2"),
        ("4", "% ON\nTHE MAP", "zones where a\nfire may wake up", "#f2994a"),
        ("5", "TEST ON A\nNEW REGION", "train on others,\ncheck on this one", "#bb6bd9"),
    ]
    fig, ax = plt.subplots(figsize=(16, 9), dpi=120)
    fig.patch.set_facecolor("#ffffff")
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9)
    ax.axis("off")
    ax.text(8, 8.25, "HOW SLEEPING FIRE WORKS", ha="center", va="center",
            fontsize=36, fontweight="bold", color="#222222")

    w, h, gap, y0 = 2.6, 3.6, 0.55, 2.9
    x = (16 - (5 * w + 4 * gap)) / 2
    for i, (num, title, sub, color) in enumerate(steps):
        ax.add_patch(FancyBboxPatch((x, y0), w, h, boxstyle="round,pad=0.08,rounding_size=0.25",
                                    fc=color, ec="#333333", lw=2))
        ax.text(x + w / 2, y0 + h - 0.45, num, ha="center", va="center", fontsize=26,
                fontweight="bold", color="#222222")
        ax.text(x + w / 2, y0 + h / 2 + 0.25, title, ha="center", va="center", fontsize=19,
                fontweight="bold", color="#111111", linespacing=1.1)
        ax.text(x + w / 2, y0 + 0.75, sub, ha="center", va="center", fontsize=14,
                color="#222222", linespacing=1.15)
        if i < 4:
            ax.add_patch(FancyArrowPatch((x + w + 0.05, y0 + h / 2), (x + w + gap - 0.05, y0 + h / 2),
                                         arrowstyle="-|>", mutation_scale=30, lw=3, color="#333333"))
        x += w + gap

    # Step 5 result: how well the % ranks real fires on regions the model never saw.
    ax.text(8, 2.15, "AUC ON A REGION THE MODEL NEVER SAW (95% INTERVAL)   0.5 = COIN, 1.0 = PERFECT",
            ha="center", va="center", fontsize=15, fontweight="bold", color="#333333")
    ax.text(8, 1.15, "     ".join(auc_lines()), ha="center", va="center", fontsize=18,
            fontweight="bold", color="#5b2a86")
    fig.savefig(OUT, bbox_inches="tight", facecolor=fig.get_facecolor())
    print("saved", OUT)


if __name__ == "__main__":
    main()
