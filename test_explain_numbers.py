"""Check that every number in EXPLAIN.md is found in results/*.json or results/*.csv.

Numbers with a decimal point (or 4+ digits) are checked; small integers like
step numbers, x2/x4/x8 and "24 hours" are skipped.
"""
import glob
import re
import sys

text = open("EXPLAIN.md", encoding="utf-8").read()
pool = ""
for path in glob.glob("results/*.json") + glob.glob("results/*.csv"):
    pool += open(path, encoding="utf-8", errors="ignore").read() + "\n"
pool_nums = set(re.findall(r"\d+(?:\.\d+)?", pool))

wanted = [n for n in re.findall(r"\d+(?:\.\d+)?", text)
          if "." in n or len(n) >= 4]
skip = {"2024", "1000", "0.5", "1.0"}  # date, resample count, AUC scale words
missing = sorted({n for n in wanted if n not in skip and n not in pool_nums})
if missing:
    print("NOT FOUND in results:", missing)
    sys.exit(1)
print(f"ok: {len(set(wanted) - skip)} numbers in EXPLAIN.md found in results/")
