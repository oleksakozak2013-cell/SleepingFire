"""CAUGHT LIVE VS CHANCE (SV7): do fires land in our live zones more often than luck would put them there?

What it does: for every saved day it takes the struck 10 km cells that the model scored and asks
  which of them NASA saw burning 24-288 h after their last strike. A random pick of the same size
  would hold a share of those fires equal to the share of that day's struck cells inside zones,
  so "expected by chance" is the sum of that share over the burning cells (compared day by day).
  - one cell counts once: on the first saved day that matches it;
  - a cell that was already hot before the strike in our snapshots is dropped;
  - "sites" repeats the count with touching cells merged into one fire (they are not independent).
Limits: any cause of fire; the saved map keeps only the 3000 strongest hot cells of a day;
  "hot before" can look back no further than our first snapshot; recent days have had less time to burn.

Input:  daily commits of site/web/map.html (git history; it embeds that day's zones, cells and NASA fires)
Output: results/caught_chance.json (build_site.py shows it on the home and about pages)
Run:    python backend/research/caught_chance.py   (about 20 s) | python backend/research/caught_chance.py --selftest
"""
import json
import os
import subprocess
import sys
from datetime import datetime

import numpy as np
from matplotlib.path import Path
from sleeping_fire import paths

FIRST_DAY = "2026-11-07"  # first day with saved zones
MAX_ACTIVE = 3000         # build_site.py embeds at most this many NASA hot cells
OUT = os.path.join(paths.RESULTS, "caught_chance.json")


def snapshots():
    """Last committed live map of each day, plus every hot cell seen in any commit."""
    log = subprocess.check_output(["git", "log", "--reverse", "--format=%h", "--", "site/web/map.html"], text=True)
    days, hot, capped = {}, set(), set()
    for sha in log.split():
        page = subprocess.check_output(["git", "show", f"{sha}:./site/web/map.html"]).decode("utf-8")
        at = page.find("const DATA=")
        if at < 0:
            continue
        live = json.JSONDecoder().raw_decode(page, at + len("const DATA="))[0].get("live", {})
        zones, cells, active = live.get("zones"), live.get("cells"), live.get("active") or []
        for lat, lon, _, _, when in active:
            hot.add((int(np.floor(lon * 10)), int(np.floor(lat * 10)), when))
        if not zones:
            continue
        day = zones["properties"]["generated"][:10]
        if len(active) >= MAX_ACTIVE:
            capped.add(day)
        if day >= FIRST_DAY and cells:
            days[day] = day_cells(zones, cells)
    return days, hot, sorted(capped)


def day_cells(zones, cells):
    """{cell: (last strike, is its centre inside a zone)} for one day."""
    keys = [tuple(int(v) for v in k.split(",")) for k in cells]
    centres = (np.array(keys) + 0.5) / 10
    inside = np.zeros(len(keys), bool)
    for f in zones["features"]:
        g = f["geometry"]
        for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
            inside |= Path(poly[0]).contains_points(centres)
    return {k: (datetime.fromisoformat(v[6][:16]), bool(i)) for k, v, i in zip(keys, cells.values(), inside)}


def match(days, hot):
    """Burning cells after a strike; returns (fires, number dropped as hot before the strike)."""
    area = {d: float(np.mean([i for _, i in c.values()])) for d, c in days.items()}
    seen = {}
    for x, y, when in hot:
        seen.setdefault((x, y), []).append(datetime.fromisoformat(when))
    fires, dropped = [], 0
    for cell, times in sorted(seen.items()):
        times.sort()
        found = None
        for t in times:
            for d in sorted(days):
                if cell in days[d]:
                    strike, inside = days[d][cell]
                    if 24 <= (t - strike).total_seconds() / 3600 <= 288:
                        found = dict(cell=cell, day=d, t=t, inside=inside, chance=area[d], old=times[0] < strike)
                        break
            if found:
                break
        if found and found["old"]:
            dropped += 1
        elif found:
            fires.append(found)
    return fires, dropped


