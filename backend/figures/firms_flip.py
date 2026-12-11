"""Picture for the jury: why South America (Gran Chaco) is shown "not checked".

For the 5 features that flip direction, bars of the single-feature AUC in Mexico /
Central America (where satellite fire labels work) and in the Gran Chaco, side by side,
with 95% bootstrap whiskers. The dashed line is 0.5 (a coin): above it the feature
means "more fire", below it "less fire". In the Chaco every bar is on the other side.

Input:  results/chaco_flip.json (backend/research/chaco_flip.py, SVIT-100)
Output: results/firms_flip_en.png, results/firms_flip_uk.png,
        results/firms_flip_fig.json (the exact numbers drawn)
Run:    python backend/figures/firms_flip.py           (draw both languages)
        python backend/figures/firms_flip.py --check   (picture numbers == source file)
"""
import json
import os
import sys

import matplotlib
from sleeping_fire import paths
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SRC = os.path.join(paths.RESULTS, "chaco_flip.json")
OUT = os.path.join(paths.RESULTS, "firms_flip_fig.json")
LANGS = ("en", "uk")
REGIONS = ("mexico_ca", "chaco")
COLORS = {"mexico_ca": "#2D3748", "chaco": "#FF7A1A"}
TEXT = {
    "en": dict(
        regions={"mexico_ca": "Mexico & Central America (labels work)",
                 "chaco": "Gran Chaco (not checked)"},
        feats={"rain_storm_mm": "rain in the storm", "rhmin_after": "air humidity after",
               "vpd_after": "air dryness (VPD) after", "elev_m": "height above sea",
               "wind_after": "wind after"},
        coin="0.5 = coin", ylabel="AUC of one feature for a fire",
        title="In the Chaco 5 features point the other way: satellite fires there are\n"
              "mostly burning of wet pastures, not lightning in dry forest"),
    "uk": dict(
        regions={"mexico_ca": "Мексика й Центр. Америка (мітки працюють)",
                 "chaco": "Гран-Чако (без перевірки)"},
        feats={"rain_storm_mm": "дощ у грозу", "rhmin_after": "вологість повітря після",
               "vpd_after": "сухість повітря (VPD) після", "elev_m": "висота над морем",
               "wind_after": "вітер після"},
        coin="0,5 = монетка", ylabel="AUC однієї ознаки для пожежі",
        title="У Чако 5 ознак показують навпаки: супутникові «пожежі» там — переважно\n"
              "випалювання вологих пасовищ, а не блискавка в сухому лісі"),
}


def png(lang):
    return os.path.join(paths.RESULTS, f"firms_flip_{lang}.png")


def collect():
    """Rows to draw: feature, region, auc, lo, hi (only from chaco_flip.json)."""
    src = json.load(open(SRC, encoding="utf-8"))
    rows = []
    for feat in src["flips"]["chaco"]:
        for reg in REGIONS:
            auc, lo, hi = src["features"][feat][reg]
            rows.append(dict(feature=feat, region=reg, auc=auc, lo=lo, hi=hi))
    return rows


def draw(rows, lang):
    t = TEXT[lang]
    feats = list(dict.fromkeys(r["feature"] for r in rows))
    fig, ax = plt.subplots(figsize=(10, 5.4))
    width = 0.36
    for i, feat in enumerate(feats):
        for j, reg in enumerate(REGIONS):
            r = next(x for x in rows if x["feature"] == feat and x["region"] == reg)
            x = i + (j - 0.5) * width
            ax.bar(x, r["auc"] - 0.5, width * 0.92, bottom=0.5, color=COLORS[reg],
                   label=t["regions"][reg] if i == 0 else None)
            ax.plot([x, x], [r["lo"], r["hi"]], color="black", lw=1.1)
            above = r["auc"] >= 0.5
            y = (r["hi"] + 0.01) if above else (r["lo"] - 0.01)
            num = f"{r['auc']:.2f}" if lang == "en" else f"{r['auc']:.2f}".replace(".", ",")
            ax.text(x, y, num, ha="center", va="bottom" if above else "top", fontsize=8)
    ax.axhline(0.5, color="#C53030", ls="--", lw=1)
    ax.text(len(feats) - 0.55, 0.505, t["coin"], color="#C53030", fontsize=8, ha="right")
    ax.set_xticks(range(len(feats)))
    ax.set_xticklabels([t["feats"][f] for f in feats], fontsize=9)
    ax.set_ylim(0.15, 0.85)
    ax.set_ylabel(t["ylabel"])
    ax.grid(axis="y", alpha=0.3)
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    ax.set_title(t["title"], fontsize=10.5)
    fig.tight_layout()
    fig.savefig(png(lang), dpi=130)
    plt.close(fig)


def check():
    """Numbers in firms_flip_fig.json must equal the source file; png must exist and open."""
    saved = json.load(open(OUT, encoding="utf-8"))
    fresh = collect()
    assert saved["rows"] == fresh, "firms_flip_fig.json differs from chaco_flip.json"
    for lang in LANGS:
        img = plt.imread(png(lang))
        assert img.shape[0] > 300 and img.shape[1] > 800, (lang, img.shape)
    print(f"OK: {len(fresh)} bars, png {img.shape[1]}x{img.shape[0]} x{len(LANGS)}")


def save(rows):
    json.dump(dict(source=SRC, rows=rows), open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


def main():
    if "--check" in sys.argv:
        check()
        return
    rows = collect()
    for lang in LANGS:
        draw(rows, lang)
    save(rows)
    print("saved", [png(l) for l in LANGS], OUT)


if __name__ == "__main__":
    main()
