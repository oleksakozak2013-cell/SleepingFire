# Sleeping Fire

*Українська версія — [README.md](README.md).*

![Summary](results/summary.png)

**Question:** why do some lightning-caused wildfires flare up not right away but days
after the storm, and can we tell in advance which lightning strikes have "fallen asleep"
in the ground?

These are called *holdover fires*: lightning ignites a root, peat or thick litter, the
fire smoulders unseen, and when heat and dry air arrive it breaks out. By then the
firefighters have left, because the storm was several days ago.

## Check it yourself in 5 minutes (for judges)

From the project root, three commands:

```
pip install -r requirements.txt
python backend/tests/check_all.py
python -m sleeping_fire predict --at 2024-07-17T06
```

1. `pip install` installs the libraries (pandas, scikit-learn…) and the `sleeping_fire` package.
2. `check_all.py` runs 23 checks in about 15 seconds, offline, straight after `git clone` (the small data files it needs are in git). Expect **"23 of 23 OK"**.
3. `predict --at 2024-07-17T06` replays the forecast at 06:00 UTC on 17 July 2024, during the
   Oregon storm. It needs the internet (GOES lightning, Open-Meteo weather) and takes about
   6 minutes, so it is optional. Expect `спалахів: 82645` (flashes) and `клітинок: 6700` (cells),
   then a list of the most dangerous cells (the top one near 42.7° N, 123.8° W, fire chance ~10 %).

Then open `frontend/dist/map.html` in a browser (double-click the file; it is the same map
as the website, with the storm days of July 2024).

`check_all.py` runs 22 checks, one line each (about 15 seconds in total, no network, no API keys).
All checks live in `backend/tests/`:

