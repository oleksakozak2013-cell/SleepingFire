# СВІТ-1, 27.11: Western Canada, July 2023 (record season). Fires (NFDB), lightning (GOES-18), terrain
# right away (no Open-Meteo limit); weather is fetched by daily.sh through catchup.sh canada_2023,
# then a pilot run does analyze + loro_check.
export PYTHONIOENCODING=utf-8 SF_REGION=canada_2023
cd /c/Home/Oleksa/contra/sleeping-fire || exit 1
mkdir -p data_canada_2023 results_canada_2023
python get_fires.py > data_canada_2023_fires.log 2>&1 || exit 2
python get_lightning.py > data_canada_2023_lightning.log 2>&1 || exit 3
python get_terrain.py > data_canada_2023_terrain.log 2>&1 || exit 4
echo ГОТОВО
