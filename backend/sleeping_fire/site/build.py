"""STEP 9 - BUILD THE WEBSITE (English summary for the GENIUS final)
What: the backend half of the site. It computes the data and the texts with real numbers and
  hands them to bundle.py, which puts them into the frontend files (frontend/src: HTML, CSS,
  JS) and writes four finished pages: home, map, about, settings, in two languages (English,
  Ukrainian). All data (zones, cells, fires, lightning, land) goes inside the map page, so the
  site works as plain files, no server (GitHub Pages, claude.ai, a double click).
Input: frontend/data/* (zones.py, fires_live.py), results/*, frontend/src/*, frontend/vendor/*
Output: frontend/dist/index.html, map.html, about.html, settings.html (+ dist/img, dist/media)
Run: python -m sleeping_fire zones && python -m sleeping_fire site

Крок 9. Сайт «Сплячий вогонь». Python рахує дані й тексти з цифрами, а вигляд сторінок
(HTML, CSS, JS) лежить у frontend/src. bundle.py склеює їх у чотири готові сторінки.
Запуск: python -m sleeping_fire site  →  frontend/dist/index.html, map.html, about.html, settings.html
"""
import base64
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta

from sleeping_fire import paths
from sleeping_fire.geo.cities import CITIES
from sleeping_fire.site import bundle, map_data as md
from sleeping_fire.site.texts import HOME_TX, texts

if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

OUT = paths.SITE_OUT
VENDOR = paths.FRONTEND / "vendor"
MEDIA = paths.FRONTEND / "media"


def compact(x, **kw):
    return json.dumps(x, separators=(",", ":"), **kw)


# ---------- files the pages show ----------

