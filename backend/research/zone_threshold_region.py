"""ONE THRESHOLD FOR ALL REGIONS, OR A SHARE OF AREA PER REGION? (read-only check)
Problem: zones.py draws a zone where the sleeping-fire chance >= 2x (or 4x) the base rate.
  In stormy regions this covers half the map, in quiet ones almost nothing.
Idea: instead, take the top 5 / 15 / 30 % riskiest cells among the cells with strikes
  on the SAME day in the SAME region (a share of area, not a fixed chance).
Method: the same leave-one-region-out predictions as zone_threshold.py / calib.py.
  For each rule and region: area = share of struck cells in the zone,
  caught = share of real fires inside the zone, lift = caught / area (>1 = better than chance).
Input:  results*/cells.csv, model.json (base rate). Nothing is written to model.json.
  Hybrid (top_share_period): top q % of ALL struck cells of the region over the whole period.
Output: results/zone_threshold_region.csv
Run: python backend/research/zone_threshold_region.py
"""
import os
import numpy as np
import pandas as pd
from research.zone_threshold import loo, BASE
from sleeping_fire import paths


def main():
    parts, P, ys = loo()
    rows = []
    for held, cells, model in [(h, c, m) for h, c in parts.items() for m in ("simple", "holdover")]:
        p = P[held][model]  # simple = what the map draws; holdover = own model
        day = cells["day"].values
        # rank inside each day: 0 = riskiest cell of that day, share = rank / cells that day
        share = pd.Series(p).groupby(day).rank(ascending=False, pct=True).values
        rules = [("x_base", L, p >= L * BASE) for L in (2, 4)]
        rules += [("top_share_day", q, share <= q / 100) for q in (5, 15, 30)]
        # hybrid: one threshold per region for the WHOLE period = top q% of all its struck cells
        # (only a quantile of our own predictions, no answers used)
        share_all = pd.Series(p).rank(ascending=False, pct=True).values
        rules += [("top_share_period", q, share_all <= q / 100) for q in (5, 15, 30)]
        # x4 rule, but with area matched: per region, same area as x4 -> fair comparison
        a4 = (p >= 4 * BASE).mean()
        rules += [("period_area_as_x4", round(a4 * 100, 1), share_all <= a4)]
        # own-region base: mean predicted chance of THIS region (predictions only, no answers)
        own = p.mean()
        rules += [("x_own_base", L, p >= L * own) for L in (2, 4)]
        for kind, v, inz in rules:
            for target in ("holdover", "fire"):
                y = ys[target][held]
                area = inz.mean()
                caught = y[inz].sum() / y.sum() if y.sum() else np.nan
                rows.append(dict(region=held, model=model, kind=kind, threshold=v, target=target, cells=len(y),
                                 fires=int(y.sum()), area=round(area, 4), caught=round(caught, 4),
                                 lift=round(caught / area, 2) if area else np.nan))
    df = pd.DataFrame(rows)
    os.makedirs("results", exist_ok=True)
    df.to_csv(os.path.join(paths.RESULTS, "zone_threshold_region.csv"), index=False)
    pd.set_option("display.width", 200)
    print(f"holdover base rate = {BASE:.5f}")
    for target in ("holdover", "fire"):
        print(f"\n== judged on: {target} ==")
        print(df[df.target == target].pivot_table(index=["model", "kind", "threshold"], columns="region",
                                                  values=["area", "caught", "lift"]).round(3).to_string())


if __name__ == "__main__":
    main()
