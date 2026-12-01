"""HEAT AND LIGHTNING FIRES (СВІТ-44, GENIUS theme "heat and forest fires")
What it does: two questions for the jury, answered only from files we already have.
  1) Season heat vs model quality: for every database region/season, the median day maximum
     temperature after the storm (tmax_after) next to its leave-one-region-out fire AUC
     (results/loro_all.json). Does the model work worse or better in hot seasons?
  2) Heat inside a season: cells split into four groups by tmax_after INSIDE their own region
     (so a hot region is not compared with a cool one). Fire share in the hottest quarter vs
     the coolest quarter, with a 95% bootstrap interval of the ratio.
  Plus: how much the model leans on heat features (tmax_after, vpd_after) by
  results/feat_importance.csv (AUC drop when the feature is shuffled).
Input:  results/regions/<region>/cells.csv (via loro_check.load), results/loro_all.json,
        results/feat_importance.csv
Output: results/heat_effect.json. Does NOT touch the model.
Run: python backend/research/heat_effect.py

Спека й пожежі від блискавок: чи гірше працює модель у спекотні сезони, і чи частіше
загоряється там, де після грози найспекотніше.
"""
import json
import numpy as np
import pandas as pd
from sleeping_fire import paths
from loro_check import load

OUT = paths.RESULTS / "heat_effect.json"
HEAT_FEATS = ("tmax_after", "vpd_after")
N_BOOT = 1000


def season_rows(parts, loro):
    """One row per database region/season: median heat after the storm and its LORO fire AUC."""
    rows = []
    for d, df in parts.items():
        name = d[8:]
        r = loro["regions"].get(name)
        if r is None or r.get("label") == "firms" or r.get("fire") is None:
            continue
        rows.append(dict(region=name, tmax_median=round(float(df["tmax_after"].median()), 1),
                         vpd_median=round(float(df["vpd_after"].median()), 2),
                         fires=r["fires"], auc_fire=r["fire"], auc_fire_ci95=r["fire_ci95"]))
    return sorted(rows, key=lambda x: x["tmax_median"])


def spearman(a, b):
    """Rank correlation (no scipy needed)."""
    return float(pd.Series(a).rank().corr(pd.Series(b).rank()))


def heat_quarters(parts, loro):
    """Fire share by within-region quarter of tmax_after, pooled over database regions."""
    q = []
    for d, df in parts.items():
        r = loro["regions"].get(d[8:])
        if r is None or r.get("label") == "firms":
            continue
        g = pd.qcut(df["tmax_after"].rank(method="first"), 4, labels=False)
        q.append(pd.DataFrame({"q": g.values, "fire": df["fire"].values}))
    q = pd.concat(q, ignore_index=True)
    share = q.groupby("q")["fire"].mean()
    hot, cool = q[q.q == 3]["fire"].values, q[q.q == 0]["fire"].values
    rng = np.random.default_rng(0)
    ratios = [rng.choice(hot, len(hot)).mean() / max(rng.choice(cool, len(cool)).mean(), 1e-9)
              for _ in range(N_BOOT)]
    return dict(cells=int(len(q)), fire_share_by_quarter=[round(float(s), 4) for s in share],
                hot_vs_cool_ratio=round(float(hot.mean() / cool.mean()), 2),
                hot_vs_cool_ci95=[round(float(x), 2) for x in np.percentile(ratios, [2.5, 97.5])])


def _quarter_frame(parts, loro):
    """Pooled cells of database regions with within-region heat quarter, elevation and humidity bands."""
    q = []
    for d, df in parts.items():
        r = loro["regions"].get(d[8:])
        if r is None or r.get("label") == "firms":
            continue
        band = lambda col, n: pd.qcut(df[col].rank(method="first"), n, labels=False).values
        q.append(pd.DataFrame({"q": band("tmax_after", 4), "elev_band": band("elev_m", 3),
                               "rh_band": band("rhmin_after", 3), "elev_m": df["elev_m"].values,
                               "rhmin_after": df["rhmin_after"].values, "fire": df["fire"].values}))
    return pd.concat(q, ignore_index=True)


def _ratio(q, rng):
    """Hottest / coolest quarter fire share with a 95% bootstrap interval."""
    hot, cool = q[q.q == 3]["fire"].values, q[q.q == 0]["fire"].values
    ratios = [rng.choice(hot, len(hot)).mean() / max(rng.choice(cool, len(cool)).mean(), 1e-9)
              for _ in range(N_BOOT)]
    return dict(cells=int(len(q)), ratio=round(float(hot.mean() / max(cool.mean(), 1e-9)), 2),
                ci95=[round(float(x), 2) for x in np.percentile(ratios, [2.5, 97.5])])


def confounders(parts, loro):
    """СВІТ-46: are hot cells lower and more humid? Heat-quarter ratio inside elevation and humidity bands."""
    q = _quarter_frame(parts, loro)
    rng = np.random.default_rng(1)
    by_q = q.groupby("q")[["elev_m", "rhmin_after"]].median().round(1)
    names = ("low", "mid", "high")
    return dict(median_by_heat_quarter=dict(elev_m=by_q["elev_m"].tolist(),
                                            rhmin_after=by_q["rhmin_after"].tolist()),
                inside_elevation_band={names[b]: _ratio(q[q.elev_band == b], rng) for b in range(3)},
                inside_humidity_band={names[b]: _ratio(q[q.rh_band == b], rng) for b in range(3)})


def heat_importance():
    """AUC drop for the fire target when each heat feature is shuffled, and its rank among all."""
    fi = pd.read_csv(paths.RESULTS / "feat_importance.csv")
    fi = fi[fi.target == "fire"].sort_values("auc_drop_mean", ascending=False).reset_index(drop=True)
    return {f: dict(auc_drop=float(fi.loc[fi.feature == f, "auc_drop_mean"].iloc[0]),
                    rank=int(fi.index[fi.feature == f][0]) + 1, of=len(fi)) for f in HEAT_FEATS}


def main():
    parts, weight = load()
    parts = {d: df for d, df in parts.items() if weight[d] >= 1}
    loro = json.load(open(paths.RESULTS / "loro_all.json", encoding="utf-8"))
    seasons = season_rows(parts, loro)
    out = dict(seasons=seasons,
               spearman_tmax_vs_auc=round(spearman([s["tmax_median"] for s in seasons],
                                                   [s["auc_fire"] for s in seasons]), 2),
               quarters=heat_quarters(parts, loro), confounders=confounders(parts, loro),
               importance=heat_importance(), n_boot=N_BOOT)
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
