"""WHICH ZONE THRESHOLD IS HONEST? (read-only check)
What it does: leave-one-region-out, exactly like calib.py (train on the other regions,
  recalibrate with a, b learned on the other regions, predict the held-out one).
  For each threshold it counts, per region:
    area   = share of cells (with strikes) inside the zone
    caught = share of real fires that were inside the zone
  A zone is useful only if caught > area (lift = caught / area > 1).
  Models: "simple" (any-fire chance x sleeping share of other regions; the map draws it),
  "holdover" (own sleeping-fire model, for comparison) and "fire".
  Thresholds checked:
    - zones.py levels: sleeping-fire chance >= 1x, 2x, 4x, 8x, 16x the base rate
    - plain percents: sleeping-fire and any-fire chance >= 1, 2, 5, 10 %
Note: zones.py also blurs the field a little; this check uses cells directly.
Input:  results*/cells.csv, model.json (base rate only). Nothing is written to model.json.
Output: results/zone_threshold.csv
Run: python backend/research/zone_threshold.py
"""
import json
import os
import numpy as np
import pandas as pd
from sleeping_fire.model.train import FEATS, REGIONS, fit
from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire.model.calibrate import logit, sig, platt
from sleeping_fire import paths

BASE = json.load(open(paths.MODEL))["holdover"]["base_rate"]


CACHE = os.path.join(paths.CACHE, "loo_cache.pkl")


def cache_key():
    """Fingerprint of everything loo() depends on: model.json, the model code, and each region's cells.csv."""
    import hashlib
    h = hashlib.sha256()
    code = paths.ROOT / "backend" / "sleeping_fire"
    for f in [paths.MODEL, code / "model" / "train.py", code / "model" / "calibrate.py", code / "config.py",
              code / "sources" / "weather_history.py", __file__]:
        h.update(open(f, "rb").read())
    for d in REGIONS:
        c = paths.results_dir(d) / "cells.csv"
        if os.path.exists(c):
            st = os.stat(c)
            h.update(f"{d}:{st.st_size}:{int(st.st_mtime)}".encode())
    return h.hexdigest()


def loo():
    """Same as loo_fresh(), but cached in cache/loo_cache.pkl (the model is trained 3x, ~4 min).
    The cache is used only while cache_key() is the same; otherwise it is recomputed."""
    import pickle
    key = cache_key()
    try:
        with open(CACHE, "rb") as f:
            saved = pickle.load(f)
        if saved["key"] == key:
            return saved["value"]
    except (OSError, EOFError, KeyError, pickle.UnpicklingError):
        pass
    value = loo_fresh()
    os.makedirs("cache", exist_ok=True)
    with open(CACHE, "wb") as f:
        pickle.dump({"key": key, "value": value}, f)
    return value


def loo_fresh():
    """Leave-one-region-out predictions: returns cells per region, calibrated chances p[region][model], truth ys."""
    parts ={d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
    zs = {"fire": {}, "holdover": {}}
    for held in parts:
        train = pd.concat([parts[d] for d in parts if d != held], ignore_index=True)
        q = train[FEATS].quantile([0.01, 0.99])
        test = parts[held].copy()
        test[FEATS] = test[FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
        for t in zs:
            zs[t][held] = logit(fit(train, t), test)
    ys = {t: {d: parts[d][t].values.astype(float) for d in parts} for t in zs}

    def calibrated(t, held):
        others = [d for d in parts if d != held]
        a, b = platt(np.concatenate([zs[t][d] for d in others]), np.concatenate([ys[t][d] for d in others]))
        return sig(a * zs[t][held] + b)

    def simple(held):
        # The model the MAP draws since 13.11: calibrated any-fire chance x the share of fires
        # that were "sleeping" in the OTHER regions (like simple() in calib.py).
        others = [d for d in parts if d != held]
        share = sum(ys["holdover"][d].sum() for d in others) / max(1.0, sum(ys["fire"][d].sum() for d in others))
        return calibrated("fire", held) * share

    p = {held: {t: calibrated(t, held) for t in zs} for held in parts}
    for held in parts:
        p[held]["simple"] = simple(held)
    return parts, p, ys


def main():
    parts, P, ys = loo()
    # "simple" = what the map draws; "holdover" = own sleeping-fire model, kept for comparison
    tests = [(m, "x_base", L, L * BASE) for m in ("simple", "holdover") for L in (1, 2, 4, 8, 16)]
    tests += [(t, "percent", v, v / 100) for t in ("simple", "holdover", "fire") for v in (1, 2, 5, 10)]
    rows = []
    for held in parts:
        p = P[held]
        for t, kind, v, cut in tests:
            inz = p[t] >= cut
            for target in ("holdover", "fire"):
                y = ys[target][held]
                area = inz.mean()
                caught = (y[inz].sum() / y.sum()) if y.sum() else np.nan
                rows.append(dict(region=held, model=t, kind=kind, threshold=v, target=target,
                                 cells=len(y), fires=int(y.sum()), area=round(area, 4),
                                 caught=round(caught, 4), lift=round(caught / area, 2) if area else np.nan))
    df = pd.DataFrame(rows)
    os.makedirs("results", exist_ok=True)
    df.to_csv(os.path.join(paths.RESULTS, "zone_threshold.csv"), index=False)
    pd.set_option("display.width", 200)
    own = df[df.model.replace("simple", "holdover") == df.target]  # each model judged on its own target
    print(f"holdover base rate = {BASE:.5f}")
    print(own.pivot_table(index=["model", "kind", "threshold"], columns="region",
                          values=["area", "caught", "lift"]).round(3).to_string())


if __name__ == "__main__":
    main()
