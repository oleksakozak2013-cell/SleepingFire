"""Крок 7. Сайт — теж Python: бібліотека folium сама пише сторінку з мапою.

Читає site/risk.json (останні 24 год) і site/demo.json (гроза в Орегоні, липень 2024),
малює кожну клітинку кружечком: колір — шанс «сплячої» пожежі, розмір — кількість ударів.
Запуск: python make_site.py  →  site/index.html
"""
import json, math, os
from datetime import datetime

import folium

REGION = (-130.0, 31.0, -103.0, 55.0)


# Версія 2: справжні ймовірності малі (спляча пожежа — 0,3% клітинок за день), тому колір —
# у скільки разів ризик вищий за середній по всіх клітинках з блискавками.
BASE = json.load(open("model.json"))["holdover"]["base_rate"]


def color(p):
    r = p / BASE
    return "#7c0a0a" if r > 8 else "#e03131" if r > 4 else "#ff922b" if r > 2 else "#ffd43b" if r > 1 else "#fff3bf"


def borders(m, land=False):
    """Контури країн і штатів — видно мапу, навіть якщо тайли не завантажились."""
    W, S, E, N = REGION
    def inside(geom):   # лишаємо лише те, що поруч із нашим регіоном: менша сторінка
        xs, ys = [], []
        def walk(c):
            if isinstance(c[0], (int, float)):
                xs.append(c[0]); ys.append(c[1])
            else:
                for x in c: walk(x)
        walk(geom["coordinates"])
        return max(xs) > W - 10 and min(xs) < E + 10 and max(ys) > S - 10 and min(ys) < N + 10
    for name, w in [("ne_50m_admin_0_countries.geojson", 1), ("ne_50m_admin_1_states_provinces_lines.geojson", .5)]:
        gj = json.load(open(os.path.join("data", name), encoding="utf-8"))
        gj["features"] = [{"type": "Feature", "geometry": f["geometry"], "properties": {}}
                          for f in gj["features"] if f["geometry"] and inside(f["geometry"])]
        fill = land and w == 1      # сторінка для телефона без тайлів: суходіл зафарбований, море — тло
        folium.GeoJson(gj, style_function=lambda _, w=w, fill=fill: {"color": "#7d756a", "weight": w, "fill": fill,
                                                                     "fillColor": "#f3efe6", "fillOpacity": 1},
                       interactive=False, control=False).add_to(m)


def layer(m, path, title, show):
    """Справжні клітинки 10×10 км (не кружечки): наблизиш мапу — побачиш точно, де ризик.
    Обвідка того ж кольору робить їх помітними й на мапі всього заходу США."""
    if not os.path.exists(path):
        return None
    gj = json.load(open(path))
    feats = []
    for f in reversed(gj["features"]):          # найнебезпечніші — зверху
        q = f["properties"]
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [
                          [[round(x, 3), round(y, 3)] for x, y in f["geometry"]["coordinates"][0]]]},
                      "properties": {"sleeping": f"{q['holdover']:.1%} ({q['holdover'] / BASE:.1f}× average)", "any_fire": f"{q['fire']:.1%}", "flashes": q["n"],
                                     "rain_mm": q["rain"], "max_heat_C": q["tmax"], "elev_m": q.get("elev", "—"),
                                     "last_strike": datetime.fromisoformat(q["last"]).strftime("%d %b %Y %H:%M UTC"),
                                     "_c": color(q["holdover"])}})
    fg = folium.FeatureGroup(name=title, show=show)
    folium.GeoJson({"type": "FeatureCollection", "features": feats},
                   style_function=lambda f: {"fillColor": f["properties"]["_c"], "color": f["properties"]["_c"],
                                             "weight": 2, "fillOpacity": .7, "opacity": .9},
                   highlight_function=lambda f: {"weight": 4, "color": "#000"},
                   popup=folium.GeoJsonPopup(fields=["sleeping", "any_fire", "flashes", "rain_mm", "max_heat_C", "elev_m", "last_strike"],
                                             aliases=["Sleeping-fire chance", "Any fire", "Flashes in this 10 km cell",
                                                      "Rain during storm, mm", "Max heat next 3 days, °C",
                                                      "Elevation, m", "Last strike"]),
                   ).add_to(fg)
    fg.add_to(m)
    return gj["properties"], len(gj["features"])


