"""Picture for the jury: accuracy in a place the model never saw, as a "forest of intervals".

One row per region and season (leave-one-region-out). Two panels: fire AUC and
sleeping-fire AUC, each as a dot with its 95% bootstrap interval. Vertical lines:
0.6 (our bar for using a region in training) and 0.5 (a coin toss). Regions that
missed the bar (not in training) are drawn grey.

Input:  results/accuracy_table.csv only (made by backend/research/accuracy_table.py)
Output: results/accuracy_en.png, results/accuracy_uk.png,
        results/accuracy_fig.json (the exact numbers drawn)
Run:    python backend/figures/accuracy_fig.py           (draw both languages)
        python backend/figures/accuracy_fig.py --check   (picture numbers == CSV)
"""
import csv
import json
import sys
from pathlib import Path

import matplotlib
from sleeping_fire import paths
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RESULTS = Path(paths.RESULTS)
LANGS = ("en", "uk")
COLS = ("fire_auc", "fire_lo", "fire_hi", "sleeping_auc", "sleeping_lo", "sleeping_hi")
FIRE, SLEEP, GREY = "#FF7A1A", "#4FD1FF", "#9A9A9A"
NAMES = {
    "en": {"east_us_2022": "Eastern US 2022", "canada_2023": "Canada 2023", "canada": "Canada 2024",
           "west": "Western US, July 2024", "canada_2021": "Canada 2021", "west_aug": "Western US, Aug 2024",
           "canada_east": "Eastern Canada 2024", "west_2021": "Western US 2021", "west_2020": "Western US 2020",
           "east_us": "Eastern US 2024", "patagonia": "Patagonia", "west_2023": "Western US 2023",
           "canada_east_2023": "Eastern Canada 2023", "cerrado": "Cerrado (Brazil)"},
    "uk": {"east_us_2022": "Схід США 2022", "canada_2023": "Канада 2023", "canada": "Канада 2024",
           "west": "Захід США, липень 2024", "canada_2021": "Канада 2021", "west_aug": "Захід США, серп. 2024",
           "canada_east": "Схід Канади 2024", "west_2021": "Захід США 2021", "west_2020": "Захід США 2020",
           "east_us": "Схід США 2024", "patagonia": "Патагонія", "west_2023": "Захід США 2023",
           "canada_east_2023": "Схід Канади 2023", "cerrado": "Серрадо (Бразилія)"},
}
TEXT = {
    "en": dict(fire="Fire: AUC and 95% interval", sleep="Sleeping fire: AUC and 95% interval",
               fires="fires", out="not in training", bar="0.6 — our bar", coin="0.5 — coin toss",
               title="Accuracy in a place the model never saw (leave one region out)"),
    "uk": dict(fire="Пожежа: AUC і 95% інтервал", sleep="Спляча пожежа: AUC і 95% інтервал",
               fires="пожеж", out="не в навчанні", bar="0,6 — наш поріг", coin="0,5 — підкидання монети",
               title="Точність у місці, якого модель не бачила (залиш-один-регіон)"),
}


def csv_path():
    return RESULTS / "accuracy_table.csv"


def png(lang):
    return RESULTS / f"accuracy_{lang}.png"


def out_json():
    return RESULTS / "accuracy_fig.json"


def collect():
    """Rows to draw, taken from the CSV only, in its order: leave-one-region-out rows only
    (satellite rows from firms_label_filter.json have no sleeping-fire count, СВІТ-101)."""
    with open(csv_path(), encoding="utf-8") as f:
        return [dict(region=r["region"], fires=int(r["fires"]), sleeping=int(r["sleeping"]),
                     in_training=r["in_training"] == "True", **{c: float(r[c]) for c in COLS})
                for r in csv.DictReader(f) if r.get("source", "loro_all") == "loro_all"]


def fmt(x, lang):
    s = f"{x:.3f}"
    return s.replace(".", ",") if lang == "uk" else s


def panel(ax, rows, key, colour, title, lang):
    """One forest: dot = AUC, line = 95% interval, grey if the region is not in training."""
    for i, r in enumerate(rows):
        c = colour if r["in_training"] else GREY
        ax.plot([r[f"{key}_lo"], r[f"{key}_hi"]], [i, i], color=c, lw=2.6)
        ax.plot(r[f"{key}_auc"], i, "o", color=c, ms=6, markeredgecolor="black", markeredgewidth=0.5)
        ax.text(r[f"{key}_hi"] + 0.006, i, fmt(r[f"{key}_auc"], lang), va="center", fontsize=8)
    ax.axvline(0.6, color="black", lw=1.2, ls="--")
    ax.axvline(0.5, color=GREY, lw=1.2, ls=":")
    ax.set_xlim(0.44, 0.93)
    ax.set_title(title, fontsize=10)
    ax.grid(axis="x", alpha=0.3)


def draw(rows, lang):
    t, names = TEXT[lang], NAMES[lang]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 6.4), sharey=True)
    panel(a1, rows, "fire", FIRE, t["fire"], lang)
    panel(a2, rows, "sleeping", SLEEP, t["sleep"], lang)
    labels = [f"{names.get(r['region'], r['region'])} ({r['fires']} {t['fires']})"
              + ("" if r["in_training"] else f"\n— {t['out']}") for r in rows]
    a1.set_yticks(range(len(rows)))
    a1.set_yticklabels(labels, fontsize=8)
    a1.invert_yaxis()
    handles = [plt.Line2D([], [], color="black", ls="--", label=t["bar"]),
               plt.Line2D([], [], color=GREY, ls=":", label=t["coin"]),
               plt.Line2D([], [], color=GREY, lw=2.6, label=t["out"])]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9)
    fig.suptitle(t["title"], fontsize=12)
    fig.tight_layout(rect=(0, 0.05, 1, 0.96))
    fig.savefig(png(lang), dpi=130)
    plt.close(fig)


def check():
    """accuracy_fig.json must equal the CSV; both png must exist and be big enough."""
    saved = json.load(open(out_json(), encoding="utf-8"))
    assert saved["rows"] == collect(), "accuracy_fig.json differs from accuracy_table.csv - rerun accuracy_fig.py"
    for lang in LANGS:
        img = plt.imread(png(lang))
        assert img.shape[0] > 500 and img.shape[1] > 1000, (lang, img.shape)
    print(f"OK: {len(saved['rows'])} regions drawn from accuracy_table.csv, png x{len(LANGS)}")


def save(rows):
    for lang in LANGS:
        draw(rows, lang)
    json.dump(dict(source=str(csv_path().name), rows=rows),
              open(out_json(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", [png(l).name for l in LANGS], out_json().name)


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    else:
        save(collect())
