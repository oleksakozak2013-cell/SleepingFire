"""Check that every number in EXPLAIN.md is found in results/*.json or results/*.csv.

Numbers with a decimal point (or 4+ digits) are checked; small integers like
step numbers, x2/x4/x8 and "24 hours" are skipped.
EXPLAIN.uk.md is checked the same way, and both READMEs must use the glossary words.

Input:  EXPLAIN.md, EXPLAIN.uk.md, README.md, README.en.md, results/*.json, results/*.csv
Output: "ok: ..." lines, or the first problem; exit code 0 / 1
Run:    python backend/tests/test_explain_numbers.py
"""
import glob
import re
import sys
from sleeping_fire import paths

text = open(paths.DOCS / "EXPLAIN.md", encoding="utf-8").read()
pool = ""
for path in glob.glob(str(paths.RESULTS / "*.json")) + glob.glob(str(paths.RESULTS / "*.csv")):
    pool += open(path, encoding="utf-8", errors="ignore").read() + "\n"
pool_nums = set(re.findall(r"\d+(?:\.\d+)?", pool))
# the live model's example count is a result too (since 03.12 it includes satellite-labelled Mexico,
# which calibration.json does not count): take it from backend/trained/model.json
pool_nums.add(str(__import__("json").load(open(paths.MODEL, encoding="utf-8"))["cells"]))
skip = {"2024", "1000", "0.5", "1.0"}  # date, resample count, AUC scale words


def numbers(body):
    """Numbers worth checking: with a decimal point, or 4+ digits."""
    return {n for n in re.findall(r"\d+(?:\.\d+)?", body)
            if "." in n or len(n) >= 4} - skip


# Ukrainian text writes decimals with a comma (0,7142): read it as 0.7142.
uk_text = open(paths.DOCS / "EXPLAIN.uk.md", encoding="utf-8").read()
uk_text = re.sub(r"(\d),(\d)", r"\1.\2", uk_text)

for name, body in (("EXPLAIN.md", text), ("EXPLAIN.uk.md", uk_text)):
    wanted = numbers(body)
    missing = sorted(n for n in wanted if n not in pool_nums)
    if missing:
        print(f"NOT FOUND in results ({name}):", missing)
        sys.exit(1)
    print(f"ok: {len(wanted)} numbers in {name} found in results/")

# Both versions must tell the same story with the same numbers.
only_en = sorted(numbers(text.split("## Словник")[0]) - numbers(uk_text))
if only_en:
    print("numbers in EXPLAIN.md but not in EXPLAIN.uk.md:", only_en)
    sys.exit(1)
if "## Словник" not in uk_text:
    print("EXPLAIN.uk.md has no glossary section")
    sys.exit(1)
print("ok: EXPLAIN.uk.md has the same numbers as EXPLAIN.md")

# The example count must be the live model's, not an old one (СВІТ-67).
import json
cells = str(json.load(open(paths.MODEL, encoding="utf-8"))["cells"])
for name, body in (("EXPLAIN.md", text), ("EXPLAIN.uk.md", uk_text)):
    if f"**{cells}**" not in body:
        print(f"{name} does not say **{cells}** examples (cells in model.json)")
        sys.exit(1)
print(f"ok: both EXPLAIN files say {cells} examples, as model.json")

# Glossary words must appear in both READMEs (jury reads README first).
GLOSSARY = {
    "README.md": ["AUC", "підсилення", "сплячі", "бутстреп", "своєї бази"],
    "README.en.md": ["AUC", "lift", "holdover", "bootstrap", "own base"],
}
if "## Glossary" not in text or "## Словник" not in text:
    print("EXPLAIN.md has no glossary section")
    sys.exit(1)
for readme, words in GLOSSARY.items():
    body = open(readme, encoding="utf-8").read().lower()
    absent = [w for w in words if w.lower() not in body]
    if absent:
        print(f"glossary words not used in {readme}:", absent)
        sys.exit(1)
print("ok: glossary words used in both READMEs")
