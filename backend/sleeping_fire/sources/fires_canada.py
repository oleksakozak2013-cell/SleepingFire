"""STEP 2b - LIGHTNING FIRES, CANADA (English summary for the GENIUS final)
What: same as get_fires.py, but from the Canadian National Fire Database (NFDB,
  Natural Resources Canada); cause 'N' (natural) = lightning, same days as the western US.
Input: NFDB open data
Output: data_canada/fires.csv (same columns as get_fires.py)
Run: python -m sleeping_fire fires-canada

Пожежі від блискавок у Канаді — Національна база пожеж (NFDB, Natural Resources Canada), відкрита.

У базі є причина пожежі: CAUSE = 'N' (natural) — блискавка. Беремо ті самі дні, що й для заходу США.
Запуск: python -m sleeping_fire fires-canada  →  data_canada/fires.csv (ті самі колонки, що й get_fires.py)
"""
import io, os, sys, zipfile
import pandas as pd
import requests
from sleeping_fire import paths
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

URL = "https://cwfis.cfs.nrcan.gc.ca/downloads/nfdb/fire_pnt/current_version/NFDB_point_txt.zip"
from sleeping_fire.config import DATA as OUT, BBOX, FIRES_FROM, FIRES_TO, REGION_NAME
if REGION_NAME == "west":
    OUT = str(paths.data_dir("canada"))   # запуск без SF_REGION — як раніше
FROM, TO = sys.argv[1] if len(sys.argv) > 1 else FIRES_FROM, sys.argv[2] if len(sys.argv) > 2 else FIRES_TO


def main():
    os.makedirs("dl", exist_ok=True)
    zp = os.path.join("dl", "NFDB_point_txt.zip")
    if not os.path.exists(zp):
        r = requests.get(URL, timeout=600)
        r.raise_for_status()
        open(zp, "wb").write(r.content)
    z = zipfile.ZipFile(zp)
    name = [n for n in z.namelist() if n.lower().endswith((".txt", ".csv"))][0]
    raw = z.read(name)
    df = pd.read_csv(io.BytesIO(raw), encoding="latin-1", low_memory=False)
    print("колонки:", list(df.columns)[:30])
    print("рядків:", len(df))
    df = df[df["CAUSE"].astype(str).str.upper().eq("N")]
    df["found"] = pd.to_datetime(df["REP_DATE"], errors="coerce", utc=True) + pd.Timedelta(hours=12)   # у базі лише дата — беремо середину дня
    df = df[(df.found >= FROM) & (df.found < TO)]
    df = df.rename(columns={"FIRENAME": "name", "SRC_AGENCY": "state", "LATITUDE": "lat", "LONGITUDE": "lon", "SIZE_HA": "ha"})
    df["acres"] = df["ha"] * 2.471
    df = df.dropna(subset=["lat", "lon"])[["name", "state", "found", "lat", "lon", "acres"]]
    if REGION_NAME not in ("west", "canada"):   # схід: лише пожежі в рамці регіону
        df = df[df.lon.between(BBOX[0], BBOX[2]) & df.lat.between(BBOX[1], BBOX[3])]
    os.makedirs(OUT, exist_ok=True)
    df.to_csv(os.path.join(OUT, "fires.csv"), index=False)
    print("пожеж від блискавок у Канаді", FROM, "–", TO, ":", len(df))
    print(df.groupby("state").size().to_string())


if __name__ == "__main__":
    main()
