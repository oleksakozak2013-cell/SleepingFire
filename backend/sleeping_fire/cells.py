"""STEP 4 - MATCH FIRES TO LIGHTNING (English summary for the GENIUS final)
What: links every fire to lightning nearby (<= MATCH_KM) and earlier (<= MAX_DELAY_DAYS);
  delay = from the LAST such strike to discovery (cautious: the real delay is not shorter).
  Delay > HOLDOVER_HOURS -> "sleeping" (holdover) fire. Builds the ~10 km x day cell grid
  (strikes, energy, rain at strike, soil and air dryness) with labels fire / sleeping fire.
Input: <DATA>/flashes.csv, fires.csv, weather.csv, terrain.csv
Output: results/regions/<region>/cells.csv, fires_matched.csv, stats.json, *.png, summary.txt
Run: python -m sleeping_fire cells   (SF_REGION=canada for another region)

Крок 4. Головне: які блискавки дають «сплячі» пожежі і чому.

1. Кожну пожежу зв'язуємо з блискавками поруч (≤ MATCH_KM) і раніше (≤ MAX_DELAY_DAYS).
   Затримка = час від ОСТАННЬОГО такого удару до моменту, коли пожежу знайшли
   (найобережніша оцінка: справжня затримка не менша).
2. Затримка > HOLDOVER_HOURS → «спляча» пожежа (тліла непомітно).
3. Сітка клітинок ~10 км × день: скільки блискавок, яка енергія, чи був дощ при ударах,
   наскільки сухий ґрунт і повітря. Мітка: чи стала пожежа (і чи спляча).
4. Логістична регресія: які чинники підвищують ризик. Перевірка — крос-валідація (AUC).
Запуск: python -m sleeping_fire cells  →  results/*.png, results/summary.txt
"""
import json
import os
import numpy as np
import pandas as pd
# matplotlib and sklearn.model_selection/pipeline are imported inside the
# functions that use them: train.py/calib.py import this file only for FEATS,
# and these two imports cost ~1.7 s at every start (prof_steps.py, 14.11).
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from sleeping_fire.config import MATCH_KM, MAX_DELAY_DAYS, HOLDOVER_HOURS, CELL_DEG, DATA, BBOX, RESULTS, REGION_NAME, STORM_START

OUT = RESULTS
R_EARTH = 6371.0


def km(lat1, lon1, lat2, lon2):
    p = np.pi / 180
    a = np.sin((lat2 - lat1) * p / 2) ** 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2
    return 2 * R_EARTH * np.arcsin(np.sqrt(a))


def load():
    fl = pd.read_csv(os.path.join(DATA, "flashes.csv"), parse_dates=["time"])
    fl = fl.dropna(subset=["lat", "lon"])
    fi = pd.read_csv(os.path.join(DATA, "fires.csv"), parse_dates=["found"])
    W, S, E, N = BBOX   # у базі бувають помилкові координати (одна пожежа «в Мексиці») — відкидаємо
    fi = fi[(fi.lon >= W) & (fi.lon <= E) & (fi.lat >= S) & (fi.lat <= N)]
    we = pd.read_csv(os.path.join(DATA, "weather.csv"), parse_dates=["time"])
    we["time"] = we["time"].dt.tz_localize("UTC")
    return fl, fi, we


def match_fires(fl, fi):
    """Для кожної пожежі: остання блискавка поруч до моменту знаходження."""
    fl = fl.sort_values("time")
    t = fl["time"].values
    res = []
    for _, f in fi.iterrows():
        win = (t <= np.datetime64(f.found.tz_convert(None))) & \
              (t >= np.datetime64((f.found - pd.Timedelta(days=MAX_DELAY_DAYS)).tz_convert(None)))
        cand = fl[win]
        box = cand[(abs(cand.lat - f.lat) < 0.1) & (abs(cand.lon - f.lon) < 0.15)]
        if len(box):
            d = km(f.lat, f.lon, box.lat.values, box.lon.values)
            near = box[d <= MATCH_KM]
        else:
            near = box
        if len(near):
            last = near["time"].max()
            res.append(dict(delay_h=(f.found - last).total_seconds() / 3600, n_near=len(near), strike=last))
        else:
            res.append(dict(delay_h=np.nan, n_near=0, strike=pd.NaT))
    out = pd.concat([fi.reset_index(drop=True), pd.DataFrame(res)], axis=1)
    out["kind"] = np.where(out.delay_h.isna(), "без удару поруч",
                           np.where(out.delay_h > HOLDOVER_HOURS, "спляча", "швидка"))
    return out


def grid_key(lat, lon):
    """Найближча точка сітки погоди (сітка від кута рамки з кроком 0.25°)."""
    W, S = BBOX[0], BBOX[1]
    return (round(S + round((lat - S) / 0.25) * 0.25, 2), round(W + round((lon - W) / 0.25) * 0.25, 2))


