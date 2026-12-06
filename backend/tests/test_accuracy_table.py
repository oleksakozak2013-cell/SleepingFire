"""Guard: the accuracy table and the README accuracy line match results/loro_all.json.

Checks:
  1. results/accuracy_table.csv has one row per region of loro_all.json with the same
     AUC and interval numbers (else "run python backend/research/accuracy_table.py").
  2. The "loro_all.json" line of README.en.md contains the lowest / highest fire and
     sleeping-fire AUC (3 decimals) and their intervals (2 decimals); README.md the same
     with a decimal comma. So a rerun of loro_all.py cannot leave stale numbers there.
  3. The jury picture (backend/figures/accuracy_fig.py) was drawn from this CSV:
     results/accuracy_fig.json == accuracy_table.csv, both png exist (SVIT-98).
  4. Column `reversed` (СВІТ-101): Chaco is reversed (labels are not lightning fires),
     Mexico is not; the map note reads the same CSV.
Input:  results/loro_all.json, results/accuracy_table.csv, README.md, README.en.md
Output: "OK ..." and exit code 0, or what differs and exit code 1
Run:    python backend/tests/test_accuracy_table.py
"""
import csv
import sys

from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(paths.ROOT / "backend" / "research"))
from accuracy_table import OUT, build, summary_numbers  # noqa: E402

NUM_COLS = ["fire_auc", "fire_lo", "fire_hi", "sleeping_auc", "sleeping_lo", "sleeping_hi"]


def check_csv(table):
    """Problems between the CSV on disk and the table made from loro_all.json."""
    if not OUT.exists():
        return [f"{OUT.name} missing"]
    with open(OUT, encoding="utf-8") as f:
        disk = {r["region"]: r for r in csv.DictReader(f)}
    bad = [] if set(disk) == {r["region"] for r in table} else ["regions differ"]
    for r in table:
        d = disk.get(r["region"])
        if d and any(abs(float(d[c]) - r[c]) > 1e-9 for c in NUM_COLS):
            bad.append(f"{r['region']} numbers differ")
    return bad


def readme_line(name):
    """The README line that cites loro_all.json."""
    for line in open(paths.ROOT / name, encoding="utf-8"):
        if "results/loro_all.json" in line and "AUC" in line:
            return line
    return ""


def check_readme(table):
    """Problems: summary numbers missing from either README line."""
    bad = []
    for name, comma in (("README.en.md", False), ("README.md", True)):
        line = readme_line(name)
        for n in summary_numbers(table):
            want = n.replace(".", ",") if comma else n
            if want not in line:
                bad.append(f"{name}: {want} missing")
    return bad


def check_reversed():
    """Problems: Chaco must be marked reversed, Mexico must not (СВІТ-101)."""
    with open(OUT, encoding="utf-8") as f:
        rev = {r["region"]: r.get("reversed") == "True" for r in csv.DictReader(f)}
    bad = [] if rev.get("chaco") is True else ["chaco not marked reversed"]
    return bad + (["mexico_ca marked reversed"] if rev.get("mexico_ca", False) else [])


def check_fig():
    """Problems: the accuracy picture was not drawn from the current CSV."""
    sys.path.insert(0, str(paths.ROOT / "backend" / "figures"))
    import accuracy_fig
    try:
        accuracy_fig.check()
    except (AssertionError, OSError) as e:
        return [f"accuracy picture: {e} - run python backend/figures/accuracy_fig.py"]
    return []


def main():
    table = build()
    bad = check_csv(table) + check_readme(table) + check_fig() + check_reversed()
    if bad:
        print("FAIL accuracy table:", "; ".join(bad), "- run python backend/research/accuracy_table.py, fix README")
        sys.exit(1)
    print(f"OK accuracy table: {len(table)} regions, README lines = loro_all.json")


if __name__ == "__main__":
    main()
