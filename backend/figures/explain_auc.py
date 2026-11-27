"""explain_auc.py - one picture "what does AUC mean" for the GENIUS jury.

Input:  results/calibration.json (written by calib.py) - only READ, nothing is trained.
Output: results/auc_explained.png

Idea in plain words: take many pairs of cells. In each pair one cell burned and the
other did not. Ask the model "which one is more dangerous?". AUC = the share of pairs
where the model points at the cell that really burned. 0.5 = coin flip, 1.0 = always right.
The picture shows 10 pairs: round(AUC * 10) of them right, the rest wrong.
Run: python backend/figures/explain_auc.py
"""
import json
import os

import matplotlib
from sleeping_fire import paths
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = str(paths.ROOT)
CAL = os.path.join(paths.RESULTS, "calibration.json")
OUT = os.path.join(paths.RESULTS, "auc_explained.png")

FIRE = "#e4572e"    # cell that burned
QUIET = "#9aa5b1"   # cell that did not burn
GOOD = "#2e9e5b"
BAD = "#c0392b"


def read_auc():
    """Mean AUC over regions the model never saw (same number as in both READMEs)."""
    d = json.load(open(CAL, encoding="utf-8"))
    fire = d["fire"]["raw"]["auc_region_mean"]
    hold = d["holdover"]["raw"]["auc_region_mean"]
    return fire, hold


def cell(ax, x, y, color, label):
    ax.add_patch(FancyBboxPatch((x, y), 0.8, 0.8, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=color, ec="white", lw=2))
    ax.text(x + 0.4, y + 0.4, label, ha="center", va="center", fontsize=15, color="white",
            fontweight="bold")


def main():
    auc_fire, auc_hold = read_auc()
    right = int(round(auc_fire * 10))
    fig, ax = plt.subplots(figsize=(12, 6.2), dpi=150)
    ax.set_xlim(0, 12)
    ax.set_ylim(-1.6, 4.6)
    ax.axis("off")

    ax.text(6, 4.25, f"What does AUC {auc_fire:.2f} mean?", ha="center", fontsize=24,
            fontweight="bold")
    ax.text(6, 3.65, "Take pairs of cells: one BURNED, one did NOT. Model, which is more dangerous?",
            ha="center", fontsize=14)

    # 10 pairs; the model's pick is the cell with the ring.
    for i in range(10):
        x = 0.6 + i * 1.1
        burned_on_top = i % 2 == 0          # mix the order so it is not always the top one
        y_burn, y_quiet = (2.0, 1.0) if burned_on_top else (1.0, 2.0)
        cell(ax, x, y_burn, FIRE, "fire")
        cell(ax, x, y_quiet, QUIET, "")
        ok = i < right
        y_pick = y_burn if ok else y_quiet
        ax.add_patch(FancyBboxPatch((x - 0.06, y_pick - 0.06), 0.92, 0.92,
                                    boxstyle="round,pad=0.02,rounding_size=0.14",
                                    fc="none", ec="black", lw=3))
        ax.text(x + 0.4, 0.45, "right" if ok else "wrong", ha="center", fontsize=12,
                color=GOOD if ok else BAD, fontweight="bold")

    ax.text(6, -0.25, f"Model picked the burned cell in {right} of 10 pairs  ->  AUC ~ {right / 10:.1f}",
            ha="center", fontsize=16, fontweight="bold")
    ax.text(6, -0.85, "0.5 = coin flip      1.0 = always right      black ring = model's pick",
            ha="center", fontsize=12, color="#555")
    ax.text(6, -1.4, f"Tested on regions the model never saw: any lightning fire {auc_fire:.3f}, "
            f"sleeping fire {auc_hold:.3f}  (results/calibration.json)",
            ha="center", fontsize=11, color="#555")

    fig.tight_layout()
    fig.savefig(OUT, facecolor="white")
    print(f"AUC fire {auc_fire:.3f}, holdover {auc_hold:.3f}, pairs right {right}/10 -> {OUT}")


if __name__ == "__main__":
    main()
