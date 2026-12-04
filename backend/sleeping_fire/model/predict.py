"""STEP 6 - LIVE FORECAST (English summary for the GENIUS final)
What it does: takes the lightning of the last day and gives each ~10 km cell a
  chance that a strike there becomes a wildfire (and a "sleeping" holdover fire).
Input:  backend/trained/model.json (from train.py), live lightning from GOES satellites,
  weather forecast from Open-Meteo (rain during the storm, soil moisture, heat, dry air).
Output: results/forecast/risk.json - one square per cell with its fire and holdover chance
  (zones.py turns it into map zones); results/forecast/flashes.json - flashes for the map.
Run: python -m sleeping_fire predict                     (last 24 h)
     python -m sleeping_fire predict --at 2024-07-17T06  (replay of a past storm, the demo)

Крок 6. Прогноз «зараз»: які удари блискавки останньої доби можуть стати пожежею.

1. Блискавки GOES-18 за останні HOURS годин у рамці REGION.
2. Клітинки ~10 км: кількість і енергія ударів.
3. Погода в кожній клітинці: дощ під час грози, вологість ґрунту, спека й сухість
   повітря наступні 3 доби (прогноз Open-Meteo).
4. Модель із model.json → ймовірність пожежі й сплячої пожежі.
5. results/forecast/risk.json — з нього zones.py робить зони мапи.

Запуск:  python -m sleeping_fire predict                      — останні 24 год
         python -m sleeping_fire predict --at 2024-07-17T06   — «як було б» під час грози в Орегоні (демо)
"""
import argparse
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
import pandas as pd
import requests

from sleeping_fire.model import mountain
from sleeping_fire.sources import lightning as gl
from sleeping_fire.sources import terrain as gt
from sleeping_fire.geo import land
from sleeping_fire.sources.weather_history import EXTRA, coarse, feats_at
from sleeping_fire.config import REGIONS as _R, DIRS, FIRMS_REGIONS, TRAIN_FIRMS, calib_group, train_region

REGION_DEMO = (-130.0, 31.0, -103.0, 55.0)   # демо: захід Північної Америки (там, де вчилась модель)
# Наживо: обидві Америки — поле зору двох супутників. GOES-18 (137° з. д.) бачить захід,
# GOES-19 (75° з. д.) — схід і Південну Америку. Де бачать обидва — беремо ближчий (межа 106° з. д.),
# щоб один спалах не рахувати двічі.
REGION = (-180.0, -56.0, -20.0, 62.0)
SATS = [("https://noaa-goes18.s3.amazonaws.com", -180.0, -106.0),
        ("https://noaa-goes19.s3.amazonaws.com", -106.0, -20.0)]
TRAIN = (-125.0, 31.0, -102.0, 49.5)   # де модель навчалась: поза цим — «експериментально»
# де модель вчилась: кожен регіон, для якого вже є клітинки (train.py бере ті самі)
TRAINS = [TRAIN] + [v[0] for k, v in _R.items() if k != "west" and os.path.exists(paths.results_dir(DIRS[k][1]) / "cells.csv")]
# СВІТ-6: satellite-labelled regions the model also learned on (Mexico and Central America)
TRAINS += [FIRMS_REGIONS[k][0] for k in TRAIN_FIRMS if os.path.exists(paths.results_dir(k) / "cells.csv")]


def in_train(lat, lon):
    """Is this place inside a region the model learned on?"""
    return any(b[0] <= lon <= b[2] and b[1] <= lat <= b[3] for b in TRAINS)


CACHE = os.path.join(paths.CACHE, "live")
HOURS = 24
CELL = 0.1
OUT = paths.RISK


def _plain(v):
    """numpy scalars -> plain Python (json can't write int64); floats rounded to 4 digits."""
    if isinstance(v, np.generic):
        v = v.item()
    return round(v, 4) if isinstance(v, float) else v


