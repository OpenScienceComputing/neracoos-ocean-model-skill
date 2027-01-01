"""Figures for the notebook."""
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np

from .skill import quantity

COLORS = {"buoys": "#2a78d6", "ECCOFS": "#eb6834", "STOFS-3D": "#4a3aa7"}  # add a color for each new model
STYLE = {
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#e6e6e6", "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.edgecolor": "#bbbbbb", "axes.labelcolor": "#666666", "xtick.color": "#666666",
    "ytick.color": "#666666", "axes.titlelocation": "left", "legend.frameon": False,
}


def label(name):
    return "Buoy" if name == "buoys" else name


def plot_series(series, what, stations, period=(None, None), kind="best", width=12):
    """Low-passed buoy and model series, one row per buoy; currents get an east and a north column."""
    parts = {"": np.real} if what == "salinity" else {", east": np.real, ", north": np.imag}
    names = ["buoys", *(n for n, k in series if k == kind and n != "buoys")]
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(len(stations), len(parts), figsize=(width, 2.1 * len(stations)), sharex=True,
                                 sharey=what == "current", squeeze=False, layout="constrained")
        for row, station in zip(axes, stations):
            for ax, (suffix, part) in zip(row, parts.items()):
                for name in names:
                    a = quantity(series[name, "best" if name == "buoys" else kind], what)
                    a = a.sel(station=station, time=slice(*period))
                    ax.plot(a.time, part(a.values), color=COLORS[name], lw=1.6, label=label(name))
                if what == "current":
                    ax.axhline(0, color="#bbbbbb", lw=0.8, zorder=0)
                ax.set_title(station + suffix, fontsize=10.5)
            row[0].set_ylabel("cm/s" if what == "current" else "salinity")
        locator = mdates.AutoDateLocator(maxticks=7)
        axes[0, 0].xaxis.set_major_locator(locator)
        axes[0, 0].xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
        fig.legend(*axes[0, 0].get_legend_handles_labels(), ncols=len(names), loc="outside upper right")
    return fig


def plot_rmse_by_day(table, unit, width=12):
    """RMS error against forecast day, one panel per buoy. `table` comes from `skill.score`."""
    stations = table.buoy.unique()
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(1, len(stations), figsize=(width, 2.8), sharey=True, layout="constrained")
        for ax, station in zip(np.atleast_1d(axes), stations):
            for name, t in table[table.buoy == station].groupby("model"):
                day = t.series.str.removeprefix("day ").replace("best", "1").astype(int)
                ax.plot(day, t.rmse, "o-", color=COLORS[name], lw=2, ms=6, label=name)
            ax.set_title(station, fontsize=10.5)
            ax.set_xticks(range(1, table.series.nunique() + 1))
        axes[0].set_ylim(0)
        axes[0].set_ylabel(f"RMS error ({unit})")
        fig.supxlabel("forecast day", fontsize=10, color="#666666")
        fig.legend(*axes[0].get_legend_handles_labels(), ncols=2, loc="outside upper right")
    return fig
