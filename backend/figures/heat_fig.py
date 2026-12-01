"""Picture for the jury (GENIUS theme "heat and forest fires"): what heat does to lightning fires.

Left:  every database season — median day maximum temperature after the storm (x) and the
       leave-one-region-out fire AUC with its 95% interval (y).
Middle: fire share in four groups of cells, from the coolest to the hottest quarter after the
       storm (quarters counted inside each region).
Right: the same hot/cool ratio inside each elevation third (СВІТ-48): heat is not the only
       thing that differs, the coolest cells are also the highest.
Input:  results/heat_effect.json (made by backend/research/heat_effect.py; no other data)
Output: results/heat_en.png, results/heat_uk.png (wide),
        results/heat_en_phone.png, results/heat_uk_phone.png (three panels one under another, SVIT-50)
Run:    python backend/figures/heat_fig.py           (draw both languages)
        python backend/figures/heat_fig.py --check   (png exist, numbers come from the json)
"""
import json
import os
import sys
import textwrap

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
               note="Hottest quarter: {r}× the fires of the coolest [{lo}–{hi}]. Rank correlation heat vs AUC: {s}.",
               xe="Elevation third (inside each region)", ye="Hottest vs coolest quarter, × fires",
               bands=["low", "middle", "high"],
               ne="In the lowlands heat changes nothing ({low}×): part of\n'fewer fires in heat' is mountains, not heat."),
    "uk": dict(title="Спека й пожежі від блискавок: що кажуть наші дані",
               xl="Медіана денного максимуму після грози, °C", yl="AUC пожежі в небаченому регіоні",
               xr="Чверть клітинок за спекою після грози (всередині регіону)",
               yr="Частка клітинок із пожежею від блискавки, %", q=["найхолодніша", "2", "3", "найспекотніша"],
               note="Найспекотніша чверть: {r}× пожеж найхолоднішої [{lo}–{hi}]. Рангова кореляція спеки й AUC: {s}.",
               xe="Третина висоти (всередині регіону)", ye="Найспекотніша проти найхолоднішої, × пожеж",
               bands=["низини", "середина", "гори"],
               ne="У низинах спека нічого не міняє ({low}×): частина\n«менше пожеж у спеку» — це гори, не спека."),
}


def png(lang, phone=False):
    return os.path.join(paths.RESULTS, f"heat_{lang}{'_phone' if phone else ''}.png")


def panel_seasons(a, d, t, fs):
    for s in d["seasons"]:
        lo, hi = s["auc_fire_ci95"]
        a.errorbar(s["tmax_median"], s["auc_fire"], yerr=[[s["auc_fire"] - lo], [hi - s["auc_fire"]]],
                   fmt="o", color="#c0392b", capsize=3)
        a.annotate(s["region"], (s["tmax_median"], s["auc_fire"]), xytext=(4, 4),
                   textcoords="offset points", fontsize=fs - 1)
    a.axhline(0.5, color="grey", ls=":", lw=1)
    a.set_xlabel(t["xl"], fontsize=fs); a.set_ylabel(t["yl"], fontsize=fs)


def panel_quarters(b, d, t, fs):
    q = d["quarters"]
    b.bar(t["q"], [100 * v for v in q["fire_share_by_quarter"]], color=["#5dade2", "#f5b041", "#e67e22", "#c0392b"])
    b.set_xlabel(t["xr"], fontsize=fs); b.set_ylabel(t["yr"], fontsize=fs)
    b.tick_params(axis="x", labelsize=fs - 1)


