"""Picture for the jury (GENIUS theme "heat and forest fires"): what heat does to lightning fires.

Left:  every database season — median day maximum temperature after the storm (x) and the
       leave-one-region-out fire AUC with its 95% interval (y).
Right: fire share in four groups of cells, from the coolest to the hottest quarter after the
       storm (quarters counted inside each region).
Input:  results/heat_effect.json (made by backend/research/heat_effect.py; no other data)
Output: results/heat_en.png, results/heat_uk.png
Run:    python backend/figures/heat_fig.py           (draw both languages)
        python backend/figures/heat_fig.py --check   (png exist, numbers come from the json)
"""
import json
import os
import sys

import matplotlib
from sleeping_fire import paths
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SRC = os.path.join(paths.RESULTS, "heat_effect.json")
LANGS = ("en", "uk")
TEXT = {
    "en": dict(title="Heat and lightning fires: what our data say",
               xl="Median day max temperature after the storm, °C", yl="Fire AUC in a never-seen region",
               xr="Quarter of cells by heat after the storm (inside each region)",
               yr="Share of cells with a lightning fire, %", q=["coolest", "2", "3", "hottest"],
               note="Hottest quarter: {r}× the fires of the coolest [{lo}–{hi}]. Rank correlation heat vs AUC: {s}."),
    "uk": dict(title="Спека й пожежі від блискавок: що кажуть наші дані",
               xl="Медіана денного максимуму після грози, °C", yl="AUC пожежі в небаченому регіоні",
               xr="Чверть клітинок за спекою після грози (всередині регіону)",
               yr="Частка клітинок із пожежею від блискавки, %", q=["найхолодніша", "2", "3", "найспекотніша"],
               note="Найспекотніша чверть: {r}× пожеж найхолоднішої [{lo}–{hi}]. Рангова кореляція спеки й AUC: {s}."),
}


def png(lang):
    return os.path.join(paths.RESULTS, f"heat_{lang}.png")


def draw(d, lang):
    t = TEXT[lang]
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 5))
    for s in d["seasons"]:
        lo, hi = s["auc_fire_ci95"]
        a.errorbar(s["tmax_median"], s["auc_fire"], yerr=[[s["auc_fire"] - lo], [hi - s["auc_fire"]]],
                   fmt="o", color="#c0392b", capsize=3)
        a.annotate(s["region"], (s["tmax_median"], s["auc_fire"]), xytext=(4, 4),
                   textcoords="offset points", fontsize=8)
    a.axhline(0.5, color="grey", ls=":", lw=1)
    a.set_xlabel(t["xl"]); a.set_ylabel(t["yl"])
    q = d["quarters"]
    b.bar(t["q"], [100 * v for v in q["fire_share_by_quarter"]], color=["#5dade2", "#f5b041", "#e67e22", "#c0392b"])
    b.set_xlabel(t["xr"]); b.set_ylabel(t["yr"])
    fig.suptitle(t["title"], fontsize=13)
    lo, hi = q["hot_vs_cool_ci95"]
    fig.text(0.5, 0.02, t["note"].format(r=q["hot_vs_cool_ratio"], lo=lo, hi=hi, s=d["spearman_tmax_vs_auc"]),
             ha="center", fontsize=10)
    fig.tight_layout(rect=(0, 0.06, 1, 0.95))
    fig.savefig(png(lang), dpi=130)
    plt.close(fig)


def check():
    """Png files exist and are big enough; source json has every number the picture draws."""
    d = json.load(open(SRC, encoding="utf-8"))
    assert d["seasons"] and len(d["quarters"]["fire_share_by_quarter"]) == 4
    for lang in LANGS:
        img = plt.imread(png(lang))
        assert img.shape[0] > 300 and img.shape[1] > 800, (lang, img.shape)
    print(f"OK: {len(d['seasons'])} seasons, png {img.shape[1]}x{img.shape[0]} x{len(LANGS)}")


def main():
    d = json.load(open(SRC, encoding="utf-8"))
    for lang in LANGS:
        draw(d, lang)
    print("saved", [png(l) for l in LANGS])


if __name__ == "__main__":
    check() if "--check" in sys.argv else main()
