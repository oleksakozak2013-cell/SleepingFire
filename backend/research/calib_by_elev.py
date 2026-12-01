"""ARE THE PERCENTAGES HONEST IN MOUNTAINS AND LOWLANDS? (СВІТ-49)
What it does: the same honest "leave one region out" predictions as calib.py (loo_z), then
every cell is put in the lower, middle or upper third of elevation INSIDE its own region
(a high region is not compared with a low one). For each third: mean predicted fire chance
vs the real share of cells that burned, with a 95% bootstrap interval of the gap.
Two predictions are checked: raw sigmoid(z) and Platt-calibrated sigmoid(a*z+b), where
a, b are learned on the OTHER regions only (honest, as in platt_by_region.py).
A gap above 2 percentage points means the percentages are not honest in that third.
Input:  results/regions/<region>/cells.csv (+ weather extras), via loo_z cache.
Output: results/calib_by_elev.json and a printed table. Does NOT touch the model.
Run: python backend/research/calib_by_elev.py

Чи чесні відсотки моделі окремо в низинах, середині й горах свого регіону.
"""
import json
import os

import numpy as np
import pandas as pd

from sleeping_fire import paths
from sleeping_fire.config import keep_own_country
from sleeping_fire.model.calibrate import loo_z, platt, sig
from sleeping_fire.model.train import FEATS, REGIONS
from sleeping_fire.sources.weather_history import add_extra

OUT = paths.RESULTS / "calib_by_elev.json"
N_BOOT = 1000
GAP_LIMIT_PP = 2.0
THIRDS = ("lower", "middle", "upper")


def load_parts():
    """Cells of every region that has cells.csv, same filtering as calib.py."""
    return {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")),
                         paths.data_dir(d)).dropna(subset=FEATS)
            for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}


def pooled_frame(parts):
    """One row per cell: elevation third inside its region, raw and honest-calibrated chance, fire."""
    zs = loo_z(parts)[0]["fire"]
    rows = []
    for held, df in parts.items():
        others = [d for d in parts if d != held]
        a, b = platt(np.concatenate([zs[d] for d in others]),
                     np.concatenate([parts[d]["fire"].values.astype(float) for d in others]))
        z = zs[held]
        third = pd.qcut(df["elev_m"].rank(method="first"), 3, labels=False).values
        rows.append(pd.DataFrame({"region": held, "third": third, "raw": sig(z),
                                  "calibrated": sig(a * z + b), "fire": df["fire"].values.astype(float)}))
    return pd.concat(rows, ignore_index=True)


def gap_row(q, rng):
    """Mean prediction vs real fire share in one elevation third, gap in p.p. with 95% bootstrap."""
    y = q["fire"].values
    row = {"cells": int(len(q)), "fires": int(y.sum()), "burned_pct": round(100 * y.mean(), 2)}
    idx = [rng.integers(0, len(q), len(q)) for _ in range(N_BOOT)]
    for kind in ("raw", "calibrated"):
        p = q[kind].values
        gaps = [100 * (p[i].mean() - y[i].mean()) for i in idx]
        row[kind] = {"predicted_pct": round(100 * p.mean(), 2),
                     "gap_pp": round(100 * (p.mean() - y.mean()), 2),
                     "predicted_to_real": round(float(p.mean() / max(y.mean(), 1e-9)), 2),
                     "gap_ci95": [round(float(x), 2) for x in np.percentile(gaps, [2.5, 97.5])]}
    return row


def verdict(table):
    """Which thirds break the 2 p.p. honesty limit (by the calibrated prediction)."""
    bad = [t for t, r in table.items() if abs(r["calibrated"]["gap_pp"]) > GAP_LIMIT_PP]
    # Fires burn in ~0.4% of cells, so 2 p.p. is far too loose: also flag a 1.5x miss either way.
    off = [t for t, r in table.items() if not 1 / 1.5 <= r["calibrated"]["predicted_to_real"] <= 1.5]
    return {"gap_limit_pp": GAP_LIMIT_PP, "thirds_over_limit": bad,
            "thirds_off_by_1_5x": off, "honest": not bad and not off}


def main():
    rng = np.random.default_rng(0)
    q = pooled_frame(load_parts())
    table = {THIRDS[t]: gap_row(q[q.third == t], rng) for t in range(3)}
    for t, r in table.items():
        print(t, r)
    out = {"by_elevation_third": table, "regions": sorted(q.region.unique().tolist()), "verdict": verdict(table)}
    print(out["verdict"])
    json.dump(out, open(OUT, "w"), indent=1)


if __name__ == "__main__":
    main()
