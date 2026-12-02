"""test_how_glossary.py - THE GLOSSARY HAS EVERY TERM (en in docs/HOW_IT_WORKS.md, uk in README.md)
What: docs/HOW_IT_WORKS.md must have a "glossary" section with all 7 terms the project uses
  (logistic regression, holdover, AUC, Brier, Platt, lift, bootstrap), and README.md must have
  the same 7 terms in its Ukrainian glossary section.
Input:  docs/HOW_IT_WORKS.md, README.md
Output: "OK ..." or a list of missing terms (exit code 1)
Run:    python backend/tests/test_how_glossary.py   (also part of check_all.py)

Словник: у HOW_IT_WORKS.md (англ.) і в README.md (укр.) є всі 7 термінів.
"""
import re
import sys

from sleeping_fire import paths

EN = ["Logistic regression", "Holdover", "AUC", "Brier", "Platt", "Lift", "Bootstrap"]
UK = ["Логістична регресія", "Спляча пожежа", "AUC", "Brier", "Platt", "Підсилення", "Бутстреп"]


def section(text, title_re):
    """Text of the first '## ' section whose title matches title_re ('' if there is none)."""
    m = re.search(r"^## [^\n]*" + title_re + r"[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S | re.I)
    return m.group(1) if m else ""


def missing(body, terms):
    """Terms that are not a bold entry (**term ...**) of the section."""
    bold = " ".join(re.findall(r"\*\*(.+?)\*\*", body)).lower()
    return [t for t in terms if t.lower() not in bold]


def main():
    en = section(open(paths.DOCS / "HOW_IT_WORKS.md", encoding="utf-8").read(), "glossary")
    uk = section(open(paths.ROOT / "README.md", encoding="utf-8").read(), "Словник")
    problems = []
    if not en:
        problems.append("HOW_IT_WORKS.md: no glossary section")
    if not uk:
        problems.append("README.md: no Словник section")
    if en and missing(en, EN):
        problems.append(f"HOW_IT_WORKS.md glossary misses {missing(en, EN)}")
    if uk and missing(uk, UK):
        problems.append(f"README.md Словник misses {missing(uk, UK)}")
    if problems:
        print("FAIL: " + "; ".join(problems))
        sys.exit(1)
    print(f"OK: glossary en {len(EN)} of {len(EN)} terms, uk {len(UK)} of {len(UK)}")


if __name__ == "__main__":
    main()
