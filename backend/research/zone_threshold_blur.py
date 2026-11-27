"""DOES THE ZONE BLUR EAT THE LIFT? (read-only check)
What it does: takes the same leave-one-region-out predictions as zone_threshold.py,
  but instead of cutting cells directly ("chance >= N x base") it draws the real map zones
  with zones.build (blur sigma, default zones.SIGMA = 0.6, land mask, drop zones < min_km2, default 30), one storm day at a time,
  and reads the zone level of every cell back from build.
  For each level and region it compares, for sleeping fires:
    area   = share of cells (with strikes) inside the zone
    caught = share of real sleeping fires inside the zone
    lift   = caught / area   (> 1 means the zone is better than chance)
  "cells" = the direct cut, "blur" = what the map really shows.
  Levels are counted from the region's own average chance (own_base.json), as on the map.
Input:  results*/cells.csv, model.json. Nothing is written to model.json.
Output: results/zone_threshold_blur.csv
Run: python backend/research/zone_threshold_blur.py
"""
import os
import sys
import numpy as np
import pandas as pd
from sleeping_fire.map import zones
from research.zone_threshold import loo, BASE
from sleeping_fire import paths


def map_levels(df, hold, min_km2=zones.MIN_ZONE_KM2, sigma=zones.SIGMA, base=BASE):
    """Zone level of every cell, as the map would draw it (one build per storm day)."""
    cells = pd.DataFrame(dict(cx=df.cx.values, cy=df.cy.values, lon=df.cx.values / 10 + .05, lat=df.cy.values / 10 + .05,
                              ratio=hold / base, hold=hold, fire=hold, n=df.n.values,
                              rain=df.rain_storm_mm.values, tmax=df.tmax_after.values, elev=0,
                              last=df.t_mid.astype(str).values, trained=True, weather=True))
    level = np.zeros(len(cells))
    counts = []
    for _, idx in cells.groupby(df.day.values).indices.items():
        zs, lv = zones.build(cells.iloc[idx].reset_index(drop=True), min_km2, sigma)
        level[idx] = lv
        counts.append(len(zs))
    return level, float(np.mean(counts))


def main():
    # Usage: python backend/research/zone_threshold_blur.py [min_km2 ...] [--sigma 0.6,1.0,1.3]
    #   default: 30 km2 and sigma 1.3; "0 10 30" compares sizes, --sigma compares blur widths
    args = sys.argv[1:]
    sigmas = [zones.SIGMA]
    if "--sigma" in args:
        k = args.index("--sigma")
        sigmas = [float(v) for v in args[k + 1].split(",")]
        args = args[:k] + args[k + 2:]
    sizes = [float(a) for a in args] or [zones.MIN_ZONE_KM2]
    parts, P, ys = loo()
    rows = []
    for held, df in parts.items():
      y = ys["holdover"][held]
      for model in ("simple", "holdover"):  # simple = what the map draws; holdover = own model
        hold = P[held][model]
        # the map counts levels from the region's own average (own_base.json, simple model)
        base = zones.OWN.get(held[len("results_"):], BASE)
        for sg in sigmas:
          for mk in sizes:
            lv, zpd = map_levels(df, hold, mk, sg, base)
            first = mk == sizes[0] and sg == sigmas[0]
            for L in zones.LEVELS:
                ways = (("cells", hold >= L * base), ("blur", lv >= L)) if first else (("blur", lv >= L),)
                for how, inz in ways:
                    area = inz.mean()
                    caught = y[inz].sum() / y.sum() if y.sum() else np.nan
                    rows.append(dict(region=held, model=model, sigma=sg if how == "blur" else -1, min_km2=mk if how == "blur" else -1, level=L, how=how,
                                     cells=len(y), fires=int(y.sum()), zones_per_day=round(zpd, 1),
                                     area=round(area, 4), caught=round(caught, 4),
                                     lift=round(caught / area, 2) if area else np.nan))
        print(held, "done", flush=True)
    out = pd.DataFrame(rows)
    os.makedirs("results", exist_ok=True)
    out.to_csv(os.path.join(paths.RESULTS, "zone_threshold_blur.csv"), index=False)
    pd.set_option("display.width", 200)
    print(out.pivot_table(index=["model", "region", "level"], columns=["how", "sigma", "min_km2"],
                          values=["area", "caught", "lift"]).round(3).to_string())
    print(out[out.how == "blur"].groupby(["model", "region", "sigma", "min_km2"]).zones_per_day.first().to_string())


if __name__ == "__main__":
    main()
