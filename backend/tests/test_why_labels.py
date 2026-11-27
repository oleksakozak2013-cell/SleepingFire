"""Offline test: every reason on a zone card has a human label in English and Ukrainian.

Input:  model.json, site/data/zones_*.json, site/data/history/zones_*.json
Output: "OK" or the missing labels.
Run:    python backend/tests/test_why_labels.py

predict.why() writes reasons like "soil_before:hi" or "relief_m:lo" for any feature the map
model uses. The map shows build_site.WHY words for them; a missing word would show the raw
name (e.g. "w_log_energy:hi") on the card. Checks, for every feature in model.json (fire and
holdover) and train.FEATS_FOR:
  1. build_site.WHY has an entry with 4 non-empty words (en hi, en lo, uk hi, uk lo).
  2. No word is a raw feature name and no word repeats inside one language (hi != lo).
  3. The real map data (site/data/zones_*.json and site/data/history/): every p.why key
     "feature:hi|lo" has WHY words, and among x4 and x8 zones at most half have an empty why
     (else the card stays silent about why the risk is high). Files older than predict.py
     (made before the current why()) only warn about empty reasons; the demo is always strict.
"""
import glob
import os
from datetime import datetime, timezone
import json
import sys
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

from sleeping_fire.site.build import WHY
from sleeping_fire.model.train import FEATS_FOR

m = json.load(open(paths.MODEL, encoding="utf-8"))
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

warn = []
code_t = datetime.fromtimestamp(os.path.getmtime(paths.ROOT / "backend" / "sleeping_fire" / "model" / "predict.py"), timezone.utc)
files = sorted(glob.glob(str(paths.SITE_DATA / "zones_*.json"))) + sorted(glob.glob(str(paths.SITE_DATA / "history" / "zones_*.json")))
for path in files:
    d = json.load(open(path, encoding="utf-8"))
    if not isinstance(d, dict) or "features" not in d:
        continue                       # zones_t0.json is a counter, not zones
    props = [z["properties"] for z in d["features"]]
    if not props or not any("why" in p for p in props):
        continue                       # made before zones had reasons
    for p in props:
        for k in p.get("why", []):
            f, _, side = k.partition(":")
            if f not in WHY or side not in ("hi", "lo"):
                bad.append(f"{path}: zone {p.get('id')} has unknown reason {k!r}")
    high = [p for p in props if p.get("level", 0) >= 4]
    empty = sum(1 for p in high if not p.get("why"))
    if high and empty > len(high) / 2:
        gen = d.get("properties", {}).get("generated", "")
        try:
            stale = datetime.strptime(gen, "%Y-%m-%dT%H:%M%z") < code_t
        except ValueError:
            stale = False
        msg = f"{path}: {empty} of {len(high)} x4/x8 zones have no reason"
        if stale and "demo" not in path:
            warn.append(msg + f" (made {gen}, before predict.py changed; the next daily run fixes it)")
        else:
            bad.append(msg)

print(f"features checked: {len(feats)}, zone files checked: {len(files)}")
for w in warn:
    print("warning:", w)
if bad:
    print("FAIL")
    print("\n".join(bad))
    sys.exit(1)
print("OK")
