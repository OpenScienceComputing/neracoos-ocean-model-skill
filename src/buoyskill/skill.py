"""Filter buoy and model series the same way, then score them at the same times."""
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from .leads import best_estimate, forecast_day
from .lowpass import lowpass
from .models import MODELS
from .obs import fill_short_gaps

SCORE_EVERY = 3  # hours; the longest model time step
MAX_GAP = {"current": 3, "salinity": 4}  # hours of missing buoy data that are interpolated
BLOCK_DAYS = {"current": 7, "salinity": 14}  # block length for the sampling error


def load_data(folder):
    """{name: dataset} from the files written by scripts/extract_data.py."""
    return {n: xr.open_dataset(Path(folder) / f"{n.lower()}.nc").load() for n in ["buoys", *MODELS]}


def quantity(ds, what):
    """Salinity, or the current as a complex number east + i north in cm/s."""
    return ds.salinity if what == "salinity" else 100 * (ds.u + 1j * ds.v)


def lowpassed_series(data):
    """{(name, series): low-passed dataset}; series is "best" or "day 1", "day 2", ... Buoys have only "best"."""
    buoys = xr.merge(
        [
            fill_short_gaps(data["buoys"][["u", "v"]], MAX_GAP["current"]),
            fill_short_gaps(data["buoys"][["salinity"]], MAX_GAP["salinity"]),
        ]
    )
    out = {("buoys", "best"): lowpass(buoys, 1)}
    for name, model in MODELS.items():
        best = best_estimate(data[name], model)
        analysis = best.time[best.is_analysis]
        low = lowpass(best.drop_vars("is_analysis"), model.dt)
        out[name, "best"] = low.where(low.time.isin(analysis))
        for day in range(1, model.forecast_days + 1):
            out[name, f"day {day}"] = lowpass(forecast_day(data[name], model, day), model.dt)
    return out


def statistics(m, o):
    """Scores of model values m against buoy values o: real (salinity) or complex (current)."""
    err, ma, oa = m - o, m - m.mean(), o - o.mean()
    rms = lambda x: np.sqrt((abs(x) ** 2).mean())
    r = (ma * oa.conj()).mean() / (rms(ma) * rms(oa))
    out = {"rmse": rms(err), "rmse_no_bias": rms(ma - oa)}
    if np.iscomplexobj(m):  # r is the magnitude of the complex (vector) correlation
        return out | {"r": abs(r), "obs_rms": rms(o), "obs_east": o.mean().real, "obs_north": o.mean().imag,
                      "model_east": m.mean().real, "model_north": m.mean().imag}
    return out | {"r": r, "bias": err.mean(), "obs_mean": o.mean(), "obs_std": rms(oa)}


def difference_range(a, b, o, block, n=1000):
    """95 % range of rmse(b) - rmse(a) from resampling blocks of consecutive values."""
    rng = np.random.default_rng(0)
    starts = np.arange(0, len(o), block)
    ends = np.minimum(starts + block, len(o))
    size = ends - starts
    ea, eb = (np.add.reduceat(abs(x - o) ** 2, starts) for x in (a, b))
    k = rng.integers(0, len(starts), (n, len(starts)))
    total = size[k].sum(1)
    return np.percentile(np.sqrt(eb[k].sum(1) / total) - np.sqrt(ea[k].sum(1) / total), [2.5, 97.5])


def score(series, what, compare, period=(None, None), min_days=1):
    """Table of scores for several series, all at the times every one of them and the buoy have.

    what: "current" or "salinity"; compare: list of (model, series name); period: first and last time.
    With two series and at least four blocks of data, diff_low and diff_high are the 95 % sampling range of the second rmse minus the first.
    """
    buoys = quantity(series["buoys", "best"], what).sel(time=slice(*period))
    buoys = buoys[:, buoys.time.dt.hour % SCORE_EVERY == 0]
    models = [quantity(series[k], what).reindex(time=buoys.time) for k in compare]
    rows = []
    for station in buoys.station.values:
        x = np.stack([a.sel(station=station).values for a in [buoys, *models]])
        ok = np.isfinite(x).all(axis=0)
        days = ok.sum() * SCORE_EVERY / 24
        if days < min_days:
            continue
        o, *ms = x[:, ok]
        times = buoys.time.values[ok]
        low = high = np.nan
        if len(ms) == 2 and days >= 4 * BLOCK_DAYS[what]:
            low, high = difference_range(*ms, o, BLOCK_DAYS[what] * 24 // SCORE_EVERY)
        for (name, kind), m in zip(compare, ms):
            rows.append({"buoy": station, "model": name, "series": kind, "start": pd.Timestamp(times[0]),
                         "end": pd.Timestamp(times[-1]), "days": days, **statistics(m, o),
                         "diff_low": low, "diff_high": high})
    return pd.DataFrame(rows)
