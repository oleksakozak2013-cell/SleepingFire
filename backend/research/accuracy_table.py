"""ACCURACY TABLE FOR THE GENIUS JURY (СВІТ-96): region -> fire / sleeping-fire AUC with 95% interval
What it does: turns the leave-one-region-out results (results/loro_all.json, made by
  loro_all.py) into one flat table a person can open in a spreadsheet, and prints the
  one-line summary used in README.md / README.en.md (lowest and highest AUC among the
  regions the model trusts). Does NOT retrain anything: rerun loro_all.py first if the
  model changed.
  СВІТ-101: column `reversed` = fire AUC and the top of its 95% interval are both below 0.5
  (the model ranks fires backwards: satellite labels there are not lightning fires, e.g. Chaco).
  Satellite regions measured only in results/firms_label_filter.json (Chaco, Andes, Mexico)
  are added as extra rows (source=label_filter, sleeping count unknown -> empty, not drawn).
Input:  results/loro_all.json, results/firms_label_filter.json
Output: results/accuracy_table.csv (one row per region) and the summary lines on screen.
Run:    python backend/research/accuracy_table.py

Таблиця точності для журі: регіон -> AUC пожежі й сплячої з 95% бутстреп-інтервалом.
"""
import csv
import json

from sleeping_fire import paths
from sleeping_fire.config import TRAIN_FIRMS

SOURCE = paths.RESULTS / "loro_all.json"
LABEL_FILTER = paths.RESULTS / "firms_label_filter.json"
OUT = paths.RESULTS / "accuracy_table.csv"
COLUMNS = ["region", "fires", "sleeping", "fire_auc", "fire_lo", "fire_hi",
           "sleeping_auc", "sleeping_lo", "sleeping_hi", "in_training", "reversed", "source"]


def is_reversed(r):
    """True when the model is surely backwards there: fire AUC and its 95% upper bound below 0.5."""
    return r["fire_auc"] < 0.5 and r["fire_hi"] < 0.5


def load(path=SOURCE):
    """Regions dict from loro_all.json."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)["regions"]


def rows(regions):
    """One flat row per region, best sleeping-fire AUC first."""
    out = []
    for name, r in regions.items():
        out.append({"region": name, "fires": r["fires"], "sleeping": r["sleeping"],
                    "fire_auc": r["fire"], "fire_lo": r["fire_ci95"][0], "fire_hi": r["fire_ci95"][1],
                    "sleeping_auc": r["holdover"], "sleeping_lo": r["holdover_ci95"][0],
                    "sleeping_hi": r["holdover_ci95"][1], "in_training": bool(r["in_training"]),
                    "source": "loro_all"})
    out.sort(key=lambda x: -x["sleeping_auc"])
    for r in out:
        r["reversed"] = is_reversed(r)
    return out


def extra_rows(known, path=LABEL_FILTER):
    """Satellite regions measured only by firms_label_filter.py (unfiltered labels), not in `known`."""
    if not path.exists():
        return []
    out = []
    for name, r in json.load(open(path, encoding="utf-8"))["regions"].items():
        if name in known:
            continue
        f, h = r["fire"]["all"], r["holdover"]["all"]
        row = {"region": name, "fires": r["fires"], "sleeping": "", "fire_auc": f["auc"],
               "fire_lo": f["ci95"][0], "fire_hi": f["ci95"][1], "sleeping_auc": h["auc"],
               "sleeping_lo": h["ci95"][0], "sleeping_hi": h["ci95"][1], "in_training": name in TRAIN_FIRMS,
               "source": "label_filter"}
        row["reversed"] = is_reversed(row)
        out.append(row)
    return out


def build():
    """The whole table: loro_all regions, then the extra satellite regions."""
    table = rows(load())
    return table + extra_rows({r["region"] for r in table})


def write_csv(table, path=OUT):
    """Save the table as CSV."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(table)


def extremes(table, col):
    """(lowest row, highest row) by column `col` among loro_all regions used in training
    (the README line cites loro_all.json, so the extra satellite rows stay out)."""
    used = [r for r in table if r["in_training"] and r["source"] == "loro_all"]
    return min(used, key=lambda r: r[col]), max(used, key=lambda r: r[col])


def summary_numbers(table):
    """Numbers the README summary must contain, as '0.607' strings (en spelling)."""
    nums = []
    for col, lo, hi in (("fire_auc", "fire_lo", "fire_hi"), ("sleeping_auc", "sleeping_lo", "sleeping_hi")):
        for r in extremes(table, col):
            nums += [f"{r[col]:.3f}", f"{r[lo]:.2f}", f"{r[hi]:.2f}"]
    return nums


def print_summary(table):
    """Print counts and the lowest / highest AUC, for the README line."""
    used = [r for r in table if r["in_training"]]
    print(f"{len(used)} regions in training, {len(table) - len(used)} below the bar or not checked")
    for col, lo, hi in (("fire_auc", "fire_lo", "fire_hi"), ("sleeping_auc", "sleeping_lo", "sleeping_hi")):
        for tag, r in zip(("min", "max"), extremes(table, col)):
            print(f"  {col} {tag}: {r['region']} {r[col]:.3f} [{r[lo]:.2f}-{r[hi]:.2f}] "
                  f"fires={r['fires']} sleeping={r['sleeping']}")
    for r in table:
        if r["reversed"]:
            print(f"  REVERSED (labels not lightning fires): {r['region']} fire {r['fire_auc']:.3f}")
        elif not r["in_training"]:
            print(f"  not in training: {r['region']} fire {r['fire_auc']:.3f} sleeping {r['sleeping_auc']:.3f}")


def main():
    table = build()
    write_csv(table)
    print_summary(table)
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
