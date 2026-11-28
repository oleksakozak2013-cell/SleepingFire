"""ONE COMMAND FOR EVERY STEP OF SLEEPING FIRE

What: runs one step of the pipeline by its name, so nobody has to remember where a file is.
Input: the step name and its own options, for example: predict --at 2024-07-17T06
Output: whatever that step writes (see the table below and docs/CODE_MAP.md)
Run: python -m sleeping_fire            (lists the steps)
     python -m sleeping_fire <step> [options]

Steps in the order the pipeline runs them. SF_REGION=canada picks another region.
"""
import importlib
import sys

STEPS = {  # step name: (module, what it does)
    # 1. download the data of one region (SF_REGION)
    "lightning":         ("sources.lightning", "lightning strikes from the GOES GLM satellite (the Americas)"),
    "lightning-meteosat": ("sources.lightning_meteosat", "lightning from Meteosat LI (Europe, Africa; needs .eumetsat_key)"),
    "fires-usa":         ("sources.fires_usa", "USA fires caused by lightning (WFIGS)"),
    "fires-canada":      ("sources.fires_canada", "Canada fires caused by lightning (NFDB)"),
    "fires-inpe":        ("sources.fires_inpe", "open South America hot spots (INPE, no key) for satellite labels"),
    "fires-satellite":   ("sources.fires_satellite", "fire labels from satellite hot spots where no fire database exists"),
    "weather":           ("sources.weather", "hourly weather and soil moisture at every strike (Open-Meteo)"),
    "weather-history":   ("sources.weather_history", "dry days before the storm, wind after it"),
    "terrain":           ("sources.terrain", "height and relief of every cell"),
    # 2. turn the data into examples and teach the model
    "cells":             ("cells", "match fires to strikes -> results/regions/<region>/cells.csv"),
    "train":             ("model.train", "train the model on all regions -> backend/trained/model.json"),
    "calibrate":         ("model.calibrate", "honest percentages and AUC -> results/calibration.json"),
    "base-rate":         ("model.base_rate", "base rate of every region -> backend/trained/own_base.json"),
    # 3. forecast for today and the website
    "fires-live":        ("sources.fires_live", "fires burning right now (NASA FIRMS)"),
    "predict":           ("model.predict", "today's strikes + weather -> risk of every cell"),
    "zones":             ("map.zones", "cell risks -> smooth risk zones for the map"),
    "timeline":          ("map.timeline", "hour-by-hour storm player for the map"),
    "knowledge":         ("site.knowledge", "facts for the 'Ask Sleeping Fire' helper"),
    "site":              ("site.build", "data for the website + the finished pages in frontend/dist/"),
    "land":              ("geo.land", "drop sea cells from ready forecast files"),
    "forest":            ("geo.forest", "share of forest, grass and rainforest in every cell (world map)"),
}


def show_steps():
    print("python -m sleeping_fire <step> [options]\n")
    for name, (_, what) in STEPS.items():
        print(f"  {name:<19} {what}")


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in STEPS:
        show_steps()
        sys.exit(0 if len(sys.argv) < 2 else 2)
    step = sys.argv.pop(1)                       # the step's own options stay in sys.argv
    sys.argv[0] = f"sleeping_fire {step}"
    module = importlib.import_module("sleeping_fire." + STEPS[step][0])
    module.main()


if __name__ == "__main__":
    main()