def data_uri(path):
    """Picture as a lossless WebP data URI: same pixels, about 35% fewer bytes than PNG,
    so about.html stays under ~1.5 MB on a phone (SVIT-104)."""
    import io
    from PIL import Image
    buf = io.BytesIO()
    im = Image.open(path)
    im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
    im.save(buf, "WEBP", lossless=True, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


_QUANTIZED = {}  # name -> palette picture, so the uk twin reuses the en palette


def jury_fig(name, width=1200, max_kb=150, colors=(32, 16)):
    """Shrink results/<name> to <width> px into frontend/dist/img/ (palette PNG, <= max_kb)
    and return it as a data URI ("" if there is no such picture). Charts are flat colours
    and text: 32 colours look the same as 256 and keep about.html <= 0.9 MB (SVIT-111).
    A *_uk picture takes the palette of its *_en twin: own palettes would shift pale colours
    differently in the two languages (test_fig_langs compares them)."""
    src = paths.RESULTS / name
    if not src.exists():
        return ""
    from PIL import Image
    out = OUT / "img" / name
    os.makedirs(out.parent, exist_ok=True)
    im = Image.open(src).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    twin = _QUANTIZED.get(name.replace("_uk", "_en")) if "_uk" in name else None
    for c in colors:
        q = im.quantize(palette=twin, dither=Image.Dither.NONE) if twin else im.quantize(colors=c, method=Image.MEDIANCUT)
        q.save(out, optimize=True)
        if twin or os.path.getsize(out) <= max_kb * 1024:
            break
    _QUANTIZED[name] = q
    return data_uri(out)


def about_pictures():
    """Pictures of the About page: delays (one per language, else the old single one),
    feature importance, the two jury pictures, the rejected-feature picture and the heat
    picture (en, uk; heat also in a tall phone version, SVIT-50)."""
    west = paths.results_dir("west")
    pics = {f"img_delays_{l}": data_uri(west / f"delays_{l}.png") if (west / f"delays_{l}.png").exists() else ""
            for l in ("en", "uk")}
    has_lang = pics["img_delays_en"] or pics["img_delays_uk"]
    pics["img_delays"] = data_uri(west / "delays.png") if not has_lang and (west / "delays.png").exists() else ""
    imp = paths.RESULTS / "feat_importance.png"
    pics["img_importance"] = data_uri(imp) if imp.exists() else ""
    pics["img_auc"] = jury_fig("auc_explained.png", colors=(16,))  # flat explainers: 16 colours (SVIT-111)
    pics["img_lift"] = jury_fig("lift_explained.png", colors=(16,))
    pics.update({f"img_rh_{l}": jury_fig(f"night_rh_{l}.png") for l in ("en", "uk")})
    pics.update({f"img_heat_{l}": jury_fig(f"heat_{l}.png", colors=(16,)) for l in ("en", "uk")})
    pics.update({f"img_heat_phone_{l}": jury_fig(f"heat_{l}_phone.png", width=1050, colors=(16,)) for l in ("en", "uk")})
    pics.update({f"img_acc_{l}": jury_fig(f"accuracy_{l}.png") for l in ("en", "uk")})  # forest of intervals, SVIT-102
    pics.update({f"img_flip_{l}": jury_fig(f"firms_flip_{l}.png", width=1300, colors=(16,)) for l in ("en", "uk")})  # why Chaco unchecked, SVIT-107
    # tall phone versions with big text (figures/phone_figs.py), shown on screens up to 600 px;
    # flat bars, dots and text: 16 colours show no banding and save ~0.3 MB of about.html (SVIT-108)
    pics.update({f"img_{n}_phone_{l}": jury_fig(f"phone/{n}_{l}.png", width=1050, colors=(16,))
                 for n in ("auc", "lift", "importance", "night_rh", "accuracy") for l in ("en", "uk")})
    # flat bars and text: 16 colours are enough (WebP of a downscaled picture is bigger, not smaller)
    # 16 colours keep about.html <= 1.5 MB (SVIT-107)
    pics.update({f"img_firms_flip_phone_{l}": jury_fig(f"phone/firms_flip_{l}.png", width=1050, colors=(16,))
                 for l in ("en", "uk")})
    return pics


def copy_media():
    """Explainer videos (video/make.sh renders them into frontend/media/) -> frontend/dist/media/."""
    have = {}
    for lang in ("en", "uk"):
        have[f"video_{lang}"] = "1" if (MEDIA / f"sf_{lang}.mp4").exists() else ""
        for ext in ("mp4", "jpg"):
            src, dst = MEDIA / f"sf_{lang}.{ext}", OUT / "media" / f"sf_{lang}.{ext}"
            if src.exists() and (not dst.exists() or os.path.getmtime(dst) < os.path.getmtime(src)):
                os.makedirs(dst.parent, exist_ok=True)
                shutil.copy2(src, dst)
    have["video"] = have["video_en"]
    return have


def maplibre():
    """The MapLibre map library, kept in frontend/vendor/ (claude.ai blocks other sites' styles,
    and on a weak phone the CDN fetch took ~1.5 s of the first view)."""
    css = (VENDOR / "maplibre-gl-4.7.1.css").read_text(encoding="utf-8")
    js = (VENDOR / "maplibre-gl-4.7.1.js").read_text(encoding="utf-8")
    js = re.sub(r"//# sourceMappingURL=\S*", "", js).replace("</script", "<\\/script")
    return drop_unused_css(re.sub(r"url\(images/[^)]*\)", "none", css)), js


# MapLibre controls the map never adds (it shows only NavigationControl, no logo): their CSS is
# ~50 KB, mostly icons drawn as data: URLs - the MapLibre logo alone is 39 KB (SVIT-113)
UNUSED_CSS = ("maplibregl-ctrl-logo", "maplibregl-ctrl-geolocate", "maplibregl-ctrl-fullscreen",
              "maplibregl-ctrl-shrink", "maplibregl-ctrl-terrain", "maplibregl-user-location")


def drop_unused_css(css):
    """Remove the selectors of UNUSED_CSS from every rule; a rule left with no selector goes."""
    def rule(m):
        keep = [s for s in m.group(1).split(",") if not any(u in s for u in UNUSED_CSS)]
        return ",".join(keep) + m.group(2) if keep else ""
    return re.sub(r"([^{}@]+)(\{[^{}]*\})", rule, css)


# ---------- the pages ----------

def map_values(st):
    """Everything the map page needs, as JSON text."""
    zd = md.load("zones_demo.json")
    t_start = str(datetime.fromisoformat(zd["properties"]["window_end"][:19]) - timedelta(hours=24))[:13].replace(" ", "T")
    demo_fires = [f for f in md.load("fires_demo.json", []) if f["this_storm"] or (f["kind"] == "no_strike" and f["zone"])]
    data = {"demo": md.slim(dict(zones=zd, cells=md.load("cells_demo.json"), fires=demo_fires,
                         flashes=md.load("flashes_demo.json", []), t0=md.load("zones_t0.json", {}),
                         t_start=t_start, stats=st["demo"])),
            "live": md.slim(dict(zones=md.load("zones_live.json"), untested=md.load("zones_untested.json"),
                         cells=md.load("cells_live.json"), fires=[], active=md.load("active_live.json", [])[:3000],
                         caught=st["caught_log"], flashes=md.land_flashes(), stats=st["live"]), keep_raw=True)}
    css, js = maplibre()
    return dict(maplibre_css=css, maplibre_js=js, basemap=compact(md.basemap()), trains=json.dumps(md.trains()), rev=json.dumps(md.reversed_boxes()),
                thin=json.dumps(md.thin()), cities=compact(CITIES, ensure_ascii=False), map_data=compact(data))


def site_texts(st, hd):
    """Texts of all pages, + the home-page words (the time of the live window goes into one of them)."""
    tx = texts(st)
    for lang in ("en", "uk"):
        tx[lang].update({k: v.format(t=hd["t"]) for k, v in HOME_TX[lang].items()})
    return tx


def write(name, html):
    p = OUT / f"{name}.html"
    p.write_text(html, encoding="utf-8")
    print(p, round(os.path.getsize(p) / 1e6, 2), "MB")


def main():
    st = md.load("stats.json")
    st["caught_log"] = md.caught_live()
    st["caught"] = md.caught_stats(st["caught_log"])
    hd = md.home_data(st)
    tx = site_texts(st, hd)
    os.makedirs(OUT, exist_ok=True)
    write("index", bundle.page("index", "Sleeping Fire", tx, dict(home_data=compact(hd), **copy_media())))
    write("map", bundle.page("map", "Map · Sleeping Fire", tx, map_values(st)))
    write("about", bundle.page("about", "About · Sleeping Fire", tx, about_pictures()))
    write("settings", bundle.page("settings", "Settings · Sleeping Fire", tx))


if __name__ == "__main__":
    main()
