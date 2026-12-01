"""Guard: the AUC numbers in README.md / README.en.md must match calib.py results.

Input:  results/calibration.json (calib.py: fire.raw and holdover.raw AUC per region)
        results/regions/<region>/cells.csv and summary.txt ('Current numbers' table: regions,
        cells, fires and sleeping fires; must cover every config.REGIONS region)
        results/auc_by_delay.json (auc_by_delay: fire AUC by days after the last strike)
        results/lift_boot.csv (lift_boot.py: western US x2 zone area, lift, 95% interval;
        env LIFT_BOOT_CSV overrides the path, used to test this test)
        README.md (Ukrainian, decimal comma), README.en.md (English, decimal point)
Output: "OK" and exit 0 (plus a WARNING if model.json is newer than zones_demo.json), or a list of missing numbers and exit 1.

Usage:  python backend/tests/test_readme_numbers.py
"""
import json
import os
import sys
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

HERE = str(paths.ROOT)
REGS = ["results_west", "results_canada", "results_canada_east", "results_east_us"]


def expected():
    """Numbers as the README writes them: 3 decimals, point (en) or comma (uk)."""
    cal = json.load(open(os.path.join(paths.RESULTS, "calibration.json"), encoding="utf-8"))
    f3 = lambda x: f"{x:.3f}"
    out = {}
    fire = cal["fire"]["raw"]
    for r in REGS:
        lo, hi = fire["auc_ci95_by_region"][r]
        out[f"fire {r}"] = f"{f3(fire['auc_by_region'][r])}** ({f3(lo)}–{f3(hi)})"
    out["fire mean"] = f"**{f3(fire['auc_region_mean'])}**"
    hold = cal["holdover"]["raw"]
    out["holdover regions"] = " / ".join(f3(hold["auc_by_region"][r]) for r in REGS)
    out["holdover mean"] = f"**{f3(hold['auc_region_mean'])}**"
    return out


REG_NAMES = {"README.md": ["захід США", "захід Канади", "схід Канади", "схід США"],
             "README.en.md": ["western USA", "western Canada", "eastern Canada", "eastern USA"]}


def region_numbers():
    """'Current numbers' table: training regions, cells, fires and sleeping fires per region.

    Cells = results/regions/<r>/cells.csv after keep_own_country (what train.py learns on);
    lightning fires and sleeping ones = results/regions/<r>/summary.txt. Same order as REGS.
    """
    import re
    import pandas as pd
    from sleeping_fire.config import keep_own_country
    if len(REGS) != len(__import__("sleeping_fire.config", fromlist=["REGIONS"]).REGIONS):
        raise SystemExit("FAIL: REGS in test_readme_numbers.py differs from config.REGIONS")
    cells, fire, hold, fires_db, sleep_db = [], [], [], [], []
    for r in REGS:
        name = r.replace("results_", "")
        d = keep_own_country(name, pd.read_csv(paths.results_dir(r) / "cells.csv",
                                               usecols=["lon", "lat", "fire", "holdover"]))
        cells.append(len(d)); fire.append(int(d["fire"].sum())); hold.append(int(d["holdover"].sum()))
        s = open(paths.results_dir(r) / "summary.txt", encoding="utf-8").read()
        fires_db.append(int(re.search(r"Пожеж від блискавок: (\d+)", s).group(1)))
        sleep_db.append(int(re.search(r"спляча\s+(\d+)", s).group(1)))
    out = {}
    for page, sep in [("README.md", " "), ("README.en.md", ",")]:
        n = lambda x: f"{x:,}".replace(",", sep)
        names = REG_NAMES[page]
        out[page] = {
            "regions": ", ".join(names) + " |",
            "cells": f"**{n(sum(cells))}** (" + " + ".join(n(c) for c in cells) + ")",
            "fire/holdover cells": f"{n(sum(fire))} / {n(sum(hold))} ("
                                   + ", ".join(f"{a} {f}/{h}" for a, f, h in zip(names, fire, hold)) + ")",
            "fires in databases": ", ".join(f"{a} {n(x)}" for a, x in zip(names, fires_db)) + " |",
            "sleeping in databases": " / ".join(n(x) for x in sleep_db) + " |",
        }
    return out


