"""LEAVE-ONE-REGION-OUT CHECK (СВ-АМ3, English summary for the GENIUS final)
What it does: for every region, train on ALL OTHER regions and test on this one.
  This is the honest question "would the model work in a place it never saw?".
Regions: the 4 North-American ones (labels from fire databases, weight 1) plus any
  FIRMS region (config.FIRMS_REGIONS) whose results_<name>/cells.csv already exists
  (labels from satellite hotspots, weaker -> weight FIRMS_WEIGHT).
  Plus every extra season (config.SEASONS, e.g. canada_2023) with cells.csv: database labels,
  weight 1, marked "season" (same place, other year - "would it work next year?").
Rule from PILOT.md: a new region with AUC < 0.6 stays in the "untested" map layer only;
  old regions must not get worse (west >= 0.73 for "fire").
Input:  results_<region>/cells.csv (+ data_<region>/ weather extras).
Output: results/loro.json. Does NOT touch model.json.
Run: python backend/research/loro_check.py             (all regions that have cells.csv)
     python backend/research/loro_check.py --no-firms  (database regions only -> results/loro_nofirms.json)
     python backend/research/loro_check.py --firms=mexico_ca  (only these satellite regions -> results/loro_firms_mexico_ca.json)

Перевірка «залиш-один-регіон»: вчимо на всіх інших, міряємо на цьому.
Запуск: python backend/research/loro_check.py            (лише перевірка)
        python backend/research/loro_check.py --no-firms (лише старі регіони, для порівняння)
"""
import json, os, sys
import pandas as pd
from sleeping_fire.model.train import fit, auc, FEATS, REGIONS
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.config import keep_own_country, FIRMS_REGIONS, SEASONS
from sleeping_fire import paths

FIRMS_WEIGHT = 0.5      # satellite label = half a database label (cause of fire unknown)
MIN_AUC_NEW = 0.6       # below this a new region is not trusted on the map
TARGETS = ("fire", "holdover")


def load():
    parts, weight = {}, {}
    for d in REGIONS:   # database-labelled regions
        p = paths.results_dir(d) / "cells.csv"
        if os.path.exists(p):
            parts[d] = add_extra(keep_own_country(d, pd.read_csv(p)), paths.data_dir(d)).dropna(subset=FEATS)
            weight[d] = 1.0
    for k in SEASONS:   # СВІТ-1: extra seasons of a database region (same place, other year)
        d = "results_" + k
        p = paths.results_dir(d) / "cells.csv"
        if os.path.exists(p):
            parts[d] = add_extra(keep_own_country(d, pd.read_csv(p)), paths.data_dir(k)).dropna(subset=FEATS)
            weight[d] = 1.0
    if "--no-firms" not in sys.argv:
        only = next((a.split('=', 1)[1].split(',') for a in sys.argv if a.startswith('--firms=')), None)
        for k in (only or FIRMS_REGIONS):   # satellite-labelled regions, only once analyze.py made them
            d = "results_" + k
            p = paths.results_dir(d) / "cells.csv"
            if os.path.exists(p):
                parts[d] = add_extra(pd.read_csv(p), paths.data_dir(k)).dropna(subset=FEATS)
                weight[d] = FIRMS_WEIGHT
    return parts, weight


def main():
    parts, weight = load()
    out = {"firms_weight": FIRMS_WEIGHT, "regions": {}}
    for test in parts:
        train = [d for d in parts if d != test]
        df = pd.concat([parts[d] for d in train], ignore_index=True)
        w = pd.concat([pd.Series(weight[d], index=parts[d].index) for d in train], ignore_index=True).values
        row = {"cells": len(parts[test]), "label": "firms" if weight[test] < 1 else "database"}
        if test[8:] in SEASONS:   # same territory as another region, other year
            row["label"] = "season"
        for t in TARGETS:
            if parts[test][t].nunique() < 2:   # no positives -> AUC undefined
                row[t] = None
                continue
            row[t] = auc(fit(df, t, w=w), parts[test], t)
        if row["label"] in ("firms", "season"):
            row["trusted"] = bool(row["fire"] is not None and row["fire"] >= MIN_AUC_NEW)
        out["regions"][test[8:]] = row
        print(test[8:], row, flush=True)
    os.makedirs("results", exist_ok=True)
    only = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--firms=")), None)
    name = ("results/loro_nofirms.json" if "--no-firms" in sys.argv
            else f"results/loro_firms_{only.replace(',', '_')}.json" if only else "results/loro.json")
    json.dump(out, open(name, "w"), indent=1)
    print("записано", name)


if __name__ == "__main__":
    main()
