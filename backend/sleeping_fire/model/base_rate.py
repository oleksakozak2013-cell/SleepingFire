"""OWN-REGION BASE RATE for the map zones (writes own_base.json)
Why: with one base rate for all regions, "x1" covered 69% of struck cells in the western US
  (lift only 1.31), so the map there was almost all yellow and said nothing.
  zone_threshold_region.py showed: levels counted from the region's OWN average chance
  give x2 = ~12% of the area with lift ~3 (west and Canada).
What: own base = mean predicted sleeping-fire chance (the "simple" model the map draws)
  over all struck cells of the region, from leave-one-region-out predictions
  (predictions only, no fire answers are used).
Input:  results*/cells.csv via zone_threshold.loo()
Output: own_base.json  {region: base}
Run: python -m sleeping_fire base-rate
"""
import json
from research.zone_threshold import loo, BASE
from sleeping_fire import paths


def main():
    parts, P, _ = loo()
    own = {held[len("results_"):] if held.startswith("results_") else "west": round(float(P[held]["simple"].mean()), 6)
           for held in parts}
    own["_global"] = round(float(BASE), 6)
    json.dump(own, open(paths.OWN_BASE, "w"), indent=1)
    print(own)


if __name__ == "__main__":
    main()
