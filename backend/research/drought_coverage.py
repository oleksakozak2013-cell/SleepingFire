"""drought_coverage.py - IS THE 30-DAY RAIN READY IN EVERY TRAINING REGION? (СВІТ-92, model.json NOT touched)

Why: СВІТ-91 adds rain30_mm to the model only when every training region has it,
  otherwise the model would learn "no data" instead of "drought".
What: for every training region (database REGIONS, extra SEASONS, satellite FIRMS_REGIONS)
  the share of its cells that got a rain30_mm value from data/<r>/drought30.csv.
Rule: the feature may be switched on when every region has coverage >= 0.95.
Input:  results/regions/<r>/cells.csv, data/<r>/drought30.csv
Output: results/drought_coverage.csv, results/drought_coverage.json
Run:    python backend/research/drought_coverage.py
"""
import json
import pandas as pd

from sleeping_fire import paths
from sleeping_fire.sources.drought30 import coverage

READY = 0.95


def table():
    from research.loro_check import load
    rows = []
    for k, cells in load()[0].items():
        r = paths.region_name(k)
        has = (paths.data_dir(r) / "drought30.csv").exists()
        rows.append({"region": r, "cells": len(cells), "has_file": has,
                     "coverage": round(coverage(cells, paths.data_dir(r)), 3) if has else 0.0})
    df = pd.DataFrame(rows).sort_values("coverage").reset_index(drop=True)
    df["ready"] = df.coverage >= READY
    return df


def verdict(df):
    left = df[~df.ready].region.tolist()
    if not left:
        return f"rain30_mm ready in all {len(df)} regions (>= {READY}) - СВІТ-91 may switch it on"
    return f"rain30_mm ready in {int(df.ready.sum())} of {len(df)} regions; not yet: {', '.join(left)}"


def main():
    df = table()
    out = paths.RESULTS
    df.to_csv(out / "drought_coverage.csv", index=False)
    v = verdict(df)
    (out / "drought_coverage.json").write_text(json.dumps(
        {"ready_at": READY, "regions": df.to_dict("records"), "verdict": v}, indent=1, ensure_ascii=False),
        encoding="utf-8")
    print(df.to_string(index=False))
    print(v)


if __name__ == "__main__":
    main()