def lightning_live(end, hours):
    """Наживо: кожна завершена година кожного супутника качається ОДИН раз і лягає в кеш.
    Щогодинний запуск докачує лише нову годину (~2×50 МБ), а не всю добу (~2,4 ГБ)."""
    os.makedirs(CACHE, exist_ok=True)
    keep, frames = set(), []
    with ThreadPoolExecutor(32) as pool:
        for bucket, w, e in SATS:
            sat = bucket.split("-")[1][:6]
            for h in range(hours, 0, -1):
                t = end - timedelta(hours=h)
                f = os.path.join(CACHE, f"{sat}_{t:%Y%m%d%H}.csv")
                keep.add(f)
                if not os.path.exists(f):
                    try:
                        keys = gl.hour_keys(t, bucket)
                    except Exception as ex:
                        print("  ", sat, t, "недоступна:", ex)
                        continue
                    box = (w, REGION[1], e, REGION[3])
                    parts = [p for p in pool.map(lambda k: gl.flashes(k, bucket, box), keys) if p is not None]
                    df = pd.concat(parts) if parts else pd.DataFrame(columns=gl.COLS)
                    if len(keys) >= 170:            # година повна (180 файлів по 20 с) — у кеш
                        df.to_csv(f, index=False)
                    print(f"  {sat} {t:%m-%d %H}:00 — файлів {len(keys)}, спалахів {len(df)}", flush=True)
                else:
                    df = pd.read_csv(f, parse_dates=["time"])
                frames.append(df)
    for f in os.listdir(CACHE):                     # старше доби — геть
        if os.path.join(CACHE, f) not in keep and f.endswith(".csv"):
            os.remove(os.path.join(CACHE, f))
    frames = [f for f in frames if len(f)]
    return pd.concat(frames) if frames else pd.DataFrame(columns=gl.COLS)


def lightning(end, hours):
    gl.W, gl.S, gl.E, gl.N = REGION_DEMO
    frames = []
    with ThreadPoolExecutor(32) as pool:
        for h in range(hours, 0, -1):
            t = end - timedelta(hours=h)
            try:
                keys = gl.hour_keys(t)
            except Exception as e:
                print("  година", t, "недоступна:", e)
                continue
            frames += [p for p in pool.map(gl.flashes, keys) if p is not None]
            print(f"  {t:%m-%d %H}:00 — файлів {len(keys)}", flush=True)
    return pd.concat(frames) if frames else pd.DataFrame(columns=gl.COLS)


WCACHE = os.path.join(paths.CACHE, "weather")


def weather(points, t0, archive):
    """Погода для списку точок (lat, lon): 1 доба до t0 і 3 доби після.
    Наживо прогноз точки зберігається на 3 год: щогодинний запуск не вичерпує безплатний ліміт Open-Meteo."""
    if not archive:
        os.makedirs(WCACHE, exist_ok=True)
        res, need = {}, []
        for p in points:
            f = os.path.join(WCACHE, f"{p[0]}_{p[1]}.csv")
            h = pd.read_csv(f, parse_dates=["time"]) if os.path.exists(f) and time.time() - os.path.getmtime(f) < 6 * 3600 else None
            if h is not None and "relative_humidity_2m" in h:   # old cache without humidity -> fetch again
                res[p] = h
            else:
                need.append(p)
        # безплатний Open-Meteo — ~10 тис. точок на добу; щогодини беремо ≤ MAX_NEW нових точок
        # (найгрозовіші першими), решта доїде наступними запусками
        print("  погода: з кешу", len(res), "· треба", len(need), "· качаємо", min(len(need), MAX_NEW))
        need = need[:MAX_NEW]
        for p, h in (weather_api(need, t0, False).items() if need else []):
            h.to_csv(os.path.join(WCACHE, f"{p[0]}_{p[1]}.csv"), index=False)
            res[p] = h
        for f in os.listdir(WCACHE):
            if time.time() - os.path.getmtime(os.path.join(WCACHE, f)) > 12 * 3600:
                os.remove(os.path.join(WCACHE, f))
        return res
    return weather_api(points, t0, archive)


