"""CLEANER "SLEEPING FIRE" LABELS INSTEAD OF NOISE? (СВІТ-77, for the GENIUS final)
What it does: СВІТ-72 showed that most late strike-fire matches are chance (64% at days 2-3,
  95% at day 4+). Here we TRAIN on cleaner labels and check if the model gets better:
  a fire counts for a cell only if
    n3 / n5 : at least 3 / 5 strikes were within MATCH_KM (5 km) of it  (fires_matched.n_near;
              the file keeps only the 5 km count, not a 1 km one),
    d3 / d5 : it was found within 3 / 5 days of the last nearby strike (instead of 12).
  Same rule for "fire" and "holdover". Leave-one-region-out (database + season regions, like
  loro_all.py): train on the other regions with the cleaned labels, TEST ALWAYS ON THE ORIGINAL
  labels of the left-out region, so every variant is scored on the same cells and the same truth.
  Regions are pooled into 4 groups (west, east US, Canada, east Canada); paired bootstrap of
  AUC(variant) - AUC(base) on the same resampled cells.
Input:  results/regions/<region>/cells.csv and fires_matched.csv.
Output: results/clean_labels.json. Does NOT touch the model.
Run: python backend/research/clean_labels.py   (--selftest: a tiny made-up check)

Чи краще вчити модель на «чистіших» сплячих (більше ударів поруч або коротше вікно)?
Міряємо завжди на справжніх мітках тих самих клітинок.
"""
import json
import sys
import numpy as np
import pandas as pd
from sleeping_fire.config import CELL_DEG, HOLDOVER_HOURS
from sleeping_fire.model.train import fit
from sleeping_fire import paths
from loro_check import load, TARGETS
from model_compare import fast_auc

OUT = paths.RESULTS / "clean_labels.json"
VARIANTS = {"base": (1, 12), "n3": (3, 12), "n5": (5, 12), "d3": (1, 3), "d5": (1, 5)}  # (min strikes, max days)
GROUPS = {"west": "west", "east_us": "east_us", "canada_east": "canada_east", "canada": "canada"}
N_BOOT = 300
RNG = np.random.default_rng(77)


def group_of(region):
    """west_2022 -> west, canada_east_2023 -> canada_east (longest matching prefix)."""
    name = paths.region_name(region)
    return max((g for g in GROUPS if name.startswith(g)), key=len)


def cell_labels(fires, min_strikes, max_days):
    """Cell-day labels from matched fires that pass the rule (same cell maths as cells.py)."""
    m = fires.dropna(subset=["strike"])
    m = m[(m.n_near >= min_strikes) & (m.delay_h <= max_days * 24)]
    lab = pd.DataFrame({"cx": np.floor(m.lon / CELL_DEG).astype(int), "cy": np.floor(m.lat / CELL_DEG).astype(int),
                        "day": pd.to_datetime(m.strike, utc=True).dt.floor("D"),
                        "holdover": (m.delay_h > HOLDOVER_HOURS).astype(int)})
    return lab.groupby(["cx", "cy", "day"]).agg(fire=("holdover", "size"), holdover=("holdover", "max")).reset_index()


def relabel(df, fires, min_strikes, max_days):
    """Copy of df with fire/holdover from the cleaned rule (cells without a passing fire -> 0)."""
    key = df[["cx", "cy"]].copy()
    key["day"] = pd.to_datetime(df["day"], utc=True)
    lab = key.merge(cell_labels(fires, min_strikes, max_days), on=["cx", "cy", "day"], how="left")
    out = df.copy()
    out["fire"] = (lab["fire"].fillna(0).values > 0).astype(int)
    out["holdover"] = lab["holdover"].fillna(0).values.astype(int)
    return out


def score(m, df):
    z = (df[m["features"]].values - np.array(m["mean"])) / np.array(m["scale"])
    return z @ np.array(m["coef"]) + m["intercept"]


