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
if REGION_NAME == "canada":
    BBOX = (-135.0, 49.0, -100.0, 62.0)   # BC, Альберта, Саскачеван, південь Північно-Західних територій
    DATA = "data_canada"
    RESULTS = "results_canada"

