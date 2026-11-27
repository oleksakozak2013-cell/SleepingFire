#!/bin/bash
# Щоденне оновлення мапи Sleeping Fire (Олекса 09.11: «воно має оновлюватися автоматично»).
# Свіжі пожежі NASA, блискавки → прогноз → зони → сайт → git. Потім копія на picardoapp.com/sleeping-fire/;
# сам домен викладає ship.js site — лише якщо минуло 2 дні від минулої викладки (кредити Netlify).
# Запуск: bash daily.sh   (задача sleeping-fire-daily раз на день; артефакт claude.ai оновлює вона ж)
export PYTHONIOENCODING=utf-8
cd /c/Home/Oleksa/contra/sleeping-fire || exit 1
python get_firms.py > daily_firms.log 2>&1 || echo "FIRMS не вдалося (лишаю вчорашні)"
python predict.py > daily_predict.log 2>&1 || { echo "ПОМИЛКА predict"; tail -5 daily_predict.log; exit 2; }
python zones.py --live > daily_zones.log 2>&1 || { echo "ПОМИЛКА zones"; tail -5 daily_zones.log; exit 3; }
python kb_build.py > daily_kb.log 2>&1 || echo "kb_build не вдалося (лишаю вчорашню базу знань)"
python build_site.py > daily_build.log 2>&1 || { echo "ПОМИЛКА build_site"; tail -5 daily_build.log; exit 4; }
# check_all: компіляція всіх .py + test_predict + test_site_numbers (числа сайту = stats.json/calibration.json)
python check_all.py > daily_check.log 2>&1 || { echo "ПОМИЛКА check_all — сайт НЕ викладаю"; tail -6 daily_check.log; exit 5; }
tail -4 daily_zones.log | head -1
grep -m1 "caught live" daily_build.log
git add -A site predict.py model.json build_site.py get_firms.py cities.py daily.sh >/dev/null 2>&1
git commit -qm "Наживо оновлено $(date -u +'%d.%m %H:%M') UTC (daily.sh)" && echo "sleeping-fire: закомічено"

DST=/c/Home/Oleksa/picardo-web/sleeping-fire
cp site/web/index.html site/web/map.html site/web/about.html site/web/settings.html "$DST"/
cd /c/Home/Oleksa/picardo-web
git add sleeping-fire
git -c user.name="Oleksa Kozak" -c user.email="oleksa.kozak2013@gmail.com" commit -qm "Sleeping Fire: свіжі дані $(date -u +'%d.%m')" && echo "picardo-web: закомічено"
cd /c/Home/Oleksa/AndroidStudio/AImentor
node autopilot/tools/ship.js site 2>&1 | tail -4
# СВ1б, СВ-інший-місяць: докачка погоди нового регіону/місяця — окремим процесом у фоні (довга, а мапа вже готова)
cd /c/Home/Oleksa/contra/sleeping-fire && nohup bash -c 'bash catchup.sh patagonia > catchup_patagonia.log 2>&1; [ -f CATCHUP_patagonia_READY ] && bash catchup.sh cerrado > catchup_cerrado.log 2>&1; [ -f CATCHUP_cerrado_READY ] && bash catchup.sh mexico_ca > catchup_mexico_ca.log 2>&1; [ -f CATCHUP_mexico_ca_READY ] && bash catchup.sh west_aug > catchup_west_aug.log 2>&1; [ -f CATCHUP_west_aug_READY ] && [ -f data_canada_2023/terrain.csv ] && bash catchup.sh canada_2023 > catchup_canada_2023.log 2>&1; [ -f data_west_2021/terrain.csv ] && bash catchup.sh west_2021 > catchup_west_2021.log 2>&1; [ -f data_west_2023/terrain.csv ] && bash catchup.sh west_2023 > catchup_west_2023.log 2>&1' > /dev/null 2>&1 &
# СВ-АМ2: регіони по черзі (ліміт Open-Meteo спільний) — наступний лише коли попередній готовий.
# 17.11: від меншого до більшого (точок погоди: patagonia 1181, cerrado 3874, mexico_ca 9323, west_aug 5061 — останнім, бо ціль «вся Америка»)
echo "докачку patagonia → cerrado → mexico_ca → west_aug → canada_2023 → west_2021 → west_2023 запущено у фоні (catchup_*.log)"
echo ГОТОВО
