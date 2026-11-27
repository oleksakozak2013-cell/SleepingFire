# Code map — Sleeping Fire

One line per script. Read top to bottom: this is the order the pipeline runs.
Every script starts with an English docstring that explains it in more detail.
Check that everything works: `python check_all.py`.

## 1. Pipeline (data → model → map)

| Step | Script | What it does |
|---|---|---|
| 0 | `config.py` | Settings: which storm, which region, which dates. Every other script reads it. |
| 1 | `get_lightning.py` | Downloads lightning strikes from the GOES GLM satellite sensor (the Americas). |
| 1b | `get_li.py` | Same for Europe/Africa from the Meteosat Lightning Imager (outside the Americas). |
| 2 | `get_fires.py` | Downloads USA wildfires whose cause is lightning (WFIGS), with start time. |
| 2b | `get_fires_canada.py` | Same for Canada (CNFDB). |
| 2c | `firms_labels.py` | Fire labels from satellite hot spots (FIRMS) where no fire database exists. |
| 3 | `get_weather.py` | Weather and soil dryness for every strike cell (Open-Meteo). |
| 3b | `get_weather_extra.py` | Longer weather history before the strike (how dry the weeks were). |
| 3c | `get_terrain.py` | Height and slope of every cell. |
| 3d | `land.py` | Land mask: the sea does not burn, sea cells are dropped. |
| 4 | `analyze.py` | Matches fires to strikes → `results*/cells.csv` (one row per cell, "did it burn, how late"). |
| 5 | `train.py` | Trains the logistic regression for "any fire" and "sleeping fire" → `model.json`. |
| 5b | `calib.py` | Checks and fixes the percentages (calibration), AUC with 95% bootstrap → `results/calibration.json`. |
| 5c | `own_base.py` | Base rate of each region, so map zones compare a cell with its own region → `own_base.json`. |
| 6 | `get_firms.py` | Live fires right now, all causes (for "caught live" on the map). |
| 6b | `predict.py` | Live forecast: today's strikes → risk per cell, plus "why is the risk high here". |
| 7 | `zones.py` | Turns cell risks into smooth map zones (×2 / ×4 risk). |
| 7b | `timeline.py` | Hour-by-hour storm player for the map. |
| 7c | `cities.py` | Built-in city search for the map. |
| 7d | `kb_build.py` | Knowledge base (`site/data/kb.json`) for the future "Ask Sleeping Fire" assistant. |
| 8 | `build_site.py` | Builds the website in `site/web/` from the result files. |
| — | `daily.sh` | Runs steps 6–8 every day. `catchup.sh`, `night_*.sh` — long data downloads for one region, run in the background. |

## 2. Experiments (each one answers one question; model.json is never changed)

| Script | Question | Result |
|---|---|---|
| `compare.py` | Do new features help? | `results/` (feature comparison) |
| `feat_importance.py` | Which feature matters most? (permutation importance) | `results/feat_importance.csv` |
| `holdover_feats.py` | What tells a sleeping fire from a fast one? | `results/holdover_feats.csv` |
| `drop_check.py` | Can we drop weak features? | `results/drop_check.csv` |
| `simple_check.py` | Is a simpler model just as good? | `results/simple_check.csv` |
| `model_compare.py` | Is a "smarter" model (boosting, neural net) better? | `results/model_compare.json` — no: logistic regression stays (not beaten outside noise in ≥ 3 of 4 regions) |
| `feat_new.py` | Do new features (dry days after the strike, night humidity, slope) help? | `results/feat_new.json` — no feature kept (better outside noise in only 2 of 4 regions) |
| `caught_chance.py` | Do the live zones catch more fires than a random pick? | `results/caught_chance.json` — not shown yet: 9 of 88 fires in zones, 8.0 expected by chance (07–22.11.2026) |
| `rh_night_check.py` | Second check of night humidity | `results/rh_night_check.json` |
| `rh_night_aug.py` | Night humidity in another month (August) | `results/rh_night_aug.json` |
| `night_rh_fig.py` | Jury picture of the three night-humidity checks (en, uk) | `results/night_rh_en.png`, `results/night_rh_uk.png` |
| `loro_check.py` | Leave-one-region-out: does the model work in a region it never saw? | `results/loro.json` — AUC fire/sleeping: west USA 0.701/0.665, Canada 0.762/0.710 |
| `time_split.py` | Does the model depend on which days it learned from? | `results/time_split.json` |
| `day_auc.py` | Is the model stable from day to day? | `results/day_auc.csv` |
| `coef_boot.py` | How stable are the model weights? | `results/coef_boot.csv` |
| `reg_sweep.py` | Is the regression over- or under-regularised? | `results/reg_sweep.csv` |
| `platt_by_region.py` | Does the percentage fix help in every region? | `results/platt_by_region.json` |
| `dry_check.py` | Does the model over-shoot after long drought / many strikes? | `results/dry_check.json` |
| `region_gap.py` | Why is the model weaker in eastern Canada? | `results/region_gap.csv` |
| `region_algo.py` | Does a separate algorithm per region beat one shared model? | printed table (strict time + leave-one-region-out) |
| `east_weight.py` | Does eastern Canada help or hurt the west? | `results/east_weight.json` |
| `east_check.py` | Why do two features hurt the sleeping model in the eastern USA? | printed in the console |
| `lift_boot.py` | Is the zone lift (×2 / ×4) real or luck? | `results/lift_boot.csv` |
| `zone_threshold.py` | Which zone threshold is honest? | `results/zone_threshold.csv` |
| `zone_threshold_blur.py` | Does the zone blur eat the lift? | `results/zone_threshold_blur.csv` |
| `zone_threshold_region.py` | One threshold for all regions, or a share of area per region? | `results/zone_threshold_region.csv` |
| `untested_check.py` | Is the "untested estimate" map layer sane? | `results/untested_check.json` |
| `glm_coverage.py` | How far north/south does the GLM sensor really see? | `results/glm_coverage.json` — only up to about 56° N |
| `world_coverage.py` | How much of the world's land do we cover (lightning seen / trained and checked / no check)? | `results/world_coverage.json` — 22% of land has GLM lightning, 8% is checked |
| `prof_steps.py` | Where does loading + training time go? | printed in the console |

What each experiment found, in full, is in `EXPLAIN.md` and in the notes of `PILOT.md`.

## 3. Pictures for the jury

`summary.py` (one table of all headline numbers) · `summary_png.py` · `explain_fig.py` ·
`explain_auc.py` · `explain_lift.py` · `features_fig.py` · `delays_fig.py` · `zones_demo.py` ·
`video/scene.html` + `video/render.js` (the 3D explainer video).

## 4. Guards (run by `check_all.py`)

`test_predict.py` · `test_site_numbers.py` · `test_readme_numbers.py` · `test_zones.py` ·
`test_zone_build.py` · `test_calib.py` · `test_boot.py` · `test_why.py` · `test_why_labels.py` ·
`test_how_files.py` · `test_explain_numbers.py` · `test_pack.py` · `test_code_map.py` (this map matches the real scripts) · `test_docstrings.py` (every script explains itself) · `test_fig_langs.py` (About pictures in en/uk pairs, same numbers) · `phone_check.js` (website on a 390 px phone).

## 5. Old

`old/` — one-off scripts that nothing uses any more, kept as history (see `old/README.md`).