def strikes(m, path, title):
    """Кожен спалах блискавки окремою крапкою — видно, коли наблизиш мапу."""
    if not os.path.exists(path):
        return
    pts = json.load(open(path))
    fg = folium.FeatureGroup(name=title, show=False)
    folium.GeoJson({"type": "FeatureCollection", "features": [
                       {"type": "Feature", "geometry": {"type": "Point", "coordinates": [p[1], p[0]]}, "properties": {}}
                       for p in pts]},
                   marker=folium.CircleMarker(radius=2, stroke=False, fill=True, fill_color="#1c7ed6", fill_opacity=.8),
                   interactive=False).add_to(fg)
    fg.add_to(m)


def real_fires(m, demo_path, title):
    """Перевірка демо: справжні пожежі, які знайшли після цієї грози (база WFIGS).
    Спляча (знайшли понад добу після останнього удару в клітинці) — темно-червона, решта — сіра.
    Повертає частку клітинок із пожежею в кожній смузі ризику — головний доказ, що мапа не випадкова."""
    import numpy as np, pandas as pd
    from config import DATA, HOLDOVER_HOURS
    gj = json.load(open(demo_path))
    end = pd.Timestamp(gj["properties"]["window_end"])
    cells = {(int(round(f["geometry"]["coordinates"][0][0][0] * 10)), int(round(f["geometry"]["coordinates"][0][0][1] * 10))):
             f["properties"] for f in gj["features"]}
    fi = pd.read_csv(os.path.join(DATA, "fires.csv"), parse_dates=["found"])
    fi = fi[(fi.found >= end - pd.Timedelta(hours=24)) & (fi.found <= end + pd.Timedelta(days=12))].copy()
    fi["cell"] = list(zip(np.floor(fi.lon * 10).astype(int), np.floor(fi.lat * 10).astype(int)))
    fi = fi[fi.cell.isin(cells)]
    fi["delay_h"] = [(r.found - pd.Timestamp(cells[r.cell]["last"])) / pd.Timedelta(hours=1) for r in fi.itertuples()]
    fi = fi[fi.delay_h > 0]
    sleeping = fi.delay_h > HOLDOVER_HOURS
    fg = folium.FeatureGroup(name=title, show=True)
    for r, s in zip(fi.itertuples(), sleeping):
        d = r.delay_h / 24
        folium.CircleMarker([r.lat, r.lon], radius=5 if s else 3.5, color="#fff", weight=1.5, fill=True,
                            fill_color="#5c0000" if s else "#555", fill_opacity=1,
                            popup=folium.Popup(f"<b>{r.name} fire</b><br>found {r.found:%d %b %Y}<br>"
                                               f"{'<b>sleeping:</b> ' if s else ''}{d:.1f} days after the last strike here"
                                               f"<br>{r.acres:g} acres", max_width=220)).add_to(fg)
    fg.add_to(m)
    hit_any, hit_sleep = set(fi.cell), set(fi.cell[sleeping])
    bands = {}
    for c, q in cells.items():
        b = "high" if q["holdover"] / BASE > 4 else "mid" if q["holdover"] / BASE > 2 else "low"
        n, a, s = bands.get(b, (0, 0, 0))
        bands[b] = (n + 1, a + (c in hit_any), s + (c in hit_sleep))
    return bands, int(sleeping.sum()), len(fi)


