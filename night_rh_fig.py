"""Picture for the jury: does night humidity help find sleeping fires?

Three checks of the night relative humidity feature, each as the change of the
sleeping-fire AUC with a paired 95% bootstrap interval:
  1) leave-one-region-out (train on other regions, test on this one),
  2) strict time split (train on early days, test on later days),
  3) another month (train on July, test on west USA, August 2024).
Rule: the feature is added only if the whole interval is above 0 everywhere.

Input:  results/rh_night_check.csv, results/rh_night_aug.json (no other data)
Output: results/night_rh_en.png, results/night_rh_uk.png,
        results/night_rh.json (the exact numbers drawn)
Run:    python night_rh_fig.py           (draw both languages)
        python night_rh_fig.py --lang uk (draw one language)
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
LANGS = ("en", "uk")


def png(lang):
    return os.path.join("results", f"night_rh_{lang}.png")


OUT = os.path.join("results", "night_rh.json")

WINDOWS = ("n0_6_3d", "n22_6_3d", "n0_6_1d")
COLORS = {"n0_6_3d": "#4FD1FF", "n22_6_3d": "#FF7A1A", "n0_6_1d": "#B794F4"}
PANELS = ("loro", "strict_time", "aug")
TEXT = {
    "en": dict(
        windows={"n0_6_3d": "00–06 h, 3 nights", "n22_6_3d": "22–06 h, 3 nights",
                 "n0_6_1d": "00–06 h, 1 night"},
        regions={"west": "Western US", "canada": "Canada", "canada_east": "Eastern Canada",
                 "east_us": "Eastern US", "west_aug": "Western US, August"},
        panels={"loro": "1. Leave one region out", "strict_time": "2. Strict time split",
                "aug": "3. Another month"},
        sleeping="sleeping",
        xlabel="change of sleeping-fire AUC with night humidity (dot) and 95% interval (line)",
        title="Night humidity: added only if above 0 everywhere — ",
        kept="added: ", none="not above 0 everywhere, feature NOT added"),
    "uk": dict(
        windows={"n0_6_3d": "00–06 год, 3 доби", "n22_6_3d": "22–06 год, 3 доби",
                 "n0_6_1d": "00–06 год, 1 доба"},
        regions={"west": "Захід США", "canada": "Канада", "canada_east": "Схід Канади",
                 "east_us": "Схід США", "west_aug": "Захід США, серпень"},
        panels={"loro": "1. Залиш-один-регіон", "strict_time": "2. Строгий час",
                "aug": "3. Інший місяць"},
        sleeping="сплячих",
        xlabel="зміна AUC сплячої пожежі з нічною вологістю (точка) і 95% інтервал (лінія)",
        title="Нічна вологість: додаємо, лише якщо вище 0 скрізь — ",
        kept="додано: ", none="ніде не вийшло, ознаку НЕ додано"),
}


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


def draw(rows, lang):
    t = TEXT[lang]
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.2), sharex=True,
                             gridspec_kw=dict(width_ratios=[4, 3, 1.4]))
    for ax, panel in zip(axes, PANELS):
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
        ax.set_yticklabels([f"{t['regions'].get(g, g)}\n({sub[[x['region'] for x in sub].index(g)]['positives']} {t['sleeping']})"
                            for g in regions], fontsize=8)
        ax.invert_yaxis()
        ax.set_title(t["panels"][panel], fontsize=10)
        ax.grid(axis="x", alpha=0.3)
    axes[1].set_xlabel(t["xlabel"])
    handles = [plt.Line2D([], [], color=c, lw=2.4, label=t["windows"][w]) for w, c in COLORS.items()]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9)
    v = verdict(rows)
    kept = [t["windows"][w] for w, ok in v.items() if ok]
    fig.suptitle(t["title"] + (t["kept"] + ", ".join(kept) if kept else t["none"]),
                 fontsize=11)
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(png(lang), dpi=130)
    plt.close(fig)


def check():
    """Numbers in night_rh.json must equal the source files; png must exist and open."""
    saved = json.load(open(OUT, encoding="utf-8"))
    fresh = collect()
    assert saved["rows"] == fresh, "night_rh.json differs from source files"
    assert saved["verdict"] == verdict(fresh)
    for lang in LANGS:
        img = plt.imread(png(lang))
        assert img.shape[0] > 300 and img.shape[1] > 800, (lang, img.shape)
    print(f"OK: {len(fresh)} intervals, png {img.shape[1]}x{img.shape[0]} x{len(LANGS)}, verdict {saved['verdict']}")


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
        sys.exit(0)
    rows = collect()
    langs = [sys.argv[sys.argv.index("--lang") + 1]] if "--lang" in sys.argv else LANGS
    for lang in langs:
        draw(rows, lang)
    json.dump(dict(source=[CSV, AUG], rule="added only if lo > 0 in every check and region",
                   rows=rows, verdict=verdict(rows)),
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", [png(l) for l in langs], OUT, verdict(rows))
