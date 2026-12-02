"""Build the knowledge base for the future "Ask Sleeping Fire" assistant.

Input:  results/calibration.json, frontend/data/stats.json, frontend/data/zones_live.json
Output: frontend/data/kb.json (en + uk). Every number is read from the result files
(results/calibration.json, frontend/data/stats.json, frontend/data/zones_live.json),
nothing is typed in by hand, so the assistant cannot repeat a stale number.

The assistant (frontend/src/js/sf-ask.js) sends this file to a server endpoint together
with the question; the server must answer ONLY from it and say "I don't know"
otherwise. The endpoint does not exist yet, so the widget stays switched off.

Usage:  python -m sleeping_fire knowledge            -> writes frontend/data/kb.json
        python -m sleeping_fire knowledge --selftest -> checks the file matches the sources
"""
import json
import sys


from sleeping_fire import paths

ROOT = paths.ROOT
OUT = paths.SITE_DATA / "kb.json"
REG = {"results_west": ("western USA", "захід США"),
       "results_canada": ("western Canada", "захід Канади"),
       "results_canada_east": ("eastern Canada", "схід Канади"),
       "results_east_us": ("eastern USA", "схід США")}


def load(p):
    return json.loads((ROOT / p).read_text(encoding="utf-8"))


def fmt(x, lang):
    s = f"{x:,}" if isinstance(x, int) else f"{x}"
    return s.replace(",", " ").replace(".", ",") if lang == "uk" else s


def auc_list(d, lang):
    i = 0 if lang == "en" else 1
    return ", ".join(f"{REG[k][i]} {fmt(round(v, 3), lang)}" for k, v in d.items() if k in REG)


MIN_SLEEPING = 100   # a period needs this many sleeping fires before its top-1% check counts


def season_check(cal):
    """Numbers of the "other month / other year" check (calibrate.py season_holdout).

    Each storm period was held out in turn: train on the others, test on it.
    Returns periods, years, months, sleeping-fire AUC range and how many times the top 1%
    of cells overstated the sleeping-fire chance (periods with >= MIN_SLEEPING sleeping fires).
    """
    sh = cal["season_holdout"]
    per = sh["by_period"]
    ho = [v["holdover"] for v in per.values()]
    big = [h for h in ho if h["fires"] >= MIN_SLEEPING and h["top1pct_burned"] > 0]
    over = [h["top1pct_forecast"] / h["top1pct_burned"] for h in big]
    years = sorted({m[:4] for m in sh["months_in_data"]})
    return dict(periods=len(per), year0=years[0], year1=years[-1],
                months=sorted({int(m[5:]) for m in sh["months_in_data"]}),
                auc_lo=round(min(h["auc_region_mean"] for h in ho), 2),
                auc_hi=round(max(h["auc_region_mean"] for h in ho), 2),
                over_lo=round(min(over), 1), over_hi=round(max(over), 1), over_periods=len(big))


MONTHS = {"en": {6: "June", 7: "July", 8: "August"}, "uk": {6: "червень", 7: "липень", 8: "серпень"}}


def season_text(cal, lang):
    """One honest sentence about other months and years, every number from calibration.json."""
    c, u = season_check(cal), lang == "uk"
    n = lambda x: fmt(x, lang)
    months = "–".join([MONTHS[lang][c["months"][0]], MONTHS[lang][c["months"][-1]]])
    if u:
        return (f"Дані — {c['periods']} грозових періодів по ~11 днів ({c['year0']}–{c['year1']}, {months}). "
                f"Коли модель перевіряли на періоді, якого вона не бачила, AUC сплячої пожежі був "
                f"{n(c['auc_lo'])}–{n(c['auc_hi'])}, а в найризиковішому 1% квадратів вона обіцяла сплячу "
                f"в {n(c['over_lo'])}–{n(c['over_hi'])} раза частіше, ніж справді горіло "
                f"(у {c['over_periods']} періодах, де сплячих пожеж ≥ {MIN_SLEEPING}).")
    return (f"Data is {c['periods']} storm periods of ~11 days ({c['year0']}–{c['year1']}, {months}). "
            f"Tested on a period it never saw, the model's sleeping-fire AUC was {n(c['auc_lo'])}–{n(c['auc_hi'])}, "
            f"and in the riskiest 1% of squares it promised a sleeping fire {n(c['over_lo'])}–{n(c['over_hi'])} "
            f"times more often than one really burned ({c['over_periods']} periods with >= {MIN_SLEEPING} sleeping fires).")


