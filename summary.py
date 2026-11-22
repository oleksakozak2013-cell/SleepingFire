"""One table of all headline numbers for the GENIUS final.

Reads only (trains nothing):
  results/calibration.json         - AUC by region, Brier, skill (leave-one-region-out)
  results/zone_threshold_blur.csv  - how many sleeping fires the map zones catch
  site/data/caught_log.json        - live NASA fires that appeared inside our zones
  site/data/history/zones_*.json   - how many days of live zones we have
Writes: results/summary.md (English, one plain sentence per row).
Run: python summary.py
"""
import csv
import glob
import json
import os

import zones
from caught_chance import caught_places

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = {"results_west": "Western US", "results_canada": "Western Canada",
         "results_canada_east": "Eastern Canada", "results_east_us": "Eastern US"}


def load_json(rel, default=None):
    path = os.path.join(HERE, rel)
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def pct(x):
    return f"{100 * x:.1f}%"


def model_rows(cal):
    rows = []
    for kind, label in [("fire", "Any lightning fire"), ("holdover", "Sleeping (holdover) fire")]:
        block = cal[kind]["calibrated"]
        ci = block.get("auc_ci95_by_region", {})
        for reg, auc in block["auc_by_region"].items():
            lo_hi = f" (95% CI {ci[reg][0]:.2f}-{ci[reg][1]:.2f})" if reg in ci else ""
            rows.append((f"{label}: AUC, {NAMES.get(reg, reg)}", f"{auc:.3f}{lo_hi}",
                         f"Trained on the other regions; in {auc * 100:.0f}% of pairs (one cell burned, "
                         f"one did not) the model ranks the burned cell as riskier."))
        rows.append((f"{label}: AUC, mean of regions", f"{block['auc_region_mean']:.3f}",
                     "0.5 is a coin flip, 1.0 is perfect."))
        rows.append((f"{label}: Brier score", f"{block['brier']:.5f} vs {cal[kind]['brier_lazy']:.5f}",
                     "Error of the percentages, compared with always saying the average chance (lower is better)."))
        rows.append((f"{label}: Brier skill", f"{block['skill']:+.4f}",
                     "Above 0 means the percentages beat the average; near 0 means they are only rough."))
    return rows


def zone_rows():
    path = os.path.join(HERE, "results", "zone_threshold_blur.csv")
    if not os.path.exists(path):
        return []
    # 95% interval of the lift from lift_boot.py (resampling storm days), if it was run.
    boot = {}
    boot_path = os.path.join(HERE, "results", "lift_boot.csv")
    if os.path.exists(boot_path):
        with open(boot_path, encoding="utf-8") as f:
            for b in csv.DictReader(f):
                boot[(b["region"], b["level"])] = (float(b["lo95"]), float(b["hi95"]))
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            # Only the setting the map really uses: blur sigma = zones.SIGMA, small zones under 30 km2 dropped.
            # The map draws the "simple" model, so the other model's rows are skipped.
            if (r["model"] != "simple" or r["how"] != "blur" or abs(float(r["sigma"]) - zones.SIGMA) > 1e-9
                    or r["min_km2"] != "30"):
                continue
            area, caught, lift = (float(r[k] or 0) for k in ("area", "caught", "lift"))
            ci = boot.get((r["region"], r["level"]))
            ci_txt = f" (95% CI {ci[0]:.2f}-{ci[1]:.2f})" if ci and caught > 0 else ""
            rows.append((f"Sleeping-fire zone x{r['level']}, {NAMES.get(r['region'], r['region'])}",
                         f"area {pct(area)}, caught {pct(caught)}, lift {lift:.2f}{ci_txt}",
                         f"Zones cover {pct(area)} of struck land and hold {pct(caught)} of sleeping fires "
                         f"({lift:.1f}x better than random)." if caught > 0 else
                         f"Zones cover {pct(area)} of struck land but caught no sleeping fire here." if area > 0 else
                         "No zone at this level here (the region's chances are all lower)."))
    return rows


def live_rows():
    log = load_json("site/data/caught_log.json", []) or []
    days = sorted(os.path.basename(f)[6:16]
                  for f in glob.glob(os.path.join(HERE, "site", "data", "history", "zones_*.json")))
    since = days[0] if days else "-"
    return [
        ("Live: days of zones collected", f"{len(days)} (since {since})",
         "Every day the map is rebuilt from fresh GOES lightning; the history is kept to check it later."),
        ("Live: NASA fires caught in zones", f"{caught_places(log)} places ({len(log)} sightings)",
         "A NASA FIRMS fire (any cause) appeared inside a zone 1-12 days after the strike; touching 10 km "
         "squares are one place. The comparison with chance is in results/caught_chance.json."),
    ]


def main():
    cal = load_json("results/calibration.json")
    if cal is None:
        raise SystemExit("results/calibration.json missing - run python calib.py first")
    rows = model_rows(cal) + zone_rows() + live_rows()
    lines = ["# Sleeping Fire - headline numbers", "",
             "Generated by `python summary.py` from results/calibration.json, results/zone_threshold_blur.csv, "
             "results/lift_boot.csv and site/data/caught_log.json. Data: lightning 15-25 July 2024 (one season only).", "",
             "| What | Number | What it means |", "|---|---|---|"]
    lines += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    out = os.path.join(HERE, "results", "summary.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"{len(rows)} rows -> {out}")


if __name__ == "__main__":
    main()
