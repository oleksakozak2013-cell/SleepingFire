"""PHONE VERSIONS OF THE ABOUT-PAGE PICTURES (English summary for the GENIUS final)
What: the wide jury pictures (what AUC means, what lift means, which feature matters most,
  night humidity) are unreadable on a 390 px phone: three panels side by side, 7-point text.
  This draws the same numbers again as tall pictures, one panel under another, with big
  text, in English and Ukrainian. The About page shows them on screens up to 600 px wide.
  7 inch wide at 150 dpi = 1050 px; on a phone the picture is ~350 px wide, so 1 pt of text
  is ~0.5 px and the smallest text here (fontsize 26) is ~13-14 px.
Input:  results/calibration.json, results/lift_boot.csv, results/feat_importance.csv,
        results/night_rh.json, results/accuracy_table.csv, results/firms_flip_fig.json (the files the wide pictures are
        drawn from; nothing is trained)
Output: results/phone/{auc,lift,importance,night_rh,accuracy,firms_flip}_{en,uk}.png
Run:    python backend/figures/phone_figs.py
        python backend/figures/phone_figs.py --check   (all 12 pictures exist, tall, 1050 px wide)

Телефонні версії картинок сторінки «Про проєкт»: панелі одна під одною, великий текст, en і uk.
"""
import json
import os
import sys
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import FancyBboxPatch

from sleeping_fire import paths

OUT = paths.RESULTS / "phone"
LANGS = ("en", "uk")
W = 7            # inches; x 150 dpi = 1050 px
FS = 26          # base font size
FIRE, QUIET, GOOD, BAD = "#e4572e", "#9aa5b1", "#2e9e5b", "#c0392b"
ZONE, PLAIN = "#f4a259", "#e6e9ed"

T = {
    "en": dict(
        auc_t="What does AUC {a} mean?",
        auc_s="Pairs of squares: one BURNED, one did NOT. Model: which is more dangerous?",
        right="right", wrong="wrong", fire="fire",
        auc_r="The model picked the burned square in {r} of 10 pairs → AUC ≈ {v}",
        auc_n="0.5 = coin flip · 1.0 = always right · black frame = the model's pick",
        auc_d="Tested on regions it never saw: any fire {f}, sleeping fire {h}",
        lift_t="What does lift ×{l} mean?",
        lift_lines=["Western US as 100 squares.",
                    "Orange = risk zone ×2: {n} squares ({a} of the land).",
                    "Red dots = 20 real lightning fires (scaled from {f}).",
                    "Zones painted at random would hold ~{rnd} of 20 fires.",
                    "Our zones hold {fin} of 20 ({fs})."],
        lift_eq="Lift = {fs} / {a} = ×{l}",
        lift_ci="95% interval (1000 resamples of storm days): ×{lo} – ×{hi}. ×1 = no better than random.",
        imp_t="What matters most?",
        imp_any="Any lightning fire", imp_hold="Sleeping fire",
        imp_x="AUC drop when this sign is shuffled (region the model never saw)",
        rh_t="Night humidity: added only if the whole line is right of 0 everywhere",
        rh_x="change of sleeping-fire AUC",
        rh_v_no="Not right of 0 everywhere → the model does NOT use it",
        rh_v_yes="Right of 0 everywhere → added",
    ),
    "uk": dict(
        auc_t="Що означає AUC {a}?",
        auc_s="Пари квадратів: один ЗГОРІВ, другий НІ. Модель: який небезпечніший?",
        right="так", wrong="ні", fire="вогонь",
        auc_r="Модель вибрала той, що згорів, у {r} парах із 10 → AUC ≈ {v}",
        auc_n="0,5 — як монетка · 1,0 — завжди влучно · чорна рамка — вибір моделі",
        auc_d="Перевірено на регіонах, яких модель не бачила: будь-яка пожежа {f}, спляча {h}",
        lift_t="Що означає підсилення ×{l}?",
        lift_lines=["Захід США — це 100 квадратів.",
                    "Помаранчеві — зона ризику ×2: {n} квадратів ({a} землі).",
                    "Червоні точки — 20 справжніх пожеж від блискавок (у масштабі з {f}).",
                    "Якби зони малювали навмання, в них було б ~{rnd} пожеж із 20.",
                    "У наших зонах — {fin} із 20 ({fs})."],
        lift_eq="Підсилення = {fs} / {a} = ×{l}",
        lift_ci="95% інтервал (1000 перевибірок грозових днів): ×{lo} – ×{hi}. ×1 — не краще за випадок.",
        imp_t="Що найважливіше?",
        imp_any="Будь-яка пожежа від блискавки", imp_hold="Спляча пожежа",
        imp_x="на скільки падає AUC, якщо цю ознаку перемішати (регіон, якого модель не бачила)",
        rh_t="Нічна вологість: додаємо, лише якщо вся лінія праворуч від 0 скрізь",
        rh_x="зміна AUC сплячої пожежі",
        rh_v_no="Не скрізь праворуч від 0 → модель її НЕ використовує",
        rh_v_yes="Скрізь праворуч від 0 → додано",
    ),
}