| # | Check | What it proves | Time |
|---|---|---|---|
| 1 | compile | every `.py` file has no syntax errors | 1 s |
| 2 | `test_predict.py` | the saved model (`backend/trained/model.json`) is complete and gives sensible chances | 1 s |
| 3 | `test_site_numbers.py` | every number on the website matches `results/calibration.json` and `stats.json` | 1 s |
| 4 | `test_readme_numbers.py` | the AUC numbers in both READMEs match `results/calibration.json` | 1 s |
| 5 | `test_zones.py` | danger zones catch fires better than chance (lift > 1) in the western US; the lowest map level (×2 of the region's own base) covers ≤ 40 % of the area and catches > 2× more fires than its share | ~5 s |
| 6 | `test_zone_build.py` | the zone drawing works on made-up cells: a high-risk spot becomes a zone, sea and low risk do not | 1 s |
| 7 | `test_calib.py` | the map percentages stay recalibrated: `backend/trained/model.json` has the fix from `backend/sleeping_fire/model/calibrate.py` and it equals `results/calibration.json` (after `backend/sleeping_fire/model/train.py`, run `python -m sleeping_fire calibrate` again) | 1 s |
| 8 | `test_boot.py` | the fast bootstrap in `backend/sleeping_fire/model/calibrate.py` (AUC intervals) gives the same as `roc_auc_score`, ties included | 2 s |
| 9 | `test_why.py` | the "why is the risk high here" line: feature pushes add up to score(cell) − score(average cell), the 2 biggest are named | <1 s |
| 10 | `test_why_labels.py` | every model feature has a "high/low" label in English and Ukrainian — no raw names on a zone card | <1 s |
| 11 | `test_how_files.py` | every script in the "Files" table of HOW_IT_WORKS.md exists | <1 s |
| 12 | `test_explain_numbers.py` | every decimal number in EXPLAIN.md is found in results/*.json or *.csv — stale numbers after calibrate.py are caught at once | <1 s |
| 12b | `test_late_big_numbers.py` | the "late and big fires" paragraph in HOW_IT_WORKS.md = results/auc_by_delay.json and auc_by_size.json | <1 s |
| 13 | `test_pack.py` | map borders after pack() and the JS unpack move at most 0.0005° — the shape is not broken | ~2 s |
| 14 | `test_code_map.py` | every file named in docs/CODE_MAP.md exists and every *.py in `backend/` is in CODE_MAP.md — a new file without its line fails | <1 s |
| 15 | `test_docstrings.py` | every *.py in `backend/` has an English docstring with what it does, input, output and how to run it | <1 s |
| 16 | `test_fig_langs.py` | every language picture on the About page has its en/uk pair, with the same numbers | ~2 s |
| 17 | `test_phone_layout.py` | all 4 site pages fit a 375 px phone with no sideways scroll, text ≥ 14 px (skipped without Chrome) | ~10 s |
| 17b | `test_how_glossary.py` | glossary: all 7 terms are in HOW_IT_WORKS.md (en) and in the Ukrainian glossary of README.md | <1 s |
| 17c | `test_research_index.py` | experiments guide docs/RESEARCH.md (and .uk) has a row for every experiment in backend/research/ | <1 s |
| 17d | `test_accuracy_table.py` | accuracy table results/accuracy_table.csv and the "Accuracy in a place the model never saw" line = results/loro_all.json | <1 s |
| 18 | `summary_png.py` | redraws `results/summary.png` (the picture at the top) from the result files | ~3 s |
| 19 | `test_one_season.py` | the “one season is not the truth” sentence on the about page carries the numbers from `results/mountain_calib.json` (one western season ×min…×max of the real fires, all together ×pooled)| 1 s |

**"23 of 23 OK"** means all checks passed; any failure prints `[FAIL]` and the script exits
with code 1. The checks only read saved results, so they work offline; re-downloading the
data and re-training is described below in "Reproduce in 5 steps".

Where the numbers live: `results/calibration.json` (AUC, Brier score, reliability, per
region), `results/lift_boot.csv` (zone lift with 95 % intervals), `backend/trained/own_base.json` (each
region's base chance), `backend/trained/model.json` (the trained model itself).

Headline result (from `results/calibration.json`, `auc_region_mean`): trained on the
other regions and tested on a region the model never saw, AUC is **0.695** for any
lightning fire and **0.681** for a sleeping (holdover) fire. 0.5 = guessing, 1.0 = perfect.
What AUC means in one picture: `results/auc_explained.png` (`python backend/figures/explain_auc.py`) —
take a pair of cells, one burned and one did not; the model picks the more dangerous one
correctly in about 7 of 10 pairs.
What zone lift means in one picture: `results/lift_explained.png` (`python backend/figures/explain_lift.py`) —
the western US as 100 cells: x2 zones cover about a tenth of the land, yet hold roughly
four times more lightning fires than random zones would (numbers from `results/lift_boot.csv`).

## How the project is organised

Two halves. The **backend** (Python) downloads the data, trains the model and makes the
forecast. The **frontend** (HTML, CSS, JavaScript) shows it to people on the website.

```
sleeping-fire/
├── backend/                  Python: data → model → forecast
│   ├── sleeping_fire/        the main code, one file per step
│   │   ├── sources/          where the data comes from: lightning, fires, weather, terrain
│   │   ├── geo/              land and sea, cities
│   │   ├── cells.py          fires + lightning → 10 km cells with labels
│   │   ├── model/            training, honest percentages, today's forecast
│   │   ├── map/              risk zones for the map, the storm player
│   │   ├── site/             data and texts for the website, putting the pages together
│   │   ├── config.py         which regions and storm dates
│   │   └── paths.py          where every file lives (one place for all paths)
│   ├── research/             experiments: each answers one question, never changes the model
│   ├── figures/              pictures for the jury
│   ├── tests/                17 checks, check_all.py runs them all
│   ├── jobs/                 background jobs: the daily update, downloading a region
│   └── trained/              the trained model (model.json) and the base rate of each region
├── frontend/                 the website
│   ├── src/                  pages (pages/), styles (css/), code (js/), icons
│   ├── data/                 JSON the backend writes (zones, cells, numbers)
│   ├── dist/                 the finished pages — this is what gets published
│   └── media/, vendor/       explainer videos, the MapLibre map library
├── results/                  every number and evidence picture (calibration.json, lift_boot.csv …)
├── docs/                     explanations: HOW_IT_WORKS, CODE_MAP, EXPLAIN, WORLD
├── video/                    the 3D video "how a fire sleeps"
└── data/, cache/             downloaded data (big, not in git)
```

Every step runs with one command: `python -m sleeping_fire <step>`. Without a step it
lists all the steps. Every code file starts with a short English description: what it
does, what goes in, what comes out and how to run it. Map of all files:
[docs/CODE_MAP.md](docs/CODE_MAP.md).

## Data (all open, no registration)

| What | Source |
|---|---|
| Lightning: time, place and energy of every flash | GOES-16/18 satellites, GLM instrument (NOAA, AWS Open Data) |
| Lightning-caused fires: where and when found | WFIGS (National Interagency Fire Center, USA), NFDB (Canada) |
| Hourly weather and soil moisture | Open-Meteo, ERA5 archive |
| Elevation and relief | AWS Terrain Tiles |

## How it works — the data path at a glance

| Step | Command | File | Output |
|---|---|---|---|
| 1. Lightning | `python -m sleeping_fire lightning`<br>`python -m sleeping_fire lightning-meteosat` | `backend/sleeping_fire/sources/lightning.py` | GOES GLM flashes inside the region box → `data/<region>/` |
| 2. Fires | `python -m sleeping_fire fires-usa`<br>`python -m sleeping_fire fires-canada`<br>`python -m sleeping_fire fires-inpe`<br>`python -m sleeping_fire fires-satellite` | `backend/sleeping_fire/sources/fires_usa.py` | lightning fires from cause databases (or satellite labels) → `data/<region>/` |
| 3. Weather | `python -m sleeping_fire weather`<br>`python -m sleeping_fire weather-history` | `backend/sleeping_fire/sources/weather.py`, `backend/sleeping_fire/sources/weather_history.py` | heat, humidity, VPD, dry days before the storm, wind after |
| 4. Ground | `python -m sleeping_fire terrain`<br>`python -m sleeping_fire forest`<br>`python -m sleeping_fire land` | `backend/sleeping_fire/sources/terrain.py`, `backend/sleeping_fire/geo/forest.py` | elevation, relief, forest share; sea cells are dropped |
| 5. Cells | `python -m sleeping_fire cells` | `backend/sleeping_fire/cells.py` | ~10 km square × day with strikes, labels "fire" / "holdover" → `results/regions/<region>/cells.csv` |
| 6. Model | `python -m sleeping_fire train`<br>`python -m sleeping_fire base-rate` | `backend/sleeping_fire/model/train.py` | logistic regression, tested on a region it never saw → `backend/trained/model.json` |
| 7. Honest percentages | `python -m sleeping_fire calibrate` | `backend/sleeping_fire/model/calibrate.py` | Platt correction, Brier, AUC per region → `results/calibration.json` (mean fire AUC **0.715**, western US 0.743) |
| 8. Forecast now | `python -m sleeping_fire fires-live`<br>`python -m sleeping_fire predict` | `backend/sleeping_fire/model/predict.py` | last day's strikes + weather → `results/forecast/risk.json` |
| 9. Zones | `python -m sleeping_fire zones` | `backend/sleeping_fire/map/zones.py` | smooth ×2/×4/×8 zones from the region's own base rate; in the western US the ×2 zone is 11% of the area and holds 3.7× more holdover fires (`results/lift_boot.csv`, 95%: 2.5–4.3) |
| 10. Site | `python -m sleeping_fire timeline`<br>`python -m sleeping_fire knowledge`<br>`python -m sleeping_fire site` | `backend/sleeping_fire/site/build.py` | map and pages → `frontend/dist/` |

## Reproduce in 5 steps

Python 3.10+, ~1 GB free disk, no keys or accounts.

```
pip install -r requirements.txt
```

**Step 1. Data for a region** (the region is chosen by the `SF_REGION` variable, default is
the western USA; boxes and fire databases are in `backend/sleeping_fire/config.py`, dict `REGIONS`; data →
`data/<region>/`):

| Command | What it does | Time | Internet |
|---|---|---|---|
| `python -m sleeping_fire fires-usa` | lightning-caused fires (WFIGS USA or NFDB Canada) | seconds | < 10 MB |
| `python -m sleeping_fire lightning` | GOES-16/18 GLM flashes, filtered by the box | hours | ~10 GB per region (raw files are not kept) |
| `python -m sleeping_fire terrain` | cell elevation and relief (AWS Terrain Tiles) | minutes | ~100 MB |
| `python -m sleeping_fire weather` | hourly weather (Open-Meteo, ERA5) | minutes to days | **Open-Meteo limit**: ~10k points per day; a large region takes several days, the script resumes where it stopped |
| `python -m sleeping_fire weather-history` | dry days before the storm, wind after (0.5° grid) | minutes | **same limit** |

Example for eastern Canada: `SF_REGION=canada_east python -m sleeping_fire fires-usa` (same for every
command). A ready night script for all five commands is `backend/jobs/download_region.sh canada_east`.

**Step 2. Analyse the region** — `python -m sleeping_fire cells` (same `SF_REGION`): links fires to
lightning, splits the grid into cells ~10 km × 1 day → `results/regions/<region>/cells.csv`,
charts and `summary.txt`. Minutes, offline.

**Step 3. Train on all regions** — `python -m sleeping_fire train` (no `SF_REGION`) → `backend/trained/model.json` and
the check "train on other regions → test on this one" (AUC in the output). Then
**always** `python -m sleeping_fire calibrate` → probability correction in `backend/trained/model.json`,
`results/calibration.png`, `results/calibration.json` (Brier, AUC per region).
`backend/sleeping_fire/model/train.py` overwrites `backend/trained/model.json`, so `backend/sleeping_fire/model/calibrate.py` always runs after it. Minutes.

**Step 4. Forecast "now"** — `python -m sleeping_fire fires-live` (NASA FIRMS fires for the last 24 h,
seconds) → `python -m sleeping_fire predict` (lightning of the last day + weather → `results/forecast/risk.json`;
~100 MB, minutes) → `python -m sleeping_fire zones --live` (smooth risk zones → `frontend/data/`).

**Step 5. Website** — `python -m sleeping_fire site` → `frontend/dist/` (index, map, about, settings —
plain files, no server needed; open `frontend/dist/index.html` in a browser).
`python backend/tests/test_site_numbers.py` checks that the numbers on the site match
`stats.json` and `calibration.json`.

Steps 4–5 are run daily by `bash backend/jobs/daily.sh`. On GitHub, `.github/workflows/update.yml` does
the same on a schedule and publishes the site to GitHub Pages.

Extra studies (they only read finished `results/regions/*/`, train nothing):
`backend/research/holdover_feats.py` (what makes a fire a sleeping one), `backend/research/region_gap.py` (why eastern
Canada is weaker), `backend/research/coef_boot.py` (coefficient stability), `backend/research/simple_check.py`, `backend/research/dry_check.py`.

## Method

1. Each fire is linked to lightning within 5 km during the previous 12 days.
   Delay = from the **last** nearby strike to the moment the fire was found.
2. A delay over 24 h means the fire was "sleeping" (holdover).
3. The area is split into ~10 km cells; for every cell and day we compute the
   number and energy of flashes, rain during the storm, soil moisture before it,
   heat and air dryness over the next 3 days, dry days before the storm, wind,
   elevation and relief.
4. Logistic regression: which factors raise the risk of any fire and of a sleeping fire.
   Quality is measured between regions: train on the others, test on a region the
   model has never seen (AUC); `backend/sleeping_fire/model/calibrate.py` then corrects the percentages (Platt scaling).
   Tried and **not kept**: night-time humidity (`backend/research/rh_night_check.py` →
   `results/rh_night_check.json`; 3 night windows fixed in advance). Sleeping-fire AUC
   rose in the western US (0.665 → 0.689) but fell beyond noise in Canada and eastern
   Canada, so it failed the "worse nowhere" rule and the model is unchanged.
   A third check, another month (`backend/research/rh_night_aug.py` → `results/rh_night_aug.json`: train on
   July, test the west in August 2024): only the first night after the strike holds
   (0.655 → 0.670, difference interval +0.007…+0.023), the other two windows are noise.
   The first night is still worse in eastern Canada, so it was not added to the model.
5. What matters most (`backend/research/feat_importance.py`): in a region the model never saw, shuffle
   one feature and see how much the AUC drops. For sleeping fires the most important is
   **dry air after the strike** (AUC −0.084), then dry days before the storm (−0.024)
   and hilly ground (−0.021).
   Model weights (`backend/figures/features_fig.py` → `results/features.png`; features are scaled to the
   same step, so weights can be compared): the strongest push down is **humid air after
   the strike** (−2.15 for any fire, −1.68 for a sleeping fire) and rain during the storm;
   lightning energy, dry days before the storm and hills push the risk up. Honestly: heat
   and VPD get small negative weights and soil moisture a positive one; they move together
   with air humidity, so these are "corrections", not separate effects.
   Wind after the strike (−0.43) and heat after it (−0.19) also push down. Checked with
   `backend/research/coef_boot.py` (200 bootstrap re-fits, 95% range; correlations in `results/feat_corr.csv`):
   both signs stay negative even without afternoon humidity (wind −0.48…−0.26, heat
   −0.39…−0.25), while VPD flips to + without it — so VPD is a correction, but wind and heat
   are not a humidity artefact. Wind goes with dry soil (r = −0.60), so we read it as
   "windy, open, sparse-fuel places", not "wind stops fires" — a pattern in 11 days, not physics.

6. Map zones (`backend/sleeping_fire/map/zones.py`): levels ×2, ×4, ×8 of the average risk of the region **itself**
   (`backend/trained/own_base.json`), smoothly blurred. How much more often a zone catches fires than its
   share of the area (lift), with a 95 % interval — `backend/research/lift_boot.py` → `results/lift_boot.csv`.

### How the map explains a zone

The model adds up feature pushes: **push = feature weight × (value here − value in the
average struck cell of the same storm) / feature spread**, and the sum of pushes is how
much riskier this place is than the rest of the storm (`predict.why()`; `backend/tests/test_why.py`
checks the sum). A zone card names the two biggest upward pushes in its riskiest cell;
tiny pushes (below 0.05) are not shown. We compare with this storm, not with all the data:
otherwise every zone would say "dry air after the strike", because the whole storm was dry.
Example — the largest demo zone (`frontend/data/zones_demo.json`, southern Oregon): its highest
fire chance is 10.4%, reasons "strong lightning · hilly ground"; the
weights of these two features in `backend/trained/model.json` are +0.48 and +0.35 per one spread.
The card also shows how strong each reason is: their pushes in the peak cell are
+0.99 and +0.76 (`why_push` in the zone, from `predict.top_pushes()`), so the card
reads "strong lightning +0.99 · hilly ground +0.76".

![Feature importance](results/feat_importance.png)

## Current numbers (30.11.2026) — and where each comes from

These are the same numbers as on the website (the "About" page reads them from
`results/calibration.json`, nothing is typed in by hand).

| What | Number | Source (script → file) |
|---|---|---|
| Training regions (July 2024; other seasons are only for checking, `loro_all.py`) | western USA, western Canada, eastern Canada, eastern USA | `backend/sleeping_fire/config.py` (REGIONS) |
| Cells "10 km square × day with strikes" | **298,354** (80,472 + 18,277 + 23,907 + 175,698) | `backend/sleeping_fire/cells.py` → `results/regions/*/cells.csv`; eastern Canada without US land (`config.in_canada`) |
| Of them with a fire / with a sleeping fire | 1,155 / 412 (western USA 875/280, western Canada 249/110, eastern Canada 22/19, eastern USA 9/3) | same, columns `fire`, `holdover` |
| Lightning-caused fires in the databases | western USA 1,233, western Canada 818, eastern Canada 114, eastern USA 12 | `backend/sleeping_fire/cells.py` → `results/regions/*/summary.txt` |
| Sleeping ones among them (strike nearby, found > 24 h later) | 326 / 128 / 23 / 3 | same |
| AUC for any fire, region the model never saw | western USA **0.744** (0.727–0.762), western Canada **0.752** (0.722–0.781), eastern Canada **0.646** (0.546–0.736), eastern USA **0.718** (0.578–0.835) — only 12 fires, noisy; mean **0.712** (since 02.12 the checking model also learns on other years' seasons, never on the same place in the same year) | `backend/sleeping_fire/model/calibrate.py` → `results/calibration.json` (`fire.raw.auc_by_region`, brackets = 95% bootstrap) |
| AUC for a sleeping fire, same way | 0.707 / 0.707 / 0.683 / 0.628; mean **0.694** | `backend/sleeping_fire/model/calibrate.py` → `holdover.raw.auc_by_region` |
| Brier for any fire (raw; the Platt correction was switched off on 14.11 — raw is more honest in 3 of 4 regions, `backend/research/platt_by_region.py`) | 0.00377 vs "always the average" 0.00391 (skill +0.035) | `backend/sleeping_fire/model/calibrate.py` → `fire.raw`, `fire.brier_lazy` |
| Brier for a sleeping fire | 0.00137 vs 0.00139 (skill +0.009 — barely better than the average; do not trust its %) | `backend/sleeping_fire/model/calibrate.py` → `holdover.calibrated` |

By days after the last strike (`results/auc_by_delay.json`, all regions pooled, region
the model never saw) the fire AUC is: day 1 0.721 (0.711–0.731), days 2–3 0.680 (0.659–0.702),
day 4 and later 0.662 (0.647–0.679) — the model still sees sleeping fires that wake up late,
only weaker.

AUC 0.5 is guessing, 1.0 is perfect. A 0.01 difference between versions is noise (see
the brackets). We honestly call the sleeping-fire model "rough only": it ranks places,
but its exact percentages are not reliable.

**Elevation correction.** At first the model promised more fires in the mountains than
really happened. Now the percentages take into account which third of its region's
elevation a cell lies in. "Promised / true" before → after: west — lowlands 1.02→0.95×,
middle 0.99→1.07×, mountains 1.13→1.08×; east — lowlands 0.78→0.83×, middle 0.94→1.09×,
mountains 1.69→1.44× (honestly: each part is checked by a model that saw neither it nor
the same place in the same year; AUC changed little, at most −0.02 in the west). Since 02.12
the check also uses other years' seasons, so the east has enough fires and passes too. Code: `backend/sleeping_fire/model/calibrate.py` →
`results/calibration.json` (`fire.elev_check`).

**How the model sees mountains.** In the western mountains (west of 110° W, above 1500 m)
the usual model ranks sleeping fires worse. So there the sleeping-fire chance is a blend:
3/4 of the usual score and 1/4 of a model trained only on mountain cells of the western
seasons. Only the order of mountain cells changes; the spread of percentages stays the same.
On the map such zones carry the label "⛰ Mountain model". Code: `backend/sleeping_fire/model/mountain.py`.

## Can we use coarse lightning data?

Alaska, Australia and Africa have no exact flashes — only tables of “strikes per
~20 km square per day” (like EPSCoR). We coarsened our exact data part by part and
measured the AUC on a region the model never saw (95% bootstrap, 200 resamples, in brackets).

| What is kept | West US, fire | West US, holdover | West Canada, fire | West Canada, holdover |
|---|---|---|---|---|
| Full (exact place, hour, energy) | 0.701 | 0.665 | 0.762 | 0.710 |
| Coarse place only (20 km square) | 0.685 (0.668–0.706) | 0.675 (0.637–0.709) | 0.743 (0.710–0.772) | 0.755 (0.709–0.807) |
| Coarse time only (UTC day) | 0.724 (0.710–0.740) | 0.674 (0.636–0.705) | 0.781 (0.760–0.803) | 0.749 (0.671–0.808) |
| Coarse energy only (count only) | 0.687 (0.669–0.702) | 0.655 (0.622–0.677) | 0.757 (0.726–0.787) | 0.720 (0.670–0.765) |
| Everything coarse (like EPSCoR) | 0.663 (0.644–0.678) | 0.636 (0.602–0.680) | 0.757 (0.735–0.780) | 0.727 (0.651–0.798) |

Source: `backend/research/coarse_lightning.py` → `results/coarse_parts.json` (one part
at a time) and `results/coarse_lightning.json` (everything coarse); chart —
`backend/figures/coarse_parts.py` → `results/coarse_parts_en.png`. East Canada and
East US are computed too, but have only 9–29 fires — too noisy for the table.

Coarse lightning tables (20 km × 1 day, counts only) keep the fire-risk AUC at
0.66–0.76 on unseen regions, losing at most 0.04 versus exact flashes, so they are
usable to extend the map to regions without exact data. Coarse data is weakest for
holdover fires, so such regions are always labelled “coarse source” on the map.

## Honest limitations

- **How much of the world is covered** (`python backend/research/world_coverage.py` → `results/world_coverage.json`, 27 Nov 2026):
  GLM lightning covers 22% of Earth's land (24% without Antarctica); the model is trained and checked
  leave-one-region-out on 8% of land (12.1 million km²: the US and Canada up to ~56°N); another 14%
  has lightning but no check. Forests (Copernicus LC100 2019, coarsened to 0.5°: `backend/research/forest_grid.py`): Earth has 36.3 million km² of closed forest (FAO 2020: 40.6), 49.5 with open forest (LC100 open forest also takes in wooded savanna). Lightning is seen over 35% of closed forests (32% of all), trained and checked on 11% (11%), no check on 24% (21%).
- **Accuracy in a place the model never saw** (`python backend/research/loro_all.py` → `results/loro_all.json`; jury table — `python backend/research/accuracy_table.py` → `results/accuracy_table.csv`, 6 Dec 2026): leave-one-region-out for 12 regions and seasons, fire AUC from 0.607 (eastern Canada 2023, interval 0.56–0.65) to 0.773 (eastern US 2022, interval 0.73–0.82), sleeping fire from 0.581 (eastern Canada 2023, interval 0.54–0.62) to 0.802 (eastern US 2022, only 28 sleeping fires, interval 0.74–0.86); intervals are narrow only where there are hundreds of fires. Cerrado (0.578) and Patagonia (0.561) missed the 0.6 bar and are not used in training.

  ![Accuracy in every region: AUC and 95% interval](results/accuracy_en.png) — picture: `python backend/figures/accuracy_fig.py` (numbers only from results/accuracy_table.csv)
- "Found" time ≠ ignition time: a fire may have been noticed late. So the delay is an
  upper bound for ignition time and a lower bound for smouldering time after the last strike.
- GLM sees in-cloud and cloud-to-ground flashes together; some flashes never touched the ground.
- ERA5 is a ~25 km grid, it smooths out small local downpours.
- Eastern Canada has only 22 cells with a fire, so its AUC is noisy (wide bracket);
  it is also wetter and flatter, so the strongest western signals (dry days, relief) barely work there.
- Since 02.12.2026 the live model also learns on seven more seasons of the same places (August 2024, west 2020, 2021 and 2023, western and eastern Canada 2023, eastern US 2022; since 03.12 also western Canada 2021 and Mexico with Central America on satellite labels at weight 0.5; since 04.12 the western US 2025 and 2022; 1,023,602 cells). Each month is still checked by a model that never saw it (`season_holdout` in `results/calibration.json`).
- A model trained only on 15–25 July 2024 is **weaker in another month**. On August 2024
  (15–25 August, western US only, measured before August joined training): AUC for any fire is
  0.662 [0.639–0.684] against 0.743 [0.725–0.761] in July in the same west; for sleeping fires
  0.655 [0.614–0.692] against 0.714 [0.683–0.748], where the brackets overlap.
  The average chance is close (0.73% promised, 0.85% burned), but the highest percentages cannot
  be trusted: the top 1% of cells were promised 6.3% and burned 3.0%
  (`backend/sleeping_fire/model/calibrate.py` → `season_holdout` in `results/calibration.json`). Other regions and seasons are untested.
- The sleeping-fire percentages are least trustworthy in the eastern US (2022 season): in the riskiest fifth of squares the model promises 0.33 % but 0.06 % burned — 5 times less; in the eastern US 2024 that basket had no sleeping fire at all. In the West and Canada that basket is off by at most 2 times, either way (`backend/research/reliability.py` → `results/reliability.png`).
- Fuel type (forest / grass) is not in the model yet. We tested a forest map (Copernicus, 100 m): in the western US and Canada it lifts the sleeping-fire AUC from 0.69-0.70 to 0.77, but in the eastern US and Canada (only 9 and 22 fires) it does not help, because forest there is wet. It fails the "helps in >= 3 of 4 regions" rule, so the model does not use it yet (`backend/research/feat_forest.py`). The "untested" layer now leaves out tropical rainforest: the model has never seen it.
- The GLM lightning satellite sees only up to ~56° N (and ~49° S), so Alaska is not in the model
  and northern Canada on the map means "not seen", not "safe": the boxes are cut to the coverage
  edge (`backend/research/glm_coverage.py` → `results/glm_coverage.json`).
- Where we can work: today only **the two Americas** (GOES satellites, GLM instrument).
  Europe, Africa and the Middle East are possible with Meteosat-12 (LI instrument) — the code
  is ready and waits for an EUMETSAT account. **Asia and Australia have no open satellite
  lightning**: Himawari carries no lightning instrument, China's FY-4 LMI needs registration
  and its open archive ends in 2023, ground networks (WWLLN, ENTLN, GLD360) are paid or
  academic, Blitzortung is non-commercial only and needs permission. So the map is empty
  there rather than made up. Details: [WORLD.md](WORLD.md) (Ukrainian).

## What next

- More fires in the East (FIRMS satellite) to test the forest map fairly there too.
- Reduce the overestimate of the highest percentages in another month and test one more season.
- Score outside trained regions honestly (a separate layer: "the model is not tested here").
- Repeat the live "zones vs chance" check in fire season: for 07–22 Nov 2026 the zones held
  9 of 88 fires against 8.0 expected by chance — no proven advantage yet (`backend/research/caught_chance.py`).