def weather_api(points, t0, archive):
    from sleeping_fire.config import DATA
    local = os.path.join(DATA, "weather.csv")
    if archive is True and os.path.exists(local):   # демо на історичній грозі: погода вже скачана — не чіпаємо ліміт API
        we = pd.read_csv(local, parse_dates=["time"])
        we["time"] = we["time"].dt.tz_localize("UTC")
        res = {k: g for k, g in we.groupby(["glat", "glon"]) if k in set(points)}
        missing = [p for p in points if p not in res]
        if not missing:
            return res
        res.update(weather_api(missing, t0, archive="api"))
        return res
    if archive:
        url = "https://archive-api.open-meteo.com/v1/archive"
        extra = dict(start_date=(t0 - timedelta(days=2)).strftime("%Y-%m-%d"),
                     end_date=(t0 + timedelta(days=4)).strftime("%Y-%m-%d"),
                     hourly="temperature_2m,relative_humidity_2m,precipitation,soil_moisture_0_to_7cm,vapour_pressure_deficit")
    else:
        url = "https://api.open-meteo.com/v1/forecast"
        extra = dict(past_days=2, forecast_days=4,
                     hourly="temperature_2m,relative_humidity_2m,precipitation,soil_moisture_1_to_3cm,soil_moisture_3_to_9cm,vapour_pressure_deficit")
    res = {}
    for i in range(0, len(points), 40):
        batch = points[i:i + 40]
        for attempt in range(2 if LIVE else 5):
            r = requests.get(url, timeout=120, params=dict(
                latitude=",".join(f"{p[0]}" for p in batch), longitude=",".join(f"{p[1]}" for p in batch),
                timezone="UTC", **extra))
            if r.status_code == 200:
                break
            if r.status_code == 429 and "api.open-meteo.com" in url and not archive:
                # денний ліміт прогнозу вичерпано — той самий прогноз з іншого сервера Open-Meteo (свій ліміт)
                print("  ліміт прогнозу — беру з historical-forecast-api")
                url = "https://historical-forecast-api.open-meteo.com/v1/forecast"
                extra = dict(start_date=(t0 - timedelta(days=2)).strftime("%Y-%m-%d"),
                             end_date=(t0 + timedelta(days=4)).strftime("%Y-%m-%d"), hourly=extra["hourly"])
                r = requests.get(url, timeout=120, params=dict(
                    latitude=",".join(f"{p[0]}" for p in batch), longitude=",".join(f"{p[1]}" for p in batch),
                    timezone="UTC", **extra))
                if r.status_code == 200:
                    break
            time.sleep(20 * (attempt + 1))
        if r.status_code == 429 and LIVE:   # ліміт API вичерпано — мапа з тим, що є; решта наступної години
            print("  ліміт погоди: зупинились на", i, "з", len(points))
            break
        r.raise_for_status()
        js = r.json()
        for p, j in zip(batch, js if isinstance(js, list) else [js]):
            h = pd.DataFrame(j["hourly"])
            h["time"] = pd.to_datetime(h["time"], utc=True)
            if "soil_moisture_0_to_7cm" not in h:   # у прогнозі інші шари — беремо середнє 1–9 см
                h["soil_moisture_0_to_7cm"] = (h.soil_moisture_1_to_3cm + h.soil_moisture_3_to_9cm) / 2
            res[p] = h
    return res


XCACHE = os.path.join(paths.CACHE, "weather_extra")


