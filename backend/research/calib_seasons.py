"""Are the percentages still honest after СВІТ-65 (seasons in the live model)?

What it does: the live model learns on the 4 base regions AND the extra seasons
(train.load_seasons), but calibrate.HeldOut still learns its Platt pairs on the 4
base regions only. Here every part of the live pool (base region or season) is
held out in turn: the "any fire" model learns on all other parts EXCEPT the same
place in the same year (west <-> west_aug are both 2024). Platt a, b is learned
like calibrate's group pair: on the held-out predictions of the other parts of the
same group (east / west), never on the tested part. Then the tested cells are cut
into 10 equal deciles by risk: promised fires (sum of %) vs burned (count).
For the top decile the ratio promised/burned gets a 95 % bootstrap interval.
Input:  results/regions/*/cells.csv (+ weather extras), same pool as train.py.
Output: results/calib_seasons.json and a printed table. model.json is not changed.
Usage:  python backend/research/calib_seasons.py
"""
import json

import numpy as np
import pandas as pd

from sleeping_fire import paths
from sleeping_fire.config import SEASONS, group_of
from sleeping_fire.model.calibrate import logit, platt, sig
from sleeping_fire.model.train import FEATS, fit, load_regions, load_seasons

N_DEC = 10
N_BOOT = 2000
LIMIT = 1.5          # top decile: promised and burned may differ at most 1.5x
BASE_YEAR = 2024     # the base regions are July 2024


def place_year(d):
    """'results_west_aug' -> ('west', 2024): which place and year a part covers."""
    name = paths.region_name(d)
    if name in SEASONS:
        return SEASONS[name][0], SEASONS[name][1].year
    return name, BASE_YEAR


def held_out_z(parts):
    """Raw z of every part from a model that saw neither it nor its same-place-same-year twin."""
    zs = {}
    for held in parts:
        train = pd.concat([p for d, p in parts.items() if place_year(d) != place_year(held)], ignore_index=True)
        q = train[FEATS].quantile([0.01, 0.99])
        test = parts[held][FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
        zs[held] = logit(fit(train, "fire"), test)
        print(f"  {paths.region_name(held):18s} trained on {len(train)} cells", flush=True)
    return zs


def group_risk(zs, ys, held):
    """Platt of the held part's group, learned on the OTHER parts of that group (other places/years)."""
    others = [d for d in zs if place_year(d) != place_year(held) and group_of(d) == group_of(held)]
    others = others or [d for d in zs if place_year(d) != place_year(held)]
    a, b = platt(np.concatenate([zs[d] for d in others]), np.concatenate([ys[d] for d in others]))
    return sig(a * zs[held] + b)


def ratio_boot(p, y, seed=0):
    rng = np.random.default_rng(seed)
    r = []
    for _ in range(N_BOOT):
        i = rng.integers(0, len(p), len(p))
        r.append(p[i].sum() / max(y[i].sum(), 0.5))
    return [round(float(np.percentile(r, 2.5)), 3), round(float(np.percentile(r, 97.5)), 3)]


def deciles(p, y):
    order = np.argsort(p, kind="stable")
    parts = np.array_split(order, N_DEC)
    rows = [{"decile": k + 1, "cells": len(i), "promised": round(float(p[i].sum()), 2), "burned": int(y[i].sum())}
            for k, i in enumerate(parts)]
    return rows, parts[-1]


def report(p, y):
    rows, top = deciles(p, y)
    promised, burned = float(p[top].sum()), float(y[top].sum())
    ratio = promised / max(burned, 0.5)
    return {"cells": len(y), "fires": int(y.sum()), "deciles": rows,
            "top_ratio": round(ratio, 3), "top_ratio_ci95": ratio_boot(p[top], y[top]),
            "top_within_limit": bool(1 / LIMIT <= ratio <= LIMIT)}


def print_table(out):
    for d, r in out.items():
        t = r["deciles"][-1]
        print(f"{d:18s} fires {r['fires']:5d}  top decile: promised {t['promised']:8.2f} burned {t['burned']:5d}"
              f"  ratio {r['top_ratio']:.2f} CI95 {r['top_ratio_ci95']}  {'OK' if r['top_within_limit'] else 'OFF'}")


def main():
    parts = {**load_regions(), **load_seasons()}
    zs = held_out_z(parts)
    ys = {d: parts[d]["fire"].values.astype(float) for d in parts}
    out = {paths.region_name(d): report(group_risk(zs, ys, d), ys[d]) for d in parts}
    print_table(out)
    json.dump({"limit": LIMIT, "by_part": out}, open(paths.RESULTS / "calib_seasons.json", "w"), indent=1)


if __name__ == "__main__":
    main()
