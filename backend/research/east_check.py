"""WHY DO TWO FEATURES HURT THE SLEEPING MODEL IN THE EASTERN US? (English summary for the GENIUS final)
What it does: drop_check.py (13.11) showed the holdover (sleeping fire) model on the eastern US
  ranks better WITHOUT wind_after and log_energy (AUC 0.857 vs 0.699), while in other regions
  those features help. Here we compare:
  1) the weight (sign) of each feature in the model trained WITHOUT the eastern US,
  2) the direction of the same feature inside the eastern US data itself
     (single-feature AUC: > 0.5 means "more of it -> more sleeping fires").
  If the signs disagree, the east simply behaves differently for that feature.
Input:  results*/cells.csv (same data and clamping as train.py). Only reads, writes nothing.
Output: printed table (weight and single-feature AUC of every feature).
Run: python backend/research/east_check.py
"""
import os
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import FEATS, REGIONS, FEATS_FOR, fit
from sleeping_fire.config import keep_own_country
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire import paths

EAST = "results_east_us"
WATCH = ["wind_after", "log_energy"]
T = "holdover"


def main():
    parts = {d: add_extra(keep_own_country(d, pd.read_csv(paths.results_dir(d) / "cells.csv")), paths.data_dir(d)).dropna(subset=FEATS)
             for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")}
    train = pd.concat([parts[d] for d in parts if d != EAST], ignore_index=True)
    east = parts[EAST]
    feats = FEATS_FOR[T]
    m = fit(train, T, feats)
    n_east, n_train = int(east[T].sum()), int(train[T].sum())
    print(f"sleeping fires: east {n_east} of {len(east)} cells, other regions {n_train} of {len(train)}")
    print(f"{'feature':14} {'weight(others)':>14} {'AUC east':>9} {'AUC others':>11} {'mean east fire/no':>20}")
    for f in feats:
        w = m["coef"][feats.index(f)]
        a_e = roc_auc_score(east[T], east[f]) if 0 < n_east < len(east) else float("nan")
        a_o = roc_auc_score(train[T], train[f])
        mark = "  <- disagree" if (w > 0) != (a_e > 0.5) else ""
        star = " *" if f in WATCH else ""
        print(f"{f + star:14} {w:14.3f} {a_e:9.3f} {a_o:11.3f} "
              f"{east.loc[east[T] == 1, f].mean():10.2f}/{east.loc[east[T] == 0, f].mean():<9.2f}{mark}")
    if n_east < 30:
        print("too few sleeping fires in the east (< 30): not enough data to conclude")


if __name__ == "__main__":
    main()
