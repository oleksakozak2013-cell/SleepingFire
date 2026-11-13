"""DOES THE ZONE BLUR EAT THE LIFT? (read-only check)
What it does: takes the same leave-one-region-out predictions as zone_threshold.py,
  but instead of cutting cells directly ("chance >= N x base") it draws the real map zones
  with zones.build (blur 1.3, land mask, drop zones < 30 km2), one storm day at a time,
  and reads the zone level of every cell back from build.
  For each level and region it compares, for sleeping fires:
    area   = share of cells (with strikes) inside the zone
    caught = share of real sleeping fires inside the zone
    lift   = caught / area   (> 1 means the zone is better than chance)
  "cells" = the direct cut, "blur" = what the map really shows.
Input:  results*/cells.csv, model.json. Nothing is written to model.json.
Output: results/zone_threshold_blur.csv
Run: python zone_threshold_blur.py
"""
import os
import numpy as np
import pandas as pd
import zones
from zone_threshold import loo, BASE


def map_levels(df, hold):
    """Zone level of every cell, as the map would draw it (one build per storm day)."""
    cells = pd.DataFrame(dict(cx=df.cx.values, cy=df.cy.values, lon=df.cx.values / 10 + .05, lat=df.cy.values / 10 + .05,
                              ratio=hold / BASE, hold=hold, fire=hold, n=df.n.values,
                              rain=df.rain_storm_mm.values, tmax=df.tmax_after.values, elev=0,
                              last=df.t_mid.astype(str).values, trained=True, weather=True))
    level = np.zeros(len(cells))
    for _, idx in cells.groupby(df.day.values).indices.items():
        _, lv = zones.build(cells.iloc[idx].reset_index(drop=True))
        level[idx] = lv
    return level


def main():
    parts, P, ys = loo()
    rows = []
    for held, df in parts.items():
        hold = P[held]["holdover"]
        y = ys["holdover"][held]
        lv = map_levels(df, hold)
        for L in zones.LEVELS:
            for how, inz in (("cells", hold >= L * BASE), ("blur", lv >= L)):
                area = inz.mean()
                caught = y[inz].sum() / y.sum() if y.sum() else np.nan
                rows.append(dict(region=held, level=L, how=how, cells=len(y), fires=int(y.sum()),
                                 area=round(area, 4), caught=round(caught, 4),
                                 lift=round(caught / area, 2) if area else np.nan))
        print(held, "done", flush=True)
    out = pd.DataFrame(rows)
    os.makedirs("results", exist_ok=True)
    out.to_csv(os.path.join("results", "zone_threshold_blur.csv"), index=False)
    pd.set_option("display.width", 200)
    print(out.pivot_table(index=["region", "level"], columns="how", values=["area", "caught", "lift"]).round(3).to_string())


if __name__ == "__main__":
    main()
