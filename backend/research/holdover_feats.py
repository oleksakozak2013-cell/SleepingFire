"""holdover_feats.py - which features tell a SLEEPING fire from a FAST one?

Input:  results*/cells.csv (same data as train.py). Read only, nothing is trained.
Output: results/holdover_feats.csv - for every feature: mean for sleeping vs fast
        fires and the AUC of that one feature alone (0.5 = useless, 1 = perfect).

Only cells WHERE A FIRE STARTED are used: the question is "this strike lit a fire -
will it smoulder for days (holdover) or flare up at once?".
Run: python backend/research/holdover_feats.py
"""
import os
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire.model.train import FEATS, REGIONS
from sleeping_fire.sources.weather_history import add_extra
from sleeping_fire import paths


def main():
    parts = [add_extra(pd.read_csv(paths.results_dir(d) / "cells.csv"), paths.data_dir(d)).dropna(subset=FEATS)
             .assign(region=d) for d in REGIONS if os.path.exists(paths.results_dir(d) / "cells.csv")]
    df = pd.concat(parts)
    fires = df[df.fire == 1]
    y = fires.holdover
    print(f"cells with fire: {len(fires)}, sleeping: {int(y.sum())}, fast: {int((1 - y).sum())}")
    rows = []
    for f in FEATS:
        a = roc_auc_score(y, fires[f])
        # AUC per region (only where both kinds exist), so mixing regions does not fool us
        reg = [roc_auc_score(g.holdover, g[f]) for _, g in fires.groupby("region") if g.holdover.nunique() == 2]
        rows.append({"feature": f,
                     "mean_sleeping": round(fires.loc[y == 1, f].mean(), 3),
                     "mean_fast": round(fires.loc[y == 0, f].mean(), 3),
                     "auc": round(a, 3),
                     "strength": round(abs(a - 0.5) + 0.5, 3),          # direction ignored
                     "direction": "higher=sleeping" if a > 0.5 else "lower=sleeping",
                     "auc_region_mean": round(sum(reg) / len(reg), 3) if reg else None})
    out = pd.DataFrame(rows).sort_values("strength", ascending=False)
    out.to_csv(paths.RESULTS / "holdover_feats.csv", index=False)
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
