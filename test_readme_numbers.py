"""Guard: the AUC numbers in README.md / README.en.md must match calib.py results.

Input:  results/calibration.json (calib.py: fire.raw and holdover.raw AUC per region)
        README.md (Ukrainian, decimal comma), README.en.md (English, decimal point)
Output: "OK" and exit 0, or a list of missing numbers and exit 1.

Usage:  python test_readme_numbers.py
"""
import json
import os
import sys
if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
REGS = ["results_west", "results_canada", "results_canada_east", "results_east_us"]


def expected():
    """Numbers as the README writes them: 3 decimals, point (en) or comma (uk)."""
    cal = json.load(open(os.path.join(HERE, "results", "calibration.json"), encoding="utf-8"))
    f3 = lambda x: f"{x:.3f}"
    out = {}
    fire = cal["fire"]["raw"]
    for r in REGS:
        lo, hi = fire["auc_ci95_by_region"][r]
        out[f"fire {r}"] = f"{f3(fire['auc_by_region'][r])}** ({f3(lo)}–{f3(hi)})"
    out["fire mean"] = f"**{f3(fire['auc_region_mean'])}**"
    hold = cal["holdover"]["raw"]
    out["holdover regions"] = " / ".join(f3(hold["auc_by_region"][r]) for r in REGS)
    out["holdover mean"] = f"**{f3(hold['auc_region_mean'])}**"
    return out


def check_list():
    """TESTS from check_all.py, read with ast (no import, so nothing runs)."""
    import ast
    tree = ast.parse(open(os.path.join(HERE, "check_all.py"), encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "TESTS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("FAIL: TESTS list not found in check_all.py")


def checks_table_problems(page, text, tests):
    """README must say 'N of N' (N = tests + compile) and name every test file."""
    n = len(tests) + 1
    out = []
    if f"{n} of {n} OK" not in text:
        out.append(f"{page}: '{n} of {n} OK' not found (check_all.py has {n} checks)")
    for t in tests:
        if f"`{t}`" not in text:
            out.append(f"{page}: check `{t}` is missing from the checks table")
    return out


def main():
    exp = expected()
    tests = check_list()
    bad = []
    for page, comma in [("README.md", True), ("README.en.md", False)]:
        text = open(os.path.join(HERE, page), encoding="utf-8").read()
        for name, s in exp.items():
            want = s.replace(".", ",") if comma else s
            if want not in text:
                bad.append(f"{page}: {name} — '{want}' not found")
        bad += checks_table_problems(page, text, tests)
    if bad:
        print("FAIL: README differs from results/calibration.json or check_all.py")
        print("\n".join(bad))
        sys.exit(1)
    print(f"OK: {len(exp)} AUC numbers × 2 READMEs match calibration.json; "
          f"{len(tests) + 1} checks listed")


if __name__ == "__main__":
    main()
