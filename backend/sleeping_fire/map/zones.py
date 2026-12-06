"""STEP 8 - RISK ZONES (English summary for the GENIUS final)
What it does: turns many 10 km risk squares into smooth zones a person can read
  ("check this valley first"), like isobars on a weather map.
Input:  cells with risk (results/forecast/risk.json from predict.py, demo.json for the demo storm),
  land mask (land.py).
Output: frontend/data/zones_*.json, cells_*.json, fires_demo.json, flashes_demo.json, stats.json for the map.
Run: python -m sleeping_fire zones          (demo + live)
     python -m sleeping_fire zones --live   (live only)
Zone levels: x2, x4, x8 = how many times the risk is above the average of the SAME region
  (own_base.json from own_base.py; x1 was dropped 13.11: it covered 69% of the western US).

Крок 8. Зони ризику замість квадратів 10 км.

Квадрати — це те, як рахує модель (піксель супутника ~10 км). Людині ж потрібні ділянки:
«ось ця долина — перевірити першою». Тому:
1. Ризик кожної клітинки (у скільки разів вищий за середній) кладемо на сітку 0,05°.
2. Згладжуємо «нормованою згорткою»: порожні місця не тягнуть ризик донизу, а межа зони
   проходить там, де справді були удари.
3. Обрізаємо морем (маска суходолу) — море не горить.
4. Ізолінії ×2, ×4, ×8 (від середнього СВОГО регіону, own_base.json) (як на мапах погоди) → багатокутники.
5. Для кожної зони рахуємо точні дані: площа, удари, дощ, спека, висота, останній удар,
   скільки справжніх пожеж потім у ній спалахнуло (для демо).

Запуск: python -m sleeping_fire zones  →  frontend/data/zones_demo.json, zones_live.json, fires_demo.json, flashes_demo.json, stats.json
"""
import json, math, os
import sys
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
from matplotlib.path import Path
from scipy.ndimage import gaussian_filter

from sleeping_fire.geo import land
from sleeping_fire.config import DATA, HOLDOVER_HOURS

BASE = json.load(open(paths.MODEL))["holdover"]["base_rate"]
FIRE_BASE = json.load(open(paths.MODEL))["fire"]["base_rate"]
LEVELS = [2, 4, 8]
# Own-region base: x2 = twice the average chance of a struck cell in THIS region (own_base.py).
OWN = json.load(open(paths.OWN_BASE)) if paths.OWN_BASE.exists() else {}
ORDER = ["west", "canada", "canada_east", "east_us"]  # first matching box wins
# "Untested estimate" layer (SV1v, Oleksa 06.11): outside the trained regions we only draw cells
# whose fuel is dry enough to burn at all. Thresholds from the training cells (untested_check.py):
# they keep 91-100% of real fires in west US / Canada / east Canada and 78% in east US, but drop
# wet rainforest-like storms (low VPD, humid air, heavy rain) - the Amazon used to glow red.
FUEL_DRY = dict(vpd_min=0.35, rhmin_max=60.0, rain_max=15.0)


# Tropical rainforest (evergreen broadleaf, Copernicus classes 112/122) is a plant cover the model
# has never seen: 0 of 2 830 training fires and 4 of about 158 000 training cells are in it
# (results/feat_forest.json, data/<region>/forest.csv). Where it covers at least half of the
# cell's land, the "untested" layer stays empty instead of guessing.
JUNGLE_MAX = 0.5


def not_jungle(lat, lon):
    """True where the cell is not mostly rainforest (no forest map yet -> True everywhere)."""
    from sleeping_fire.geo.forest import load_grid
    grid = load_grid()
    if grid is None:
        return np.ones(len(lat), bool)
    return ~(grid.at(lat, lon, "jungle") >= JUNGLE_MAX)


def fuel_dry(vpd, rhmin, rain):
    """True where the fuel is dry enough for a lightning fire (unknown weather -> False)."""
    vpd, rhmin, rain = (np.asarray(v, float) for v in (vpd, rhmin, rain))
    return (vpd >= FUEL_DRY["vpd_min"]) & (rhmin <= FUEL_DRY["rhmin_max"]) & (rain <= FUEL_DRY["rain_max"])


