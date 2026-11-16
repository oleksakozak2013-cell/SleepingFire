# СВ-АМ2, 16.11: регіон cerrado (FIRMS_REGIONS у config.py) — блискавки GOES-16 і рельєф.
# Пожеж-міток тут нема в базах: їх робить firms_labels.py (СВ-АМ1, потрібен ключ FIRMS від Олекси).
# Погоду докачує daily.sh через catchup.sh cerrado; далі прогін пілота: мітки FIRMS, analyze, train (СВ-АМ3).
export PYTHONIOENCODING=utf-8 SF_REGION=cerrado
cd /c/Home/Oleksa/contra/sleeping-fire || exit 1
mkdir -p data_cerrado results_cerrado
python get_lightning.py > data_cerrado_lightning.log 2>&1 || exit 3
python get_terrain.py > data_cerrado_terrain.log 2>&1 || exit 4
echo ГОТОВО
