# СВ-інший-місяць, 16.11: той самий захід США, але серпень 2024 (15–26.08) — щоб calib.py перевірив
# «чи тримається в інший сезон». Пожежі, блискавки, рельєф — одразу (без ліміту Open-Meteo);
# погоду докачує daily.sh через catchup.sh west_aug, потім прогін пілота: analyze + calib.
export PYTHONIOENCODING=utf-8 SF_REGION=west_aug
cd /c/Home/Oleksa/contra/sleeping-fire || exit 1
mkdir -p data_west_aug results_west_aug
python get_fires.py > data_west_aug_fires.log 2>&1 || exit 2
python get_lightning.py > data_west_aug_lightning.log 2>&1 || exit 3
python get_terrain.py > data_west_aug_terrain.log 2>&1 || exit 4
echo ГОТОВО