def main(phone=False):
    """phone=True — версія для сторінки claude.ai: там не вантажаться чужі картинки (тайли) і чужі стилі,
    тому без тайлів, суходіл малюємо самі, а стиль Leaflet вбудовуємо в сторінку."""
    # Демо-продукт: відкривається одразу на справжній грозі (17.07.2024, Орегон і Каліфорнія) —
    # видно прогноз і пожежі, які потім справді спалахнули. «Зараз» — окремим шаром.
    m = folium.Map(location=[41.6, -122.3], zoom_start=6, tiles=None if phone else "OpenStreetMap", control_scale=True)
    borders(m, land=phone)
    demo = layer(m, "site/demo.json", "Demo: storm of 16–17 July 2024", True)
    check = real_fires(m, "site/demo.json", "Real fires that followed (●sleeping ●quick)") if demo else None
    live = layer(m, "site/risk.json", "Live: last 24 h", False)
    strikes(m, "site/flashes.json", "Live: lightning flashes")
    folium.LayerControl(collapsed=True).add_to(m)

    proof = ""
    if check:
        bands, n_sleep, n_all = check
        pct = lambda b, i: 100 * bands[b][i] / bands[b][0]
        proof = f"""
      <div style="background:#2c261e;border-radius:9px;padding:8px 10px;margin:8px 0">
        <b>Did it work?</b> Next 12 days: <b>{n_all}</b> real fires here, <b>{n_sleep}</b> sleeping (dark dots).<br>
        <span style="color:#ff6b5b">■</span> Red cells (×4+): fire in <b>{pct('high', 1):.0f}%</b> ·
        <span style="color:#ff922b">■</span> orange: <b>{pct('mid', 1):.0f}%</b> ·
        <span style="color:#ffd43b">■</span> yellow: <b>{pct('low', 1):.0f}%</b>
        <div style="color:#8d8373;font-size:11px;margin-top:3px">Model learned from this storm; on regions it never saw AUC 0.60–0.73 (US↔Canada).</div>
      </div>"""
    live_line = ""
    if live:
        p, n = live
        live_line = (f"Live in ☰: {p['flashes']:,} flashes, {p['generated'][:16].replace('T', ' ')} UTC.")
    panel = f"""
    <details open style="position:fixed;z-index:9999;bottom:24px;left:10px;right:10px;max-width:380px;background:#1f1b15f2;
      color:#f1ebe0;border-radius:12px;padding:10px 14px;font:13px/1.45 system-ui,sans-serif">
      <summary style="cursor:pointer;list-style:none;font-size:19px;font-weight:700">Sleeping <span style="color:#ff7a3d">Fire</span>
        <span style="float:right;font-size:12px;font-weight:400;color:#b1a796;margin-top:5px">hide ▾</span></summary>
      <div style="color:#c9bfae;margin-top:4px">Lightning can smoulder in a root for days, then turn into a wildfire.
        From satellite lightning + weather + terrain the map shows <b>which 10 km squares to check first</b>. Tap a square.</div>
      {proof}
      <div style="display:flex;align-items:center;gap:6px;font-size:12px;color:#b1a796">lower than average
        <div style="flex:1;height:9px;border-radius:5px;background:linear-gradient(90deg,#ffd43b,#ff922b,#e03131,#7c0a0a)"></div>×8 higher</div>
      <div style="color:#8d8373;font-size:11px;margin-top:5px">{live_line} Trained on 1,233 lightning fires, western US. Python.</div>
    </details>"""
    m.get_root().html.add_child(folium.Element(panel))
    m.get_root().header.add_child(folium.Element("<title>Sleeping Fire</title>"))
    out = "site/phone.html" if phone else "site/index.html"
    m.save(out)
    if phone:
        import re, requests
        html = open(out, encoding="utf-8").read()
        css = requests.get("https://cdn.jsdelivr.net/npm/leaflet@1.9.3/dist/leaflet.css", timeout=60).text
        html = re.sub(r'<link rel="stylesheet"[^>]*>\s*', "", html)
        html = html.replace("</head>", "<style>" + css + ".folium-map{background:#bcd3df}.leaflet-control-layers-toggle{background-image:none!important;display:flex!important;align-items:center;justify-content:center;font:22px system-ui}.leaflet-control-layers-toggle:after{content:'☰'}</style></head>", 1)
        open(out, "w", encoding="utf-8").write(html)
    print(out, round(os.path.getsize(out) / 1e6, 1), "МБ")


if __name__ == "__main__":
    import sys
    main(phone="--phone" in sys.argv)
