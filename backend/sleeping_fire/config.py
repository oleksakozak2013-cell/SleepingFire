"""SETTINGS - WHICH STORM AND WHERE (English summary for the GENIUS final)
What: one place for all project settings: region box, storm dates, how close and how
  early lightning must be to "cause" a fire, what counts as a sleeping fire, cell size.
  Change a value here and every step uses it. SF_REGION=canada switches the region.
Input: environment variable SF_REGION (west by default)
Output: constants imported by every other script
Run: not run by itself, the other scripts import it

Налаштування: яка гроза і де. Міняєш тут — працює весь проєкт."""
from datetime import datetime, timezone
from sleeping_fire import paths

# Хвиля «сухих» гроз на заході США, липень 2024 (лише Орегон 17.07 — 98 пожеж від блискавок за день).
# Версія 2 (06.11): не один штат, а весь захід — 11 штатів, у кілька разів більше прикладів для моделі.
STATES = ["US-WA", "US-OR", "US-CA", "US-ID", "US-NV", "US-MT", "US-WY", "US-UT", "US-CO", "US-AZ", "US-NM"]
BBOX = (-125.0, 31.0, -102.0, 49.5)          # захід, південь, схід, північ (градуси)
STORM_START = datetime(2024, 7, 15, 18, tzinfo=timezone.utc)
STORM_END = datetime(2024, 7, 26, 0, tzinfo=timezone.utc)
FIRES_FROM = "2024-07-14"                    # шукаємо пожежі з цього дня…
FIRES_TO = "2024-07-31"                      # …до цього

MATCH_KM = 5          # пожежа «від цієї блискавки», якщо удар був ближче за 5 км
MAX_DELAY_DAYS = 12   # і не раніше ніж за 12 днів до того, як пожежу знайшли
HOLDOVER_HOURS = 24   # тліла довше доби → «спляча» пожежа
CELL_DEG = 0.1        # клітинка ~10 км: точніше не можна — піксель GLM сам ~8–10 км

DATA = "data_west"        # region key; the real folder is paths.data_dir() (end of this file)
RESULTS = "results_west"  # region key; the real folder is paths.results_dir()

# Версія 3 (06.11): другий регіон для навчання — Канада (база NFDB, причина «natural»), ті самі дні.
# Запуск будь-якого кроку для Канади: SF_REGION=canada python -m sleeping_fire lightning (і т. д.)
import os as _os
REGION_NAME = _os.environ.get("SF_REGION", "west")
BUCKET = "https://noaa-goes18.s3.amazonaws.com"   # GOES-18 бачить захід; схід 2024 року — GOES-16
FIRES = "wfigs"                                   # база пожеж: wfigs (США) або nfdb (Канада)

# Версія 4 (07.11, «хай всюди вчиться»): усі регіони, де є блискавки GOES і база причин пожеж.
# name: (рамка W,S,E,N; супутник; база пожеж; штати для WFIGS; підпис англійською)
REGIONS = {
    "west": (BBOX, BUCKET, "wfigs", STATES, "Western US (11 states)"),
    "canada": ((-135.0, 49.0, -100.0, 62.0), BUCKET, "nfdb", None, "Western Canada (BC, AB, SK, NT)"),
    "canada_east": ((-100.0, 45.0, -57.0, 62.0), "https://noaa-goes16.s3.amazonaws.com", "nfdb", None,
                    "Eastern Canada (MB, ON, QC)"),
    "east_us": ((-102.0, 24.0, -66.0, 49.5), "https://noaa-goes16.s3.amazonaws.com", "wfigs", None,
                "Eastern US"),
}
# 21.11 (СВ-край-GLM-чесно): GLM sees only up to ~56N (results/glm_coverage.json): Alaska got
# 6 flashes in 10 days and 14 of 14 fires were outside coverage. It is NOT a training region and
# the map must not promise it; kept here only so glm_coverage.py can still measure the edge.
GLM_BLIND = {
    "alaska": ((-170.0, 54.0, -130.0, 71.0), BUCKET, "wfigs", ["US-AK"], "Alaska"),
}
DIRS = {k: ("data_" + k, "results_" + k) for k in list(REGIONS) + list(GLM_BLIND)}


