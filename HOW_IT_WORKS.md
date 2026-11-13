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

Period: **15–25 July 2024** only. Regions: Western USA, Western Canada,
Eastern Canada, Eastern USA.

## 2. Cells

The map is cut into squares of **0.1° (about 10 km)** — `CELL_DEG` in
`config.py`. Smaller is pointless: one GLM pixel is already ~8–10 km.
For every square and every storm day we write one row (`cells.csv`):
how many flashes, the weather, the terrain, and the answer — did a fire start
there in the next days, and was it a sleeping one.

## 3. Train — logistic regression (`train.py`)

A simple model: it gives each feature a weight, adds them up and turns the sum
into a chance from 0 to 100%. Two models: **any lightning fire** and
**sleeping fire**. Simple on purpose — every weight can be explained.

## 4. Honest test

The model is always tested on a region it **never saw**: train on three
regions, test on the fourth (`calib.py`). The score is **AUC**: take one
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
`model.json`. **Brier score** = the average error of the percentages
(lower is better), compared with always saying the average chance:

- Any fire: **0.00381** vs 0.00391 for "always average" — a little better.
- Sleeping fire: **0.00137** vs 0.00139 — almost the same.

So: the map **orders places well**, but the exact % of a sleeping fire is
only rough. The map legend says that.

## 6. Zones (`zones.py`)

Chances on the squares are blurred a little (Gaussian, so single noisy squares
do not jump out), then outlined at **×2, ×4, ×8** the normal chance of *its own*
region, and the outline edges are rounded (Chaikin). Tiny zones under 30 km²
are dropped.

Are zones better than guessing? **Lift** = share of sleeping fires inside the
zones ÷ share of land the zones cover (1 = random). Checked by re-sampling the
storm days 1000 times (`lift_boot.py`):

| Region | ×2 zone: area, lift (95% range) | ×4 zone: area, lift (95% range) |
|---|---|---|
| Western USA | 11% of land, **3.71** (2.49–4.29) | 3% of land, **9.11** (5.57–10.55) |
| Western Canada | 12% of land, **3.19** (2.28–4.81) | 6% of land, **3.54** (1.52–7.33) |
| Eastern Canada | 13% of land, 1.68 (0.76–2.99) — not proven | 3% of land, 1.62 (0.00–3.01) — not proven |

## 7. Map

`predict.py` → `zones.py` → `build_site.py` makes the website map (MapLibre).
Every day a scheduled job takes new lightning, draws the zones, and later
checks whether NASA saw fire inside them ("caught live").

## Honest limits

- Only **11 days of one July (2024)**. Another season is not tested yet.
- **Eastern Canada and Eastern USA** have very few fires (19 and 3 sleeping
  ones), so their numbers are noisy — wide ranges.
- No forest/grass map yet: the model does not know what fuel is in a square.
- Percentages for sleeping fire are rough; use the zones as "look here first",
  not as an exact chance.
