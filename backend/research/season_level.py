"""DOES ONE SEASON-WIDE NUMBER EXPLAIN WHY MOUNTAIN SEASONS DISAGREE? (СВІТ-87)
Why: mountain_calib.json shows the sleeping-fire chance is honest when all western seasons are
  pooled (x1.02), but per season it drifts from x0.55 (west_2021, too low) to x1.51 (west_aug,
  too high). The model looks at one storm cell at a time, so a whole-season level (a dry summer,
  a hot summer) may be invisible to it.
How: for every western season, the mountain-cell chances the map would show ("after" in
  mountain_calib.py, leave one season out) and the real sleeping share give
  gap = log(real / predicted). Season features = mean over the season's mountain cells of
  soil_before, vpd_after, tmax_after, rhmin_after, rain_storm_mm, log_flashes.
  1) Pearson r "season feature <-> gap" over the 7 seasons (with 7 points, only |r| > 0.75 means
     anything at p ~ 0.05).
  2) Honest test, leave one season out: on the other 6 seasons pick the feature with the largest
     |r|, fit gap = a + b * feature, and correct the held-out season: p * exp(a + b * f).
Rule: max |gap| over seasons shrinks AND pooled Brier not worse by > 0.0005
  -> worth a season-level feature in train.py; otherwise a WORLD.md line
  "the model does not see the level of a season".
Input:  results/regions/*/cells.csv, backend/trained/model.json (same as mountain_calib.py).
Output: results/season_level.json and a printed table. Does NOT touch the model.
Run:    python backend/research/season_level.py   (several minutes: 7 refits)

Чи пояснює одна ознака на рівні всього сезону, чому сезони в горах розходяться.
"""
import json

import numpy as np
import pandas as pd

from sleeping_fire import paths
from research.loro_check import load
from research.mountain_calib import season_check
from research.mountain_model import is_mountain, is_west

OUT = paths.RESULTS / "season_level.json"
SEASON_FEATS = ["soil_before", "vpd_after", "tmax_after", "rhmin_after", "rain_storm_mm", "log_flashes"]
MAX_BRIER_LOSS = 0.0005


def season_rows(parts, live):
    """One row per western season: real share, predicted share, season features; plus cell arrays."""
    rows, cells = [], {}
    for key in sorted(k for k in parts if is_west(k[8:])):
        y, _, p = season_check(parts, key, live)
        if len(y) == 0:
            continue
        mtn = parts[key][is_mountain(parts[key])]
        name = key[8:]
        row = {"season": name, "real": float(y.mean()), "pred": float(p.mean())}
        row.update({f: float(mtn[f].mean()) for f in SEASON_FEATS})
        row["gap"] = float(np.log(row["real"] / row["pred"]))
        rows.append(row)
        cells[name] = (y, p)
        print(name, {k: round(v, 4) if isinstance(v, float) else v for k, v in row.items()}, flush=True)
    return pd.DataFrame(rows), cells


def correlations(df):
    return {f: round(float(np.corrcoef(df[f], df["gap"])[0, 1]), 3) for f in SEASON_FEATS}


def leave_one_season_out(df, cells):
    """Pick the feature and the line on 6 seasons, correct the 7th."""
    out = {}
    for i, row in df.iterrows():
        train = df.drop(index=i)
        r = correlations(train)
        feat = max(r, key=lambda f: abs(r[f]))
        b, a = np.polyfit(train[feat], train["gap"], 1)
        y, p = cells[row["season"]]
        p_new = np.clip(p * np.exp(a + b * row[feat]), 0, 1)
        out[row["season"]] = {"feature": feat, "gap_before": round(row["gap"], 3),
                              "gap_after": round(float(np.log(y.mean() / p_new.mean())), 3),
                              "brier_before": float(np.mean((p - y) ** 2)),
                              "brier_after": float(np.mean((p_new - y) ** 2)), "n": int(len(y))}
    return out


def verdict(loso):
    n = sum(v["n"] for v in loso.values())
    bb = sum(v["brier_before"] * v["n"] for v in loso.values()) / n
    ba = sum(v["brier_after"] * v["n"] for v in loso.values()) / n
    gb = max(abs(v["gap_before"]) for v in loso.values())
    ga = max(abs(v["gap_after"]) for v in loso.values())
    ok = ga < gb and ba - bb <= MAX_BRIER_LOSS
    return {"max_abs_gap_before": gb, "max_abs_gap_after": ga, "brier_before": round(bb, 6),
            "brier_after": round(ba, 6), "season_feature_helps": bool(ok),
            "next": "new item: season-level feature in train.py" if ok
            else "WORLD.md: the model does not see the level of a season"}


def main():
    parts, weight = load()
    parts = {k: v.dropna(subset=["elev_m"]).reset_index(drop=True) for k, v in parts.items() if weight[k] >= 1}
    live = json.load(open(paths.MODEL, encoding="utf-8"))
    df, cells = season_rows(parts, live)
    loso = leave_one_season_out(df, cells)
    for v in loso.values():
        v["brier_before"], v["brier_after"] = round(v["brier_before"], 6), round(v["brier_after"], 6)
    out = {"seasons": df.round(5).to_dict("records"), "correlation_with_gap": correlations(df),
           "leave_one_season_out": loso, "verdict": verdict(loso)}
    print(json.dumps(out["correlation_with_gap"]), "\n", json.dumps(loso, indent=1), "\n", out["verdict"])
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
