"""Offline test for predict.why() — the "why is the risk high here" line on the map (no network).

Input:  model.json
Output: "OK" or the failed checks.
Run:    python backend/tests/test_why.py

site/demo.json keeps only rounded rain/tmax/elev, not all model features, so the test makes
20 random cells inside the model's own lo..hi range (fixed seed) and uses their average as ref,
exactly like predict.py does with the cells of one storm.

Checks, for every cell:
  1. The pushes add up to z(cell) - z(ref), within 1e-6, where z is the model score computed
     independently from prob() (logit of the probability, Platt fix switched off).
  2. The two reasons why() names are the two biggest positive pushes (above 0.05).
If someone changes why() so that ref is the training mean for some features, check 1 fails.
"""
import json
import math
import random
import sys
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

from sleeping_fire.model.predict import prob, pushes, why

m = json.load(open(paths.MODEL, encoding="utf-8"))
fire = {k: v for k, v in m["fire"].items() if k != "calib"}   # raw z, no Platt stretch
rng = random.Random(14)


def z(x):
    p = prob(fire, x)
    return math.log(p / (1 - p))


cells = [{f: rng.uniform(lo, hi) for f, lo, hi in zip(m["features"], m["lo"], m["hi"])}
         for _ in range(20)]
ref = {f: sum(c[f] for c in cells) / len(cells) for f in m["features"]}

errors = []
for i, x in enumerate(cells):
    push = pushes(m["fire"], x, ref)
    gap = sum(p for p, _, _ in push) - (z(x) - z(ref))
    if abs(gap) > 1e-6:
        errors.append(f"cell {i}: pushes sum differs from z(cell) - z(ref) by {gap:.2e}")
    top = [f"{f}:{d}" for p, f, d in sorted(push, reverse=True) if p > 0.05][:2]
    if why(m["fire"], x, ref) != top:
        errors.append(f"cell {i}: why() = {why(m['fire'], x, ref)}, biggest pushes = {top}")

if errors:
    print("FAIL\n  " + "\n  ".join(errors))
    sys.exit(1)
print(f"OK: 20 cells, pushes add up to z(cell) - z(ref) within 1e-6, why() names the 2 biggest")