def glm_box(name, box):
    """Map box cut to the part GLM actually sees (flash_lat_min/max from results/glm_coverage.json,
    rounded outward to 0.5 deg). North of ~56N zones are always empty: that is "not seen", not "safe"."""
    import json as _json, math as _m
    f = paths.RESULTS / "glm_coverage.json"
    if not _os.path.exists(f):
        return list(box)
    r = _json.load(open(f, encoding="utf-8")).get(name)
    W, S, E, N = box
    if r and r.get("flash_lat_max") is not None and r.get("box_blind_share", 0) >= 0.1:  # real edge, not a mask
        N = min(N, _m.ceil(r["flash_lat_max"] * 2) / 2)
        S = max(S, _m.floor(r["flash_lat_min"] * 2) / 2)
    return [W, S, E, N]

# Version 6 (16.11, СВ-інший-місяць): the same place in ANOTHER month, so calib.py can test
# "does it hold in another season" (train on July, test on August). Not in REGIONS on purpose:
# the live map must not draw the west twice. name: (base region, storm start, storm end, fires from, to)
SEASONS = {
    "west_aug": ("west", datetime(2024, 8, 15, 18, tzinfo=timezone.utc), datetime(2024, 8, 26, 0, tzinfo=timezone.utc),
                 "2024-08-14", "2024-08-31"),
    # СВІТ-1 (27.11): Western Canada, record 2023 season. NFDB lightning fires peak 03-23.07.2023
    # (~360 a week inside the canada box); GOES-18 was already GOES-West then.
    "canada_2023": ("canada", datetime(2023, 7, 7, 18, tzinfo=timezone.utc), datetime(2023, 7, 18, 0, tzinfo=timezone.utc),
                    "2023-07-06", "2023-07-29"),
    # СВІТ-2 (27.11): Western US, two more July seasons. Windows picked by WFIGS natural-fire counts
    # (11 states): 2021 07-07..18 = 835 fires, 2023 07-19..30 = 578. In 2021 GOES-West was GOES-17,
    # so that season carries its own bucket as an optional 6th element.
    "west_2021": ("west", datetime(2021, 7, 7, 18, tzinfo=timezone.utc), datetime(2021, 7, 18, 0, tzinfo=timezone.utc),
                  "2021-07-06", "2021-07-29", "https://noaa-goes17.s3.amazonaws.com"),
    "west_2023": ("west", datetime(2023, 7, 19, 18, tzinfo=timezone.utc), datetime(2023, 7, 30, 0, tzinfo=timezone.utc),
                  "2023-07-18", "2023-08-10"),
    # СВІТ-24 (29.11): one more storm season for the two regions with the fewest fires (wide AUC
    # intervals). Windows = the busiest 11 days of lightning fires in the cause databases:
    # eastern Canada NFDB 01-11.06.2023 = 436 natural fires (Quebec record start; July 2024 had 179);
    # eastern US WFIGS 04-14.08.2022 = 75 natural fires (July 2024 window had 7).
    "canada_east_2023": ("canada_east", datetime(2023, 6, 1, 18, tzinfo=timezone.utc),
                         datetime(2023, 6, 12, 0, tzinfo=timezone.utc), "2023-05-31", "2023-06-23"),
    "east_us_2022": ("east_us", datetime(2022, 8, 4, 18, tzinfo=timezone.utc), datetime(2022, 8, 15, 0, tzinfo=timezone.utc),
                     "2022-08-03", "2022-08-26"),
    # СВІТ-41 (30.11): August 2020 California "lightning siege" after a record heat wave
    # (dry storms 15-19.08.2020 started hundreds of fires: SCU, LNU, CZU complexes).
    # GOES-West was GOES-17 then, so the season carries its own bucket.
    "west_2020": ("west", datetime(2020, 8, 15, 18, tzinfo=timezone.utc), datetime(2020, 8, 26, 0, tzinfo=timezone.utc),
                  "2020-08-14", "2020-09-06", "https://noaa-goes17.s3.amazonaws.com"),
    # СВІТ-42 (30.11): British Columbia after the June 2021 "heat dome" (Lytton 49.6 C).
    # Busiest 11 days of NFDB lightning fires in the canada box, summer 2021: 30.06-10.07 = 774
    # (BC 934, AB 371, SK 349 over 15.06-30.08); the dome storms of 30.06-01.07 open the window.
    # GOES-West was GOES-17 then.
    "canada_2021": ("canada", datetime(2021, 6, 29, 18, tzinfo=timezone.utc), datetime(2021, 7, 10, 0, tzinfo=timezone.utc),
                    "2021-06-28", "2021-07-21", "https://noaa-goes17.s3.amazonaws.com"),
    # 03.12 (conversation with Oleksa, "train to the max"): the busiest 11 days of WFIGS natural fires
    # in the 11 western states, summers 2022 and 2025 (counted May-Sept by discovery date):
    # 26.07-05.08.2025 = 1090 fires (the most of any year we looked at), 08-18.08.2022 = 825.
    # GOES-West was GOES-17 until January 2023, so 2022 carries its own bucket.
    "west_2025": ("west", datetime(2025, 7, 25, 18, tzinfo=timezone.utc), datetime(2025, 8, 5, 0, tzinfo=timezone.utc),
                  "2025-07-24", "2025-08-16"),
    "west_2022": ("west", datetime(2022, 8, 7, 18, tzinfo=timezone.utc), datetime(2022, 8, 18, 0, tzinfo=timezone.utc),
                  "2022-08-06", "2022-08-29", "https://noaa-goes17.s3.amazonaws.com"),
}

