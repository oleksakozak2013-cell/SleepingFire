#!/bin/bash
# DOWNLOAD THE WORLD FOREST MAP (Copernicus Land Cover 100 m, 2019, Zenodo, no login), in the background,
# then make it coarse (0.5 degree) and recount world coverage with forests.
# Run: nohup bash backend/jobs/download_forest.sh > logs/forest_download.log 2>&1 &
#
# Скачати мапу лісів світу (1,7 ГБ), огрубити до 0,5° і перерахувати покриття з лісами.
export PYTHONIOENCODING=utf-8
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT" || exit 1
export PYTHONPATH="$ROOT/backend"
mkdir -p logs cache/landcover
F=PROBAV_LC100_global_v3.0.1_2019-nrt_Discrete-Classification-map_EPSG-4326.tif
URL="https://zenodo.org/api/records/3939050/files/$F/content"
SIZE=1713000000   # about 1.7 GB; -C - resumes a broken download
for try in 1 2 3 4 5; do
  curl -sS -L -C - --retry 3 -o "cache/landcover/$F" "$URL" && break
  echo "спроба $try не вдалась, чекаю 60 с"; sleep 60
done
HAVE=$(stat -c %s "cache/landcover/$F" 2>/dev/null || echo 0)
[ "$HAVE" -ge "$SIZE" ] || { echo "файл неповний: $HAVE байт"; exit 2; }
echo "скачано $HAVE байт $(date -u +%FT%TZ)"
python backend/research/forest_grid.py || exit 3
python backend/research/world_coverage.py || exit 4
echo "ГОТОВО $(date -u +%FT%TZ)"
