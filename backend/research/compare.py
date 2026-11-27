"""EXPERIMENT - DO NEW FEATURES HELP? (English summary for the GENIUS final)
What: compares AUC of the same simple model (scaler + logistic regression) with base
  features / + dry days before the storm / + wind after it / + both. Same honest split
  as train.py: train on one region, measure on the other.
Input: results_west/cells.csv, results_canada/cells.csv, data_*/weather_extra (get_weather_extra.py)
Output: AUC table printed to the console
Run: python backend/research/compare.py

Дослід: чи допомагають нові ознаки — дні без дощу до грози і вітер після неї.

Чесно: той самий поділ, що в train.py (вчимо на одному регіоні, міряємо на іншому),
і та сама проста модель. Порівнюємо AUC: база / + сухі дні / + вітер / + обидві.
Запуск: python backend/research/compare.py (після get_weather_extra.py для обох регіонів)
"""
import os
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler
import sys
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

from sleeping_fire.cells import FEATS
from sleeping_fire.sources.weather_history import add_extra, EXTRA

PARTS = {"west": ("results_west", "data_west"), "canada": ("results_canada", "data_canada")}


def fit_auc(tr, te, feats, target):
    sc = StandardScaler().fit(tr[feats])
    lr = LogisticRegression(max_iter=2000).fit(sc.transform(tr[feats]), tr[target])
    return roc_auc_score(te[target], lr.decision_function(sc.transform(te[feats])))


def main():
    df = {k: add_extra(pd.read_csv(paths.results_dir(r) / "cells.csv"), d).dropna(subset=FEATS + EXTRA)
          for k, (r, d) in PARTS.items()}
    print("клітинок:", {k: len(v) for k, v in df.items()})
    sets = {"base": FEATS, "+dry": FEATS + ["dry_days"], "+wind": FEATS + ["wind_after"], "+both": FEATS + EXTRA}
    for name, f in sets.items():
        row = []
        for a, b in (("west", "canada"), ("canada", "west")):
            for t in ("fire", "holdover"):
                row.append(f"{a}->{b} {t} {fit_auc(df[a], df[b], f, t):.3f}")
        print(f"{name:6s}", " | ".join(row))


if __name__ == "__main__":
    main()