def cells(fl, fires, we):
    fl = fl.copy()
    fl["cx"] = np.floor(fl.lon / CELL_DEG).astype(int)
    fl["cy"] = np.floor(fl.lat / CELL_DEG).astype(int)
    fl["day"] = fl.time.dt.floor("D")
    agg = fl.groupby(["cx", "cy", "day"]).agg(n=("lat", "size"), energy=("energy_fj", "sum"),
                                              t_mid=("time", "median"), lat=("lat", "mean"),
                                              lon=("lon", "mean")).reset_index()
    m = fires.dropna(subset=["strike"]).copy()
    m["cx"] = np.floor(m.lon / CELL_DEG).astype(int)
    m["cy"] = np.floor(m.lat / CELL_DEG).astype(int)
    m["day"] = m.strike.dt.floor("D")
    lab = m.groupby(["cx", "cy", "day"]).agg(fire=("kind", "size"),
                                             holdover=("kind", lambda k: (k == "спляча").sum())).reset_index()
    agg = agg.merge(lab, on=["cx", "cy", "day"], how="left").fillna({"fire": 0, "holdover": 0})
    agg["fire"] = (agg.fire > 0).astype(int)
    agg["holdover"] = (agg.holdover > 0).astype(int)

    # погода: дощ під час грози (±3 год), сухість ґрунту до неї, спека й сухе повітря 3 доби після
    we = we.set_index(["glat", "glon"]).sort_index()
    feats = []
    for _, c in agg.iterrows():
        key = grid_key(c.lat, c.lon)
        try:
            g = we.loc[key]
        except KeyError:
            feats.append([np.nan] * 5)
            continue
        t0 = c.t_mid
        storm = g[(g.time >= t0 - pd.Timedelta(hours=3)) & (g.time <= t0 + pd.Timedelta(hours=3))]
        before = g[(g.time >= t0 - pd.Timedelta(hours=24)) & (g.time < t0)]
        after = g[(g.time > t0) & (g.time <= t0 + pd.Timedelta(hours=72))]
        feats.append([storm.precipitation.sum(), before.soil_moisture_0_to_7cm.mean(),
                      after.temperature_2m.max(), after.relative_humidity_2m.min(),
                      after.vapour_pressure_deficit.mean()])
    agg[["rain_storm_mm", "soil_before", "tmax_after", "rhmin_after", "vpd_after"]] = feats
    agg["log_flashes"] = np.log1p(agg.n)
    agg["log_energy"] = np.log1p(agg.energy)
    # рельєф (get_terrain.py): середня висота й перепад висот у клітинці
    ter = pd.read_csv(os.path.join(DATA, "terrain.csv"))
    agg = agg.merge(ter, on=["cx", "cy"], how="left")
    return agg.dropna()


# версія 2: одна мірка сухості повітря (VPD) замість двох майже однакових + рельєф
# v3 (12.11): min air humidity after the strike is back - leave-one-region-out AUC +0.026 fire, +0.019 sleeping
FEATS = ["log_flashes", "log_energy", "rain_storm_mm", "soil_before", "tmax_after", "rhmin_after", "vpd_after", "elev_m", "relief_m"]
NAMES = {"log_flashes": "кількість блискавок", "log_energy": "енергія блискавок",
         "rain_storm_mm": "дощ під час грози", "soil_before": "вологість ґрунту до грози",
         "tmax_after": "спека 3 доби після", "rhmin_after": "вологість повітря після",
         "vpd_after": "сухість повітря (VPD) після",
         "elev_m": "висота над морем", "relief_m": "перепад висот (гори)"}


