"""Read model values at the buoys from the public Icechunk stores.

To add a model, write a `mesh` function for its grid and add a `Model` to `MODELS`.
"""
from collections.abc import Callable
from dataclasses import dataclass

import icechunk
import numpy as np
import xarray as xr

from .config import RUNS, STATIONS
from .interp import grid_triangles, triangle_weights

HOUR = np.timedelta64(1, "h")


def roms_mesh(ds):
    """(lon, lat, triangles, function from node numbers to an indexer) for a ROMS rho grid."""
    shape = ds.mask_rho.shape

    def indexer(nodes):
        j, i = np.unravel_index(nodes, shape)
        return {"eta_rho": xr.DataArray(j, dims="node"), "xi_rho": xr.DataArray(i, dims="node")}

    return ds.lon_rho.values.ravel(), ds.lat_rho.values.ravel(), grid_triangles(ds.mask_rho.values > 0.5), indexer


def schism_mesh(ds):
    """The same for a SCHISM mesh, whose triangles are stored."""
    tri = ds.SCHISM_hgrid_triangle_nodes
    return (
        ds.SCHISM_hgrid_node_x.values,
        ds.SCHISM_hgrid_node_y.values,
        tri.values.astype(int) - int(tri.attrs["start_index"]),
        lambda nodes: {"nSCHISM_hgrid_node": xr.DataArray(nodes, dims="node")},
    )


def eccofs_fields(ds):
    at2m = ds.sel(z_slice=-2)
    return xr.Dataset({"u": at2m.u_eastward_slice, "v": at2m.v_northward_slice, "salinity": ds.salt_sur})


def stofs_fields(ds):
    """Currents at 2 m are linear between the stored levels 0.5 m and 4.5 m below the surface."""
    w = (2 - 0.5) / (4.5 - 0.5)
    return xr.Dataset(
        {
            "u": (1 - w) * ds.uvel_0p5m + w * ds.uvel_4p5m,
            "v": (1 - w) * ds.vvel_0p5m + w * ds.vvel_4p5m,
            "salinity": ds.salt_surface,
        }
    )


@dataclass(frozen=True)
class Model:
    url: str  # Icechunk store with every forecast run: dimensions (time = run, step = lead, ...)
    source: str  # public bucket that holds the model files the store points to
    mesh: Callable
    raw: tuple  # variables read from the store
    fields: Callable  # turns them into u, v (m/s) and salinity
    dt: int  # hours between time steps
    best_from: int  # first lead (h) used in the best estimate
    last_analysis: int  # last lead (h) that is analysis or nowcast; the forecast starts after it
    forecast_days: int


MODELS = {
    # Each run: 3 days of analysis, then 5 of forecast. The best estimate uses the analysis's middle day.
    "ECCOFS": Model(
        url="https://data.source.coop/ocean-icechunks/noaa-eccofs/eccofs-qck-fmrc",
        source="s3://noaa-nos-eccofs-pds/",
        mesh=roms_mesh,
        raw=("u_eastward_slice", "v_northward_slice", "salt_sur"),
        fields=eccofs_fields,
        dt=3,
        best_from=27,
        last_analysis=72,
        forecast_days=5,
    ),
    # Each run: 24 hours of nowcast (leads -23 to 0), then 4 days of forecast.
    "STOFS-3D": Model(
        url="https://data.source.coop/ocean-icechunks/noaa-stofs-3d/stofs3d-atl-fmrc",
        source="s3://noaa-nos-stofs3d-pds/",
        mesh=schism_mesh,
        raw=("uvel_0p5m", "vvel_0p5m", "uvel_4p5m", "vvel_4p5m", "salt_surface"),
        fields=stofs_fields,
        dt=1,
        best_from=-23,
        last_analysis=0,
        forecast_days=4,
    ),
}


def open_store(model):
    """Open a store without credentials. Without dask: zarr then reads only the bytes that are asked for."""
    repo = icechunk.Repository.open(
        icechunk.http_storage(model.url),
        authorize_virtual_chunk_access=icechunk.containers_credentials(
            {model.source: icechunk.s3_anonymous_credentials()}
        ),
    )
    return xr.open_zarr(repo.readonly_session("main").store, consolidated=False, chunks=None)


def extract(name, runs=None, stations=STATIONS):
    """u, v and salinity at every buoy, for every run and lead: dimensions (station, time, step)."""
    model = MODELS[name]
    ds = open_store(model).sel(time=slice(*(runs or RUNS[name])))
    x, y, triangles, indexer = model.mesh(ds)
    out = []
    for station, (lat, lon) in stations.items():
        nodes, weights = triangle_weights(x, y, triangles, lon, lat)
        fields = model.fields(ds[list(model.raw)].isel(indexer(nodes)).load()).reset_coords(drop=True)
        out.append((fields * xr.DataArray(weights, dims="node")).sum("node", skipna=False))
        print(name, station, "nodes", nodes, "weights", weights.round(2), flush=True)
    return xr.concat(out, dim=xr.DataArray(list(stations), dims="station", name="station"))