def build():
    cal, st = load(paths.RESULTS / "calibration.json"), load(paths.SITE_DATA / "stats.json")
    zl = load(paths.SITE_DATA / "zones_live.json")
    fa, ho = cal["fire"]["raw"]["auc_by_region"], cal["holdover"]["raw"]["auc_by_region"]
    lift, demo, live = st["demo"]["lift"], st["demo"], st["live"]
    zones = [f["properties"] for f in zl["features"]]
    top = sorted(zones, key=lambda p: -p["risk_max"])[:3]
    facts = {"auc_fire": {k: round(v, 3) for k, v in fa.items()},
             "auc_holdover": {k: round(v, 3) for k, v in ho.items()},
             "brier_lazy_fire": cal["fire"]["brier_lazy"],
             "lift": lift, "live_flashes": live["flashes"], "live_zones": live["zones"],
             "live_window_end": live["window_end"],
             "demo_fires": demo["fires"],
             "top_live_zones": [{"id": p["id"], "level": p["level"], "peak": p["peak"],
                                 "risk_max": p["risk_max"], "fire_p": p["fire_p"],
                                 "trained": p["trained"], "why": p["why"]} for p in top]}
    l2, l4 = lift["2"], lift["4"]

    def text(lang):
        u = lang == "uk"
        f = lambda x: fmt(x, lang)  # noqa: E731
        return [
            ("what", "Що це" if u else "What it is",
             ("Sleeping Fire шукає «сплячі» пожежі: блискавка підпалює корінь чи торф, вогонь тліє "
              "непомітно й спалахує через дні після грози. Мапа показує, де після сьогоднішніх гроз "
              "варто перевірити першими.") if u else
             ("Sleeping Fire looks for holdover ('sleeping') fires: lightning ignites a root or peat, the "
              "fire smoulders unseen and flares up days after the storm. The map shows where to check "
              "first after today's storms.")),
            ("data", "Дані" if u else "Data",
             ("Блискавки — супутник GOES (прилад GLM), погода — Open-Meteo (архів ERA5), рельєф — AWS Terrain Tiles, пожежі для навчання — "
              "бази WFIGS (США) і NFDB (Канада), гарячі точки наживо — NASA FIRMS. Усе відкрите.") if u else
             ("Lightning: GOES satellite (GLM instrument); weather: Open-Meteo (ERA5 archive); relief: AWS Terrain Tiles; training fires: "
              "WFIGS (USA) and NFDB (Canada) databases; live hotspots: NASA FIRMS. All open data.")),
            ("sleeping", "Що таке «спляча»" if u else "What 'sleeping' means",
             ("Пожежу знайшли більш ніж через 24 год після останнього удару блискавки в межах 5 км. "
              f"У демо-грозі липня 2024: сплячих {f(demo['fires']['sleeping'])}, швидких "
              f"{f(demo['fires']['quick'])}.") if u else
             ("The fire was found more than 24 h after the last lightning strike within 5 km. In the "
              f"July 2024 demo storm: {f(demo['fires']['sleeping'])} sleeping, "
              f"{f(demo['fires']['quick'])} quick.")),
            ("zones", "Що означає ×2, ×4, ×8" if u else "What x2, x4, x8 mean",
             (f"Зона ×2 — ризик удвічі вищий за середній у своєму регіоні. Зони ×2 займають "
              f"{f(l2['area'])}% площі, а ловлять {f(l2['sleeping'])}% сплячих пожеж; зони ×4 — "
              f"{f(l4['area'])}% площі і {f(l4['sleeping'])}% сплячих.") if u else
             (f"A x2 zone has twice the average risk of its own region. x2 zones cover "
              f"{f(l2['area'])}% of the area but catch {f(l2['sleeping'])}% of sleeping fires; x4 zones "
              f"cover {f(l4['area'])}% and catch {f(l4['sleeping'])}%.")),
            ("check", "Як модель перевіряли" if u else "How the model was tested",
             ("Логістична регресія. Перевірка «залиш один регіон»: вчимо на інших, міряємо на регіоні, "
              f"якого модель не бачила. AUC для будь-якої пожежі: {auc_list(fa, lang)}; для сплячої: "
              f"{auc_list(ho, lang)}. 0,5 — вгадування, 1 — ідеал.") if u else
             ("Logistic regression. 'Leave one region out' check: train on the others, test on a region "
              f"the model never saw. AUC for any fire: {auc_list(fa, lang)}; for a sleeping fire: "
              f"{auc_list(ho, lang)}. 0.5 is guessing, 1 is perfect.")),
            ("drivers", "Що найважливіше" if u else "What matters most",
             ("Для сплячої пожежі найважливіше — сухе повітря після удару, далі сухі дні перед грозою "
              "й горбиста місцевість. Дощ під час грози й вологе повітря ризик знижують.") if u else
             ("For a sleeping fire the most important is dry air after the strike, then dry days before "
              "the storm and hilly ground. Rain during the storm and humid air lower the risk.")),
            ("live", "Що зараз" if u else "Right now",
             (f"За добу до {live['window_end'][:16].replace('T', ' ')} UTC: {f(live['flashes'])} спалахів, "
              f"{f(live['zones'])} зон ризику.") if u else
             (f"In the 24 h up to {live['window_end'][:16].replace('T', ' ')} UTC: {f(live['flashes'])} "
              f"flashes, {f(live['zones'])} risk zones.")),
            ("limits", "Чесні межі" if u else "Honest limits",
             (season_text(cal, "uk") + " Тип палива модель ще не знає; відсотки для "
              "сплячої пожежі грубі — модель упорядковує місця, але точним % не варто вірити. Поза "
              "регіонами навчання — шар «не перевірено». Азія й Австралія не покриті: безкоштовних "
              "супутникових блискавок там немає.") if u else
             (season_text(cal, "en") + " The model does not know fuel type yet; "
              "sleeping-fire percentages are rough — it ranks places, but do not trust exact %. Outside "
              "training regions the map shows an 'untested' layer. Asia and Australia are not covered: "
              "no free satellite lightning data there.")),
        ]

    rules = {"en": "Answer only from these facts. If the answer is not here, say you don't know. "
                   "Never give evacuation or safety orders: for danger, call local emergency services.",
             "uk": "Відповідай лише з цих фактів. Якщо відповіді тут немає — скажи, що не знаєш. "
                   "Не давай наказів про евакуацію чи безпеку: при небезпеці — місцеві рятувальники."}
    return {"generated_from": ["results/calibration.json", "frontend/data/stats.json",
                               "frontend/data/zones_live.json"],
            "facts": facts,
            **{lang: {"rules": rules[lang],
                      "sections": [{"id": i, "title": t, "text": x} for i, t, x in text(lang)]}
               for lang in ("en", "uk")}}


def selftest():
    kb, fresh = json.loads(OUT.read_text(encoding="utf-8")), build()
    assert kb == fresh, "kb.json is stale: run python -m sleeping_fire knowledge"
    for lang in ("en", "uk"):
        ids = [s["id"] for s in kb[lang]["sections"]]
        assert ids == [s["id"] for s in kb["en"]["sections"]], "en/uk sections differ"
        assert all(s["text"] for s in kb[lang]["sections"])
    raw = OUT.read_text(encoding="utf-8")
    assert not any(c in raw for c in "ыэъё"), "Russian letters in kb.json"
    print(f"kb OK: {len(kb['en']['sections'])} sections, en/uk, numbers match sources")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
