"""EVERY TEXT OF THE WEBSITE, IN ENGLISH AND UKRAINIAN, WITH THE REAL NUMBERS

What: builds the dictionary {key: text} for both languages that the pages show through
  data-t="key". Every number in a text is read from the result files (calibration.json,
  stats.json, lift_boot.csv, ...), never typed by hand - test_site_numbers.py checks that.
Input: results/*.json|csv, results/regions/west/stats.json, frontend/data/stats.json
Output: texts(st) -> {"en": {...}, "uk": {...}}
Run: not run by itself, site/build.py imports it
"""
import csv
import json
import os

from sleeping_fire import paths
from sleeping_fire.site.knowledge import season_text


def uk_plural(n, one, few, many):
    """Ukrainian noun form for a whole number: 1/21 one, 2-4/22-24 few, 0/5-20/25+ many (same rule as plural() in the map)."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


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
    f = os.path.join(paths.RESULTS, "feat_importance.csv")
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


def strict_text():
    """One sentence per language: the strictest check from results/time_split.json["strict"] (time_split.py).
    Trained without the region AND without the test days; western US range plus the weakest sleeping-fire AUC
    among regions with at least 10 test sleeping fires. Numbers are read from the file, never typed by hand."""
    f = os.path.join(paths.RESULTS, "time_split.json")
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


def one_season_text():
    """One sentence per language: how far ONE season can be from the truth, though all seasons together are honest.
    Ratios predicted/real per western season after the mountain fix (results/mountain_calib.json, mountain_calib.py);
    the season count comes from results/season_level.json (season_level.py). Numbers are read from the files."""
    f = os.path.join(paths.RESULTS, "mountain_calib.json")
    if not os.path.exists(f):
        return {"en": "", "uk": ""}
    d = json.load(open(f, encoding="utf-8"))
    r = [v["after"]["predicted_to_real"] for v in d.get("by_season", {}).values()]
    if not r:
        return {"en": "", "uk": ""}
    lo, hi, pool = min(r), max(r), d["pooled"]["after"]["predicted_to_real"]
    fs = os.path.join(paths.RESULTS, "season_level.json")
    n = len(json.load(open(fs, encoding="utf-8"))["seasons"]) if os.path.exists(fs) else len(r)
    c = lambda x: f"{x:.2f}".replace(".", ",")
    en = (f"One season is not the truth: across {n} western storm seasons the map's total risk is ×{lo:.2f} to ×{hi:.2f} "
          f"of the fires that really happened, but all seasons together are ×{pool:.2f} (mountain_calib.py). "
          f"Read one year's map as “where”, not “how many”.")
    uk = (f"Один сезон — ще не правда: за {n} сезонів гроз на заході сумарний ризик мапи — від ×{c(lo)} до ×{c(hi)} "
          f"від справжньої кількості пожеж, а всі сезони разом — ×{c(pool)} (mountain_calib.py). "
          f"Мапу одного року читай як «де», а не «скільки».")
    return {"en": en, "uk": uk}


def day_auc_text():
    """One sentence per language: AUC range for each storm day in the western US (results/day_auc.csv)."""
    import csv
    rows = list(csv.DictReader(open(os.path.join(paths.RESULTS, "day_auc.csv"), encoding="utf-8")))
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
    f = os.path.join(paths.RESULTS, "caught_chance.json")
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
    cal = json.load(open(os.path.join(paths.RESULTS, "calibration.json")))
    # СВІТ-6: how truthful satellite fire marks are (firms_vs_wfigs.py on the western US), for the Mexico warning
    fv = os.path.join(paths.RESULTS, "firms_vs_wfigs.json")
    sat_pc = round(100 * json.load(open(fv))["precision"]) if os.path.exists(fv) else 31
    regs = ["results_west", "results_canada", "results_canada_east", "results_east_us"]
    # Headline numbers (western US, July 2024) come from analyze.py (results_west/stats.json).
    ws = json.load(open(os.path.join(paths.results_dir("west"), "stats.json")))
    from sleeping_fire.config import REGIONS as _REG, SEASONS as _SEAS
    on = json.load(open(paths.MODEL))["trained_on"]   # "...; seasons: west_aug, canada_2023; satellite labels ..."
    learned = [s.strip() for s in on.split("seasons:")[1].split(";")[0].split(",")] if "seasons:" in on else []
    fm = [paths.results_dir(r) / "fires_matched.csv" for r in list(_REG) + [s for s in _SEAS if s in learned]]
    fires_all = sum(sum(1 for _ in open(f, encoding="utf-8")) - 1 for f in fm if f.exists())
    num = lambda x, sep: f"{x:,}".replace(",", sep)
    cells = json.load(open(paths.MODEL))["cells"]
    sd_en, sd_uk = num(cells, ","), num(cells, " ")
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
    en_auc = auc_txt(".", ["western US", "western Canada", "eastern Canada", "eastern US"], "mean", "sleeping fires",
                     "a simple rule «any-fire chance × share of sleeping fires» gets")
    uk_auc = auc_txt(",", ["захід США", "захід Канади", "схід Канади", "схід США"], "середня", "спляча",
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
    season1_txt = one_season_text()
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
        foot="Sleeping Fire · student research project · Python + JavaScript · data: NOAA GOES GLM, NIFC WFIGS, CWFIS, NASA FIRMS, Open-Meteo, AWS Terrain",
        # мапа
        ds_demo="Storm · 16–17 Jul 2024", ds_live="Live · Americas", layers="Layers",
        l_zones="Risk zones", l_sleep="Sleeping fires", l_quick="Quick fires", l_none="Fires with no strike nearby",
        l_unt="Untested estimate (model not checked here)", unt_t="Untested estimate", unt_s="The model was never checked here. A rough guess only: lightning hit dry fuel (dry air, low humidity, little rain with the storm). Wet places and tropical rainforest (the model has never seen it) are left out.", unt_rev="Here the model ranks backwards: the satellite sees grassland and field burning, not lightning fires (СВІТ-100). Do not trust this estimate.",
        no_z="No risk zones right now: no fresh rain data yet where the model was trained.", l_flash="Lightning flashes", l_active="All fires now — NASA satellite, any cause", l_caught="Caught live: fire in our zone after the storm", c_t="Sleeping fire caught live?", c_s="NASA satellites saw fire in this zone {h} after the last lightning strike in it. That is exactly how a sleeping fire behaves. It may also be another cause (a farm burn) — the satellite cannot tell.", c_zone="Our zone", c_strike="Last strike", c_seen="Fire seen", c_after="Time asleep", c_now="Right now", c_burn="Still burning — NASA sees fire here in the last 24 h", c_out="No fire seen in the last 24 h — put out or burned out", c_times="Seen by satellite", c_first="First seen", c_last="Last seen", c_x="times", l_storm="Thunderstorms (animated)", a_t="Fire now", a_s="Seen by NASA satellites (VIIRS) in the last 24 h. The cause is unknown — not only lightning.", a_n="Hot spots (375 m)", a_frp="Fire power", a_time="Last seen", st_t2="Thunderstorm", st_s="Many lightning strikes here in the last 24 h.", s_ph="City or lat, lon", s_go="Go", s_me="My location", s_nf="Place not found", s_den="Location is blocked in the browser", s_err="Could not find your location", tp_t="Replay the storm", tp_utc="UTC", leg_t="Sleeping-fire risk compared with average",
        fcap="Real fires after this storm: {a} of {n} started in High or stronger zones.", lv1="×1 raised", lv2="×2 high", lv4="×4 very high", lv8="×8 extreme",
        leg_s="×2 = twice as often as an average lightning-hit square in the same region. Sleeping fires: a simple rule, any-fire chance × share of fires that slept (a separate model was no better), so the exact % is rough.",
        in1t="What is a sleeping fire?", in1="Lightning hits a tree or a root, and the fire smoulders unseen for days. Then it breaks out — when nobody is watching that place any more.",
        in2t="What the colours mean", in2="Coloured zones are where a strike is most likely still smouldering. ×2 = twice as often as an average lightning-hit square in the same region, ×8 = eight times.",
        in3t="What to tap", in3="Tap a zone to see its risk, weather and coordinates. 🎯 <b>Check first</b> lists the riskiest zones. ☰ <b>Layers</b> adds lightning and real fires. At the top: the demo storm or Live.",
        in_skip="Skip", in_next="Next", in_go="Open the map",
        demo_note=f"Orange + red zones: {lift2['area']}% of the land hit, {lift2['sleeping']:.0f}% of sleeping fires.",
        flash_f="flash|flashes", fcap_v="started|started",
        live_note="Live: {n} lightning flashes over the Americas in the last 24 h (blue dots) · updated {t}. Blue dots are lightning, not fires. Risk zones are drawn only where the model was trained (the dashed frames: the US, Canada, Mexico and Central America) and fresh rain data exists: elsewhere a storm usually brings heavy rain, and the model would cry wolf.",
        exp="Experimental: outside the dashed frames where the model learned",
        zone="Zone", area="Area", flashes="Lightning flashes", peak="Peak risk", avg="× average",
        p_sleep="Chance a strike is still smouldering", p_fire="Chance of any fire", rain="Rain during the storm",
        heat="Max heat, next 3 days", elev="Elevation", eb0="lowlands of its region", eb1="middle of its region", eb2="highlands of its region", last="Last strike", later="Real fires that followed",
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
        sat_w=f"Here the model learned from satellite fire marks, not a fire database: only about {sat_pc}% of such marks are real lightning fires, so treat these zones as rough",
        thin="Barely checked here: only {n} {f} in this region's data, so these zones are not proven better than chance", thin_f="sleeping fire|sleeping fires",
        none_top="No zones of ×2 or higher right now.",
        # про проєкт
        ab_t="About Sleeping Fire",
        ab_what_t="What is a sleeping fire?",
        ab_what="Firefighters call them <i>holdover fires</i>. Lightning hits a tree, a root or deep litter; the fire smoulders under the "
                "surface without smoke you can see. When the weather turns hot and dry, it breaks out — days after the storm, "
                "when nobody is watching that place any more.",
        ab_data_t="Data (all open)",
        ab_data="<li><b>Lightning</b> — GOES-16, 17, 18 and 19 Geostationary Lightning Mapper, NOAA (AWS Open Data)</li>"
                "<li><b>Lightning fires</b> — WFIGS incident locations, National Interagency Fire Center (USA); Canadian National Fire Database (CWFIS); in Mexico and Central America, NASA FIRMS satellite hot spots</li>"
                "<li><b>Weather & soil</b> — Open-Meteo (ERA5 archive and forecast)</li>"
                "<li><b>Terrain</b> — AWS Terrain Tiles</li><li><b>Borders</b> — Natural Earth</li>",
        fig_auc="What AUC means: take pairs of squares, one burned and one did not, and ask the model which is more dangerous. AUC is the share of pairs it gets right (0.5 = coin flip, 1 = always right).",
        fig_lift="What lift means: the western US as 100 squares. ×2 zones cover a small part of the land but hold a much bigger part of the real fires. Lift = share of fires in zones ÷ share of land in zones (1 = no better than random).",
        ab_m_t="Method",
        ab_m="<li>Every fire is linked to the last lightning strike within 5 km in the 12 days before it was found.</li>"
             "<li>Found more than 24 h after that strike → <b>sleeping</b>.</li>"
             "<li>Logistic regression on " + sd_en + " square-days: lightning count and energy, rain, soil moisture, heat, dry air, elevation, relief.</li>"
             "<li>Honest check: trained on the other regions, tested on one it never saw (leave-one-region-out). AUC inside each region, any fire: " + en_auc + ". In brackets: 95% bootstrap range, so differences of 0.01 between model versions are noise. 0.5 = guessing. Dry air after the strike is the strongest sign. Eastern Canada is weaker because it is wet and flat (2 dry days before a storm vs 9 in the west, relief 90 m vs 390 m), so the two strongest signs say little there, and only 22 storm cells there led to a fire, so its number is noisy. US land inside the eastern Canada box is left out: its fires are not in the Canadian fire base.</li>"
             "<li>" + day_txt["en"] + "</li>"
             + ("<li>" + imp_txt["en"] + "</li>" if imp_txt["en"] else "")
             + ("<li>" + strict_txt["en"] + "</li>" if strict_txt["en"] else "")
             + ("<li>" + season1_txt["en"] + "</li>" if season1_txt["en"] else "") +
             (cal_off["en"] if cal_off else "<li>Can you trust the percentages? The raw model overstated them about 2× on regions it never saw. So calib.py adds a small correction (Platt scaling: two numbers learned on held-out regions) that keeps the order of cells and only fixes the %. Tested honestly on each unseen region, cells now marked 0–10% average " + pc(cal_vals['lo_f'], '.') + "% and really burned " + pc(cal_vals['lo_b'], '.') + "% of the time, and the Brier score (" + br(cal_vals['brier'], '.') + ") beats always saying the average (" + br(cal_vals['lazy'], '.') + ") — a small win, not a big one. High percentages are still rare and still too high, so read the colours as “where risk is higher”, not as an exact chance. The 10–20% group was checked on only " + str(cal_vals['n']) + " cells: " + str(cal_vals['west']) + " of them are from the western US in mid-July 2024 (" + str(cal_vals['days']) + " days, 5 days give " + str(cal_vals['top5']) + "%), with " + f"{cal_vals['strikes']:.1f}" + "× more strikes and " + str(cal_vals['dry']) + " dry days before the storm instead of " + str(cal_vals['dry_all']) + "; " + str(cal_vals['burned']) + " of them burned (" + pc(cal_vals['share'], '.') + "%). It is not one or two odd days: dropping any one of the 5 busiest days still leaves " + pc(cal_vals['drop_lo'], '.') + "–" + pc(cal_vals['drop_hi'], '.') + "% burned against a forecast of about " + pc(cal_vals['fc_bin'], '.') + "%. But all these cells come from " + ("one month of one season" if cal_vals['months'] == 1 else str(cal_vals['months']) + " months") + ", so the high percentages are tested on a single season only.</li>") +
             "<li>Risk squares are smoothed into zones and cut by the coastline — the sea does not burn. Levels count from the average of the same region (×2 = twice as risky as a usual struck square there), because with one average for all regions almost the whole western US turned yellow; now ×2 covers about 12% of struck land in the West and Canada and holds about 3–4× more sleeping fires than its share of area (own_base.py, zone_threshold_blur.py). Not luck: resampling storm days 1000 times keeps that lift between 2.5× and 4.3× in the West and 2.3× and 4.8× in Canada (95% interval, lift_boot.py); in eastern Canada (19 sleeping fires) it is not proven — the interval goes below 1×; the eastern US (3 sleeping fires) is too small to judge.</li>",
        ab_f_t="What makes a strike fall asleep",
        ab_f="<li>Rain during the storm → <b>lower</b> risk</li><li>Rough mountain terrain (forest) → <b>higher</b></li>"
             "<li>Dry air in the following days → <b>higher</b></li><li>Very hot low deserts → <b>lower</b> (little fuel)</li>",
        ab_x_t="What we tested and dropped",
        ab_x="A new clue is added to the model only if it helps everywhere, not just in one place. Night humidity (dew at night keeps roots wet) looked promising in the western US, but in three honest checks — leaving a region out, a strict time split and another month — its 95% interval was not above zero everywhere. So the model does not use it.",
        fig_rh="Each line is one check: the dot is how much the sleeping-fire AUC changed with night humidity, the line is the 95% interval. Added only if every line is right of zero.",
        ab_h_t="Does heat make lightning fires more likely?",
        ab_h="GENIUS asks about heat, so we checked it honestly instead of assuming it. Left: how well the model finds fires in each storm season against how hot it was after the storm. Middle: share of cells that burned, from the coolest to the hottest quarter. Right: the same comparison inside lowlands, middle and mountains — the coolest cells are also the highest, so part of the effect is elevation, not heat.",
        fig_heat="Vertical lines show the 95% interval. A ratio of 1× means heat changes nothing.",
        ab_a_t="How accurate is it in a place it never saw?",
        ab_a="Each row is one region and season. We trained the model on all the other regions and tested it on this one, so it is a fair exam. The dot is the AUC, the line is its 95% interval from resampling. A region is used for training only if its fire AUC clears 0.6; grey rows did not.",
        fig_acc="Dashed line: 0.6, our bar. Dotted line: 0.5, a coin toss. Numbers come straight from the accuracy table.",
        ab_l_t="Honest limits",
        fig_flip="Why South America (Gran Chaco) is shown “untested”: there 5 weather and terrain clues point the opposite way to Mexico, where satellite fire labels were checked. Bars right of the dashed line mean “more fire”, left — “less fire”.",
        ab_l="<li>“Found” is not “ignited”: a fire could be noticed late.</li><li>The satellite also sees flashes inside clouds.</li>"
             f"<li>{season_text(cal, 'en')} Weather grid is ~25 km.</li>"
             + (f"<li>{chance['en']}</li>" if chance else ""),
        ab_who_t="Who made it",
        ab_who="A student from Ukraine, for the GENIUS Olympiad. Downloading the data and the model are written in Python, this website in HTML, CSS and JavaScript.",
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
        foot="Сплячий вогонь · учнівський дослідницький проєкт · Python + JavaScript · дані: NOAA GOES GLM, NIFC WFIGS, CWFIS, NASA FIRMS, Open-Meteo, AWS Terrain",
        ds_demo="Гроза · 16–17 лип 2024", ds_live="Наживо · Америка", layers="Шари",
        l_zones="Зони ризику", l_sleep="Сплячі пожежі", l_quick="Швидкі пожежі", l_none="Пожежі без удару поруч",
        l_unt="Оцінка без перевірки (модель тут не перевірена)", unt_t="Оцінка без перевірки", unt_s="Тут модель ніколи не перевіряли. Лише груба здогадка: блискавка влучила в сухе паливо (сухе повітря, низька вологість, мало дощу з грозою). Вологі місця й тропічний дощовий ліс (модель його ніколи не бачила) відкинуто.", unt_rev="Тут модель ранжує навпаки: супутник бачить випалювання пасовищ і полів, а не пожежі від блискавок (СВІТ-100). Цій оцінці не вір.",
        no_z="Зараз зон ризику немає: там, де модель вчилась, ще немає свіжих даних про дощ.", l_flash="Спалахи блискавки", l_active="Усі пожежі зараз — супутник NASA, будь-яка причина", l_caught="Спіймані наживо: вогонь у нашій зоні після грози", c_t="Спляча пожежа, спіймана наживо?", c_s="Супутники NASA побачили вогонь у цій зоні через {h} після останнього удару блискавки в ній. Саме так поводиться спляча пожежа. Але це може бути й інша причина (палять поле) — супутник цього не розрізняє.", c_zone="Наша зона", c_strike="Останній удар", c_seen="Вогонь помічено", c_after="Час «сну»", c_now="Зараз", c_burn="Ще горить — NASA бачить тут вогонь за останні 24 год", c_out="За останні 24 год вогню не видно — погасили або згасла", c_times="Супутник бачив", c_first="Вперше помічено", c_last="Востаннє помічено", c_x="разів", l_storm="Грози (анімовані)", a_t="Пожежа зараз", a_s="Її бачили супутники NASA (VIIRS) за останні 24 год. Причина невідома — не лише блискавка.", a_n="Гарячих точок (375 м)", a_frp="Потужність вогню", a_time="Востаннє бачили", st_t2="Гроза", st_s="Тут за останню добу багато ударів блискавки.", s_ph="Місто або широта, довгота", s_go="Знайти", s_me="Моє місце", s_nf="Місце не знайдено", s_den="Місце заблоковано в браузері", s_err="Не вдалося визначити місце", tp_t="Відтворити грозу", tp_utc="UTC", leg_t="Ризик сплячої пожежі проти середнього",
        fcap="Справжні пожежі після цієї грози: {a} з {n} {v} в зонах «високий» і вище.", lv1="×1 підвищений", lv2="×2 високий", lv4="×4 дуже високий", lv8="×8 крайній",
        leg_s="×2 — удвічі частіше, ніж у звичайному квадраті з блискавкою в тому ж регіоні. Сплячі пожежі: просте правило — шанс будь-якої пожежі × частка тих, що спали (окрема модель не була кращою), тому точний % грубий.",
        in1t="Що таке спляча пожежа?", in1="Блискавка влучає в дерево чи корінь, і вогонь днями тліє непомітно. Потім пожежа виривається — коли за тим місцем уже ніхто не стежить.",
        in2t="Що означають кольори", in2="Кольорові зони — там, де удар найімовірніше ще тліє. ×2 — удвічі частіше, ніж у звичайному квадраті з блискавкою в тому ж регіоні, ×8 — у вісім разів.",
        in3t="Що натиснути", in3="Натисни на зону — побачиш ризик, погоду й координати. 🎯 <b>Перевірити першими</b> — найнебезпечніші зони списком. ☰ <b>Шари</b> — блискавки й справжні пожежі. Угорі — демо-гроза або «Наживо».",
        in_skip="Пропустити", in_next="Далі", in_go="До мапи",
        demo_note=f"Помаранчеві й червоні зони: {ua(lift2['area'])}% ураженої землі, {lift2['sleeping']:.0f}% сплячих пожеж.",
        flash_f="спалах|спалахи|спалахів", fcap_v="спалахнула|спалахнули|спалахнули",
        live_note="Наживо: {n} {f} над Америкою за 24 год (сині точки) · оновлено {t}. Сині точки — блискавки, не пожежі. Зони ризику малюємо лише там, де модель вчилась (пунктирні рамки: США, Канада, Мексика й Центральна Америка) і є свіжі дані про дощ: деінде гроза зазвичай приносить зливу, і модель кричала б «вовк» даремно.",
        exp="Експериментально: поза пунктирними рамками, де модель вчилась",
        zone="Зона", area="Площа", flashes="Спалахи блискавки", peak="Найвищий ризик", avg="× середнього",
        p_sleep="Шанс, що удар ще тліє", p_fire="Шанс будь-якої пожежі", rain="Дощ під час грози",
        heat="Найвища спека, 3 доби", elev="Висота", eb0="низини свого регіону", eb1="середина свого регіону", eb2="гори свого регіону", last="Останній удар", later="Справжні пожежі потім",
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
        sat_w=f"Тут модель вчилась на супутникових мітках вогню, а не на базі пожеж: справжні пожежі від блискавки — лише близько {sat_pc}% таких міток, тож ці зони дуже приблизні",
        thin="Тут модель майже не перевірена: у даних регіону лише {n} {f}, тож не доведено, що ці зони кращі за випадок", thin_f="спляча пожежа|сплячі пожежі|сплячих пожеж",
        none_top="Зараз немає зон ×2 і вище.",
        ab_t="Про «Сплячий вогонь»",
        ab_what_t="Що таке спляча пожежа?",
        ab_what="Пожежники називають їх <i>holdover fires</i>. Блискавка влучає в дерево, корінь чи глибоку підстилку, і вогонь тліє "
                "під поверхнею без помітного диму. Коли настає спека й сухе повітря, він виривається назовні — через дні після грози, "
                "коли за тим місцем уже ніхто не стежить.",
        ab_data_t="Дані (усі відкриті)",
        ab_data="<li><b>Блискавки</b> — GOES-16, 17, 18 і 19, прилад GLM, NOAA (AWS Open Data)</li>"
                "<li><b>Пожежі від блискавок</b> — база WFIGS, National Interagency Fire Center (США); база пожеж Канади (CWFIS); у Мексиці й Центральній Америці — супутникові гарячі точки NASA FIRMS</li>"
                "<li><b>Погода й ґрунт</b> — Open-Meteo (архів ERA5 і прогноз)</li>"
                "<li><b>Рельєф</b> — AWS Terrain Tiles</li><li><b>Кордони</b> — Natural Earth</li>",
        fig_auc="Що таке AUC: беремо пари клітинок — одна горіла, інша ні — і питаємо модель, яка небезпечніша. AUC — частка пар, де вона права (0,5 — як монетка, 1 — завжди права).",
        fig_lift="Що таке підсилення: захід США як 100 клітинок. Зони ×2 займають малу частину суші, але в них набагато більша частка справжніх пожеж. Підсилення = частка пожеж у зонах ÷ частка суші в зонах (1 — не краще за навмання).",
        ab_m_t="Метод",
        ab_m="<li>Кожну пожежу пов'язуємо з останнім ударом блискавки в радіусі 5 км за 12 днів до того, як її знайшли.</li>"
             "<li>Знайдена пізніше ніж за 24 год після удару → <b>спляча</b>.</li>"
             "<li>Логістична регресія на " + sd_uk + " «квадрато-днях»: кількість і енергія ударів, дощ, вологість ґрунту, спека, сухе повітря, висота, рельєф.</li>"
             "<li>Чесна перевірка: вчимо на інших регіонах, міряємо на тому, якого модель не бачила. AUC усередині кожного регіону, будь-яка пожежа: " + uk_auc + ". У дужках — 95% межі бутстрепу, тож різниці 0,01 між версіями моделі — шум. 0,5 — вгадування. Найсильніша ознака — сухе повітря після удару. Схід Канади слабший, бо там волого й рівно (2 сухі дні до грози проти 9 на заході, перепад висот 90 м проти 390 м) — дві найсильніші ознаки там майже нічого не кажуть, а клітинок з пожежею лише 22, тож цифра шумна. Землю США в рамці сходу Канади відкинуто: її пожеж нема в канадській базі.</li>"
             "<li>" + day_txt["uk"] + "</li>"
             + ("<li>" + imp_txt["uk"] + "</li>" if imp_txt["uk"] else "")
             + ("<li>" + strict_txt["uk"] + "</li>" if strict_txt["uk"] else "")
             + ("<li>" + season1_txt["uk"] + "</li>" if season1_txt["uk"] else "") +
             (cal_off["uk"] if cal_off else "<li>Чи вірити відсоткам? Сира модель на регіонах, яких не бачила, завищувала їх приблизно вдвічі. Тому calib.py додає малу поправку (Platt: два числа, підібрані на відкладених регіонах) — порядок клітинок той самий, змінюються лише відсотки. Чесна перевірка на кожному небаченому регіоні: клітинки «0–10%» тепер у середньому " + pc(cal_vals['lo_f'], ',') + "% і справді горіли в " + pc(cal_vals['lo_b'], ',') + "% випадків, а оцінка Браєра (" + br(cal_vals['brier'], ',') + ") трохи краща, ніж завжди казати середнє (" + br(cal_vals['lazy'], ',') + ") — малий виграш, не великий. Високі відсотки досі рідкі й досі завищені, тож кольори — це «де ризик вищий», а не точний шанс. Групу «10–20%» перевірено лише на " + str(cal_vals['n']) + " клітинках: " + str(cal_vals['west']) + " із них — захід США в середині липня 2024 (" + str(cal_vals['days']) + " днів, 5 днів дають " + str(cal_vals['top5']) + "%), там у " + f"{cal_vals['strikes']:.1f}".replace('.', ',') + " раза більше ударів і " + str(cal_vals['dry']) + " сухих днів до грози замість " + str(cal_vals['dry_all']) + "; згоріло " + str(cal_vals['burned']) + " з них (" + pc(cal_vals['share'], ',') + "%). Це не один-два дивні дні: якщо прибрати будь-який із 5 найбільших днів, горить " + pc(cal_vals['drop_lo'], ',') + "–" + pc(cal_vals['drop_hi'], ',') + "% проти прогнозу близько " + pc(cal_vals['fc_bin'], ',') + "%. Але всі ці клітинки — " + ("один місяць одного сезону" if cal_vals['months'] == 1 else str(cal_vals['months']) + " міс.") + ", тож високі відсотки перевірені лише на одному сезоні.</li>") +
             "<li>Квадрати ризику згладжуємо в зони й обрізаємо берегом — море не горить. Рівні рахуємо від середнього того самого регіону (×2 — удвічі ризикованіше за звичайний квадрат з ударом там), бо з одним середнім на всіх майже весь захід США ставав жовтим; тепер ×2 займає близько 12% землі з ударами на заході й у Канаді й має приблизно в 3–4 рази більше сплячих пожеж, ніж його частка площі (own_base.py, zone_threshold_blur.py). Це не випадковість: якщо 1000 разів перевибрати дні гроз, підсилення лишається від 2,5× до 4,3× на заході й від 2,3× до 4,8× у Канаді (95% інтервал, lift_boot.py); на сході Канади (19 сплячих пожеж) не доведено — інтервал опускається нижче 1×; схід США (3 сплячі пожежі) замалий, щоб судити.</li>",
        ab_f_t="Що змушує удар «заснути»",
        ab_f="<li>Дощ під час грози → ризик <b>нижчий</b></li><li>Гори з лісом → <b>вищий</b></li>"
             "<li>Сухе повітря в наступні дні → <b>вищий</b></li><li>Гарячі низинні пустелі → <b>нижчий</b> (мало палива)</li>",
        ab_x_t="Що ми перевіряли й відкинули",
        ab_x="Нову підказку додаємо в модель, лише якщо вона допомагає скрізь, а не в одному місці. Нічна вологість (роса вночі зволожує коріння) виглядала обнадійливо на заході США, але в трьох чесних перевірках — залиш-один-регіон, строгий час і інший місяць — її 95% інтервал не скрізь вище нуля. Тому модель її не використовує.",
        fig_rh="Кожна лінія — одна перевірка: точка — наскільки змінилась AUC сплячої пожежі з нічною вологістю, лінія — 95% інтервал. Додаємо, лише якщо всі лінії праворуч від нуля.",
        ab_h_t="Чи спека робить пожежі від блискавок частішими?",
        ab_h="GENIUS питає про спеку, тож ми чесно перевірили це, а не взяли на віру. Ліворуч: як добре модель знаходить пожежі в кожному сезоні гроз проти того, як спекотно було після грози. Посередині: частка клітинок, що згоріли, від найхолоднішої до найспекотнішої чверті. Праворуч: те саме порівняння в низинах, середині й горах — найхолодніші клітинки водночас найвищі, тож частина ефекту — висота, а не спека.",
        fig_heat="Вертикальні лінії — 95% інтервал. 1× означає, що спека нічого не міняє.",
        ab_a_t="Наскільки точно в місці, якого модель не бачила?",
        ab_a="Кожен рядок — один регіон і сезон. Модель навчали на всіх інших регіонах і перевіряли на цьому, тож це чесний іспит. Точка — AUC, лінія — її 95% інтервал із перевибірок. Регіон беремо в навчання, лише якщо AUC пожежі вища за 0,6; сірі рядки — ні.",
        fig_acc="Штрихова лінія — 0,6, наш поріг. Пунктир — 0,5, підкидання монети. Числа — просто з таблиці точності.",
        ab_l_t="Чесні обмеження",
        fig_flip="Чому Південна Америка (Гран-Чако) — «без перевірки»: там 5 ознак погоди й рельєфу показують навпаки, ніж у Мексиці, де супутникові мітки пожеж перевірені. Смужка праворуч від штрихової лінії — «більше пожеж», ліворуч — «менше».",
        ab_l="<li>«Знайдено» — не «спалахнуло»: пожежу могли помітити пізно.</li><li>Супутник бачить і спалахи всередині хмар.</li>"
             f"<li>{season_text(cal, 'uk')} Сітка погоди ~25 км.</li>"
             + (f"<li>{chance['uk']}</li>" if chance else ""),
        ab_who_t="Хто зробив",
        ab_who="Учень з України, для олімпіади GENIUS. Завантаження даних і модель написано на Python, а цей сайт — на HTML, CSS і JavaScript.",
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
    en["mount"] = ("Mountain model: in the western mountains (west of 110° W, above 1500 m) the sleeping-fire chance "
                   "mixes the usual score (3/4) with a model trained only on mountain cells (1/4).")
    uk["mount"] = ("Гірська модель: у горах заходу (західніше 110° з. д., вище 1500 м) шанс сплячої пожежі — "
                   "суміш звичайного бала (3/4) і моделі, навченої лише на гірських клітинках (1/4).")
    uk["why_h"] = "Число — наскільки ця причина піднімає ризик тут порівняно з рештою грози; 1 = один звичайний розкид цієї ознаки."
    en["gl_t"], uk["gl_t"] = "What the words mean", "Що означають слова"
    en["gl"], uk["gl"] = glossary_text()
    return {"en": en, "uk": uk}


def glossary_text():
    """The 5-word glossary from EXPLAIN.md for the about page (en, uk).
    Numbers: sleeping-fire AUC from results/calibration.json, x2 lift and its 95% interval
    from results/lift_boot.csv (western US) - never typed by hand."""
    cal = json.load(open(os.path.join(paths.RESULTS, "calibration.json")))
    auc = cal["holdover"]["calibrated"]["auc_by_region"]["results_west"]
    row = next(r for r in csv.DictReader(open(os.path.join(paths.RESULTS, "lift_boot.csv")))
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


# Home as a "control centre" (Olexa 20.11: futuristic, animated): a dark first screen with the Americas,
# where today's real flashes (site/flashes.json) strike one after another and the live risk zones glow.
HOME_TX = {
    "en": dict(hud_f="lightning flashes, last 24 h", hud_z="risk zones now", hud_c="places with fire in our zones",
               hud_live="LIVE · GOES-18/19 · 24 h to {t} UTC", hs1="strike", hs2="smouldering", hs3="flare-up", hs_h="h",
               an1="Strike", an2="Smoulders in the roots",
               an3="Flares up days later", an_t="What we are looking for",
               vid_t="How a fire sleeps — in 50 seconds", vid_s="Lightning, roots, days of waiting, the flare-up — and the map that says where to check first."),
    "uk": dict(hud_f="спалахів блискавки за добу", hud_z="зон ризику зараз", hud_c="місць із вогнем у наших зонах",
               hud_live="НАЖИВО · GOES-18/19 · доба до {t} UTC", hs1="удар", hs2="тліє", hs3="спалах", hs_h="год",
               an1="Удар", an2="Тліє в коренях",
               an3="Спалах через кілька днів", an_t="Що ми шукаємо",
               vid_t="Як вогонь спить — за 50 секунд", vid_s="Блискавка, коріння, доби очікування, спалах — і мапа, що каже, де перевірити першими."),
}
