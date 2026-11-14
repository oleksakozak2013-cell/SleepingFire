# Sleeping Fire — the model in 5 steps

Every number below is copied from a file in `results/` (checked by
`python test_explain_numbers.py`). Data: lightning 15–25 July 2024, one season only.

**1. Data.** Lightning flashes from the GOES satellite (GLM), lightning-caused fires
from US (WFIGS) and Canadian (NFDB) fire records, weather from Open-Meteo and
terrain height. The land is cut into ~10 km squares (0.1°). Each square on each
day with lightning is one example: **298354** examples in four regions.

**2. Features.** For each example the model looks at a few plain facts: how dry
the air is after the storm (`rhmin_after`), how strong the lightning was
(`log_energy`), how many days without rain came before (`dry_days`), how much rain
fell in the storm, wind, soil moisture and how hilly the land is. Removing the most
useful one (`rhmin_after`) drops the sleeping-fire AUC by **0.0843**
(`feat_importance.csv`). A fire is "sleeping" (holdover) when it was found more
than 24 hours after the strike.

**3. Logistic regression.** One weight per feature; the weighted sum becomes a
probability (`train.py`). It is simple on purpose: a judge can read every weight.

**4. Test on a region it never saw.** The model is trained on three regions and
tested on the fourth, so it cannot memorise the place. AUC for a sleeping fire
(0.5 = guessing, 1.0 = perfect), `calibration.json → holdover.raw`:

| Region | AUC | 95% interval |
|---|---|---|
| Western US | 0.7142 | 0.683–0.748 |
| Western Canada | 0.7129 | 0.661–0.759 |
| Eastern Canada | 0.644 | 0.522–0.758 |
| Eastern US | 0.7035 | 0.488–0.863 |
| Mean | 0.6936 | |

Eastern Canada and the eastern US have very few fires, so their intervals are wide.

**5. Zones ×2 / ×4 / ×8.** The map draws only squares where the chance is 2, 4 or
8 times the region's own average. Lift = how many times more sleeping fires fall
in the zone than if the zone were drawn at random (`lift_boot.csv`, 1000 resamples
of storm days):

| Region, level | Share of struck land | Lift | 95% interval |
|---|---|---|---|
| Western US, ×2 | 0.1087 | 3.71 | 2.49–4.29 |
| Western US, ×4 | 0.0278 | 9.11 | 5.57–10.55 |
| Western Canada, ×2 | 0.1227 | 3.19 | 2.28–4.81 |
| Eastern Canada, ×2 | 0.1251 | 1.68 | 0.76–2.99 |

Honest limits: only 11 storm days of one summer; in eastern Canada the lift is not
proven (interval goes below 1), and the eastern US had only 3 sleeping fires.
