"""Picture for the jury: accuracy in a place the model never saw, as a "forest of intervals".

One row per region and season (leave-one-region-out). Two panels: fire AUC and
sleeping-fire AUC, each as a dot with its 95% bootstrap interval. Vertical lines:
0.6 (our bar for using a region in training) and 0.5 (a coin toss). Regions that
missed the bar (not in training) are drawn grey. Below, a separate group: regions
checked with satellite labels (source=label_filter: Chaco, Andes, Mexico) - fire
panel only, no sleeping-fire count; a reversed region (AUC < 0.5) is red (SVIT-103).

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
FIRE, SLEEP, GREY, RED = "#FF7A1A", "#4FD1FF", "#9A9A9A", "#D62828"
NAMES = {
    "en": {"east_us_2022": "Eastern US 2022", "canada_2023": "Canada 2023", "canada": "Canada 2024",
           "west": "Western US, July 2024", "canada_2021": "Canada 2021", "west_aug": "Western US, Aug 2024",
           "canada_east": "Eastern Canada 2024", "west_2021": "Western US 2021", "west_2020": "Western US 2020",
           "east_us": "Eastern US 2024", "patagonia": "Patagonia", "west_2023": "Western US 2023",
           "canada_east_2023": "Eastern Canada 2023", "cerrado": "Cerrado (Brazil)",
           "chaco": "Gran Chaco 2024", "andes_chile": "Andes and Chile 2024", "mexico_ca": "Mexico 2024"},
    "uk": {"east_us_2022": "Схід США 2022", "canada_2023": "Канада 2023", "canada": "Канада 2024",
           "west": "Захід США, липень 2024", "canada_2021": "Канада 2021", "west_aug": "Захід США, серп. 2024",
           "canada_east": "Схід Канади 2024", "west_2021": "Захід США 2021", "west_2020": "Захід США 2020",
           "east_us": "Схід США 2024", "patagonia": "Патагонія", "west_2023": "Захід США 2023",
           "canada_east_2023": "Схід Канади 2023", "cerrado": "Серрадо (Бразилія)",
           "chaco": "Гран-Чако 2024", "andes_chile": "Анди й Чилі 2024", "mexico_ca": "Мексика 2024"},
}
TEXT = {
    "en": dict(fire="Fire: AUC and 95% interval", sleep="Sleeping fire: AUC and 95% interval",
               fires="fires", out="not in training", bar="0.6 — our bar", coin="0.5 — coin toss",
               title="Accuracy in a place the model never saw (leave one region out)",
               sat="Satellite labels, no sleeping-fire count: fire AUC", rev="reversed"),
    "uk": dict(fire="Пожежа: AUC і 95% інтервал", sleep="Спляча пожежа: AUC і 95% інтервал",
               fires="пожеж", out="не в навчанні", bar="0,6 — наш поріг", coin="0,5 — підкидання монети",
               title="Точність у місці, якого модель не бачила (залиш-один-регіон)",
               sat="Супутникові мітки, без числа сплячих: AUC пожежі", rev="навпаки"),
}


def csv_path():
    return RESULTS / "accuracy_table.csv"


def png(lang):
    return RESULTS / f"accuracy_{lang}.png"


def out_json():
    return RESULTS / "accuracy_fig.json"


def read_csv():
    with open(csv_path(), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def collect():
    """Leave-one-region-out rows to draw, from the CSV only, in its order."""
    return [dict(region=r["region"], fires=int(r["fires"]), sleeping=int(r["sleeping"]),
                 in_training=r["in_training"] == "True", **{c: float(r[c]) for c in COLS})
            for r in read_csv() if r.get("source", "loro_all") == "loro_all"]


def collect_satellite():
    """Satellite-label rows (source=label_filter): fire numbers only, no sleeping count (SVIT-101)."""
    return [dict(region=r["region"], fires=int(r["fires"]), in_training=r["in_training"] == "True",
                 reversed=r["reversed"] == "True", **{c: float(r[c]) for c in COLS[:3]})
            for r in read_csv() if r.get("source") == "label_filter"]


def fmt(x, lang):
    s = f"{x:.3f}"
    return s.replace(".", ",") if lang == "uk" else s


def row_colour(r, colour):
    if r.get("reversed"):
        return RED
    return colour if r["in_training"] else GREY


def panel(ax, rows, key, colour, title, lang, xmin=0.44):
    """One forest: dot = AUC, line = 95% interval, grey if not in training, red if reversed."""
    for i, r in enumerate(rows):
        c = row_colour(r, colour)
        ax.plot([r[f"{key}_lo"], r[f"{key}_hi"]], [i, i], color=c, lw=2.6)
        ax.plot(r[f"{key}_auc"], i, "o", color=c, ms=6, markeredgecolor="black", markeredgewidth=0.5)
        ax.text(r[f"{key}_hi"] + 0.006, i, fmt(r[f"{key}_auc"], lang), va="center", fontsize=8)
    ax.axvline(0.6, color="black", lw=1.2, ls="--")
    ax.axvline(0.5, color=GREY, lw=1.2, ls=":")
    ax.set_xlim(xmin, 0.93)
    ax.set_title(title, fontsize=10)
    ax.grid(axis="x", alpha=0.3)


def label(r, t, names):
    note = f"\n— {t['rev']}" if r.get("reversed") else ("" if r["in_training"] else f"\n— {t['out']}")
    return f"{names.get(r['region'], r['region'])} ({r['fires']} {t['fires']})" + note


def set_labels(ax, rows, t, names):
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([label(r, t, names) for r in rows], fontsize=8)
    ax.invert_yaxis()


def draw(rows, sat, lang):
    t, names = TEXT[lang], NAMES[lang]
    fig = plt.figure(figsize=(12, 6.4 + 0.42 * len(sat) + (1.0 if sat else 0)))
    grid = fig.add_gridspec(2 if sat else 1, 2, height_ratios=[len(rows), len(sat) + 1.5] if sat else None)
    a1 = fig.add_subplot(grid[0, 0])
    a2 = fig.add_subplot(grid[0, 1], sharey=a1)
    panel(a1, rows, "fire", FIRE, t["fire"], lang)
    panel(a2, rows, "sleeping", SLEEP, t["sleep"], lang)
    set_labels(a1, rows, t, names)
    plt.setp(a2.get_yticklabels(), visible=False)
    if sat:
        a3 = fig.add_subplot(grid[1, 0])
        panel(a3, sat, "fire", FIRE, t["sat"], lang, xmin=0.38)
        set_labels(a3, sat, t, names)
    handles = [plt.Line2D([], [], color="black", ls="--", label=t["bar"]),
               plt.Line2D([], [], color=GREY, ls=":", label=t["coin"]),
               plt.Line2D([], [], color=GREY, lw=2.6, label=t["out"])]
    if any(r.get("reversed") for r in sat):
        handles.append(plt.Line2D([], [], color=RED, lw=2.6, label=t["rev"]))
    fig.legend(handles=handles, loc="lower right" if sat else "lower center", ncol=2 if sat else 3,
               frameon=False, fontsize=9, bbox_to_anchor=(0.97, 0.06) if sat else None)
    fig.suptitle(t["title"], fontsize=12)
    fig.tight_layout(rect=(0, 0.05, 1, 0.96))
    fig.savefig(png(lang), dpi=130)
    plt.close(fig)


def check():
    """accuracy_fig.json must equal the CSV; both png must exist and be big enough."""
    saved = json.load(open(out_json(), encoding="utf-8"))
    assert saved["rows"] == collect(), "accuracy_fig.json differs from accuracy_table.csv - rerun accuracy_fig.py"
    assert saved.get("satellite", []) == collect_satellite(), "satellite rows differ from accuracy_table.csv - rerun accuracy_fig.py"
    for lang in LANGS:
        img = plt.imread(png(lang))
        assert img.shape[0] > 500 and img.shape[1] > 1000, (lang, img.shape)
    print(f"OK: {len(saved['rows'])} + {len(saved.get('satellite', []))} satellite regions drawn from accuracy_table.csv, png x{len(LANGS)}")


def save(rows, sat):
    for lang in LANGS:
        draw(rows, sat, lang)
    json.dump(dict(source=str(csv_path().name), rows=rows, satellite=sat),
              open(out_json(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", [png(l).name for l in LANGS], out_json().name)


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    else:
        save(collect(), collect_satellite())
