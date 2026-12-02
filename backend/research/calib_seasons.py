"""Are the percentages still honest after СВІТ-65 (seasons in the live model)?

What it does: the live model learns on the 4 base regions AND the extra seasons
(train.load_seasons), but calibrate.HeldOut still learns its Platt pairs on the 4
base regions only. Here every part of the live pool (base region or season) is
held out in turn: the "any fire" model learns on all other parts EXCEPT the same
place in the same year (west <-> west_aug are both 2024). Platt a, b is learned
like calibrate's group pair: on the held-out predictions of the other parts of the
same group (east / west), never on the tested part. Then the tested cells are cut
into 10 equal deciles by risk: promised fires (sum of %) vs burned (count).
For the top decile the ratio promised/burned gets a 95 % bootstrap interval.
Input:  results/regions/*/cells.csv (+ weather extras), same pool as train.py.
Output: results/calib_seasons.json and a printed table. model.json is not changed.
Usage:  python backend/research/calib_seasons.py [--fix]
  --fix (СВІТ-68): also try other Platt variants and print which one keeps the top
  decile within 1.5x in the most parts with a Brier not worse than "group".
  Raw z are cached in results/calib_seasons_z.npz (retrained when the parts change).
"""
import json
import sys

import numpy as np
import pandas as pd

from sleeping_fire import paths
from sleeping_fire.config import SEASONS, group_of
from sleeping_fire.model.calibrate import logit, platt, sig
from sleeping_fire.model.train import FEATS, fit, load_regions, load_seasons
from sklearn.linear_model import LogisticRegression

N_DEC = 10
N_BOOT = 2000
LIMIT = 1.5          # top decile: promised and burned may differ at most 1.5x
BASE_YEAR = 2024     # the base regions are July 2024


def place_year(d):
    """'results_west_aug' -> ('west', 2024): which place and year a part covers."""
    name = paths.region_name(d)
    if name in SEASONS:
        return SEASONS[name][0], SEASONS[name][1].year
    return name, BASE_YEAR


def held_out_z(parts):
    """Raw z of every part from a model that saw neither it nor its same-place-same-year twin."""
    zs = {}
    for held in parts:
        train = pd.concat([p for d, p in parts.items() if place_year(d) != place_year(held)], ignore_index=True)
        q = train[FEATS].quantile([0.01, 0.99])
        test = parts[held][FEATS].clip(q.loc[0.01], q.loc[0.99], axis=1)
        zs[held] = logit(fit(train, "fire"), test)
        print(f"  {paths.region_name(held):18s} trained on {len(train)} cells", flush=True)
    return zs


def group_risk(zs, ys, held):
    """Platt of the held part's group, learned on the OTHER parts of that group (other places/years)."""
    others = [d for d in zs if place_year(d) != place_year(held) and group_of(d) == group_of(held)]
    others = others or [d for d in zs if place_year(d) != place_year(held)]
    a, b = platt(np.concatenate([zs[d] for d in others]), np.concatenate([ys[d] for d in others]))
    return sig(a * zs[held] + b)


def level(z):
    """Label-free "how hot is this part": logit of its mean predicted chance (as platt_region)."""
    m = float(np.clip(sig(z).mean(), 1e-6, 1 - 1e-6))
    return np.full(len(z), np.log(m / (1 - m)))


def others_of(zs, held, same_group):
    o = [d for d in zs if place_year(d) != place_year(held)]
    g = [d for d in o if group_of(d) == group_of(held)]
    return g if (same_group and g) else o


def platt_level(zs, ys, held, same_group):
    """Platt with a third number c * level(part), learned on the other parts."""
    o = others_of(zs, held, same_group)
    X = np.column_stack([np.concatenate([zs[d] for d in o]), np.concatenate([level(zs[d]) for d in o])])
    lr = LogisticRegression(C=1e6, max_iter=1000).fit(X, np.concatenate([ys[d] for d in o]))
    return lr.predict_proba(np.column_stack([zs[held], level(zs[held])]))[:, 1]


def pool_risk(zs, ys, held):
    o = others_of(zs, held, False)
    a, b = platt(np.concatenate([zs[d] for d in o]), np.concatenate([ys[d] for d in o]))
    return sig(a * zs[held] + b)


def place_risk(zs, ys, held):
    """Own place's Platt from its OTHER years (east_us <- east_us_2022 ...); group if none."""
    o = [d for d in zs if place_year(d)[0] == place_year(held)[0] and place_year(d) != place_year(held)]
    if not o:
        return group_risk(zs, ys, held)
    a, b = platt(np.concatenate([zs[d] for d in o]), np.concatenate([ys[d] for d in o]))
    return sig(a * zs[held] + b)


def place_east_level(zs, ys, held):
    """West: own place's other years (place). East (few fires): group Platt + level of the part."""
    if group_of(held) == "east":
        return platt_level(zs, ys, held, True)
    return place_risk(zs, ys, held)


VARIANTS = {
    "group": group_risk,
    "pool": pool_risk,
    "group_level": lambda zs, ys, h: platt_level(zs, ys, h, True),
    "pool_level": lambda zs, ys, h: platt_level(zs, ys, h, False),
    "place": place_risk,
    "place_east_level": place_east_level,
}
# Parts too small to judge alone (east_us has 9 fires): checked together as one place.
MERGE = {"east_us": ("east_us", "east_us_2022")}


