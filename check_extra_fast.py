"""Check: fast add_extra (unique keys + merge) gives exactly the same numbers as the old loop.
Run: python check_extra_fast.py [results_dir]   (default results_west; slow part takes minutes)
"""
import os, sys, time
import numpy as np
import pandas as pd
from get_weather_extra import add_extra, add_extra_slow, EXTRA

res = sys.argv[1] if len(sys.argv) > 1 else "results_west"
data = "data" + res[7:]
cells = pd.read_csv(os.path.join(res, "cells.csv"))
t = time.time(); fast = add_extra(cells, data); tf = time.time() - t
print(f"fast: {tf:.1f} s, cells {len(cells)}", flush=True)
t = time.time(); slow = add_extra_slow(cells, data); ts = time.time() - t
print(f"slow: {ts:.1f} s", flush=True)
for c in EXTRA:
    a, b = fast[c].to_numpy(float), slow[c].to_numpy(float)
    assert np.array_equal(np.isnan(a), np.isnan(b)), c + ": NaN differ"
    m = ~np.isnan(a)
    diff = float(np.abs(a[m] - b[m]).max()) if m.any() else 0.0
    assert diff == 0, f"{c}: max diff {diff}"
    print(f"{c}: identical, NaN {int((~m).sum())}, max diff 0")
print("OK")