def loro_scores(parts, fires):
    """{variant: {target: scores of every test cell}} plus original labels and groups, same cell order."""
    regions = list(parts)
    y = {t: np.concatenate([parts[r][t].values for r in regions]) for t in TARGETS}
    grp = np.concatenate([[group_of(r)] * len(parts[r]) for r in regions])
    s = {v: {t: [] for t in TARGETS} for v in VARIANTS}
    for v, (n, d) in VARIANTS.items():
        clean = {r: relabel(parts[r], fires[r], n, d) for r in regions}
        for test in regions:
            tr = pd.concat([clean[r] for r in regions if r != test], ignore_index=True)
            for t in TARGETS:
                s[v][t].append(score(fit(tr, t), parts[test]))
        s[v] = {t: np.concatenate(s[v][t]) for t in TARGETS}
        print(v, "готово", flush=True)
    return s, y, grp


def compare(s, y, grp):
    """Per group and target: AUC of each variant and the paired bootstrap of the change vs base."""
    out = {}
    for g in GROUPS:
        sel = grp == g
        for t in TARGETS:
            yy = y[t][sel]
            if yy.sum() == 0:
                continue
            boots = [RNG.integers(0, len(yy), len(yy)) for _ in range(N_BOOT)]
            b0 = np.array([fast_auc(yy[b], s["base"][t][sel][b]) for b in boots])
            row = {"cells": int(sel.sum()), "positives": int(yy.sum()), "base": round(fast_auc(yy, s["base"][t][sel]), 4)}
            for v in VARIANTS:
                if v == "base":
                    continue
                sv = s[v][t][sel]
                dd = np.array([fast_auc(yy[b], sv[b]) for b in boots]) - b0
                row[v] = {"auc": round(fast_auc(yy, sv), 4),
                          "diff_ci95": [round(float(x), 4) for x in np.nanpercentile(dd, [2.5, 97.5])]}
            out.setdefault(g, {})[t] = row
    return out


def verdict(table):
    """Variant counts as better if the change is above zero beyond noise in >= 3 of 4 groups (sleeping)."""
    res = {}
    for v in VARIANTS:
        if v == "base":
            continue
        rows = [table[g]["holdover"][v] for g in table if "holdover" in table[g]]
        res[v] = {"groups_better": sum(r["diff_ci95"][0] > 0 for r in rows),
                  "groups_worse": sum(r["diff_ci95"][1] < 0 for r in rows), "groups": len(rows)}
    keep = [v for v in res if res[v]["groups_better"] >= 3]
    return res, keep


def selftest():
    fires = pd.DataFrame({"lat": [40.05, 40.05, 41.05], "lon": [-110.05, -110.05, -111.05],
                          "strike": ["2022-08-01 05:00+00:00", "2022-08-01 07:00+00:00", "2022-08-02 05:00+00:00"],
                          "delay_h": [100.0, 10.0, 30.0], "n_near": [2, 6, 4]})
    df = pd.DataFrame({"cx": [-1101, -1111, -1101], "cy": [400, 410, 401], "day": ["2022-08-01 00:00:00+00:00",
                       "2022-08-02 00:00:00+00:00", "2022-08-01 00:00:00+00:00"]})
    a = relabel(df, fires, 1, 12)
    assert list(a.fire) == [1, 1, 0] and list(a.holdover) == [1, 1, 0], a
    b = relabel(df, fires, 5, 12)
    assert list(b.fire) == [1, 0, 0] and list(b.holdover) == [0, 0, 0], b
    c = relabel(df, fires, 1, 3)
    assert list(c.fire) == [1, 1, 0] and list(c.holdover) == [0, 1, 0], c
    assert group_of("results_canada_east_2023") == "canada_east" and group_of("west_aug") == "west"
    print("selftest OK")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    sys.argv.append("--no-firms")       # database + season regions only (fires_matched has strikes)
    parts, _ = load()
    fires = {r: pd.read_csv(paths.results_dir(r) / "fires_matched.csv") for r in parts}
    table = compare(*loro_scores(parts, fires))
    res, keep = verdict(table)
    json.dump({"variants": VARIANTS, "n_boot": N_BOOT, "groups": table, "verdict": res, "keep": keep},
              open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps(res, ensure_ascii=False), "keep:", keep, "\nзаписано", OUT)


if __name__ == "__main__":
    main()