def wrap(s, width):
    return "\n".join(textwrap.wrap(s, width))


def dec(x, lang, nd=2):
    s = f"{x:.{nd}f}"
    return s.replace(".", ",") if lang == "uk" else s


def pct(x, lang):
    return f"{100 * x:.0f}%" if lang == "en" else f"{100 * x:.0f} %"


def save(fig, name, lang):
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(OUT / f"{name}_{lang}.png", dpi=150, facecolor="white")
    plt.close(fig)


# ---------- what AUC means: 10 pairs in two rows of five ----------

def auc_fig(lang):
    from figures.explain_auc import read_auc
    t = T[lang]
    fire, hold = read_auc()
    right = int(round(fire * 10))
    fig, ax = plt.subplots(figsize=(W, 11.3))
    ax.set_xlim(0, 7); ax.set_ylim(-4.0, 7.6); ax.axis("off")
    ax.text(3.5, 7.2, t["auc_t"].format(a=dec(fire, lang)), ha="center", fontsize=FS + 6, fontweight="bold")
    ax.text(3.5, 6.75, wrap(t["auc_s"], 34), ha="center", va="top", fontsize=FS - 4)
    for i in range(10):
        row, col = divmod(i, 5)
        x, base = 0.35 + col * 1.35, 3.2 - row * 3.0
        top = i % 2 == 0
        yb, yq = (base + 1.0, base) if top else (base, base + 1.0)
        for y, c, lab in ((yb, FIRE, t["fire"]), (yq, QUIET, "")):
            ax.add_patch(FancyBboxPatch((x, y), 0.9, 0.9, boxstyle="round,pad=0.02,rounding_size=0.12", fc=c, ec="white", lw=2))
            ax.text(x + 0.45, y + 0.45, lab, ha="center", va="center", fontsize=FS - 15, color="white", fontweight="bold")
        ok = i < right
        yp = yb if ok else yq
        ax.add_patch(FancyBboxPatch((x - 0.07, yp - 0.07), 1.04, 1.04, boxstyle="round,pad=0.02,rounding_size=0.14",
                                    fc="none", ec="black", lw=4))
        ax.text(x + 0.45, base - 0.45, t["right"] if ok else t["wrong"], ha="center", fontsize=FS - 6,
                color=GOOD if ok else BAD, fontweight="bold")
    ax.text(3.5, -1.1, wrap(t["auc_r"].format(r=right, v=dec(right / 10, lang, 1)), 30), ha="center", va="top",
            fontsize=FS - 2, fontweight="bold")
    ax.text(3.5, -2.75, wrap(t["auc_n"], 40), ha="center", va="top", fontsize=FS - 8, color="#555")
    ax.text(3.5, -3.45, wrap(t["auc_d"].format(f=dec(fire, lang, 3), h=dec(hold, lang, 3)), 44), ha="center", va="top",
            fontsize=FS - 10, color="#555")
    fig.tight_layout()
    save(fig, "auc", lang)


# ---------- what lift means: the 10 x 10 grid on top, the sums below ----------

