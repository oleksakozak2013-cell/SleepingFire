# СВ1б, 08.11: продовження після 429 Open-Meteo (денний ліміт) на кроці додаткової погоди.
export PYTHONIOENCODING=utf-8 SF_REGION=canada_east
while [ "$(date -u +%H)" != "00" ]; do sleep 120; done
sleep 600
python get_weather_extra.py > data_canada_east_extra2.log 2>&1 || exit 5
python analyze.py > results_canada_east_run.log 2>&1 || exit 6
unset SF_REGION
python train.py > train_v4.log 2>&1 || exit 7
python predict.py > live_run4.log 2>&1 || exit 8
python zones.py --live > zones_v4.log 2>&1 || exit 9
python build_site.py > build_v4.log 2>&1 || exit 10
echo ГОТОВО