def weather_extra(points, archive):
    """Денна погода (опади, вітер) на грубій сітці 0,5°: 21 доба до грози й 3 після — для dry_days і wind_after.
    Демо — з data/weather_extra.csv; наживо — прогноз Open-Meteo, кеш 12 год (сухість міняється повільно)."""
    from sleeping_fire.config import DATA
    res = {}
    if archive:
        f = os.path.join(DATA, "weather_extra.csv")
        if os.path.exists(f):
            ex = pd.read_csv(f)
            ex["time"] = pd.to_datetime(ex.time, utc=True)
            want = set(points)
            res = {k: g for k, g in ex.groupby(["glat", "glon"]) if k in want}
        return res
    os.makedirs(XCACHE, exist_ok=True)
    need = []
    for p in points:
        f = os.path.join(XCACHE, f"{p[0]}_{p[1]}.csv")
        if os.path.exists(f) and time.time() - os.path.getmtime(f) < 12 * 3600:
            res[p] = pd.read_csv(f)
            res[p]["time"] = pd.to_datetime(res[p].time, utc=True)
        else:
            need.append(p)
    print("  сухість/вітер: з кешу", len(res), "· качаємо", min(len(need), MAX_NEW))
    need = need[:MAX_NEW]
    for i in range(0, len(need), 40):
        batch = need[i:i + 40]
        try:
            r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=120, params=dict(
                latitude=",".join(f"{p[0]}" for p in batch), longitude=",".join(f"{p[1]}" for p in batch),
                timezone="UTC", past_days=21, forecast_days=3, daily="precipitation_sum,wind_speed_10m_max"))
        except requests.RequestException:
            break
        if r.status_code != 200:   # ліміт — ці дві ознаки «як у середньому», решта наступного запуску
            print("  сухість/вітер: код", r.status_code, "— зупинились на", i)
            break
        js = r.json()
        for p, j in zip(batch, js if isinstance(js, list) else [js]):
            h = pd.DataFrame(j["daily"])
            h.to_csv(os.path.join(XCACHE, f"{p[0]}_{p[1]}.csv"), index=False)
            h["time"] = pd.to_datetime(h.time, utc=True)
            res[p] = h
    for f in os.listdir(XCACHE):
        if time.time() - os.path.getmtime(os.path.join(XCACHE, f)) > 24 * 3600:
            os.remove(os.path.join(XCACHE, f))
    return res


def xkey(lat, lon):
    return float(coarse(lat)), float(coarse(lon))


GRID = 0.25   # крок сітки погоди в демо
MAX_NEW = 300
LIVE = False


def snap(v, g=None):
    g = g or GRID
    return round(round(v / g) * g, 2)


def wkey(lat, lon):
    """Точка погоди для клітинки. Наживо: 0,5° там, де вчилась модель, 1° деінде (ліміт безплатного API)."""
    if not LIVE:
        return snap(lat), snap(lon)
    g = 0.5 if in_train(lat, lon) else 1.0
    return snap(lat, g), snap(lon, g)


def elev_third(m, place):
    """0/1/2 = lower/middle/upper elevation third of the training region the place lies in;
    place = (lat, lon, elev_m). None outside training regions (there no elevation shift,
    c = 0) or without saved edges."""
    if place is None or "elev_edges" not in m:
        return None
    lat, lon, elev = place
    edges = m["elev_edges"].get(train_region(lat, lon) or "")
    return None if edges is None else int(elev >= edges[0]) + int(elev >= edges[1])


def raw_z(m, x):
    xs = [x[f] for f in m["features"]]
    return m["intercept"] + sum(c * (v - mu) / s for c, v, mu, s in zip(m["coef"], xs, m["mean"], m["scale"]))


def prob(m, x, group=None, place=None, z=None):
    # Logistic regression by hand: scale each feature like in training,
    # multiply by its weight, add them up (z), then squash z into 0..1 with the sigmoid.
    # x is a dict {feature: value}; each model reads only its own feature list.
    # group = "east" / "west" (config.calib_group): its own Platt pair, if calibrate saved one.
    # z = a ready raw score (the mountain branch, СВІТ-85); then only the calibration is applied.
    z = raw_z(m, x) if z is None else z
    third = elev_third(m, place)
    if group and third is not None and group in m.get("calib_elev", {}):
        # СВІТ-52: group pair + shift for the cell's elevation third inside its training region
        a, b, c_mid, c_up = m["calib_elev"][group]
        z = a * z + b + (c_mid if third == 1 else c_up if third == 2 else 0.0)
    elif group and group in m.get("calib_group", {}):
        a, b = m["calib_group"][group]
        z = a * z + b
    elif "calib" in m:   # honest-percent fix from calib.py (Platt): same order, truer %
        a, b = m["calib"]
        z = a * z + b
    return 1 / (1 + math.exp(-z))


def why(m, x, ref=None, top=2):
    # "Why is the risk high here": each feature's push on the score = weight × scaled difference
    # (the same terms prob() adds up). ref = the average struck cell of THIS run (14.11): without it
    # every zone said "dry air after the strike", because that weight is the biggest and the whole
    # storm was dry. With ref the pushes add up exactly to z(here) - z(average cell of this storm),
    # so the line says what makes THIS place riskier than the rest of the storm.
    # Keep the two biggest pushes UP, as "feature:hi" or "feature:lo" (relative to ref).
    # The Platt fix (a > 0) only stretches z, so it does not change which push is biggest.
    return [k for k, _ in top_pushes(m, x, ref, top)]


