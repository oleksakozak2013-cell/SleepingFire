# Sleeping Fire — the model in 5 steps

Every number below is copied from a file in `results/` (checked by
`python backend/tests/test_explain_numbers.py`). The model learns from 14 storm
seasons of 2020–2024 in the US and Canada, plus Mexico and Central America (May 2024) (list: `trained_on` in `backend/trained/model.json`).

**1. Data.** Lightning flashes from the GOES satellite (GLM), lightning-caused fires
from US (WFIGS) and Canadian (NFDB) fire records, weather from Open-Meteo and
terrain height. The land is cut into ~10 km squares (0.1°). Each square on each
day with lightning is one example: **1023602** examples — **920327** in 14 seasons and **103275** in Mexico.
In Mexico there is no cause-of-fire database, so its fires are satellite hot spots
that came after a strike; they are weaker, so each Mexican example counts half.

**2. Features.** For each example the model looks at a few plain facts: how dry
the air is after the storm (`rhmin_after`), how strong the lightning was
(`log_energy`), how many days without rain came before (`dry_days`), how much rain
fell in the storm, wind, soil moisture and how hilly the land is. Removing the most
useful one (`rhmin_after`) drops the sleeping-fire AUC by **0.0843**
(`feat_importance.csv`). A fire is "sleeping" (holdover) when it was found more
than 24 hours after the strike.

**3. Logistic regression.** One weight per feature; the weighted sum becomes a
probability (`backend/sleeping_fire/model/train.py`). It is simple on purpose: a judge can read every weight.

**4. Test on a season it never saw.** The model is trained on 10 seasons and
tested on the 11th, then again for each season, so it cannot memorise the place or
the year. AUC for a sleeping fire (0.5 = guessing, 1.0 = perfect), `loro_all.json`:

| Season | AUC | 95% interval |
|---|---|---|
| Western US, July 2024 | 0.702 | 0.67–0.731 |
| Western US, August 2024 | 0.696 | 0.657–0.731 |
| Western US, August 2020 | 0.652 | 0.621–0.678 |
| Western US, 2021 | 0.666 | 0.639–0.692 |
| Western US, 2023 | 0.63 | 0.6–0.666 |
| Western Canada, July 2024 | 0.7 | 0.652–0.747 |
| Western Canada, 2023 | 0.719 | 0.694–0.74 |
| Eastern Canada, July 2024 | 0.673 | 0.567–0.777 |
| Eastern Canada, 2023 | 0.586 | 0.541–0.631 |
| Eastern US, July 2024 | 0.628 | 0.466–0.715 |
| Eastern US, 2022 | 0.812 | 0.753–0.873 |

Eastern Canada 2024 and the eastern US 2024 have very few fires, so their intervals are wide.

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

Honest limits: the zone lift is measured on the demo storm only (11 days of July 2024); in eastern Canada the lift is not
proven (interval goes below 1), and the eastern US had only 3 sleeping fires.

**Does the model see late and large fires?** Yes, though late ones a little worse
(`auc_by_delay.json`, `auc_by_size.json`, seasons the model never saw). Fires found
on the first day after the strike: AUC 0.721 (0.711–0.731). Day 4 and later: 0.662
(0.647–0.679) — these are the sleeping fires that wake up late, and the model still
ranks them above squares without a fire. Small fires (under 10 ha): 0.695
(0.687–0.704); large ones (10 ha and more), which do the most damage: 0.718
(0.697–0.737) — the model sees them no worse than small ones.

## Glossary (for the jury)

Each word below is used in `README.md` and `README.en.md` (checked by
`python backend/tests/test_explain_numbers.py`).

- **AUC** — take one square that got a fire and one that did not; AUC is how often
  the model gives the fire square the higher risk. 0.5 is a coin, 1.0 is perfect.
  Ours for a sleeping fire in the western US (July 2024) is 0.7: right about 7 times in 10.
- **Lift** — how many times more fires fall inside a zone than its share of land
  would give by luck. Western US ×2 covers 0.1087 of struck land but catches
  3.71 times more sleeping fires than that.
- **Holdover (sleeping) fire** — lightning lights a root or peat, it smoulders
  unseen, and the fire is found more than 24 hours after the strike.
- **Bootstrap** — we redraw the storm days at random 1000 times and recompute the
  number each time; the middle 95% of results is the interval (lift 2.49–4.29 for
  western US ×2). A wide interval means few data, not a sure answer.
- **Own base** — each region's average risk on struck squares. Zones are counted
  from it (×2 = twice the region's own base), so a wet region is not compared
  with a dry one.

## Словник (українською)

- **AUC** — беремо клітинку, де була пожежа, і де не було; AUC — як часто модель
  дає першій вищий ризик. 0,5 — монетка, 1 — ідеально. У нас для сплячої на
  заході США близько 0,71: вгадує 7 разів із 10.
- **Підсилення (lift)** — у скільки разів більше пожеж у зоні, ніж дала б її
  частка площі навмання. Зона ×2 на заході США — 11% площі з ударами, а сплячих
  у ній у 3,7 раза більше.
- **Спляча пожежа (holdover)** — блискавка підпалює корінь чи торф, він тліє
  непомітно, і пожежу знаходять понад добу після удару.
- **Бутстреп** — 1000 разів навмання перевибираємо дні грози й рахуємо цифру
  заново; середні 95% результатів — інтервал (підсилення 2,5–4,3 для ×2 на
  заході США). Широкий інтервал — мало даних, а не певна відповідь.
- **Своя база регіону** — середній ризик клітинок з ударами в цьому регіоні.
  Зони рахуються від неї (×2 = удвічі вище за свою базу), тож вологий регіон не
  порівнюють із сухим.
