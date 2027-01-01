"""Turn a collection of forecast runs (time = run, step = lead) into time series, with Rolodex."""
import numpy as np
import pandas as pd
import xarray as xr
from rolodex.forecast import BestEstimate, ConstantOffset, ForecastIndex, create_lazy_valid_time_variable

HOUR = pd.Timedelta(hours=1)

# Hours after the start of the forecast used in the best estimate of every model: from the first, up to but not
# including the second. 24 hours, because both models start one run a day.
BEST_HOURS = (3, 27)


def forecast_collection(runs):
    """Add `valid_time` = run + lead and the Rolodex index that selects along it."""
    ds = runs.copy()
    ds.time.attrs["standard_name"] = "forecast_reference_time"
    ds.step.attrs["standard_name"] = "forecast_period"
    ds.coords["valid_time"] = create_lazy_valid_time_variable(reference_time=ds.time, period=ds.step)
    return ds.drop_indexes(["time", "step"]).set_xindex(["time", "step", "valid_time"], ForecastIndex)


def best_estimate(runs, model, hours=BEST_HOURS):
    """One series: each time from the newest run that is at least hours[0] past the start of its forecast.

    Where a run is missing, Rolodex goes on with the previous run, whose forecast is then older than
    hours[1]. Those values are made missing, so that every value in the series has the same range of ages.
    The `forecast_hour` coordinate holds the hours since the start of the forecast.
    """
    # Rolodex needs leads that start at 0, so count them from the first lead in the store (STOFS-3D: -23 h)
    first = pd.Timedelta(runs.step.values[0])
    shifted = runs.assign_coords(time=runs.time + first, step=runs.step - first)
    offset = int(((model.forecast_start + hours[0]) * HOUR - first) / (model.dt * HOUR))
    best = forecast_collection(shifted).sel(valid_time=BestEstimate(offset=offset))
    age = ((best.step + first) / np.timedelta64(1, "h") - model.forecast_start).values
    best = best.drop_vars(["time", "step"]).rename(valid_time="time").assign_coords(forecast_hour=("time", age))
    return best.where(best.forecast_hour < hours[1])


def forecast_day(runs, model, day):
    """One series: the same 24 hours of leads from every run, joined. Day 1 starts with the forecast."""
    fc = forecast_collection(runs)
    start = model.forecast_start + 24 * (day - 1)
    leads = range(start + model.dt, start + 24 + 1, model.dt)
    parts = [
        fc.sel(valid_time=ConstantOffset(h * HOUR))
        .drop_indexes("valid_time")
        .swap_dims(time="valid_time")
        .drop_vars(["time", "step"])
        for h in leads
    ]
    return xr.concat(parts, dim="valid_time").sortby("valid_time").rename(valid_time="time")
