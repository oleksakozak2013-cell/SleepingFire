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


def main():
    exp = expected()
    bad = []
    for page, comma in [("README.md", True), ("README.en.md", False)]:
        text = open(os.path.join(HERE, page), encoding="utf-8").read()
        for name, s in exp.items():
            want = s.replace(".", ",") if comma else s
            if want not in text:
                bad.append(f"{page}: {name} — '{want}' not found")
    if bad:
        print("FAIL: README numbers differ from results/calibration.json")
        print("\n".join(bad))
        sys.exit(1)
    print(f"OK: {len(exp)} AUC numbers × 2 READMEs match calibration.json")


if __name__ == "__main__":
    main()