def panel_elevation(c, d, t, fs):
    band = d["confounders"]["inside_elevation_band"]
    keys = ("low", "mid", "high")
    r = [band[k]["ratio"] for k in keys]
    err = [[v - band[k]["ci95"][0] for k, v in zip(keys, r)], [band[k]["ci95"][1] - v for k, v in zip(keys, r)]]
    c.bar(t["bands"], r, yerr=err, capsize=5, color=["#58d68d", "#f5b041", "#a04000"])
    c.axhline(1.0, color="grey", ls=":", lw=1)
    for i, v in enumerate(r):
        c.annotate(f"{v}×", (i, v), xytext=(8, 3), textcoords="offset points", fontsize=fs)
    c.set_xlabel(t["xe"], fontsize=fs); c.set_ylabel(t["ye"], fontsize=fs)
    c.text(0.5, 0.97, t["ne"].format(low=band["low"]["ratio"]), transform=c.transAxes, ha="center", va="top",
           fontsize=fs, bbox=dict(boxstyle="round", fc="white", ec="#bbb"))
    c.set_ylim(0, max(band[k]["ci95"][1] for k in keys) * 1.45)


def note(d, t):
    q = d["quarters"]
    lo, hi = q["hot_vs_cool_ci95"]
    return t["note"].format(r=q["hot_vs_cool_ratio"], lo=lo, hi=hi, s=d["spearman_tmax_vs_auc"])


def draw(d, lang):
    """Wide picture: three panels side by side (README, About page on a computer)."""
    t = TEXT[lang]
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(17, 5.6))
    panel_seasons(a, d, t, 9); panel_quarters(b, d, t, 9); panel_elevation(c, d, t, 9)
    fig.suptitle(t["title"], fontsize=13)
    fig.text(0.5, 0.02, note(d, t), ha="center", fontsize=10)
    fig.tight_layout(rect=(0, 0.06, 1, 0.95))
    fig.savefig(png(lang), dpi=130)
    plt.close(fig)


def draw_phone(d, lang):
    """Tall picture for a 375 px phone: the same three panels one under another, bigger text.
    7 x 18 inch at 150 dpi = 1050 px wide; shown ~343 px wide on a 375 px screen, 1 pt of text
    is ~0.68 px there, so the smallest text (fontsize 22) is ~15 px. Long labels are wrapped."""
    t = dict(TEXT[lang])
    for k, width in (("xl", 30), ("xr", 30), ("xe", 30), ("yl", 24), ("yr", 24), ("ye", 24), ("ne", 30)):
        t[k] = wrap(t[k].replace("\n", " "), width)
    fs = 26
    fig, axes = plt.subplots(3, 1, figsize=(7, 18))
    panel_seasons(axes[0], d, t, fs); panel_quarters(axes[1], d, t, fs); panel_elevation(axes[2], d, t, fs)
    for ax in axes:
        ax.tick_params(labelsize=fs - 4)
    axes[1].tick_params(axis="x", labelsize=fs - 4, rotation=20)
    fig.suptitle(t["title"].replace(": ", ":\n"), fontsize=fs + 2)
    fig.text(0.5, 0.01, wrap(note(d, t), 34), ha="center", fontsize=fs - 4)
    fig.tight_layout(rect=(0.02, 0.06, 1, 0.95))
    fig.savefig(png(lang, phone=True), dpi=150)
    plt.close(fig)


def wrap(text, width):
    return "\n".join(textwrap.wrap(text, width))


def check():
    """Png files exist and are big enough; source json has every number the picture draws."""
    d = json.load(open(SRC, encoding="utf-8"))
    assert d["seasons"] and len(d["quarters"]["fire_share_by_quarter"]) == 4
    assert set(d["confounders"]["inside_elevation_band"]) == {"low", "mid", "high"}
    for lang in LANGS:
        img = plt.imread(png(lang))
        assert img.shape[0] > 300 and img.shape[1] > 1500, (lang, img.shape)
        tall = plt.imread(png(lang, phone=True))
        assert tall.shape[1] >= 1000 and tall.shape[0] > tall.shape[1], (lang, "phone", tall.shape)
    print(f"OK: {len(d['seasons'])} seasons, png {img.shape[1]}x{img.shape[0]} x{len(LANGS)}")


def main():
    d = json.load(open(SRC, encoding="utf-8"))
    for lang in LANGS:
        draw(d, lang)
        draw_phone(d, lang)
    print("saved", [png(l, p) for l in LANGS for p in (False, True)])


if __name__ == "__main__":
    check() if "--check" in sys.argv else main()