def top_pushes(m, x, ref=None, top=2):
    # Same reasons as why(), with their strength: [("feature:hi", 0.81), ...].
    # The zone card shows "strong lightning +0.81" (СВ-внески-цифрами 14.11): the number is the
    # push on the model score in "spreads" (same units as the weights in model.json), before Platt.
    push = pushes(m, x, ref)
    return [(f"{f}:{d}", round(p, 2)) for p, f, d in sorted(push, reverse=True)[:top] if p > 0.05]


def pushes(m, x, ref=None):
    # One (push, feature, "hi"/"lo") per feature; sum of pushes = z(x) - z(ref) before the Platt fix.
    # test_why.py checks that sum, so why() and prob() can never drift apart.
    ref = ref or dict(zip(m["features"], m["mean"]))
    return [(c * (x[f] - ref[f]) / s, f, "hi" if x[f] > ref[f] else "lo")
            for f, c, s in zip(m["features"], m["coef"], m["scale"])]


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--at", help="момент «зараз» для демо, напр. 2024-07-17T06")
    ap.add_argument("--hours", type=int, default=HOURS)
    return ap.parse_args()


def window_end(at):
    """End of the 24 h window: the given moment (demo) or the last full hour (live)."""
    t = datetime.fromisoformat(at).replace(tzinfo=timezone.utc) if at else datetime.now(timezone.utc) - timedelta(minutes=10)
    return t.replace(minute=0, second=0, microsecond=0)


def load_model():
    model = json.load(open(paths.MODEL))
    for target in ("fire", "holdover"):
        if target in model and "calib" not in model[target]:
            # train.py drops calibrate's fix; without it the map shows raw % (about 2x too high)
            print(f"WARNING: model.json {target}.calib missing - percentages uncalibrated, run: python -m sleeping_fire calibrate")
    return model


def struck_cells(fl):
    """~10 km cells with strikes: how many, how much energy, when (median), where (mean).
    Live: a cell stays only if at least one of 5 points in it is on land - the sea does not burn."""
    fl["cx"] = np.floor(fl.lon / CELL).astype(int)
    fl["cy"] = np.floor(fl.lat / CELL).astype(int)
    c = fl.groupby(["cx", "cy"]).agg(n=("lat", "size"), energy=("energy_fj", "sum"),
                                     t_mid=("time", "median"), lat=("lat", "mean"),
                                     lon=("lon", "mean")).reset_index()
    if LIVE:
        on = np.zeros(len(c), bool)
        for ox, oy in [(.5, .5), (.2, .2), (.8, .2), (.2, .8), (.8, .8)]:
            on |= land.on_land((c.cx + ox) * CELL, (c.cy + oy) * CELL)
        print("клітинок", len(c), "· на суходолі", int(on.sum()))
        c = c[on].sort_values("n", ascending=False).reset_index(drop=True)
    return c


def weather_points(c):
    """Weather points, the stormiest first, and first where the model learned (free API limit)."""
    pts = list(dict.fromkeys(wkey(r.lat, r.lon) for r in c.itertuples()))
    return [q for q in pts if in_train(*q)] + [q for q in pts if not in_train(*q)]


def training_means(model):
    """Training average of every feature (fire model first, holdover fills the rest; an old
    model.json without per-model "features" falls back to the shared list)."""
    mean_of = {}
    for k in ("holdover", "fire"):
        mean_of.update(zip(model[k].get("features", model["features"]), model[k]["mean"]))
    return mean_of


