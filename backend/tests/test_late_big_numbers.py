"""Check the "late and big fires" paragraph in HOW_IT_WORKS.md against the result files.

Every group in results/auc_by_delay.json and results/auc_by_size.json must appear in the
paragraph with its fire count, AUC and 95 % range, so the text cannot go stale.

Input:  docs/HOW_IT_WORKS.md (between late-big markers), results/auc_by_delay.json,
        results/auc_by_size.json
Output: "ok: ..." line, or the missing numbers; exit code 0 / 1
Run:    python backend/tests/test_late_big_numbers.py
"""
import json
import re
import sys
from sleeping_fire import paths


def paragraph():
    """Text between the late-big markers in HOW_IT_WORKS.md."""
    text = (paths.DOCS / "HOW_IT_WORKS.md").read_text(encoding="utf-8")
    found = re.search(r"<!-- late-big:start -->(.*?)<!-- late-big:end -->", text, re.S)
    return found.group(1) if found else None


def expected():
    """Strings that must be in the paragraph: AUC, range and fire count of every group."""
    wanted = []
    for name in ("auc_by_delay.json", "auc_by_size.json"):
        data = json.loads((paths.RESULTS / name).read_text(encoding="utf-8"))
        for group in data["groups"].values():
            low, high = group["auc_fire_model_ci95"]
            wanted += [f"{group['auc_fire_model']:g}", f"({low:g}–{high:g}", f"{group['fires']} fires"]
    return wanted


def main():
    body = paragraph()
    if body is None:
        print("FAIL: no late-big paragraph in HOW_IT_WORKS.md")
        sys.exit(1)
    missing = [s for s in expected() if s not in body]
    if missing:
        print("NOT FOUND in HOW_IT_WORKS.md late-big paragraph:", missing)
        sys.exit(1)
    print(f"ok: {len(expected())} late/big numbers match results/auc_by_*.json")


if __name__ == "__main__":
    main()
