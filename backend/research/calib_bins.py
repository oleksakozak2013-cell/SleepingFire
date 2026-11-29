"""Is the risk honest in every region? Expected vs real fires in 5 risk bins.

What it does: the same "leave one region out" models as calib.py. For every
held-out region the cells are split into 5 equal-size bins by predicted fire
risk (calibrated with Platt a, b learned on the OTHER regions, as in
platt_by_region.py). In each bin: expected fires = sum of risks, real fires =
count. For the top bin the gap |expected - real| gets a 95 % bootstrap interval
(cells of that bin resampled 2000 times).
Input:  results/regions/*/cells.csv (+ weather extras).
Output: results/calib_bins.json and a printed table. model.json is not changed.

Usage:  python backend/research/calib_bins.py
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

N_BINS = 5
N_BOOT = 2000


def load_parts():
    return {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")),
                         paths.data_dir(d)).dropna(subset=FEATS)
            for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}


def honest_risk(zs, ys, held):
    others = [d for d in zs if d != held]
    a, b = platt(np.concatenate([zs[d] for d in others]), np.concatenate([ys[d] for d in others]))
    return sig(a * zs[held] + b)


def bins_table(p, y):
    order = np.argsort(p, kind="stable")
    rows = []
    for k, idx in enumerate(np.array_split(order, N_BINS)):
        rows.append({"bin": k + 1, "cells": len(idx), "risk_from": round(float(p[idx].min()), 5),
                     "risk_to": round(float(p[idx].max()), 5),
                     "expected": round(float(p[idx].sum()), 2), "real": int(y[idx].sum())})
    return rows, np.array_split(order, N_BINS)[-1]


def gap_boot(p, y, seed=0):
    rng = np.random.default_rng(seed)
    gaps = [abs(p[i].sum() - y[i].sum()) for i in (rng.integers(0, len(p), len(p)) for _ in range(N_BOOT))]
    return [round(float(np.percentile(gaps, 2.5)), 2), round(float(np.percentile(gaps, 97.5)), 2)]


def region_report(p, y):
    rows, top = bins_table(p, y)
    gap = abs(float(p[top].sum()) - float(y[top].sum()))
    return {"cells": len(y), "fires": int(y.sum()), "bins": rows,
            "top_gap": round(gap, 2), "top_gap_ci95": gap_boot(p[top], y[top])}


def main():
    parts = load_parts()
    z_all, _ = loo_z(parts)
    zs = z_all["fire"]
    ys = {d: parts[d]["fire"].values.astype(float) for d in parts}
    out = {d: region_report(honest_risk(zs, ys, d), ys[d]) for d in parts}
    for d, r in out.items():
        top = r["bins"][-1]
        print(f"{d:18s} fires {r['fires']:4d}  top bin: expected {top['expected']:7.2f} real {top['real']:4d}"
              f"  gap {r['top_gap']:.2f} CI95 {r['top_gap_ci95']}")
    json.dump(out, open(os.path.join(paths.RESULTS, "calib_bins.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
