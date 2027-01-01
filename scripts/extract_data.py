#!/usr/bin/env python
"""Read the model values and buoy data used in the comparison and save them in data/.

python scripts/extract_data.py                     # everything
python scripts/extract_data.py ECCOFS              # one of ECCOFS, STOFS-3D, buoys
python scripts/extract_data.py --check ECCOFS STOFS-3D
                            # read only the last run of each model and compare it with the saved values
"""
import argparse
from pathlib import Path

import xarray as xr
import zarr

from buoyskill.config import RUNS
from buoyskill.models import MODELS, extract
from buoyskill.obs import fetch_all

DATA = Path(__file__).parents[1] / "data"


def check(name):
    """Compare the last run in the store with the saved one."""
    last = RUNS[name][1]
    new = extract(name, runs=(last, last)).astype("f4")
    saved = xr.open_dataset(DATA / f"{name.lower()}.nc").sel(time=slice(last, last))
    xr.testing.assert_allclose(new, saved, rtol=1e-6)
    print(name, "run", last, "matches the saved values")


if __name__ == "__main__":
    names = [*MODELS, "buoys"]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", default=names, help=f"any of {names}")
    ap.add_argument("--concurrency", type=int, default=96, help="requests in flight at once")
    ap.add_argument("--check", action="store_true", help="compare with the saved values, write nothing")
    args = ap.parse_args()
    zarr.config.set({"async.concurrency": args.concurrency})
    DATA.mkdir(exist_ok=True)
    for name in args.names:
        if args.check:
            if name in MODELS:
                check(name)
            continue
        ds = fetch_all() if name == "buoys" else extract(name)
        path = DATA / f"{name.lower()}.nc"
        ds.astype("f4").to_netcdf(path, encoding={v: {"zlib": True, "shuffle": True} for v in ds.data_vars})
        print("wrote", path, dict(ds.sizes), flush=True)