# Version 7 (16.11, СВ-АМ2, "all of the Americas"): regions WITHOUT a cause-of-fire database.
# Labels will come from satellite hotspots (FIRMS, firms_labels.py, СВ-АМ1) - weaker labels,
# so these are NOT in REGIONS: train.py / the map add them only after the leave-one-region-out
# check (СВ-АМ3). GOES-16 (GOES-East, 75.2W) sees all of Central and South America in 2024.
# Each window is the hot dry end of the local fire season, when dry thunderstorms start fires.
# name: (box W,S,E,N; storm start; storm end; fires from; fires to; label in English)
_G16 = "https://noaa-goes16.s3.amazonaws.com"
FIRMS_REGIONS = {
    # Mexico + Central America: end of the dry season, record heat of May 2024
    "mexico_ca": ((-118.0, 7.0, -77.0, 33.0), datetime(2024, 5, 20, 0, tzinfo=timezone.utc),
                  datetime(2024, 5, 31, 0, tzinfo=timezone.utc), "2024-05-19", "2024-06-11",
                  "Mexico and Central America"),
    # Brazil Cerrado: first storms after the dry season (Sept 2024 - record fire year in Brazil)
    "cerrado": ((-60.0, -24.0, -41.0, -2.0), datetime(2024, 9, 15, 0, tzinfo=timezone.utc),
                datetime(2024, 9, 26, 0, tzinfo=timezone.utc), "2024-09-14", "2024-10-07",
                "Brazil Cerrado"),
    # Patagonia (Argentina + Chile): southern summer
    "patagonia": ((-76.0, -55.0, -62.0, -36.0), datetime(2024, 1, 20, 0, tzinfo=timezone.utc),
                  datetime(2024, 1, 31, 0, tzinfo=timezone.utc), "2024-01-19", "2024-02-11",
                  "Patagonia (Argentina, Chile)"),
    # СВІТ-7 (04.12): more of the year, each in its own thunderstorm season. Not trained on
    # until loro_check.py --firms=<name> gives fire AUC >= 0.6 (same rule as mexico_ca).
    # Southern Amazon "arc of deforestation" (Rondonia, Mato Grosso, south Para, Beni):
    # the first storms come back at the end of the record 2024 dry season
    "amazon_dry": ((-70.0, -14.0, -48.0, -3.0), datetime(2024, 10, 1, 0, tzinfo=timezone.utc),
                   datetime(2024, 10, 12, 0, tzinfo=timezone.utc), "2024-09-30", "2024-10-23",
                   "Southern Amazon (dry season end)"),
    # Gran Chaco + Chiquitania (Paraguay, Bolivia, north Argentina): big 2024 fire season
    "chaco": ((-65.0, -27.0, -57.0, -16.0), datetime(2024, 9, 25, 0, tzinfo=timezone.utc),
              datetime(2024, 10, 6, 0, tzinfo=timezone.utc), "2024-09-24", "2024-10-17",
              "Gran Chaco (Paraguay, Bolivia, Argentina)"),
    # Central Andes + central Chile: southern early summer, first dry storms
    "andes_chile": ((-76.0, -38.0, -64.0, -25.0), datetime(2024, 12, 20, 0, tzinfo=timezone.utc),
                    datetime(2024, 12, 31, 0, tzinfo=timezone.utc), "2024-12-19", "2025-01-11",
                    "Central Andes and Chile"),
}
# Great Plains (US) is NOT here: it has WFIGS (a cause database), so it goes in as a SEASON.
# Fires "to" = storm end + 11 days: a hotspot up to 12 days after the strike can still count.
DIRS.update({k: ("data_" + k, "results_" + k) for k in FIRMS_REGIONS})
# Satellite-labelled regions the live model learns on (СВІТ-6, 03.12): only those that passed
# leave-one-region-out (results/loro_firms_mexico_ca.json: Mexico fire AUC 0.797, sleeping 0.799,
# and 10 of 12 old regions a little better for "any fire"). Their labels are weaker (FIRMS truth
# check on the western US: 31% precise), so every cell counts FIRMS_WEIGHT, half a database cell.
# Cerrado 0.569 and Patagonia 0.570 failed (< 0.6) and stay "untested".
TRAIN_FIRMS = ("mexico_ca",)
FIRMS_WEIGHT = 0.5

