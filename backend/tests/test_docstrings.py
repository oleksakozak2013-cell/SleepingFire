"""Guard: every backend *.py explains itself in English (for the GENIUS jury).

A module docstring must have, in its English part (the text before the first Ukrainian line):
  1. a first line that says what the file does;
  2. a line starting with "Input" (or "Reads") - what goes in;
  3. a line starting with "Output" (or "Writes") - what comes out;
  4. a line starting with "Run" (or "Usage") with the command that runs it, in it or just
     below it ("python -m sleeping_fire <step>" or "python backend/.../<file>.py"),
     or the words "not run by itself" for a file that is only imported.
A Ukrainian translation may follow the English part. Task ids like "СВ-АМ1" are allowed.
The test sees only whether the lines are there, not whether what they say is true.

Input:  every *.py file in backend/ (read as text, nothing is imported; __init__.py is skipped)
Output: "OK ..." and exit code 0, or one line per bad file and exit code 1
Run:    python backend/tests/test_docstrings.py
"""
import ast
import glob
import os
import re
import sys

from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

BACKEND = paths.ROOT / "backend"
TASK_ID = re.compile(r"СВ-?[А-ЯІЇЄҐ0-9-]*")


def english_part(doc):
    """Lines before the first one with Cyrillic letters (task ids do not count)."""
    lines = []
    for line in doc.splitlines():
        if re.search("[Ѐ-ӿ]", TASK_ID.sub("", line)):
            break
        lines.append(line)
    return "\n".join(lines).strip()


def problems(source, name):
    """What is missing in the docstring of one file (empty list = fine)."""
    doc = ast.get_docstring(ast.parse(source))
    if not doc or not doc.strip():
        return ["no module docstring"]
    text = english_part(doc)
    if not text:
        return ["no English part at the top"]
    out = []
    if len(re.findall(r"[A-Za-z]{2,}", text.splitlines()[0])) < 3:
        out.append("first line does not say what it does")
    if not re.search(r"^[ \t]*(Input|Reads)\b", text, re.M):
        out.append("no Input line")
    if not re.search(r"^[ \t]*(Output|Writes)\b", text, re.M):
        out.append("no Output line")
    run = re.search(r"^[ \t]*(Run|Usage)\b", text, re.M)
    how = text[run.start():] if run else ""
    file_cmd = rf"\bpython\b[^\n]*\b{re.escape(name)}(?!\w)"
    if not re.search(file_cmd + r"|\bpython -m sleeping_fire\b|not run by itself", how):
        out.append(f"no Run line with the command for {name}")
    return out


def main():
    files = sorted(p for p in glob.glob(str(BACKEND / "**" / "*.py"), recursive=True)
                   if os.path.basename(p) != "__init__.py")
    bad = []
    for path in files:
        with open(path, "rb") as f:
            found = problems(f.read(), os.path.basename(path))
        if found:
            bad.append(f"  {os.path.relpath(path, paths.ROOT)}: {'; '.join(found)}")
    if bad or not files:
        print("\n".join(bad))
        print(f"FAIL: {len(bad)} of {len(files)} .py files lack a full English docstring")
        sys.exit(1)
    print(f"OK: all {len(files)} .py files have an English docstring (what, input, output, run)")


if __name__ == "__main__":
    main()
