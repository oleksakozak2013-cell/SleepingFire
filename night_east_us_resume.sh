# СВ1б, 11.11: продовження сходу США — перший запуск 09.11 помер, чекаючи 00 UTC (машина спала/перезапуск). Пожежі, блискавки й рельєф уже є.
export PYTHONIOENCODING=utf-8 SF_REGION=east_us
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
