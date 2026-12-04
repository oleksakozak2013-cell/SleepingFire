"""WHY IS EASTERN CANADA THE WEAKEST GROUP? (СВІТ-79, for the GENIUS final)
What it does: СВІТ-77 showed eastern Canada has the lowest leave-one-region-out AUC
  (fire 0.678, sleeping 0.667; other groups 0.70-0.79). Three questions:
  1) each eastern-Canada part alone (canada_east, canada_east_2023): AUC with a bootstrap CI;
  2) does training with eastern-Canada rows at weight x2 help there (paired bootstrap of the change
     per group, like clean_labels.py) without losing > 0.01 elsewhere?
  3) are the features used differently there: coefficients of a model trained ONLY on eastern
     Canada vs one trained on all other regions (sign flips are listed).
  Same leave-one-region-out as clean_labels.py (database + season regions, no FIRMS).
Input:  results/regions/<region>/cells.csv.
Output: results/canada_east_gap.json. Does NOT touch the model.
Run: python backend/research/canada_east_gap.py   (--selftest: a tiny made-up check)

Чому схід Канади найслабший: окремі частини, вага ×2 у навчанні, знаки ознак там і деінде.
"""
import json
import sys
import numpy as np
import pandas as pd
from sleeping_fire.model.train import fit
from sleeping_fire import paths
from loro_check import load, TARGETS
from model_compare import fast_auc
from clean_labels import group_of, score, GROUPS

OUT = paths.RESULTS / "canada_east_gap.json"
EAST = "canada_east"
WEIGHTS = {"base": 1.0, "x2": 2.0}
N_BOOT = 300
RNG = np.random.default_rng(79)


def loro_scores(parts):
    """{variant: {target: scores}}, labels, groups and region names, same cell order."""
    regions = list(parts)
    y = {t: np.concatenate([parts[r][t].values for r in regions]) for t in TARGETS}
    grp = np.concatenate([[group_of(r)] * len(parts[r]) for r in regions])
    reg = np.concatenate([[paths.region_name(r)] * len(parts[r]) for r in regions])
    s = {v: {t: [] for t in TARGETS} for v in WEIGHTS}
    for v, wt in WEIGHTS.items():
        for test in regions:
            names = [r for r in regions if r != test]
            tr = pd.concat([parts[r] for r in names], ignore_index=True)
            w = np.concatenate([np.full(len(parts[r]), wt if group_of(r) == EAST else 1.0) for r in names])
            for t in TARGETS:
                s[v][t].append(score(fit(tr, t, w=w), parts[test]))
        s[v] = {t: np.concatenate(s[v][t]) for t in TARGETS}
        print(v, "готово", flush=True)
    return s, y, grp, reg


def boot_ci(yy, ss):
    vals = [fast_auc(yy[b], ss[b]) for b in (RNG.integers(0, len(yy), len(yy)) for _ in range(N_BOOT))]
    return [round(float(x), 4) for x in np.nanpercentile(vals, [2.5, 97.5])]


def per_part(s, y, reg):
    """Q1: AUC of each eastern-Canada part alone (base model) with a bootstrap CI."""
    out = {}
    for r in sorted(set(reg)):
        if not r.startswith(EAST):
            continue
        sel = reg == r
        out[r] = {t: {"cells": int(sel.sum()), "positives": int(y[t][sel].sum()),
                      "auc": round(fast_auc(y[t][sel], s["base"][t][sel]), 4), "ci95": boot_ci(y[t][sel], s["base"][t][sel])}
                  for t in TARGETS if y[t][sel].sum() > 0}
    return out


def weight_effect(s, y, grp):
    """Q2: per group, AUC base vs x2 and the paired bootstrap of the change."""
    out = {}
    for g in GROUPS:
        sel = grp == g
        for t in TARGETS:
            yy, a, b = y[t][sel], s["base"][t][sel], s["x2"][t][sel]
            if yy.sum() == 0:
                continue
            boots = [RNG.integers(0, len(yy), len(yy)) for _ in range(N_BOOT)]
            dd = np.array([fast_auc(yy[i], b[i]) - fast_auc(yy[i], a[i]) for i in boots])
            out.setdefault(g, {})[t] = {"base": round(fast_auc(yy, a), 4), "x2": round(fast_auc(yy, b), 4),
                                        "diff_ci95": [round(float(x), 4) for x in np.nanpercentile(dd, [2.5, 97.5])]}
    return out


def coef_compare(parts):
    """Q3: standardized coefficients trained only on eastern Canada vs on everything else."""
    east = pd.concat([d for r, d in parts.items() if group_of(r) == EAST], ignore_index=True)
    rest = pd.concat([d for r, d in parts.items() if group_of(r) != EAST], ignore_index=True)
    out = {}
    for t in TARGETS:
        me, mr = fit(east, t), fit(rest, t)
        rows = {f: {"east": round(a, 3), "rest": round(b, 3)} for f, a, b in zip(me["features"], me["coef"], mr["coef"])}
        out[t] = {"coef": rows, "sign_flips": [f for f, v in rows.items() if v["east"] * v["rest"] < 0 and max(abs(v["east"]), abs(v["rest"])) > 0.1]}
    return out


def verdict(w):
    """x2 counts only if eastern Canada (sleeping) is better beyond noise and no group loses > 0.01."""
    east_better = w[EAST]["holdover"]["diff_ci95"][0] > 0
    worst = min(r["x2"] - r["base"] for g in w for r in w[g].values())
    return {"east_sleeping_better_beyond_noise": bool(east_better), "worst_change_any_group": round(worst, 4),
            "keep_x2": bool(east_better and worst >= -0.01)}


def selftest():
    w = {EAST: {"holdover": {"base": 0.66, "x2": 0.70, "diff_ci95": [0.01, 0.06]}},
         "west": {"holdover": {"base": 0.75, "x2": 0.735, "diff_ci95": [-0.03, 0.0]}}}
    v = verdict(w)
    assert v["east_sleeping_better_beyond_noise"] and not v["keep_x2"] and v["worst_change_any_group"] == -0.015, v
    w["west"]["holdover"]["x2"] = 0.745
    assert verdict(w)["keep_x2"]
    print("selftest OK")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    sys.argv.append("--no-firms")
    parts, _ = load()
    s, y, grp, reg = loro_scores(parts)
    w = weight_effect(s, y, grp)
    res = {"parts": per_part(s, y, reg), "weight_x2": w, "coef": coef_compare(parts), "verdict": verdict(w), "n_boot": N_BOOT}
    json.dump(res, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps({k: res[k] for k in ("parts", "weight_x2", "verdict")}, ensure_ascii=False, indent=1))
    print("sign flips:", {t: res["coef"][t]["sign_flips"] for t in TARGETS}, "\nзаписано", OUT)


if __name__ == "__main__":
    main()