# Version 8 (17.11, СВ-АМ6, "and something else"): regions OUTSIDE the Americas. GOES does not see
# them, so lightning comes from Meteosat-12 LI (Lightning Imager, product LI-2-LFL, get_li.py,
# needs a free EUMETSAT Data Store key in .eumetsat_key). Labels as in FIRMS_REGIONS (hotspots).
# Same tuple layout as FIRMS_REGIONS. Not in REGIONS: training only after loro_check.py (AUC >= 0.6).
LI_REGIONS = {
    # Spain + Portugal: August 2025 dry thunderstorms (big fires in Castilla y Leon / Galicia,
    # several started by lightning - CHECK against the ICNF / EGIF cause databases, WORLD.md step 6)
    "iberia": ((-10.0, 36.0, 4.0, 44.0), datetime(2025, 8, 5, 0, tzinfo=timezone.utc),
               datetime(2025, 8, 16, 0, tzinfo=timezone.utc), "2025-08-04", "2025-08-27",
               "Spain and Portugal"),
}
DIRS.update({k: ("data_" + k, "results_" + k) for k in LI_REGIONS})

if REGION_NAME in FIRMS_REGIONS:
    BBOX, STORM_START, STORM_END, FIRES_FROM, FIRES_TO, _ = FIRMS_REGIONS[REGION_NAME]
    BUCKET, FIRES, STATES = _G16, "firms", None
    DATA, RESULTS = DIRS[REGION_NAME]
elif REGION_NAME in LI_REGIONS:
    BBOX, STORM_START, STORM_END, FIRES_FROM, FIRES_TO, _ = LI_REGIONS[REGION_NAME]
    BUCKET, FIRES, STATES = None, "firms", None   # no GOES bucket: lightning from get_li.py
    DATA, RESULTS = DIRS[REGION_NAME]
elif REGION_NAME in SEASONS:
    _base, STORM_START, STORM_END, FIRES_FROM, FIRES_TO, *_bucket = SEASONS[REGION_NAME]
    BBOX, BUCKET, FIRES, STATES, _ = REGIONS[_base]
    BUCKET = _bucket[0] if _bucket else BUCKET
    DATA, RESULTS = "data_" + REGION_NAME, "results_" + REGION_NAME
