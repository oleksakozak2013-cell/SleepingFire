"""STEP 9 - BUILD THE WEBSITE (English summary for the GENIUS final)
What: generates the "Sleeping Fire" site in Python: home, map, about, settings; two
  languages (English, Ukrainian), metric / US units, theme. All data (zones, cells, fires,
  lightning, land) is embedded in the map page, so the site works as plain files, no server.
Input: zones from zones.py, site/data/*
Output: site/web/index.html, map.html, about.html, settings.html
Run: python zones.py && python build_site.py

Крок 9. Сайт «Сплячий вогонь» — генерує Python.

Чотири сторінки: головна, мапа, про проєкт, налаштування. Дві мови (англійська, українська),
одиниці (метричні / американські), тема. Усі дані (зони, клітинки, пожежі, блискавки, суходіл)
вбудовуються в сторінку мапи — сайт працює як набір файлів без сервера (GitHub Pages, claude.ai).

Запуск: python zones.py && python build_site.py  →  site/web/index.html, map.html, about.html, settings.html
"""
import base64, csv, json, os, re
import sys
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")


def uk_plural(n, one, few, many):
    """Ukrainian noun form for a whole number: 1/21 one, 2-4/22-24 few, 0/5-20/25+ many (same rule as plural() in the map)."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


def trains():
    """Рамки «де модель вчилась»: захід США + кожен регіон, для якого вже є клітинки (як у predict.py)."""
    from config import REGIONS, DIRS, glm_box
    return [glm_box(k, v[0]) for k, v in REGIONS.items()
            if k == "west" or os.path.exists(os.path.join(DIRS[k][1], "cells.csv"))]


def thin():
    """Region boxes in the same order zones.py uses (first matching box wins), with the number of
    sleeping fires behind them and whether the x2 lift is proven (lower 95% bound > 1, lift_boot.py).
    The map warns in a zone card when its region is not proven."""
    from config import REGIONS, glm_box
    from zones import ORDER
    f = os.path.join("results", "lift_boot.csv")
    if not os.path.exists(f):
        return []
    import csv
    lb = {row["region"]: row for row in csv.DictReader(open(f, encoding="utf-8")) if row["level"] == "2"}
    out = []
    for r in ORDER:
        row = lb.get("results_" + r)
        if r in REGIONS and row:
            out.append([glm_box(r, REGIONS[r][0]), int(row["fires"]), float(row["lo95"]) > 1])
        elif r in REGIONS:
            out.append([glm_box(r, REGIONS[r][0]), None, True])   # no check yet: other warnings cover it
    return out

IMP_NAMES = {  # feature -> (English, Ukrainian) in plain words
    "rhmin_after": ("dry air after the strike", "сухе повітря після удару"),
    "dry_days": ("dry days before the storm", "сухі дні перед грозою"),
    "relief_m": ("hilly ground", "горбиста місцевість"),
    "rain_storm_mm": ("rain during the storm", "дощ під час грози"),
    "log_energy": ("lightning energy", "енергія блискавок"),
    "wind_after": ("wind after the strike", "вітер після удару"),
    "soil_before": ("soil moisture before the storm", "вологість ґрунту перед грозою"),
    "tmax_after": ("heat after the strike", "спека після удару"),
    "vpd_after": ("air thirst (VPD) after the strike", "спрага повітря (VPD) після удару"),
}


def imp_text():
    """One sentence per language from results/feat_importance.csv (feat_importance.py):
    the 3 features whose shuffling hurts the sleeping-fire AUC most. Never typed by hand."""
    f = os.path.join("results", "feat_importance.csv")
    if not os.path.exists(f):
        return {"en": "", "uk": ""}
    import csv
    rows = sorted((r for r in csv.DictReader(open(f, encoding="utf-8")) if r["target"] == "holdover"),
                  key=lambda r: -float(r["auc_drop_mean"]))[:3]
    if not rows:
        return {"en": "", "uk": ""}
    nm = lambda r, i: IMP_NAMES.get(r["feature"], (r["feature"], r["feature"]))[i]
    d = lambda r, sep: f"{float(r['auc_drop_mean']):.3f}".replace(".", sep)
    top = rows[0]
    return {
        "en": "What matters most? Shuffle one factor inside a region the model never saw and see how much the AUC drops (feat_importance.py): for sleeping fires the biggest drop is " + nm(top, 0) + " (−" + d(top, ".") + "), then " + ", ".join(nm(r, 0) + " (−" + d(r, ".") + ")" for r in rows[1:]) + ".",
        "uk": "Що найважливіше? Перемішуємо один чинник у регіоні, якого модель не бачила, і дивимось, наскільки падає AUC (feat_importance.py): для сплячих пожеж найбільше падіння дає " + nm(top, 1) + " (−" + d(top, ",") + "), далі " + ", ".join(nm(r, 1) + " (−" + d(r, ",") + ")" for r in rows[1:]) + ".",
    }


import requests

OUT = os.path.join("site", "web")
D = os.path.join("site", "data")
REGION = (-130.0, 31.0, -103.0, 55.0)
MLGL = "https://cdn.jsdelivr.net/npm/maplibre-gl@4.7.1/dist/"


def load(name, default=None):
    p = os.path.join(D, name)
    return json.load(open(p)) if os.path.exists(p) else default


def ml_css():
    """claude.ai не пускає чужі стилі — стиль MapLibre вбудовуємо (і кешуємо)."""
    f = os.path.join("cache", "maplibre-gl-4.7.1.css")
    if not os.path.exists(f):
        os.makedirs("cache", exist_ok=True)
        open(f, "w", encoding="utf-8").write(requests.get(MLGL + "maplibre-gl.css", timeout=60).text)
    css = open(f, encoding="utf-8").read()
    return re.sub(r"url\(images/[^)]*\)", "none", css)


def ml_js():
    """MapLibre code inlined (and cached): on a weak phone the CDN fetch took ~1.5 s of the first view."""
    f = os.path.join("cache", "maplibre-gl-4.7.1.js")
    if not os.path.exists(f):
        os.makedirs("cache", exist_ok=True)
        open(f, "w", encoding="utf-8").write(requests.get(MLGL + "maplibre-gl.js", timeout=60).text)
    js = open(f, encoding="utf-8").read()
    js = re.sub(r"//# sourceMappingURL=\S*", "", js)
    return js.replace("</script", "<\\/script")


def basemap():
    """Суходіл і кордони штатів (Natural Earth) — без чужих тайлів, тільки наш регіон, округлено до ~100 м."""
    W, S, E, N = REGION
    def near(ring):
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        return max(xs) > W - 3 and min(xs) < E + 3 and max(ys) > S - 3 and min(ys) < N + 3
    def rnd(c):
        return [round(c[0], 3), round(c[1], 3)] if isinstance(c[0], (int, float)) else [rnd(x) for x in c]
    land, lines = [], []
    for f in json.load(open("data/ne_50m_admin_0_countries.geojson", encoding="utf-8"))["features"]:
        g = f["geometry"]
        for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
            if near(poly[0]):
                land.append(rnd(poly))
            else:                               # решта світу — грубіше (0,1°), щоб сторінка була легкою
                rings = []
                for ring in poly:
                    r = []
                    for x, y in ring:
                        p = [round(x, 1), round(y, 1)]
                        if not r or p != r[-1]:
                            r.append(p)
                    if len(r) >= 4:
                        rings.append(r)
                if rings:
                    land.append(rings)
    for f in json.load(open("data/ne_50m_admin_1_states_provinces_lines.geojson", encoding="utf-8"))["features"]:
        g = f["geometry"]
        for ln in (g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]):
            if near(ln):
                lines.append(rnd(ln))
    return {"land": [[pack(r) for r in poly] for poly in land], "lines": [pack(ln) for ln in lines]}


def pack(ring):
    """Shrink one ring for the page: [step, x0, y0, dx1, dy1, ...] as integers.
    Units are 0.001 deg * step (step 1 near our region, 100 for the coarse rest of the world);
    each point after the first is stored as the difference from the previous one.
    The map unpacks it back in JS (unpack in MAP_JS). Same look, about half the bytes."""
    step = 100 if all(abs(c * 10 - round(c * 10)) < 1e-6 for p in ring for c in p) else 1
    out, px, py = [step], 0, 0
    for x, y in ring:
        ix, iy = round(x * 1000 / step), round(y * 1000 / step)
        out += [ix - px, iy - py]
        px, py = ix, iy
    return out


def strict_text():
    """One sentence per language: the strictest check from results/time_split.json["strict"] (time_split.py).
    Trained without the region AND without the test days; western US range plus the weakest sleeping-fire AUC
    among regions with at least 10 test sleeping fires. Numbers are read from the file, never typed by hand."""
    f = os.path.join("results", "time_split.json")
    if not os.path.exists(f):
        return {"en": "", "uk": ""}
    strict = json.load(open(f, encoding="utf-8")).get("strict", {})
    west = strict.get("results_west")
    if not west:
        return {"en": "", "uk": ""}
    fa = [v["fire"]["auc"] for v in west.values()]
    ha = [v["holdover"]["auc"] for v in west.values()]
    weak = None  # (auc, test sleeping fires, region)
    for reg, splits in strict.items():
        for v in splits.values():
            h = v["holdover"]
            if h["test_fires"] >= 10 and h["auc"] == h["auc"] and (weak is None or h["auc"] < weak[0]):
                weak = (h["auc"], h["test_fires"], reg)
    rng = lambda xs, sep: f"{min(xs):.2f}–{max(xs):.2f}".replace(".", sep)
    names = {"results_west": ("the western US", "на заході США"), "results_canada": ("western Canada", "на заході Канади"),
             "results_canada_east": ("eastern Canada", "на сході Канади"), "results_east_us": ("the eastern US", "на сході США")}
    en = (f"Strictest check (time_split.py): the model never saw the western US <i>and</i> never saw the test days — "
          f"it still reaches AUC {rng(fa, '.')} for any fire and {rng(ha, '.')} for sleeping fires there.")
    uk = (f"Найсуворіша перевірка (time_split.py): модель не бачила ні заходу США, ні днів, на яких її перевіряють, — "
          f"і все одно має там AUC {rng(fa, ',')} для будь-якої пожежі та {rng(ha, ',')} для сплячої.")
    if weak and weak[2] != "results_west":
        n_en, n_uk = names.get(weak[2], (weak[2], weak[2]))
        en += f" Weakest: sleeping fires in {n_en}, AUC {weak[0]:.2f} ({weak[1]} fires) — only a little better than chance (0.5)."
        uk += (f" Найслабше: сплячі {n_uk}, AUC {weak[0]:.2f} ({weak[1]} {uk_plural(weak[1], 'пожежа', 'пожежі', 'пожеж')}) — лише трохи краще за випадок (0,5).").replace("AUC 0.", "AUC 0,")
    return {"en": en, "uk": uk}


def day_auc_text():
    """One sentence per language: AUC range for each storm day in the western US (results/day_auc.csv)."""
    import csv
    rows = list(csv.DictReader(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "day_auc.csv"), encoding="utf-8")))
    def rng(target, sep):
        v = sorted(float(r["auc"]) for r in rows if r["target"] == target)
        f = lambda x: f"{x:.3f}".replace(".", sep)
        med = v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2
        return f(v[0]), f(v[-1]), f(med), len(v)
    flo, fhi, fmed, n = rng("fire", ".")
    hlo, hhi, _, _ = rng("holdover", ".")
    en = (f"Is it just one lucky day? Checked day by day ({n} storm days, western US, model trained on the other regions): "
          f"AUC for any fire stays between {flo} and {fhi} every day (median {fmed}), for sleeping fires between {hlo} and {hhi} "
          f"(day_auc.py). So the model is not carried by a single day.")
    flo, fhi, fmed, _ = rng("fire", ",")
    hlo, hhi, _, _ = rng("holdover", ",")
    uk = (f"Може, пощастило з одним днем? Перевірили по днях ({n} {uk_plural(n, 'день', 'дні', 'днів')} гроз, захід США, модель навчена на інших регіонах): "
          f"AUC для будь-якої пожежі щодня між {flo} і {fhi} (медіана {fmed}), для сплячої — між {hlo} і {hhi} "
          f"(day_auc.py). Тобто модель не тримається на одному дні.")
    return dict(en=en, uk=uk)


# "Why the risk is here" line on a zone card: predict.why() gives "feature:hi|lo" for the two
# biggest pushes; words follow NAMES in features_fig.py ("hi" = above average, "lo" = below).
# test_why_labels.py checks that every model feature has all four words here.
WHY = {   # feature: (en hi, en lo, uk hi, uk lo)
    "log_energy": ("strong lightning", "weak lightning", "сильна блискавка", "слабка блискавка"),
    "log_flashes": ("many flashes", "few flashes", "багато спалахів", "мало спалахів"),
    "rain_storm_mm": ("rainy storm", "little rain during the storm", "злива під час грози", "мало дощу під час грози"),
    "soil_before": ("damp soil before the storm", "dry soil before the storm", "вологий ґрунт до грози", "сухий ґрунт до грози"),
    "tmax_after": ("heat after the strike", "cool after the strike", "спека після удару", "прохолода після удару"),
    "rhmin_after": ("humid air after the strike", "dry air after the strike", "волого після удару", "сухе повітря після удару"),
    "vpd_after": ("thirsty air (VPD) after the strike", "little air thirst (VPD) after the strike",
                  "спрагле повітря (VPD) після удару", "мала спрага повітря (VPD) після удару"),
    "elev_m": ("high ground", "low ground", "високо над морем", "низина"),
    "relief_m": ("hilly ground", "flat ground", "горбиста місцевість", "рівна місцевість"),
    "dry_days": ("many dry days before the storm", "few dry days before the storm", "багато сухих днів до грози", "мало сухих днів до грози"),
    "wind_after": ("wind after the strike", "calm air after the strike", "вітер після удару", "тиша після удару"),
}


def chance_txt():
    """Live zones against a random pick (caught_chance.py -> results/caught_chance.json), one sentence per language."""
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "caught_chance.json")
    if not os.path.exists(f):
        return None
    r = json.load(open(f, encoding="utf-8"))
    c, day = r["cells"], lambda d: f"{d[8:10]}.{d[5:7]}"
    dec = lambda x: f"{x:.1f}".replace(".", ",")
    period = f"{day(r['since'])}–{day(r['until'])}"
    better = r["better_than_chance"]
    en = (f"Check against chance, {period}: of {c['fires']} struck 10 km squares where NASA later saw fire (any cause), "
          f"<b>{c['in_zones']}</b> were in our zones; a random pick of the same size would get <b>{c['expected']:.1f}</b>. "
          + ("That is more than luck explains." if better else "So the live zones have <b>not</b> yet been shown to beat chance."))
    uk = (f"Перевірка випадком, {period}: квадратів 10 км з ударом, де NASA потім бачила вогонь (з будь-якої причини), — "
          f"{c['fires']}; у наших зонах з них <b>{c['in_zones']}</b>, а випадковий вибір такої ж площі дав би <b>{dec(c['expected'])}</b>. "
          + ("Це більше, ніж пояснює випадок." if better else "Отже, наживо зони поки <b>не</b> довели, що кращі за випадок."))
    return dict(en=en, uk=uk)


def texts(st):
    """Усі написи сайту двома мовами. Цифри — справжні, з stats.json."""
    d = st["demo"]
    lift2, lift4 = d["lift"]["2"], d["lift"]["4"]
    ua = lambda x: f"{x:,}".replace(",", " ").replace(".", ",")
    ts = d["this_storm"]
    c = st.get("caught") or dict(n=0, zones=0, since="", days=0, fast=0)
    sd = c["since"][8:10] + "." + c["since"][5:7] if c["since"] else ""
    en_n = "1 place" if c["n"] == 1 else f"{c['n']} places"
    # AUC numbers come from calib.py (results/calibration.json), never typed by hand.
    cal = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "calibration.json")))
    regs = ["results_west", "results_canada", "results_canada_east"]
    # Headline numbers (western US, July 2024) come from analyze.py (results_west/stats.json).
    here = os.path.dirname(os.path.abspath(__file__))
    ws = json.load(open(os.path.join(here, "results_west", "stats.json")))
    fires_all = sum(sum(1 for _ in open(os.path.join(here, r, "fires_matched.csv"), encoding="utf-8")) - 1 for r in regs)
    num = lambda x, sep: f"{x:,}".replace(",", sep)
    sd_en, sd_uk = num(cal["fire"]["cells"], ","), num(cal["fire"]["cells"], " ")
    med = round(ws["sleep_median_h"])
    def aucs(m, sep):
        f = lambda x: f"{x:.2f}".replace(".", sep)
        return [f"{f(m['auc_by_region'][r])} ({f(m['auc_ci95_by_region'][r][0])}–{f(m['auc_ci95_by_region'][r][1])})" for r in regs], f(m["auc_region_mean"])
    def auc_txt(sep, names, mean_w, sleep_w, simple_w):
        fa, fm = aucs(cal["fire"]["calibrated"], sep)
        ha, hm = aucs(cal["holdover"]["calibrated"], sep)
        sm = f"{cal['holdover']['simple']['auc_region_mean']:.2f}".replace(".", sep)
        return (", ".join(f"{n} {a}" for n, a in zip(names, fa)) + f" ({mean_w} {fm}); {sleep_w}: " +
                " / ".join(ha) + f" ({mean_w} {hm}; {simple_w} {sm})")
    en_auc = auc_txt(".", ["western US", "western Canada", "eastern Canada"], "mean", "sleeping fires",
                     "a simple rule «any-fire chance × share of sleeping fires» gets")
    uk_auc = auc_txt(",", ["захід США", "захід Канади", "схід Канади"], "середня", "спляча",
                     "просте правило «шанс будь-якої × частка сплячих» дає")
    # Brier and the 10-20% bin also come from calibration.json (calib.py), never typed by hand.
    fc, b1020 = cal["fire"]["calibrated"], cal["fire"]["bin_10_20"]
    br = lambda x, sep: f"{x:.5f}".replace(".", sep)
    pc = lambda x, sep: f"{100 * x:.1f}".replace(".", sep)
    lo_bin = fc["bins"][0]  # [mean forecast, share burned, cells] for 0-10%
    top5 = sum(sorted(b1020["top_days"].values(), reverse=True)[:5])
    west_n = b1020["by_region"].get("results_west", [0, 0])[0]
    cal_vals = dict(
        brier=fc["brier"], lazy=cal["fire"]["brier_lazy"], lo_f=lo_bin[0], lo_b=lo_bin[1],
        n=b1020["cells"], west=west_n, days=b1020["days"], top5=round(100 * top5 / b1020["cells"]),
        strikes=b1020["mean_flashes"] / b1020["mean_flashes_all"], dry=round(b1020["mean_dry_days"]),
        dry_all=round(b1020["mean_dry_days_all"]), burned=b1020["burned"], share=b1020["burned"] / b1020["cells"],
        drop_lo=min(v["burned_share"] for v in b1020["drop_one_top_day"].values()),
        drop_hi=max(v["burned_share"] for v in b1020["drop_one_top_day"].values()),
        fc_bin=b1020["forecast"], months=len(b1020["months"]))
    # 14.11: if calib.py found raw fire % more honest than Platt (in >= 3 regions), the map
    # shows raw %, so the about text describes the raw numbers instead of the correction.
    cal_off = None
    if cal["fire"].get("platt_off"):
        rw = cal["fire"]["raw"]
        wins = cal["fire"]["raw_beats_platt_by_region"]
        lo, mid = rw["bins"][0], (rw["bins"][1] if len(rw["bins"]) > 1 else None)
        mid_en = (f" Cells marked 10–20% average {pc(mid[0], '.')}% and burned {pc(mid[1], '.')}% (only {mid[2]} cells, one season)." if mid else "")
        mid_uk = (f" Клітинки «10–20%» у середньому {pc(mid[0], ',')}%, горіли в {pc(mid[1], ',')}% (лише {mid[2]} клітинок, один сезон)." if mid else "")
        cal_off = dict(
            en=(f"<li>Can you trust the percentages? We test them on each region the model never saw. A small correction (Platt scaling) used to adjust them, "
                f"but once the eastern US joined, the raw model was more honest without it in {sum(wins.values())} of {len(wins)} regions (Brier score), so the map shows the raw %. "
                f"Cells marked 0–10% average {pc(lo[0], '.')}% and really burned {pc(lo[1], '.')}% of the time.{mid_en} "
                f"The Brier score ({br(rw['brier'], '.')}) beats always saying the average ({br(cal['fire']['brier_lazy'], '.')}) — a small win, not a big one. "
                f"Read the colours as “where risk is higher”, not as an exact chance.</li>"),
            uk=(f"<li>Чи вірити відсоткам? Ми перевіряємо їх на кожному регіоні, якого модель не бачила. Раніше їх підправляла мала поправка (Platt), "
                f"але після додавання сходу США сира модель без неї чесніша в {sum(wins.values())} з {len(wins)} регіонів (оцінка Браєра), тож мапа показує сирі відсотки. "
                f"Клітинки «0–10%» у середньому {pc(lo[0], ',')}% і справді горіли в {pc(lo[1], ',')}% випадків.{mid_uk} "
                f"Оцінка Браєра ({br(rw['brier'], ',')}) трохи краща, ніж завжди казати середнє ({br(cal['fire']['brier_lazy'], ',')}) — малий виграш, не великий. "
                f"Кольори — це «де ризик вищий», а не точний шанс.</li>"))
        ho = cal.get("holdover", {})
        if ho.get("platt_off"):   # 14.11: same per-region test for the sleeping-fire fix
            hw = ho["raw_beats_platt_by_region"]
            cal_off["en"] = cal_off["en"][:-5] + (f" The same test for sleeping fires: raw wins in {sum(hw.values())} of {len(hw)} regions, so that correction is off too "
                                                  f"(the map's sleeping % comes from the simple model: chance of any fire × share of fires that were sleeping).</li>")
            cal_off["uk"] = cal_off["uk"][:-5] + (f" Та сама перевірка для сплячих пожеж: сира модель краща в {sum(hw.values())} з {len(hw)} регіонів, тож і цю поправку вимкнено "
                                                  f"(спляча на мапі — проста модель: шанс будь-якої пожежі × частка сплячих серед пожеж).</li>")
    # Day-by-day AUC (western US) comes from day_auc.py (results/day_auc.csv), never typed by hand.
    day_txt = day_auc_text()
    strict_txt = strict_text()
    imp_txt = imp_text()
    uk_n = f"{c['n']} " + uk_plural(c["n"], "місці", "місцях", "місцях")
    chance = chance_txt()
    en_lv = (f"Since {sd} we save the risk zones every day. NASA satellites have spotted fire in <b>{en_n}</b> inside our risk zones "
             f"1–12 days after the lightning (fastest: {c['fast']} h). "
             + ("Sightings in the same or touching 10 km squares count as one place. " + chance["en"] if chance else
                f"{c['days']} day{'s' if c['days'] != 1 else ''} of zones collected — too early for a verdict; we'll compare with chance after two weeks."))
    uk_lv = (f"З {sd} ми щодня зберігаємо зони ризику. Супутники NASA помітили вогонь у <b>{uk_n}</b> в наших зонах ризику "
             f"через 1–12 діб після блискавки (найшвидше — за {c['fast']} год). "
             + ("Вогонь у тому самому чи сусідньому квадраті 10 км рахуємо як одне місце. " + chance["uk"] if chance else
                f"Зібрано зон за {c['days']} дн. — для висновку ще рано; через два тижні порівняємо з випадковістю."))
    en = dict(
        lv_t="Caught live", lv=en_lv,
        nav_home="Home", nav_map="Map", nav_about="About", nav_settings="Settings",
        kicker="Student research project · Ukraine · GENIUS Olympiad 2027",
        hero_t="Where lightning is <em>still smouldering</em>",
        hero_s="After a dry thunderstorm, some strikes smoulder in roots and peat for days before a wildfire breaks out. "
               "Sleeping Fire ranks the struck land so crews know <b>where to look first</b>.",
        who_t="Who it is for",
        who1t="Wildfire dispatchers", who1="The morning after dry lightning: where to send the first reconnaissance flight or crew.",
        who2t="Drone and aerial patrols", who2="Flight hours are limited. A ranked list of squares with coordinates and a GPX file for the drone.",
        who3t="Rangers and fire lookouts", who3="Which strike areas to watch for the next 3–5 days, while a sleeping fire can still wake up.",
        scen_t="One concrete morning",
        scen=f"16–17 July 2024, western US: lightning hit {d['cells']:,} land squares of 10 × 10 km. Nobody can check them all. "
             f"Checking only our orange and red zones — about {round(d['cells'] * lift2['area'] / 100):,} squares, {lift2['area']}% of the land — "
             f"would have covered <b>{round(lift2['sleeping'] * ts['sleeping'] / 100)} of the {ts['sleeping']}</b> sleeping fires that broke out in the next 12 days.",
        not_t="What it is not",
        not_="It does not detect fires — satellites and lookouts do that. It ranks <i>where a fire nobody has seen yet is most likely</i>, "
             "so the search starts in the right place. Outside the regions the model learned on, the map marks zones as an untested estimate.",
        cta_map="Open the map", cta_how="How it works",
        proof_t="Tested on a real storm",
        proof=f"On 16–17 July 2024 lightning hit {d['cells']:,} land squares in the western US. "
              f"Our orange and red zones covered only <b>{lift2['area']}%</b> of that land — and caught "
              f"<b>{lift2['sleeping']:.0f}%</b> of the sleeping fires that broke out in the next 12 days "
              f"({round(lift2['sleeping'] * ts['sleeping'] / 100)} of {ts['sleeping']}). "
              f"Red zones alone: {lift4['area']}% of the land, {lift4['sleeping']:.0f}% of sleeping fires.",
        n1v=num(ws["flashes"], ","), n2v=num(ws["fires"], ","), n3v=num(ws["sleeping"], ","), n4v=f"{med} h", n1="lightning flashes analysed", n2="lightning fires", n3="were sleeping fires", n4="median time asleep",
        how_t="How it works",
        s1t="Lightning", s1="Satellites GOES-18 and GOES-19 record every flash over North and South America, every 20 seconds.",
        s2t="Conditions", s2="For each 10 km square: rain during the storm, soil moisture, heat and dry air for the next 3 days, elevation and relief.",
        s3t="Risk zones", s3=f"A model trained on {num(fires_all, ',')} real lightning fires turns this into zones where a strike is most likely still smouldering.",
        why_t="Why it matters",
        why_body="About a third of lightning fires in our data were found more than a day after the storm — on average almost 3 days later. "
            "By then crews have moved on. Knowing where to look first saves search time while the fire is still small.",
        try_t="See it for yourself", try_s="Open the demo storm, tap a zone and compare with the fires that really started.",
        foot="Sleeping Fire · student research project · Python · data: NOAA GOES GLM, NIFC WFIGS, CWFIS, Open-Meteo, AWS Terrain",
        # мапа
        ds_demo="Storm · 16–17 Jul 2024", ds_live="Live · Americas", layers="Layers",
        l_zones="Risk zones", l_sleep="Sleeping fires", l_quick="Quick fires", l_none="Fires with no strike nearby",
        l_unt="Untested estimate (model not checked here)", unt_t="Untested estimate", unt_s="The model was never checked here. A rough guess only: lightning hit dry fuel (dry air, low humidity, little rain with the storm). Wet places are left out.",
        no_z="No risk zones right now: no fresh rain data yet where the model was trained.", l_flash="Lightning flashes", l_active="All fires now — NASA satellite, any cause", l_caught="Caught live: fire in our zone after the storm", c_t="Sleeping fire caught live?", c_s="NASA satellites saw fire in this zone {h} after the last lightning strike in it. That is exactly how a sleeping fire behaves. It may also be another cause (a farm burn) — the satellite cannot tell.", c_zone="Our zone", c_strike="Last strike", c_seen="Fire seen", c_after="Time asleep", c_now="Right now", c_burn="Still burning — NASA sees fire here in the last 24 h", c_out="No fire seen in the last 24 h — put out or burned out", c_times="Seen by satellite", c_first="First seen", c_last="Last seen", c_x="times", l_storm="Thunderstorms (animated)", a_t="Fire now", a_s="Seen by NASA satellites (VIIRS) in the last 24 h. The cause is unknown — not only lightning.", a_n="Hot spots (375 m)", a_frp="Fire power", a_time="Last seen", st_t2="Thunderstorm", st_s="Many lightning strikes here in the last 24 h.", s_ph="City or lat, lon", s_go="Go", s_me="My location", s_nf="Place not found", s_den="Location is blocked in the browser", s_err="Could not find your location", tp_t="Replay the storm", tp_utc="UTC", leg_t="Sleeping-fire risk compared with average",
        fcap="Real fires after this storm: {a} of {n} started in High or stronger zones.", lv1="×1 raised", lv2="×2 high", lv4="×4 very high", lv8="×8 extreme",
        leg_s="×2 = twice as often as an average lightning-hit square in the same region. Sleeping fires: a simple rule, any-fire chance × share of fires that slept (a separate model was no better), so the exact % is rough.",
        in1t="What is a sleeping fire?", in1="Lightning hits a tree or a root, and the fire smoulders unseen for days. Then it breaks out — when nobody is watching that place any more.",
        in2t="What the colours mean", in2="Coloured zones are where a strike is most likely still smouldering. ×2 = twice as often as an average lightning-hit square in the same region, ×8 = eight times.",
        in3t="What to tap", in3="Tap a zone to see its risk, weather and coordinates. 🎯 <b>Check first</b> lists the riskiest zones. ☰ <b>Layers</b> adds lightning and real fires. At the top: the demo storm or Live.",
        in_skip="Skip", in_next="Next", in_go="Open the map",
        demo_note=f"Orange + red zones: {lift2['area']}% of the land hit, {lift2['sleeping']:.0f}% of sleeping fires.",
        flash_f="flash|flashes", fcap_v="started|started",
        live_note="Live: {n} lightning flashes over the Americas in the last 24 h (blue dots) · updated {t}. Blue dots are lightning, not fires. Risk zones are drawn only where the model was trained (western US) and fresh rain data exists: elsewhere a storm usually brings heavy rain, and the model would cry wolf.",
        exp="Experimental: outside the dashed frames where the model learned",
        zone="Zone", area="Area", flashes="Lightning flashes", peak="Peak risk", avg="× average",
        p_sleep="Chance a strike is still smouldering", p_fire="Chance of any fire", rain="Rain during the storm",
        heat="Max heat, next 3 days", elev="Elevation", last="Last strike", later="Real fires that followed",
        up_to="up to", mean="average", max="max",
        spot="This spot · 10 km square", nothing="No lightning here in this period.",
        k_sleeping="Sleeping fire", k_quick="Quick fire", k_no_strike="No strike nearby",
        e_sleeping="Found {d} after the last lightning strike within 5 km — it was smouldering unseen.",
        e_quick="Found {d} after a lightning strike within 5 km — it started almost at once.",
        e_no_strike="No lightning within 5 km in the 12 days before. Maybe a strike the satellite missed.",
        found="Found", size="Size", in_zone="Zone", outside="none",
        storm_yes="Started by this storm", storm_no="Started by a strike on another day",
        days="days", hours="h", close="Close",
        top="Check first", top_s="Zones ranked by risk. Tap one to fly there.", watch="Watch until", w_open="smoulder window open",
        w_closed="window passed", ago="ago", gmaps="Google Maps", copy="Copy coords", share="Share link", copied="Copied",
        gpx="Download GPX (drone / GPS)", csv="Download CSV", no_w="No weather yet — estimate from lightning and terrain only",
        thin="Barely checked here: only {n} {f} in this region's data, so these zones are not proven better than chance", thin_f="sleeping fire|sleeping fires",
        none_top="No zones of ×2 or higher right now.",
        # про проєкт
        ab_t="About Sleeping Fire",
        ab_what_t="What is a sleeping fire?",
        ab_what="Firefighters call them <i>holdover fires</i>. Lightning hits a tree, a root or deep litter; the fire smoulders under the "
                "surface without smoke you can see. When the weather turns hot and dry, it breaks out — days after the storm, "
                "when nobody is watching that place any more.",
        ab_data_t="Data (all open)",
        ab_data="<li><b>Lightning</b> — GOES-18 Geostationary Lightning Mapper, NOAA (AWS Open Data)</li>"
                "<li><b>Lightning fires</b> — WFIGS incident locations, National Interagency Fire Center (USA)</li>"
                "<li><b>Weather & soil</b> — Open-Meteo (ERA5 archive and forecast)</li>"
                "<li><b>Terrain</b> — AWS Terrain Tiles</li><li><b>Borders</b> — Natural Earth</li>",
        fig_auc="What AUC means: take pairs of squares, one burned and one did not, and ask the model which is more dangerous. AUC is the share of pairs it gets right (0.5 = coin flip, 1 = always right).",
        fig_lift="What lift means: the western US as 100 squares. ×2 zones cover a small part of the land but hold a much bigger part of the real fires. Lift = share of fires in zones ÷ share of land in zones (1 = no better than random).",
        ab_m_t="Method",
        ab_m="<li>Every fire is linked to the last lightning strike within 5 km in the 12 days before it was found.</li>"
             "<li>Found more than 24 h after that strike → <b>sleeping</b>.</li>"
             "<li>Logistic regression on " + sd_en + " square-days: lightning count and energy, rain, soil moisture, heat, dry air, elevation, relief.</li>"
             "<li>Honest check: trained on the other regions, tested on one it never saw (leave-one-region-out). AUC inside each region, any fire: " + en_auc + ". In brackets: 95% bootstrap range, so differences of 0.01 between model versions are noise. 0.5 = guessing. Days without rain before the storm is the strongest sign. Eastern Canada is weaker because it is wet and flat (2 dry days before a storm vs 9 in the west, relief 90 m vs 390 m), so the two strongest signs say little there, and only 22 storm cells there led to a fire, so its number is noisy. US land inside the eastern Canada box is left out: its fires are not in the Canadian fire base.</li>"
             "<li>" + day_txt["en"] + "</li>"
             + ("<li>" + imp_txt["en"] + "</li>" if imp_txt["en"] else "")
             + ("<li>" + strict_txt["en"] + "</li>" if strict_txt["en"] else "") +
             (cal_off["en"] if cal_off else "<li>Can you trust the percentages? The raw model overstated them about 2× on regions it never saw. So calib.py adds a small correction (Platt scaling: two numbers learned on held-out regions) that keeps the order of cells and only fixes the %. Tested honestly on each unseen region, cells now marked 0–10% average " + pc(cal_vals['lo_f'], '.') + "% and really burned " + pc(cal_vals['lo_b'], '.') + "% of the time, and the Brier score (" + br(cal_vals['brier'], '.') + ") beats always saying the average (" + br(cal_vals['lazy'], '.') + ") — a small win, not a big one. High percentages are still rare and still too high, so read the colours as “where risk is higher”, not as an exact chance. The 10–20% group was checked on only " + str(cal_vals['n']) + " cells: " + str(cal_vals['west']) + " of them are from the western US in mid-July 2024 (" + str(cal_vals['days']) + " days, 5 days give " + str(cal_vals['top5']) + "%), with " + f"{cal_vals['strikes']:.1f}" + "× more strikes and " + str(cal_vals['dry']) + " dry days before the storm instead of " + str(cal_vals['dry_all']) + "; " + str(cal_vals['burned']) + " of them burned (" + pc(cal_vals['share'], '.') + "%). It is not one or two odd days: dropping any one of the 5 busiest days still leaves " + pc(cal_vals['drop_lo'], '.') + "–" + pc(cal_vals['drop_hi'], '.') + "% burned against a forecast of about " + pc(cal_vals['fc_bin'], '.') + "%. But all these cells come from " + ("one month of one season" if cal_vals['months'] == 1 else str(cal_vals['months']) + " months") + ", so the high percentages are tested on a single season only.</li>") +
             "<li>Risk squares are smoothed into zones and cut by the coastline — the sea does not burn. Levels count from the average of the same region (×2 = twice as risky as a usual struck square there), because with one average for all regions almost the whole western US turned yellow; now ×2 covers about 12% of struck land in the West and Canada and holds about 3–4× more sleeping fires than its share of area (own_base.py, zone_threshold_blur.py). Not luck: resampling storm days 1000 times keeps that lift between 2.5× and 4.3× in the West and 2.3× and 4.8× in Canada (95% interval, lift_boot.py); in eastern Canada (19 sleeping fires) it is not proven — the interval goes below 1×; the eastern US (3 sleeping fires) is too small to judge.</li>",
        ab_f_t="What makes a strike fall asleep",
        ab_f="<li>Rain during the storm → <b>lower</b> risk</li><li>Rough mountain terrain (forest) → <b>higher</b></li>"
             "<li>Dry air in the following days → <b>higher</b></li><li>Very hot low deserts → <b>lower</b> (little fuel)</li>",
        ab_x_t="What we tested and dropped",
        ab_x="A new clue is added to the model only if it helps everywhere, not just in one place. Night humidity (dew at night keeps roots wet) looked promising in the western US, but in three honest checks — leaving a region out, a strict time split and another month — its 95% interval was not above zero everywhere. So the model does not use it.",
        fig_rh="Each line is one check: the dot is how much the sleeping-fire AUC changed with night humidity, the line is the 95% interval. Added only if every line is right of zero.",
        ab_l_t="Honest limits",
        ab_l="<li>“Found” is not “ignited”: a fire could be noticed late.</li><li>The satellite also sees flashes inside clouds.</li>"
             "<li>Trained on one wave of summer storms (July 2024); weather grid is ~25 km.</li>"
             + (f"<li>{chance['en']}</li>" if chance else ""),
        ab_who_t="Who made it",
        ab_who="A student from Ukraine, for the GENIUS Olympiad. Everything — downloading data, the model and this website — is written in Python.",
        # налаштування
        st_t="Settings", st_lang="Language", st_units="Units", u_metric="Metric (°C, km, m)", u_imp="US (°F, mi, ft)",
        st_theme="Theme", th_auto="Auto", th_light="Light", th_dark="Dark",
        st_start="Map opens with", st_layers="Layers shown at start", st_min="Show zones from",
        st_saved="Saved", st_reset="Reset to default",
    )
    uk = dict(
        nav_home="Головна", nav_map="Мапа", nav_about="Про проєкт", nav_settings="Налаштування",
        kicker="Учнівський дослідницький проєкт · Україна · олімпіада GENIUS 2027",
        hero_t="Де блискавка <em>ще тліє</em>",
        hero_s="Після сухої грози деякі удари днями тліють у коренях і торфі, перш ніж спалахне пожежа. "
               "«Сплячий вогонь» ранжує уражену землю, щоб рятувальники знали, <b>де шукати першими</b>.",
        who_t="Кому це потрібно",
        who1t="Диспетчерам лісових пожеж", who1="Ранок після сухої грози: куди першим відправити розвідувальний політ чи бригаду.",
        who2t="Командам дронів і авіапатрулям", who2="Години польоту обмежені. Список квадратів за ризиком, з координатами й файлом GPX для дрона.",
        who3t="Лісникам і спостерігачам на вежах", who3="За якими ділянками стежити наступні 3–5 днів, поки спляча пожежа ще може прокинутись.",
        scen_t="Один конкретний ранок",
        scen=f"16–17 липня 2024, захід США: блискавки влучили в {ua(d['cells'])} квадратів суходолу 10 × 10 км. Перевірити всі неможливо. "
             f"Якби перевіряли лише наші помаранчеві й червоні зони — близько {ua(round(d['cells'] * lift2['area'] / 100))} квадратів, {ua(lift2['area'])}% землі, — "
             f"то охопили б <b>{round(lift2['sleeping'] * ts['sleeping'] / 100)} з {ts['sleeping']}</b> сплячих пожеж, що спалахнули за наступні 12 днів.",
        not_t="Чим це НЕ є",
        not_="Воно не виявляє пожежі — це роблять супутники й спостерігачі. Воно ранжує, <i>де найімовірніше пожежа, якої ще ніхто не бачив</i>, "
             "щоб пошук починався з правильного місця. Поза регіонами, де модель вчилась, зони позначені як неперевірена оцінка.",
        cta_map="Відкрити мапу", cta_how="Як це працює",
        lv_t="Спіймані наживо", lv=uk_lv,
        proof_t="Перевірено на справжній грозі",
        proof=f"16–17 липня 2024 блискавки влучили в {ua(d['cells'])} квадратів суходолу на заході США. "
              f"Наші помаранчеві й червоні зони вкрили лише <b>{ua(lift2['area'])}%</b> цієї землі — і впіймали "
              f"<b>{lift2['sleeping']:.0f}%</b> сплячих пожеж, що спалахнули за наступні 12 днів "
              f"({round(lift2['sleeping'] * ts['sleeping'] / 100)} з {ts['sleeping']}). "
              f"Лише червоні: {ua(lift4['area'])}% землі, {lift4['sleeping']:.0f}% сплячих пожеж.",
        n1v=num(ws["flashes"], " "), n2v=num(ws["fires"], " "), n3v=num(ws["sleeping"], " "), n4v=f"{med} год", n1=uk_plural(ws["flashes"], "спалах блискавки", "спалахи блискавки", "спалахів блискавки") + " проаналізовано", n2=uk_plural(ws["fires"], "пожежа", "пожежі", "пожеж") + " від блискавок", n3="з них — сплячі", n4="медіана «сну»",
        how_t="Як це працює",
        s1t="Блискавки", s1="Супутники GOES-18 і GOES-19 фіксують кожен спалах над Північною й Південною Америкою кожні 20 секунд.",
        s2t="Умови", s2="Для кожного квадрата 10 км: дощ під час грози, вологість ґрунту, спека й сухе повітря на 3 доби, висота й рельєф.",
        s3t="Зони ризику", s3=f"Модель, навчена на {num(fires_all, ' ')} {uk_plural(fires_all, 'справжній пожежі', 'справжніх пожежах', 'справжніх пожежах')} від блискавок, перетворює це на зони, де удар найімовірніше ще тліє.",
        why_t="Навіщо це",
        why_body="Третину пожеж від блискавок у наших даних знайшли пізніше ніж за добу після грози — в середньому майже через 3 дні. "
            "Пожежники вже поїхали. Знаючи, де шукати першими, можна знайти вогонь, поки він ще малий.",
        try_t="Перевір сам", try_s="Відкрий демо-грозу, натисни на зону й порівняй із пожежами, які справді почались.",
        foot="Сплячий вогонь · учнівський дослідницький проєкт · Python · дані: NOAA GOES GLM, NIFC WFIGS, CWFIS, Open-Meteo, AWS Terrain",
        ds_demo="Гроза · 16–17 лип 2024", ds_live="Наживо · Америка", layers="Шари",
        l_zones="Зони ризику", l_sleep="Сплячі пожежі", l_quick="Швидкі пожежі", l_none="Пожежі без удару поруч",
        l_unt="Оцінка без перевірки (модель тут не перевірена)", unt_t="Оцінка без перевірки", unt_s="Тут модель ніколи не перевіряли. Лише груба здогадка: блискавка влучила в сухе паливо (сухе повітря, низька вологість, мало дощу з грозою). Вологі місця відкинуто.",
        no_z="Зараз зон ризику немає: там, де модель вчилась, ще немає свіжих даних про дощ.", l_flash="Спалахи блискавки", l_active="Усі пожежі зараз — супутник NASA, будь-яка причина", l_caught="Спіймані наживо: вогонь у нашій зоні після грози", c_t="Спляча пожежа, спіймана наживо?", c_s="Супутники NASA побачили вогонь у цій зоні через {h} після останнього удару блискавки в ній. Саме так поводиться спляча пожежа. Але це може бути й інша причина (палять поле) — супутник цього не розрізняє.", c_zone="Наша зона", c_strike="Останній удар", c_seen="Вогонь помічено", c_after="Час «сну»", c_now="Зараз", c_burn="Ще горить — NASA бачить тут вогонь за останні 24 год", c_out="За останні 24 год вогню не видно — погасили або згасла", c_times="Супутник бачив", c_first="Вперше помічено", c_last="Востаннє помічено", c_x="разів", l_storm="Грози (анімовані)", a_t="Пожежа зараз", a_s="Її бачили супутники NASA (VIIRS) за останні 24 год. Причина невідома — не лише блискавка.", a_n="Гарячих точок (375 м)", a_frp="Потужність вогню", a_time="Востаннє бачили", st_t2="Гроза", st_s="Тут за останню добу багато ударів блискавки.", s_ph="Місто або широта, довгота", s_go="Знайти", s_me="Моє місце", s_nf="Місце не знайдено", s_den="Місце заблоковано в браузері", s_err="Не вдалося визначити місце", tp_t="Відтворити грозу", tp_utc="UTC", leg_t="Ризик сплячої пожежі порівняно з середнім",
        fcap="Справжні пожежі після цієї грози: {a} з {n} {v} в зонах «високий» і вище.", lv1="×1 підвищений", lv2="×2 високий", lv4="×4 дуже високий", lv8="×8 крайній",
        leg_s="×2 — удвічі частіше, ніж у звичайному квадраті з блискавкою в тому ж регіоні. Сплячі пожежі: просте правило — шанс будь-якої пожежі × частка тих, що спали (окрема модель не була кращою), тому точний % грубий.",
        in1t="Що таке спляча пожежа?", in1="Блискавка влучає в дерево чи корінь, і вогонь днями тліє непомітно. Потім пожежа виривається — коли за тим місцем уже ніхто не стежить.",
        in2t="Що означають кольори", in2="Кольорові зони — там, де удар найімовірніше ще тліє. ×2 — удвічі частіше, ніж у звичайному квадраті з блискавкою в тому ж регіоні, ×8 — у вісім разів.",
        in3t="Що натиснути", in3="Натисни на зону — побачиш ризик, погоду й координати. 🎯 <b>Перевірити першими</b> — найнебезпечніші зони списком. ☰ <b>Шари</b> — блискавки й справжні пожежі. Угорі — демо-гроза або «Наживо».",
        in_skip="Пропустити", in_next="Далі", in_go="До мапи",
        demo_note=f"Помаранчеві й червоні зони: {ua(lift2['area'])}% ураженої землі, {lift2['sleeping']:.0f}% сплячих пожеж.",
        flash_f="спалах|спалахи|спалахів", fcap_v="спалахнула|спалахнули|спалахнули",
        live_note="Наживо: {n} {f} над Америкою за 24 год (сині точки) · оновлено {t}. Сині точки — блискавки, не пожежі. Зони ризику малюємо лише там, де модель вчилась (захід США) і є свіжі дані про дощ: деінде гроза зазвичай приносить зливу, і модель кричала б «вовк» даремно.",
        exp="Експериментально: поза пунктирними рамками, де модель вчилась",
        zone="Зона", area="Площа", flashes="Спалахи блискавки", peak="Найвищий ризик", avg="× середнього",
        p_sleep="Шанс, що удар ще тліє", p_fire="Шанс будь-якої пожежі", rain="Дощ під час грози",
        heat="Найвища спека, 3 доби", elev="Висота", last="Останній удар", later="Справжні пожежі потім",
        up_to="до", mean="середнє", max="макс.",
        spot="Це місце · квадрат 10 км", nothing="Тут у цей час блискавок не було.",
        k_sleeping="Спляча пожежа", k_quick="Швидка пожежа", k_no_strike="Без удару поруч",
        e_sleeping="Знайдена через {d} після останнього удару блискавки в радіусі 5 км — непомітно тліла.",
        e_quick="Знайдена через {d} після удару блискавки в радіусі 5 км — спалахнула майже одразу.",
        e_no_strike="За 12 днів до неї в радіусі 5 км блискавок не було. Можливо, удар, якого супутник не побачив.",
        found="Знайдено", size="Розмір", in_zone="Зона", outside="немає",
        storm_yes="Від цієї грози", storm_no="Від удару іншого дня",
        days="дн.", hours="год", close="Закрити",
        top="Перевірити першими", top_s="Зони за ризиком. Натисни — мапа полетить туди.", watch="Стежити до", w_open="вікно тління відкрите",
        w_closed="вікно минуло", ago="тому", gmaps="Google Maps", copy="Копіювати координати", share="Поділитися", copied="Скопійовано",
        gpx="Завантажити GPX (дрон / GPS)", csv="Завантажити CSV", no_w="Погоди ще немає — оцінка лише з блискавок і рельєфу",
        thin="Тут модель майже не перевірена: у даних регіону лише {n} {f}, тож не доведено, що ці зони кращі за випадок", thin_f="спляча пожежа|сплячі пожежі|сплячих пожеж",
        none_top="Зараз немає зон ×2 і вище.",
        ab_t="Про «Сплячий вогонь»",
        ab_what_t="Що таке спляча пожежа?",
        ab_what="Пожежники називають їх <i>holdover fires</i>. Блискавка влучає в дерево, корінь чи глибоку підстилку, і вогонь тліє "
                "під поверхнею без помітного диму. Коли настає спека й сухе повітря, він виривається назовні — через дні після грози, "
                "коли за тим місцем уже ніхто не стежить.",
        ab_data_t="Дані (усі відкриті)",
        ab_data="<li><b>Блискавки</b> — GOES-18, прилад GLM, NOAA (AWS Open Data)</li>"
                "<li><b>Пожежі від блискавок</b> — база WFIGS, National Interagency Fire Center (США)</li>"
                "<li><b>Погода й ґрунт</b> — Open-Meteo (архів ERA5 і прогноз)</li>"
                "<li><b>Рельєф</b> — AWS Terrain Tiles</li><li><b>Кордони</b> — Natural Earth</li>",
        fig_auc="Що таке AUC: беремо пари клітинок — одна горіла, інша ні — і питаємо модель, яка небезпечніша. AUC — частка пар, де вона права (0,5 — як монетка, 1 — завжди права).",
        fig_lift="Що таке підсилення: захід США як 100 клітинок. Зони ×2 займають малу частину суші, але в них набагато більша частка справжніх пожеж. Підсилення = частка пожеж у зонах ÷ частка суші в зонах (1 — не краще за навмання).",
        ab_m_t="Метод",
        ab_m="<li>Кожну пожежу пов'язуємо з останнім ударом блискавки в радіусі 5 км за 12 днів до того, як її знайшли.</li>"
             "<li>Знайдена пізніше ніж за 24 год після удару → <b>спляча</b>.</li>"
             "<li>Логістична регресія на " + sd_uk + " «квадрато-днях»: кількість і енергія ударів, дощ, вологість ґрунту, спека, сухе повітря, висота, рельєф.</li>"
             "<li>Чесна перевірка: вчимо на інших регіонах, міряємо на тому, якого модель не бачила. AUC усередині кожного регіону, будь-яка пожежа: " + uk_auc + ". У дужках — 95% межі бутстрепу, тож різниці 0,01 між версіями моделі — шум. 0,5 — вгадування. Найсильніша ознака — скільки днів не було дощу до грози. Схід Канади слабший, бо там волого й рівно (2 сухі дні до грози проти 9 на заході, перепад висот 90 м проти 390 м) — дві найсильніші ознаки там майже нічого не кажуть, а клітинок з пожежею лише 22, тож цифра шумна. Землю США в рамці сходу Канади відкинуто: її пожеж нема в канадській базі.</li>"
             "<li>" + day_txt["uk"] + "</li>"
             + ("<li>" + imp_txt["uk"] + "</li>" if imp_txt["uk"] else "")
             + ("<li>" + strict_txt["uk"] + "</li>" if strict_txt["uk"] else "") +
             (cal_off["uk"] if cal_off else "<li>Чи вірити відсоткам? Сира модель на регіонах, яких не бачила, завищувала їх приблизно вдвічі. Тому calib.py додає малу поправку (Platt: два числа, підібрані на відкладених регіонах) — порядок клітинок той самий, змінюються лише відсотки. Чесна перевірка на кожному небаченому регіоні: клітинки «0–10%» тепер у середньому " + pc(cal_vals['lo_f'], ',') + "% і справді горіли в " + pc(cal_vals['lo_b'], ',') + "% випадків, а оцінка Браєра (" + br(cal_vals['brier'], ',') + ") трохи краща, ніж завжди казати середнє (" + br(cal_vals['lazy'], ',') + ") — малий виграш, не великий. Високі відсотки досі рідкі й досі завищені, тож кольори — це «де ризик вищий», а не точний шанс. Групу «10–20%» перевірено лише на " + str(cal_vals['n']) + " клітинках: " + str(cal_vals['west']) + " із них — захід США в середині липня 2024 (" + str(cal_vals['days']) + " днів, 5 днів дають " + str(cal_vals['top5']) + "%), там у " + f"{cal_vals['strikes']:.1f}".replace('.', ',') + " раза більше ударів і " + str(cal_vals['dry']) + " сухих днів до грози замість " + str(cal_vals['dry_all']) + "; згоріло " + str(cal_vals['burned']) + " з них (" + pc(cal_vals['share'], ',') + "%). Це не один-два дивні дні: якщо прибрати будь-який із 5 найбільших днів, горить " + pc(cal_vals['drop_lo'], ',') + "–" + pc(cal_vals['drop_hi'], ',') + "% проти прогнозу близько " + pc(cal_vals['fc_bin'], ',') + "%. Але всі ці клітинки — " + ("один місяць одного сезону" if cal_vals['months'] == 1 else str(cal_vals['months']) + " міс.") + ", тож високі відсотки перевірені лише на одному сезоні.</li>") +
             "<li>Квадрати ризику згладжуємо в зони й обрізаємо берегом — море не горить. Рівні рахуємо від середнього того самого регіону (×2 — удвічі ризикованіше за звичайний квадрат з ударом там), бо з одним середнім на всіх майже весь захід США ставав жовтим; тепер ×2 займає близько 12% землі з ударами на заході й у Канаді й має приблизно в 3–4 рази більше сплячих пожеж, ніж його частка площі (own_base.py, zone_threshold_blur.py). Це не випадковість: якщо 1000 разів перевибрати дні гроз, підсилення лишається від 2,5× до 4,3× на заході й від 2,3× до 4,8× у Канаді (95% інтервал, lift_boot.py); на сході Канади (19 сплячих пожеж) не доведено — інтервал опускається нижче 1×; схід США (3 сплячі пожежі) замалий, щоб судити.</li>",
        ab_f_t="Що змушує удар «заснути»",
        ab_f="<li>Дощ під час грози → ризик <b>нижчий</b></li><li>Гори з лісом → <b>вищий</b></li>"
             "<li>Сухе повітря в наступні дні → <b>вищий</b></li><li>Гарячі низинні пустелі → <b>нижчий</b> (мало палива)</li>",
        ab_x_t="Що ми перевіряли й відкинули",
        ab_x="Нову підказку додаємо в модель, лише якщо вона допомагає скрізь, а не в одному місці. Нічна вологість (роса вночі зволожує коріння) виглядала обнадійливо на заході США, але в трьох чесних перевірках — залиш-один-регіон, строгий час і інший місяць — її 95% інтервал не скрізь вище нуля. Тому модель її не використовує.",
        fig_rh="Кожна лінія — одна перевірка: точка — наскільки змінилась AUC сплячої пожежі з нічною вологістю, лінія — 95% інтервал. Додаємо, лише якщо всі лінії праворуч від нуля.",
        ab_l_t="Чесні обмеження",
        ab_l="<li>«Знайдено» — не «спалахнуло»: пожежу могли помітити пізно.</li><li>Супутник бачить і спалахи всередині хмар.</li>"
             "<li>Навчено на одній хвилі літніх гроз (липень 2024); сітка погоди ~25 км.</li>"
             + (f"<li>{chance['uk']}</li>" if chance else ""),
        ab_who_t="Хто зробив",
        ab_who="Учень з України, для олімпіади GENIUS. Усе — завантаження даних, модель і цей сайт — написано на Python.",
        st_t="Налаштування", st_lang="Мова", st_units="Одиниці", u_metric="Метричні (°C, км, м)", u_imp="США (°F, милі, фути)",
        st_theme="Тема", th_auto="Як у системі", th_light="Світла", th_dark="Темна",
        st_start="Мапа відкривається з", st_layers="Шари на старті", st_min="Показувати зони від",
        st_saved="Збережено", st_reset="Скинути",
    )
    for f, (eh, el, uh, ul) in WHY.items():
        en[f"w_{f}:hi"], en[f"w_{f}:lo"], uk[f"w_{f}:hi"], uk[f"w_{f}:lo"] = eh, el, uh, ul
    # since 14.11 the reasons are measured against the average struck cell of the same storm (predict.why)
    en["why"], uk["why"] = "Riskier than the rest of the storm", "Ризикованіше за решту грози"
    # plain-words hint for the "+0.85" numbers on the card (shown as text, so it works on a phone too)
    en["why_h"] = "Number = how much this reason raises the risk here compared with the rest of the storm; 1 = one typical spread of that measurement."
    uk["why_h"] = "Число — наскільки ця причина піднімає ризик тут порівняно з рештою грози; 1 = один звичайний розкид цієї ознаки."
    en["gl_t"], uk["gl_t"] = "What the words mean", "Що означають слова"
    en["gl"], uk["gl"] = glossary_text()
    return {"en": en, "uk": uk}


def glossary_text():
    """The 5-word glossary from EXPLAIN.md for the about page (en, uk).
    Numbers: sleeping-fire AUC from results/calibration.json, x2 lift and its 95% interval
    from results/lift_boot.csv (western US) - never typed by hand."""
    here = os.path.dirname(os.path.abspath(__file__))
    cal = json.load(open(os.path.join(here, "results", "calibration.json")))
    auc = cal["holdover"]["calibrated"]["auc_by_region"]["results_west"]
    row = next(r for r in csv.DictReader(open(os.path.join(here, "results", "lift_boot.csv")))
               if r["region"] == "results_west" and r["level"] == "2")
    area, lift, lo, hi = (float(row[k]) for k in ("area", "lift", "lo95", "hi95"))
    n = int(row["resamples"])
    c = lambda x, d: f"{x:.{d}f}".replace(".", ",")
    tens = round(auc * 10)
    en = (f"<li><b>AUC</b> — take one square that got a fire and one that did not; AUC is how often the model gives the fire square the higher risk. "
          f"0.5 is a coin, 1.0 is perfect. Ours for a sleeping fire in the western US is {auc:.2f}: right about {tens} times in 10.</li>"
          f"<li><b>Lift</b> — how many times more fires fall inside a zone than its share of land would give by luck. "
          f"In the western US the ×2 zone covers {area * 100:.0f}% of struck land but catches {lift:.1f}× more sleeping fires than that.</li>"
          "<li><b>Sleeping (holdover) fire</b> — lightning lights a root or peat, it smoulders unseen, and the fire is found more than 24 hours after the strike.</li>"
          f"<li><b>Bootstrap</b> — we redraw the storm days at random {n} times and recompute the number each time; the middle 95% of results is the interval "
          f"(lift {lo:.1f}–{hi:.1f}× for the western US ×2 zone). A wide interval means few data, not a sure answer.</li>"
          "<li><b>Own base</b> — each region's average risk on struck squares. Zones count from it (×2 = twice the region's own base), "
          "so a wet region is not compared with a dry one.</li>")
    uk = (f"<li><b>AUC</b> — беремо один квадрат, де була пожежа, і один, де не було; AUC — як часто модель дає квадрату з пожежею вищий ризик. "
          f"0,5 — монетка, 1,0 — ідеально. У нас для сплячої на заході США {c(auc, 2)}: вгадує приблизно {tens} разів із 10.</li>"
          f"<li><b>Підсилення (lift)</b> — у скільки разів більше пожеж у зоні, ніж дала б її частка площі навмання. "
          f"Зона ×2 на заході США займає {area * 100:.0f}% землі з ударами, а сплячих пожеж ловить у {c(lift, 1)} раза більше.</li>"
          "<li><b>Спляча пожежа (holdover)</b> — блискавка підпалює корінь чи торф, він тліє непомітно, і пожежу знаходять понад добу після удару.</li>"
          f"<li><b>Бутстреп</b> — {n} разів навмання перевибираємо дні грози й рахуємо число заново; середні 95% результатів — інтервал "
          f"(підсилення {c(lo, 1)}–{c(hi, 1)}× для зони ×2 на заході США). Широкий інтервал — мало даних, а не певна відповідь.</li>"
          "<li><b>Своя база регіону</b> — середній ризик квадратів з ударами в цьому регіоні. Зони рахуються від неї (×2 = удвічі вище за свою базу), "
          "тож вологий регіон не порівнюють із сухим.</li>")
    return en, uk


CSS = """
:root{--bg:#F3F1EC;--card:#FBFAF7;--ink:#17191C;--mute:#5C6168;--line:#D6D2C9;--accent:#B5400F;--btn:#17191C;--btnt:#F3F1EC;--accent2:#c92a2a;
 --sea:#c9d6dd;--land:#efece5;--border:#9a958c;--nav:#F3F1ECee}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--accent:#F07A3A;--bg:#070A12;--card:#0E1320;--ink:#ECEAE5;--mute:#9AA0A8;
 --line:#2C3036;--sea:#18232a;--land:#22262b;--border:#5a5f66;--nav:#070A12ee;--btn:#ECEAE5;--btnt:#070A12}}
:root[data-theme="dark"]{--accent:#F07A3A;--bg:#070A12;--card:#0E1320;--ink:#ECEAE5;--mute:#9AA0A8;--line:#2C3036;--sea:#18232a;--land:#22262b;
 --border:#5a5f66;--nav:#070A12ee;--btn:#ECEAE5;--btnt:#070A12}
*{box-sizing:border-box}html,body{margin:0}
body{background:var(--bg);color:var(--ink);font:16px/1.6 "IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--accent)}
.mono,.nums b{font-family:"IBM Plex Mono",ui-monospace,Consolas,monospace}
nav{position:sticky;top:0;z-index:1000;display:flex;align-items:center;gap:2px;padding:6px 16px;background:var(--nav);
 backdrop-filter:blur(8px);border-bottom:1px solid var(--line);overflow-x:auto;white-space:nowrap}
nav .brand{font-weight:600;font-size:17px;margin-right:auto;text-decoration:none;color:var(--ink);display:flex;align-items:center;gap:8px;min-height:44px;min-width:44px;letter-spacing:-.01em}
nav .brand b{color:var(--ink);font-weight:600}
.mark{width:12px;height:12px;background:var(--accent);display:inline-block;flex:none}
nav a.l{color:var(--mute);text-decoration:none;padding:6px 10px;font-size:14px;display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px;border-bottom:2px solid transparent}
@media (max-width:480px){nav .brand span{display:none}nav{gap:0;padding:6px 10px}nav a.l{padding:6px 7px;font-size:13px}}
nav a.l.on{color:var(--ink);border-bottom-color:var(--accent)}
.wrap{max-width:860px;margin:0 auto;padding:0 20px}
.kicker{font:500 12px/1.4 "IBM Plex Mono",ui-monospace,monospace;letter-spacing:.06em;text-transform:uppercase;color:var(--mute);margin:44px 0 0}
h1{font-size:clamp(34px,7vw,56px);font-weight:600;line-height:1.05;margin:12px 0 14px;letter-spacing:-.025em}
h1 em{font-style:normal;color:var(--accent)}
h2{font-size:13px;font-weight:600;margin:52px 0 14px;text-transform:uppercase;letter-spacing:.08em;color:var(--mute);
 padding-top:14px;border-top:1px solid var(--ink)}
.lead{font-size:19px;line-height:1.5;color:var(--ink);max-width:640px;opacity:.85}
.btn{display:inline-block;padding:11px 18px;border-radius:4px;background:var(--btn);color:var(--btnt);text-decoration:none;font-weight:600;margin:10px 8px 0 0;font-size:15px}
.btn.ghost{background:transparent;color:var(--ink);border:1px solid var(--line)}
.card{background:var(--card);border:1px solid var(--line);border-radius:4px;padding:16px 18px;margin:14px 0}
.proof{border-left:3px solid var(--accent)}
.nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:0;margin:18px 0;border-top:1px solid var(--line)}
.nums div{padding:14px 14px 14px 0;border-bottom:1px solid var(--line)}
.nums b{display:block;font-size:30px;font-weight:500;letter-spacing:-.02em}.nums span{color:var(--mute);font-size:14px}
.who{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:20px}
.who div{border-top:2px solid var(--ink);padding-top:10px}.who h3{margin:0 0 6px;font-size:17px;font-weight:600}.who p{margin:0;color:var(--mute);font-size:15px}
ol.how{padding-left:0;list-style:none;counter-reset:h;margin:0}
ol.how li{counter-increment:h;display:grid;grid-template-columns:44px 1fr;gap:4px;padding:12px 0;border-bottom:1px solid var(--line);margin:0}
ol.how li::before{content:"0" counter(h);font:500 14px "IBM Plex Mono",monospace;color:var(--accent);padding-top:3px}
ol.how b{display:block;font-weight:600}
.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}
.steps .card{margin:0}.steps i{font-style:normal;display:inline-grid;place-items:center;width:40px;height:40px;color:var(--accent)}.steps i .si{width:24px;height:24px}
.si{width:1.15em;height:1.15em;vertical-align:-.2em;flex:none}.ctl .si{color:var(--accent)}#sg .si{color:#fff}
.steps h3{margin:6px 0 4px;font-size:17px}.steps p{margin:0;color:var(--mute);font-size:15px}
footer{color:var(--mute);font-size:13px;padding:24px 20px 48px;text-align:left;max-width:860px;margin:56px auto 0;border-top:1px solid var(--line)}
ul{padding-left:20px}li{margin:4px 0}
img.fig{width:100%;border-radius:4px;border:1px solid var(--line);background:#fff}
html[lang=uk] .fig[data-l=en],html:not([lang=uk]) .fig[data-l=uk],html[lang=uk] figure[data-l=en],html:not([lang=uk]) figure[data-l=uk]{display:none}
label.row{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}
select{font:inherit;min-height:44px;padding:6px 8px;border-radius:4px;border:1px solid var(--line);background:var(--card);color:var(--ink);max-width:60%}
input[type=checkbox]{width:20px;height:20px;accent-color:var(--accent)}
.toast{position:fixed;z-index:3000;left:50%;top:170px;max-width:calc(100vw - 32px);text-align:center;transform:translateX(-50%);background:var(--ink);color:var(--bg);padding:8px 16px;
 border-radius:4px;opacity:0;transition:opacity .2s}.toast.show{opacity:1}
"""

FLAME = ('<svg class="logo" width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">'
         '<defs><linearGradient id="lg" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#c92a2a"/>'
         '<stop offset=".55" stop-color="#e8590c"/><stop offset="1" stop-color="#ffa94d"/></linearGradient></defs>'
         '<path fill="url(#lg)" d="M14 3c1.2 4.6 7.5 7.4 7.5 14.5a7.5 7.5 0 0 1-15 0c0-3.8 2.2-6 3.3-9 2 1.3 3.3 3.4 3.3 5.8 1.6-3.3 1.9-7.1.9-11.3z"/>'
         '<path d="M10.6 19.6q1.3 1.2 2.6 0M15.4 19.6q1.3 1.2 2.6 0" fill="none" stroke="#fff4e6" stroke-width="1.5" stroke-linecap="round"/>'
         '<path d="M22.5 5.5h4l-4 4.5h4" fill="none" stroke="#e8590c" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
         '<path d="M26.5 11.8h2.6l-2.6 2.9h2.6" fill="none" stroke="#e8590c" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" opacity=".6"/></svg>')

COMMON_JS = r"""
const DEF={lang:(navigator.language||'en').startsWith('uk')?'uk':'en',units:'metric',theme:'dark',start:'live',v16:2,
  zones:true,sleeping:true,quick:true,no_strike:false,flash:false,active:false,storm:true,caught:true,untested:true,min:2};
function S(){let s={};try{s=JSON.parse(localStorage.getItem('sf_settings')||'{}')}catch(e){}if(!s.v16)delete s.start;if((s.v16||0)<2)delete s.untested;return Object.assign({},DEF,s)}
function save(s){try{localStorage.setItem('sf_settings',JSON.stringify(s))}catch(e){}}
const ST=S();
if(ST.theme!=='auto')document.documentElement.setAttribute('data-theme',ST.theme);
const T=k=>(I[ST.lang]&&I[ST.lang][k])||I.en[k]||k;
function applyT(){document.documentElement.lang=ST.lang;document.querySelectorAll('[data-t]').forEach(e=>e.innerHTML=T(e.dataset.t))}
document.addEventListener('DOMContentLoaded',applyT);
"""


# Власні значки замість емодзі (Олекса 08.11: «малюнки замість емодзі»). Лапки в атрибутах — одинарні:
# значки підставляються в готовий HTML, зокрема всередину JSON-рядків текстів і JS-шаблонів.
def _ic(paths, fill=False):
    a = "fill='currentColor' stroke='none'" if fill else "fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'"
    return f"<svg class='si' viewBox='0 0 24 24' aria-hidden='true' {a}>{paths}</svg>"

ICONS = {
    "bolt": _ic("<path d='M13 2 4.5 13.5H11L10 22l8.5-11.5H12z'/>"),
    "rain": _ic("<path d='M7 15a4.5 4.5 0 1 1 1.2-8.8A6 6 0 0 1 19.5 9 3.5 3.5 0 0 1 18 15.8'/><path d='M9 18l-1 2.5M13 18l-1 2.5M17 18l-1 2.5'/>"),
    "storm": _ic("<path d='M7 15a4.5 4.5 0 1 1 1.2-8.8A6 6 0 0 1 19.5 9 3.5 3.5 0 0 1 17 15.9'/><path d='M13 12.5 10.5 17h3L11 21.5'/>"),
    "flame": _ic("<path d='M12 2.5c.8 3.6 5.5 5.6 5.5 11a5.5 5.5 0 0 1-11 0c0-2.8 1.6-4.4 2.4-6.6 1.5 1 2.4 2.5 2.4 4.3 1.2-2.4 1.4-5.2.7-8.7z'/>"),
    "target": _ic("<circle cx='12' cy='12' r='9'/><circle cx='12' cy='12' r='5'/><circle cx='12' cy='12' r='1.2' fill='currentColor'/>"),
    "layers": _ic("<path d='M12 3 2.5 8 12 13l9.5-5z'/><path d='M2.5 12.5 12 17.5l9.5-5'/><path d='M2.5 16.5 12 21.5l9.5-5' opacity='.55'/>"),
    "search": _ic("<circle cx='10.5' cy='10.5' r='6.5'/><path d='m15.5 15.5 5 5'/>"),
    "pin": _ic("<path d='M12 21.5s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z'/><circle cx='12' cy='9.5' r='2.5'/>"),
    "copy": _ic("<rect x='8' y='8' width='12' height='12' rx='2.5'/><path d='M16 8V6.5A2.5 2.5 0 0 0 13.5 4h-7A2.5 2.5 0 0 0 4 6.5v7A2.5 2.5 0 0 0 6.5 16H8'/>"),
    "link": _ic("<path d='M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1 1'/><path d='M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1-1'/>"),
    "warn": _ic("<path d='M12 3.5 2.5 20h19z'/><path d='M12 10v4.5'/><circle cx='12' cy='17.2' r='.6' fill='currentColor'/>"),
    "down": _ic("<path d='M12 4v11M7 10.5l5 5 5-5M5 20h14'/>"),
    "palette": _ic("<rect x='3' y='9' width='4' height='6' rx='1.2'/><rect x='8' y='9' width='4' height='6' rx='1.2'/><rect x='13' y='9' width='4' height='6' rx='1.2'/><rect x='18' y='9' width='3' height='6' rx='1.2' fill='currentColor'/>"),
    "tap": _ic("<path d='M9 11V5.5a1.8 1.8 0 0 1 3.6 0V11'/><path d='M12.6 10.5V9.2a1.8 1.8 0 0 1 3.6 0v2'/><path d='M16.2 11a1.8 1.8 0 0 1 3.6 0v3.5a7 7 0 0 1-7 7h-.8a6.5 6.5 0 0 1-5.3-2.8L4 15.2a1.8 1.8 0 0 1 2.9-2.1L9 15.5'/>"),
}
EMOJI = [("🌩️", "storm"), ("🌩", "storm"), ("🌧️", "rain"), ("🌧", "rain"), ("⚡", "bolt"), ("🔥", "flame"),
         ("🎯", "target"), ("☰", "layers"), ("🔍", "search"), ("📍", "pin"), ("📋", "copy"), ("🔗", "link"),
         ("⚠", "warn"), ("⬇", "down"), ("🎨", "palette"), ("👆", "tap")]


def icons(html):
    for e, k in EMOJI:
        html = html.replace(e, ICONS[k])
    return html


def page(name, title, body, extra_head="", scripts=""):
    return icons(_page(name, title, body, extra_head, scripts))


def _page(name, title, body, extra_head="", scripts=""):
    I = json.dumps(TX, ensure_ascii=False)
    links = "".join(f'<a class="l{" on" if p == name else ""}" href="{p}.html" data-t="nav_{k}"></a>'
                    for p, k in [("index", "home"), ("map", "map"), ("about", "about"), ("settings", "settings")])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{title}</title><link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<style>{CSS}</style>{extra_head}
<script>const I={I};{COMMON_JS}</script></head><body>
<nav><a class="brand" href="index.html">{FLAME}<span>Sleeping&nbsp;<b>Fire</b></span></a>{links}</nav>
{body}{scripts}</body></html>"""


# Home as a "control centre" (Olexa 20.11: futuristic, animated): a dark first screen with the Americas,
# where today's real flashes (site/flashes.json) strike one after another and the live risk zones glow.
HOME_TX = {
    "en": dict(hud_f="lightning flashes, last 24 h", hud_z="risk zones now", hud_c="places with fire in our zones",
               hud_live="LIVE · GOES-18/19 · 24 h to {t} UTC", an1="Strike", an2="Smoulders in the roots",
               an3="Flares up days later", an_t="What we are looking for",
               vid_t="How a fire sleeps — in 50 seconds", vid_s="Lightning, roots, days of waiting, the flare-up — and the map that says where to check first."),
    "uk": dict(hud_f="спалахів блискавки за добу", hud_z="зон ризику зараз", hud_c="місць із вогнем у наших зонах",
               hud_live="НАЖИВО · GOES-18/19 · доба до {t} UTC", an1="Удар", an2="Тліє в коренях",
               an3="Спалах через кілька днів", an_t="Що ми шукаємо",
               vid_t="Як вогонь спить — за 50 секунд", vid_s="Блискавка, коріння, доби очікування, спалах — і мапа, що каже, де перевірити першими."),
}


def americas():
    """Coarse outline of the Americas for the home canvas: 0.1 deg points, a point kept only if it is
    at least 0.3 deg from the previous one, packed with pack() (step 100). Small islands drop out."""
    land = []
    for f in json.load(open("data/ne_50m_admin_0_countries.geojson", encoding="utf-8"))["features"]:
        g = f["geometry"]
        for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
            xs = [p[0] for p in poly[0]]; ys = [p[1] for p in poly[0]]
            if min(xs) < -170 or max(xs) > -10 or min(ys) < -60:
                continue
            r = []
            for x, y in poly[0]:
                if not r or abs(x - r[-1][0]) + abs(y - r[-1][1]) >= 0.3:
                    r.append([round(x, 1), round(y, 1)])
            if len(r) >= 6:
                land.append(pack(r))
    return land


def home_data(st):
    """Data for the home canvas: up to 700 of today's flashes over land, centres of live zones, counters."""
    fl = land_flashes()
    step = max(1, len(fl) // 700)
    zl = load("zones_live.json") or {}
    cz = []
    for f in zl.get("features", []):
        g = f["geometry"]
        ring = (g["coordinates"][0][0] if g["type"] == "MultiPolygon" else g["coordinates"][0])
        cz.append([round(sum(p[1] for p in ring) / len(ring), 2), round(sum(p[0] for p in ring) / len(ring), 2),
                   f["properties"].get("level", 1)])
    lv = st.get("live", {})
    return dict(land=americas(), fl=[[round(a, 2), round(b, 2)] for a, b in fl[::step][:700]], zones=cz,
                n=[lv.get("flashes", 0), len(cz), st.get("caught", {}).get("n", 0)],
                t=(lv.get("window_end") or "")[:16].replace("T", " "))


HOME_CSS = """
.hud{position:relative;min-height:calc(100svh - 57px);overflow:hidden;background:#070A12;color:#E8EDF5;
 background-image:linear-gradient(rgba(79,209,255,.07) 1px,transparent 1px),linear-gradient(90deg,rgba(79,209,255,.07) 1px,transparent 1px);
 background-size:32px 32px;display:flex;align-items:flex-end}
.hud canvas{position:absolute;inset:0;width:100%;height:100%;display:block}
.hud:after{content:"";position:absolute;inset:0;pointer-events:none;background:linear-gradient(180deg,rgba(7,10,18,0) 35%,rgba(7,10,18,.92) 82%)}
.hud-in{position:relative;z-index:1;padding:24px 16px 28px;max-width:760px;margin:0 auto;width:100%}
.hud h1{color:#fff}.hud h1 em{color:#FF7A1A;font-style:normal;text-shadow:0 0 24px rgba(255,122,26,.55)}
.hud .lead,.hud .kicker{color:#AEB8C7}
.hud .btn{background:#FF7A1A;color:#070A12;box-shadow:0 0 24px rgba(255,122,26,.35)}
.hud .btn.ghost{background:transparent;color:#E8EDF5;border:1px solid rgba(79,209,255,.45);box-shadow:none}
.ctr{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:20px 0 10px}
.ctr div{border:1px solid rgba(79,209,255,.25);background:rgba(7,10,18,.6);padding:10px;border-radius:6px;min-width:0}
.ctr b{display:block;font:500 clamp(18px,5.4vw,28px)/1.15 "IBM Plex Mono",ui-monospace,Consolas,monospace;color:#4FD1FF;
 font-variant-numeric:tabular-nums;text-shadow:0 0 14px rgba(79,209,255,.5);overflow-wrap:anywhere}
.ctr div:nth-child(2) b{color:#FF7A1A;text-shadow:0 0 14px rgba(255,122,26,.5)}
.ctr span{display:block;font-size:12.5px;line-height:1.3;color:#AEB8C7;margin-top:4px}
.hud-live{font:12px/1.4 "IBM Plex Mono",ui-monospace,monospace;color:#7F8B9C;letter-spacing:.04em;margin:0}
.hud-live:before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:#FF7A1A;margin-right:8px;
 box-shadow:0 0 8px #FF7A1A;animation:blink 1.6s infinite}
@keyframes blink{50%{opacity:.25}}
.rv{opacity:0;transform:translateY(24px);transition:opacity .7s ease,transform .7s ease}.rv.in{opacity:1;transform:none}
.sfv{width:100%;aspect-ratio:16/9;border-radius:10px;border:1px solid var(--line);background:#070A12;display:block}
html[lang="uk"] .sfv.v-en{display:none}html:not([lang="uk"]) .sfv.v-uk{display:none}
.anim{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:12px 0 4px;padding:0;list-style:none}
.anim li{border:1px solid var(--line);border-radius:8px;padding:8px;text-align:center;font-size:13px;line-height:1.3;color:var(--mute);background:var(--card)}
.anim svg{width:100%;height:auto;display:block;margin-bottom:6px}
.an-bolt{stroke:#4FD1FF;stroke-dasharray:60;animation:strike 3s infinite}
@keyframes strike{0%,8%{stroke-dashoffset:60;opacity:1}18%{stroke-dashoffset:0;opacity:1}30%,100%{stroke-dashoffset:0;opacity:0}}
.an-hit{fill:#4FD1FF;opacity:0;animation:hit 3s infinite}@keyframes hit{18%{opacity:.9}40%,100%{opacity:0}}
.an-ember{fill:#FF7A1A;animation:ember 2.4s ease-in-out infinite}.an-ember:nth-of-type(2){animation-delay:.8s}.an-ember:nth-of-type(3){animation-delay:1.6s}
@keyframes ember{0%,100%{opacity:.25}50%{opacity:1}}
.an-fire{transform-origin:50px 52px;animation:flare 3s infinite}
@keyframes flare{0%,30%{transform:scale(0);opacity:0}45%{transform:scale(1.1);opacity:1}55%,100%{transform:scale(1);opacity:1}}
.an-day{font:600 11px "IBM Plex Mono",monospace;fill:var(--mute)}
@media (prefers-reduced-motion:reduce){.rv{opacity:1;transform:none;transition:none}
 .hud-live:before,.an-bolt,.an-hit,.an-ember,.an-fire{animation:none}.an-bolt,.an-ember{opacity:1}.an-fire{transform:none;opacity:1}}
"""

HOME_ANIM = """<h2 data-t="an_t"></h2><ul class="anim">
<li><svg viewBox="0 0 100 80" aria-hidden="true"><rect y="62" width="100" height="18" fill="#3a2a1e"/><path d="M50 62V44" stroke="#6b4a2f" stroke-width="4"/>
<circle cx="50" cy="36" r="14" fill="#2f6b3a"/><path class="an-bolt" d="M70 2 58 20h8L54 40" fill="none" stroke-width="3" stroke-linejoin="round"/>
<circle class="an-hit" cx="54" cy="40" r="9"/></svg><span data-t="an1"></span></li>
<li><svg viewBox="0 0 100 80" aria-hidden="true"><rect y="30" width="100" height="50" fill="#3a2a1e"/><rect y="30" width="100" height="4" fill="#5a4330"/>
<path d="M50 30v14M50 40l-14 14M50 42l12 16M50 48l-4 18" stroke="#6b4a2f" stroke-width="3" fill="none" stroke-linecap="round"/>
<circle class="an-ember" cx="38" cy="52" r="3.5"/><circle class="an-ember" cx="60" cy="56" r="3"/><circle class="an-ember" cx="47" cy="64" r="3.5"/>
<path d="M50 30V16" stroke="#555" stroke-width="4"/><text class="an-day" x="6" y="18">0 h → 72 h</text></svg><span data-t="an2"></span></li>
<li><svg viewBox="0 0 100 80" aria-hidden="true"><rect y="62" width="100" height="18" fill="#3a2a1e"/><path d="M50 62V44" stroke="#6b4a2f" stroke-width="4"/>
<g class="an-fire"><path d="M50 14c3 9 13 13 13 26a13 13 0 0 1-26 0c0-7 4-11 6-16 3 2 5 6 5 10 3-6 3-12 2-20z" fill="#FF7A1A"/>
<path d="M50 34c1 4 6 6 6 11a6 6 0 0 1-12 0c0-3 2-5 3-7 1 1 2 3 2 4 1-3 1-5 1-8z" fill="#ffd43b"/></g>
<text class="an-day" x="6" y="12">+3 d</text></svg><span data-t="an3"></span></li></ul>"""

HOME_JS = r"""
(function(){
const cv=document.getElementById('hc'),cx=cv.getContext('2d'),RM=matchMedia('(prefers-reduced-motion:reduce)').matches;
const L=HD.land.map(unpack),K=Math.cos(20*Math.PI/180);let W,H,s,ox,oy,bg,live=[],qi=0;
document.querySelectorAll('.ctr b').forEach((b,i)=>{b.dataset.v=HD.n[i]});
const fmt=v=>Math.round(v).toLocaleString(ST.lang==='uk'?'uk-UA':'en-US');
const P=(lat,lon)=>[ox+(lon+170)*K*s,oy+(72-lat)*s];
function size(){const r=cv.getBoundingClientRect(),d=devicePixelRatio||1;W=r.width;H=r.height;cv.width=W*d;cv.height=H*d;
 cx.setTransform(d,0,0,d,0,0);const top=H*.04,hh=H*(W<700?.62:.9);s=Math.min((W-24)/(140*K),hh/128);
 ox=(W-140*K*s)/2;oy=top;bg=document.createElement('canvas');bg.width=cv.width;bg.height=cv.height;const g=bg.getContext('2d');
 g.setTransform(d,0,0,d,0,0);g.fillStyle='rgba(79,209,255,.06)';g.strokeStyle='rgba(79,209,255,.42)';g.lineWidth=.8;
 for(const r of L){g.beginPath();r.forEach(([x,y],i)=>{const[p,q]=P(y,x);i?g.lineTo(p,q):g.moveTo(p,q)});g.closePath();g.fill();g.stroke()}
 g.fillStyle='rgba(79,209,255,.18)';for(const[a,b]of HD.fl){const[p,q]=P(a,b);g.fillRect(p-.6,q-.6,1.2,1.2)}}
function frame(t){cx.clearRect(0,0,W,H);cx.drawImage(bg,0,0,W,H);
 for(const[a,b,lv]of HD.zones){const[p,q]=P(a,b),r=5+lv*2+Math.sin(t/500+a)*2;const g=cx.createRadialGradient(p,q,0,p,q,r*3);
  g.addColorStop(0,'rgba(255,122,26,.9)');g.addColorStop(1,'rgba(255,122,26,0)');cx.fillStyle=g;cx.beginPath();cx.arc(p,q,r*3,0,7);cx.fill()}
 if(HD.fl.length&&(!live.length||t-live[live.length-1].t>90)){const f=HD.fl[qi++%HD.fl.length];live.push({p:P(f[0],f[1]),t})}
 live=live.filter(o=>t-o.t<1400);
 for(const o of live){const k=(t-o.t)/1400,[p,q]=o.p;cx.strokeStyle=`rgba(79,209,255,${1-k})`;cx.lineWidth=1.5;cx.beginPath();cx.arc(p,q,3+k*22,0,7);cx.stroke();
  if(k<.15){cx.fillStyle='#fff';cx.shadowColor='#4FD1FF';cx.shadowBlur=14;cx.beginPath();cx.arc(p,q,2.6,0,7);cx.fill();cx.shadowBlur=0}}
 if(!RM)requestAnimationFrame(frame)}
size();addEventListener('resize',()=>{size();if(RM)frame(0)});
if(RM){frame(0);document.querySelectorAll('.ctr b').forEach(b=>b.textContent=fmt(+b.dataset.v))}
else{requestAnimationFrame(frame);const t0=performance.now();(function up(t){const k=Math.min(1,(t-t0)/1800),e=1-Math.pow(1-k,3);
 document.querySelectorAll('.ctr b').forEach(b=>b.textContent=fmt(+b.dataset.v*e));if(k<1)requestAnimationFrame(up)})(t0)}
const io='IntersectionObserver'in window&&!RM?new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}}),{threshold:.12}):null;
document.querySelectorAll('.rv').forEach(e=>io?io.observe(e):e.classList.add('in'));
})();
"""


def home_video():
    """Explainer video block (video/make.sh renders site/web/media/sf_<lang>.mp4). Both languages are in the page,
    CSS shows the one matching <html lang>; preload=none, so only the one pressed is downloaded. No files -> no block."""
    if not os.path.exists(os.path.join("site", "web", "media", "sf_en.mp4")):
        return ""
    vids = "".join(
        f'<video class="sfv v-{l}" controls preload="none" playsinline poster="media/sf_{l}.jpg"><source src="media/sf_{l}.mp4" type="video/mp4"></video>'
        for l in ("en", "uk") if os.path.exists(os.path.join("site", "web", "media", f"sf_{l}.mp4")))
    return f'<section class="rv"><h2 data-t="vid_t"></h2><p data-t="vid_s"></p>{vids}</section>\n'


def home(st):
    d = st["demo"]
    hd = home_data(st)
    for lang in ("en", "uk"):
        TX[lang].update({k: v.format(t=hd["t"]) for k, v in HOME_TX[lang].items()})
    body = """<section class="hud"><canvas id="hc" aria-hidden="true"></canvas><div class="hud-in">
<p class="kicker" data-t="kicker"></p>
<h1 data-t="hero_t"></h1><p class="lead" data-t="hero_s"></p>
<div class="ctr"><div><b>0</b><span data-t="hud_f"></span></div><div><b>0</b><span data-t="hud_z"></span></div><div><b>0</b><span data-t="hud_c"></span></div></div>
<p class="hud-live" data-t="hud_live"></p>
<a class="btn" href="map.html" data-t="cta_map"></a><a class="btn ghost" href="about.html" data-t="cta_how"></a></div></section>
<main class="wrap"><section class="rv">
<h2 data-t="proof_t"></h2><p data-t="proof"></p>
<div class="nums"><div><b data-t="n1v"></b><span data-t="n1"></span></div><div><b data-t="n2v"></b><span data-t="n2"></span></div>
<div><b data-t="n3v"></b><span data-t="n3"></span></div><div><b data-t="n4v"></b><span data-t="n4"></span></div></div></section>
""" + home_video() + """<section class="rv">""" + HOME_ANIM + """</section>
<section class="rv"><h2 data-t="who_t"></h2><div class="who">
<div><h3 data-t="who1t"></h3><p data-t="who1"></p></div><div><h3 data-t="who2t"></h3><p data-t="who2"></p></div>
<div><h3 data-t="who3t"></h3><p data-t="who3"></p></div></div></section>
<section class="rv"><h2 data-t="scen_t"></h2><p data-t="scen"></p></section>
<section class="rv"><h2 data-t="how_t"></h2><ol class="how">
<li><div><b data-t="s1t"></b><span data-t="s1"></span></div></li>
<li><div><b data-t="s2t"></b><span data-t="s2"></span></div></li>
<li><div><b data-t="s3t"></b><span data-t="s3"></span></div></li></ol></section>
<section class="rv"><h2 data-t="why_t"></h2><p data-t="why_body"></p></section>
<section class="rv"><h2 data-t="not_t"></h2><p data-t="not_"></p></section>
<section class="rv"><h2 data-t="lv_t"></h2><p><a href="map.html#ds=live" style="color:inherit" data-t="lv"></a></p>
<p><a class="btn" href="map.html" data-t="cta_map"></a></p></section></main><footer data-t="foot"></footer>"""
    scripts = ("<script>function unpack(a){const k=a[0]/1000,o=[];let x=0,y=0;for(let i=1;i<a.length;i+=2){x+=a[i];y+=a[i+1];o.push([x*k,y*k])}return o}"
               f"const HD={json.dumps(hd, separators=(',', ':'))};{HOME_JS}</script>")
    return page("index", "Sleeping Fire", body, f"<style>{HOME_CSS}</style>", scripts)


def jury_fig(name, cap_key, width=1200, max_kb=150, lang=None):
    """Shrink results/<name> to <width> px into site/web/img/ (palette PNG, <= max_kb) and return a captioned <figure>."""
    src = os.path.join("results", name)
    if not os.path.exists(src):
        return ""
    from PIL import Image
    out_dir = os.path.join("site", "web", "img")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name)
    im = Image.open(src).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    for colors in (256, 128, 64):
        im.quantize(colors=colors, method=Image.MEDIANCUT).save(out, optimize=True)
        if os.path.getsize(out) <= max_kb * 1024:
            break
    b64 = base64.b64encode(open(out, "rb").read()).decode()
    dl = f' data-l="{lang}"' if lang else ""
    return (f'<figure{dl} style="margin:16px 0"><img class="fig"{dl} alt="" src="data:image/png;base64,{b64}">'
            f'<figcaption style="color:var(--mute);font-size:14px;margin-top:6px" data-t="{cap_key}"></figcaption></figure>')


def about():
    # Delay histogram: one picture per language (delays_fig.py); CSS shows the one matching <html lang>.
    img = ""
    for lang in ("en", "uk"):
        f = os.path.join("results_west", f"delays_{lang}.png")
        if os.path.exists(f):
            img += (f'<img class="fig" data-l="{lang}" alt="" '
                    f'src="data:image/png;base64,{base64.b64encode(open(f, "rb").read()).decode()}">')
    if not img and os.path.exists(os.path.join("results_west", "delays.png")):
        f = os.path.join("results_west", "delays.png")
        img = f'<img class="fig" alt="" src="data:image/png;base64,{base64.b64encode(open(f, "rb").read()).decode()}">'
    imp_img = ""
    f = os.path.join("results", "feat_importance.png")
    if os.path.exists(f):
        imp_img = f'<img class="fig" alt="Feature importance" src="data:image/png;base64,{base64.b64encode(open(f, "rb").read()).decode()}">'
    # Jury pictures (explain_auc.py, explain_lift.py): shrunk copies in site/web/img/, embedded below the AUC and lift numbers.
    jury = "".join(jury_fig(src, cap) for src, cap in
                   (("auc_explained.png", "fig_auc"), ("lift_explained.png", "fig_lift")))
    # Rejected feature (night_rh_fig.py): one picture per language, CSS shows the one matching <html lang>.
    rh = "".join(jury_fig(f"night_rh_{lang}.png", "fig_rh", lang=lang) for lang in ("en", "uk"))
    body = f"""<main class="wrap"><h1 data-t="ab_t" style="font-size:36px"></h1>
<h2 data-t="ab_what_t"></h2><p data-t="ab_what"></p>{img}
<h2 data-t="ab_data_t"></h2><ul data-t="ab_data"></ul>
<h2 data-t="ab_m_t"></h2><ul data-t="ab_m"></ul>{jury}{imp_img}
<h2 data-t="ab_f_t"></h2><ul data-t="ab_f"></ul>
<h2 data-t="ab_x_t"></h2><p data-t="ab_x"></p>{rh}
<h2 data-t="ab_l_t"></h2><ul data-t="ab_l"></ul>
<details class="gl"><summary data-t="gl_t"></summary><ul data-t="gl"></ul></details>
<h2 data-t="ab_who_t"></h2><p data-t="ab_who"></p></main><footer data-t="foot"></footer>"""
    return page("about", "About · Sleeping Fire", body, f"<style>{FIG_CSS}</style>", FIG_JS)


# Figure viewer for phones: figure labels are small at 390 px, so a tap opens the
# picture full screen. Tap the picture = zoom 2x (scroll to move), tap outside /
# the close button / Esc = close. Own code, no libraries.
FIG_CSS = """img.fig{cursor:zoom-in}
#figbox{position:fixed;inset:0;z-index:100;background:rgba(7,10,18,.94);display:none;overflow:auto;
-webkit-overflow-scrolling:touch;overscroll-behavior:contain}
#figbox.on{display:block}
#figbox .w{min-height:100%;display:flex;align-items:center;justify-content:center;padding:56px 8px 16px;box-sizing:border-box}
#figbox img{width:100%;max-width:1400px;height:auto;background:#fff;border-radius:4px;cursor:zoom-in}
#figbox.z .w{display:block}#figbox.z img{width:220%;max-width:none;cursor:zoom-out}
#figbox button{position:fixed;top:8px;right:8px;width:48px;height:48px;border-radius:24px;border:1px solid #fff4;
background:#070A12cc;color:#fff;font-size:26px;line-height:1;cursor:pointer;z-index:101}
details.gl{margin:28px 0;border:1px solid #4FD1FF44;border-radius:10px;padding:0 14px}
details.gl summary{min-height:44px;display:flex;align-items:center;cursor:pointer;font-weight:600;font-size:18px}
details.gl li{margin:8px 0;overflow-wrap:anywhere}"""

FIG_JS = """<div id="figbox" role="dialog" aria-modal="true" aria-label="Figure"><button type="button" aria-label="Close">&times;</button><div class="w"><img alt=""></div></div>
<script>(function(){const b=document.getElementById('figbox'),im=b.querySelector('img'),x=b.querySelector('button');
let last=null;function close(){b.classList.remove('on','z');document.body.style.overflow='';im.removeAttribute('src');if(last)last.focus();}
document.querySelectorAll('img.fig').forEach(f=>{f.tabIndex=0;f.setAttribute('role','button');
const open=()=>{last=f;im.src=f.src;im.alt=f.alt;b.classList.add('on');b.scrollTo(0,0);document.body.style.overflow='hidden';x.focus();};
f.addEventListener('click',open);f.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open();}});});
im.addEventListener('click',e=>{e.stopPropagation();b.classList.toggle('z');});
x.addEventListener('click',e=>{e.stopPropagation();close();});b.addEventListener('click',close);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&b.classList.contains('on'))close();});})();</script>"""


def settings():
    body = """<main class="wrap" style="max-width:560px"><h1 data-t="st_t" style="font-size:36px"></h1><div class="card" id="f">
<label class="row"><span data-t="st_lang"></span><select name="lang"><option value="en">English</option><option value="uk">Українська</option></select></label>
<label class="row"><span data-t="st_units"></span><select name="units"><option value="metric" data-t="u_metric"></option><option value="imperial" data-t="u_imp"></option></select></label>
<label class="row"><span data-t="st_theme"></span><select name="theme"><option value="auto" data-t="th_auto"></option><option value="light" data-t="th_light"></option><option value="dark" data-t="th_dark"></option></select></label>
<label class="row"><span data-t="st_start"></span><select name="start"><option value="demo" data-t="ds_demo"></option><option value="live" data-t="ds_live"></option></select></label>
<label class="row"><span data-t="st_min"></span><select name="min"><option value="2" data-t="lv2"></option><option value="4" data-t="lv4"></option><option value="8" data-t="lv8"></option></select></label>
<div style="padding:12px 0 2px;font-weight:600" data-t="st_layers"></div>
<label class="row"><span data-t="l_zones"></span><input type="checkbox" name="zones"></label>
<label class="row"><span data-t="l_sleep"></span><input type="checkbox" name="sleeping"></label>
<label class="row"><span data-t="l_quick"></span><input type="checkbox" name="quick"></label>
<label class="row"><span data-t="l_none"></span><input type="checkbox" name="no_strike"></label>
<label class="row"><span data-t="l_unt"></span><input type="checkbox" name="untested"></label>
<label class="row" style="border:0"><span data-t="l_flash"></span><input type="checkbox" name="flash"></label>
</div><a class="btn ghost" href="#" id="reset" data-t="st_reset"></a></main><div class="toast" id="toast" data-t="st_saved"></div>"""
    js = """<script>
const f=document.getElementById('f');
f.querySelectorAll('select,input').forEach(e=>{const v=ST[e.name];if(e.type==='checkbox')e.checked=!!v;else e.value=String(v);
 e.addEventListener('change',()=>{ST[e.name]=e.type==='checkbox'?e.checked:(e.name==='min'?+e.value:e.value);save(ST);
  if(e.name==='theme'){if(ST.theme==='auto')document.documentElement.removeAttribute('data-theme');else document.documentElement.setAttribute('data-theme',ST.theme)}
  applyT();const t=document.getElementById('toast');t.classList.add('show');setTimeout(()=>t.classList.remove('show'),1200)})});
document.getElementById('reset').onclick=e=>{e.preventDefault();try{localStorage.removeItem('sf_settings')}catch(_){}location.reload()};
</script>"""
    return page("settings", "Settings · Sleeping Fire", body, scripts=js)


MAP_CSS = """
body{height:100dvh;display:flex;flex-direction:column;overflow:hidden}
#map{flex:1;background:var(--sea)}
#veil{position:fixed;inset:0;z-index:5000;background:var(--bg);display:grid;place-items:center;transition:opacity 1.6s cubic-bezier(.4,0,.2,1)}
#veil.off{opacity:0;pointer-events:none}
#veil svg{width:72px;height:72px;animation:vp 1.6s ease-in-out infinite}
@keyframes vp{0%,100%{transform:scale(.92);opacity:.75}50%{transform:scale(1.04);opacity:1}}
@media (prefers-reduced-motion:reduce){#veil{transition:opacity .3s}#veil svg{animation:none}}
.maplibregl-map{font:inherit;background:var(--sea)}
#tp{top:182px;left:50%;transform:translateX(-50%);display:none;align-items:center;gap:8px;padding:6px 10px;width:min(92vw,420px)}
#tp.on{display:flex}#tp button{border:0;background:var(--btn);color:var(--btnt);border-radius:10px;width:44px;height:44px;flex:none;font-size:16px;cursor:pointer}
#tp input{flex:1;min-width:0;height:44px;margin:0;accent-color:var(--accent)}#tp span{font-size:12px;color:var(--mute);min-width:74px;text-align:right;font-variant-numeric:tabular-nums}
.ctl{position:absolute;z-index:900;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:12px;
 box-shadow:0 2px 10px #0002;font-size:14px}
#ds{top:138px;left:50%;transform:translateX(-50%);display:flex;padding:3px}
#ds button{border:0;background:transparent;color:var(--mute);font:inherit;font-size:13px;padding:7px 10px;border-radius:9px;cursor:pointer;white-space:nowrap}
#ds button.on{background:#c2410c;color:#fff}
#srch{top:100px;left:56px;right:130px;max-width:340px;display:flex;gap:4px;padding:3px}
#srch input{flex:1;min-width:0;min-height:44px;box-sizing:border-box;font:inherit;font-size:14px;border:0;background:transparent;color:var(--ink);padding:6px 8px;outline:none}
#srch button{border:0;background:var(--btn);color:var(--btnt);border-radius:9px;padding:0 10px;min-width:44px;min-height:44px;flex:none;font-size:14px;cursor:pointer}
#srch #me{background:transparent;color:var(--ink);font-size:17px}
#lyb{top:64px;right:12px;padding:8px 12px;cursor:pointer;border:1px solid var(--line)}
#tpb{top:64px;left:56px;padding:8px 12px;cursor:pointer;font-weight:600}
.acts{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 2px}.acts a,.acts button{font:inherit;font-size:13px;padding:7px 10px;border-radius:9px;
 border:1px solid var(--line);background:var(--bg);color:var(--ink);text-decoration:none;cursor:pointer}
.row{display:flex;gap:10px;align-items:center;padding:9px 0;border-bottom:1px solid var(--line);cursor:pointer}
.row b.n{width:22px;color:var(--mute)}.row .m{flex:1;font-size:13px;color:var(--mute)}.row .m b{color:var(--ink);font-size:15px}
.ok{color:#2b8a3e}.warn{color:#e8590c}
#lyp{top:104px;right:12px;padding:6px 12px;display:none;min-width:220px}
#lyp .lyh{display:flex;justify-content:space-between;align-items:center;padding:4px 0 2px}#lypx{border:0;background:var(--line);color:var(--ink);border-radius:50%;width:44px;height:44px;font-size:18px;cursor:pointer}
@media (max-width:640px){#lyp{top:60px;left:12px;right:12px;max-height:calc(100dvh - 190px);overflow:auto}}
#lyp label{display:flex;align-items:center;gap:8px;padding:6px 0;min-height:44px;box-sizing:border-box}#lyp input{width:20px;height:20px;flex:none}
.dot{display:inline-block;width:12px;height:12px;border-radius:50%}
#leg{left:12px;right:12px;bottom:14px;padding:8px 12px;max-width:430px;margin:0 auto}
#leg .lh{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:12px;font-weight:600;cursor:pointer}
#legx{border:0;background:none;color:var(--ink);font-size:18px;line-height:1;cursor:pointer;padding:4px 8px;margin:-4px -8px -4px 0}
#leg.min .bar,#leg.min #note,#leg.min #legs{display:none!important}#leg.min{right:auto;margin:0}
#legq{border:1px solid var(--line);background:none;color:var(--ink);border-radius:50%;width:24px;height:24px;font:inherit;font-size:13px;font-weight:700;cursor:pointer;margin-right:8px;padding:0}
#legs{font-size:12px;color:var(--ink);margin-top:4px}

/* Телефон як у сайтів погоди (Олекса 08.11: «дуже все один на одному»): зверху лише пошук на всю ширину,
   під ним перемикач грозa/наживо; «Перевірити першими» й «Шари» — круглі кнопки праворуч; зум — пальцями;
   програвач — унизу над легендою. */
@media (max-width:640px){
 .maplibregl-ctrl-top-left{display:none}
 #srch{top:60px;left:12px;right:12px;max-width:none;border-radius:14px;padding:4px}
 #srch input{font-size:15px}
 #ds{top:112px;left:12px;transform:none;padding:3px;border-radius:12px}
 #ds button{font-size:12px;padding:6px 9px}
 #tpb,#lyb{left:auto;right:12px;width:46px;height:46px;padding:0;border-radius:50%;display:grid;place-items:center;
  box-shadow:0 2px 10px rgba(0,0,0,.18)}
 #tpb span,#lyb span{display:none}
 #tpb .si,#lyb .si{width:22px;height:22px}
 #tpb{top:112px}#lyb{top:166px}
 #tp{top:auto;bottom:70px;width:calc(100vw - 24px)}
 #leg{bottom:12px;padding:8px 12px}
 /* Thumb-sized tap targets (>= 44 px) without making the legend header taller: the hit area grows,
    negative margins keep the look. The "?" ring is drawn as a 24 px circle inside the 44 px button. */
 #ds button{min-height:44px}
 #legq{width:44px;height:44px;border:0;margin:-10px 0 -10px -10px;
  background:radial-gradient(circle,transparent 11px,var(--line) 11.5px 12.5px,transparent 13px)}
 #legx{min-width:44px;min-height:44px;margin:-12px -12px -12px 0}
}
.bar{display:flex;gap:4px;margin-top:5px}.bar span{flex:1;font-size:12px;padding-top:9px;position:relative;color:var(--mute)}
.bar span:before{content:"";position:absolute;top:0;left:0;right:0;height:7px;border-radius:4px;background:var(--c)}
#note{font-size:12px;color:var(--mute);margin-top:5px}
#sheet{left:0;right:0;bottom:0;border-radius:18px 18px 0 0;padding:14px 18px 22px;max-height:62dvh;overflow:auto;display:none;
 max-width:520px;margin:0 auto;z-index:1100;font-size:15px}
#sheet h3{margin:0 0 2px;font-size:19px}#sheet .sub{color:var(--mute);font-size:13px;margin-bottom:8px}#sheet .sub.hint{font-size:12px;margin-top:-4px;font-style:italic}
#sheet table{width:100%;border-collapse:collapse}#sheet td{padding:6px 0;border-bottom:1px solid var(--line);vertical-align:top}
#sheet td:last-child{text-align:right;font-weight:600}
#sheet .x{float:right;border:0;background:var(--line);color:var(--ink);border-radius:50%;width:44px;height:44px;font-size:18px;cursor:pointer}
.pill{display:inline-block;padding:2px 8px;border-radius:20px;color:#fff;font-size:12px;font-weight:700}
.exp{background:#fff3bf;color:#5c3c00;border-radius:8px;padding:5px 8px;font-size:13px;margin:4px 0 8px;text-align:left!important;font-weight:500!important}
.maplibregl-ctrl-group{background:var(--card);border:1px solid var(--line)}.maplibregl-ctrl-group button+button{border-top-color:var(--line)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .maplibregl-ctrl-icon{filter:invert(1)}}:root[data-theme="dark"] .maplibregl-ctrl-icon{filter:invert(1)}
#sheet h4{margin:14px 0 4px;font-size:14px;color:var(--mute);font-weight:600}
#intro{position:fixed;inset:0;z-index:1200;background:#0008;display:none;align-items:center;justify-content:center;padding:16px}
#intro.on{display:flex}
.ic{background:var(--card);color:var(--ink);border-radius:18px;max-width:380px;width:100%;padding:20px 20px 16px;box-shadow:0 8px 30px #0005}
.ic .ie{line-height:1;display:inline-grid;place-items:center;width:58px;height:58px;border-radius:18px;background:color-mix(in srgb,var(--accent) 13%,transparent);color:var(--accent)}.ic .ie .si{width:32px;height:32px}.ic h3{margin:10px 0 8px;font-size:20px}.ic p{margin:0 0 6px;font-size:15px;line-height:1.45}
.idots{margin-top:12px}.idots span{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--line);margin-right:6px}
.idots span.on{background:var(--accent)}
.ia{display:flex;justify-content:space-between;align-items:center;margin-top:12px}
.ia button{font:inherit;border:0;border-radius:10px;padding:9px 14px;min-height:44px;min-width:44px;cursor:pointer;background:transparent;color:var(--mute)}
.ia button.pri{background:var(--btn);color:var(--btnt);font-weight:600}
"""

MAP_JS = r"""
const COL={1:'#fcc419',2:'#fd7e14',4:'#e03131',8:'#7c0a0a'},LV=[2,4,8];
const FK={sleeping:{c:'#5c0000',r:6,ring:'#ff922b'},quick:{c:'#6c6c6c',r:4.5,ring:'#fff'},no_strike:{c:'#fff',r:4,ring:'#444'}};
const imp=ST.units==='imperial',loc=ST.lang==='uk'?'uk-UA':'en-US';
const UK=ST.lang==='uk',un=(e,u)=>' '+(UK?u:e),nf=(v,d)=>v.toLocaleString(loc,{maximumFractionDigits:d,minimumFractionDigits:d});
const U={t:c=>imp?Math.round(c*9/5+32)+'°F':Math.round(c)+'°C',mm:m=>imp?nf(m/25.4,2)+un('in','дюйм'):nf(m,1)+un('mm','мм'),
 m:v=>imp?nf(v*3.281,0)+un('ft','фт'):nf(v,0)+un('m','м'),
 a:v=>imp?nf(v*.3861,0)+un('mi²','миль²'):nf(v,0)+un('km²','км²'),
 ac:v=>v==null?'—':imp?nf(v,1)+un('acres','акрів'):nf(v*.4047,1)+un('ha','га'),
 d:s=>new Date(s.endsWith('Z')||s.includes('+')?s:s+'Z').toLocaleString(loc,{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23',timeZone:'UTC'})+' UTC',
 dur:h=>h>=36?nf(h/24,1)+' '+T('days'):nf(h,1)+' '+T('hours')};
const css=v=>getComputedStyle(document.documentElement).getPropertyValue(v).trim();
// Олекса 11.11: «плавна зміна розміру, плавне малювання, як Google Maps». MapLibre (WebGL): зум безперервний,
// кожен кадр малює відеокарта — без перемальовування стрибком після зуму, значки не зникають і не з'являються.
// Зум тут на 1 менший, ніж був у Leaflet (плитка 512 px): Leaflet 6 = MapLibre 5.
const map=new maplibregl.Map({container:'map',center:[-121.5,41.6],zoom:5,minZoom:1,maxZoom:13,attributionControl:false,
 dragRotate:false,pitchWithRotate:false,touchPitch:false,
 style:{version:8,sources:{},layers:[{id:'sea',type:'background',paint:{'background-color':css('--sea')}}]}});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.NavigationControl({showCompass:false}),'top-left');
// Розмір кіл і ліній росте з масштабом плавно (а не стрибком на цілих рівнях).
const R=r=>['interpolate',['linear'],['zoom'],1,typeof r==='number'?r*.75:['*',.75,r],5,r,11,typeof r==='number'?r*1.9:['*',1.9,r]];
const FC=f=>({type:'FeatureCollection',features:f||[]}),PT=(lat,lon,p)=>({type:'Feature',geometry:{type:'Point',coordinates:[lon,lat]},properties:p||{}});
let READY=false,ANIMON=false;
const FIRE_SVG=`<svg viewBox='0 0 24 24'><path fill='#ff6b1a' d='M12 2c.9 4 6 6.2 6 12a6 6 0 0 1-12 0c0-3 1.7-4.8 2.6-7.2 1.6 1.1 2.6 2.7 2.6 4.7 1.3-2.6 1.6-5.6.8-9.5z'/><path fill='#ffd43b' d='M12 12.5c.7 1.8 2.6 2.8 2.6 5a2.6 2.6 0 0 1-5.2 0c0-1.4.8-2.2 1.2-3.3.6.5 1 1.2 1 2 .6-1.2.7-2.3.4-3.7z'/></svg>`,BOLT_SVG=`<svg viewBox='0 0 24 24'><path fill='#ffd43b' stroke='#7a5a00' stroke-width='.8' stroke-linejoin='round' d='M13.5 1.5 4 13.5h6.5L9 22.5l10-13h-6.8z'/></svg>`;
let cur=ST.start in DATA?ST.start:'live',groups={};
function inRing(x,y,r){let o=false;for(let i=0,j=r.length-1;i<r.length;j=i++){const[xi,yi]=r[i],[xj,yj]=r[j];
 if((yi>y)!=(yj>y)&&x<(xj-xi)*(y-yi)/(yj-yi)+xi)o=!o}return o}
const inZone=(lon,lat,z)=>inRing(lon,lat,z.geometry.coordinates[0])&&!z.geometry.coordinates.slice(1).some(h=>inRing(lon,lat,h));
const ll2=(a,b)=>Math.abs(a).toFixed(2)+'°'+(a<0?'S':'N')+' '+Math.abs(b).toFixed(2)+'°'+(b<0?'W':'E');
document.addEventListener('keydown',e=>{if(e.key==='Escape')document.getElementById('sheet').style.display='none'});
const tr=(k,v)=>`<tr><td>${T(k)}</td><td>${v}</td></tr>`;
function cellRows(lat,lng){const c=DATA[cur].cells[Math.floor(lng*10)+','+Math.floor(lat*10)];
 if(!c)return null;const[n,f,h,rn,t,e,l,k]=c;
 return (k===0?`<tr><td colspan="2" class="exp">⚠ ${T('exp')}</td></tr>`:'')+(c[8]===0?`<tr><td colspan="2" class="exp">⚠ ${T('no_w')}</td></tr>`:'')+tr('flashes',n)+tr('p_sleep',nf(h,2)+'%')+tr('p_fire',nf(f,1)+'%')+tr('rain',U.mm(rn))+tr('heat',U.t(t))+tr('elev',U.m(e))+tr('last',U.d(l))}
const now=()=>cur==='demo'?new Date(DATA.demo.stats.window_end).getTime():Date.now();
const pd=l=>new Date(l.endsWith('Z')||l.includes('+')?l:l+'Z');
function agoTxt(l){const h=(now()-pd(l))/36e5;return h>=0?` · ${U.dur(Math.round(h))} ${T('ago')}`:''}
function watchTxt(l){const e=new Date(pd(l).getTime()+72*36e5),open=e.getTime()>now();
 return U.d(e.toISOString().slice(0,16))+`<br><small class="${open?'warn':'ok'}">${T(open?'w_open':'w_closed')}</small>`}
function acts(lat,lon,hash){const q=lat.toFixed(4)+','+lon.toFixed(4);
 return `<div class="acts"><a href="https://www.google.com/maps/search/?api=1&query=${q}" target="_blank" rel="noopener">📍 ${T('gmaps')}</a>
 <button onclick="cp('${q}')">📋 ${T('copy')}</button><button onclick="cp(location.href.split('#')[0]+'#ds='+cur+'&${hash}')">🔗 ${T('share')}</button></div>`}
function cp(t){(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(()=>toast(T('copied'))).catch(()=>prompt('',t))}
function toast(t){let e=document.getElementById('tst');if(!e){e=document.createElement('div');e.id='tst';e.className='toast';document.body.appendChild(e)}
 e.textContent=t;e.classList.add('show');setTimeout(()=>e.classList.remove('show'),1200)}
function topZones(){return DATA[cur].zones.features.filter(z=>z.properties.level>=2)
 .sort((a,b)=>b.properties.risk_max-a.properties.risk_max||b.properties.flashes-a.properties.flashes).slice(0,25)}
function dl(name,text,type){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;
 document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},500)}
function exportGPX(){const z=topZones();dl('sleeping-fire-'+cur+'.gpx','<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="Sleeping Fire" xmlns="http://www.topografix.com/GPX/1/1">\n'+
 z.map((f,i)=>{const p=f.properties;return `<wpt lat="${p.peak[0]}" lon="${p.peak[1]}"><name>${i+1}. Zone ${p.id} x${p.risk_max}</name><desc>level x${p.level}, ${p.area_km2} km2, ${p.flashes} flashes, last strike ${p.last}</desc></wpt>`}).join('\n')+'\n</gpx>','application/gpx+xml')}
function exportCSV(){const z=topZones();dl('sleeping-fire-'+cur+'.csv','rank,zone,level,risk_x_avg,lat,lon,area_km2,flashes,sleep_chance_pct,last_strike_utc,watch_until_utc\n'+
 z.map((f,i)=>{const p=f.properties;return [i+1,p.id,p.level,p.risk_max,p.peak[0],p.peak[1],p.area_km2,p.flashes,p.sleep_p,p.last,new Date(pd(p.last).getTime()+72*36e5).toISOString()].join(',')}).join('\n'),'text/csv')}
function topCard(){const z=topZones();let h=`<h3>🎯 ${T('top')}</h3><div class="sub">${T('top_s')}</div>`;
 if(!z.length)h+=`<p>${T('none_top')}</p>`;
 z.forEach((f,i)=>{const p=f.properties;h+=`<div class="row" onclick="goZone(${p.id})"><b class="n">${i+1}</b><span class="pill" style="background:${COL[p.level]}">×${nf(p.risk_max,1)}</span>
  <div class="m"><b>${T('zone')} #${p.id}</b>${p.trained===false||p.weather===false?` ⚠`:''} · ${U.a(p.area_km2)}<br>${ll2(p.peak[0],p.peak[1])} · ${U.d(p.last)}</div></div>`});
 if(z.length)h+=`<div class="acts"><button onclick="exportGPX()">⬇ ${T('gpx')}</button><button onclick="exportCSV()">⬇ ${T('csv')}</button></div>`;sheet(h)}
function goZone(id){const z=DATA[cur].zones.features.find(f=>f.properties.id===id);if(z)showZone(z)}
// A shared zone link is z=lat,lng,level of the peak: the id is only a rank and moves with every update.
// Order: same peak and level (smoothing can leave a peak just outside its outline), then the same level
// around that point, then the strongest zone around it. Zones are nested, so the point alone is not enough.
// No zone there any more: show the spot. An old z=<number> link opens nothing rather than a wrong zone.
const zoneHash=p=>markHash('z',p.peak)+','+p.level;
function openZoneLink(v){const m=/^(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?),(\d+)$/.exec(v||'');if(!m)return;
 const lat=+m[1],lng=+m[2],L=+m[3];if(Math.abs(lat)>85||Math.abs(lng)>180)return;
 const F=DATA[cur].zones.features,around=F.filter(f=>inZone(lng,lat,f)).sort((a,b)=>b.properties.level-a.properties.level);
 const z=F.find(({properties:p})=>p.level===L&&samePt(p.peak,lat,lng))||around.find(f=>f.properties.level===L)||around[0];
 if(z)showZone(z);else goSpot(lat,lng)}
function showZone(z){
 const c=z.geometry.coordinates.flat(Infinity);let a=[180,90,-180,-90];
 for(let i=0;i<c.length;i+=2)a=[Math.min(a[0],c[i]),Math.min(a[1],c[i+1]),Math.max(a[2],c[i]),Math.max(a[3],c[i+1])];
 map.fitBounds([[a[0],a[1]],[a[2],a[3]]],{maxZoom:8,padding:{top:30,left:20,right:20,bottom:Math.round(innerHeight*.4)}});zoneCard(z,{lat:z.properties.peak[0],lng:z.properties.peak[1]})}
function spotCard(ll){const c=cellRows(ll.lat,ll.lng);sheet(`<h3>${T('spot')}</h3><div class="sub">${ll2(ll.lat,ll.lng)}</div>`+(c?`<table>${c}</table>`:`<p>${T('nothing')}</p>`))}
// A shared marker link carries coordinates, not a list index: indexes move with every data update.
// c = a fire from the caught log (any sighting of that place), f = a NASA fire. If the marker is gone,
// show the spot; a fire link waits for the hourly server list, which can arrive after the first draw.
let WAITF=null;
const samePt=(p,lat,lng)=>Math.abs(p[0]-lat)<.0001&&Math.abs(p[1]-lng)<.0001;
const markHash=(k,p)=>k+'='+p[0].toFixed(4)+','+p[1].toFixed(4);
function goMark(k,v){const m=/^(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)$/.exec(v||'');if(!m)return;
 const lat=+m[1],lng=+m[2];if(Math.abs(lat)>85||Math.abs(lng)>180)return;
 const same=p=>samePt(p,lat,lng);
 const i=k==='c'?CPLACE.findIndex(g=>g.some(same)):(DATA[cur].active||[]).findIndex(same);
 moveTo(lat,lng);
 WAITF=null;if(i>=0){(k==='c'?CCARD:ACARD)[i]();return}
 if(k==='f')WAITF=v;
 pinSpot(lat,lng)}
function moveTo(lat,lng){map.jumpTo({center:[lng,lat],zoom:8});map.panBy([0,Math.round(innerHeight*.2)],{duration:0})}
function pinSpot(lat,lng){src('pin',FC([PT(lat,lng)]));spotCard({lat:lat,lng:lng})}
function goSpot(lat,lng){moveTo(lat,lng);pinSpot(lat,lng)}
function sheet(h){const s=document.getElementById('sheet');s.innerHTML=`<button class="x" onclick="this.parentNode.style.display='none'" aria-label="close">✕</button>`+h;s.style.display='block'}
function thinTxt(la,lo){const r=THIN.find(t=>lo>=t[0][0]&&lo<t[0][2]&&la>=t[0][1]&&la<t[0][3]);
 return r&&r[1]!=null&&!r[2]?`<div class="exp">⚠ ${T('thin').replace('{n}',r[1]).replace('{f}',plural(r[1],T('thin_f')))}</div>`:''}
// Word form for a count: 'one|other' (en) or 'one|few|many' (uk: 1, 21 / 2-4, 22-24 / 5-20, 11-14).
function plural(n,forms){const f=forms.split('|');if(f.length<3)return f[n===1?0:1];const t=n%10,h=n%100;
 return f[t===1&&h!==11?0:t>=2&&t<=4&&(h<12||h>14)?1:2]}
function zoneCard(z,ll){const p=z.properties,F=DATA[cur].fires||[];
 const inside=F.filter(f=>inZone(f.lon,f.lat,z)),cnt=k=>inside.filter(f=>f.kind===k).length;
 let h=`<h3>${T('zone')} #${p.id} <span class="pill" style="background:${COL[p.level]}">${T('lv'+p.level)}</span></h3>
 <div class="sub">${ll2(p.peak[0],p.peak[1])}</div>${p.why&&p.why.length?`<div class="sub why">${T('why')}: ${p.why.map((k,i)=>T('w_'+k)+(p.why_push&&p.why_push[i]!=null?' <b>+'+nf(p.why_push[i],2)+'</b>':'')).join(' · ')}</div>${p.why_push&&p.why_push.length?`<div class="sub hint">${T('why_h')}</div>`:''}`:''}${p.trained===false?`<div class="exp">⚠ ${T('exp')}</div>`:''}${p.weather===false?`<div class="exp">⚠ ${T('no_w')}</div>`:''}${thinTxt(p.peak[0],p.peak[1])}${acts(p.peak[0],p.peak[1],zoneHash(p))}<table>`+
 tr('area',U.a(p.area_km2))+tr('flashes',p.flashes.toLocaleString(loc))+tr('peak','×'+nf(p.risk_max,1)+' '+T('avg').replace('× ',''))+
 tr('p_sleep',T('up_to')+' '+nf(p.sleep_p,2)+'%')+tr('p_fire',T('up_to')+' '+nf(p.fire_p,1)+'%')+
 tr('rain',T('mean')+' '+U.mm(p.rain_mm)+' · '+T('max')+' '+U.mm(p.rain_max))+tr('heat',U.t(p.tmax))+
 tr('elev',U.m(p.elev_min)+' – '+U.m(p.elev_max))+tr('last',U.d(p.last)+agoTxt(p.last))+tr('watch',watchTxt(p.last));
 if(F.length)h+=tr('later',`<span style="color:#c92a2a">● ${cnt('sleeping')}</span> &nbsp;<span style="color:#777">● ${cnt('quick')}</span>`);
 h+='</table>';history.replaceState(null,'','#ds='+cur+'&'+zoneHash(p));const c=cellRows(ll.lat,ll.lng);if(c)h+=`<h4>${T('spot')}</h4><table>${c}</table>`;sheet(h)}
function fireCard(f){const e=T('e_'+f.kind).replace('{d}',f.delay_h==null?'':U.dur(f.delay_h));
 sheet(`<h3>🔥 ${f.name}</h3><div class="sub"><span class="pill" style="background:${FK[f.kind].c==='#fff'?'#888':FK[f.kind].c}">${T('k_'+f.kind)}</span> · ${f.state}</div>
 <p style="margin:6px 0">${e}</p><table>${tr('found',U.d(f.found))+tr('size',U.ac(f.acres))+
 tr('in_zone',f.zone?`<span class="pill" style="background:${COL[f.zone]}">${T('lv'+f.zone)}</span>`:T('outside'))}
 ${f.kind!=='no_strike'?`<tr><td colspan="2" style="text-align:left;font-weight:400;color:var(--mute)">${T(f.this_storm?'storm_yes':'storm_no')}</td></tr>`:''}</table>`)}
let FLT=[],TP=1440,TT=null,TMIN=0,ZF=[],UF=[],FIRES=[],ACARD=[],CCARD=[],CPLACE=[],ANIM=[],VIS={};
const GL={zones:['zones-f','zones-l'],flash:['flash'],quick:['quick'],no_strike:['no_strike'],sleeping:['sleeping'],active:['active'],caught:['caught'],untested:['unt-f','unt-l'],storm:[]},AK={animF:'f',animS:'s'};
const src=(id,d)=>map.getSource(id).setData(d);
function setVis(k,on){VIS[k]=on;(GL[k]||[]).forEach(l=>map.getLayer(l)&&map.setLayoutProperty(l,'visibility',on?'visible':'none'));
 const g=Object.keys(VIS).filter(x=>VIS[x]);Object.keys(AK).forEach(l=>map.getLayer(l)&&map.setFilter(l,['all',['==',['get','k'],AK[l]],['in',['get','g'],['literal',g]]]))}
// Значки вогню й блискавок — картинки на відеокарті (символьні шари): не налазять один на одного (як на сайтах погоди),
// найсильніші першими; при зумі з'являються й ховаються плавно.
function svgImg(svg,glow,id){return new Promise(ok=>{const im=new Image();im.onload=()=>{const c=document.createElement('canvas');c.width=c.height=64;
 const x=c.getContext('2d');x.shadowColor=glow;x.shadowBlur=id==='bolt'?10:5;x.drawImage(im,8,8,48,48);map.addImage(id,x.getImageData(0,0,64,64),{pixelRatio:2});ok()};
 im.onerror=ok;im.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg.replace('<svg ',`<svg xmlns='http://www.w3.org/2000/svg' width='48' height='48' `))})}
async function initLayers(){const S=(id,d)=>map.addSource(id,{type:'geojson',data:d||FC(),tolerance:.3}),A=o=>map.addLayer(o);
 S('land',{type:'Feature',properties:{},geometry:{type:'MultiPolygon',coordinates:BASE.land.map(p=>p.map(unpack))}});
 S('lines',{type:'Feature',properties:{},geometry:{type:'MultiLineString',coordinates:BASE.lines.map(unpack)}});
 S('trains',FC(TRAINS.map(b=>({type:'Feature',properties:{},geometry:{type:'LineString',coordinates:[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]],[b[0],b[1]]]}}))));
 ['zones','unt','flash','fires','active','caught','anim','pin'].forEach(k=>S(k));
 {const c=document.createElement('canvas');c.width=c.height=16;const x=c.getContext('2d');x.strokeStyle='rgba(112,72,232,.8)';x.lineWidth=2;
  [[-16,16,16,-16],[0,32,32,0],[-8,24,24,-8],[8,40,40,8]].forEach(q=>{x.beginPath();x.moveTo(q[0],q[1]);x.lineTo(q[2],q[3]);x.stroke()});map.addImage('hatch',x.getImageData(0,0,16,16),{pixelRatio:2})}
 A({id:'land',type:'fill',source:'land',paint:{'fill-color':css('--land')}});
 A({id:'land-l',type:'line',source:'land',paint:{'line-color':css('--border'),'line-width':R(1)}});
 A({id:'lines',type:'line',source:'lines',paint:{'line-color':css('--border'),'line-width':R(.6),'line-dasharray':[3,3]}});
 const lc=['match',['get','level'],1,COL[1],2,COL[2],4,COL[4],COL[8]];
 // SV1v: outside the trained regions - hatched, dashed purple frame, off by default; the card says the model was not checked here
 A({id:'unt-f',type:'fill',source:'unt',paint:{'fill-pattern':'hatch','fill-opacity':.85}});
 A({id:'unt-l',type:'line',source:'unt',paint:{'line-color':'#7048e8','line-width':R(1.5),'line-dasharray':[3,2]}});
 A({id:'zones-f',type:'fill',source:'zones',paint:{'fill-color':lc,'fill-opacity':['case',['==',['get','level'],1],.28,.42]}});
 A({id:'zones-l',type:'line',source:'zones',paint:{'line-color':lc,'line-width':R(1.5),'line-opacity':.95}});
 A({id:'trains',type:'line',source:'trains',paint:{'line-color':'#c2410c','line-width':R(1.5),'line-opacity':.7,'line-dasharray':[4,3.3]}});
 A({id:'flash',type:'circle',source:'flash',paint:{'circle-color':'#3b8fd9','circle-radius':R(1.2),'circle-opacity':.45}});
 ['quick','no_strike','sleeping'].forEach(k=>A({id:k,type:'circle',source:'fires',filter:['==',['get','kind'],k],
  paint:{'circle-color':FK[k].c,'circle-radius':R(FK[k].r),'circle-stroke-color':FK[k].ring,'circle-stroke-width':1.5}}));
 A({id:'active',type:'circle',source:'active',paint:{'circle-color':'#ff6b1a','circle-radius':R(1.8),'circle-opacity':.7}});
 A({id:'caught',type:'circle',source:'caught',paint:{'circle-color':['case',['get','burn'],'#c92a2a','#6d6458'],'circle-radius':R(9),
  'circle-stroke-color':['case',['get','burn'],'#ffd43b','#adb5bd'],'circle-stroke-width':3}});
 await Promise.all([svgImg(FIRE_SVG,'#ff6b1a','fire'),svgImg(BOLT_SVG,'#ffd43b','bolt')]);
 const sym=(id,img,off)=>A({id:id,type:'symbol',source:'anim',filter:['==',['get','k'],AK[id]],
  layout:{'icon-image':img,'icon-size':['interpolate',['linear'],['zoom'],1,['*',.8,['get','sz']],5,['get','sz'],11,['*',1.3,['get','sz']]],
   'icon-offset':off,'icon-padding':16,'symbol-sort-key':['get','o']},paint:{'icon-opacity':1,'icon-opacity-transition':{duration:0}}});
 sym('animS','bolt',[0,0]);sym('animF','fire',[0,-7]);
 A({id:'pin',type:'circle',source:'pin',paint:{'circle-color':'#1c7ed6','circle-radius':7,'circle-stroke-color':'#fff','circle-stroke-width':2}})}
// Мерехтіння вогню й спалахи блискавок — зміна прозорості на відеокарті (без елементів сторінки); фаза в кожного своя.
(function(){if(matchMedia('(prefers-reduced-motion: reduce)').matches)return;let last=0;
 function tick(ts){requestAnimationFrame(tick);if(!ANIMON||ts-last<50)return;last=ts;
  if(VIS.active||VIS.caught){const f=['%',['+',ts/1100,['get','ph']],1];map.setPaintProperty('animF','icon-opacity',['+',.72,['*',.56,['abs',['-',f,.5]]]])}
  if(VIS.storm){const f=['%',['+',ts/3000,['get','ph']],1];map.setPaintProperty('animS','icon-opacity',['step',f,.6,.62,1,.66,.45,.69,1,.72,.6])}}
 requestAnimationFrame(tick)})();
function build(){if(!READY)return;TP=1440;if(TT){clearInterval(TT);TT=null}const D=DATA[cur],t0=D.t0||{};
 ZF=D.zones.features.filter(z=>z.properties.level>=ST.min).sort((a,b)=>a.properties.level-b.properties.level);
 src('zones',FC(ZF.map((z,i)=>({type:'Feature',geometry:z.geometry,properties:{level:z.properties.level,zi:i,t:t0[z.properties.id]||0}}))));
 UF=((D.untested||{}).features||[]).filter(z=>z.properties.level>=ST.min);src('unt',FC(UF.map((z,i)=>({type:'Feature',geometry:z.geometry,properties:{ui:i}}))));
 FLT=(D.flashes||[]).map(p=>p[2]||0);src('flash',FC((D.flashes||[]).map(p=>PT(p[0],p[1],{t:p[2]||0}))));
 ['flash','zones-f','zones-l'].forEach(l=>map.setFilter(l,null));
 map.setPaintProperty('flash','circle-color','#3b8fd9');map.setPaintProperty('flash','circle-radius',R(1.2));map.setPaintProperty('flash','circle-opacity',.45);
 // 08.11 (Олекса: «ніби пекло»): усі пожежі — дрібні точки; анімовані значки — лише ті, що не налазять один на одного.
 ANIM=[];CCARD=[];ACARD=[];CPLACE=[];
 // Олекса 11.11: «не вірю, що ту сплячу пожежу досі ніхто не погасив». Журнал — це історія: одна пожежа,
 // бачена кілька разів, — одна позначка; а «Зараз» звіряє з вогнем NASA за останні 24 год.
 // A place = the same or touching 0.1 degree cells, on any day: the rule of caught_chance.caught_places,
 // so the map has as many markers as the counter on the home page.
 const places=log=>{const cells=new Map(),out=[];
  log.forEach(c=>{const x=Math.floor(c[1]*10),y=Math.floor(c[0]*10),k=x+','+y;if(!cells.has(k))cells.set(k,{x:x,y:y,g:[]});cells.get(k).g.push(c)});
  for(const [k,first] of cells){cells.delete(k);const group=[first];
   for(const f of group)for(let a=f.x-1;a<=f.x+1;a++)for(let b=f.y-1;b<=f.y+1;b++){const n=a+','+b;if(cells.has(n)){group.push(cells.get(n));cells.delete(n)}}
   out.push(group.flatMap(f=>f.g).sort((p,q)=>p[3]<q[3]?-1:p[3]>q[3]?1:0))}
  return out};
 const near=(a,b)=>Math.abs(a[0]-b[0])<.03&&Math.abs(a[1]-b[1])<.035,cf=[],af=[];
 places(D.caught||[]).forEach((g,i)=>{const c=g[0],l=g[g.length-1],burn=(DATA.live.active||[]).some(a=>g.some(s=>near(a,s)));
  const card=()=>sheet(`<h3>🔥 ${T('c_t')}</h3><div class="sub">${ll2(c[0],c[1])}</div><p style="margin:6px 0">${T('c_s').replace('{h}',U.dur(c[7]))}</p><p style="margin:6px 0;font-weight:700;color:${burn?'#c92a2a':'var(--mute)'}">${T('c_now')}: ${T(burn?'c_burn':'c_out')}</p><table>${tr('c_zone','#'+c[4]+' · '+T('lv'+c[5]))}${tr('c_strike',U.d(c[6]))}${tr('c_first',U.d(c[3]))}${g.length>1?tr('c_last',U.d(l[3]))+tr('c_times',g.length+' '+T('c_x')):''}${tr('c_after',U.dur(c[7]))}</table>`+acts(c[0],c[1],markHash('c',c)));
  CCARD.push(card);CPLACE.push(g);cf.push(PT(c[0],c[1],{i:i,burn:burn}));
  if(burn)ANIM.push({ll:[c[0],c[1]],w:1e9,g:'caught',k:'f',i:i,card:card})});
 src('caught',FC(cf));
 (D.active||[]).forEach((a,i)=>{const card=()=>sheet(`<h3>🔥 ${T('a_t')}</h3><div class="sub">${ll2(a[0],a[1])}</div><p style="margin:6px 0">${T('a_s')}</p><table>${tr('a_n',a[2])}${tr('a_frp',nf(a[3],0)+' MW')}${tr('a_time',U.d(a[4]))}</table>`+acts(a[0],a[1],markHash('f',a)));
  ACARD.push(card);af.push(PT(a[0],a[1],{i:i}));
  if(i<600)ANIM.push({ll:[a[0],a[1]],w:a[3],g:'active',k:'f',i:i,card:card})});
 src('active',FC(af));
 {const g={};(D.flashes||[]).forEach(p=>{const k=Math.floor(p[0]*2)+','+Math.floor(p[1]*2);const c=g[k]||(g[k]=[0,0,0]);c[0]++;c[1]+=p[0];c[2]+=p[1]});
  Object.values(g).filter(c=>c[0]>=8).forEach((c,i)=>{const ll=[c[1]/c[0],c[2]/c[0]];
   ANIM.push({ll:ll,w:c[0]*3,g:'storm',k:'s',i:i,card:()=>sheet(`<h3>⚡ ${T('st_t2')}</h3><div class="sub">${ll2(ll[0],ll[1])}</div><p>${T('st_s')}</p>`)})})}
 ANIM.sort((a,b)=>b.w-a.w);
 src('anim',FC(ANIM.map((a,j)=>PT(a.ll[0],a.ll[1],{ai:j,g:a.g,k:a.k,o:-a.w,
  ph:a.k==='f'?((a.i%7)*.37/1.1)%1:((a.i*.53)%3)/3,sz:(a.k==='f'?Math.round(18+Math.min(10,Math.sqrt(a.w)*.35)):22)/24}))));
 FIRES=D.fires||[];src('fires',FC(FIRES.map((f,i)=>PT(f.lat,f.lon,{kind:f.kind,fi:i}))));
 ['zones','untested','flash','quick','no_strike','sleeping','active','storm','caught'].forEach(k=>setVis(k,!!ST[k]||(k==='flash'&&cur==='live')));
 document.querySelectorAll('#lyp input').forEach(i=>{i.checked=!!ST[i.name]||(i.name==='flash'&&cur==='live');i.parentNode.style.display=(['quick','sleeping','no_strike'].includes(i.name)&&!(D.fires||[]).length)||(i.name==='active'&&!(D.active||[]).length)||(i.name==='caught'&&!(D.caught||[]).length)||(i.name==='untested'&&!UF.length)?'none':''});
 {const R=(D.fires||[]).filter(f=>f.kind!=='no_strike'),a=R.filter(f=>f.zone>=2).length,c=document.getElementById('fcap');c.textContent=R.length?T('fcap').replace('{a}',a).replace('{n}',R.length).replace('{v}',plural(a,T('fcap_v'))):''}
 const p=D.stats,nz=cur==='live'&&!D.zones.features.length;document.querySelector('#leg .bar').style.display=nz?'none':'';document.getElementById('legs').style.display=nz?'none':'';
 document.getElementById('note').innerHTML=(nz?`<b>${T('no_z')}</b><br>`:'')+(cur==='demo'?T('demo_note'):T('live_note')).replace('{n}',(p.flashes||0).toLocaleString(loc)).replace('{f}',plural(p.flashes||0,T('flash_f'))).replace('{t}',U.d(p.generated.slice(0,16)));
 document.querySelectorAll('#ds button').forEach(b=>b.classList.toggle('on',b.dataset.k===cur));
 tpInit()}
function tpShow(m){TP=m;const rec=['>',['get','t'],m-60],on=m<1440,zf=['<=',['get','t'],m];
 map.setFilter('flash',zf);map.setFilter('zones-f',zf);map.setFilter('zones-l',zf);
 map.setPaintProperty('flash','circle-color',on?['case',rec,'#ffd400','#3b8fd9']:'#3b8fd9');
 map.setPaintProperty('flash','circle-radius',R(on?['case',rec,3,1.6]:1.6));
 map.setPaintProperty('flash','circle-opacity',on?['case',rec,1,.7]:.7);
 const t0=new Date(DATA.demo.t_start+':00:00Z').getTime()+m*6e4,d=new Date(t0);
 document.getElementById('tpl').textContent=d.toISOString().slice(5,10).replace('-','.')+' '+d.toISOString().slice(11,16)+' '+T('tp_utc');
 document.getElementById('tps').value=m}
function tpInit(){TMIN=FLT.length?Math.floor(FLT.reduce((a,b)=>a<b?a:b,1e9)/60)*60:0;TMIN=Math.max(0,Math.min(TMIN,1380));document.getElementById('tps').min=TMIN;const e=document.getElementById('tp');e.classList.toggle('on',cur==='demo'&&FLT.length>0);if(cur==='demo')tpShow(1440);document.getElementById('tpp').textContent='▶'}
(function(){const b=document.getElementById('tpp'),r=document.getElementById('tps');
 const stop=()=>{if(TT){clearInterval(TT);TT=null}b.textContent='▶FE0E'};
 r.oninput=()=>{stop();tpShow(+r.value)};
 b.onclick=()=>{if(TT){stop();return}if(TP>=1440)tpShow(TMIN);b.textContent='⏸FE0E';TT=setInterval(()=>{if(TP>=1440){stop();return}tpShow(Math.min(1440,TP+15))},120)}})();
const CL=['animF','animS','caught','sleeping','no_strike','quick','active'];
map.on('click',e=>{document.getElementById('lyp').style.display='none';if(!READY)return;WAITF=null;const p=e.point,ll={lat:e.lngLat.lat,lng:e.lngLat.lng};
 const f=map.queryRenderedFeatures([[p.x-7,p.y-7],[p.x+7,p.y+7]],{layers:CL}).sort((a,b)=>CL.indexOf(a.layer.id)-CL.indexOf(b.layer.id))[0];
 if(f){const q=f.properties,id=f.layer.id;if(id==='animF'||id==='animS')ANIM[q.ai].card();else if(id==='caught')CCARD[q.i]();else if(id==='active')ACARD[q.i]();else fireCard(FIRES[q.fi]);return}
 const z=map.queryRenderedFeatures(p,{layers:['zones-f']})[0];if(z){zoneCard(ZF[z.properties.zi],ll);return}
 const u=map.queryRenderedFeatures(p,{layers:['unt-f']})[0];if(u){const q=UF[u.properties.ui].properties;sheet(`<h3>${T('unt_t')} <span class="pill" style="background:#7048e8">${T('lv'+q.level)}</span></h3><div class="sub">${ll2(ll.lat,ll.lng)}</div><p style="margin:6px 0">${T('unt_s')}</p>`);return}
 spotCard(ll)});
CL.concat(['zones-f','unt-f']).forEach(l=>{map.on('mouseenter',l,()=>map.getCanvas().style.cursor='pointer');map.on('mouseleave',l,()=>map.getCanvas().style.cursor='')});
document.querySelectorAll('#ds button').forEach(b=>b.onclick=()=>{WAITF=null;cur=b.dataset.k;document.getElementById('sheet').style.display='none';build();
 if(cur==='live')map.flyTo({center:[-85,15],zoom:2});
 if(cur==='demo')map.flyTo({center:[-121.5,41.6],zoom:5});
 history.replaceState(null,'','#ds='+cur)});
document.getElementById('tpb').onclick=topCard;
document.getElementById('lyb').onclick=()=>{const p=document.getElementById('lyp');p.style.display=p.style.display==='block'?'none':'block'};
{const lp=document.getElementById('lyp');document.getElementById('lypx').onclick=()=>lp.style.display='none';map.on('movestart',()=>lp.style.display='none')}
document.querySelectorAll('#lyp input').forEach(i=>i.onchange=()=>{ST[i.name]=i.checked;save(ST);if(READY)setVis(i.name,i.checked)});
(function(){const q=document.getElementById('sq'),mk=[];q.placeholder=T('s_ph');document.getElementById('me').title=T('s_me');document.getElementById('sg').title=T('s_go');
function fly(lat,lon,z){if(READY)src('pin',FC([PT(lat,lon)]));map.flyTo({center:[lon,lat],zoom:(z||9)-1,speed:1.4})}
function coords(t){const m=t.trim().match(/^(-?\d+(?:[.,]\d+)?)\s*[,;\s]\s*(-?\d+(?:[.,]\d+)?)$/);if(!m)return null;const a=+m[1].replace(',','.'),b=+m[2].replace(',','.');return Math.abs(a)<=90&&Math.abs(b)<=180?[a,b]:null}
const nm=x=>x.toLowerCase().replace(/[\s\-'’`.()]/g,'').replace(/ё/g,'е');function local(t){const k=nm(t);if(!k)return null;let best=null;for(const c of CITIES)for(const n of [c[0],c[1]]){const v=nm(n);const sc=v===k?3:v.startsWith(k)?2:v.includes(k)?1:0;if(sc&&(!best||sc>best[0]))best=[sc,c]}return best&&best[1]}
async function go(){const t=q.value.trim();if(!t)return;const c=coords(t);if(c){fly(c[0],c[1]);return}const lc=local(t);if(lc){fly(lc[2],lc[3]);return}
try{const r=await fetch('https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&accept-language='+ST.lang+'&q='+encodeURIComponent(t));const j=await r.json();
if(j&&j[0])fly(+j[0].lat,+j[0].lon);else toast(T('s_nf'))}catch(e){toast(T('s_nf'))}}
q.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();go()}});document.getElementById('sg').onclick=go;
document.getElementById('me').onclick=()=>{if(!navigator.geolocation){toast(T('s_err'));return}
navigator.geolocation.getCurrentPosition(p=>fly(p.coords.latitude,p.coords.longitude,10),e=>toast(T(e&&e.code===1?'s_den':'s_err')),{timeout:10000,maximumAge:60000})};
['mousedown','dblclick','wheel','touchstart'].forEach(n=>document.getElementById('srch').addEventListener(n,e=>e.stopPropagation()))})();
(function(){const g=document.getElementById('leg'),b=document.getElementById('legx');let m=innerWidth<=640;try{const v=localStorage.getItem('sf_leg_min');if(v!==null)m=v==='1'}catch(e){}
 const set=v=>{m=v;g.classList.toggle('min',m);b.textContent=m?'▴':'▾';try{localStorage.setItem('sf_leg_min',m?'1':'0')}catch(e){}};
 set(m);g.querySelector('.lh').onclick=()=>set(!m)})();
document.getElementById('leg').querySelector('.bar').innerHTML=LV.map(l=>`<span style="--c:${COL[l]}" data-t="lv${l}"></span>`).join('');
const HS=new URLSearchParams(location.hash.slice(1));if(HS.get('ds')in DATA)cur=HS.get('ds');
applyT();
// Олекса 11.11: «щоб чорний колір переливався у карту і нічого не лагало». Завіса кольору теми тримає екран,
// поки мапа вантажиться; знімаємо, коли MapLibre домалював усе (подія idle), і повільно.
const VEIL=(function(){const v=document.getElementById('veil'),t0=performance.now();let done=false;
 const off=()=>{if(done)return;done=true;ANIMON=true;if(v){v.classList.add('off');setTimeout(()=>v.remove(),1800)}};
 setTimeout(off,9000);return()=>setTimeout(()=>requestAnimationFrame(off),Math.max(0,700-(performance.now()-t0)))})();
map.on('load',()=>initLayers().then(()=>{READY=true;build();if(cur==='live')map.jumpTo({center:[-85,15],zoom:2});
 if(HS.get('z'))openZoneLink(HS.get('z'));else for(const k of ['c','f'])if(HS.get(k)){goMark(k,HS.get(k));break}
 map.once('idle',VEIL)}));
// Пожежі NASA наживо з сервера Picardo (оновлює щогодини; Олекса 09.11: «у прямому часі»). На claude.ai запит заблоковано — лишаються вбудовані.
fetch('https://mellow-vibrancy-production-991c.up.railway.app/sf/fires').then(r=>r.ok?r.json():null).then(j=>{if(!j||!j.cells||!j.cells.length)return;
 DATA.live.active=j.cells;if(cur==='live'&&READY){build();if(WAITF)goMark('f',WAITF)}}).catch(()=>{});
(function(){const o=document.getElementById('intro'),b=o.querySelector('.ib'),d=o.querySelector('.idots'),nx=document.getElementById('inx');let i=0;
 const ic=[`🌩️`,`🎨`,`👆`],bar='<div class="bar">'+LV.map(l=>`<span style="--c:${COL[l]}">${T('lv'+l)}</span>`).join('')+'</div>';
 const draw=()=>{b.innerHTML=`<div class="ie">${ic[i]}</div><h3>${T('in'+(i+1)+'t')}</h3><p>${T('in'+(i+1))}</p>`+(i===1?bar:'');
  d.innerHTML=ic.map((_,k)=>`<span class="${k===i?'on':''}"></span>`).join('');nx.textContent=T(i<2?'in_next':'in_go')};
 const close=()=>{o.classList.remove('on');try{localStorage.setItem('sf_intro','1')}catch(e){}};
 const show=()=>{i=0;draw();o.classList.add('on');nx.focus()};
 nx.onclick=()=>{if(i<2){i++;draw()}else close()};document.getElementById('isk').onclick=close;
 o.onclick=e=>{if(e.target===o)close()};document.addEventListener('keydown',e=>{if(e.key==='Escape'&&o.classList.contains('on'))close()});
 document.getElementById('legq').onclick=e=>{e.stopPropagation();show()};
 let seen=false;try{seen=localStorage.getItem('sf_intro')==='1'}catch(e){}
 if(!seen&&!['z','c','f'].some(k=>HS.get(k)))show()})();
"""


def land_flashes():
    """Блискавки наживо — лише над суходолом: над морем пожежі не буває, а точки в океані лише плутають."""
    if not os.path.exists("site/flashes.json"):
        return []
    import numpy as np, land
    fl = np.array(json.load(open("site/flashes.json")))
    if not len(fl):
        return []
    land.REGION, land._paths = (-180, -60, -20, 75), None
    return fl[land.on_land(fl[:, 1], fl[:, 0])].round(3).tolist()


def caught_live():
    """Спіймані наживо (Олекса 08.11: «це вже не про сплячі»): вогонь NASA, що з'явився в нашій зоні ризику
    через 1–12 діб після удару блискавки. Зони кожного дня зберігаємо в site/data/history/."""
    import glob, shutil
    from datetime import datetime
    zl = load("zones_live.json")
    if zl and zl.get("features"):
        day = (zl.get("properties", {}).get("generated") or "")[:10]
        if day:
            os.makedirs(os.path.join(D, "history"), exist_ok=True)
            shutil.copy(os.path.join(D, "zones_live.json"), os.path.join(D, "history", f"zones_{day}.json"))
    act = load("active_live.json", [])

    def inside(x, y, ring):
        c = False
        for i in range(len(ring)):
            x1, y1 = ring[i]; x2, y2 = ring[i - 1]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c
    best = {}
    for fn in sorted(glob.glob(os.path.join(D, "history", "zones_*.json")))[-12:]:
        for f in json.load(open(fn)).get("features", []):
            p, g = f["properties"], f["geometry"]
            rings = [q[0] for q in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]])]
            last = datetime.fromisoformat(p["last"][:19])
            for a in act:
                if not any(inside(a[1], a[0], r) for r in rings):
                    continue
                h = (datetime.fromisoformat(a[4]) - last).total_seconds() / 3600
                if 24 <= h <= 12 * 24:
                    k = (a[0], a[1])
                    if k not in best or p["level"] > best[k][5]:
                        best[k] = [a[0], a[1], a[3], a[4], p["id"], p["level"], p["last"][:16], round(h)]
    # FIRMS дає лише останню добу — тож спійманих накопичуємо в журналі, інакше вчорашні зникають (09.11)
    logf = os.path.join(D, "caught_log.json")
    log = load("caught_log.json", [])
    seen = {(c[0], c[1], c[4]) for c in log}
    log += [c for c in best.values() if (c[0], c[1], c[4]) not in seen]
    json.dump(log, open(logf, "w"), separators=(",", ":"))
    print("caught live: сьогодні", len(best), "| у журналі", len(log))
    return log


