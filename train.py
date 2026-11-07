"""Крок 5. Навчити модель на історичній грозі й зберегти її в model.json.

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

# Одна мірка сухості повітря (VPD) замість двох майже однакових.
from analyze import FEATS as BASE   # ті самі ознаки, що в аналізі
# + сухі дні до грози й вітер після (get_weather_extra.py, дослід compare.py 07.11: AUC між регіонами вище на всіх 4 мірках)
from get_weather_extra import add_extra, EXTRA
FEATS = BASE + EXTRA


def fit(df, target):
    sc = StandardScaler().fit(df[FEATS])
    lr = LogisticRegression(max_iter=2000).fit(sc.transform(df[FEATS]), df[target])
    return {"mean": sc.mean_.tolist(), "scale": sc.scale_.tolist(),
            "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]),
            "base_rate": float(df[target].mean())}


from config import REGIONS as _R, DIRS
REGIONS = {DIRS[k][1] if k != "west" else "results_west": v[4] for k, v in _R.items()}


def auc(m, df, target):
    """Перевірка на регіоні, якого модель не бачила: AUC (0,5 — навмання, 1 — ідеально)."""
    from sklearn.metrics import roc_auc_score
    import numpy as np
    z = (df[FEATS].values - np.array(m["mean"])) / np.array(m["scale"])
    return round(float(roc_auc_score(df[target], z @ np.array(m["coef"]) + m["intercept"])), 3)


def main():
    parts = {d: add_extra(pd.read_csv(os.path.join(d, "cells.csv")), "data" + d[7:]).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(os.path.join(d, "cells.csv"))}
    check = {}
    if len(parts) > 1:   # чесна перевірка: вчимо на одному регіоні, міряємо на іншому
        for a in parts:
            for b in parts:
                if a != b:
                    check[f"{a[8:]}->{b[8:]}"] = {t: auc(fit(parts[a], t), parts[b], t) for t in ("fire", "holdover")}
        print("перевірка між регіонами (AUC):", check)
    df = pd.concat(parts.values(), ignore_index=True)
    q = df[FEATS].quantile([0.01, 0.99])
    model = {"features": FEATS, "lo": q.loc[0.01].tolist(), "hi": q.loc[0.99].tolist(),
             "trained_on": " + ".join(REGIONS[d] for d in parts) + ", 15-26.07.2024", "cells": len(df), "check": check,
             "fire": fit(df, "fire"), "holdover": fit(df, "holdover")}
    json.dump(model, open("model.json", "w"), indent=1)
    for k in ("fire", "holdover"):
        print(k, "база", round(model[k]["base_rate"] * 100, 1), "%", dict(zip(FEATS, [round(c, 2) for c in model[k]["coef"]])))


if __name__ == "__main__":
    main()
