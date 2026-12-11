"""docs/CODE_MAP.md must match the real files of the project.

Two rules, so the code map for the GENIUS jury never goes stale:
  1. every file named in CODE_MAP.md (`*.py`, `*.sh`, `*.js`, `*.html`, written as a path
     from the project folder, like `backend/sleeping_fire/cells.py`) exists;
  2. every *.py in backend/ (except __init__.py) and every file in backend/jobs/ and
     frontend/src/ is named in CODE_MAP.md (a new file without its line is an error);
  3. every step of `python -m sleeping_fire` (STEPS in __main__.py) has a table row
     "| `python -m sleeping_fire <step>` | what a person sees |" with a real sentence;
  4. every step is named in the "whole path" picture (between <!-- flow --> markers);
  5. every step has its command in the "How it works" table of README.md and README.en.md;
  6. every file and function in the "one strike" chain (between <!-- chain --> markers)
     exists: the file is there and has `def <function>(`;
  7. every backend/figures/*.py is named in section "## 3. Pictures for the jury".
Input:  docs/CODE_MAP.md, README.md, README.en.md and the files of the project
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


def steps_not_in_readme(name):
    """Steps of `python -m sleeping_fire` missing from the 'How it works' table of one README."""
    from sleeping_fire.__main__ import STEPS
    text = open(paths.ROOT / name, encoding="utf-8").read()
    m = re.search(r"^## How it works.*?(?=^## )", text, re.S | re.M)
    named = set(re.findall(r"`python -m sleeping_fire ([\w-]+)`", m.group(0) if m else ""))
    return [s for s in STEPS if s not in named]


def broken_chain(text):
    """Rows of the "one strike" chain whose file or function does not exist; [] if all real."""
    m = re.search(r"<!-- chain -->(.*?)<!-- /chain -->", text, re.S)
    if not m:
        return ["no <!-- chain --> block"]
    rows = re.findall(r"^\|[^|]+\|\s*`([^`]+)`\s*\|\s*`(\w+)`\s*\|", m.group(1), re.M)
    bad = []
    for path, func in rows:
        full = os.path.join(ROOT, path)
        if not os.path.exists(full) or f"def {func}(" not in open(full, encoding="utf-8").read():
            bad.append(f"{path}:{func}")
    return bad if len(rows) >= 8 else bad + [f"only {len(rows)} rows"]


def figures_not_in_section(text):
    """backend/figures/*.py scripts missing from the "Pictures for the jury" section."""
    part = text.split("## 3. Pictures for the jury", 1)[-1].split("\n## ", 1)[0]
    figs = glob.glob(os.path.join(ROOT, "backend", "figures", "*.py"))
    rel = (os.path.relpath(p, ROOT).replace(os.sep, "/") for p in figs)
    return sorted(p for p in rel if not p.endswith("__init__.py") and f"`{p}`" not in part)


def main():
    bad = broken_chain(open(paths.DOCS / "CODE_MAP.md", encoding="utf-8").read())
    if bad:
        print(f"FAIL: the 'one strike' chain in CODE_MAP.md names what does not exist: {bad}")
        sys.exit(1)
    for readme in ("README.md", "README.en.md"):
        lost = steps_not_in_readme(readme)
        if lost:
            print(f"FAIL: steps missing from the 'How it works' table of {readme}: {lost}")
            sys.exit(1)
    text = open(paths.DOCS / "CODE_MAP.md", encoding="utf-8").read()
    not_in_flow = steps_not_in_flow(text)
    if not_in_flow:
        print(f"FAIL: steps missing from the data -> map picture in CODE_MAP.md: {not_in_flow}")
        sys.exit(1)
    no_fig = figures_not_in_section(text)
    if no_fig:
        print(f"FAIL: pictures missing from 'Pictures for the jury' in CODE_MAP.md: {no_fig}")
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
