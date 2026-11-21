# old/ — scripts no longer used

- `make_site.py` — first map page built with folium (site/index.html, circles per cell). Replaced by `build_site.py` (MapLibre, smooth zones); kept only as history.
- `check_extra_fast.py`, `check_extra_numpy.py` — one-off checks (12.11) that the faster add_extra in analyze.py gives exactly the same numbers as the old loop. Passed; nothing calls them now.
