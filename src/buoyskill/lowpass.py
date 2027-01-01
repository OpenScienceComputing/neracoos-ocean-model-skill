"""Low-pass (tide-removing) filter with its settings in hours, so it works for any time step."""
import numpy as np
import xarray as xr


def lanczos_weights(dt, cutoff=40.0, half_length=60.0):
    """Lanczos-windowed sinc weights. Time step, cutoff period and half window length are in hours."""
    n = int(np.floor(half_length / dt - 1e-9))
    t = np.arange(-n, n + 1) * dt
    w = np.sinc(2 * t / cutoff) * np.sinc(t / half_length)
    return w / w.sum()


def lowpass(ds, dt):
    """Filter along `time`. The series is first put on an even time step of `dt` hours.

    Times within half a window (2.5 days) of an end or of a missing value become missing.
    """
    start, end = ds.time.values[[0, -1]]
    even = ds.reindex(time=np.arange(start, end + np.timedelta64(1, "h"), np.timedelta64(dt, "h")))
    w = xr.DataArray(lanczos_weights(dt), dims="window")
    return even.map(lambda a: a.rolling(time=w.size, center=True).construct("window").dot(w, dim="window"))
