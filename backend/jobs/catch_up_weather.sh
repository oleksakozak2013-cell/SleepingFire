#!/bin/bash
# WEATHER FOR NEW REGIONS, A LITTLE EVERY DAY (СВ1б, 12.11)
# The free Open-Meteo gives ~10 thousand weather points a day and a big region needs more,
# so daily.sh calls this AFTER the map update (the map takes its share of the limit first).
# Both weather steps continue where they stopped; a 429 (limit) or a broken connection just
# ends today's run. When the weather and the weather history of a region are complete, it
# writes data/<region>/WEATHER_READY; cells + the leave-one-region-out check come next (pilot).
# Regions go one after another; if one is not finished today, the next ones wait.
# Run: bash backend/jobs/catch_up_weather.sh <region> [<region> ...]
#
# Докачка погоди нового регіону маленькими порціями; коли готово — data/<регіон>/WEATHER_READY.
export PYTHONIOENCODING=utf-8
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT" || exit 1
export PYTHONPATH="$ROOT/backend"   # works even before "pip install -e backend"
mkdir -p logs

finished() {   # the last line of the step's log says "готово" (done)
  grep -q "^готово" <(tail -n 1 "$1")
}

for REG in "${@:-east_us}"; do
  DIR="data/$REG"
  [ -f "$DIR/WEATHER_READY" ] && { echo "$REG: уже готово"; continue; }
  [ -f "$DIR/terrain.csv" ] || { echo "$REG: ще качаються блискавки й рельєф — пропускаю"; continue; }
  export SF_REGION=$REG
  W="logs/${REG}_weather.log"; X="logs/${REG}_weather_history.log"
  timeout 5400 python -m sleeping_fire weather >> "$W" 2>&1
  finished "$W" || { echo "$REG: погода $(grep -E '^ +[0-9]+/' "$W" | tail -1) — далі завтра"; exit 0; }
  timeout 3600 python -m sleeping_fire weather-history >> "$X" 2>&1
  finished "$X" || { echo "$REG: історія погоди $(grep -E '^ +[0-9]+/' "$X" | tail -1) — далі завтра"; exit 0; }
  date -u +%FT%TZ > "$DIR/WEATHER_READY"
  echo "$REG: ГОТОВО — далі cells + перевірка «залиш-один-регіон» (прогін пілота)"
done
