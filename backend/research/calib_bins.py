"""Is the risk honest in every region? Expected vs real fires in 5 risk bins.

What it does: the same "leave one region out" models as calib.py. For every
held-out region the cells are split into 5 equal-size bins by predicted fire
risk (calibrated with Platt a, b learned on the OTHER regions, as in
platt_by_region.py). In each bin: expected fires = sum of risks, real fires =
count. For the top bin the gap |expected - real| gets a 95 % bootstrap interval
(cells of that bin resampled 2000 times).
Input:  results/regions/*/cells.csv (+ weather extras).
Output: results/calib_bins.json and a printed table. model.json is not changed.

With --group, Platt for a held-out region is learned only on the other
regions of its group ("east" = east US + east Canada, "west" = the rest), so
the east does not borrow the west's fire rate. Brier score is printed too.
With --live, the risk uses the east/west Platt pairs saved in model.json by
calibrate (fire.calib_group) - the numbers the map really shows (СВІТ-35).

Usage:  python backend/research/calib_bins.py [--group | --live]
"""
import json
import sys
import os

import numpy as np
import pandas as pd

from sleeping_fire import paths
from sleeping_fire.config import group_of, keep_own_country
from sleeping_fire.model.calibrate import loo_z, platt, sig
from sleeping_fire.model.train import FEATS, REGIONS
from sleeping_fire.sources.weather_history import add_extra

N_BINS = 5
N_BOOT = 2000
def load_parts():
    return {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")),
                         paths.data_dir(d)).dropna(subset=FEATS)
            for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}


def honest_risk(zs, ys, held, by_group=False):
    others = [d for d in zs if d != held and (not by_group or group_of(d) == group_of(held))]
    a, b = platt(np.concatenate([zs[d] for d in others]), np.concatenate([ys[d] for d in others]))
    return sig(a * zs[held] + b)


def live_risk(zs, held):
    """The map's own percentages: the model.json pair of the region's group."""
    a, b = json.load(open(paths.MODEL))["fire"]["calib_group"][group_of(held)]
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
    return {"cells": len(y), "fires": int(y.sum()), "brier": round(float(np.mean((p - y) ** 2)), 6), "bins": rows,
            "top_gap": round(gap, 2), "top_gap_ci95": gap_boot(p[top], y[top])}


def print_table(out):
    for d, r in out.items():
        top = r["bins"][-1]
        print(f"{d:18s} fires {r['fires']:4d}  top bin: expected {top['expected']:7.2f} real {top['real']:4d}"
              f"  gap {r['top_gap']:.2f} CI95 {r['top_gap_ci95']}  Brier {r['brier']:.5f}")


def main():
    by_group, live = "--group" in sys.argv, "--live" in sys.argv
    parts = load_parts()
    z_all, _ = loo_z(parts)
    zs = z_all["fire"]
    ys = {d: parts[d]["fire"].values.astype(float) for d in parts}
    risk = (lambda d: live_risk(zs, d)) if live else (lambda d: honest_risk(zs, ys, d, by_group))
    out = {d: region_report(risk(d), ys[d]) for d in parts}
    print_table(out)
    name = "calib_bins_live.json" if live else "calib_bins_group.json" if by_group else "calib_bins.json"
    json.dump(out, open(os.path.join(paths.RESULTS, name), "w"), indent=1)


if __name__ == "__main__":
    main()
