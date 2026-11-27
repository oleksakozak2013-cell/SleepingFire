"""SV1v check - is the "untested estimate" layer sane? (reads only, trains nothing)

1. Training cells (results_*/cells.csv): how many cells and how many REAL fires the
   fuel-dry rule (zones.FUEL_DRY) keeps in every trained region. A good rule keeps
   almost all fires and drops wet cells.
2. Live map (site/risk.json, needs vpd/rhmin from predict.py of 16.11 or later):
   - west US: the layer must agree with the trained model - Spearman correlation of the
     risk with and without the rule on trained cells (cells the rule drops count as 0);
   - Amazon (lat -20..5, lon -75..-45): share of storm cells that the rule keeps
     (rainy season -> should be almost empty).
Input:  results_*/cells.csv, site/risk.json
Output: results/untested_check.json

Run: python backend/research/untested_check.py
"""
import glob, json, os, sys
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from sleeping_fire.config import SEASONS
from sleeping_fire.map.zones import FUEL_DRY, fuel_dry

out = dict(fuel_dry=FUEL_DRY, train={})
for f in sorted(glob.glob(str(paths.REGIONS_RESULTS / "*" / "cells.csv"))):
    reg = os.path.basename(os.path.dirname(f))
    if reg in SEASONS:   # another month kept for the season test, the model is not trained on it
        continue
    d = pd.read_csv(f, usecols=["fire", "vpd_after", "rhmin_after", "rain_storm_mm"])
    y = d.fire > 0
    g = fuel_dry(d.vpd_after, d.rhmin_after, d.rain_storm_mm)
    out["train"][reg] = dict(cells=len(d), fires=int(y.sum()), cells_kept=round(float(g.mean()), 3),
                             fires_kept=round(float(g[y].mean()), 3) if y.any() else None)
    print(f"{reg:12s} cells {len(d):7d} kept {g.mean():.2f} | fires {int(y.sum()):4d} kept {g[y].mean():.2f}")

gj = json.load(open(paths.RISK))
p = pd.DataFrame([f["properties"] | dict(lon=f["geometry"]["coordinates"][0][0][0] + .05,
                                          lat=f["geometry"]["coordinates"][0][0][1] + .05) for f in gj["features"]])
out["live_window_end"] = gj["properties"]["window_end"]
if "vpd" not in p:
    out["live"] = "risk.json has no vpd yet - wait for the next daily predict.py"
    print("live:", out["live"])
else:
    p = p[p.weather].copy()
    p["dry"] = fuel_dry(p.vpd, p.rhmin, p.rain)
    w = p[p.trained & p.lon.between(-125, -102) & p.lat.between(31, 49.5)]
    if len(w) >= 10:
        rho = spearmanr(w.holdover, np.where(w.dry, w.holdover, 0)).correlation
        out["west"] = dict(cells=len(w), kept=round(float(w.dry.mean()), 3), spearman=round(float(rho), 3))
    else:
        out["west"] = dict(cells=len(w), note="too few storm cells in west US in this window")
    a = p[p.lon.between(-75, -45) & p.lat.between(-20, 5)]
    out["amazon"] = dict(cells=len(a), kept=round(float(a.dry.mean()), 3) if len(a) else None,
                         rain_median=round(float(a.rain.median()), 1) if len(a) else None)
    print("live west:", out["west"], "| amazon:", out["amazon"])
os.makedirs(paths.RESULTS, exist_ok=True)
json.dump(out, open(os.path.join(paths.RESULTS, "untested_check.json"), "w"), indent=1)