def cell_features(r, g, ge, mean_of, model):
    """The model's features for one cell. g = hourly weather, ge = daily weather (or None)."""
    x = dict(log_flashes=math.log1p(r.n), log_energy=math.log1p(max(0.0, r.energy)), elev_m=r.elev_m, relief_m=r.relief_m)
    if g is not None:
        t0 = r.t_mid
        storm = g[(g.time >= t0 - pd.Timedelta(hours=3)) & (g.time <= t0 + pd.Timedelta(hours=3))]
        before = g[(g.time >= t0 - pd.Timedelta(hours=24)) & (g.time < t0)]
        after = g[(g.time > t0) & (g.time <= t0 + pd.Timedelta(hours=72))]
        x.update(rain_storm_mm=storm.precipitation.sum(), soil_before=before.soil_moisture_0_to_7cm.mean(),
                 tmax_after=after.temperature_2m.max(), rhmin_after=after.relative_humidity_2m.min(),
                 vpd_after=after.vapour_pressure_deficit.mean())
    if ge is not None:
        x.update(zip(EXTRA, feats_at(ge, pd.Timestamp(r.t_mid).floor("D"))))
    # No weather yet (API limit): those features are "as on average in training", so the
    # risk then comes only from lightning and terrain, and the site says "no weather".
    x.update({f: mu for f, mu in mean_of.items() if f not in x})
    return {f: x[f] for f in model["features"]}


def sleeping(model, v, group, place, fire):
    """Sleeping-fire chance. Usually = chance of any fire x share of sleeping fires (the simple
    model from calibrate, 13.11: not worse than a separate one). In the western mountains
    (СВІТ-85, model/mountain.py) the any-fire score is first re-ordered by the mountain blend.
    An old model.json without holdover_share still has the separate model."""
    if "holdover_share" not in model:
        return min(prob(model["holdover"], v), fire)
    br = model.get("mountain")
    if br and mountain.is_mountain(place[1], place[2]):
        z = mountain.blended_z(br, raw_z(model["fire"], v), v)
        fire = prob(model["fire"], v, group, place, z=z)
    return fire * model["holdover_share"]


def cell_risk(r, v, x, g, fl, model):
    """One forecast row: chances of any fire and of a sleeping fire + what the map shows."""
    group, place = calib_group(r.lat, r.lon), (r.lat, r.lon, r.elev_m)
    fire = prob(model["fire"], v, group, place)
    holdover = sleeping(model, v, group, place, fire)
    return dict(lat=r.cy * CELL, lon=r.cx * CELL, n=int(r.n), fire=fire, holdover=holdover,
                _v=v,   # why() is filled later, against this storm's average cell
                trained=bool(in_train(r.lat, r.lon)),
                weather=g is not None,
                rain=round(x["rain_storm_mm"], 1), tmax=round(x["tmax_after"], 1), elev=int(r.elev_m),
                # fuel dryness for the "untested estimate" layer (zones.fuel_dry, SV1v)
                vpd=round(x["vpd_after"], 2), rhmin=round(x["rhmin_after"], 1),
                # multi-day dryness, logged for untested_check.py (Amazon in the rainy season)
                dry_days=round(float(x["dry_days"]), 1), soil=round(float(x["soil_before"]), 3),
                last=fl[(fl.cx == r.cx) & (fl.cy == r.cy)].time.max().isoformat())


def forecast(fl, end, archive, model):
    """Every struck cell -> its weather, terrain and features -> its risk."""
    c = struck_cells(fl)
    pts = weather_points(c)
    print("Погода для", len(pts), "точок…")
    we = weather(pts, end, archive)
    wx = (weather_extra(list(dict.fromkeys(xkey(r.lat, r.lon) for r in c.itertuples())), archive)
          if any(f in EXTRA for f in model["features"]) else {})
    print("Рельєф для", len(c), "клітинок…")
    c = c.merge(gt.cells_terrain(list(zip(c.cx, c.cy))), on=["cx", "cy"], how="left")
    mean_of = training_means(model)
    feats = []
    for r in c.itertuples():
        g = we.get(wkey(r.lat, r.lon))
        if g is None and not LIVE:
            continue
        x = cell_features(r, g, wx.get(xkey(r.lat, r.lon)), mean_of, model)
        if any(pd.isna(v) for v in x.values()):
            continue
        if not LIVE and not land.is_land(r.cx * CELL, r.cy * CELL, CELL):   # the sea does not burn
            continue
        # outside what the model saw in training we do not extrapolate: clamp to the edges
        v = {f: min(max(x[f], lo), hi) for f, lo, hi in zip(model["features"], model["lo"], model["hi"])}
        feats.append(cell_risk(r, v, x, g, fl, model))
    return feats


