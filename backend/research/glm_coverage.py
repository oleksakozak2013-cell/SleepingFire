"""How far north/south does the GLM lightning sensor actually see, per region?

GLM (on GOES-16/18) only covers roughly 54-56 degrees of latitude. Fires beyond that edge
can never be matched to a flash, so the model has no lightning there at all.
Input:  data_<region>/flashes.csv and fires.csv
Output: results/glm_coverage.json: per region the flash latitude range and how many
fires lie outside it.
Run: python backend/research/glm_coverage.py
"""
import json
import os

import pandas as pd

from sleeping_fire.config import REGIONS, FIRMS_REGIONS, GLM_BLIND
from sleeping_fire import paths

EDGE_MARGIN = 0.5  # degrees: a fire this close to the last seen flash still counts as "covered"


def lat_col(df):
    for c in df.columns:
        if c.lower() in ("lat", "latitude", "y"):
            return c
    return None


def region_report(name, box):
    d = "data_" + name
    fl = os.path.join(d, "flashes.csv")
    if not os.path.exists(fl):
        return None
    lat = pd.read_csv(fl, usecols=["lat"])["lat"]
    rep = {"box_s": box[1], "box_n": box[3], "flashes": int(len(lat))}
    if len(lat) == 0:
        return rep
    lo, hi = float(lat.quantile(0.0005)), float(lat.quantile(0.9995))
    rep.update(flash_lat_min=round(lo, 2), flash_lat_max=round(hi, 2))
    # share of the region box (by latitude) that GLM never saw
    span = box[3] - box[1]
    blind = max(0.0, box[3] - hi) + max(0.0, lo - box[1])
    rep["box_blind_share"] = round(blind / span, 3)
    ff = os.path.join(d, "fires.csv")
    if os.path.exists(ff):
        f = pd.read_csv(ff)
        c = lat_col(f)
        if c:
            out = ((f[c] > hi + EDGE_MARGIN) | (f[c] < lo - EDGE_MARGIN)).sum()
            rep.update(fires=int(len(f)), fires_outside_glm=int(out),
                       fires_outside_share=round(out / max(1, len(f)), 3))
    return rep


def main():
    boxes = {k: v[0] for k, v in REGIONS.items()}
    boxes.update({k: v[0] for k, v in FIRMS_REGIONS.items()})
    boxes.update({k: v[0] for k, v in GLM_BLIND.items()})
    res = {}
    for name, box in boxes.items():
        r = region_report(name, box)
        if r is not None:
            res[name] = r
            print(name, r)
    os.makedirs("results", exist_ok=True)
    with open(paths.RESULTS / "glm_coverage.json", "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    print("written results/glm_coverage.json")


if __name__ == "__main__":
    main()