def caught_stats(log):
    """Для головної: у скількох місцях спіймано вогонь, у скількох зонах, з якого дня, і скільки днів зон зібрано."""
    import glob
    days = sorted(os.path.basename(f)[6:16] for f in glob.glob(os.path.join(D, "history", "zones_*.json")))
    from caught_chance import caught_places  # the log keeps every sighting, the site counts places
    return dict(n=caught_places(log), zones=len({c[4] for c in log}), since=days[0] if days else "", days=len(days),
                fast=min((c[7] for c in log), default=0))


def mapp(st):
    data = {"demo": dict(zones=load("zones_demo.json"), cells=load("cells_demo.json"), fires=[f for f in load("fires_demo.json", []) if f["this_storm"] or (f["kind"] == "no_strike" and f["zone"])],
                         flashes=load("flashes_demo.json", []), t0=load("zones_t0.json", {}), t_start=str(__import__("datetime").datetime.fromisoformat(load("zones_demo.json")["properties"]["window_end"][:19]) - __import__("datetime").timedelta(hours=24))[:13].replace(" ","T"), stats=st["demo"]),
            "live": dict(zones=load("zones_live.json"), untested=load("zones_untested.json"), cells=load("cells_live.json"), fires=[], active=load("active_live.json", [])[:3000], caught=st["caught_log"],
                         flashes=land_flashes(),
                         stats=st["live"])}
    body = """<div id="veil" aria-hidden="true">""" + FLAME + """</div><div id="map"></div>
<div id="ds" class="ctl"><button data-k="demo" data-t="ds_demo"></button><button data-k="live" data-t="ds_live"></button></div>
<div id="tp" class="ctl"><button id="tpp" aria-label="play">▶&#xFE0E;</button><input id="tps" type="range" min="0" max="1440" step="15" value="1440" aria-label="time"><span id="tpl"></span></div>
<div id="srch" class="ctl"><input id="sq" type="search" enterkeyhint="search" autocomplete="off" aria-label="search"><button id="sg" aria-label="go">🔍</button><button id="me" aria-label="my location">📍</button></div>
<div id="lyb" class="ctl">☰ <span data-t="layers"></span></div>
<div id="tpb" class="ctl">🎯 <span data-t="top"></span></div>
<div id="lyp" class="ctl"><div class="lyh"><b data-t="layers"></b><button id="lypx" aria-label="close">✕</button></div>
<label><input type="checkbox" name="zones"><span class="dot" style="background:#e03131;border-radius:3px"></span><span data-t="l_zones"></span></label>
<label><input type="checkbox" name="sleeping"><span class="dot" style="background:#5c0000;border:2px solid #ff922b"></span><span data-t="l_sleep"></span></label>
<label><input type="checkbox" name="quick"><span class="dot" style="background:#6c6c6c"></span><span data-t="l_quick"></span></label>
<label><input type="checkbox" name="no_strike"><span class="dot" style="background:#fff;border:1.5px solid #444"></span><span data-t="l_none"></span></label>
<label><input type="checkbox" name="caught"><span class="dot" style="background:#c92a2a;box-shadow:0 0 0 3px #ffd43b"></span><span data-t="l_caught"></span></label>
<label><input type="checkbox" name="active"><span class="dot" style="background:#ff6b1a;box-shadow:0 0 0 3px #ff6b1a55"></span><span data-t="l_active"></span></label>
<label><input type="checkbox" name="storm"><span class="dot" style="background:#ffd43b;border-radius:2px"></span><span data-t="l_storm"></span></label>
<label><input type="checkbox" name="untested"><span class="dot" style="background:repeating-linear-gradient(45deg,#7048e8 0 2px,transparent 2px 5px);border:1.5px dashed #7048e8;border-radius:3px"></span><span data-t="l_unt"></span></label>
<label><input type="checkbox" name="flash"><span class="dot" style="background:#3b8fd9"></span><span data-t="l_flash"></span></label><div id="fcap" style="font-size:12px;color:var(--mute);padding:4px 0 2px;max-width:230px"></div></div>
<div id="leg" class="ctl"><div class="lh"><span data-t="leg_t"></span><span><button id="legq" aria-label="help">?</button><button id="legx" aria-label="toggle legend">▾</button></span></div><div class="bar"></div><div id="legs" data-t="leg_s"></div><div id="note"></div></div>
<div id="sheet" class="ctl"></div>
<div id="intro" role="dialog" aria-modal="true"><div class="ic"><div class="ib"></div><div class="idots"></div><div class="ia"><button id="isk" data-t="in_skip"></button><button id="inx" class="pri"></button></div></div></div>"""
    head = f"<style>{ml_css()}{MAP_CSS}</style>"
    scripts = (f'<script>{ml_js()}</script>'
               f"<script>const BASE={json.dumps(basemap(), separators=(',', ':'))};function unpack(a){{const k=a[0]/1000,o=[];let x=0,y=0;for(let i=1;i<a.length;i+=2){{x+=a[i];y+=a[i+1];o.push([x*k,y*k])}}return o}};const TRAINS={json.dumps(trains())};const THIN={json.dumps(thin())};const CITIES={json.dumps(__import__('cities').CITIES, ensure_ascii=False, separators=(',', ':'))};"
               f"const DATA={json.dumps(data, separators=(',', ':'))};{MAP_JS}</script>")
    return page("map", "Map · Sleeping Fire", body, head, scripts)


def main():
    global TX
    st = load("stats.json")
    st["caught_log"] = caught_live()
    st["caught"] = caught_stats(st["caught_log"])
    TX = texts(st)
    os.makedirs(OUT, exist_ok=True)
    for name, html in [("index", home(st)), ("map", mapp(st)), ("about", about()), ("settings", settings())]:
        p = os.path.join(OUT, name + ".html")
        open(p, "w", encoding="utf-8").write(html)
        print(p, round(os.path.getsize(p) / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
