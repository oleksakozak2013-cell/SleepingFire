"""Offline test: every language-specific picture on the About page has its pair, with the same numbers.

Input:  site/web/about.html (built by build_site.py), results/night_rh.json and its sources
Output: "OK ..." or the first problem; exit code 1 on a problem.
Run:    python backend/tests/test_fig_langs.py

The About page shows one picture per language (<img class="fig" data-l="en|uk">); CSS hides
the other one. A jury member must never see a picture that exists in only one language,
or an English and a Ukrainian picture that show different numbers. Checks:
  1) the data-l pictures come in pairs: en, then uk, of the same size;
  2) delay histogram (first pair): the coloured pixels (bars) are identical in both languages,
     so the bars - the numbers - are the same; only the black text differs;
  3) night humidity (second pair): `night_rh_fig.py --check` passes (night_rh.json == source
     files, both png drawn from it), and the coloured pixels differ by < 8 % (axis labels in
     Ukrainian are longer, so the plot area is a little narrower).
  4) heat (third pair, SVIT-50): `heat_fig.py --check` passes, colour gap < 8 % as above, and the
     tall phone versions (<source srcset> in <picture>) come in an en/uk pair of the same size.
  5) accuracy forest (fourth pair, SVIT-102): `accuracy_fig.py --check` passes (numbers ==
     accuracy_table.csv), same colour amount in both languages, and its phone pair is on the page.
  6) why the Chaco is unchecked (fifth pair, SVIT-107): `firms_flip.py --check` passes (numbers ==
     chaco_flip.json), same colour amount in both languages, phone pair and caption on the page.
"""
import base64
import io
import re
import subprocess
import sys
from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
from PIL import Image

PAGE = paths.SITE_OUT / "about.html"
IMG = re.compile(r'<img class="fig" data-l="(\w+)"[^>]*src="data:image/(?:png|webp);base64,([^"]+)"')
PHONE = re.compile(r'<figure data-l="(\w+)"[^>]*><picture><source [^>]*srcset="data:image/(?:png|webp);base64,([^"]+)"')


def colour_hist(img):
    """Count saturated (non-grey) pixels by coarse colour: bars and dots, not black text."""
    a = img.astype(int)
    sat = a.max(2) - a.min(2) > 60
    q = a[sat] // 32
    keys, cnt = np.unique(q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2], return_counts=True)
    return dict(zip(keys.tolist(), cnt.tolist())), int(sat.sum())


