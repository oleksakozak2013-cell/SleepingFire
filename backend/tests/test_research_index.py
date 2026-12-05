"""Guard: every experiment in backend/research/ has a row in docs/RESEARCH.md and RESEARCH.uk.md.
What it checks: the jury guide is not missing a new experiment (СВІТ-88).
Input:  backend/research/*.py, docs/RESEARCH.md, docs/RESEARCH.uk.md
Output: "OK ..." and exit code 0, or the missing files and exit code 1
Run:    python backend/tests/test_research_index.py
"""
import sys

from sleeping_fire import paths

sys.path.insert(0, str(paths.ROOT / "backend" / "research"))
import index_research  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def missing(page):
    """Research scripts that have no row in this page."""
    text = page.read_text(encoding="utf-8") if page.exists() else ""
    return [p.name for p in index_research.research_files()
            if f"`backend/research/{p.name}`" not in text]


def main():
    bad = {page.name: missing(page) for page in (index_research.OUT_EN, index_research.OUT_UK)}
    bad = {k: v for k, v in bad.items() if v}
    if bad:
        for name, files in bad.items():
            print(f"FAIL {name} misses: {', '.join(files)} -> run python backend/research/index_research.py")
        sys.exit(1)
    print(f"OK RESEARCH.md / RESEARCH.uk.md list all {len(index_research.research_files())} experiments")


if __name__ == "__main__":
    main()
