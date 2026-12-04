#!/bin/bash
# DAILY UPDATE OF THE MAP (Olexa 09.11: "it has to update by itself")
# Fresh NASA fires + lightning of the last 24 h -> forecast -> zones -> website -> checks -> git.
# Then a copy goes to picardoapp.com/sleeping-fire/ (ship.js publishes the domain at most every
# 2 days, Netlify credits). At the end the weather of new regions keeps downloading in the background.
# Run: bash backend/jobs/daily.sh   (the scheduled task sleeping-fire-daily, once a day)
#
# Щоденне оновлення мапи: пожежі NASA, блискавки → прогноз → зони → сайт → перевірки → git.
export PYTHONIOENCODING=utf-8
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT" || exit 1
export PYTHONPATH="$ROOT/backend"   # works even before "pip install -e backend"
mkdir -p logs
SF="python -m sleeping_fire"

$SF fires-live > logs/daily_firms.log 2>&1   || echo "FIRMS не вдалося (лишаю вчорашні)"
$SF predict    > logs/daily_predict.log 2>&1 || { echo "ПОМИЛКА predict"; tail -5 logs/daily_predict.log; exit 2; }
$SF zones --live > logs/daily_zones.log 2>&1 || { echo "ПОМИЛКА zones"; tail -5 logs/daily_zones.log; exit 3; }
$SF knowledge  > logs/daily_kb.log 2>&1      || echo "knowledge не вдалося (лишаю вчорашню базу знань)"
$SF site       > logs/daily_build.log 2>&1   || { echo "ПОМИЛКА site"; tail -5 logs/daily_build.log; exit 4; }
# all checks (code compiles, model is sane, numbers on the site = result files) - else nothing is published
python backend/tests/check_all.py > logs/daily_check.log 2>&1 || { echo "ПОМИЛКА check_all — сайт НЕ викладаю"; tail -6 logs/daily_check.log; exit 5; }
tail -4 logs/daily_zones.log | head -1
grep -m1 "caught live" logs/daily_build.log

# only what this job made: the forecast, the map data and the finished pages
git add -A frontend/dist frontend/data results/forecast >/dev/null 2>&1
git commit -qm "Наживо оновлено $(date -u +'%d.%m %H:%M') UTC (daily.sh)" && echo "sleeping-fire: закомічено"

DST=/c/Home/Oleksa/picardo-web/sleeping-fire
cp frontend/dist/index.html frontend/dist/map.html frontend/dist/about.html frontend/dist/settings.html "$DST"/
cd /c/Home/Oleksa/picardo-web
git add sleeping-fire
git -c user.name="Oleksa Kozak" -c user.email="oleksa.kozak2013@gmail.com" commit -qm "Sleeping Fire: свіжі дані $(date -u +'%d.%m')" && echo "picardo-web: закомічено"
cd /c/Home/Oleksa/AndroidStudio/AImentor
node autopilot/tools/ship.js site 2>&1 | tail -4

# Weather of new regions / months: a separate background process (long, and the map is ready).
# One region after another (the free Open-Meteo limit is shared), smallest first
# (weather points: patagonia 1181, cerrado 3874, mexico_ca 9323, west_aug 5061).
cd "$ROOT"
REGIONS="patagonia cerrado mexico_ca west_aug canada_2023 west_2021 west_2023 canada_east_2023 east_us_2022 west_2020 canada_2021 west_2025 west_2022 andes_chile chaco amazon_dry"
nohup bash backend/jobs/catch_up_weather.sh $REGIONS > logs/catch_up_weather.log 2>&1 &
echo "докачку погоди ($REGIONS) запущено у фоні (logs/catch_up_weather.log)"
echo ГОТОВО