def mountain_branch(lon, elev, _m={}):
    """True where the sleeping-fire chance comes from the mountain blend (СВІТ-85, model/mountain.py):
    the model has that branch and the cell is a western mountain cell. The map says so in "why"."""
    if not _m:
        _m["on"] = os.path.exists(paths.MODEL) and "mountain" in json.load(open(paths.MODEL))
    from sleeping_fire.model.mountain import is_mountain
    return bool(_m["on"] and is_mountain(lon, elev))


def elev_band(lat, lon, elev, _m={}):
    """0/1/2 = lowlands/middle/highlands of the training region (model.json fire.elev_edges),
    only where that calibration group has its elevation shift (fire.calib_elev); else None."""
    if not _m:
        _m.update(json.load(open(paths.MODEL))["fire"] if os.path.exists(paths.MODEL) else {"none": 1})
    from sleeping_fire.config import calib_group, train_region
    edges = _m.get("elev_edges", {}).get(train_region(lat, lon) or "")
    if edges is None or calib_group(lat, lon) not in _m.get("calib_elev", {}):
        return None
    return int(elev >= edges[0]) + int(elev >= edges[1])


def own_base(lon, lat):
    """Base rate for every cell: the average of its own region, else the global one."""
    from sleeping_fire.config import REGIONS
    b = np.full(len(lon), OWN.get("_global", BASE))
    done = np.zeros(len(lon), bool)
    for r in ORDER:
        if r not in OWN or r not in REGIONS:
            continue
        W, S, E, N = REGIONS[r][0]
        m = ~done & (lon >= W) & (lon < E) & (lat >= S) & (lat < N)
        b[m], done[m] = OWN[r], True
    return b
NAMES = {1: "elevated", 2: "high", 4: "very high", 8: "extreme"}
STEP = 0.05          # сітка зон (половина клітинки моделі): плавніші межі
OUT = str(paths.SITE_DATA)


def load_cells(path):
    gj = json.load(open(path))
    rows = []
    for f in gj["features"]:
        x, y = f["geometry"]["coordinates"][0][0]
        q = f["properties"]
        rows.append(dict(cx=int(round(x * 10)), cy=int(round(y * 10)), lon=x + .05, lat=y + .05,
                         ratio=q["holdover"] / BASE, hold=q["holdover"], fire=q["fire"], n=q["n"],
                         rain=q["rain"], tmax=q["tmax"], elev=q["elev"], last=q["last"], trained=q.get("trained", True),
                         weather=q.get("weather", True), why=q.get("why", []), why_push=q.get("why_push", []),
                         vpd=q.get("vpd", np.nan), rhmin=q.get("rhmin", np.nan)))
    df = pd.DataFrame(rows)
    if len(df):
        df["ratio"] = df.hold / own_base(df.lon.values, df.lat.values)
    return df, gj["properties"]


def rings_to_polys(rings):
    """Кільця ізолінії → багатокутники (зовнішній контур + дірки) за вкладеністю."""
    rings = [r for r in rings if len(r) >= 4]
    area = lambda r: abs(np.sum(r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1])) / 2
    rings.sort(key=area, reverse=True)
    ring_paths = [Path(r) for r in rings]
    polys = []                                  # [(outer, [holes])]
    owner = {}
    for i, r in enumerate(rings):
        inside = [j for j in range(i) if ring_paths[j].contains_point(r[0])]
        if len(inside) % 2 == 0:                # парна глибина — зовнішній контур
            owner[i] = len(polys)
            polys.append((r, []))
        else:                                   # непарна — дірка в найменшому контурі, що її містить
            j = max(k for k in inside if k in owner)
            polys[owner[j]][1].append(r)
    return polys


SMOOTH_PASSES = 1                               # Chaikin passes for the drawn outline only (СВ-контур 13.11)


def chaikin(r, passes=SMOOTH_PASSES):
    """Round off the stair-step corners of a closed ring (first point == last).
    Each pass cuts every corner at 1/4 and 3/4 of its edges. Only the drawing changes:
    which cells are inside a zone is decided on the original ring, so the numbers stay the same."""
    r = np.asarray(r)[:-1]
    for _ in range(passes):
        nxt = np.roll(r, -1, axis=0)
        r = np.stack([.75 * r + .25 * nxt, .25 * r + .75 * nxt], axis=1).reshape(-1, 2)
    r = np.round(np.vstack([r, r[:1]]), 3)
    keep = np.r_[True, np.any(np.diff(r, axis=0) != 0, axis=1)]   # drop repeats left by rounding
    r = r[keep]
    if len(r) > 3:                              # drop middle points of straight runs
        a, b, c = r[:-2], r[1:-1], r[2:]
        cross = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        r = r[np.r_[True, np.abs(cross) > 2e-6, True]]
    return r