def add_reasons(feats, model):
    """"Why here": the two biggest pushes against the average struck cell of this storm."""
    if not feats:
        return
    ref = {f: float(np.mean([q["_v"][f] for q in feats])) for f in model["features"]}
    for q in feats:
        tp = top_pushes(model["fire"], q.pop("_v"), ref)
        q["why"] = [k for k, _ in tp]
        q["why_push"] = [p for _, p in tp]   # strength of each reason, same order as why


def to_geojson(feats, fl, end, hours, archive):
    """One 0.1 deg square per cell, riskiest first."""
    def square(f):
        x, y = f["lon"], f["lat"]
        return {"type": "Polygon", "coordinates": [[[x, y], [x + CELL, y], [x + CELL, y + CELL], [x, y + CELL], [x, y]]]}
    return {"type": "FeatureCollection",
            "properties": {"generated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
                           "window_end": end.isoformat(), "hours": hours, "demo": archive,
                           "flashes": int(len(fl)), "region": REGION_DEMO if archive else REGION, "trains": TRAINS},
            "features": [{"type": "Feature", "geometry": square(f),
                          "properties": {k: _plain(v) for k, v in f.items() if k not in ("lat", "lon")}}
                         for f in sorted(feats, key=lambda f: -f["holdover"])]}


def save_flashes(fl, feats):
    """Single flashes for the map's "lightning" layer (up to 20 000, land only).
    08.11 (Olexa: "there is risk but no lightning"): flashes from the riskiest cells go first,
    so every zone shows the strike behind it; a random sample fills the rest."""
    fl = fl.sample(min(200000, len(fl)), random_state=1)
    fl = fl[land.on_land(fl.lon.values, fl.lat.values)]
    intr = lambda f: any(b[0] <= f["lon"] <= b[2] and b[1] <= f["lat"] <= b[3] for b in TRAINS)
    risky = {(round(f["lon"] / CELL), round(f["lat"] / CELL))
             for f in sorted(feats, key=lambda f: (not intr(f), -f["holdover"]))[:3000]}
    key = list(zip(fl.cx, fl.cy)) if "cx" in fl else list(zip(np.floor(fl.lon / CELL).astype(int), np.floor(fl.lat / CELL).astype(int)))
    hot = fl[[k in risky for k in key]]
    hot = hot.sample(min(12000, len(hot)), random_state=1)
    rest = fl.drop(hot.index)
    pick = pd.concat([hot, rest.sample(min(20000 - len(hot), len(rest)), random_state=1)])
    json.dump(pick[["lat", "lon"]].round(3).values.tolist(), open(paths.FLASHES, "w"))


def save_risk(gj, name):
    """17.11: write to a temp file first - a crash mid-dump left a broken 639-byte risk.json on the live map."""
    os.makedirs(os.path.dirname(name), exist_ok=True)
    tmp = str(name) + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(gj, fh, separators=(",", ":"))
    os.replace(tmp, name)


def main():
    global LIVE
    a = parse_args()
    archive = bool(a.at)
    LIVE = not archive
    land.REGION = REGION_DEMO if archive else REGION
    end = window_end(a.at)
    model = load_model()
    print("Блискавки…")
    fl = lightning(end, a.hours) if archive else lightning_live(end, a.hours)
    print("спалахів:", len(fl))
    feats = forecast(fl, end, archive, model) if len(fl) else []
    add_reasons(feats, model)
    if not archive and len(fl):
        save_flashes(fl, feats)
    name = paths.DEMO if archive else OUT
    save_risk(to_geojson(feats, fl, end, a.hours, archive), name)
    print("клітинок:", len(feats), "→", name)
    for f in sorted(feats, key=lambda f: -f["holdover"])[:5]:
        print(f"  {f['lat']:.1f},{f['lon']:.1f}  ударів {f['n']}  пожежа {f['fire']:.0%}  спляча {f['holdover']:.0%}")


if __name__ == "__main__":
    main()
