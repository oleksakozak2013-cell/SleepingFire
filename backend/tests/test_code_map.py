"""docs/CODE_MAP.md must match the real files of the project.

Two rules, so the code map for the GENIUS jury never goes stale:
  1. every file named in CODE_MAP.md (`*.py`, `*.sh`, `*.js`, `*.html`, written as a path
     from the project folder, like `backend/sleeping_fire/cells.py`) exists;
  2. every *.py in backend/ (except __init__.py) and every file in backend/jobs/ and
     frontend/src/ is named in CODE_MAP.md (a new file without its line is an error);
  3. every step of `python -m sleeping_fire` (STEPS in __main__.py) has a table row
     "| `python -m sleeping_fire <step>` | what a person sees |" with a real sentence;
  4. every step is named in the "whole path" picture (between <!-- flow --> markers).
Input:  docs/CODE_MAP.md and the files of the project
Output: "OK ..." or what is missing
Run: python backend/tests/test_code_map.py   (exit 1 on any problem)
"""
import glob
import os
import re
import sys

from sleeping_fire import paths

SCRIPT_EXT = (".py", ".sh", ".js", ".html")
ROOT = str(paths.ROOT)


def project_files():
    """Files that must have a line in the map, as paths from the project folder."""
    found = glob.glob(os.path.join(ROOT, "backend", "**", "*.py"), recursive=True)
    found += glob.glob(os.path.join(ROOT, "backend", "jobs", "*.sh"))
    found += [p for p in glob.glob(os.path.join(ROOT, "frontend", "src", "**", "*.*"), recursive=True)
              if p.endswith((".html", ".js", ".css"))]
    rel = (os.path.relpath(p, ROOT).replace(os.sep, "/") for p in found)
    return sorted(p for p in rel if not p.endswith("__init__.py"))


def steps_without_view(text):
    """Steps of `python -m sleeping_fire` with no "what you see" row (>= 20 letters) in the map."""
    from sleeping_fire.__main__ import STEPS
    seen = dict(re.findall(r"^\|\s*`python -m sleeping_fire ([\w-]+)`\s*\|\s*(.*?)\s*\|\s*$", text, re.M))
    return [s for s in STEPS if len(seen.get(s, "")) < 20]


def steps_not_in_flow(text):
    """Steps of `python -m sleeping_fire` missing from the data -> map picture."""
    from sleeping_fire.__main__ import STEPS
    m = re.search(r"<!-- flow -->(.*?)<!-- /flow -->", text, re.S)
    if not m:
        return list(STEPS)
    named = set()
    for line in re.findall(r"python -m sleeping_fire (.+)", m.group(1)):
        named.update(w.strip() for w in line.split("|"))
    return [s for s in STEPS if s not in named]


def main():
    text = open(paths.DOCS / "CODE_MAP.md", encoding="utf-8").read()
    not_in_flow = steps_not_in_flow(text)
    if not_in_flow:
        print(f"FAIL: steps missing from the data -> map picture in CODE_MAP.md: {not_in_flow}")
        sys.exit(1)
    no_view = steps_without_view(text)
    if no_view:
        print(f"FAIL: steps with no 'what you see' line in CODE_MAP.md: {no_view}")
        sys.exit(1)
    named = set(re.findall(r"`([^`\s]+)`", text))
    scripts = {n for n in named if n.endswith(SCRIPT_EXT) and "*" not in n and "/" in n}
    missing = sorted(n for n in scripts if not os.path.exists(os.path.join(ROOT, n)))
    files = project_files()
    unmapped = [p for p in files if p not in named]
    if len(scripts) < 20 or missing or unmapped:
        print(f"FAIL: {len(scripts)} files in CODE_MAP.md; missing files: {missing}; "
              f"not in CODE_MAP.md: {unmapped}")
        sys.exit(1)
    print(f"OK: {len(scripts)} files in CODE_MAP.md exist, all {len(files)} project files are mapped")


if __name__ == "__main__":
    main()
