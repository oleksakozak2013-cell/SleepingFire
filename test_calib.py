"""Guard: the map's percentages must stay recalibrated (no network, < 1 s).

Why: train.py rewrites model.json from scratch and drops fire.calib / holdover.calib,
which calib.py adds. Then predict.py silently shows raw percentages again (about 2x too high).

Checks:
  1. model.json has fire.calib and holdover.calib, each exactly 2 finite numbers (a, b).
  2. They equal calib_a_b in results/calibration.json (the numbers calib.py measured).
  3. model.json is not newer than results/calibration.json (calib.py writes model.json
     a moment after calibration.json, so 60 s of slack). Newer = trained again after calib.

Usage:  python test_calib.py [model.json] [results/calibration.json]
Prints "OK ..." or the failed checks; exit code 0 / 1.
"""
import json
import math
import os
import sys

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

FIX = "run: python calib.py"
SLACK_S = 60


def check(model_path="model.json", calib_path=os.path.join("results", "calibration.json")):
    errors = []
    model = json.load(open(model_path, encoding="utf-8"))
    report = json.load(open(calib_path, encoding="utf-8"))
    for target in ("fire", "holdover"):
        ab = model.get(target, {}).get("calib")
        if not (isinstance(ab, list) and len(ab) == 2
                and all(isinstance(v, (int, float)) and math.isfinite(v) for v in ab)):
            errors.append(f"model.json {target}.calib missing or not 2 numbers ({ab}) - {FIX}")
            continue
        want = report.get(target, {}).get("calib_a_b")
        if want is None or any(abs(x - y) > 1e-3 for x, y in zip(ab, want)):
            errors.append(f"{target}.calib {ab} != calibration.json {want} - {FIX}")
    if os.path.getmtime(model_path) > os.path.getmtime(calib_path) + SLACK_S:
        errors.append(f"model.json is newer than calibration.json (trained again?) - {FIX}")
    return errors


if __name__ == "__main__":
    errs = check(*sys.argv[1:3])
    if errs:
        print("FAIL: " + "; ".join(errs))
        sys.exit(1)
    m = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "model.json", encoding="utf-8"))
    print(f"OK fire.calib {m['fire']['calib']}, holdover.calib {m['holdover']['calib']}, matches calibration.json")
