"""Picture for the jury: does night humidity help find sleeping fires?

Three checks of the night relative humidity feature, each as the change of the
sleeping-fire AUC with a paired 95% bootstrap interval:
  1) leave-one-region-out (train on other regions, test on this one),
  2) strict time split (train on early days, test on later days),
  3) another month (train on July, test on west USA, August 2024).
Rule: the feature is added only if the whole interval is above 0 everywhere.

Input:  results/rh_night_check.csv, results/rh_night_aug.json (no other data)
Output: results/night_rh.png, results/night_rh.json (the exact numbers drawn)
Run:    python night_rh_fig.py           (draw)
        python night_rh_fig.py --check   (picture numbers == source files)
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

CSV = os.path.join("results", "rh_night_check.csv")
AUG = os.path.join("results", "rh_night_aug.json")
PNG = os.path.join("results", "night_rh.png")
OUT = os.path.join("results", "night_rh.json")

WINDOWS = {"n0_6_3d": "00–06 год, 3 доби",
           "n22_6_3d": "22–06 год, 3 доби",
           "n0_6_1d": "00–06 год, 1 доба"}
COLORS = {"n0_6_3d": "#4FD1FF", "n22_6_3d": "#FF7A1A", "n0_6_1d": "#B794F4"}
REGIONS = {"west": "Захід США", "canada": "Канада", "canada_east": "Схід Канади",
           "east_us": "Схід США", "west_aug": "Захід США, серпень"}
PANELS = [("loro", "1. Залиш-один-регіон"),
          ("strict_time", "2. Строгий час"),
          ("aug", "3. Інший місяць")]


def collect():
    """Rows to draw: panel, region, window, positives, diff, lo, hi (from files only)."""
    rows = []
    df = pd.read_csv(CSV)
    for _, r in df.iterrows():
        rows.append(dict(panel=r["mode"], region=r["region"], window=r["window"],
                         positives=int(r["positives"]),
                         diff=round(r["auc_with"] - r["auc_base"], 4),
                         lo=float(r["diff_lo"]), hi=float(r["diff_hi"])))
    aug = json.load(open(AUG, encoding="utf-8"))
    for w, v in aug["windows"].items():
        rows.append(dict(panel="aug", region="west_aug", window=w,
                         positives=int(aug["test_positives"]),
                         diff=round(v["auc_with"] - v["auc_base"], 4),
                         lo=float(v["diff_lo"]), hi=float(v["diff_hi"])))
    for r in rows:
        r["above_zero"] = r["lo"] > 0
    return rows


def verdict(rows):
    """For each window: is the interval above 0 in every check and region?"""
    return {w: all(r["above_zero"] for r in rows if r["window"] == w) for w in WINDOWS}


def draw(rows):
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.2), sharex=True,
                             gridspec_kw=dict(width_ratios=[4, 3, 1.4]))
    for ax, (panel, title) in zip(axes, PANELS):
        sub = [r for r in rows if r["panel"] == panel]
        regions = list(dict.fromkeys(r["region"] for r in sub))
        for i, reg in enumerate(regions):
            for j, w in enumerate(WINDOWS):
                r = next(x for x in sub if x["region"] == reg and x["window"] == w)
                y = i + (j - 1) * 0.22
                ax.plot([r["lo"], r["hi"]], [y, y], color=COLORS[w], lw=2.4)
                ax.plot(r["diff"], y, "o", color=COLORS[w], ms=5,
                        markeredgecolor="black", markeredgewidth=0.5)
                ax.text(max(r["hi"], 0) + 0.004, y, f"{r['diff']:+.3f}",
                        va="center", fontsize=7)
        ax.axvline(0, color="black", lw=1)
        ax.set_yticks(range(len(regions)))
        ax.set_yticklabels([f"{REGIONS.get(g, g)}\n({sub[[x['region'] for x in sub].index(g)]['positives']} сплячих)"
                            for g in regions], fontsize=8)
        ax.invert_yaxis()
        ax.set_title(title, fontsize=10)
        ax.grid(axis="x", alpha=0.3)
    axes[1].set_xlabel("зміна AUC сплячої пожежі з нічною вологістю (точка) і 95% інтервал (лінія)")
    handles = [plt.Line2D([], [], color=c, lw=2.4, label=WINDOWS[w]) for w, c in COLORS.items()]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9)
    v = verdict(rows)
    kept = [WINDOWS[w] for w, ok in v.items() if ok]
    fig.suptitle("Нічна вологість: додаємо, лише якщо вище 0 скрізь — "
                 + ("додано: " + ", ".join(kept) if kept else "ніде не вийшло, ознаку НЕ додано"),
                 fontsize=11)
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(PNG, dpi=130)
    plt.close(fig)


def check():
    """Numbers in night_rh.json must equal the source files; png must exist and open."""
    saved = json.load(open(OUT, encoding="utf-8"))
    fresh = collect()
    assert saved["rows"] == fresh, "night_rh.json differs from source files"
    assert saved["verdict"] == verdict(fresh)
    img = plt.imread(PNG)
    assert img.shape[0] > 300 and img.shape[1] > 800, img.shape
    print(f"OK: {len(fresh)} intervals, png {img.shape[1]}x{img.shape[0]}, verdict {saved['verdict']}")


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
        sys.exit(0)
    rows = collect()
    draw(rows)
    json.dump(dict(source=[CSV, AUG], rule="added only if lo > 0 in every check and region",
                   rows=rows, verdict=verdict(rows)),
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", PNG, OUT, verdict(rows))
