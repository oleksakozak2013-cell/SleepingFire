# СВ1б, 09.11: четвертий регіон — схід США (GOES-16, WFIGS; Канада відрізана маскою в get_lightning). Аляску GLM не бачить — 240 з 246 годин без жодного спалаху. Блискавки й рельєф — одразу,
# погода — після 00:00 UTC (денний ліміт Open-Meteo), далі навчання, прогноз і сайт.
export PYTHONIOENCODING=utf-8 SF_REGION=east_us
python get_fires.py > data_east_us_fires.log 2>&1 || exit 1
python get_lightning.py > data_east_us_lightning.log 2>&1 || exit 2
python get_terrain.py > data_east_us_terrain.log 2>&1 || exit 3
while [ "$(date -u +%H)" != "00" ]; do sleep 120; done
sleep 600
python get_weather.py > data_east_us_weather.log 2>&1 || exit 4
python get_weather_extra.py > data_east_us_extra.log 2>&1 || exit 5
python analyze.py > results_east_us_run.log 2>&1 || exit 6
unset SF_REGION
python train.py > train_v5.log 2>&1 || exit 7
python predict.py > live_run5.log 2>&1 || exit 8
python zones.py --live > zones_v5.log 2>&1 || exit 9
python build_site.py > build_v5.log 2>&1 || exit 10
echo ГОТОВО
