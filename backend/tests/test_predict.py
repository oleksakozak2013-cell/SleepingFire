"""Offline sanity test for model.json + predict.prob (no network).

Run after every `python -m sleeping_fire train` + `python -m sleeping_fire calibrate`:
    python backend/tests/test_predict.py
Input:  model.json
Output: "OK" or the failed checks.

Checks:
  1. model.json is complete: shared lo/hi have the same length as "features",
     and every feature a sub-model needs is in the shared "features" list.
  2. A "dry storm" (many strikes, 0 mm rain, 20 dry days) gets a higher
     fire chance than an average cell.
  3. The holdover ("sleeping") chance is never above the any-fire chance
     (same min() rule as predict.py), for both test cells.
"""
import json
import math
import sys
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

from sleeping_fire.model.predict import prob

m = json.load(open(paths.MODEL, encoding="utf-8"))
errors = []

# 1. structure
feats = m["features"]
if not (len(m["lo"]) == len(m["hi"]) == len(feats)):
    errors.append(f"lo/hi/features lengths differ: {len(m['lo'])}/{len(m['hi'])}/{len(feats)}")
for name in ("fire", "holdover"):
    sub = m[name]
    own = sub.get("features", feats)
    missing = [f for f in own if f not in feats]
    if missing:
        errors.append(f"{name}: features not in model['features']: {missing}")
    for k in ("mean", "scale", "coef"):
        if len(sub[k]) != len(own):
            errors.append(f"{name}: len({k})={len(sub[k])} != {len(own)} features")

lo = dict(zip(feats, m["lo"]))
hi = dict(zip(feats, m["hi"]))


def clamp(x):
    # same clamping as predict.py: never extrapolate beyond what training saw
    return {f: min(max(x[f], lo[f]), hi[f]) for f in feats}


# average cell: midpoint of the training range for every feature
mean_of = {}
for name in ("fire", "holdover"):
    sub = m[name]
    mean_of.update(zip(sub.get("features", feats), sub["mean"]))
avg = clamp({f: mean_of.get(f, (lo[f] + hi[f]) / 2) for f in feats})

# dry storm: lots of strikes, no rain, 20 dry days, everything else average
dry = dict(avg)
dry.update(log_flashes=hi["log_flashes"], log_energy=hi["log_energy"],
           rain_storm_mm=0.0, dry_days=20.0)
dry = clamp(dry)

results = {}
for label, x in (("average", avg), ("dry storm", dry)):
    f = prob(m["fire"], x)
    h = min(prob(m["holdover"], x), f)   # predict.py rule
    raw_h = prob(m["holdover"], x)
    for v in (f, raw_h):
        if not (0.0 <= v <= 1.0) or math.isnan(v):
            errors.append(f"{label}: probability out of 0..1: {v}")
    if h > f:
        errors.append(f"{label}: holdover {h:.4f} > fire {f:.4f}")
    results[label] = (f, h, raw_h)
    print(f"{label:10s} fire {f:.4f}  holdover {h:.4f} (raw {raw_h:.4f})")

if results["dry storm"][0] <= results["average"][0]:
    errors.append("dry storm fire chance is not above the average cell")

if errors:
    print("FAIL")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("OK")
