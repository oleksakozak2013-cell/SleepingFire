"""STEP 5 - TRAIN THE MODEL (English summary for the GENIUS final)
What it does: learns, from past lightning storms, which lightning cells later
  turned into a wildfire. Two models: "any fire" and "holdover (sleeping) fire".
Input:  results/regions/<region>/cells.csv for every region (made by the "cells" step),
        plus every extra season of config.SEASONS that has one (СВІТ-65)
  + extra daily weather (dry days before the storm, wind after) from weather_history.py.
Output: backend/trained/model.json - plain numbers (means, scales, coefficients) so the
  website and predict.py can use the model without any ML library.
Run: python -m sleeping_fire train   (then runs the "calibrate" step itself; --no-calib skips that)
Honest check: train on one region, test on another (AUC: 0.5 = coin flip, 1 = perfect).

Крок 5. Навчити модель на історичних грозах і зберегти її в model.json.
Вчимо дві моделі: «будь-яка пожежа» і «спляча пожежа». Зберігаємо як прості числа
(середні, розкиди, коефіцієнти), щоб сайт і прогноз читали модель без бібліотек.
Запуск: python -m sleeping_fire train
"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from sleeping_fire import paths
from sleeping_fire.model import mountain
from sleeping_fire.cells import FEATS as BASE
from sleeping_fire.config import REGIONS as _R, DIRS, SEASONS, TRAIN_FIRMS, FIRMS_WEIGHT, keep_own_country
from sleeping_fire.sources.weather_history import add_extra, EXTRA

if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

# All features we collect: the ones from the cells step + dry days before the storm and
# wind after it (compare.py 07.11: better AUC between regions on all 4 measures).
FEATS = BASE + EXTRA

# Each model keeps only the features that help it on UNSEEN regions (simple_check.py 12.11):
# any fire: without elevation the same (0.6994 vs 0.6993) -> drop it, simpler is better;
# sleeping fire: without elevation, max heat and air dryness AFTER the strike it is better
# (0.6586 vs 0.6420) - those three only added noise for this rarer target.
# drop_check.py 13.11: the flash COUNT adds nothing once lightning energy is known
# (AUC changes <= 0.003 in the west and Canada, Brier skill same or better) -> dropped from both.
# vpd_after (fire) and wind_after (holdover) stay: without them Canada / east Canada get worse.
DROP = {"fire": ["elev_m", "log_flashes"], "holdover": ["elev_m", "tmax_after", "vpd_after", "log_flashes"]}
FEATS_FOR = {t: [f for f in FEATS if f not in d] for t, d in DROP.items()}
FEATS_FIRE, FEATS_HOLD = FEATS_FOR["fire"], FEATS_FOR["holdover"]

# Training regions: key ("results_west" ...) -> name in English
REGIONS = {DIRS[k][1]: v[4] for k, v in _R.items()}
TARGETS = ("fire", "holdover")


def fit(df, target, feats=None, w=None):
    """Teach one logistic regression and return it as plain numbers.
    1) StandardScaler: put every feature on the same scale (mean 0, spread 1).
    2) LogisticRegression: one weight per feature; weighted sum -> probability.
       Positive weight = this feature raises the fire chance.
    w = optional weight per cell (satellite FIRMS labels count 0.5, database labels 1)."""
    feats = feats or FEATS_FOR[target]
    sc = StandardScaler().fit(df[feats])
    lr = LogisticRegression(max_iter=2000).fit(sc.transform(df[feats]), df[target], sample_weight=w)
    return {"features": list(feats), "mean": sc.mean_.tolist(), "scale": sc.scale_.tolist(),
            "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]),
            "base_rate": float(df[target].mean())}


def auc(m, df, target):
    """Check on a region the model has not seen: AUC (0.5 = coin flip, 1 = perfect).
    The model is applied by hand, with the same maths as prob() in predict.py."""
    from sklearn.metrics import roc_auc_score
    z = (df[m["features"]].values - np.array(m["mean"])) / np.array(m["scale"])
    return round(float(roc_auc_score(df[target], z @ np.array(m["coef"]) + m["intercept"])), 3)


def load_regions():
    """cells.csv of every training region that already has one, with the extra weather added."""
    parts = {}
    for d in REGIONS:
        f = paths.results_dir(d) / "cells.csv"
        if os.path.exists(f):
            parts[d] = add_extra(keep_own_country(d, pd.read_csv(f)), paths.data_dir(d)).dropna(subset=FEATS)
    return parts


def load_seasons():
    """СВІТ-65: other years / months of the same places (config.SEASONS) that already have
    cells.csv. The live model learns on them too - the same pool loro_all.py checks honestly.
    They stay out of REGIONS, so the map and the cross-region table do not draw a place twice."""
    out = {}
    for k in SEASONS:
        d = "results_" + k
        f = paths.results_dir(d) / "cells.csv"
        if f.exists():
            out[d] = add_extra(keep_own_country(d, pd.read_csv(f)), paths.data_dir(d)).dropna(subset=FEATS)
    return out


def load_firms():
    """СВІТ-6: satellite-labelled regions that passed leave-one-region-out (config.TRAIN_FIRMS).
    Weaker labels, so train.final_model gives each of their cells the weight FIRMS_WEIGHT."""
    out = {}
    for k in TRAIN_FIRMS:
        f = paths.results_dir(k) / "cells.csv"
        if f.exists():
            out["results_" + k] = add_extra(pd.read_csv(f), paths.data_dir(k)).dropna(subset=FEATS)
    return out


def cross_region_check(parts):
    """Honest check: learn on region A, measure on region B, for every pair."""
    check = {}
    for a in parts:
        for b in parts:
            if a != b:
                name = f"{paths.region_name(a)}->{paths.region_name(b)}"
                check[name] = {t: auc(fit(parts[a], t), parts[b], t) for t in TARGETS}
    return check


def final_model(parts, check):
    """The model the map uses: learns on ALL regions together.
    lo/hi = 1% and 99% of each feature: predict.py clamps new values to this range,
    so the model never guesses far outside what it saw."""
    df = pd.concat(parts.values(), ignore_index=True)
    sat = {"results_" + k for k in TRAIN_FIRMS}
    w = np.concatenate([np.full(len(p), FIRMS_WEIGHT if d in sat else 1.0) for d, p in parts.items()])
    q = df[FEATS].quantile([0.01, 0.99])
    fire = fit(df, "fire", w=w)
    return {"features": FEATS, "lo": q.loc[0.01].tolist(), "hi": q.loc[0.99].tolist(),
            "trained_on": trained_on(parts), "cells": len(df), "check": check,
            "fire": fire, "holdover": fit(df, "holdover", w=w),
            # СВІТ-85: western mountains get their own sleeping-fire order (model/mountain.py)
            "mountain": mountain.build(parts, fire, fit, FEATS_HOLD)}


def trained_on(parts):
    """Readable list: base regions (July 2024) plus the extra seasons, if any."""
    text = " + ".join(REGIONS[d] for d in parts if d in REGIONS) + ", 15-26.07.2024"
    sat = {"results_" + k for k in TRAIN_FIRMS}
    extra = [paths.region_name(d) for d in parts if d not in REGIONS and d not in sat]
    firms = [paths.region_name(d) for d in parts if d in sat]
    return (text + ("; seasons: " + ", ".join(extra) if extra else "")
            + ("; satellite labels (weight %s): " % FIRMS_WEIGHT + ", ".join(firms) if firms else ""))


def save(model):
    json.dump(model, open(paths.MODEL, "w"), indent=1)


def recalibrate(model, old):
    """model.json was rewritten without fire/holdover.calib and holdover_share (the "calibrate"
    step adds them). Run it now, so the map never shows raw (about 2x too high) percentages.
    If it fails, put the OLD calibration back and say so loudly."""
    print("train: запускаю calibrate (перекалібрування)...", flush=True)
    r = subprocess.run([sys.executable, "-m", "sleeping_fire", "calibrate"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode == 0:
        print("train: calibrate OK - model.json перекалібровано")
        return
    print("train: WARNING calibrate впав (код", r.returncode, "):", (r.stderr or r.stdout)[-600:])
    kept = [t for t in TARGETS if "calib" in old.get(t, {})]
    for t in kept:
        model[t]["calib"] = old[t]["calib"]
        if "calib_group" in old[t]:
            model[t]["calib_group"] = old[t]["calib_group"]
    if "holdover_share" in old:
        model["holdover_share"] = old["holdover_share"]
    save(model)
    print("train: WARNING лишив СТАРУ калібровку", kept, "- виправ і запусти python -m sleeping_fire calibrate")


def main():
    parts = load_regions()
    check = cross_region_check(parts) if len(parts) > 1 else {}
    print("перевірка між регіонами (AUC):", check)
    model = final_model({**parts, **load_seasons(), **load_firms()}, check)
    old = json.load(open(paths.MODEL)) if paths.MODEL.exists() else {}
    save(model)
    for t in TARGETS:
        weights = dict(zip(model[t]["features"], [round(c, 2) for c in model[t]["coef"]]))
        print(t, "база", round(model[t]["base_rate"] * 100, 1), "%", weights)
    if "--no-calib" not in sys.argv:
        recalibrate(model, old)


if __name__ == "__main__":
    main()
