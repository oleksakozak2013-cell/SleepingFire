"""CODE_MAP.md must match the real scripts in this folder.

Two rules, so the code map for the GENIUS jury never goes stale:
  1. every script named in CODE_MAP.md (`*.py`, `*.sh`, `*.js`, `*.html`) exists;
  2. every *.py file in the root of this folder is named in CODE_MAP.md
     (a new script without its line in the map is an error).
Input:  CODE_MAP.md and the file names in this folder
Output: "OK ..." or what is missing
Run: python backend/tests/test_code_map.py   (exit 1 on any problem)
"""
import glob
import os
import re
import sys
from sleeping_fire import paths

HERE = str(paths.ROOT)
SCRIPT_EXT = (".py", ".sh", ".js", ".html")

text = open(paths.DOCS / "CODE_MAP.md", encoding="utf-8").read()
named = set(re.findall(r"`([^`\s]+)`", text))
scripts = {n for n in named if n.endswith(SCRIPT_EXT) and "*" not in n}

missing = sorted(n for n in scripts if not os.path.exists(os.path.join(HERE, n)))
root_py = sorted(os.path.basename(p) for p in glob.glob(os.path.join(HERE, "*.py")))
unmapped = [p for p in root_py if p not in named]

if len(scripts) < 20 or missing or unmapped:
    print(f"FAIL: {len(scripts)} scripts in CODE_MAP.md; missing files: {missing}; "
          f"not in CODE_MAP.md: {unmapped}")
    sys.exit(1)
print(f"OK: {len(scripts)} scripts in CODE_MAP.md exist, all {len(root_py)} root .py files are mapped")
