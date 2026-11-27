"""STEP 1 (outside the Americas) - LIGHTNING FROM METEOSAT (English summary for the GENIUS final)
What: GOES does not see Europe, so for regions in config.LI_REGIONS (Spain + Portugal first) the
  flashes come from the Lightning Imager on Meteosat-12 (product LI-2-LFL, "lightning flashes").
  Each NetCDF file is turned into the SAME columns as get_lightning.py writes for GLM, so every
  later step (weather, cells, training) works unchanged.
Input: EUMETSAT Data Store, collection LI-2-LFL (free account; key in .eumetsat_key, not in git:
  line 1 = consumer key, line 2 = consumer secret)
Output: data_<region>/flashes.csv  (time, lat, lon, energy_fj, area_km2, hour)
Run: SF_REGION=iberia python -m sleeping_fire lightning-meteosat      self-check without network: python -m sleeping_fire lightning-meteosat --selftest

Important: LI and GLM are different instruments. LI gives flash RADIANCE (mW m-2 sr-1), not
energy in fJ. It goes into the energy_fj column only so the file shape is the same - the number is
a relative brightness, compare it ONLY inside the same region (the model looks at order within a
region anyway, see WORLD.md). Variable names follow the LI-2-LFL product guide; the reader tries
several spellings and the first real file must be checked (print_vars) before a long download.

Крок 1 поза Америкою: блискавки з Meteosat-12 (прилад LI) у тих самих колонках, що GLM.
"""
import io, os, sys
from datetime import datetime, timedelta, timezone
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import h5netcdf
import numpy as np
import pandas as pd

COLS = ["time", "lat", "lon", "energy_fj", "area_km2"]
COLLECTION = "EO:EUM:DAT:0691"   # LI-2-LFL in the EUMETSAT Data Store - CHECK on first real run
# first name that exists in the file wins
NAMES = {"lat": ["latitude", "flash_lat", "lat"],
         "lon": ["longitude", "flash_lon", "lon"],
         "time": ["flash_time", "time"],
         "energy": ["radiance", "flash_radiance"],
         "area": ["flash_footprint", "footprint", "flash_area"]}


def _var(f, kind, required=True):
    for name in NAMES[kind]:
        if name in f.variables:
            return f.variables[name]
    if required:
        raise KeyError(f"no {kind} variable, tried {NAMES[kind]}; file has {sorted(f.variables)}")
    return None


def _values(v):
    """Raw packed ints -> real numbers: drop _FillValue, apply scale_factor and add_offset."""
    a = np.asarray(v[:])
    attrs = v.attrs
    out = a.astype(float)
    fill = attrs.get("_FillValue")
    if fill is not None:
        out[a == np.asarray(fill).astype(a.dtype)] = np.nan
    out = out * float(np.asarray(attrs.get("scale_factor", 1.0))) + float(np.asarray(attrs.get("add_offset", 0.0)))
    return out


def _times(v):
    """'seconds since 2000-01-01 00:00:00' (CF units) -> UTC timestamps."""
    units = v.attrs.get("units", "seconds since 2000-01-01 00:00:00")
    units = units.decode() if isinstance(units, bytes) else str(units)
    step, _, origin = units.partition(" since ")
    secs = {"seconds": 1, "milliseconds": 1e-3, "minutes": 60, "hours": 3600, "days": 86400}[step.strip()]
    t0 = pd.Timestamp(origin.strip().replace("T", " ")[:19], tz="UTC")
    return t0 + pd.to_timedelta(_values(v) * secs, unit="s")