def zone_numbers():
    """Western US x2 zone sentence in the 'How it works' table, per README language."""
    import csv
    path = os.environ.get("LIFT_BOOT_CSV") or os.path.join(paths.RESULTS, "lift_boot.csv")
    rows = [r for r in csv.DictReader(open(path, encoding="utf-8"))
            if r["region"] == "results_west" and r["level"] == "2"]
    if not rows:
        raise SystemExit(f"FAIL: no results_west level 2 row in {path}")
    r = rows[0]
    pct = f"{round(float(r['area']) * 100)}%"
    f1 = lambda x: f"{float(x):.1f}"
    lift, lo, hi = f1(r["lift"]), f1(r["lo95"]), f1(r["hi95"])
    c = lambda x: x.replace(".", ",")
    return {
        "README.md": {"zone x2 area/lift": f"зона ×2 — {pct} площі, у ній у {c(lift)} раза",
                      "zone x2 95%": f"95%: {c(lo)}–{c(hi)}"},
        "README.en.md": {"zone x2 area/lift": f"zone is {pct} of the area and holds {lift}×",
                         "zone x2 95%": f"95%: {lo}–{hi}"},
    }


def why_example():
    """'How the map explains a zone' example: the largest demo zone, its top fire chance,
    its two reasons (texts.WHY words) and the two model weights, per README language."""
    import ast
    z = json.load(open(os.path.join(paths.SITE_DATA, "zones_demo.json"), encoding="utf-8"))
    p = max(z["features"], key=lambda f: f["properties"]["area_km2"])["properties"]
    tree = ast.parse(open(os.path.join(HERE, "backend", "sleeping_fire", "site", "texts.py"), encoding="utf-8").read())
    words = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                 and any(getattr(t, "id", "") == "WHY" for t in n.targets))
    m = json.load(open(paths.MODEL, encoding="utf-8"))["fire"]
    w = dict(zip(m["features"], m["coef"]))
    feats = [k.split(":") for k in p["why"]]
    pick = lambda f, d, lang: words[f][(0 if d == "hi" else 1) + (2 if lang == "uk" else 0)]
    wts = [f"+{w[f]:.2f}" if w[f] > 0 else f"{w[f]:.2f}" for f, _ in feats]
    fp = f"{p['fire_p']:.1f}"
    # strength of each reason on the card (zones why_push, from predict.top_pushes)
    pw = [f"+{x:.2f}" for x in p.get("why_push", [])]
    if len(pw) != len(feats):
        pw = ["(why_push missing in zones_demo.json)"]
    return {
        "README.md": {"why fire_p": f"{fp.replace('.', ',')} %",
                      "why reasons": " · ".join(pick(f, d, "uk") for f, d in feats),
                      "why weights": " і ".join(x.replace(".", ",") for x in wts),
                      "why pushes": " і ".join(x.replace(".", ",") for x in pw),
                      "why card": " · ".join(f"{pick(f, d, 'uk')} {x.replace('.', ',')}" for (f, d), x in zip(feats, pw))},
        "README.en.md": {"why fire_p": f"{fp}%",
                         "why reasons": " · ".join(pick(f, d, "en") for f, d in feats),
                         "why weights": " and ".join(wts),
                         "why pushes": " and ".join(pw),
                         "why card": " · ".join(f"{pick(f, d, 'en')} {x}" for (f, d), x in zip(feats, pw))},
    }


def elev_numbers():
    """Elevation correction (calibrate.py fire.elev_check): promised/true per third, before→after.

    Only groups that passed (use=true) are quoted; e.g. 'гори 1,63→1,29×' / 'mountains 1.63→1.29×'.
    """
    cal = json.load(open(os.path.join(paths.RESULTS, "calibration.json"), encoding="utf-8"))
    chk = cal["fire"].get("elev_check", {})
    words = {"README.md": {"lower": "низини", "middle": "середина", "upper": "гори"},
             "README.en.md": {"lower": "lowlands", "middle": "middle", "upper": "mountains"}}
    out = {page: {} for page in words}
    for grp in chk.get("use_groups", []):
        before, after = chk[grp]["group"]["ratio_by_third"], chk[grp]["group_elev"]["ratio_by_third"]
        for page, names in words.items():
            for third, name in names.items():
                s = f"{name} {before[third]:.2f}→{after[third]:.2f}×"
                out[page][f"elev {grp} {third}"] = s.replace(".", ",") if page == "README.md" else s
    return out


