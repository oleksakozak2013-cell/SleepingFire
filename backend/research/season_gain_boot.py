"""DO THE TWO EXTRA WEST SEASONS HELP? (СВІТ-2, English summary for the GENIUS final)
What it does: for every old region, train on all OTHER regions twice:
  "before" = without west_2021 and west_2023, "after" = with them.
  Then bootstrap the test region's cells (resample with replacement) and measure
  the AUC of both models on the SAME resample -> how much the extra seasons change
  the AUC and whether the change is bigger than luck (95% interval).
Input:  results/regions/<region>/cells.csv for all regions (via loro_check.load).
Output: results/season_gain_boot.json. Does NOT touch model.json.
Run: python backend/research/season_gain_boot.py

Чи допомагають два нові сезони заходу? Вчимо «до» (без них) і «після» (з ними),
міряємо AUC сплячої на тих самих випадкових вибірках клітинок.
"""
import json, os, sys
import numpy as np
from sklearn.metrics import roc_auc_score
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from loro_check import load
from sleeping_fire.model.train import fit

NEW = ("results_west_2021", "results_west_2023")
OLD = ("results_west", "results_canada", "results_canada_east", "results_east_us")
TARGETS = ("fire", "holdover")
N_BOOT = 200


def train_without(parts, weight, skip):
    keep = [d for d in parts if d not in skip]
    df = pd.concat([parts[d] for d in keep], ignore_index=True)
    w = pd.concat([pd.Series(weight[d], index=parts[d].index) for d in keep], ignore_index=True).values
    return df, w


def score(m, df):
    z = (df[m["features"]].values - np.array(m["mean"])) / np.array(m["scale"])
    return z @ np.array(m["coef"]) + m["intercept"]


def boot_gain(y, s_before, s_after, rng):
    gains = []
    for _ in range(N_BOOT):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max():
            continue
        gains.append(roc_auc_score(y[i], s_after[i]) - roc_auc_score(y[i], s_before[i]))
    lo, hi = np.percentile(gains, [2.5, 97.5])
    return round(float(lo), 4), round(float(hi), 4)


def region_row(parts, weight, test, rng):
    row = {}
    for t in TARGETS:
        df_b, w_b = train_without(parts, weight, (test,) + NEW)
        df_a, w_a = train_without(parts, weight, (test,))
        y = parts[test][t].values
        s_b, s_a = score(fit(df_b, t, w=w_b), parts[test]), score(fit(df_a, t, w=w_a), parts[test])
        lo, hi = boot_gain(y, s_b, s_a, rng)
        row[t] = {"before": round(float(roc_auc_score(y, s_b)), 3),
                  "after": round(float(roc_auc_score(y, s_a)), 3), "gain_ci95": [lo, hi]}
    return row


def main():
    parts, weight = load()
    rng = np.random.default_rng(0)
    out = {d[8:]: region_row(parts, weight, d, rng) for d in OLD if d in parts}
    for k, v in out.items():
        print(k, v, flush=True)
    json.dump(out, open("results/season_gain_boot.json", "w"), indent=1)
    print("записано results/season_gain_boot.json")


if __name__ == "__main__":
    main()
