"""feat_forest.py - DOES THE FOREST MAP HELP THE MODEL? (reads only, model.json NOT touched)

New features for every ~10 km cell, from the Copernicus Land Cover 100 m map (2019):
  forest_share - share of the cell covered by forest (classes 111-126: closed and open
                 forests of every leaf type). Trees hold a smouldering ember for days.
  grass_share  - share of shrubs and grass (classes 20 and 30). Grass burns fast but
                 rarely "sleeps".
  forest_dry   - forest_share x VPD after the storm: forest that is also dry (second run, 27.11).
Honest test (same as feat_new.py): leave-one-region-out with the logistic model.
For every feature set: base features vs base + new, AUC difference with a paired 95%
bootstrap interval. A feature set is KEPT for a model only if the interval is above 0 in
>= 3 of the 4 database regions (PILOT.md rule "beyond noise").
Input:  cache/landcover/<Copernicus GeoTIFF> (backend/jobs/download_forest.sh downloads it),
        results/regions/*/cells.csv (+ data/<region>/ weather extras)
Output: data/<region>/forest.csv (cx, cy, forest_share, grass_share, jungle_share),
        results/feat_forest.csv, results/feat_forest.json
Run:   python backend/research/feat_forest.py            (about 10-20 min, run in background)
       python backend/research/feat_forest.py --selftest

Чи допомагає мапа лісів: частка лісу й трави в кожній клітинці, перевірка «залиш-один-регіон».
"""
import json
import os
import sys

import numpy as np
import pandas as pd

from sleeping_fire import paths
from sleeping_fire.geo.forest import region_table
from sleeping_fire.model.train import FEATS_FOR, REGIONS
from research.feat_new import logit_score
from research.loro_check import load
from research.model_compare import fast_auc

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

SETS = {"forest": ["forest_share"], "grass": ["grass_share"], "forest+grass": ["forest_share", "grass_share"],
        # added after the first run (forest helped in the dry West, hurt in the wet East):
        # does forest count only when the air is dry? forest_dry = forest_share x VPD after the storm
        "forest+forest_dry": ["forest_share", "forest_dry"]}
TARGETS = ("fire", "holdover")
MAIN = [paths.region_name(r) for r in REGIONS]   # the 4 database regions the rule counts
N_BOOT = 200
rng = np.random.default_rng(7)


def add_forest(df, key):
    """Join forest_share and grass_share to one region's cells (cached in data/<region>/forest.csv)."""
    out = paths.data_dir(key) / "forest.csv"
    if os.path.exists(out):
        grid = pd.read_csv(out)
    else:
        grid = region_table(df)
        grid.to_csv(out, index=False)
    df = df.merge(grid, on=["cx", "cy"], how="left")
    df["forest_dry"] = df.forest_share * df.vpd_after
    return df


def evaluate(parts):
    """Leave-one-region-out: base vs base + each feature set, paired bootstrap of the AUC gain."""
    rows = []
    for test in parts:
        te = parts[test]
        tr = pd.concat([parts[d] for d in parts if d != test], ignore_index=True)
        for t in TARGETS:
            y = te[t].values
            if y.sum() == 0 or tr[t].sum() == 0:
                continue
            base = FEATS_FOR[t]
            s0 = logit_score(tr, te, t, base)
            boots = [rng.integers(0, len(y), len(y)) for _ in range(N_BOOT)]
            b0 = np.array([fast_auc(y[b], s0[b]) for b in boots])
            for name, new in SETS.items():
                s1 = logit_score(tr, te, t, base + new)
                d = np.array([fast_auc(y[b], s1[b]) for b in boots]) - b0
                rows.append({"region": paths.region_name(test), "target": t, "features": name,
                             "cells": len(y), "positives": int(y.sum()),
                             "auc_base": round(fast_auc(y, s0), 4), "auc_with": round(fast_auc(y, s1), 4),
                             "diff_lo": round(float(np.nanpercentile(d, 2.5)), 4),
                             "diff_hi": round(float(np.nanpercentile(d, 97.5)), 4)})
                print(rows[-1], flush=True)
    return pd.DataFrame(rows)


def verdict(df):
    """For every model and feature set: in how many of the 4 database regions it helps beyond noise."""
    out, keep = {}, {}
    main = df[df.region.isin(MAIN)]
    for t in TARGETS:
        out[t] = {}
        for name in SETS:
            d = main[(main.target == t) & (main.features == name)]
            out[t][name] = {"regions_better_beyond_noise": int((d.diff_lo > 0).sum()),
                            "regions_worse_beyond_noise": int((d.diff_hi < 0).sum()),
                            "regions": len(d), "mean_diff": round(float((d.auc_with - d.auc_base).mean()), 4)}
        keep[t] = [n for n in SETS if out[t][n]["regions_better_beyond_noise"] >= 3]
    return out, keep


def selftest():
    from sleeping_fire.geo.forest import block_counts
    # 4 x 4 pixels of 0.05 degree = 2 x 2 cells of 0.1 degree, corner at lon 0, lat 0.2
    a = np.array([[111, 111, 30, 30],
                  [111, 20, 30, 40],
                  [200, 200, 112, 126],
                  [200, 200, 126, 50]], dtype=np.uint8)
    c = block_counts(a, 0.2, 0.0, 0.05, 0, 0, 2, 2)
    # row = cy, column = cx: (cy 0, cx 0) all sea; (0, 1) 3 forest (1 jungle) + town;
    # (1, 0) 3 forest + 1 shrub; (1, 1) 3 grass + 1 crop
    assert c["land"].tolist() == [[0, 4], [4, 4]], c["land"]
    assert c["forest"].tolist() == [[0, 3], [3, 0]], c["forest"]
    assert c["grass"].tolist() == [[0, 0], [1, 3]], c["grass"]
    assert c["jungle"].tolist() == [[0, 1], [0, 0]], c["jungle"]
    # a block that sticks out of the grid is cut, not wrapped
    c = block_counts(a, 0.2, -0.1, 0.05, 0, 0, 2, 2)
    assert c["land"].tolist() == [[4, 0], [4, 0]], c["land"]   # right half lands in cx 0
    print("selftest OK")


def main():
    parts, _ = load()
    parts = {k: add_forest(v.reset_index(drop=True), k).dropna(subset=["forest_share"]).reset_index(drop=True)
             for k, v in parts.items()}
    for k, v in parts.items():
        print(k, len(v), "cells, mean forest", round(float(v.forest_share.mean()), 3),
              "| in fire cells", round(float(v[v.fire == 1].forest_share.mean()), 3),
              "| in sleeping", round(float(v[v.holdover == 1].forest_share.mean()), 3), flush=True)
    df = evaluate(parts)
    df.to_csv(paths.RESULTS / "feat_forest.csv", index=False)
    v, keep = verdict(df)
    means = {paths.region_name(k): {"all": round(float(p.forest_share.mean()), 3),
                                    "fire": round(float(p[p.fire == 1].forest_share.mean()), 3),
                                    "sleeping": round(float(p[p.holdover == 1].forest_share.mean()), 3),
                                    "fires_in_jungle_cells": int(((p.fire == 1) & (p.jungle_share >= 0.5)).sum()),
                                    "fires": int(p.fire.sum())}
             for k, p in parts.items()}
    json.dump({"n_boot": N_BOOT, "rule": ">=3 of 4 database regions, paired 95% diff interval above 0",
               "forest_share_mean": means, "verdict": v, "keep": keep},
              open(paths.RESULTS / "feat_forest.json", "w"), indent=1)
    print(json.dumps(v, indent=1))
    print("keep:", keep, "| записано results/feat_forest.csv, .json")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