def main():
    html = open(PAGE, encoding="utf-8").read()
    pics = [(m.group(1), np.array(Image.open(io.BytesIO(base64.b64decode(m.group(2)))).convert("RGB")))
            for m in IMG.finditer(html)]
    langs = [l for l, _ in pics]
    assert pics, "no data-l pictures on about.html"
    assert len(pics) % 2 == 0 and langs == ["en", "uk"] * (len(pics) // 2), f"pictures not in en/uk pairs: {langs}"
    pairs = [(pics[i][1], pics[i + 1][1]) for i in range(0, len(pics), 2)]
    for n, (en, uk) in enumerate(pairs, 1):
        assert en.shape == uk.shape, f"pair {n}: sizes differ {en.shape} vs {uk.shape}"
    assert len(pairs) == 5, f"expected 5 pairs (delays, night humidity, heat, accuracy, Chaco flip), got {len(pairs)} - update this test"

    h_en, _ = colour_hist(pairs[0][0])
    h_uk, _ = colour_hist(pairs[0][1])
    assert h_en == h_uk, "delay histogram: bars differ between en and uk"

    r = subprocess.run([sys.executable, str(paths.ROOT / "backend" / "figures" / "night_rh_fig.py"), "--check"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, "night_rh_fig.py --check failed: " + (r.stdout + r.stderr).strip()[-300:]
    _, n_en = colour_hist(pairs[1][0])
    _, n_uk = colour_hist(pairs[1][1])
    gap = abs(n_en - n_uk) / max(n_en, n_uk)
    assert gap < 0.08, f"night humidity: coloured pixels differ by {gap:.1%} between en and uk"

    heat_gap = check_heat(html, pairs[2])
    acc_gap = check_accuracy(html, pairs[3])
    flip_gap = check_flip(html, pairs[4])
    weight = check_page_weight(html)
    print(f"OK: {len(pairs)} en/uk picture pairs, delay bars identical, night humidity "
          f"numbers == source files, colour gap {gap:.1%}, heat gap {heat_gap:.1%}, "
          f"accuracy gap {acc_gap:.1%}, Chaco flip gap {flip_gap:.1%} + phone pairs, page {weight / 1e6:.2f} MB")


def check_accuracy(html, pair):
    """Accuracy forest: drawn from accuracy_table.csv only, same dots in both languages, phone pair present."""
    r = subprocess.run([sys.executable, str(paths.ROOT / "backend" / "figures" / "accuracy_fig.py"), "--check"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, "accuracy_fig.py --check failed: " + (r.stdout + r.stderr).strip()[-300:]
    _, n_en = colour_hist(pair[0])
    _, n_uk = colour_hist(pair[1])
    gap = abs(n_en - n_uk) / max(n_en, n_uk)
    assert gap < 0.08, f"accuracy: coloured pixels differ by {gap:.1%} between en and uk"
    assert len(re.findall(r'srcset="data:image/(?:png|webp);base64,', html)) >= 2 and 'data-t="fig_acc"' in html,         "accuracy: phone version missing on about.html"
    return gap


def check_flip(html, pair):
    """Chaco flip bars: drawn from chaco_flip.json, same bars in both languages, phone pair present."""
    r = subprocess.run([sys.executable, str(paths.ROOT / "backend" / "figures" / "firms_flip.py"), "--check"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, "firms_flip.py --check failed: " + (r.stdout + r.stderr).strip()[-300:]
    _, n_en = colour_hist(pair[0])
    _, n_uk = colour_hist(pair[1])
    gap = abs(n_en - n_uk) / max(n_en, n_uk)
    assert gap < 0.08, f"Chaco flip: coloured pixels differ by {gap:.1%} between en and uk"
    assert html.count('data-t="fig_flip"') == 2 and html.count("<picture>") >= 8, "Chaco flip: phone version missing"
    return gap


def check_page_weight(html):
    """SVIT-104/111: a phone downloads the whole about.html (all pictures are inline), keep it <= 0.9 MB."""
    size = len(html.encode("utf-8"))
    assert size <= 900_000, f"about.html is {size / 1e6:.2f} MB (> 0.9 MB): shrink pictures in site/build.py"
    return size


def check_heat(html, pair):
    """Heat picture: drawn from heat_effect.json, same bars in both languages, phone pair present."""
    r = subprocess.run([sys.executable, str(paths.ROOT / "backend" / "figures" / "heat_fig.py"), "--check"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, "heat_fig.py --check failed: " + (r.stdout + r.stderr).strip()[-300:]
    _, n_en = colour_hist(pair[0])
    _, n_uk = colour_hist(pair[1])
    gap = abs(n_en - n_uk) / max(n_en, n_uk)
    assert gap < 0.08, f"heat: coloured pixels differ by {gap:.1%} between en and uk"
    phone = [(m.group(1), Image.open(io.BytesIO(base64.b64decode(m.group(2)))).size) for m in PHONE.finditer(html)]
    # every phone picture (night humidity, heat; 04.12) comes as an en/uk pair of the same tall size
    assert phone and [l for l, _ in phone] == ["en", "uk"] * (len(phone) // 2), f"phone pictures not en/uk pairs: {phone}"
    for en, uk in zip(phone[::2], phone[1::2]):
        assert en[1] == uk[1] and en[1][1] > en[1][0], f"phone sizes: {phone}"
    return gap


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print("FAIL:", e)
        sys.exit(1)
