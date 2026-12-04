"""Guard: the numbers on the website must match the result files.

Input:  results_west/stats.json   (analyze.py: flashes, fires, sleeping, median hours asleep)
        results/calibration.json  (calib.py: square-days checked, AUC per region with 95% range)
        results/day_auc.csv       (day_auc.py: AUC for each storm day, western US; about.html only)
        site/web/index.html, site/web/about.html (built by build_site.py)
Output: "OK" and exit 0, or a list of missing numbers and exit 1.

Usage:  python backend/tests/test_site_numbers.py            # checks site/web
        python backend/tests/test_site_numbers.py some/dir   # checks index.html + about.html in another folder
"""
import json
import os
import sys
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

HERE = str(paths.ROOT)
REGS = ["results_west", "results_canada", "results_canada_east", "results_east_us"]


def expected():
    """Every number written both ways: English (1,233 / 0.72) and Ukrainian (1 233 / 0,72)."""
    ws = json.load(open(os.path.join(paths.results_dir("west"), "stats.json"), encoding="utf-8"))
    cal = json.load(open(os.path.join(paths.RESULTS, "calibration.json"), encoding="utf-8"))
    num = lambda x, sep: f"{x:,}".replace(",", sep)
    out = {}
    for name in ["flashes", "fires", "sleeping"]:
        out[name] = [num(ws[name], ","), num(ws[name], " ")]
    med = round(ws["sleep_median_h"])
    out["median asleep"] = [f"{med} h", f"{med} год"]
    cells = json.load(open(paths.MODEL, encoding="utf-8"))["cells"]   # what the live model learned on
    out["square-days"] = [num(cells, ","), num(cells, " ")]
    for model in ["fire", "holdover"]:
        m = cal[model]["calibrated"]
        for r in REGS:
            lo, hi = m["auc_ci95_by_region"][r]
            s = f"{m['auc_by_region'][r]:.2f} ({lo:.2f}–{hi:.2f})"
            out[f"AUC {model} {r}"] = [s, s.replace(".", ",")]
        out[f"AUC {model} mean"] = [f"{m['auc_region_mean']:.2f}", f"{m['auc_region_mean']:.2f}".replace(".", ",")]
    sm = f"{cal['holdover']['simple']['auc_region_mean']:.2f}"
    out["AUC simple rule mean"] = [sm, sm.replace(".", ",")]
    return out


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else str(paths.SITE_OUT)
    exp = expected()
    bad = []
    for page in ["index.html", "about.html"]:
        text = open(os.path.join(folder, page), encoding="utf-8").read()
        for name, forms in exp.items():
            for f in forms:
                if f not in text:
                    bad.append(f"{page}: {name} — '{f}' not found")
    # The day-by-day sentence lives only on about.html; it must be rebuilt from day_auc.csv.
    sys.path.insert(0, HERE)
    from sleeping_fire.site.texts import day_auc_text
    about = open(os.path.join(folder, "about.html"), encoding="utf-8").read()
    for lang, sent in day_auc_text().items():
        if sent not in about:
            bad.append(f"about.html: day-by-day AUC sentence ({lang}) differs from results/day_auc.csv")
    if bad:
        print("FAIL: site numbers differ from result files")
        print("\n".join(bad))
        sys.exit(1)
    print(f"OK: {len(exp)} numbers × 2 languages × 2 pages match stats.json / calibration.json")


if __name__ == "__main__":
    main()
