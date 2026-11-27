"""STEP 2 - LIGHTNING FIRES, USA (English summary for the GENIUS final)
What: takes all fires with cause "Natural" (= lightning) in our states and dates
  from the open US fire database WFIGS (NIFC), no key needed.
Input: WFIGS open API
Output: data/fires.csv
Run: python -m sleeping_fire fires-usa

Крок 2. Пожежі від блискавок — відкрита база пожеж США (WFIGS, NIFC), без ключа.

Беремо всі пожежі з причиною «Natural» (природна = блискавка) у штатах за період.
Запуск: python -m sleeping_fire fires-usa  →  data/fires.csv
"""
import os
import pandas as pd
import requests
import sys
if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1251: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

from sleeping_fire.config import STATES, FIRES_FROM, FIRES_TO, DATA, FIRES, BBOX

URL = ("https://services3.arcgis.com/T4QMspbfLg3qTGWY/arcgis/rest/services/"
       "WFIGS_Incident_Locations/FeatureServer/0/query")


def main():
    if FIRES == "nfdb":   # Канада — інша база
        from sleeping_fire.sources import fires_canada as get_fires_canada
        return get_fires_canada.main()
    if FIRES == "firms":  # no cause-of-fire base here: labels come from firms_labels.py (СВ-АМ1)
        sys.exit("get_fires: region uses FIRMS labels - run firms_labels.py, not this script")
    # без списку штатів — усі пожежі в рамці регіону (схід США)
    states = f"POOState IN ({','.join(repr(s) for s in STATES)}) AND " if STATES else (
        f"InitialLongitude >= {BBOX[0]} AND InitialLongitude <= {BBOX[2]} AND "
        f"InitialLatitude >= {BBOX[1]} AND InitialLatitude <= {BBOX[3]} AND ")
    where = (f"FireCause='Natural' AND {states}"
             f"FireDiscoveryDateTime >= TIMESTAMP '{FIRES_FROM} 00:00:00' "
             f"AND FireDiscoveryDateTime < TIMESTAMP '{FIRES_TO} 00:00:00'")
    rows, offset = [], 0
    while True:
        r = requests.get(URL, timeout=60, params=dict(
            where=where, f="json", resultOffset=offset, resultRecordCount=1000,
            outFields="IncidentName,POOState,FireDiscoveryDateTime,InitialLatitude,InitialLongitude,IncidentSize"))
        feats = r.json().get("features", [])
        rows += [f["attributes"] for f in feats]
        if len(feats) < 1000:
            break
        offset += 1000
    df = pd.DataFrame(rows).rename(columns={
        "IncidentName": "name", "POOState": "state", "FireDiscoveryDateTime": "found", "InitialLatitude": "lat",
        "InitialLongitude": "lon", "IncidentSize": "acres"})
    df["found"] = pd.to_datetime(df["found"], unit="ms", utc=True)
    df = df.dropna(subset=["lat", "lon"])
    os.makedirs(DATA, exist_ok=True)
    df.to_csv(os.path.join(DATA, "fires.csv"), index=False)
    print("пожеж від блискавок:", len(df))
    print(df.groupby("state").size().to_string())


if __name__ == "__main__":
    main()
