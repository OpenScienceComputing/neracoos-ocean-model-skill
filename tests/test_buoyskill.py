import numpy as np
import pandas as pd
import pytest
import xarray as xr

from buoyskill.interp import grid_triangles, triangle_weights
from buoyskill.leads import best_estimate, forecast_day
from buoyskill.lowpass import lanczos_weights, lowpass
from buoyskill.models import MODELS


def test_interpolation_is_exact_for_a_plane():
    y, x = np.mgrid[0:4, 0:5].astype(float)
    triangles = grid_triangles(np.ones(x.shape, bool))
    nodes, w = triangle_weights(x.ravel(), y.ravel(), triangles, 2.3, 1.6)
    assert w.sum() == pytest.approx(1)
    assert (2 * x.ravel() - 3 * y.ravel())[nodes] @ w == pytest.approx(2 * 2.3 - 3 * 1.6)


def test_point_beside_land_is_refused():
    wet = np.ones((3, 3), bool)
    wet[1, 1] = False
    y, x = np.mgrid[0:3, 0:3].astype(float)
    with pytest.raises(ValueError):
        triangle_weights(x.ravel(), y.ravel(), grid_triangles(wet), 0.5, 0.5)


@pytest.mark.parametrize("dt", [1, 3])
def test_filter_removes_tides_and_keeps_slow_changes(dt):
    w = lanczos_weights(dt)
    t = (np.arange(w.size) - w.size // 2) * dt
    gain = {p: w @ np.cos(2 * np.pi * t / p) for p in (12.42, 23.93, 25.82, 240)}
    assert abs(gain[12.42]) < 0.002 and abs(gain[23.93]) < 0.01 and abs(gain[25.82]) < 0.02
    assert gain[240] > 0.95


def test_missing_value_blanks_half_a_window():
    a = np.ones(300)
    a[150] = np.nan
    time = pd.date_range("2026-01-01", periods=300, freq="h")
    low = lowpass(xr.Dataset({"a": ("time", a)}, {"time": time}), 1).a.values
    n = lanczos_weights(1).size // 2
    bad = np.flatnonzero(np.isnan(low))
    assert set(bad) == {*range(n), *range(150 - n, 150 + n + 1), *range(300 - n, 300)}


def fake_runs(name, missing=3):
    """Six daily runs, one of them missing, whose values say which lead (hours) they come from."""
    first, last = {"ECCOFS": (0, 192), "STOFS-3D": (-23, 96)}[name]
    lead = np.arange(first, last + 1, MODELS[name].dt)
    time = pd.date_range("2026-01-01", periods=6, freq="D").delete(missing)
    values = np.broadcast_to(lead, (len(time), len(lead))).astype(float)
    return xr.Dataset({"lead": (("time", "step"), values)}, {"time": time, "step": pd.to_timedelta(lead, unit="h")})


@pytest.mark.parametrize("name", MODELS)
def test_best_estimate_uses_forecast_hours_3_to_27(name):
    model, runs = MODELS[name], fake_runs(name)
    best = best_estimate(runs, model)
    assert (np.diff(best.time) == np.timedelta64(model.dt, "h")).all()
    age = best.forecast_hour.values
    newest = [((t - runs.time.values) / np.timedelta64(1, "h") - model.forecast_start) for t in best.time.values]
    assert (age == [a[a >= 3].min() for a in newest]).all()
    # the missing run leaves a gap of one day; the previous run's older forecast does not fill it
    used = np.isfinite(best.lead.values)
    assert (used == (age < 27)).all()
    assert (best.lead.values[used] - model.forecast_start == age[used]).all()
    assert set(age[used]) == set(range(3, 27, model.dt))
    gap = pd.Timestamp("2026-01-04") + pd.Timedelta(hours=model.forecast_start + 3)
    assert not used[(best.time.values >= gap) & (best.time.values < gap + pd.Timedelta("1D"))].any()
    assert used.sum() == 5 * 24 // model.dt


@pytest.mark.parametrize("name", MODELS)
def test_forecast_day_has_the_right_leads(name):
    model, runs = MODELS[name], fake_runs(name)
    day2 = forecast_day(runs, model, 2)
    start = model.forecast_start + 24
    assert set(day2.lead.values) == set(range(start + model.dt, start + 25, model.dt))
    run = day2.time.values - pd.to_timedelta(day2.lead.values, unit="h")
    assert set(run) == set(runs.time.values)
