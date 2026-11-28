"""coarse_lightning.py - DOES THE MODEL SURVIVE COARSE LIGHTNING? (СВІТ-15, reads only, model.json NOT touched)

Why: GLM does not see Alaska (results/glm_coverage.json). The only lightning there is the
  EPSCoR set (DOI 10.24431/rw1k45z): flash COUNTS on a ~20 km grid per DAY - no hour, no
  energy, no exact place. Before we download it we check, on regions we already have, what
  such coarse data would do to the model.
How: for every old region (west, canada, canada_east, east_us) the GLM flashes are made coarse
  like EPSCoR: one ~20 km square x one UTC day, only the count is kept (energy := count).
  Then the whole cells step is redone on them: fires are matched to a coarse square if the fire
  is <= MATCH_KM from the square's edge; the strike time is unknown inside the day, so we take
  the LATEST possible moment (end of day, never after discovery) - the same cautious rule as
  cells.py (real delay is not shorter). Weather is read at noon UTC of the strike day.
  Leave-one-region-out logistic model (same features as train.py) on full vs coarse cells,
  AUC with a 95% bootstrap interval (200 resamples; full and coarse are different cell sets,
  so the difference interval comes from independent resamples).
Rule (PILOT.md СВІТ-15): coarse is OK if the AUC drop for "fire" is <= 0.03 AND coarse AUC >= 0.6
  in >= 3 of 4 regions -> then Alaska 2015 from EPSCoR is worth adding.
Input:  data/<region>/flashes.csv, fires.csv, weather.csv, weather_extra.csv, terrain.csv,
        results/regions/<region>/cells.csv (the full cells)
Output: results/regions/<region>/coarse_cells.csv, results/coarse_lightning.json
Run:   python backend/research/coarse_lightning.py            (all; long -> background with a log)
       python backend/research/coarse_lightning.py --eval     (only the comparison, cells already built)
       python backend/research/coarse_lightning.py --selftest
"""
import json, os, sys
import numpy as np
import pandas as pd

from sleeping_fire import paths
from sleeping_fire import cells as cells_step
from sleeping_fire.config import REGIONS as REGION_BOXES, MATCH_KM, MAX_DELAY_DAYS, HOLDOVER_HOURS, keep_own_country
from sleeping_fire.model.train import fit, FEATS, FEATS_FOR
from sleeping_fire.sources.weather_history import add_extra
from research.model_compare import fast_auc

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REGIONS = ["west", "canada", "canada_east", "east_us"]
TARGETS = ("fire", "holdover")
SQUARE_KM = 20.0
KM_PER_DEG = 111.2
N_BOOT = 200
MAX_DROP = 0.03
MIN_AUC = 0.6
NEED_REGIONS = 3
rng = np.random.default_rng(15)


def steps(box):
    """Grid steps in degrees for ~20 km squares (lon step widened by the region's middle latitude)."""
    lat_mid = (box[1] + box[3]) / 2
    dlat = SQUARE_KM / KM_PER_DEG
    return dlat, dlat / np.cos(np.radians(lat_mid))


def coarsen(fl, box):
    """GLM flashes -> EPSCoR-like table: one row per (~20 km square, UTC day) with the count.
    lat/lon = square centre, time = noon of the day, energy_fj = count (EPSCoR has no energy)."""
    dlat, dlon = steps(box)
    gy = np.floor(fl.lat.values / dlat).astype(int)
    gx = np.floor(fl.lon.values / dlon).astype(int)
    day = fl.time.dt.floor("D")
    g = pd.DataFrame({"gx": gx, "gy": gy, "day": day}).groupby(["gx", "gy", "day"]).size().rename("n").reset_index()
    return pd.DataFrame({"time": g.day + pd.Timedelta(hours=12), "day": g.day,
                         "lat": (g.gy + 0.5) * dlat, "lon": (g.gx + 0.5) * dlon,
                         "energy_fj": g.n.astype(float), "n": g.n})


