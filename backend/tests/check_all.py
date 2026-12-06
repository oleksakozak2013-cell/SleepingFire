"""One command to check that the project works (for the GENIUS jury).

What it does:
  1. Compiles every .py file in this folder (finds syntax errors).
  2. Runs test_predict.py      (model.json is complete and sensible, no network).
  3. Runs test_site_numbers.py (numbers on the website match the result files).
  4. Runs test_readme_numbers.py (AUC in README.md / README.en.md match calibration.json).
  5. Runs test_zones.py       (zone x2 lift > 1, map x2 from own base: area <= 40 % and lift > 2,
                               top-15 % area in western US, a few seconds).
  6. Runs test_zone_build.py (zones.build on made-up cells: high-risk spot -> zone,
                               sea and low risk -> no zone, sensible area).
  7. Runs test_calib.py      (model.json still has fire.calib / holdover.calib from calib.py,
                               equal to results/calibration.json; else "run python -m sleeping_fire calibrate").
  8. Runs test_boot.py       (fast bootstrap AUC in calib.boot_ci = roc_auc_score, with ties).
  9. Runs test_why.py        (why() pushes add up to z(cell) - z(average cell), top 2 named).
 10. Runs test_why_labels.py (every model feature has en/uk hi/lo words in build_site.WHY).
 11. Runs test_how_files.py (every script in the HOW_IT_WORKS.md "Files" table exists).
 12. Runs test_explain_numbers.py (every decimal number in EXPLAIN.md is in results/*.json|csv,
                               so stale numbers after calib.py / lift_boot.py are caught).
 12b. Runs test_late_big_numbers.py (late/big fires paragraph in HOW_IT_WORKS.md = results/auc_by_*.json).
 13. Runs test_pack.py       (map borders: pack() in build_site + JS unpack() keep every
                               point within 0.0005 deg / 0.05 deg).
 14. Runs test_code_map.py   (CODE_MAP.md names every root .py and only real scripts).
 15. Runs test_docstrings.py (every root .py says in English: what, input, output, run).
 16. Runs test_fig_langs.py  (About page pictures come in en/uk pairs with the same numbers).
 17. Runs test_phone_layout.py (4 pages fit a 375 px phone, text >= 14 px; SKIP without Chrome).
 17b. Runs test_research_index.py (docs/RESEARCH.md lists every experiment).
 17c. Runs test_accuracy_table.py (results/accuracy_table.csv and README accuracy line = loro_all.json).
 18. Runs summary_png.py      (redraws results/summary.png from the json files;
                                the picture shown at the top of both READMEs).
Input:  the files of this folder (code, model.json, results, site data); no network.
Output: one line per check, then every WARNING line the tests printed (stale demo,
        stale own_base.json ...) in one block, so it is not lost, and a summary "N of N OK".
Exit code: 0 if everything passed, 1 if anything failed.

Usage:  python backend/tests/check_all.py
"""
import glob
import os
import py_compile
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))     # backend/tests
BACKEND = os.path.dirname(HERE)
ROOT = os.path.dirname(BACKEND)
TESTS = ["test_predict.py", "test_site_numbers.py", "test_readme_numbers.py", "test_zones.py",
         "test_zone_build.py", "test_calib.py", "test_one_season.py", "test_boot.py", "test_why.py", "test_why_labels.py", "test_how_files.py",
         "test_explain_numbers.py", "test_late_big_numbers.py", "test_pack.py", "test_code_map.py",
         "test_docstrings.py", "test_fig_langs.py", "test_phone_layout.py", "test_how_glossary.py", "test_research_index.py",
         "test_accuracy_table.py", "../figures/summary_png.py"]


WARNINGS = []  # "WARNING" lines collected from the tests' output


def check_compile():
    """Step 1: every .py file must compile."""
    bad = []
    files = sorted(glob.glob(os.path.join(BACKEND, "**", "*.py"), recursive=True))
    for path in files:
        try:
            py_compile.compile(path, doraise=True)
        except py_compile.PyCompileError as e:
            bad.append(f"{os.path.basename(path)}: {e.msg.strip()}")
    return not bad, f"{len(files)} .py files compile" if not bad else "; ".join(bad)


def check_test(name):
    """Steps 2-6: run a script; it passes if its exit code is 0."""
    # PYTHONPATH: works even before "pip install -e backend"
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH=BACKEND + os.pathsep + os.environ.get("PYTHONPATH", ""))
    r = subprocess.run([sys.executable, os.path.join(HERE, name)], cwd=ROOT, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=env)
    out = (r.stdout + r.stderr).strip().splitlines()
    last = out[-1] if out else ""
    WARNINGS.extend(f"{name}: {line.strip()}" for line in out if "WARNING" in line)
    return r.returncode == 0, last


def main():
    checks = [("compile", check_compile)] + [(os.path.basename(t), lambda t=t: check_test(t)) for t in TESTS]
    passed = 0
    for name, fn in checks:
        ok, info = fn()
        passed += ok
        print(f"[{'OK' if ok else 'FAIL'}] {name}: {info}")
    if WARNINGS:
        print()
        print(f"{len(WARNINGS)} warning(s):")
        for w in WARNINGS:
            print(f"  - {w}")
    print(f"{passed} of {len(checks)} OK")
    sys.exit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()