def km2(r):
    lat0 = math.radians(r[:, 1].mean())
    x, y = r[:, 0] * 111.32 * math.cos(lat0), r[:, 1] * 110.57
    return abs(np.sum(x[:-1] * y[1:] - x[1:] * y[:-1])) / 2


def in_poly(pts, outer, holes):
    ok = Path(outer).contains_points(pts)
    for h in holes:
        ok &= ~Path(h).contains_points(pts)
    return ok


MIN_ZONE_KM2 = 30                               # zones smaller than this are dropped as noise
SIGMA = 0.6                                     # blur width in grid nodes (0.05 deg); 0.6 keeps the lift of small sleeping-fire spots (zone_threshold_blur.py 13.11), 1.3 washed them out


def build(cells, min_km2=MIN_ZONE_KM2, sigma=SIGMA):
    """Зони з клітинок. Повертає список зон (GeoJSON-ознаки) і рівень зони для кожної клітинки."""
    W, S = cells.lon.min() - .5, cells.lat.min() - .5
    E, N = cells.lon.max() + .5, cells.lat.max() + .5
    xs, ys = np.arange(W, E, STEP), np.arange(S, N, STEP)
    val, has = np.zeros((len(ys), len(xs)), np.float32), np.zeros((len(ys), len(xs)), np.float32)
    for r in cells.itertuples():                # клітинка 0,1° = 2×2 вузли сітки 0,05°
        i0, j0 = int((r.lat - .05 - S) / STEP + .5), int((r.lon - .05 - W) / STEP + .5)
        val[i0:i0 + 2, j0:j0 + 2] = r.ratio
        has[i0:i0 + 2, j0:j0 + 2] = 1
    # Normalised blur: blur the risk AND the "has a strike" mask, then divide.
    # So empty places do not pull the risk down, and the zone edge stays near real strikes.
    sm_has = gaussian_filter(has, sigma)
    field = gaussian_filter(val, sigma) / np.maximum(sm_has, 1e-9)
    field[sm_has < .2] = 0                      # далеко від ударів — не зона
    iy, ix = np.nonzero(field)                  # море не горить; перевіряємо лише вузли біля ударів (швидко й для всієї Америки)
    pts = np.c_[xs[ix], ys[iy]]
    on = np.zeros(len(pts), bool)
    for p in land.land_paths():
        bb = p.get_extents()
        near = (pts[:, 0] >= bb.x0) & (pts[:, 0] <= bb.x1) & (pts[:, 1] >= bb.y0) & (pts[:, 1] <= bb.y1)
        if near.any():
            on[near] |= p.contains_points(pts[near])
    field[iy[~on], ix[~on]] = 0

    cpts = cells[["lon", "lat"]].values
    level = np.zeros(len(cells))
    zones = []
    fig, ax = plt.subplots()
    for L in LEVELS:
        cs = ax.contourf(xs, ys, field, levels=[L, 1e9])
        rings = [r for p in cs.get_paths() for r in p.to_polygons()]
        for outer, holes in rings_to_polys(rings):
            a = km2(outer) - sum(km2(h) for h in holes)
            if a < min_km2:                     # дрібніше за ~5×6 км — шум
                continue
            sel = cells[in_poly(cpts, outer, holes)]
            if not len(sel):
                continue
            level[in_poly(cpts, outer, holes)] = L
            c = sel.loc[sel.ratio.idxmax()]
            zones.append({"type": "Feature",
                          "geometry": {"type": "Polygon", "coordinates":
                                       [chaikin(r).tolist() for r in [outer] + holes]},
                          "properties": dict(level=L, area_km2=round(a), cells=len(sel), flashes=int(sel.n.sum()),
                                             risk_max=round(sel.ratio.max(), 1), risk_mean=round(sel.ratio.mean(), 1),
                                             sleep_p=round(sel.hold.max() * 100, 2), fire_p=round(sel.fire.max() * 100, 1),
                                             rain_mm=round(sel.rain.mean(), 1), rain_max=round(sel.rain.max(), 1),
                                             tmax=round(sel.tmax.max(), 1), elev_min=int(sel.elev.min()),
                                             elev_max=int(sel.elev.max()), last=max(sel["last"]),
                                             elev_band=elev_band(c.lat, c.lon, c.elev), mountain=mountain_branch(c.lon, c.elev),
                                             peak=[round(c.lat, 2), round(c.lon, 2)], trained=bool(c.trained), weather=bool(sel.weather.all()),
                                             why=list(c.why) if "why" in c else [],
                                             why_push=list(c.why_push) if "why_push" in c else [])})   # why = top pushes in the peak cell (predict.top_pushes), why_push = their strength
    plt.close(fig)
    for i, z in enumerate(sorted(zones, key=lambda z: (z["properties"]["level"], -z["properties"]["risk_max"]))):
        z["properties"]["id"] = i + 1
    return zones, level


