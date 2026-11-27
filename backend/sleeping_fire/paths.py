"""WHERE EVERY FILE LIVES (one place for all folder names)

What: every script asks this module for a path instead of typing "results/..." by hand,
  so the project works from any folder and a folder can be renamed in one line.
Input: nothing
Output: Path constants and two helpers, data_dir(region) and results_dir(region)
Run: not run by itself, the other modules import it

Де лежить кожен файл. Скрипти беруть шляхи звідси, а не пишуть їх руками.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # the project folder (sleeping-fire/)

# Inputs we download (big, not in git)
DATA = ROOT / "data"                                 # data/<region>/flashes.csv, fires.csv, weather.csv ...
COMMON = DATA / "common"                             # world borders (Natural Earth), shared by all regions
DEMO_DATA = DATA / "oregon_2024"                     # the first storm (Oregon, July 2024), used by the storm player
CACHE = ROOT / "cache"                               # downloaded hours of lightning, weather, terrain tiles

# What the model learned
TRAINED = ROOT / "backend" / "trained"
MODEL = TRAINED / "model.json"                       # train.py + calibrate.py
OWN_BASE = TRAINED / "own_base.json"                 # base_rate.py

# Results and evidence for the jury (in git)
RESULTS = ROOT / "results"                           # calibration.json, lift_boot.csv, pictures ...
REGIONS_RESULTS = RESULTS / "regions"                # results/regions/<region>/cells.csv ...
FORECAST = RESULTS / "forecast"                      # risk.json (today), demo.json (July 2024 storm)
RISK = FORECAST / "risk.json"
DEMO = FORECAST / "demo.json"
FLASHES = FORECAST / "flashes.json"

# Website
FRONTEND = ROOT / "frontend"
SITE_DATA = FRONTEND / "data"                        # json the backend writes for the pages
SITE_OUT = FRONTEND / "dist"                         # finished pages (what we publish)

DOCS = ROOT / "docs"
LOGS = ROOT / "logs"                                 # *.log of long jobs (not in git)


def region_name(region):
    """'west', 'results_west' or 'data_west' -> 'west' (old result files still use the long keys)."""
    for prefix in ("results_", "data_"):
        if region.startswith(prefix):
            return region[len(prefix):]
    return region


def data_dir(region):
    """Folder with the downloaded data of one region: data/<region>/."""
    return DATA / region_name(region)


def results_dir(region):
    """Folder with the results of one region: results/regions/<region>/."""
    return REGIONS_RESULTS / region_name(region)