def cached_z(parts):
    """held_out_z, cached by the part names and sizes (10 models take a while)."""
    f = paths.RESULTS / "calib_seasons_z.npz"
    key = ",".join(f"{paths.region_name(d)}:{len(p)}" for d, p in parts.items())
    if f.exists():
        c = np.load(f, allow_pickle=False)
        if str(c["key"]) == key:
            return {d: c[paths.region_name(d)] for d in parts}
    zs = held_out_z(parts)
    np.savez(f, key=key, **{paths.region_name(d): z for d, z in zs.items()})
    return zs


def ci_overlaps(ci):
    """The 95 % interval of the top-decile ratio touches the 1/1.5 .. 1.5 band."""
    return bool(ci[0] <= LIMIT and ci[1] >= 1 / LIMIT)


def merged_checks(preds, ys_by_name):
    """CI check per place-check: MERGE groups are pooled into one check, the rest stay alone."""
    groups = {k: g for k, g in MERGE.items() if all(n in preds for n in g)}
    used = {n for g in groups.values() for n in g}
    groups.update({n: (n,) for n in preds if n not in used})
    out = {}
    for k, g in groups.items():
        r = report(np.concatenate([preds[n] for n in g]), np.concatenate([ys_by_name[n] for n in g]))
        out[k] = {"top_ratio": r["top_ratio"], "ci95": r["top_ratio_ci95"], "ok_ci": ci_overlaps(r["top_ratio_ci95"])}
    return out


def compare_fixes(parts, zs, ys):
    """Every variant on every part: top-decile ratio within 1.5x (point and CI95)? Brier vs "group"."""
    res, checks = {}, {}
    ys_by_name = {paths.region_name(d): ys[d] for d in parts}
    for v, fn in VARIANTS.items():
        rows, preds = {}, {}
        for d in parts:
            p = fn(zs, ys, d)
            r = report(p, ys[d])
            preds[paths.region_name(d)] = p
            rows[paths.region_name(d)] = {"top_ratio": r["top_ratio"], "ok": r["top_within_limit"],
                                          "ci95": r["top_ratio_ci95"], "ok_ci": ci_overlaps(r["top_ratio_ci95"]),
                                          "brier": float(np.mean((p - ys[d]) ** 2))}
        res[v] = rows
        checks[v] = merged_checks(preds, ys_by_name)
    base = res["group"]
    summary = {}
    for v, rows in res.items():
        summary[v] = {"within_limit": sum(r["ok"] for r in rows.values()),
                      "brier_not_worse": sum(r["brier"] <= base[k]["brier"] * 1.0001 for k, r in rows.items()),
                      "brier_total": round(sum(r["brier"] * len(ys_d) for (k, r), ys_d in
                                               zip(rows.items(), ys.values())) / sum(len(y) for y in ys.values()), 7)}
        summary[v]["ci_parts"] = sum(r["ok_ci"] for r in rows.values())
        summary[v]["ci_checks"] = f"{sum(c['ok_ci'] for c in checks[v].values())}/{len(checks[v])}"
        n = len(rows)
        print(f"{v:16s} point 1.5x: {summary[v]['within_limit']:2d}/{n}  CI95: {summary[v]['ci_parts']:2d}/{n}"
              f"  CI95 merged: {summary[v]['ci_checks']}  Brier not worse: {summary[v]['brier_not_worse']:2d}/{n}"
              f"  pooled Brier {summary[v]['brier_total']}")
        print("   " + "  ".join(f"{k} {c['top_ratio']:.2f}{'' if c['ok_ci'] else '!'}" for k, c in checks[v].items()))
    return {"summary": summary, "by_variant": res, "merged_checks": checks}


def ratio_boot(p, y, seed=0):
    rng = np.random.default_rng(seed)
    r = []
    for _ in range(N_BOOT):
        i = rng.integers(0, len(p), len(p))
        r.append(p[i].sum() / max(y[i].sum(), 0.5))
    return [round(float(np.percentile(r, 2.5)), 3), round(float(np.percentile(r, 97.5)), 3)]


def deciles(p, y):
    order = np.argsort(p, kind="stable")
    parts = np.array_split(order, N_DEC)
    rows = [{"decile": k + 1, "cells": len(i), "promised": round(float(p[i].sum()), 2), "burned": int(y[i].sum())}
            for k, i in enumerate(parts)]
    return rows, parts[-1]


def report(p, y):
    rows, top = deciles(p, y)
    promised, burned = float(p[top].sum()), float(y[top].sum())
    ratio = promised / max(burned, 0.5)
    return {"cells": len(y), "fires": int(y.sum()), "deciles": rows,
            "top_ratio": round(ratio, 3), "top_ratio_ci95": ratio_boot(p[top], y[top]),
            "top_within_limit": bool(1 / LIMIT <= ratio <= LIMIT)}


def print_table(out):
    for d, r in out.items():
        t = r["deciles"][-1]
        print(f"{d:18s} fires {r['fires']:5d}  top decile: promised {t['promised']:8.2f} burned {t['burned']:5d}"
              f"  ratio {r['top_ratio']:.2f} CI95 {r['top_ratio_ci95']}  {'OK' if r['top_within_limit'] else 'OFF'}")


def main():
    parts = {**load_regions(), **load_seasons()}
    zs = cached_z(parts)
    ys = {d: parts[d]["fire"].values.astype(float) for d in parts}
    if "--fix" in sys.argv:
        out = compare_fixes(parts, zs, ys)
        json.dump(out, open(paths.RESULTS / "calib_seasons_fix.json", "w"), indent=1)
        return
    out = {paths.region_name(d): report(group_risk(zs, ys, d), ys[d]) for d in parts}
    print_table(out)
    json.dump({"limit": LIMIT, "by_part": out}, open(paths.RESULTS / "calib_seasons.json", "w"), indent=1)


if __name__ == "__main__":
    main()
