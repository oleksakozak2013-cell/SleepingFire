#!/bin/bash
# Докачка погоди для нового регіону маленькими порціями (СВ1б, 12.11).
# Схід США — 12 422 точки погоди, а безплатний Open-Meteo дає ~2 тис. на добу, тож за одну ніч не влазить.
# Кличе daily.sh ПІСЛЯ оновлення мапи (мапа важливіша й бере свою частку ліміту першою).
# Обидва скрипти погоди продовжують з місця, де спинились; 429 чи обрив — просто вихід до завтра.
# Коли погода й «екстра» готові — пише CATCHUP_<регіон>_READY; навчання й перевірку AUC робить прогін пілота.
export PYTHONIOENCODING=utf-8
cd /c/Home/Oleksa/contra/sleeping-fire || exit 1
REG=${1:-east_us}
[ -f "CATCHUP_${REG}_READY" ] && { echo "докачка $REG: уже готово"; exit 0; }
export SF_REGION=$REG
timeout 5400 python get_weather.py >> "data_${REG}_weather.log" 2>&1
grep -q "^готово" <(tail -n 1 "data_${REG}_weather.log") || { echo "докачка $REG: погода $(grep -E '^ +[0-9]+/' data_${REG}_weather.log | tail -1)"; exit 0; }
timeout 3600 python get_weather_extra.py >> "data_${REG}_extra.log" 2>&1
grep -q "^готово" <(tail -n 1 "data_${REG}_extra.log") || { echo "докачка $REG: екстра $(grep -E '^ +[0-9]+/' data_${REG}_extra.log | tail -1)"; exit 0; }
date -u +%FT%TZ > "CATCHUP_${REG}_READY"
echo "докачка $REG: ГОТОВО — далі analyze + train (прогін пілота)"
