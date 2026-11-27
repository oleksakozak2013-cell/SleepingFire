"""PUT A PAGE TOGETHER FROM THE FRONTEND FILES (a tiny bundler, no libraries)

What: reads a page template from frontend/src/pages/, puts it into frontend/src/layout.html
  and fills the placeholders, so the finished page is ONE file that works without a server
  (claude.ai, GitHub Pages, a double click). The frontend files hold all HTML, CSS and JS;
  this file only glues them together with the data the backend computed.
Placeholders (in any frontend file):
  {{file:css/common.css}}   the text of that file (frontend/src/...), as it is
  {{name}}                  a value the backend passes in (already a string)
  <!-- if name --> ... <!-- endif name -->   kept only when that value is not empty
  <!-- slot head|body|scripts -->            a page template is split into these 3 parts
  Emoji like a lightning bolt are swapped for our own icons (frontend/src/icons.json).
Input: frontend/src/*, values from site/build.py
Output: the HTML text of one page (build.py writes it to frontend/dist/)
Run: not run by itself, site/build.py imports it
"""
import json
import re

from sleeping_fire import paths

SRC = paths.FRONTEND / "src"
PAGE_LINKS = [("index", "home"), ("map", "map"), ("about", "about"), ("settings", "settings")]


def read(rel):
    return (SRC / rel).read_text(encoding="utf-8")


def keep_ifs(html, values):
    """Drop every <!-- if name --> block whose value is empty (inner blocks first)."""
    block = re.compile(r"<!-- if (\w+) -->(.*?)<!-- endif \1 -->", re.S)
    while True:
        new = block.sub(lambda m: m.group(2) if values.get(m.group(1)) else "", html)
        if new == html:
            return html
        html = new


def fill(html, values):
    """{{file:...}} and {{name}} placeholders, in ONE pass: what was put in is never read
    again, so a "{{" inside a JS file or the data cannot break the page."""
    def put(m):
        key = m.group(1)
        return read(key[5:]) if key.startswith("file:") else values[key]
    return re.sub(r"\{\{(file:[\w./-]+|\w+)\}\}", put, keep_ifs(html, values))


def slots(page_html):
    """A page template has three parts: what goes into <head>, the body and the scripts."""
    parts = re.split(r"<!-- slot (head|body|scripts) -->\n?", page_html)
    out = {"head": "", "body": "", "scripts": ""}
    for name, text in zip(parts[1::2], parts[2::2]):
        out[name] = text[:-1] if text.endswith("\n") else text   # the line break before the next slot
    return out


def nav(current):
    return "".join(f'<a class="l{" on" if p == current else ""}" href="{p}.html" data-t="nav_{k}"></a>'
                   for p, k in PAGE_LINKS)


def icons(html):
    """Our own drawn icons instead of emoji (Olexa 08.11: "pictures instead of emoji")."""
    ic = json.loads(read("icons.json"))
    for emoji, name in ic["emoji"]:
        html = html.replace(emoji, ic["icons"][name])
    return html


def page(name, title, texts, values=None):
    """The finished HTML of frontend/src/pages/<name>.html."""
    values = dict(values or {})
    part = {k: fill(v, values) for k, v in slots(read(f"pages/{name}.html")).items()}
    layout = {"title": title, "nav": nav(name), "texts": json.dumps(texts, ensure_ascii=False), **part}
    return icons(fill(read("layout.html"), layout))
