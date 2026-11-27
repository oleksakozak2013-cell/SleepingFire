# Ніч 06→07.11: ліміт Open-Meteo поновлюється о 00:00 UTC — тоді погода Канади, навчання, живий прогноз
while [ "$(date -u +%H)" != "00" ]; do sleep 120; done
sleep 600
export PYTHONIOENCODING=utf-8
SF_REGION=canada python get_weather.py > data_canada_weather.log 2>&1 || exit 1
SF_REGION=canada python analyze.py > results_canada_run.log 2>&1 || exit 2
python train.py > train_v3.log 2>&1 || exit 3
python predict.py > live_run3.log 2>&1 || exit 4
python zones.py --live > zones_v3.log 2>&1 || exit 5
python build_site.py > build_v3.log 2>&1 || exit 6
tail -3 train_v3.log; grep -c . results_canada/cells.csv; tail -1 zones_v3.log
