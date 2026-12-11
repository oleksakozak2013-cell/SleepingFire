# Code map — Sleeping Fire

One line per file. The project has two halves:
- **backend/** — Python: downloads the data, trains the model, makes the forecast;
- **frontend/** — the website: HTML, CSS and JavaScript.

Every step of the pipeline runs with one command, `python -m sleeping_fire <step>`
(`backend/sleeping_fire/__main__.py` lists them all). Every Python file starts with an
English docstring: what it does, what goes in, what comes out, how to run it.
Where each file and folder lives is written once, in `backend/sleeping_fire/paths.py`.
Check that everything works: `python backend/tests/check_all.py`.

## One strike, from the sky to the map

What happens to a single lightning strike, one line per step: the file, the function
that does it, and what it does (`backend/tests/test_code_map.py` fails if a file or a
function named here does not exist).

<!-- chain -->
| Step | File | Function | What it does |
|---|---|---|---|
| Lightning | `backend/sleeping_fire/sources/lightning.py` | `flashes` | Reads the strikes of one hour from the satellite files (time, place). |
| Cell | `backend/sleeping_fire/cells.py` | `grid_key` | Puts every strike into its small square of the map. |
| Fire label | `backend/sleeping_fire/cells.py` | `cells` | For every struck square: did a fire start there later, and how many days later. |
| Weather | `backend/sleeping_fire/model/predict.py` | `cell_features` | Adds heat, dryness, rain, wind, soil and ground to the square. |
| Model | `backend/sleeping_fire/model/train.py` | `fit` | Learns which weather and ground make a strike start a fire. |
| Mountain branch | `backend/sleeping_fire/model/mountain.py` | `blended_z` | In the western mountains mixes in a model trained only on mountain squares. |
| Calibration | `backend/sleeping_fire/model/calibrate.py` | `platt` | Turns the model's score into an honest percentage. |
| Risk of a square | `backend/sleeping_fire/model/predict.py` | `prob` | Gives today's struck square its chance of a fire, now and sleeping. |
| Zone | `backend/sleeping_fire/map/zones.py` | `build` | Joins risky squares into smooth x2 / x4 zones. |
| Map | `backend/sleeping_fire/site/build.py` | `main` | Writes the website pages with the zones, the storm player and the helper. |
<!-- /chain -->

## The whole path in one picture

Data → cells → model → calibration → zones → map. One sentence per stage; the commands
under it are the steps of `python -m sleeping_fire` in the order they run
(`backend/tests/test_code_map.py` fails if a step is missing here).

<!-- flow -->
```
1. DATA         Download what happened: lightning strikes, lightning fires, weather, ground.
                python -m sleeping_fire lightning | lightning-meteosat
                python -m sleeping_fire fires-usa | fires-canada | fires-inpe | fires-satellite
                python -m sleeping_fire weather | weather-history | terrain | forest | land
      ↓
2. CELLS        Cut the map into small squares; for every struck square: did it burn, how late?
                python -m sleeping_fire cells
      ↓
3. MODEL        Learn from all regions which weather and ground make a strike start a fire.
                python -m sleeping_fire train | base-rate
      ↓
4. CALIBRATION  Turn the model's score into an honest percentage and measure AUC.
                python -m sleeping_fire calibrate
      ↓
5. ZONES        Score today's strikes and join risky cells into smooth x2 / x4 zones.
                python -m sleeping_fire fires-live | predict | zones
      ↓
6. MAP          Build the website: the map, the storm player and the facts for the helper.
                python -m sleeping_fire timeline | knowledge | site
```
<!-- /flow -->

## 0. Steps — what a person sees after each one

Every step from `backend/sleeping_fire/__main__.py`, with what appears on screen or on disk
(`backend/tests/test_code_map.py` fails if a step has no line here).

| Command | What you see |
|---|---|
| `python -m sleeping_fire lightning` | A file of lightning strikes appears in `data/<region>/`; the console prints how many flashes per day. |
| `python -m sleeping_fire lightning-meteosat` | Same file for Europe/Africa; without `.eumetsat_key` it says the key is missing and stops. |
| `python -m sleeping_fire fires-usa` | A table of US lightning fires (place, start time) in `data/<region>/`; the console prints the count. |
| `python -m sleeping_fire fires-canada` | The same table for Canadian lightning fires. |
| `python -m sleeping_fire fires-inpe` | A table of South American satellite hot spots in `data/<region>/`. |
| `python -m sleeping_fire fires-satellite` | Fire labels made from hot spots, for regions with no fire database. |
| `python -m sleeping_fire weather` | Weather and soil moisture next to every strike cell; progress lines in the console (slow, free API limit). |
| `python -m sleeping_fire weather-history` | How many dry days came before the storm and how windy it was after, per cell. |
| `python -m sleeping_fire terrain` | Height and slope of every cell in `data/<region>/`. |
| `python -m sleeping_fire cells` | `results/regions/<region>/cells.csv`: one row per struck cell — did it burn, and how many days later. |
| `python -m sleeping_fire train` | `backend/trained/model.json`, plus a printed table of the model's weights (which feature raises the risk). |
| `python -m sleeping_fire calibrate` | `results/calibration.json`; the console prints AUC with its 95 % range for "any fire" and "sleeping fire". |
| `python -m sleeping_fire base-rate` | `backend/trained/own_base.json`: how often a struck cell burns in each region. |
| `python -m sleeping_fire fires-live` | Today's burning fires from NASA FIRMS (needs `.firms_key`), later drawn as "caught live" on the map. |
| `python -m sleeping_fire predict` | `results/forecast/risk.json`: a risk percentage and "why high here" for every struck cell. |
| `python -m sleeping_fire zones` | Smooth red/orange risk zones (×2 / ×4) in `frontend/data/` — the coloured patches on the map page. |
| `python -m sleeping_fire timeline` | The hour-by-hour storm player under the map (play button, flashes appear hour by hour). |
| `python -m sleeping_fire knowledge` | `frontend/data/kb.json`: facts the future "Ask Sleeping Fire" helper will answer from. |
| `python -m sleeping_fire site` | The finished website in `frontend/dist/` — open `index.html` in a browser to see the home page and map. |
| `python -m sleeping_fire land` | Sea cells disappear from the forecast files, so no zone is drawn over water. |
| `python -m sleeping_fire forest` | `data/common/forest_01.npz`: share of forest, grass and rainforest in every 0.1° cell of the world. |

## 1. Pipeline (data → model → map) — backend/sleeping_fire/

Read top to bottom: this is the order the pipeline runs.

| Step | File | What it does |
|---|---|---|
| — | `backend/sleeping_fire/__main__.py` | One command for every step: `python -m sleeping_fire <step>`. |
| — | `backend/sleeping_fire/paths.py` | Where every file lives: `data/`, `results/`, `backend/trained/`, `frontend/`. |
| 0 | `backend/sleeping_fire/config.py` | Settings: which storm, which region, which dates. Every other file reads it. |
| 1 | `backend/sleeping_fire/sources/lightning.py` | Downloads lightning strikes from the GOES GLM satellite sensor (the Americas). |
| 1b | `backend/sleeping_fire/sources/lightning_meteosat.py` | Same for Europe/Africa from the Meteosat Lightning Imager (outside the Americas). |
| 2 | `backend/sleeping_fire/sources/fires_usa.py` | Downloads USA wildfires whose cause is lightning (WFIGS), with start time. |
| 2b | `backend/sleeping_fire/sources/fires_canada.py` | Same for Canada (CNFDB). |
| 2c | `backend/sleeping_fire/sources/fires_satellite.py` | Fire labels from satellite hot spots (FIRMS) where no fire database exists. |
| 2d | `backend/sleeping_fire/sources/fires_inpe.py` | Open South America hot spots (INPE Queimadas, VIIRS, no key) in FIRMS columns, for Cerrado and Patagonia labels. |
| 3 | `backend/sleeping_fire/sources/weather.py` | Weather and soil dryness for every strike cell (Open-Meteo). |
| 3b | `backend/sleeping_fire/sources/weather_history.py` | Longer weather history before the strike (how dry the weeks were). |
| 3c | `backend/sleeping_fire/sources/terrain.py` | Height and slope of every cell. |
| 3d | `backend/sleeping_fire/sources/drought30.py` | Rain and soil moisture in the 30 days before the storm (rain30_mm, soil30) from data/<r>/drought30.csv (СВІТ-91). |
| 3d | `backend/sleeping_fire/geo/land.py` | Land mask: the sea does not burn, sea cells are dropped. |
| 0c | `backend/sleeping_fire/geo/forest.py` | What grows in every 0.1° cell: share of forest, grass and tropical rainforest from the Copernicus 100 m land cover map (`python -m sleeping_fire forest` → `data/common/forest_01.npz`). |
| 4 | `backend/sleeping_fire/cells.py` | Matches fires to strikes → `results/regions/<region>/cells.csv` (one row per cell, "did it burn, how late"). |
| 5 | `backend/sleeping_fire/model/train.py` | Trains the logistic regression for "any fire" and "sleeping fire" on the 4 base regions plus every extra season with cells (`load_seasons`, СВІТ-65) → `backend/trained/model.json`. |
| 5m | `backend/sleeping_fire/model/mountain.py` | СВІТ-85 mountain branch: in the western mountains (lon ≤ −110, ≥ 1500 m) the sleeping-fire order = 1/4 mountain-only model + 3/4 usual order, through quantile tables, so the calibration stays honest. Built by train.py, used by predict.py. |
| 5b | `backend/sleeping_fire/model/calibrate.py` | Checks and fixes the percentages (calibration), AUC with 95% bootstrap → `results/calibration.json`; saves `fire.calib_group` (one Platt pair for the east, one for the west; predict.py picks it by `config.calib_group(lat, lon)`); СВІТ-52: `fire.calib_elev` (pair + shift for the elevation third inside the cell's training region, `fire.elev_edges`, region by `config.train_region`) — saved only for groups that pass the honest check `fire.elev_check` in calibration.json. |
| 5c | `backend/sleeping_fire/model/base_rate.py` | Base rate of each region, so map zones compare a cell with its own region → `backend/trained/own_base.json`. |
| 6 | `backend/sleeping_fire/sources/fires_live.py` | Live fires right now, all causes (for "caught live" on the map). |
| 6b | `backend/sleeping_fire/model/predict.py` | Live forecast: today's strikes → risk per cell, plus "why is the risk high here" → `results/forecast/risk.json`. |
| 7 | `backend/sleeping_fire/map/zones.py` | Turns cell risks into smooth map zones (×2 / ×4 risk) → `frontend/data/`. |
| 7b | `backend/sleeping_fire/map/timeline.py` | Hour-by-hour storm player for the map. |
| 7c | `backend/sleeping_fire/map/places.py` | Touching burning cells count as one fire ("caught live", caught_chance.py). |
| 7d | `backend/sleeping_fire/geo/cities.py` | Built-in city search for the map. |
| 7e | `backend/sleeping_fire/site/knowledge.py` | Knowledge base (`frontend/data/kb.json`) for the future "Ask Sleeping Fire" assistant. |
| 8 | `backend/sleeping_fire/site/build.py` | The website: computes the page data and calls the bundler → `frontend/dist/`. |
| 8b | `backend/sleeping_fire/site/texts.py` | Every text of the site in English and Ukrainian, numbers read from the result files. |
| 8c | `backend/sleeping_fire/site/map_data.py` | Data the pages draw: borders, flashes over land, the "caught live" log. |
| 8d | `backend/sleeping_fire/site/bundle.py` | Puts a page together from the frontend files (a tiny bundler, no libraries). |

## 1b. Background jobs — backend/jobs/

| File | What it does |
|---|---|
| `backend/jobs/daily.sh` | Every day: live fires → forecast → zones → website → all checks → git → picardoapp.com copy. |
| `backend/jobs/download_region.sh` | Downloads a new region (fires, lightning, terrain): `bash backend/jobs/download_region.sh west_2023`. |
| `backend/jobs/download_forest.sh` | Downloads the world forest map (Copernicus LC100, 1.7 GB, Zenodo), makes it coarse, recounts world coverage. |
| `backend/jobs/catch_up_weather.sh` | Weather of new regions, a little every day (free API limit); writes `data/<region>/WEATHER_READY`. |

## 1c. Website — frontend/

| File | What it does |
|---|---|
| `frontend/src/layout.html` | What every page shares: head, fonts, menu, texts. |
| `frontend/src/pages/index.html` | Home: the "control centre" with today's real flashes, numbers, how it works. |
| `frontend/src/pages/map.html` | The risk map. |
| `frontend/src/pages/about.html` | About: data, method, checks, honest limits, pictures for the jury. |
| `frontend/src/pages/settings.html` | Language, units, theme, map layers. |
| `frontend/src/css/common.css` | Colours (light and dark), menu, text, buttons — all pages. |
| `frontend/src/css/home.css` | The home page's dark first screen and animations. |
| `frontend/src/css/map.css` | Map controls, legend, zone card; phone layout. |
| `frontend/src/css/figures.css` | Full-screen picture viewer and glossary on the About page. |
| `frontend/src/js/common.js` | Settings (saved in the browser), theme, switching the language of every text. |
| `frontend/src/js/home.js` | The home canvas: flashes strike, zones glow, counters run up. |
| `frontend/src/js/map.js` | The map: layers, zone cards, "check first" list, storm player, city search. |
| `frontend/src/js/figures.js` | Tap a picture → full screen, tap again → zoom (for phones). |
| `frontend/src/js/settings.js` | The settings form. |
| `frontend/src/js/unpack.js` | Unpacks the borders that map_data.pack() made small. |
| `frontend/src/js/sf-ask.js` | "Ask Sleeping Fire" chat button (off until the answer service exists). |
| `frontend/tools/phone_check.js` | Website on a 390 px phone in headless Chrome: errors, overflow, button sizes. |

## 2. Experiments — backend/research/ (each answers one question; model.json is never changed)

| Script | Question | Result |
|---|---|---|
| `backend/research/verdicts.py` | One-line verdicts with numbers for experiments that only left numbers (СВІТ-90, reads only) | `results/verdicts.json` + "verdict" in their json |
| `backend/research/index_research.py` | Jury guide: which experiment asked what and what it found (table generated from docstrings + results/*.json "verdict") | `docs/RESEARCH.md`, `docs/RESEARCH.uk.md` |
| `backend/research/baseline_rule.py` | Is the model better than the simple rule "drought + lightning"? (same LORO regions; rule with no training and a 2-feature regression, paired bootstrap of the gap) | `results/baseline_rule.json` |
| `backend/research/calib_bins.py` | Is the risk honest in every region? (expected vs real fires in 5 risk bins, bootstrap of the top-bin gap; `--group` = Platt separately for east/west, `--live` = the east/west pairs saved in model.json) | `results/calib_bins.json`, `results/calib_bins_group.json`, `results/calib_bins_live.json` |
| `backend/research/calib_seasons.py` | Are the % honest after seasons joined the live model? Hold out each base region / season (and its same-place-same-year twin), group Platt from the other parts, promised vs burned in 10 deciles, bootstrap of the top-decile ratio | `results/calib_seasons.json` — 02.12: top decile within 1.5x in 4 of 10 parts (west, west_aug, canada_2023, west_2021); east_us 29.9x, east_us_2022 3.2x, canada_east_2023 0.24x. `--fix` (СВІТ-68): 5 Platt variants → `results/calib_seasons_fix.json`, best 5–6 of 10 |
| `backend/research/compare.py` | Do new features help? | `results/` (feature comparison) |
| `backend/research/feat_importance.py` | Which feature matters most? (permutation importance) | `results/feat_importance.csv` |
| `backend/research/holdover_feats.py` | What tells a sleeping fire from a fast one? | `results/holdover_feats.csv` |
| `backend/research/drop_check.py` | Can we drop weak features? | `results/drop_check.csv` |
| `backend/research/simple_check.py` | Is a simpler model just as good? | `results/simple_check.csv` |
| `backend/research/model_compare.py` | Is a "smarter" model (boosting, neural net) better? | `results/model_compare.json` — no: logistic regression stays (not beaten outside noise in ≥ 3 of 4 regions) |
| `backend/research/feat_new.py` | Do new features (dry days after the strike, night humidity, slope) help? | `results/feat_new.json` — no feature kept (better outside noise in only 2 of 4 regions) |
| `backend/research/drought_before.py` | Does a 30-day drought before the storm (rain, soil moisture from Open-Meteo) help? `--fetch` downloads first | `results/drought_before.json` (СВІТ-83) |
| `backend/research/drought_coverage.py` | Is the 30-day rain (drought30.csv) ready in every training region? СВІТ-91 switches rain30_mm on at >= 0.95 everywhere | `results/drought_coverage.csv`, `.json` (СВІТ-92) |
| `backend/research/feat_forest.py` | Does the forest map help the model (share of forest / grass in the cell)? | `results/feat_forest.json` |
| `backend/research/firms_vs_wfigs.py` | How truthful are satellite (FIRMS) "fire from lightning" labels, checked against WFIGS in the western US? | `results/firms_vs_wfigs.json` — precision 31%, recall 16% (59% for fires ≥ 100 acres) |
| `backend/research/reliability.py` | Can we trust the % in each region? Promised chance vs real share, 5 baskets, region never seen | `results/reliability.json`, `results/reliability.png` |
| `backend/research/caught_chance.py` | Do the live zones catch more fires than a random pick? | `results/caught_chance.json` — not shown yet: 9 of 88 fires in zones, 8.0 expected by chance (07–22.11.2026) |
| `backend/research/rh_night_check.py` | Second check of night humidity | `results/rh_night_check.json` |
| `backend/research/rh_night_aug.py` | Night humidity in another month (August) | `results/rh_night_aug.json` |
| `backend/figures/phone_figs.py` | Phone versions (tall, big text, en and uk) of the About pictures: what AUC means, what lift means, which feature matters, night humidity, accuracy, why the Chaco is unchecked | `results/phone/{auc,lift,importance,night_rh,accuracy,firms_flip}_{en,uk}.png` |
| `backend/figures/night_rh_fig.py` | Jury picture of the three night-humidity checks (en, uk) | `results/night_rh_en.png`, `results/night_rh_uk.png` |
| `backend/figures/coarse_parts.py` | Jury picture: fire AUC with full vs coarse lightning parts (en, uk) | `results/coarse_parts_en.png`, `results/coarse_parts_uk.png`, `results/coarse_parts_fig.json` |
| `backend/figures/firms_flip.py` | Jury picture: why the Gran Chaco is "not checked" — 5 features flip direction vs Mexico (en, uk) | `results/firms_flip_en.png`, `results/firms_flip_uk.png`, `results/firms_flip_fig.json` |
| `backend/research/loro_check.py` | Leave-one-region-out: does the model work in a region it never saw? | `results/loro.json` — AUC fire/sleeping: west USA 0.701/0.665, Canada 0.762/0.710 |
| `backend/research/firms_label_filter.py` | СВІТ-99: do FIRMS labels in South America lie because of repeated human burning? (hot spot within 5 km in 30 days before the storm) | `results/firms_label_filter.json` — filter does not rescue: Chaco fire AUC 0.419->0.441, Andes 0.458->0.491, Cerrado 0.570->0.585, Mexico 0.804->0.813 |
| `backend/research/chaco_flip.py` | СВІТ-100: why the model ranks Chaco backwards — each feature's own fire AUC in Chaco, Andes, Mexico and database regions; fire share by height; Chaco plain vs foothills | `results/chaco_flip.json` |
| `backend/research/heat_effect.py` | Heat and lightning fires: season heat vs fire AUC, fire share by heat quarter (СВІТ-44) | `results/heat_effect.json` — hottest quarter 0.64× the fires of the coolest [0.58–0.69]; heat vs AUC rank corr. 0.15; confounders (СВІТ-46): coolest quarter is higher (1376 vs 786 m), in the lowest third heat gives 1.04× [0.88–1.22] |
| `backend/figures/heat_fig.py` | Jury picture of heat and lightning fires (en, uk): heat vs AUC, fires by heat quarter, heat effect inside elevation thirds (СВІТ-48) | `results/heat_en.png`, `results/heat_uk.png` |
| `backend/figures/accuracy_fig.py` | СВІТ-98: jury "forest of intervals" — fire and sleeping-fire AUC with 95% interval per region, lines 0.6 and 0.5 (en, uk) | `results/accuracy_en.png`, `results/accuracy_uk.png`, `results/accuracy_fig.json` |
| `backend/research/plains_slice.py` | Does the model rank the plains part of the West (east of -110°) as well as the mountains? | `results/plains_slice.json` — plains not worse: sleeping AUC 0.715 vs 0.664 in mountains |
| `backend/research/loro_all.py` | Leave-one-region-out for all regions in one table, with fire counts and 95% bootstrap | `results/loro_all.json` — 12 regions in training, AUC fire 0.607–0.773, sleeping 0.581–0.802 |
| `backend/research/accuracy_table.py` | СВІТ-96: loro_all.json as one flat table for the jury (region, fires, AUC fire / sleeping with 95% interval) | `results/accuracy_table.csv` — 14 regions, 12 in training |
| `backend/research/calib_by_elev.py` | СВІТ-49: honest LORO chance vs real fire share in lower/middle/upper elevation third of each region, 95% bootstrap | `results/calib_by_elev.json` — gaps < 0.2 p.p., but lowlands 2.3x under, mountains 1.5x over |
| `backend/research/elev_fix.py` | СВІТ-51: honest LORO Platt that also knows the elevation third inside the region, sigmoid(a*z+b+c_third) vs plain Platt | `results/elev_fix.json` — thirds 1.10/1.01/1.03x (was 0.45/0.80/1.45x), region AUC change -0.01..+0.03 |
| `backend/research/elev_noise.py` | СВІТ-70: is the elevation fix's AUC loss noise? Paired bootstrap of AUC(fix)-AUC(group Platt) per part, plus a mountain-only variant | `results/elev_noise.json` — 02.12: west loses 0.013-0.019 outside noise in 4 of 6 parts (mountain-only: 3 of 6) → calibrate.py got the rule ELEV_REAL_DROP |
| `backend/research/time_split.py` | Does the model depend on which days it learned from? | `results/time_split.json` |
| `backend/research/day_auc.py` | Is the model stable from day to day? | `results/day_auc.csv` |
| `backend/research/coef_boot.py` | How stable are the model weights? | `results/coef_boot.csv` |
| `backend/research/reg_sweep.py` | Is the regression over- or under-regularised? | `results/reg_sweep.csv` |
| `backend/research/platt_by_region.py` | Does the percentage fix help in every region? | `results/platt_by_region.json` |
| `backend/research/dry_check.py` | Does the model over-shoot after long drought / many strikes? | `results/dry_check.json` |
| `backend/research/region_gap.py` | Why is the model weaker in eastern Canada? | `results/region_gap.csv` |
| `backend/research/region_algo.py` | Does a separate algorithm per region beat one shared model? | printed table (strict time + leave-one-region-out) |
| `backend/research/season_algo.py` | Does the time of year (day length, days into July, month terms) help the model? (СВІТ-9) | results/season_algo.json |
| `backend/research/season_split.py` | Each season number alone (day length / days since 1 July / day length vs 21 June) - which helps, which hurts? (СВІТ-12) | results/season_split.json |
| `backend/research/east_weight.py` | Does eastern Canada help or hurt the west? | `results/east_weight.json` |
| `backend/research/east_check.py` | Why do two features hurt the sleeping model in the eastern USA? | printed in the console |
| `backend/research/season_gain_boot.py` | Do the extra west seasons (2021, 2023) help? AUC before/after with bootstrap | `results/season_gain_boot.json` — sleeping AUC unchanged within noise in all 4 old regions |
| `backend/research/lift_boot.py` | Is the zone lift (×2 / ×4) real or luck? | `results/lift_boot.csv` |
| `backend/research/zone_threshold.py` | Which zone threshold is honest? | `results/zone_threshold.csv` |
| `backend/research/zone_threshold_blur.py` | Does the zone blur eat the lift? | `results/zone_threshold_blur.csv` |
| `backend/research/zone_threshold_region.py` | One threshold for all regions, or a share of area per region? | `results/zone_threshold_region.csv` |
| `backend/research/untested_check.py` | Is the "untested estimate" map layer sane? | `results/untested_check.json` |
| `backend/research/glm_coverage.py` | How far north/south does the GLM sensor really see? | `results/glm_coverage.json` — only up to about 56° N |
| `backend/research/world_coverage.py` | How much of the world's land do we cover (lightning seen / trained and checked / no check)? | `results/world_coverage.json` — 22% of land has GLM lightning, 8% is checked |
| `backend/research/forest_grid.py` | Where are the forests of the world? Copernicus LC100 2019 map made coarse to 0.5° | `data/common/forest_05.npz` — forest share per cell |
| `backend/research/prof_steps.py` | Where does loading + training time go? | printed in the console |
| `backend/research/coarse_lightning.py` | СВІТ-15: does the model survive EPSCoR-like lightning (~20 km x 1 day, counts only)? Leave-one-region-out full vs coarse with bootstrap. СВІТ-16 `--only space|time` / `--parts`: which half (20 km place or day-only time) hurts | `results/coarse_lightning.json`, `results/coarse_parts.json` (+ `results/regions/<region>/coarse[_space\|_time]_cells.csv`) |
| `backend/research/auc_by_delay.py` | СВІТ-56: does the model see fires that slept 2-3 or 4+ days? Leave-one-region-out AUC by delay after the last strike (day 1 / 2-3 / 4+), bootstrap interval | `results/auc_by_delay.json` |
| `backend/research/late_fire_features.py` | СВІТ-64: do two "dry after the storm" features (dry days in a row and rain on days +1..+3) help late (4+ day) fires? LORO AUC by delay, usual vs new features, paired bootstrap of the gain | `results/late_fire_features.json` |
| `backend/research/late_label_noise.py` | СВІТ-72: are late (4+ day) fire labels noise? Strikes near fires by delay group, and chance matches with strike dates shifted +-7 days, bootstrap | `results/late_label_noise.json` |
| `backend/research/mountain_seasons.py` | СВІТ-78: why mountain sleepers are weak in west_2021/2023 vs 2022 — single-feature AUC of sleepers with bootstrap, and chance-match share with strike dates shifted +-7 days | `results/mountain_seasons.json` — other weather (humidity-after sign flips, sleepers higher up), not label noise |
| `backend/research/elev_rh_interaction.py` | СВІТ-80: elevation x humidity-after for mountain sleepers — two fixed variants (product, split at 1800 m) vs base, leave-one-region-out, paired bootstrap 200 by group and mountain cells | `results/elev_rh_interaction.json` |
| `backend/research/mountain_model.py` | СВІТ-82: separate logistic model trained only on mountain cells (lon <= -110, elev >= 1500 m) of western seasons vs the general model, leave-one-season-out, paired bootstrap 200 | `results/mountain_model.json` — better in 5 of 7 seasons, worse in 2022 |
| `backend/research/mountain_blend.py` | СВІТ-84: rank blend of the mountain and general model (w = 0.25/0.5/0.75), leave-one-season-out, paired bootstrap 200; pass = better in >= 4 of 7 seasons and 2022 drop <= 0.02 | `results/mountain_blend.json` |
| `backend/research/mountain_blend_map.py` | СВІТ-85: the same blend, but against the any-fire order the map really uses for sleeping fires (holdover = fire × share); same pass rule | `results/mountain_blend_map.json` |
| `backend/research/mountain_calib.py` | СВІТ-86: are sleeping-fire percentages honest in the western mountains after the mountain branch (leave one season out, Brier and mean vs real share, before/after) | `results/mountain_calib.json` |
| `backend/research/mountain_loro.py` | СВІТ-92: the live mountain branch with each western season left out (any-fire model and mountain.build trained without it), sleeping-fire AUC in its mountain cells, branch vs usual score, paired bootstrap 200 | `results/mountain_loro.json` — 06.12: better in 4 of 7 seasons, worse in none → keep WEIGHT 0.25 |
| `backend/research/season_level.py` | СВІТ-87: does one season-wide feature (mean drought/VPD/heat of mountain cells) explain why mountain seasons drift x0.55..x1.51; leave one season out with a season offset | `results/season_level.json` |
| `backend/research/clean_labels.py` | СВІТ-77: train on cleaner fire/sleeping labels (>= 3/5 strikes nearby or window 3/5 days), test leave-one-region-out on the original labels, paired bootstrap per region group | `results/clean_labels.json` |
| `backend/research/canada_east_gap.py` | СВІТ-79: why eastern Canada is the weakest group — each part alone (AUC + bootstrap), eastern-Canada weight x2 in leave-one-region-out (paired bootstrap per group), coefficient sign flips east vs rest | `results/canada_east_gap.json` — 04.12: x2 hurts east (sleeping −0.012), canada_east_2023 weakest (sleeping 0.578) |
| `backend/research/canada_east_2023_check.py` | СВІТ-81: why the canada_east_2023 season is almost a coin toss — label noise from raw FIRMS hot spots (big fires unseen, positives already burning, FIRMS labels vs NFDB; western US as yardstick) and one-feature AUC there vs other regions | `results/canada_east_2023_check.json` — 04.12: labels clean (7 % big fires unseen vs 34 % west), soil_before odd (AUC 0.43 vs 0.51) |
| `backend/research/auc_by_size.py` | СВІТ-60: does the model catch big fires? Leave-one-region-out AUC for small (< 10 ha) and large (>= 10 ha) fires, bootstrap interval | `results/auc_by_size.json` |

What each experiment found, in full, is in `docs/EXPLAIN.md` and in the notes of `docs/PILOT.md`.

## 3. Pictures for the jury — backend/figures/

Every picture, the script that draws it, what it reads, and where a judge sees it.
Run one: `PYTHONPATH=backend python backend/figures/<name>.py`. Pictures are read-only:
none of these scripts trains or changes model.json. The site embeds them in
`backend/sleeping_fire/site/build.py` (`about_pictures`, keys `img_*`).

| Script | Reads | Writes | Where on the site |
|---|---|---|---|
| `backend/figures/delays_fig.py` | results_west/fires_matched.csv | results_west/delays_en/uk.png | About → "What is a sleeping fire?" |
| `backend/figures/explain_auc.py` | results/calibration.json | results/auc_explained.png | About → "Method" (desktop) |
| `backend/figures/explain_lift.py` | results/lift_boot.csv | results/lift_explained.png | About → "Method" (desktop) |
| `backend/figures/night_rh_fig.py` | results/night_rh.json, rh_night_aug.json | results/night_rh_en/uk.png | About → "What we tested and dropped" |
| `backend/figures/heat_fig.py` | results/heat_effect.json | results/heat_en/uk.png, heat_*_phone.png | About → "Does heat make lightning fires more likely?" |
| `backend/figures/accuracy_fig.py` | results/accuracy_table.csv | results/accuracy_en/uk.png | About → "How accurate is it in a place it never saw?" |
| `backend/figures/firms_flip.py` | results/chaco_flip.json | results/firms_flip_en/uk.png | About → "Honest limits" (why Gran Chaco is "not checked") |
| `backend/figures/phone_figs.py` | the same results as the five above | results/phone/*_en/uk.png | About, on screens up to 600 px (tall versions) |
| `backend/figures/coarse_parts.py` | results/coarse_lightning.json | results/coarse_parts_en.png | not on the site; poster / RESEARCH.md (coarse lightning) |
| `backend/figures/features_fig.py` | model.json | results/features.png | not on the site; poster (which features push risk) |
| `backend/figures/explain_fig.py` | results/calibration.json | results/how_it_works.png | not on the site; poster / video (5 steps) |
| `backend/figures/zones_demo.py` | a made-up world (no data) | results/zones_demo.png | not on the site; poster (cells → zones) |
| `backend/figures/summary_png.py` | results/calibration.json, results_west/stats.json | results/summary.png | not on the site; final slide |
| `backend/figures/summary.py` | calibration.json, zone_threshold_blur.csv, lift_boot.csv | a table of headline numbers | not a picture; numbers for README and talk |

The "which feature matters most" bars on About (`img_importance`) come from an experiment,
`backend/research/feat_importance.py` → results/feat_importance.png.
Also: `video/scene.html` + `video/render.js` (the 3D explainer video).

## 4. Checks — backend/tests/ (run by `backend/tests/check_all.py`)

`backend/tests/test_predict.py` · `backend/tests/test_site_numbers.py` · `backend/tests/test_readme_numbers.py` · `backend/tests/test_zones.py` ·
`backend/tests/test_zone_build.py` · `backend/tests/test_calib.py` · `backend/tests/test_one_season.py` · `backend/tests/test_boot.py` · `backend/tests/test_why.py` · `backend/tests/test_why_labels.py` ·
`backend/tests/test_how_files.py` · `backend/tests/test_explain_numbers.py` · `backend/tests/test_late_big_numbers.py` (late/big fires paragraph = results) · `backend/tests/test_pack.py` · `backend/tests/test_code_map.py` (this map matches the real scripts) · `backend/tests/test_docstrings.py` (every script explains itself) · `backend/tests/test_fig_langs.py` (About pictures in en/uk pairs, same numbers) · `backend/tests/test_phone_layout.py` (all 4 pages fit a 375 px phone, text >= 14 px, selftest proves it can fail; skipped without Chrome) · `backend/tests/test_how_glossary.py` (glossary has all 7 terms, en and uk) · `backend/tests/test_research_index.py` (RESEARCH.md lists every experiment) · `backend/tests/test_accuracy_table.py` (accuracy table and README line = loro_all.json).
