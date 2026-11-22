"""STEP 5 - TRAIN THE MODEL (English summary for the GENIUS final)
What it does: learns, from one past lightning storm, which lightning cells later
  turned into a wildfire. Two models: "any fire" and "holdover (sleeping) fire".
Input:  results*/cells.csv for every region (made by analyze.py) + extra daily
  weather (dry days before the storm, wind after) from get_weather_extra.py.
Output: model.json - plain numbers (means, scales, coefficients) so the website
  and predict.py can use the model without any ML library.
Run: python train.py  (then runs calib.py itself; --no-calib skips that)
Honest check: train on one region, test on another (AUC: 0.5 = coin flip, 1 = perfect).

Крок 5. Навчити модель на історичній грозі й зберегти її в model.json.

Беремо клітинки з results/cells.csv (їх робить analyze.py), вчимо дві моделі:
«будь-яка пожежа» і «спляча пожежа». Зберігаємо як прості числа (середні,
розкиди, коефіцієнти), щоб сайт і прогноз читали модель без бібліотек.
Запуск: python train.py
"""
import json, os
from config import RESULTS
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
import sys
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

# Одна мірка сухості повітря (VPD) замість двох майже однакових.
from analyze import FEATS as BASE   # ті самі ознаки, що в аналізі
# + сухі дні до грози й вітер після (get_weather_extra.py, дослід compare.py 07.11: AUC між регіонами вище на всіх 4 мірках)
from get_weather_extra import add_extra, EXTRA
FEATS = BASE + EXTRA   # all features we collect (the clamp range lo/hi covers all of them)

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


def fit(df, target, feats=None, w=None):
    # w = optional weight per cell (СВ-АМ3: satellite FIRMS labels count 0.5, database labels 1).
    # 1) StandardScaler: put every feature on the same scale (mean 0, spread 1).
    # 2) LogisticRegression: one weight per feature; weighted sum -> probability.
    #    Positive weight = this feature raises the fire chance.
    feats = feats or FEATS_FOR[target]
    sc = StandardScaler().fit(df[feats])
    lr = LogisticRegression(max_iter=2000).fit(sc.transform(df[feats]), df[target], sample_weight=w)
    return {"features": list(feats), "mean": sc.mean_.tolist(), "scale": sc.scale_.tolist(),
            "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]),
            "base_rate": float(df[target].mean())}


from config import REGIONS as _R, DIRS, keep_own_country
REGIONS = {DIRS[k][1] if k != "west" else "results_west": v[4] for k, v in _R.items()}


def auc(m, df, target):
    """Перевірка на регіоні, якого модель не бачила: AUC (0,5 — навмання, 1 — ідеально)."""
    from sklearn.metrics import roc_auc_score
    import numpy as np
    # Apply the trained model to the unseen region by hand (same maths as prob() in predict.py).
    z = (df[m["features"]].values - np.array(m["mean"])) / np.array(m["scale"])
    return round(float(roc_auc_score(df[target], z @ np.array(m["coef"]) + m["intercept"])), 3)


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(os.path.join(d, "cells.csv"))), "data" + d[7:]).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(os.path.join(d, "cells.csv"))}
    check = {}
    if len(parts) > 1:   # чесна перевірка: вчимо на одному регіоні, міряємо на іншому
        for a in parts:
            for b in parts:
                if a != b:
                    check[f"{a[8:]}->{b[8:]}"] = {t: auc(fit(parts[a], t), parts[b], t) for t in ("fire", "holdover")}
        print("перевірка між регіонами (AUC):", check)
    df = pd.concat(parts.values(), ignore_index=True)
    # Final model learns on ALL regions together. lo/hi = 1% and 99% of each feature:
    # predict.py clamps new values to this range, so the model never guesses far outside what it saw.
    q = df[FEATS].quantile([0.01, 0.99])
    model = {"features": FEATS, "lo": q.loc[0.01].tolist(), "hi": q.loc[0.99].tolist(),
             "trained_on": " + ".join(REGIONS[d] for d in parts) + ", 15-26.07.2024", "cells": len(df), "check": check,
             "fire": fit(df, "fire"), "holdover": fit(df, "holdover")}
    old = json.load(open("model.json")) if os.path.exists("model.json") else {}
    json.dump(model, open("model.json", "w"), indent=1)
    for k in ("fire", "holdover"):
        print(k, "база", round(model[k]["base_rate"] * 100, 1), "%", dict(zip(model[k]["features"], [round(c, 2) for c in model[k]["coef"]])))
    if "--no-calib" not in sys.argv:
        recalibrate(model, old)


def recalibrate(model, old):
    """model.json was rewritten without fire/holdover.calib and holdover_share (calib.py adds them).
    Run calib.py now, so the map never shows raw (about 2x too high) percentages.
    If calib.py fails, put the OLD calibration back and say so loudly."""
    import subprocess
    print("train.py: запускаю calib.py (перекалібрування)...", flush=True)
    r = subprocess.run([sys.executable, "calib.py"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode == 0:
        print("train.py: calib.py OK - model.json перекалібровано")
        return
    print("train.py: WARNING calib.py впав (код", r.returncode, "):", (r.stderr or r.stdout)[-600:])
    kept = []
    for t in ("fire", "holdover"):
        if "calib" in old.get(t, {}):
            model[t]["calib"] = old[t]["calib"]
            kept.append(t)
    if "holdover_share" in old:
        model["holdover_share"] = old["holdover_share"]
    json.dump(model, open("model.json", "w"), indent=1)
    print("train.py: WARNING лишив СТАРУ калібровку", kept, "- виправ і запусти python calib.py")


if __name__ == "__main__":
    main()