def read_lfl(fileobj, box):
    """One LI-2-LFL NetCDF -> DataFrame with COLS for flashes inside box=(W, S, E, N), or None."""
    w, s, e, n = box
    with h5netcdf.File(fileobj, "r") as f:
        lat, lon = _values(_var(f, "lat")), _values(_var(f, "lon"))
        m = np.isfinite(lat) & np.isfinite(lon) & (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
        if not m.any():
            return None
        t = _times(_var(f, "time"))
        en = _var(f, "energy", required=False)
        ar = _var(f, "area", required=False)
        energy = _values(en)[m] if en is not None else np.full(m.sum(), np.nan)
        area = _values(ar)[m] if ar is not None else np.full(m.sum(), np.nan)
    return pd.DataFrame({"time": t[m], "lat": lat[m], "lon": lon[m], "energy_fj": energy, "area_km2": area})


def print_vars(path):
    """First real file: show what is inside, so NAMES can be fixed before the long download."""
    with h5netcdf.File(path, "r") as f:
        for k, v in f.variables.items():
            print(k, v.shape, v.dtype, dict(v.attrs))


def main():
    from sleeping_fire.config import BBOX, STORM_START, STORM_END, DATA, REGION_NAME, LI_REGIONS
    if REGION_NAME not in LI_REGIONS:
        sys.exit(f"SF_REGION={REGION_NAME} is not an LI region ({list(LI_REGIONS)})")
    if not os.path.exists(".eumetsat_key"):
        sys.exit("no .eumetsat_key (EUMETSAT Data Store account - owner's step, WORLD.md step 1)")
    import eumdac   # pip install eumdac; imported here so --selftest works without it
    key, secret = open(".eumetsat_key", encoding="utf-8").read().split()[:2]
    store = eumdac.DataStore(eumdac.AccessToken((key, secret)))
    coll = store.get_collection(COLLECTION)
    os.makedirs(DATA, exist_ok=True)
    out = os.path.join(DATA, "flashes.csv")
    done = set(pd.read_csv(out, usecols=["hour"])["hour"].unique()) if os.path.exists(out) else set()
    t = STORM_START
    while t < STORM_END:
        tag = t.strftime("%Y-%m-%d %H")
        if tag not in done:
            parts = []
            for prod in coll.search(dtstart=t, dtend=t + timedelta(hours=1)):
                for entry in prod.entries:
                    if entry.endswith(".nc") and "BODY" in entry:
                        with prod.open(entry=entry) as src:
                            df = read_lfl(io.BytesIO(src.read()), BBOX)
                        if df is not None:
                            parts.append(df)
            df = pd.concat(parts) if parts else pd.DataFrame(columns=COLS)
            df["hour"] = tag
            df.to_csv(out, mode="a", header=not os.path.exists(out), index=False)
            print(tag, len(df), "flashes", flush=True)
        t += timedelta(hours=1)


def selftest():
    """Fake LI file: packed ints with scale/offset, one fill value, points inside and outside the box."""
    buf = io.BytesIO()
    with h5netcdf.File(buf, "w") as f:
        f.dimensions["flashes"] = 5
        lat = f.create_variable("latitude", ("flashes",), "i2")
        lat[:] = [4000, 4200, 5000, -32767, 3800]          # 40.0, 42.0, 50.0 (outside), fill, 38.0
        lat.attrs.update({"scale_factor": 0.01, "add_offset": 0.0, "_FillValue": np.int16(-32767)})
        lon = f.create_variable("longitude", ("flashes",), "i2")
        lon[:] = [-500, 100, -300, -400, 2000]             # -5.0, 1.0, -3.0, -4.0, 20.0 (outside)
        lon.attrs.update({"scale_factor": 0.01, "add_offset": 0.0})
        tm = f.create_variable("flash_time", ("flashes",), "f8")
        base = (datetime(2025, 8, 10, 14, 0, tzinfo=timezone.utc) - datetime(2000, 1, 1, tzinfo=timezone.utc)).total_seconds()
        tm[:] = [base, base + 30, base, base, base]
        tm.attrs["units"] = "seconds since 2000-01-01 00:00:00.0"
        rad = f.create_variable("radiance", ("flashes",), "f4")
        rad[:] = [10, 20, 30, 40, 50]
    buf.seek(0)
    df = read_lfl(buf, (-10.0, 36.0, 4.0, 44.0))
    assert list(df.columns) == COLS, df.columns
    assert len(df) == 2, df                                # fill, north-of-box and east-of-box dropped
    assert np.allclose(df["lat"], [40.0, 42.0]) and np.allclose(df["lon"], [-5.0, 1.0]), df
    assert str(df["time"].iloc[1]) == "2025-08-10 14:00:30+00:00", df["time"].iloc[1]
    assert np.allclose(df["energy_fj"], [10, 20]) and df["area_km2"].isna().all(), df
    buf.seek(0)
    assert read_lfl(buf, (10.0, 0.0, 12.0, 1.0)) is None   # nothing in box -> None
    print("selftest OK: 2 of 5 flashes kept (fill, outside N, outside E dropped), time and scale decoded")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif len(sys.argv) > 2 and sys.argv[1] == "--vars":
        print_vars(sys.argv[2])
    else:
        main()