def fires_after(cells, props, level):
    """Справжні пожежі від блискавок, знайдені від початку вікна до +12 днів: спляча / швидка / без удару."""
    from sleeping_fire import cells as analyze
    end = pd.Timestamp(props["window_end"])
    fi = pd.read_csv(os.path.join(DATA, "fires.csv"), parse_dates=["found"])
    W, S, E, N = cells.lon.min() - .2, cells.lat.min() - .2, cells.lon.max() + .2, cells.lat.max() + .2
    fi = fi[(fi.found >= end - pd.Timedelta(hours=24)) & (fi.found <= end + pd.Timedelta(days=12))
            & fi.lon.between(W, E) & fi.lat.between(S, N)].reset_index(drop=True)
    fl = pd.read_csv(os.path.join(DATA, "flashes.csv"), usecols=["time", "lat", "lon"], parse_dates=["time"])
    fl = fl[fl.lon.between(W - .2, E + .2) & fl.lat.between(S - .2, N + .2)]
    m = analyze.match_fires(fl, fi)
    kind = {"спляча": "sleeping", "швидка": "quick", "без удару поруч": "no_strike"}
    cl = {(a, b): L for a, b, L in zip(cells.cx, cells.cy, level)}
    out = []
    for r in m.itertuples():
        out.append(dict(name=str(r.name), lat=round(r.lat, 4), lon=round(r.lon, 4), state=r.state[3:],
                        found=r.found.strftime("%Y-%m-%dT%H:%MZ"), acres=float(r.acres) if pd.notna(r.acres) else None,
                        kind=kind[r.kind], delay_h=None if pd.isna(r.delay_h) else round(r.delay_h, 1),
                        # удар, від якого пожежа, був у вікні демо (а не в інші дні тієї ж хвилі гроз)
                        this_storm=bool(pd.notna(r.strike) and end - pd.Timedelta(hours=props["hours"]) < r.strike <= end),
                        zone=int(cl.get((math.floor(r.lon * 10), math.floor(r.lat * 10)), 0))))
    return out


def write_json(name, data, **kw):
    json.dump(data, open(os.path.join(OUT, name), "w"), **(kw or dict(separators=(",", ":"))))


def untested_layer(cells, props):
    """Outside the trained regions: a separate "untested estimate" layer, dry fuel only (SV1v).
    Returns its stats; writes zones_untested.json."""
    un = cells[~cells.trained & cells.weather].reset_index(drop=True)
    dry = fuel_dry(un.vpd, un.rhmin, un.rain) if len(un) else np.zeros(0, bool)
    rainforest = ~not_jungle(un.lat.values, un.lon.values) if len(un) else np.zeros(0, bool)
    wet, jungle = int((~dry).sum()), int((dry & rainforest).sum())
    un = un[dry & ~rainforest].reset_index(drop=True)
    uz, _ = build(un) if len(un) else ([], None)
    write_json("zones_untested.json", {"type": "FeatureCollection", "features": uz,
                                       "properties": dict(props, untested=True, fuel_dry=FUEL_DRY, cells_wet=wet,
                                                          jungle_max=JUNGLE_MAX, cells_jungle=jungle)})
    print("untested: клітинок сухих", len(un), "вологих відкинуто", wet, "дощового лісу відкинуто", jungle, "зон", len(uz))
    return dict(cells=len(un), cells_wet=wet, cells_jungle=jungle, zones=len(uz))


