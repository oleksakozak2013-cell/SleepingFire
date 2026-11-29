"""Picture for the jury: can we train on coarse lightning (20 km x 1 day, no current)?

Bars of the leave-one-region-out fire AUC per region: full lightning, then each coarse
part alone (only 20 km squares, only the UTC day, only no energy), then all three together,
with 95% bootstrap whiskers for the coarse runs. The dashed line is 0.6 (useful model).

Input:  results/coarse_parts.json (parts alone), results/coarse_lightning.json (all together)
Output: results/coarse_parts_en.png, results/coarse_parts_uk.png,
        results/coarse_parts_fig.json (the exact numbers drawn)
Run:    python backend/figures/coarse_parts.py           (draw both languages)
        python backend/figures/coarse_parts.py --lang uk (draw one language)
        python backend/figures/coarse_parts.py --check   (picture numbers == source files)
"""
import json
import os
import sys

import matplotlib
from sleeping_fire import paths
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PARTS_JSON = os.path.join(paths.RESULTS, "coarse_parts.json")
ALL_JSON = os.path.join(paths.RESULTS, "coarse_lightning.json")
OUT = os.path.join(paths.RESULTS, "coarse_parts_fig.json")
LANGS = ("en", "uk")
REGIONS = ("west", "canada", "canada_east", "east_us")
BARS = ("full", "space", "time", "energy", "all")
COLORS = {"full": "#2D3748", "space": "#4FD1FF", "time": "#B794F4",
          "energy": "#68D391", "all": "#FF7A1A"}
TEXT = {
    "en": dict(
        bars={"full": "full lightning", "space": "only 20 km squares", "time": "only the day",
              "energy": "only no current", "all": "all three (like EPSCoR)"},
        regions={"west": "Western US", "canada": "Canada", "canada_east": "Eastern Canada",
                 "east_us": "Eastern US"},
        fires="fires", ylabel="fire AUC, region never seen in training",
        useful="0.6 = useful",
        title="Coarse lightning: each part alone is in the noise, all three together cost the West 0.038"),
    "uk": dict(
        bars={"full": "повні блискавки", "space": "лише квадрати 20 км", "time": "лише доба",
              "energy": "лише без струму", "all": "усе разом (як EPSCoR)"},
        regions={"west": "Захід США", "canada": "Канада", "canada_east": "Схід Канади",
                 "east_us": "Схід США"},
        fires="пожеж", ylabel="AUC пожежі, регіон не бачений у навчанні",
        useful="0,6 = корисно",
        title="Грубі блискавки: кожна частина окремо — у шумі, усі три разом забирають у Заходу 0,038"),
}


def png(lang):
    return os.path.join(paths.RESULTS, f"coarse_parts_{lang}.png")


def collect():
    """Rows to draw: region, bar, auc, lo, hi, fires (from the two json files only)."""
    parts = json.load(open(PARTS_JSON, encoding="utf-8"))
    whole = json.load(open(ALL_JSON, encoding="utf-8"))
    rows = []
    for reg in REGIONS:
        base = whole["regions"][reg]["fire"]
        rows.append(dict(region=reg, bar="full", auc=base["auc_full"], lo=None, hi=None,
                         fires=base["pos_full"]))
        for part in ("space", "time", "energy"):
            f = parts[part]["regions"][reg]["fire"]
            rows.append(dict(region=reg, bar=part, auc=f["auc_coarse"], lo=f["coarse_lo"],
                             hi=f["coarse_hi"], fires=f["pos_coarse"]))
        rows.append(dict(region=reg, bar="all", auc=base["auc_coarse"], lo=base["coarse_lo"],
                         hi=base["coarse_hi"], fires=base["pos_coarse"]))
    return rows


def draw(rows, lang):
    t = TEXT[lang]
    fig, ax = plt.subplots(figsize=(11, 5.4))
    width = 0.16
    for i, reg in enumerate(REGIONS):
        for j, bar in enumerate(BARS):
            r = next(x for x in rows if x["region"] == reg and x["bar"] == bar)
            x = i + (j - 2) * width
            ax.bar(x, r["auc"], width * 0.92, color=COLORS[bar],
                   label=t["bars"][bar] if i == 0 else None)
            if r["lo"] is not None:
                ax.plot([x, x], [r["lo"], r["hi"]], color="black", lw=1.1)
            ax.text(x, (r["hi"] or r["auc"]) + 0.006, f"{r['auc']:.3f}", ha="center",
                    fontsize=6.5, rotation=90)
    ax.axhline(0.6, color="#C53030", ls="--", lw=1)
    ax.text(len(REGIONS) - 0.55, 0.603, t["useful"], color="#C53030", fontsize=8, ha="right")
    fires = {r["region"]: r["fires"] for r in rows if r["bar"] == "full"}
    ax.set_xticks(range(len(REGIONS)))
    ax.set_xticklabels([f"{t['regions'][g]}\n({fires[g]} {t['fires']})" for g in REGIONS])
    ax.set_ylim(0.5, 0.98)
    ax.set_ylabel(t["ylabel"])
    ax.grid(axis="y", alpha=0.3)
    ax.legend(loc="upper left", ncol=3, frameon=False, fontsize=8)
    ax.set_title(t["title"], fontsize=10.5)
    fig.tight_layout()
    fig.savefig(png(lang), dpi=130)
    plt.close(fig)


def check():
    """Numbers in coarse_parts_fig.json must equal the source files; png must exist and open."""
    saved = json.load(open(OUT, encoding="utf-8"))
    fresh = collect()
    assert saved["rows"] == fresh, "coarse_parts_fig.json differs from source files"
    for lang in LANGS:
        img = plt.imread(png(lang))
        assert img.shape[0] > 300 and img.shape[1] > 800, (lang, img.shape)
    print(f"OK: {len(fresh)} bars, png {img.shape[1]}x{img.shape[0]} x{len(LANGS)}")


def save(rows):
    json.dump(dict(source=[PARTS_JSON, ALL_JSON], rows=rows),
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    if "--check" in sys.argv:
        check()
        return
    rows = collect()
    langs = [sys.argv[sys.argv.index("--lang") + 1]] if "--lang" in sys.argv else LANGS
    for lang in langs:
        draw(rows, lang)
    save(rows)
    print("saved", [png(l) for l in langs], OUT)


if __name__ == "__main__":
    main()