def match_coarse(sq, fi, box):
    """For every fire: the latest coarse square-day near it (fire <= MATCH_KM from the square edge).
    Strike time = end of that day, but never after discovery (cautious, like cells.match_fires).
    Fire lat/lon are moved to the square centre, so cells() labels the right square."""
    dlat, dlon = steps(box)
    half_y = dlat / 2 * KM_PER_DEG
    t = sq.day.values
    res = []
    for _, f in fi.iterrows():
        found = np.datetime64(f.found.tz_convert(None))
        win = (t <= found) & (t >= found - np.timedelta64(MAX_DELAY_DAYS, "D"))
        c = sq[win]
        half_x = dlon / 2 * KM_PER_DEG * np.cos(np.radians(f.lat))
        dx = np.maximum(np.abs(c.lon.values - f.lon) * KM_PER_DEG * np.cos(np.radians(f.lat)) - half_x, 0)
        dy = np.maximum(np.abs(c.lat.values - f.lat) * KM_PER_DEG - half_y, 0)
        near = c[np.hypot(dx, dy) <= MATCH_KM]
        if len(near):
            last = near.loc[near.day.idxmax()]
            strike = min(last.day + pd.Timedelta(days=1), f.found)
            res.append(dict(delay_h=(f.found - strike).total_seconds() / 3600, n_near=int(near.n.sum()),
                            strike=strike, s_lat=last.lat, s_lon=last.lon))
        else:
            res.append(dict(delay_h=np.nan, n_near=0, strike=pd.NaT, s_lat=f.lat, s_lon=f.lon))
    out = pd.concat([fi.reset_index(drop=True), pd.DataFrame(res)], axis=1)
    out["kind"] = np.where(out.delay_h.isna(), "без удару поруч",
                           np.where(out.delay_h > HOLDOVER_HOURS, "спляча", "швидка"))
    out["lat"], out["lon"] = out.s_lat, out.s_lon
    # cells() puts the label on the strike DAY of the square (strike may be clipped to discovery)
    out["strike"] = out.strike.where(out.strike.isna(), out.strike - pd.Timedelta(seconds=1))
    return out


def build_region(r):
    """Coarse cells.csv for one region -> results/regions/<r>/coarse_cells.csv."""
    box = REGION_BOXES[r][0]
    cells_step.BBOX, cells_step.DATA = box, str(paths.data_dir(r))   # cells() reads these globals
    fl, fi, we = cells_step.load()
    sq = coarsen(fl, box)
    del fl
    fires = match_coarse(sq, fi, box)
    df = cells_step.cells(sq.drop(columns=["day"]), fires, we)
    df.to_csv(paths.results_dir(r) / "coarse_cells.csv", index=False)
    print(r, "coarse cells", len(df), "fire", int(df.fire.sum()), "holdover", int(df.holdover.sum()),
          "| fires matched", int(fires.delay_h.notna().sum()), "of", len(fires), flush=True)


def load_set(name):
    parts = {}
    for r in REGIONS:
        p = paths.results_dir(r) / name
        if os.path.exists(p):
            parts[r] = add_extra(keep_own_country(r, pd.read_csv(p)), paths.data_dir(r)).dropna(subset=FEATS).reset_index(drop=True)
    return parts


def loro_scores(parts, target):
    """Leave-one-region-out: {region: (y, score)} for the logistic model of train.py."""
    out = {}
    for test, te in parts.items():
        tr = pd.concat([parts[d] for d in parts if d != test], ignore_index=True)
        if te[target].sum() == 0 or tr[target].sum() == 0:
            continue
        m = fit(tr, target)
        s = (te[m["features"]].values - np.array(m["mean"])) / np.array(m["scale"]) @ np.array(m["coef"])
        out[test] = (te[target].values, s)
    return out


