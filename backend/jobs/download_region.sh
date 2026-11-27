#!/bin/bash
# DOWNLOAD A NEW REGION (fires, lightning, terrain), in the background
# Replaces the old night_<region>.sh scripts: one script, the region is its argument.
# The weather comes later, a little every day (catch_up_weather.sh, called by daily.sh),
# because the free weather service has a daily limit.
# Regions and storm dates: backend/sleeping_fire/config.py (REGIONS, SEASONS, FIRMS_REGIONS, LI_REGIONS).
# Run: nohup bash backend/jobs/download_region.sh west_2023 > logs/west_2023_download.log 2>&1 &
#
# Скачати новий регіон: пожежі, блискавки, рельєф. Погоду потім докачує daily.sh.
export PYTHONIOENCODING=utf-8
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT" || exit 1
export PYTHONPATH="$ROOT/backend"   # works even before "pip install -e backend"
REG=${1:?"назви регіон, напр.: bash backend/jobs/download_region.sh west_2023"}
export SF_REGION=$REG
mkdir -p logs "data/$REG" "results/regions/$REG"
SF="python -m sleeping_fire"

# which fire database this region has: wfigs (USA), nfdb (Canada) or none (satellite labels later)
FIRES=$(python -c "from sleeping_fire import config; print(config.FIRES)")
case "$FIRES" in
  wfigs) $SF fires-usa    > "logs/${REG}_fires.log" 2>&1 || exit 2 ;;
  nfdb)  $SF fires-canada > "logs/${REG}_fires.log" 2>&1 || exit 2 ;;
  *)     echo "$REG: бази пожеж нема — мітки потім із супутника (fires-satellite)" ;;
esac
if [ "$(python -c "from sleeping_fire import config; print(config.BUCKET is None)")" = "True" ]; then
  $SF lightning-meteosat > "logs/${REG}_lightning.log" 2>&1 || exit 3   # outside the Americas
else
  $SF lightning > "logs/${REG}_lightning.log" 2>&1 || exit 3
fi
$SF terrain > "logs/${REG}_terrain.log" 2>&1 || exit 4
echo ГОТОВО
