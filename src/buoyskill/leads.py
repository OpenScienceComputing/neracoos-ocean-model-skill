"""Turn a collection of forecast runs (time = run, step = lead) into time series, with Rolodex."""
import numpy as np
import pandas as pd
import xarray as xr
from rolodex.forecast import BestEstimate, ConstantOffset, ForecastIndex, create_lazy_valid_time_variable

HOUR = pd.Timedelta(hours=1)


def forecast_collection(runs):
    """Add `valid_time` = run + lead and the Rolodex index that selects along it."""
    ds = runs.copy()
    ds.time.attrs["standard_name"] = "forecast_reference_time"
    ds.step.attrs["standard_name"] = "forecast_period"
    ds.coords["valid_time"] = create_lazy_valid_time_variable(reference_time=ds.time, period=ds.step)
    return ds.drop_indexes(["time", "step"]).set_xindex(["time", "step", "valid_time"], ForecastIndex)


def best_estimate(runs, model):
    """One series: each time from the newest run whose lead there is at least `model.best_from` hours.

    Only analysis or nowcast leads are marked True in the `is_analysis` coordinate. After the last run's
    analysis the series continues into its forecast, which the low-pass filter needs but the scores leave out.
    """
    # Rolodex needs leads that start at 0, so count them from the first lead in the store (STOFS-3D: -23 h)
    first = pd.Timedelta(runs.step.values[0])
    shifted = runs.assign_coords(time=runs.time + first, step=runs.step - first)
    offset = int((model.best_from * HOUR - first) / (model.dt * HOUR))
    best = forecast_collection(shifted).sel(valid_time=BestEstimate(offset=offset))
    lead = best.step + first
    best = best.drop_vars(["time", "step"]).rename(valid_time="time")
    return best.assign_coords(is_analysis=("time", (lead <= np.timedelta64(model.last_analysis, "h")).values))


def forecast_day(runs, model, day):
    """One series: the same 24 hours of leads from every run, joined. Day 1 starts right after the analysis."""
    fc = forecast_collection(runs)
    start = model.last_analysis + 24 * (day - 1)
    leads = range(start + model.dt, start + 24 + 1, model.dt)
    parts = [
        fc.sel(valid_time=ConstantOffset(h * HOUR))
        .drop_indexes("valid_time")
        .swap_dims(time="valid_time")
        .drop_vars(["time", "step"])
        for h in leads
    ]
    return xr.concat(parts, dim="valid_time").sortby("valid_time").rename(valid_time="time")