def sites(fires):
    """Touching burning cells become one fire, represented by the cell seen first."""
    left, out = {f["cell"]: f for f in fires}, []
    while left:
        group = [left.popitem()[1]]
        for f in group:  # grows while we walk it
            x, y = f["cell"]
            for a in (x - 1, x, x + 1):
                for b in (y - 1, y, y + 1):
                    if (a, b) in left:
                        group.append(left.pop((a, b)))
        out.append(min(group, key=lambda f: (f["t"], f["cell"])))
    return out


def caught_places(log):
    """Places in the caught-live log: the same or touching 0.1 degree cells, on any day, are one place."""
    cells = {}
    for c in log:  # c = [lat, lon, power, seen at, ...]
        key = (int(np.floor(c[1] * 10)), int(np.floor(c[0] * 10)))
        cells[key] = min(cells.get(key, c[3]), c[3])
    return len(sites([dict(cell=k, t=t) for k, t in cells.items()]))


def score(fires):
    """Hits against chance; p = probability that luck alone gives this many hits or more."""
    prob = np.array([1.0])
    for f in fires:
        q = f["chance"]
        prob = np.append(prob, 0) * (1 - q) + np.insert(prob, 0, 0) * q
    n, k, e = len(fires), sum(f["inside"] for f in fires), sum(f["chance"] for f in fires)
    return dict(fires=n, in_zones=k, expected=round(e, 1),
                in_zones_pct=round(100 * k / n, 1) if n else None,
                chance_pct=round(100 * e / n, 1) if n else None,
                ratio=round(k / e, 2) if e else None,
                p=round(float(prob[k:].sum()), 3))


def selftest():
    s = datetime(2026, 1, 2)
    # four struck cells, one of them in a zone: chance is 25 %
    days = {"2026-01-03": {(0, 0): (s, True), (1, 0): (s, False), (5, 5): (s, False), (9, 9): (s, False)}}
    hot = {(0, 0, "2026-01-04T00:00"),                                   # counts, in zone
           (1, 0, "2026-01-05T00:00"),                                   # counts, touches the first
           (5, 5, "2026-01-02T05:00"),                                   # too early
           (9, 9, "2026-01-01T00:00"), (9, 9, "2026-01-04T00:00")}       # was already burning
    fires, dropped = match(days, hot)
    r = score(fires)
    assert (r["fires"], r["in_zones"], r["expected"], dropped) == (2, 1, 0.5, 1), (r, dropped)
    assert abs(r["p"] - 0.4375) < 0.001, r  # 1 - 0.75^2
    assert score(sites(fires))["fires"] == 1
    log = [[49.621, -126.004, 1, "17"], [49.626, -126.02, 1, "19"], [49.71, -126.11, 1, "18"], [47.2, -124, 1, "19"]]
    assert caught_places(log) == 2 and caught_places([]) == 0
    print("selftest OK")


def main():
    days, hot, capped = snapshots()
    if not days:
        sys.exit("no committed live maps found: this script needs the git history")
    fires, dropped = match(days, hot)
    res = dict(since=min(days), until=max(days), days=len(days), dropped_hot_before=dropped,
               days_capped_at_3000=capped, cells=score(fires), sites=score(sites(fires)),
               by_day={d: dict(struck=len(days[d]), zone_pct=round(100 * float(np.mean([i for _, i in days[d].values()])), 1),
                               fires=sum(f["day"] == d for f in fires),
                               in_zones=sum(f["inside"] for f in fires if f["day"] == d))
                       for d in sorted(days)})
    res["better_than_chance"] = all(res[k]["p"] < 0.05 and res[k]["in_zones"] > res[k]["expected"]
                                    for k in ("cells", "sites"))
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    for k in ("cells", "sites", "better_than_chance"):
        print(k, res[k])


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
