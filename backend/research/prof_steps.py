"""Where does loading + training time go? (read-only profiler, model.json is never touched)

Times each step that train.py / calib.py / reg_sweep.py repeat for every region:
read cells.csv, keep_own_country, add_extra, dropna, and fit() for both targets.
Input:  results*/cells.csv (+ data*/ weather extras)
Run: python backend/research/prof_steps.py
Output: printed table + results/prof_steps.csv (step, seconds).
"""
import os, sys, time
from sleeping_fire import paths
t0 = time.perf_counter()
import pandas as pd
from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.train import FEATS, REGIONS, fit
T_IMPORT = time.perf_counter() - t0

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def main():
    tot = {"imports": T_IMPORT}

    def tick(name, start):
        tot[name] = tot.get(name, 0.0) + time.perf_counter() - start

    parts = {}
    for d in REGIONS:
        f = paths.results_dir(d) / "cells.csv"
        if not os.path.exists(f):
            continue
        s = time.perf_counter(); df = pd.read_csv(f); tick("read cells.csv", s)
        s = time.perf_counter(); df = keep_own_country(d, df); tick("keep_own_country", s)
        s = time.perf_counter(); df = add_extra(df, paths.data_dir(d)); tick("add_extra", s)
        s = time.perf_counter(); parts[d] = df.dropna(subset=FEATS); tick("dropna", s)
    df = pd.concat(parts.values(), ignore_index=True)
    for t in ("fire", "holdover"):
        s = time.perf_counter(); fit(df, t); tick("fit " + t, s)
    rows = sorted(tot.items(), key=lambda kv: -kv[1])
    for k, v in rows:
        print(f"{k:20s} {v:7.2f} s")
    print("cells:", len(df))
    pd.DataFrame(rows, columns=["step", "seconds"]).to_csv(os.path.join(paths.RESULTS, "prof_steps.csv"), index=False)


if __name__ == "__main__":
    main()