def boot(y, s):
    idx = [rng.integers(0, len(y), len(y)) for _ in range(N_BOOT)]
    return np.array([fast_auc(y[b], s[b]) for b in idx])


def compare(full, coarse):
    rows = {}
    for t in TARGETS:
        a, b = loro_scores(full, t), loro_scores(coarse, t)
        for r in REGIONS:
            if r not in a or r not in b:
                continue
            ba, bb = boot(*a[r]), boot(*b[r])
            d = ba - bb
            rows.setdefault(r, {})[t] = {
                "auc_full": round(float(fast_auc(*a[r])), 3), "auc_coarse": round(float(fast_auc(*b[r])), 3),
                "coarse_lo": round(float(np.nanpercentile(bb, 2.5)), 3), "coarse_hi": round(float(np.nanpercentile(bb, 97.5)), 3),
                "drop": round(float(fast_auc(*a[r]) - fast_auc(*b[r])), 3),
                "drop_lo": round(float(np.nanpercentile(d, 2.5)), 3), "drop_hi": round(float(np.nanpercentile(d, 97.5)), 3),
                "cells_full": len(a[r][0]), "cells_coarse": len(b[r][0]),
                "pos_full": int(a[r][0].sum()), "pos_coarse": int(b[r][0].sum())}
            print(r, t, rows[r][t], flush=True)
    return rows


def verdict(rows):
    ok = [r for r, v in rows.items() if "fire" in v and v["fire"]["drop"] <= MAX_DROP and v["fire"]["auc_coarse"] >= MIN_AUC]
    return {"regions_ok": ok, "passed": len(ok) >= NEED_REGIONS,
            "rule": f"fire AUC drop <= {MAX_DROP} and coarse AUC >= {MIN_AUC} in >= {NEED_REGIONS} of {len(REGIONS)} regions"}


def evaluate():
    rows = compare(load_set("cells.csv"), load_set("coarse_cells.csv"))
    out = {"square_km": SQUARE_KM, "time_step": "1 UTC day", "energy": "count only", "n_boot": N_BOOT,
           "regions": rows, "verdict": verdict(rows)}
    json.dump(out, open(paths.RESULTS / "coarse_lightning.json", "w"), indent=1, ensure_ascii=False)
    print(json.dumps(out["verdict"], ensure_ascii=False), "| записано results/coarse_lightning.json")


def selftest():
    box = (-125.0, 31.0, -102.0, 49.5)
    t = pd.to_datetime(["2024-07-10 03:00", "2024-07-10 20:00", "2024-07-11 05:00"], utc=True)
    fl = pd.DataFrame({"time": t, "lat": [40.01, 40.02, 40.03], "lon": [-120.01, -120.02, -120.03]})
    sq = coarsen(fl, box)
    assert len(sq) == 2 and sorted(sq.n) == [1, 2], sq            # two days, same square
    assert (sq.energy_fj == sq.n).all()
    # fire 3 days later inside the square -> sleeping; delay from END of the last strike day
    fi = pd.DataFrame({"found": pd.to_datetime(["2024-07-14 12:00", "2024-07-11 06:00", "2024-07-20 00:00"], utc=True),
                       "lat": [40.0, 40.0, 41.5], "lon": [-120.0, -120.0, -120.0]})
    m = match_coarse(sq, fi, box)
    assert abs(m.delay_h[0] - (2 * 24 + 12)) < 1e-6, m.delay_h[0]  # 12.07 00:00 -> 14.07 12:00
    assert m.kind[0] == "спляча"
    assert m.delay_h[1] == 0 and m.kind[1] == "швидка"             # clipped to discovery
    assert m.kind[2] == "без удару поруч"                          # 160 km away
    assert m.strike[0].floor("D") == pd.Timestamp("2024-07-11", tz="UTC")
    print("selftest OK")


def main():
    if "--eval" not in sys.argv:
        for r in REGIONS:
            build_region(r)
    evaluate()


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
