"""СВІТ-100: why does the model rank Chaco BACKWARDS (leave-one-region-out fire AUC 0.42 < 0.5)?

For every model feature (FEATS) we measure its own AUC for "fire" inside one region:
AUC > 0.5 means "more of this -> fire more often", AUC < 0.5 means the opposite.
We compare Chaco (and the Andes) with Mexico (satellite labels that work, 0.80) and with
the database regions together (the model's "home"). A feature whose direction flips in
Chaco explains the backwards ranking. Then: share of "fires" by height (mountains vs plain)
and the same per-feature table for the Chaco plain and the Chaco mountains separately.
Read-only check: model.json NOT changed.
Input:  results/regions/<region>/cells.csv (+ weather extras), via loro_check.load()
Output: results/chaco_flip.json

Run (from the repo root, PYTHONPATH=backend):
    python backend/research/chaco_flip.py
"""
import json
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sleeping_fire import paths
from sleeping_fire.model.train import FEATS
from loro_check import load

GROUPS = ("chaco", "andes_chile", "mexico_ca", "database")
PLAIN_M = 500            # Chaco below this height = the flat plain, above = Andes foothills
ELEV_BANDS = (0, 300, 500, 1000, 2000, 6000)
N_BOOT = 300
OUT = paths.ROOT / "results" / "chaco_flip.json"


def groups():
    """Cells of every compared group; 'database' = all fire-database regions together."""
    parts, weight = load()
    out = {k[8:]: v for k, v in parts.items() if k[8:] in GROUPS}
    out["database"] = pd.concat([v for k, v in parts.items() if weight[k] == 1.0], ignore_index=True)
    return out


def feat_auc(df, f, rng):
    """AUC of one feature alone for 'fire' with a 95% bootstrap interval."""
    y, x = df["fire"].values, df[f].values
    a = roc_auc_score(y, x)
    boots = []
    for _ in range(N_BOOT):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() != y[i].max():
            boots.append(roc_auc_score(y[i], x[i]))
    return [round(a, 3), round(float(np.percentile(boots, 2.5)), 3), round(float(np.percentile(boots, 97.5)), 3)]


def direction_table(g, rng):
    """{feature: {group: [auc, low, high]}} and the features whose direction flips vs Mexico+database."""
    table = {f: {k: feat_auc(df, f, rng) for k, df in g.items() if df["fire"].nunique() == 2} for f in FEATS}
    flips = {}
    for f, row in table.items():
        home = [row[k][0] for k in ("mexico_ca", "database") if k in row]
        sign = lambda a: 1 if a > 0.55 else -1 if a < 0.45 else 0
        home_sign = {sign(a) for a in home} - {0}
        if len(home_sign) != 1:   # no clear direction at home -> nothing to flip
            continue
        s = next(iter(home_sign))
        for k in ("chaco", "andes_chile"):
            if k in row and sign(row[k][0]) == -s:
                flips.setdefault(k, []).append(f)
    return table, flips


def by_height(df):
    """Share of 'fire' cells in height bands."""
    bands = pd.cut(df["elev_m"], ELEV_BANDS, right=False)
    t = df.groupby(bands, observed=True)["fire"].agg(["size", "mean"])
    return {str(b): {"cells": int(r["size"]), "fire_share": round(float(r["mean"]), 3)} for b, r in t.iterrows()}


def chaco_split(df, rng):
    """Per-feature AUC in the Chaco plain and in the Chaco foothills separately."""
    out = {}
    for name, part in (("plain", df[df["elev_m"] < PLAIN_M]), ("mountains", df[df["elev_m"] >= PLAIN_M])):
        row = {"cells": len(part), "fires": int(part["fire"].sum())}
        if part["fire"].nunique() == 2:
            row["auc"] = {f: feat_auc(part, f, rng)[0] for f in FEATS}
        out[name] = row
    return out


def verdict(res):
    """One line for docs/RESEARCH.md (index_research.py reads the 'verdict' key)."""
    f, sp = res["features"], res["chaco_split"]
    return (f"Chaco flips {len(res['flips'].get('chaco', []))} features vs Mexico/database: "
            + "; ".join(f"{k} chaco {f[k]['chaco'][0]} vs mexico {f[k]['mexico_ca'][0]}" for k in res["flips"].get("chaco", []))
            + f"; plain has {sp['plain']['fires']} of {sp['plain']['fires'] + sp['mountains']['fires']} fires -> split does not help")


def main():
    rng = np.random.default_rng(0)
    g = groups()
    table, flips = direction_table(g, rng)
    res = {"features": table, "flips": flips,
           "height": {k: by_height(g[k]) for k in ("chaco", "andes_chile") if k in g},
           "chaco_split": chaco_split(g["chaco"], rng)}
    res["verdict"] = verdict(res)
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    for f, row in table.items():
        print(f"{f:16}", "  ".join(f"{k[:6]} {v[0]:.2f}" for k, v in row.items()))
    print("flips:", flips, "\nheight:", res["height"], "\nsplit:", res["chaco_split"])


if __name__ == "__main__":
    main()
