# How Sleeping Fire works (one page)

**The question.** Lightning hits a forest. Sometimes the fire starts at once,
sometimes it "sleeps" in a log or roots for days and wakes up later
(a *holdover* fire). Where, after a storm, should people look first?

## 1. Data (all free and public)

| Source | What it gives |
|---|---|
| **GLM** (lightning sensor on the GOES satellite) | Every lightning flash, place and time |
| **WFIGS** (USA) and **NFDB** (Canada) fire databases | Real fires that lightning started: place, date, size |
| **Open-Meteo** weather archive | Rain, temperature, humidity, wind, days without rain |
| Terrain (height and roughness of the ground) | Hills and slopes |

Training period: **15–25 July 2024** only. Regions: Western USA, Western Canada,
Eastern Canada, Eastern USA.

## 2. Cells

The map is cut into squares of **0.1° (about 10 km)** — `CELL_DEG` in
`backend/sleeping_fire/config.py`. Smaller is pointless: one GLM pixel is already ~8–10 km.
For every square and every storm day we write one row (`cells.csv`):
how many flashes, the weather, the terrain, and the answer — did a fire start
there in the next days, and was it a sleeping one.

## 3. Train — logistic regression (`backend/sleeping_fire/model/train.py`)

A simple model: it gives each feature a weight, adds them up and turns the sum
into a chance from 0 to 100%. Two models: **any lightning fire** and
**sleeping fire**. Simple on purpose — every weight can be explained.

## 4. Honest test

The model is always tested on a region it **never saw**: train on three
regions, test on the fourth (`backend/sleeping_fire/model/calibrate.py`). The score is **AUC**: take one
square that burned and one that did not — how often does the model call the
burned one riskier? 0.5 = coin flip, 1.0 = perfect.

| Region (unseen in training) | Any fire AUC (95% range) | Sleeping fire AUC (95% range) |
|---|---|---|
| Western USA | 0.74 (0.73–0.76) | 0.71 (0.68–0.75) |
| Western Canada | 0.76 (0.73–0.79) | 0.71 (0.66–0.76) |
| Eastern Canada | 0.65 (0.55–0.75) | 0.64 (0.52–0.76) |
| Eastern USA | 0.70 (0.56–0.82) | 0.69 (0.46–0.86) |

## 5. Calib — fixing the percentages (Platt)

The raw percentages were about **2× too high**. A second tiny logistic
regression (two numbers, `a` and `b`) corrects them and is saved in
`backend/trained/model.json`. **Brier score** = the average error of the percentages
(lower is better), compared with always saying the average chance:

- Any fire: **0.00381** vs 0.00391 for "always average" — a little better.
- Sleeping fire: **0.00137** vs 0.00139 — almost the same.

So: the map **orders places well**, but the exact % of a sleeping fire is
only rough. The map legend says that.

## 6. Zones (`backend/sleeping_fire/map/zones.py`)

Chances on the squares are blurred a little (Gaussian, so single noisy squares
do not jump out), then outlined at **×2, ×4, ×8** the normal chance of *its own*
region, and the outline edges are rounded (Chaikin). Tiny zones under 30 km²
are dropped.

Are zones better than guessing? **Lift** = share of sleeping fires inside the
zones ÷ share of land the zones cover (1 = random). Checked by re-sampling the
storm days 1000 times (`backend/research/lift_boot.py`):

| Region | ×2 zone: area, lift (95% range) | ×4 zone: area, lift (95% range) |
|---|---|---|
| Western USA | 11% of land, **3.71** (2.49–4.29) | 3% of land, **9.11** (5.57–10.55) |
| Western Canada | 12% of land, **3.19** (2.28–4.81) | 6% of land, **3.54** (1.52–7.33) |
| Eastern Canada | 13% of land, 1.68 (0.76–2.99) — not proven | 3% of land, 1.62 (0.00–3.01) — not proven |

## 7. Map

`backend/sleeping_fire/model/predict.py` → `backend/sleeping_fire/map/zones.py` → `backend/sleeping_fire/site/build.py` makes the website map (MapLibre).
Every day a scheduled job takes new lightning, draws the zones, and later
checks whether NASA saw fire inside them ("caught live").

## Honest limits

- Trained on only **11 days of one July (2024)**. Tested on August 2024 in the western
  US: weaker there, and the highest percentages come out about twice too high.
  Other regions and seasons are not tested in another month.
- **Eastern Canada and Eastern USA** have very few fires (19 and 3 sleeping
  ones), so their numbers are noisy — wide ranges.
