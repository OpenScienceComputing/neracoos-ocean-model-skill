"""Buoy data from the NERACOOS ERDDAP server."""
from urllib.parse import quote

import numpy as np
import pandas as pd
import xarray as xr

from .config import BAD_DATA, END, START, STATIONS

ERDDAP = "https://data.neracoos.org/erddap/tabledap"


def fetch(dataset, variables, start=START, end=END):
    """Values that pass quality control, indexed by time (UTC)."""
    flags = [f"{v}_qc_agg" for v in variables]
    query = ",".join(["time", *variables, *flags])
    query += quote(f"&time>={start:%Y-%m-%dT%H:%M:%SZ}&time<={end:%Y-%m-%dT%H:%M:%SZ}", safe="&=:")
    d = pd.read_csv(f"{ERDDAP}/{dataset}.csv?{query}", skiprows=[1], parse_dates=["time"])
    d["time"] = d.time.dt.tz_localize(None).astype("datetime64[ns]")
    d = d[(d[flags] == 1).all(axis=1)].drop_duplicates("time").set_index("time")
    return d[list(variables)].astype(float)


def fetch_all():
    """Hourly 2 m currents (u, v in m/s) and 1 m salinity at every buoy: dimensions (station, time)."""
    hours = pd.date_range(START, END, freq="h", name="time")
    out = []
    for name in STATIONS:
        uv = fetch(f"{name}_surface_currents", ["current_u", "current_v"]).reindex(hours) / 100
        salinity = fetch(f"{name}_ocean_001m", ["salinity"])
        for a, b in BAD_DATA["salinity"].get(name, []):
            salinity = salinity[(salinity.index < pd.Timestamp(a)) | (salinity.index > pd.Timestamp(b))]
        salinity = salinity.resample("h").mean().reindex(hours)  # half-hourly to hourly
        for a, b in BAD_DATA["current"].get(name, []):
            uv.loc[a:b] = np.nan
        out.append(xr.Dataset({"u": uv.current_u, "v": uv.current_v, "salinity": salinity.salinity}))
        print(name, "hours of currents", int(uv.current_u.notna().sum()),
              "and salinity", int(salinity.salinity.notna().sum()), flush=True)
    return xr.concat(out, dim=xr.DataArray(list(STATIONS), dims="station", name="station"))


def fill_short_gaps(ds, hours):
    """Interpolate in time across gaps of at most `hours` missing values."""
    return ds.interpolate_na("time", max_gap=np.timedelta64(hours + 1, "h"))
