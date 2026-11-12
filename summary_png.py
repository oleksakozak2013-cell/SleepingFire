"""One English summary picture for the GENIUS final (1600x900).

What it does: reads the result files and draws one slide with the main facts:
  - what a "sleeping fire" (holdover fire) is,
  - how many lightning flashes / fires / sleeping fires were studied (western US),
  - AUC per region with the 95% interval (cross-region check, from calib.py),
  - where to see the live map.
Input:  results/calibration.json (calib.py), results_west/stats.json (analyze.py).
        Nothing is typed by hand: every number on the picture comes from these files.
Output: results/summary.png, and the same numbers printed to the console
        (so anyone can compare the picture with the json).
It only reads files; it does not train or download anything.

Usage:  python summary_png.py
        SF_MAP_URL=https://... python summary_png.py   (put the public map link on the slide)
"""
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")  # draw to a file, no window
import matplotlib.pyplot as plt

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
REGIONS = [("results_west", "Western US"),
           ("results_canada", "Western Canada"),
           ("results_canada_east", "Eastern Canada")]
MAP_URL = os.environ.get("SF_MAP_URL", "Live map: site/web/map.html (updated every day)")

# Colours: one accent for "any fire", one for "sleeping fire", grey for text helpers.
INK, MUTED, FIRE, SLEEP, BG = "#1f2328", "#6a737d", "#d9480f", "#5f3dc4", "#fffaf5"


def load():
    cal = json.load(open(os.path.join(HERE, "results", "calibration.json"), encoding="utf-8"))
    stats = json.load(open(os.path.join(HERE, "results_west", "stats.json"), encoding="utf-8"))
    # "raw" = model score before the % correction; the order of cells (and so AUC) is the same.
    fire, hold = cal["fire"]["raw"], cal["holdover"]["raw"]
    rows = []
    for key, name in REGIONS:
        rows.append({"name": name,
                     "fire": fire["auc_by_region"][key], "fire_ci": fire["auc_ci95_by_region"][key],
                     "hold": hold["auc_by_region"][key], "hold_ci": hold["auc_ci95_by_region"][key]})
    return stats, rows, fire["auc_region_mean"], hold["auc_region_mean"]


def draw(stats, rows, fire_mean, hold_mean, path):
    fig = plt.figure(figsize=(16, 9), dpi=100, facecolor=BG)

    # Title and definition (left column).
    fig.text(0.04, 0.90, "Sleeping Fire", fontsize=40, weight="bold", color=INK)
    fig.text(0.04, 0.845, "Predicting lightning fires that smoulder for days before they show",
             fontsize=17, color=MUTED)
    fig.text(0.04, 0.73,
             "A sleeping (holdover) fire: lightning hits, the fuel smoulders unseen,\n"
             "and the fire is found only 24 hours or more later — often after crews\n"
             "have left. Hotter, drier summers make these fires more dangerous.",
             fontsize=15, color=INK, va="top", linespacing=1.5)

    # Big numbers from stats.json.
    big = [(f"{stats['flashes']:,}", "lightning flashes"),
           (f"{stats['fires']:,}", "lightning fires matched"),
           (f"{stats['sleeping']:,}", "sleeping fires (≥ 24 h)"),
           (f"{stats['sleep_median_h']:.0f} h", "median sleep time")]
    fig.text(0.04, 0.53, "Western US, studied period", fontsize=13, color=MUTED)
    for i, (num, label) in enumerate(big):
        x = 0.04 + (i % 2) * 0.22
        y = 0.43 - (i // 2) * 0.13
        fig.text(x, y, num, fontsize=30, weight="bold", color=FIRE if i < 2 else SLEEP)
        fig.text(x, y - 0.04, label, fontsize=13, color=INK)

    fig.text(0.04, 0.06, MAP_URL, fontsize=14, color=INK, weight="bold")

    # AUC chart (right column): train on the other regions -> test on this one.
    ax = fig.add_axes([0.63, 0.22, 0.34, 0.56], facecolor=BG)
    n = len(rows)
    ys = list(range(n))
    for dy, kind, ci, col, lab in [(0.17, "fire", "fire_ci", FIRE, "any lightning fire"),
                                   (-0.17, "hold", "hold_ci", SLEEP, "sleeping fire")]:
        vals = [r[kind] for r in rows]
        lo = [r[kind] - r[ci][0] for r in rows]
        hi = [r[ci][1] - r[kind] for r in rows]
        yy = [y + dy for y in ys]
        ax.errorbar(vals, yy, xerr=[lo, hi], fmt="o", color=col, ms=10, capsize=5, lw=2, label=lab)
        for v, y in zip(vals, yy):
            ax.text(v, y + 0.13, f"{v:.3f}", ha="center", fontsize=12, color=col)
    ax.axvline(0.5, color=MUTED, ls="--", lw=1)
    ax.text(0.505, n - 0.45, "0.5 = coin flip", fontsize=11, color=MUTED)
    ax.set_yticks(ys)
    ax.set_yticklabels([r["name"] for r in rows], fontsize=14, color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0.45, 0.85)
    ax.set_ylim(n - 0.4, -0.6)
    ax.set_xlabel("AUC (dots) with 95% interval (bars)", fontsize=13, color=INK)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.legend(loc="upper right", fontsize=12, frameon=False)
    fig.text(0.53, 0.88, "Does it work on a region it never saw?", fontsize=20, weight="bold", color=INK)
    fig.text(0.53, 0.80, f"Trained on the other regions, tested on this one.\n"
             f"Mean AUC: fire {fire_mean:.3f}, sleeping {hold_mean:.3f}",
             fontsize=13, color=MUTED, linespacing=1.4)
    fig.text(0.53, 0.06, "Data: GOES-16/18 lightning (GLM), WFIGS and Canadian NFDB fire records,\n"
             "Open-Meteo ERA5 weather, terrain. Numbers from calib.py / analyze.py.",
             fontsize=11, color=MUTED, linespacing=1.4)

    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, facecolor=BG)
    plt.close(fig)


def main():
    stats, rows, fire_mean, hold_mean = load()
    path = os.path.join(HERE, "results", "summary.png")
    draw(stats, rows, fire_mean, hold_mean, path)
    # Print every number that is on the picture, so it can be checked against the json.
    print("flashes", stats["flashes"], "fires", stats["fires"], "sleeping", stats["sleeping"],
          "median_h", stats["sleep_median_h"])
    for r in rows:
        print(f"{r['name']}: fire AUC {r['fire']:.3f} {r['fire_ci']}  sleeping AUC {r['hold']:.3f} {r['hold_ci']}")
    print(f"mean: fire {fire_mean:.3f}, sleeping {hold_mean:.3f}")
    print("saved", path)


if __name__ == "__main__":
    main()
