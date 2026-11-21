"""Check: numpy add_extra (feats_many) gives exactly the same numbers as feats_at per unique
(point, day) - the version already proven equal to the old per-cell loop (check_extra_fast.py).
Runs on ALL regions. Run: python check_extra_numpy.py
"""
import os, time
import numpy as np
import pandas as pd
from config import keep_own_country
from get_weather_extra import add_extra, feats_at, coarse, EXTRA
from train import REGIONS


def reference(cells, data):
    ex = pd.read_csv(os.path.join(data, "weather_extra.csv"))
    ex["time"] = pd.to_datetime(ex.time, utc=True)
    by_point = {k: g for k, g in ex.groupby(["glat", "glon"], sort=False)}
    out, memo = [], {}
    for la, lo, d in zip(coarse(cells.lat), coarse(cells.lon), pd.to_datetime(cells.day, utc=True)):
        k = (la, lo, d)
        if k not in memo:
            memo[k] = feats_at(by_point[(la, lo)], d) if (la, lo) in by_point else (np.nan, np.nan)
        out.append(memo[k])
    return np.array(out, dtype=float)


for res in REGIONS:
    if not os.path.exists(os.path.join(res, "cells.csv")):
        continue
    cells = keep_own_country(res, pd.read_csv(os.path.join(res, "cells.csv")))
    t = time.time(); new = add_extra(cells, "data" + res[7:])[EXTRA].to_numpy(float); tn = time.time() - t
    ref = reference(cells, "data" + res[7:])
    assert np.array_equal(np.isnan(new), np.isnan(ref)), res + ": NaN differ"
    m = ~np.isnan(ref)
    diff = float(np.abs(new[m] - ref[m]).max())
    assert diff == 0, f"{res}: max diff {diff}"
    print(f"{res}: {len(cells)} cells, identical (NaN {int((~m).sum())}), add_extra {tn:.1f} s")
print("OK")
