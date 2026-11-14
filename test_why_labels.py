"""Offline test: every reason on a zone card has a human label in English and Ukrainian.

    python test_why_labels.py   ->  prints "OK" or the missing labels.

predict.why() writes reasons like "soil_before:hi" or "relief_m:lo" for any feature the map
model uses. The map shows build_site.WHY words for them; a missing word would show the raw
name (e.g. "w_log_energy:hi") on the card. Checks, for every feature in model.json (fire and
holdover) and train.FEATS_FOR:
  1. build_site.WHY has an entry with 4 non-empty words (en hi, en lo, uk hi, uk lo).
  2. No word is a raw feature name and no word repeats inside one language (hi != lo).
"""
import json
import sys
if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

from build_site import WHY
from train import FEATS_FOR

m = json.load(open("model.json", encoding="utf-8"))
feats = set(m["fire"]["features"]) | set(m["holdover"]["features"])
for t in FEATS_FOR.values():
    feats |= set(t)

bad = []
for f in sorted(feats):
    words = WHY.get(f)
    if not words or len(words) != 4 or not all(w and w.strip() for w in words):
        bad.append(f"{f}: needs 4 words (en hi, en lo, uk hi, uk lo), has {words}")
        continue
    if any(f in w or "_" in w for w in words):
        bad.append(f"{f}: raw name in a label {words}")
    if words[0] == words[1] or words[2] == words[3]:
        bad.append(f"{f}: hi and lo say the same {words}")

print(f"features checked: {len(feats)}")
if bad:
    print("FAIL")
    print("\n".join(bad))
    sys.exit(1)
print("OK")
