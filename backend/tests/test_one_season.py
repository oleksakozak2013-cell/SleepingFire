"""Guard: the "one season is not the truth" sentence on the map page matches the result files (no network, < 1 s).

Why: jury reads one season's map; mountain_calib.py showed a single season can be x0.55...x1.5 of reality
while all seasons together are honest. The sentence must carry exactly those numbers.

Input:  results/mountain_calib.json, results/season_level.json
Usage:  python backend/tests/test_one_season.py
Output: "OK ..." or the failed checks; exit code 0 / 1.
"""
import json
import os
import sys
from sleeping_fire import paths
from sleeping_fire.site.texts import one_season_text

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def main():
    f = os.path.join(paths.RESULTS, "mountain_calib.json")
    if not os.path.exists(f):
        print("OK (no mountain_calib.json, sentence is empty)")
        return 0
    d = json.load(open(f, encoding="utf-8"))
    r = [v["after"]["predicted_to_real"] for v in d["by_season"].values()]
    pool = d["pooled"]["after"]["predicted_to_real"]
    t = one_season_text()
    want_en = [f"×{min(r):.2f}", f"×{max(r):.2f}", f"×{pool:.2f}"]
    want_uk = [w.replace(".", ",") for w in want_en]
    bad = [w for w in want_en if w not in t["en"]] + [w for w in want_uk if w not in t["uk"]]
    if bad:
        print("FAIL: missing in sentence:", bad)
        return 1
    print("OK one-season sentence:", ", ".join(want_en))
    return 0


if __name__ == "__main__":
    sys.exit(main())