def model(df, target):
    from sklearn.model_selection import cross_val_score, GroupKFold
    from sklearn.pipeline import make_pipeline
    X, y = df[FEATS].values, df[target].values
    if y.sum() < 5:
        return None, None
    pipe = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000))
    # Чесна перевірка (версія 2): ділимо мапу на квадрати 2°×2° (~200 км), і модель перевіряють на квадратах,
    # яких вона не бачила при навчанні. Випадковий поділ завищує точність: сусідні клітинки майже однакові.
    groups = (df.cx // 20).astype(str) + "_" + (df.cy // 20).astype(str)
    auc = cross_val_score(pipe, X, y, cv=GroupKFold(5), groups=groups, scoring="roc_auc")
    pipe.fit(X, y)
    coef = pd.Series(pipe[-1].coef_[0], index=[NAMES[f] for f in FEATS]).sort_values()
    return auc, coef


def _plt():
    """matplotlib without a window (it only draws into files)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def draw_delays(fires):
    """Histogram: how many days after the strike each fire was found (+ en/uk copies for the site)."""
    plt = _plt()
    d = fires.delay_h.dropna() / 24
    plt.figure(figsize=(7, 4))
    plt.hist(d, bins=np.arange(0, MAX_DELAY_DAYS + 0.5, 0.5), color="#d9480f")
    plt.axvline(HOLDOVER_HOURS / 24, color="k", ls="--")
    plt.xlabel("днів від останнього удару поруч до виявлення пожежі")
    plt.ylabel("пожеж")
    plt.title("Скільки пожежі «спали» після блискавки")
    plt.tight_layout(); plt.savefig(os.path.join(OUT, "delays.png"), dpi=130); plt.close()
    from figures.delays_fig import draw
    draw(fires.delay_h, OUT)


def draw_map(fl, fires):
    """Map: lightning density (blue) and every fire coloured by its kind."""
    plt = _plt()
    from matplotlib.colors import LogNorm
    plt.figure(figsize=(8, 5))
    plt.hist2d(fl.lon, fl.lat, bins=[160, 90], range=[[BBOX[0], BBOX[2]], [BBOX[1], BBOX[3]]], cmap="Blues", norm=LogNorm(), cmin=1)
    col = {"швидка": "#fab005", "спляча": "#e03131", "без удару поруч": "#868e96"}
    for k, g in fires.groupby("kind"):
        plt.scatter(g.lon, g.lat, s=14, c=col[k], label=f"{k} ({len(g)})", edgecolors="k", linewidths=0.3)
    plt.xlim(BBOX[0], BBOX[2]); plt.ylim(BBOX[1], BBOX[3])
    plt.legend(loc="lower left", fontsize=8)
    plt.title(f"Блискавки (синє) і пожежі від них, {REGION_NAME}, {STORM_START:%m.%Y}" if REGION_NAME != "west"
              else "Блискавки (синє) і пожежі від них, захід США, липень 2024")
    plt.tight_layout(); plt.savefig(os.path.join(OUT, "map.png"), dpi=130); plt.close()


def describe_fires(fl, fires):
    """First lines of summary.txt: how many strikes and fires, how long the sleeping ones slept."""
    lines = [f"Блискавок (спалахів GLM) у рамці: {len(fl):,}",
             f"Пожеж від блискавок: {len(fires)}",
             fires.kind.value_counts().to_string()]
    hold = fires[fires.kind == "спляча"]
    if len(hold):
        lines.append(f"Сплячі: медіана затримки {hold.delay_h.median():.0f} год, "
                     f"найдовша {hold.delay_h.max() / 24:.1f} доби")
    return lines


def check_models(df):
    """Quick model of this region alone (cross-validated AUC) + a picture of what raises the risk."""
    plt = _plt()
    lines = [f"\nКлітинок «удари за день» (~10 км): {len(df):,}; з пожежею: {int(df.fire.sum())}, зі сплячою: {int(df.holdover.sum())}"]
    for target, title in [("fire", "будь-яка пожежа"), ("holdover", "спляча пожежа")]:
        auc, coef = model(df, target)
        if auc is None:
            lines.append(f"{title}: замало випадків для моделі")
            continue
        lines.append(f"\nМодель «{title}»: AUC {auc.mean():.2f} ± {auc.std():.2f} (0.5 = вгадування, 1 = ідеал)")
        lines.append(coef.round(2).to_string())
        plt.figure(figsize=(7, 4))
        plt.barh(coef.index, coef.values, color=["#1c7ed6" if v < 0 else "#e03131" for v in coef.values])
        plt.axvline(0, color="k", lw=0.8)
        plt.title(f"Що підвищує (червоне) і знижує (синє) ризик: {title}")
        plt.tight_layout(); plt.savefig(os.path.join(OUT, f"factors_{target}.png"), dpi=130); plt.close()
    return lines


def save_stats(fl, fires, df):
    """Numbers for the website (stats.json): the site reads them, nobody types them by hand."""
    hold = fires[fires.kind == "спляча"]
    json.dump(dict(flashes=int(len(fl)), fires=int(len(fires)), sleeping=int(len(hold)),
                   sleep_median_h=round(float(hold.delay_h.median()), 1) if len(hold) else None,
                   square_days=int(len(df))),
              open(os.path.join(OUT, "stats.json"), "w"), indent=1)


def main():
    os.makedirs(OUT, exist_ok=True)
    fl, fi, we = load()
    fires = match_fires(fl, fi)
    fires.to_csv(os.path.join(OUT, "fires_matched.csv"), index=False)
    draw_delays(fires)
    draw_map(fl, fires)
    df = cells(fl, fires, we)
    df.to_csv(os.path.join(OUT, "cells.csv"), index=False)
    summary = "\n".join(describe_fires(fl, fires) + check_models(df))
    open(os.path.join(OUT, "summary.txt"), "w", encoding="utf-8").write(summary)
    save_stats(fl, fires, df)
    print(summary)


if __name__ == "__main__":
    main()
