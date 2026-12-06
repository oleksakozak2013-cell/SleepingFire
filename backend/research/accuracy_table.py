"""ACCURACY TABLE FOR THE GENIUS JURY (СВІТ-96): region -> fire / sleeping-fire AUC with 95% interval
What it does: turns the leave-one-region-out results (results/loro_all.json, made by
  loro_all.py) into one flat table a person can open in a spreadsheet, and prints the
  one-line summary used in README.md / README.en.md (lowest and highest AUC among the
  regions the model trusts). Does NOT retrain anything: rerun loro_all.py first if the
  model changed.
Input:  results/loro_all.json
Output: results/accuracy_table.csv (one row per region) and the summary lines on screen.
Run:    python backend/research/accuracy_table.py

Таблиця точності для журі: регіон -> AUC пожежі й сплячої з 95% бутстреп-інтервалом.
"""
import csv
import json

from sleeping_fire import paths

SOURCE = paths.RESULTS / "loro_all.json"
OUT = paths.RESULTS / "accuracy_table.csv"
COLUMNS = ["region", "fires", "sleeping", "fire_auc", "fire_lo", "fire_hi",
           "sleeping_auc", "sleeping_lo", "sleeping_hi", "in_training"]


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
                    "sleeping_hi": r["holdover_ci95"][1], "in_training": bool(r["in_training"])})
    return sorted(out, key=lambda x: -x["sleeping_auc"])


def write_csv(table, path=OUT):
    """Save the table as CSV."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(table)


def extremes(table, col):
    """(lowest row, highest row) by column `col` among regions used in training."""
    used = [r for r in table if r["in_training"]]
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
    print(f"{len(used)} regions in training, {len(table) - len(used)} below the bar")
    for col, lo, hi in (("fire_auc", "fire_lo", "fire_hi"), ("sleeping_auc", "sleeping_lo", "sleeping_hi")):
        for tag, r in zip(("min", "max"), extremes(table, col)):
            print(f"  {col} {tag}: {r['region']} {r[col]:.3f} [{r[lo]:.2f}-{r[hi]:.2f}] "
                  f"fires={r['fires']} sleeping={r['sleeping']}")
    for r in table:
        if not r["in_training"]:
            print(f"  not in training: {r['region']} fire {r['fire_auc']:.3f} sleeping {r['sleeping_auc']:.3f}")


def main():
    table = rows(load())
    write_csv(table)
    print_summary(table)
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
