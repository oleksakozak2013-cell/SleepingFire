# СВ1б, 07.11: третій регіон — схід Канади (GOES-16, NFDB). Блискавки й рельєф — одразу,
# погода — після 00:00 UTC (денний ліміт Open-Meteo), далі навчання, прогноз і сайт.
export PYTHONIOENCODING=utf-8 SF_REGION=canada_east
python get_fires.py > data_canada_east_fires.log 2>&1 || exit 1
python get_lightning.py > data_canada_east_lightning.log 2>&1 || exit 2
python get_terrain.py > data_canada_east_terrain.log 2>&1 || exit 3
while [ "$(date -u +%H)" != "00" ]; do sleep 120; done
sleep 600
python get_weather.py > data_canada_east_weather.log 2>&1 || exit 4
python get_weather_extra.py > data_canada_east_extra.log 2>&1 || exit 5
python analyze.py > results_canada_east_run.log 2>&1 || exit 6
unset SF_REGION
python train.py > train_v4.log 2>&1 || exit 7
python predict.py > live_run4.log 2>&1 || exit 8
python zones.py --live > zones_v4.log 2>&1 || exit 9
python build_site.py > build_v4.log 2>&1 || exit 10
echo ГОТОВО
