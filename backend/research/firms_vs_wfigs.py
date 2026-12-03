"""How truthful are satellite (FIRMS) "fire from lightning" labels?

Checks them where the truth is known: western US, where WFIGS lists real lightning fires.
- recall: share of WFIGS fires that have a FIRMS label within MATCH_KM and +-DAYS days;
- precision: share of FIRMS labels that have a WFIGS fire within MATCH_KM and +-DAYS days.
Recall is also split by fire size, because tiny fires (0.1 acre) are invisible from orbit.

Input:  data/<region>/fires.csv (WFIGS truth) and data/<region>/fires_firms.csv (FIRMS labels,
        python -m sleeping_fire fires-satellite)
Output: results/firms_vs_wfigs.json (west) or results/firms_vs_wfigs_<region>.json
Run:  python backend/research/firms_vs_wfigs.py [region]   ->  results/firms_vs_wfigs.json
      python backend/research/firms_vs_wfigs.py --selftest
"""
import json
import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MATCH_KM = 5.0
DAYS = 3.0
SIZES = [(0, 1), (1, 10), (10, 100), (100, 1e12)]


def km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


def near(a, b, t_a, t_b):
    """for each row of a: is there a row of b within MATCH_KM and DAYS"""
    out = []
    for i in range(len(a)):
        la, lo, t = a.lat.iat[i], a.lon.iat[i], a[t_a].iat[i]
        c = b[(abs(b.lat - la) < 0.1) & (abs(b.lon - lo) < 0.15)]
        c = c[(abs((c[t_b] - t).dt.total_seconds()) <= DAYS * 86400)]
        out.append(any(km(la, lo, r.lat, r.lon) <= MATCH_KM for r in c.itertuples()))
    return out


def compare(wfigs, firms):
    firms = firms.drop_duplicates(["strike", "lat", "lon"]).reset_index(drop=True)
    lo, hi = firms.strike.min(), firms.strike.max() + pd.Timedelta(days=12)
    wfigs = wfigs[(wfigs.found >= lo) & (wfigs.found <= hi)].reset_index(drop=True)
    wfigs = wfigs.assign(hit=near(wfigs, firms, "found", "first_spot"))
    firms = firms.assign(hit=near(firms, wfigs, "first_spot", "found"))
    by_size = []
    for a, b in SIZES:
        g = wfigs[(wfigs.acres >= a) & (wfigs.acres < b)]
        by_size.append({"acres": [a, None if b >= 1e12 else b], "fires": int(len(g)),
                        "caught": int(g.hit.sum()), "recall": round(float(g.hit.mean()), 3) if len(g) else None})
    return {
        "match_km": MATCH_KM, "days": DAYS,
        "wfigs_fires": int(len(wfigs)), "firms_labels": int(len(firms)),
        "recall": round(float(wfigs.hit.mean()), 3) if len(wfigs) else None,
        "precision": round(float(firms.hit.mean()), 3) if len(firms) else None,
        "recall_by_size": by_size,
    }


def load(region):
    d = ROOT / "data" / region
    w = pd.read_csv(d / "fires.csv")
    w["found"] = pd.to_datetime(w["found"], utc=True)
    f = pd.read_csv(d / "fires_firms.csv")
    for c in ("strike", "first_spot"):
        f[c] = pd.to_datetime(f[c], utc=True)
    return w, f


def selftest():
    t = pd.Timestamp("2024-07-15", tz="UTC")
    w = pd.DataFrame({"lat": [40.0, 41.0, 42.0], "lon": [-110.0, -111.0, -112.0],
                      "found": [t + pd.Timedelta(days=1)] * 3, "acres": [500, 0.1, 20]})
    f = pd.DataFrame({"lat": [40.01, 45.0], "lon": [-110.01, -100.0], "strike": [t, t],
                      "first_spot": [t + pd.Timedelta(days=1)] * 2})
    r = compare(w, f)
    assert r["wfigs_fires"] == 3 and r["recall"] == round(1 / 3, 3), r
    assert r["precision"] == 0.5, r
    assert r["recall_by_size"][3]["caught"] == 1 and r["recall_by_size"][0]["caught"] == 0, r
    print("selftest OK")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    region = next((a for a in sys.argv[1:] if not a.startswith("-")), "west")
    r = compare(*load(region))
    r["region"] = region
    out = ROOT / "results" / ("firms_vs_wfigs.json" if region == "west" else f"firms_vs_wfigs_{region}.json")
    out.write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False))
    print("->", out)


if __name__ == "__main__":
    main()