def save_cells(name, cells):
    """Exact data of every 10 km cell - shown when you touch a place on the map."""
    data = {f"{a},{b}": [n, round(f * 100, 1), round(h * 100, 2), rn, t, e, l[:16], int(tr), int(w)]
            for a, b, n, f, h, rn, t, e, l, tr, w in zip(cells.cx, cells.cy, cells.n, cells.fire, cells.hold, cells.rain,
                                                         cells.tmax, cells.elev, cells["last"], cells.trained, cells.weather)}
    write_json(f"cells_{name}.json", data if len(cells) else {})


def demo_check(cells, props, level):
    """Demo storm only: which real fires came later, and what share of the struck area the zones
    cover vs what share of the fires they "caught" (the lift the README talks about)."""
    fires = fires_after(cells, props, level)
    write_json("fires_demo.json", fires)
    sl = [f for f in fires if f["kind"] == "sleeping" and f["this_storm"]]
    al = [f for f in fires if f["this_storm"]]
    lift = {L: dict(area=round(float((level >= L).mean()) * 100, 1),
                    sleeping=round(100 * sum(f["zone"] >= L for f in sl) / max(1, len(sl)), 1),
                    any=round(100 * sum(f["zone"] >= L for f in al) / max(1, len(al)), 1))
            for L in LEVELS}
    return dict(fires={k: sum(f["kind"] == k for f in fires) for k in ("sleeping", "quick", "no_strike")},
                this_storm={k: sum(f["kind"] == k and f["this_storm"] for f in fires) for k in ("sleeping", "quick")},
                lift=lift)


def demo_flashes(props):
    """Up to 8000 flashes of the last 24 h of the demo storm, for the map's lightning layer."""
    fl = pd.read_csv(os.path.join(DATA, "flashes.csv"), usecols=["time", "lat", "lon"], parse_dates=["time"])
    end = pd.Timestamp(props["window_end"])
    fl = fl[(fl.time > end - pd.Timedelta(hours=24)) & (fl.time <= end)]
    fl = fl.sample(min(8000, len(fl)), random_state=1)
    json.dump(fl[["lat", "lon"]].round(3).values.tolist(), open(os.path.join(OUT, "flashes_demo.json"), "w"))


def make_zones(name, stats):
    """One set of zones: "demo" (the July 2024 storm) or "live" (the last 24 h)."""
    if name == "live":
        land.REGION, land._paths = json.load(open(paths.RISK))["properties"]["region"], None
    cells, props = load_cells(paths.DEMO if name == "demo" else paths.RISK)
    if name == "live":
        # Risk only where the model learned AND fresh weather exists: without rain the model
        # "thinks" it is dry, and in the tropics storms bring downpours - the whole Amazon
        # would glow with false risk (Olexa, 06.11).
        stats["untested"] = untested_layer(cells, props)
        props["no_risk_cells"] = int((~(cells.trained & cells.weather)).sum())
        cells = cells[cells.trained & cells.weather].reset_index(drop=True)
    zones, level = build(cells) if len(cells) else ([], np.zeros(0))
    write_json(f"zones_{name}.json", {"type": "FeatureCollection", "properties": props, "features": zones})
    save_cells(name, cells)
    st = dict(window_end=props["window_end"], generated=props["generated"], flashes=props["flashes"],
              cells=len(cells), zones=len(zones))
    if name == "demo":
        st.update(demo_check(cells, props, level))
        demo_flashes(props)
    print(name, "клітинок", len(cells), "зон", len(zones))
    return st


def main():
    """python -m sleeping_fire zones - both sets; --live - live only (daily; the demo is not redone)."""
    import sys
    os.makedirs(OUT, exist_ok=True)
    only_live = "--live" in sys.argv
    stats = json.load(open(os.path.join(OUT, "stats.json"))) if only_live else {}
    for name in (("live",) if only_live else ("demo", "live")):
        stats[name] = make_zones(name, stats)
    write_json("stats.json", stats, indent=1)
    print(stats["demo"].get("lift"))


if __name__ == "__main__":
    main()
