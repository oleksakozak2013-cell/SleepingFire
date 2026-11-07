"""Налаштування: яка гроза і де. Міняєш тут — працює весь проєкт."""
from datetime import datetime, timezone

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

DATA = "data_west"    # перша версія (лише Орегон) лишилась у data/
RESULTS = "results_west"  # результати першої версії — у results/

# Версія 3 (06.11): другий регіон для навчання — Канада (база NFDB, причина «natural»), ті самі дні.
# Запуск будь-якого кроку для Канади: SF_REGION=canada python get_lightning.py (і т. д.)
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
    "alaska": ((-170.0, 54.0, -130.0, 71.0), BUCKET, "wfigs", ["US-AK"], "Alaska"),
    "east_us": ((-102.0, 24.0, -66.0, 49.5), "https://noaa-goes16.s3.amazonaws.com", "wfigs", None,
                "Eastern US"),
}
DIRS = {k: ("data_" + k, "results_" + k) for k in REGIONS}
if REGION_NAME != "west":
    BBOX, BUCKET, FIRES, STATES, _ = REGIONS[REGION_NAME]
    DATA, RESULTS = DIRS[REGION_NAME]