def lift_fig(lang):
    from figures.explain_lift import read_lift, N_FIRES
    t = T[lang]
    area, lift, lo, hi, fires = read_lift()
    n_zone = max(1, round(area * 100))
    fire_share = min(1.0, area * lift)
    fires_in = round(fire_share * N_FIRES)
    zone = [(r, c) for r in range(2, 10) for c in range(2, 10)][:0]
    for start in ((2, 2), (6, 6)):                      # two clusters, like a real map
        for k in range(9):
            if len(zone) < n_zone:
                zone.append((start[0] + k // 3, start[1] + k % 3))
    for r in range(10):
        for c in range(10):
            if len(zone) < n_zone and (r, c) not in zone:
                zone.append((r, c))
    zs = set(zone)
    plain = [(r, c) for r in range(10) for c in range(10) if (r, c) not in zs]
    dots = [zone[i * len(zone) // max(1, fires_in)] for i in range(fires_in)]
    dots += [plain[(i * 37 + 5) % len(plain)] for i in range(N_FIRES - fires_in)]
    fig = plt.figure(figsize=(W, 15.5))
    ax = fig.add_axes([0.1, 0.5, 0.8, 0.42]); ax.set_xlim(-0.1, 10); ax.set_ylim(-0.1, 10)
    ax.set_aspect("equal"); ax.axis("off")
    for r in range(10):
        for c in range(10):
            ax.add_patch(FancyBboxPatch((c, 9 - r), 0.86, 0.86, boxstyle="round,pad=0,rounding_size=0.12",
                                        fc=ZONE if (r, c) in zs else PLAIN, ec="white"))
    for r, c in dots:
        ax.plot(c + 0.43, 9 - r + 0.43, "o", ms=16, color=FIRE, mec="white", mew=2)
    fig.text(0.5, 0.975, wrap(t["lift_t"].format(l=dec(lift, lang, 1)), 24), ha="center", va="top", fontsize=FS + 4, fontweight="bold")
    vals = dict(n=n_zone, a=pct(area, lang), f=fires, rnd=round(area * N_FIRES), fin=fires_in, fs=pct(fire_share, lang))
    y = 0.47
    for line in t["lift_lines"]:
        s = wrap(line.format(**vals), 32)
        fig.text(0.06, y, s, va="top", fontsize=FS - 4)
        y -= 0.028 * (s.count("\n") + 1) + 0.01
    fig.text(0.06, y - 0.01, t["lift_eq"].format(fs=pct(fire_share, lang), a=pct(area, lang), l=dec(lift, lang, 1)),
             va="top", fontsize=FS - 2, fontweight="bold")
    fig.text(0.06, y - 0.06, wrap(t["lift_ci"].format(lo=dec(lo, lang, 1), hi=dec(hi, lang, 1)), 40), va="top",
             fontsize=FS - 8, color="#555")
    save(fig, "lift", lang)


# ---------- which feature matters most: two bar charts one under another ----------

def importance_fig(lang):
    from sleeping_fire.site.texts import IMP_NAMES
    t = T[lang]
    df = pd.read_csv(paths.RESULTS / "feat_importance.csv")
    i = 0 if lang == "en" else 1
    fig, axes = plt.subplots(2, 1, figsize=(W, 15))
    for ax, target, title in zip(axes, ("fire", "holdover"), (t["imp_any"], t["imp_hold"])):
        s = df[df["target"] == target].sort_values("auc_drop_mean")
        names = [wrap(IMP_NAMES.get(f, (f, f))[i], 18) for f in s["feature"]]
        ax.barh(names, s["auc_drop_mean"], color=["#c0392b" if v > 0 else "#95a5a6" for v in s["auc_drop_mean"]])
        ax.axvline(0, color="#333", lw=1)
        ax.set_title(wrap(title, 24), fontsize=FS - 2, fontweight="bold")
        ax.tick_params(axis="y", labelsize=FS - 8)
        ax.tick_params(axis="x", labelsize=FS - 10)
    axes[1].set_xlabel(wrap(t["imp_x"], 34), fontsize=FS - 8)
    fig.suptitle(t["imp_t"], fontsize=FS + 6, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    save(fig, "importance", lang)


# ---------- night humidity: three checks one under another ----------

def night_rh_fig(lang):
    from figures.night_rh_fig import TEXT, COLORS, PANELS, WINDOWS
    t, tt = T[lang], TEXT[lang]
    d = json.load(open(paths.RESULTS / "night_rh.json", encoding="utf-8"))
    rows = d["rows"]
    heights = [len({r["region"] for r in rows if r["panel"] == p}) + 0.8 for p in PANELS]
    fig, axes = plt.subplots(3, 1, figsize=(W, 5 + 1.3 * sum(heights)), sharex=True,
                             gridspec_kw=dict(height_ratios=heights))
    for ax, panel in zip(axes, PANELS):
        sub = [r for r in rows if r["panel"] == panel]
        regions = list(dict.fromkeys(r["region"] for r in sub))
        for k, reg in enumerate(regions):
            for j, w in enumerate(WINDOWS):
                r = next(x for x in sub if x["region"] == reg and x["window"] == w)
                y = k + (j - 1) * 0.25
                ax.plot([r["lo"], r["hi"]], [y, y], color=COLORS[w], lw=5)
                ax.plot(r["diff"], y, "o", color=COLORS[w], ms=11, markeredgecolor="black", markeredgewidth=1)
        ax.axvline(0, color="black", lw=1.5)
        ax.set_yticks(range(len(regions)))
        pos = {r["region"]: r["positives"] for r in sub}
        ax.set_yticklabels([f"{tt['regions'].get(g, g)}\n({pos[g]} {tt['sleeping']})" for g in regions], fontsize=FS - 8)
        ax.invert_yaxis()
        ax.set_title(tt["panels"][panel], fontsize=FS - 6, fontweight="bold")
        ax.tick_params(axis="x", labelsize=FS - 10)
        ax.grid(axis="x", alpha=0.3)
    axes[-1].set_xlabel(t["rh_x"], fontsize=FS - 6)
    kept = any(d["verdict"].values())
    handles = [plt.Line2D([], [], color=c, lw=5, label=tt["windows"][w]) for w, c in COLORS.items()]
    fig.legend(handles=handles, loc="lower center", ncol=1, frameon=False, fontsize=FS - 8)
    fig.suptitle(wrap(t["rh_t"], 30) + "\n" + wrap(t["rh_v_yes"] if kept else t["rh_v_no"], 30), fontsize=FS - 2,
                 fontweight="bold")
    fig.tight_layout(rect=(0, 0.09, 1, 0.88))
    save(fig, "night_rh", lang)


# ---------- accuracy forest: fire on top, sleeping fire under it (SVIT-102) ----------

def accuracy_fig(lang):
    """Same rows and numbers as figures/accuracy_fig.py (accuracy_table.csv only), one column."""
    from figures.accuracy_fig import collect, NAMES, TEXT, FIRE, SLEEP, GREY
    t, names = TEXT[lang], NAMES[lang]
    rows = collect()
    fig, axes = plt.subplots(2, 1, figsize=(W, 4.5 + 1.1 * len(rows)), sharey=True)
    for ax, key, colour, title in ((axes[0], "fire", FIRE, t["fire"]), (axes[1], "sleeping", SLEEP, t["sleep"])):
        for i, r in enumerate(rows):
            c = colour if r["in_training"] else GREY
            ax.plot([r[f"{key}_lo"], r[f"{key}_hi"]], [i, i], color=c, lw=5)
            ax.plot(r[f"{key}_auc"], i, "o", color=c, ms=11, markeredgecolor="black", markeredgewidth=1)
            ax.text(r[f"{key}_hi"] + 0.008, i, dec(r[f"{key}_auc"], lang), va="center", fontsize=FS - 12)
        ax.axvline(0.6, color="black", lw=2, ls="--")
        ax.axvline(0.5, color=GREY, lw=2, ls=":")
        ax.set_xlim(0.44, 0.96)
        ax.set_title(wrap(title, 22), fontsize=FS - 4, fontweight="bold")
        ax.tick_params(axis="x", labelsize=FS - 10)
        ax.grid(axis="x", alpha=0.3)
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([wrap(names.get(r["region"], r["region"]), 14) + ("" if r["in_training"] else " *")
                            for r in rows], fontsize=FS - 12)
        ax.tick_params(axis="y", labelleft=True)
    axes[0].invert_yaxis()
    handles = [plt.Line2D([], [], color="black", ls="--", lw=2, label=t["bar"]),
               plt.Line2D([], [], color=GREY, ls=":", lw=2, label=t["coin"]),
               plt.Line2D([], [], color=GREY, lw=5, label="* " + t["out"])]
    fig.legend(handles=handles, loc="lower center", ncol=1, frameon=False, fontsize=FS - 8)
    fig.suptitle(wrap(t["title"], 30), fontsize=FS - 2, fontweight="bold")
    fig.tight_layout(rect=(0, 0.07, 1, 0.94))
    save(fig, "accuracy", lang)


# ---------- why the Gran Chaco is "not checked": 5 features flip (SVIT-107) ----------

def firms_flip_fig(lang):
    """Same numbers as figures/firms_flip.py (results/firms_flip_fig.json only), bars lying
    down from the 0.5 coin line, one feature under another."""
    from figures.firms_flip import TEXT, COLORS, REGIONS
    t = TEXT[lang]
    rows = json.load(open(paths.RESULTS / "firms_flip_fig.json", encoding="utf-8"))["rows"]
    feats = list(dict.fromkeys(r["feature"] for r in rows))
    fig, ax = plt.subplots(figsize=(W, 4.5 + 1.9 * len(feats)))
    h = 0.38
    for i, feat in enumerate(feats):
        for j, reg in enumerate(REGIONS):
            r = next(x for x in rows if x["feature"] == feat and x["region"] == reg)
            y = i + (j - 0.5) * h
            ax.barh(y, r["auc"] - 0.5, h * 0.9, left=0.5, color=COLORS[reg])
            ax.plot([r["lo"], r["hi"]], [y, y], color="black", lw=2)
            right = r["auc"] >= 0.5
            x = r["hi"] + 0.01 if right else r["lo"] - 0.01
            ax.text(x, y, dec(r["auc"], lang), va="center", ha="left" if right else "right", fontsize=FS - 10)
    ax.axvline(0.5, color="#C53030", ls="--", lw=2)
    ax.set_yticks(range(len(feats)))
    ax.set_yticklabels([wrap(t["feats"][f], 12) for f in feats], fontsize=FS - 10)
    ax.invert_yaxis()
    ax.set_xlim(0.1, 0.9)
    ax.tick_params(axis="x", labelsize=FS - 10)
    ax.set_xlabel(wrap(t["ylabel"] + " · " + t["coin"], 34), fontsize=FS - 8)
    ax.grid(axis="x", alpha=0.3)
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLORS[g], label=wrap(t["regions"][g], 30)) for g in REGIONS]
    fig.legend(handles=handles, loc="lower center", ncol=1, frameon=False, fontsize=FS - 8)
    fig.suptitle(wrap(t["title"].replace("\n", " "), 30), fontsize=FS - 4, fontweight="bold")
    fig.tight_layout(rect=(0, 0.1, 1, 0.85))
    save(fig, "firms_flip", lang)


DRAW = {"auc": auc_fig, "lift": lift_fig, "importance": importance_fig, "night_rh": night_rh_fig,
        "accuracy": accuracy_fig, "firms_flip": firms_flip_fig}


def check():
    for name in DRAW:
        for lang in LANGS:
            img = plt.imread(OUT / f"{name}_{lang}.png")
            assert img.shape[1] == W * 150 and img.shape[0] > img.shape[1], (name, lang, img.shape)
    print(f"OK: {len(DRAW) * len(LANGS)} phone pictures, {W * 150} px wide, taller than wide")


def main():
    if "--check" in sys.argv:
        check()
        return
    for name, draw in DRAW.items():
        for lang in LANGS:
            draw(lang)
            print("saved", OUT / f"{name}_{lang}.png")


if __name__ == "__main__":
    main()
