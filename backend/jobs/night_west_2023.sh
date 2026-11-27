# СВІТ-2, 27.11: Western US, July 2023 (more holdover-fire examples). Fires (WFIGS), lightning (GOES-West),
# terrain right away; weather is fetched by daily.sh through catchup.sh west_2023, then a pilot run
# does analyze + loro_check.
export PYTHONIOENCODING=utf-8 SF_REGION=west_2023
cd /c/Home/Oleksa/contra/sleeping-fire || exit 1
mkdir -p data_west_2023 results_west_2023
python get_fires.py > data_west_2023_fires.log 2>&1 || exit 2
python get_lightning.py > data_west_2023_lightning.log 2>&1 || exit 3
python get_terrain.py > data_west_2023_terrain.log 2>&1 || exit 4
echo ГОТОВО