elif REGION_NAME != "west":
    BBOX, BUCKET, FIRES, STATES, _ = {**REGIONS, **GLM_BLIND}[REGION_NAME]
    DATA, RESULTS = DIRS[REGION_NAME]

# From here on DATA and RESULTS are real folders: data/<region>/ and results/regions/<region>/
DATA, RESULTS = str(paths.data_dir(DATA)), str(paths.results_dir(RESULTS))

# Canada mask (12.11). The canada_east box (-100..-57, 45..62) also covers US land south of the
# Great Lakes, but its fire base (NFDB) is Canadian only -> US cells would always be "no fire"
# and teach the model wrong. Rough border polygon (same as get_lightning.py uses for east_us):
# south of 52N and west of 60W it is the polygon, north of 52N or east of 60W is all Canada.
_CANADA_SOUTH = [(-102, 49.0), (-95.15, 49.0), (-95.15, 49.38), (-94.8, 48.7), (-93.2, 48.6), (-90.8, 48.2),
                 (-89.6, 48.0), (-88.4, 48.3), (-84.8, 46.9), (-84.1, 46.5), (-83.6, 46.1), (-82.4, 45.3),
                 (-82.4, 43.0), (-82.55, 42.55), (-82.95, 42.35), (-83.1, 41.95), (-81.3, 42.6), (-79.0, 42.85),
                 (-79.0, 43.3), (-76.4, 43.6), (-76.3, 44.2), (-75.3, 44.8), (-74.7, 45.0), (-71.5, 45.0),
                 (-71.1, 45.3), (-70.3, 45.9), (-70.0, 46.7), (-69.2, 47.45), (-68.3, 47.35), (-67.8, 47.05),
                 (-67.8, 45.7), (-67.4, 45.6), (-67.0, 44.8), (-66.0, 44.6), (-60, 44.6), (-60, 52), (-102, 52)]


def in_canada(lon, lat):
    """True where (lon, lat) is in Canada (rough border). Works on numpy arrays."""
    import numpy as np
    from matplotlib.path import Path
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    return (lat >= 52) | (lon >= -60) | Path(_CANADA_SOUTH).contains_points(np.c_[lon, lat])


# Calibration groups (СВІТ-35, 30.11). One Platt pair for the whole world made the east US
# look ~70x too risky and the west half as risky as it is (calib_bins.json, 29.11), so the
# east (east US + east Canada) and the west (everything else) each get their own pair.
EAST_REGIONS = {"results_east_us", "results_canada_east"}


def group_of(d):
    """Calibration group of a training region folder name: "east" or "west"."""
    return "east" if any(e in str(d) for e in EAST_REGIONS) else "west"


def calib_group(lat, lon):
    """Calibration group of a place: the east_us / canada_east boxes are "east" (west US ends
    at 102W, west Canada at 100W); everything else in the world counts as "west"."""
    edge = -100.0 if lat >= 49.0 else -102.0
    return "east" if edge <= lon <= -57.0 and 24.0 <= lat <= 62.0 else "west"


def train_region(lat, lon):
    """Short name of the training region a place lies in ("west", "canada", ...) or None.
    Boxes touch at the border (49-49.5N, 45-49.5N): there the country decides."""
    hits = [k for k, v in REGIONS.items() if v[0][0] <= lon <= v[0][2] and v[0][1] <= lat <= v[0][3]]
    if len(hits) > 1:
        ca = bool(in_canada([lon], [lat])[0])
        hits = [k for k in hits if k.startswith("canada") == ca] or hits
    return hits[0] if hits else None


def keep_own_country(d, df):
    """Drop cells outside the country whose fire base the region uses (only canada_east needs it)."""
    if "canada_east" in str(d):   # also its extra seasons (canada_east_2023)
        df = df[in_canada(df["lon"].values, df["lat"].values)]
    return df