def delay_numbers():
    """Fire AUC by days after the last strike (results/auc_by_delay.json), per README language.

    E.g. '1-й день 0,721 (0,711–0,731)' / 'day 1 0.721 (0.711–0.731)'.
    """
    groups = json.load(open(os.path.join(paths.RESULTS, "auc_by_delay.json"), encoding="utf-8"))["groups"]
    words = {"README.md": {"day_1": "1-й день", "days_2_3": "2–3-й день", "day_4_plus": "4-й день і пізніше"},
             "README.en.md": {"day_1": "day 1", "days_2_3": "days 2–3", "day_4_plus": "day 4 and later"}}
    out = {page: {} for page in words}
    for key, g in groups.items():
        lo, hi = g["auc_fire_model_ci95"]
        s = f"{g['auc_fire_model']:.3f} ({lo:.3f}–{hi:.3f})"
        for page, names in words.items():
            want = f"{names[key]} {s}"
            out[page][f"delay {key}"] = want.replace(".", ",") if page == "README.md" else want
    return out


def check_list():
    """TESTS from check_all.py, read with ast (no import, so nothing runs)."""
    import ast
    tree = ast.parse(open(os.path.join(HERE, "backend", "tests", "check_all.py"), encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "TESTS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("FAIL: TESTS list not found in check_all.py")


def checks_table_problems(page, text, tests):
    """README must say 'N of N' (N = tests + compile) and name every test file."""
    n = len(tests) + 1
    out = []
    if f"{n} of {n} OK" not in text:
        out.append(f"{page}: '{n} of {n} OK' not found (check_all.py has {n} checks)")
    for t in (os.path.basename(t) for t in tests):
        if f"`{t}`" not in text:
            out.append(f"{page}: check `{t}` is missing from the checks table")
    return out


def demo_stale_warning():
    """Warn (never fail) when model.json is newer than the demo storm zones.

    daily.sh never rebuilds site/data/zones_demo.json, so after train.py / calib.py
    the demo (and the README example built from it) still shows the old model.
    """
    model = paths.MODEL
    demo = os.path.join(paths.SITE_DATA, "zones_demo.json")
    if not (os.path.exists(model) and os.path.exists(demo)):
        return None
    if os.path.getmtime(model) <= os.path.getmtime(demo):
        return None
    return ("WARNING: model.json is newer than site/data/zones_demo.json — the demo storm "
            "was built with an older model, so the README example may be stale. Rebuild: "
            "python -m sleeping_fire predict --at 2024-07-17T06 && python -m sleeping_fire zones")


def main():
    warn = demo_stale_warning()
    if warn:
        print(warn)
    exp = expected()
    tests = check_list()
    zones = zone_numbers()
    whys = why_example()
    regs = region_numbers()
    elev = elev_numbers()
    delay = delay_numbers()
    bad = []
    for page, comma in [("README.md", True), ("README.en.md", False)]:
        text = open(os.path.join(HERE, page), encoding="utf-8").read()
        for name, s in exp.items():
            want = s.replace(".", ",") if comma else s
            if want not in text:
                bad.append(f"{page}: {name} — '{want}' not found")
        for name, want in zones[page].items():
            if want not in text:
                bad.append(f"{page}: {name} — '{want}' not found (results/lift_boot.csv)")
        for name, want in regs[page].items():
            if want not in text:
                bad.append(f"{page}: current numbers {name} — '{want}' not found (results/regions/*)")
        for name, want in elev[page].items():
            if want not in text:
                bad.append(f"{page}: {name} — '{want}' not found (calibration.json fire.elev_check)")
        for name, want in delay[page].items():
            if want not in text:
                bad.append(f"{page}: {name} — '{want}' not found (results/auc_by_delay.json)")
        for name, want in whys[page].items():
            if want not in text:
                bad.append(f"{page}: {name} — '{want}' not found (zones_demo.json, model.json)")
        bad += checks_table_problems(page, text, tests)
    if bad:
        print("FAIL: README differs from calibration.json, lift_boot.csv or check_all.py")
        print("\n".join(bad))
        if any("zones_demo.json" in b for b in bad):
            # daily.sh never rebuilds the demo (predict.py without --at, zones.py --live);
            # it changes only after a manual demo rebuild, e.g. after train.py / calib.py.
            print("HINT: the demo storm example changed (model.json or zones_demo.json was rebuilt). "
                  "Update the 'How the map explains a zone' example in README.md and README.en.md "
                  "with the numbers above — the code is fine, only the README example is stale.")
        sys.exit(1)
    print(f"OK: {len(exp)} AUC numbers × 2 READMEs match calibration.json; "
          f"zone x2 numbers match lift_boot.csv; delay AUC matches auc_by_delay.json; "
          f"{len(tests) + 1} checks listed")


if __name__ == "__main__":
    main()