- Forest is not a model feature yet: it helps a lot in the West and Canada but not in the wet East (too few fires there to prove it), so it fails the "3 of 4 regions" rule (`backend/research/feat_forest.py`).
- Percentages for sleeping fire are rough; use the zones as "look here first",
  not as an exact chance.

<!-- late-big:start -->
**Does the model see late and big fires?** Yes, but late ones a bit worse. Each region
was tested by a model that never saw it (AUC: 0.5 = guessing, 1 = perfect; the range in
brackets is 95 % bootstrap). Fires found the day after the strike: AUC 0.721
(0.711–0.731, 2129 fires); 2–3 days later: 0.68 (0.659–0.702, 604 fires); 4+ days
later — the real "sleeping" ones: 0.662 (0.647–0.679, 953 fires). Size does not hurt:
small fires under 10 ha get 0.695 (0.687–0.704, 3082 fires), big ones of 10 ha and
more get 0.718 (0.697–0.737, 576 fires). Numbers: `results/auc_by_delay.json`,
`results/auc_by_size.json`.
<!-- late-big:end -->

## Files: what each one does

Run them in this order, each with `python -m sleeping_fire <step>` (the daily job runs only the last four).

| File | What it does | Input → output |
|---|---|---|
| `backend/sleeping_fire/sources/lightning.py` | Downloads lightning flashes from GOES-18 (GLM), keeps our box | NOAA GLM files → `data/<region>/flashes.csv` |
| `backend/sleeping_fire/sources/fires_usa.py` | Lightning fires in the USA (cause "Natural") | WFIGS API → `data/<region>/fires.csv` |
| `backend/sleeping_fire/sources/fires_canada.py` | Same for Canada (cause "N") | NFDB → `data/canada/fires.csv` |
| `backend/sleeping_fire/sources/weather.py` | Hourly rain, heat, humidity, soil moisture, dry air at struck points | `flashes.csv` + Open-Meteo → `weather.csv` |
| `backend/sleeping_fire/sources/terrain.py` | Height and steepness of every struck ~10 km cell | `flashes.csv` + AWS Terrain Tiles → `terrain.csv` |
| `backend/sleeping_fire/cells.py` | Links fires to earlier lightning nearby, marks "sleeping" ones, builds cells | flashes, fires, weather, terrain → `results/regions/*/cells.csv`, `stats.json` |
| `backend/sleeping_fire/model/train.py` | Trains the two logistic models (any fire, sleeping fire) | `results/regions/*/cells.csv` → `backend/trained/model.json` |
| `backend/sleeping_fire/model/calibrate.py` | Tests on an unseen region, fixes the percentages (Platt) | `cells.csv`, `backend/trained/model.json` → `results/calibration.json`, `backend/trained/model.json` (calib) |
| `backend/sleeping_fire/sources/fires_live.py` | NASA fires seen now (all causes), for "caught live" | NASA FIRMS → `frontend/data/active_live.json` |
| `backend/sleeping_fire/model/predict.py` | Last day of lightning + weather → chance in every cell | `backend/trained/model.json`, GOES, Open-Meteo → `results/forecast/risk.json` |
| `backend/sleeping_fire/map/zones.py` | Smooth ×2/×4/×8 zones from the cell chances | risk cells, `backend/trained/own_base.json` → `frontend/data/zones_*.json` |
| `backend/sleeping_fire/site/build.py` | Builds the website (home, map, about, settings; en/uk) | zones, `frontend/data/*` → `frontend/dist/*.html` |
| `backend/jobs/daily.sh` | Every day: `fires-live` → `predict` → `zones` → `site` → `check_all` | — → fresh map |
| `backend/tests/check_all.py` | One command that checks everything ("N of N OK") | all files → exit code 0 / 1 |

## Words used here (glossary)

- **Logistic regression** — a simple model that adds up the signs (rain, heat,
  dry air, height…) with weights and turns the sum into a chance from 0 to 100%.
- **Holdover fire** — a fire that "sleeps" in the ground for a day or more after
  the lightning strike and only then shows up; we call it a sleeping fire.
- **AUC** — how often the model ranks a square that later burned above one that
  did not: 0.5 is a coin toss, 1.0 is perfect.
- **Brier score** — the average squared gap between the chance we said and what
  happened (0 or 1); lower is better.
- **Platt scaling** — a small fix after training that bends the model's
  percentages so that "10%" really means about 1 fire in 10.
- **Lift** — how many times more fires fall inside a zone than you would expect
  from its size alone; 1 means no better than chance.
- **Bootstrap** — re-drawing the storm days at random many times and recomputing
  a number, to see how much it could wobble just by luck.
