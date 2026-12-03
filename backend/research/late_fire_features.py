"""DOES "DRY WEATHER AFTER THE STORM" HELP WITH LATE FIRES? (СВІТ-64, for the GENIUS final)
What it does: late fires (4+ days after the strike) are ranked worse than day-1 fires
  (auc_by_delay.py). A sleeping fire needs the days AFTER the storm to stay dry, so we add
  two new features from the daily weather we already have (<data>/weather_extra.csv):
  - dry_after: how many days in a row after the storm day (day +1, +2, +3) had < 1 mm rain (0-3);
  - rain_after_mm: total rain on days +1..+3.
  (Lowest air humidity over 3 days after the strike is already in the model: rhmin_after.)
  Then the same honest leave-one-region-out test as auc_by_delay.py, twice: the model's
  usual features, and usual + the two new ones. AUC per delay group, with a paired bootstrap
  of the difference (same resampled cells for both models) - so we see if the gain is real.
Input:  results/regions/<region>/cells.csv, fires_matched.csv, data/<region>/weather_extra.csv.
Output: results/late_fire_features.json. Does NOT touch the trained model.
Run: python backend/research/late_fire_features.py

Чи допомагає «суха погода після грози» пізнім пожежам (4+ доби)? Дві нові ознаки, LORO до й після.
"""
import json
import os
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import fit, FEATS, FEATS_FOR, REGIONS
from sleeping_fire.sources.weather_history import add_extra, coarse
from sleeping_fire.config import keep_own_country, SEASONS
from sleeping_fire import paths
from loro_check import TARGETS
from loro_all import scores
from auc_by_delay import first_delay, GROUPS

OUT = paths.RESULTS / "late_fire_features.json"
NEW = ["dry_after", "rain_after_mm"]
REPS = 300


def after_feats(cells, data):
    """dry_after and rain_after_mm per cell from daily rain at the coarse 0.5 degree point."""
    ex = pd.read_csv(os.path.join(data, "weather_extra.csv"))
    ex["time"] = pd.to_datetime(ex.time, utc=True)
    rain = ex.set_index(["glat", "glon", "time"]).precipitation_sum
    day = pd.DatetimeIndex(pd.to_datetime(cells.day, utc=True)).floor("D")
    la, lo = coarse(cells.lat), coarse(cells.lon)
    r = np.column_stack([rain.reindex(list(zip(la, lo, day + pd.Timedelta(days=k)))).values for k in (1, 2, 3)])
    wet = np.nan_to_num(r, nan=0.0) >= 1.0
    dry_run = np.where(wet.any(axis=1), wet.argmax(axis=1), 3)      # dry days in a row before first rain
    out = cells.copy()
    out["dry_after"] = np.where(np.isnan(r).all(axis=1), np.nan, dry_run)
    out["rain_after_mm"] = np.where(np.isnan(r).all(axis=1), np.nan, np.nansum(r, axis=1))
    return out


def load_pool():
    """Database + season regions (trusted labels) with the usual and the new features."""
    src = {d: paths.data_dir(d) for d in REGIONS}
    src.update({"results_" + k: paths.data_dir(k) for k in SEASONS})
    pool = {}
    for d, data in src.items():
        p = paths.results_dir(d) / "cells.csv"
        if os.path.exists(p) and os.path.exists(os.path.join(data, "weather_extra.csv")):
            c = add_extra(keep_own_country(d, pd.read_csv(p)), data)
            pool[d] = after_feats(c, data).dropna(subset=FEATS + NEW)
    return pool


def region_scores(test, pool):
    """LORO percentile scores of the usual model and the model with NEW features, per target."""
    df = pd.concat([pool[d] for d in pool if d != test], ignore_index=True)
    t = pool[test].copy()
    t["day"] = pd.to_datetime(t.day, utc=True)
    for target in TARGETS:
        for tag, feats in (("base", FEATS_FOR[target]), ("new", FEATS_FOR[target] + NEW)):
            m = fit(df, target, feats=feats)
            t[f"p_{target}_{tag}"] = pd.Series(scores(m, t)).rank(pct=True).values
    t = t.merge(first_delay(test), on=["cx", "cy", "day"], how="left")
    t["region"] = test[8:]
    return t


def paired_boot(y, a, b, reps=REPS, seed=0):
    """95% interval of AUC(b) - AUC(a) over the same resampled cells."""
    rng = np.random.default_rng(seed)
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    diffs = []
    for _ in range(reps):
        i = np.r_[rng.choice(pos, len(pos)), rng.choice(neg, len(neg))]
        diffs.append(roc_auc_score(y[i], b[i]) - roc_auc_score(y[i], a[i]))
    return [round(float(np.percentile(diffs, 2.5)), 3), round(float(np.percentile(diffs, 97.5)), 3)]


def group_row(cells, lo, hi):
    """Base vs new AUC for fire cells whose earliest delay is in [lo, hi) against all no-fire cells."""
    pos = cells[(cells.fire == 1) & (cells.delay_h >= lo) & (cells.delay_h < hi)]
    both = pd.concat([pos, cells[cells.fire == 0]])
    y = np.r_[np.ones(len(pos)), np.zeros(len(both) - len(pos))]
    row = {"fires": len(pos)}
    for target in TARGETS:
        a, b = both[f"p_{target}_base"].values, both[f"p_{target}_new"].values
        row[target] = {"auc_base": round(float(roc_auc_score(y, a)), 3),
                       "auc_new": round(float(roc_auc_score(y, b)), 3),
                       "diff_ci95": paired_boot(y, a, b)}
    return row


def feature_means(cells):
    """Average new features for no-fire, day-1 and day-4+ fire cells (does dryness differ at all?)."""
    groups = {"no_fire": cells.fire == 0,
              "day_1": (cells.fire == 1) & (cells.delay_h < 24),
              "day_4_plus": (cells.fire == 1) & (cells.delay_h >= 72)}
    return {g: {f: round(float(cells.loc[m, f].mean()), 3) for f in NEW} for g, m in groups.items()}


def main():
    pool = load_pool()
    cells = pd.concat([region_scores(r, pool) for r in pool], ignore_index=True)
    out = {"what": "LORO AUC by delay, usual features vs + dry_after, rain_after_mm (days +1..+3)",
           "regions": sorted(c[8:] for c in pool), "new_features": NEW,
           "feature_means": feature_means(cells), "groups": {}}
    for name, lo, hi in GROUPS:
        out["groups"][name] = group_row(cells, lo, hi)
        print(name, out["groups"][name], flush=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("записано", OUT)


if __name__ == "__main__":
    main()
