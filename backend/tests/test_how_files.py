"""Every script named in the "Files" table of HOW_IT_WORKS.md must exist.

Keeps the one-page explanation for the GENIUS jury honest when files are renamed.
Input:  HOW_IT_WORKS.md and the file names in this folder
Output: "OK ..." or the missing files
Run: python backend/tests/test_how_files.py   (exit 1 if a named file is missing)
"""
import os
import re
import sys
from sleeping_fire import paths

HERE = str(paths.ROOT)
text = open(paths.DOCS / "HOW_IT_WORKS.md", encoding="utf-8").read()
part = text.split("## Files", 1)
if len(part) < 2:
    print("FAIL: no '## Files' section in HOW_IT_WORKS.md")
    sys.exit(1)
rows = [line for line in part[1].splitlines() if line.startswith("| `")]
names = [re.match(r"\| `([^`]+)`", r).group(1) for r in rows]
missing = [n for n in names if not os.path.exists(os.path.join(HERE, n))]
if len(names) < 10 or missing:
    print(f"FAIL: {len(names)} files listed, missing: {missing}")
    sys.exit(1)
print(f"OK: {len(names)} files in HOW_IT_WORKS.md exist")
