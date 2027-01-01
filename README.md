# Ocean model skill at NERACOOS buoys

Compares ocean forecast models with the [NERACOOS](https://www.neracoos.org) buoys in the Gulf of Maine: tide-removed (low-passed) currents at 2 m and salinity at 1 m, at the same forecast hours for every model. Hours count from the start of each model's forecast.

Models so far:

| Model | Grid | Output | Store with every forecast run |
|---|---|---|---|
| [ECCOFS](https://registry.opendata.aws/noaa-nos-eccofs-pds/) | ROMS | every 3 hours | [`eccofs-qck-fmrc`](https://github.com/ocean-icechunks/eccofs) |
| STOFS-3D-Atlantic | SCHISM | hourly | [`stofs3d-atl-fmrc`](https://github.com/ocean-icechunks/noaa-stofs-3d) |

**See the results in [`notebooks/eccofs_vs_stofs3d.ipynb`](notebooks/eccofs_vs_stofs3d.ipynb)**, or as tables and figures in [`results/`](results).

## Results, 20 August to 28 December 2026

RMS error of forecast hours 3 to 27, after the low-pass filter. Bold marks a difference larger than the 95 % sampling range.

| Buoy | Current, ECCOFS (cm/s) | Current, STOFS-3D (cm/s) | Salinity, ECCOFS | Salinity, STOFS-3D |
|---|---|---|---|---|
| A01 | 12.6 | **8.3** | **0.19** | 0.74 |
| B01 | no good data | no good data | 0.26 (27 days) | 0.90 (27 days) |
| E01 | 16.1 | **8.9** | 0.32 | 0.31 |
| F01 | 10.8 | 11.6 | 0.32 | 0.38 |
| I01 | 18.7 | **13.8** | **0.27** | 0.52 |
| M01 (from October) | 14.0 | 15.0 | 0.22 | 0.22 |

![RMS error of 2 m currents by forecast day](results/current_by_forecast_day.png)

## Reproduce it

You need [uv](https://docs.astral.sh/uv/) and no credentials. `uv.lock` pins every package.

```bash
git clone https://github.com/OpenScienceComputing/neracoos-ocean-model-skill
cd neracoos-ocean-model-skill
uv sync
uv run jupyter lab notebooks/eccofs_vs_stofs3d.ipynb    # remakes results/ from data/ in seconds
```

`data/` holds the model values at the buoys and the buoy data (1.5 MB), so the notebook runs offline. To make those files again from the public sources:

```bash
uv run scripts/extract_data.py --check ECCOFS STOFS-3D  # compare one run of each model with data/
uv run scripts/extract_data.py                          # everything, about 20 minutes
uv run pytest
```

The models can also be read at the same time, one per terminal (`extract_data.py ECCOFS`, `extract_data.py STOFS-3D`). NERACOOS can revise its data, so a new download may differ slightly from `data/buoys.nc`.

## Method

- **Point values.** Both models are interpolated linearly inside the triangle that holds the buoy. STOFS-3D's mesh is made of triangles; each ECCOFS grid cell with four wet corners is split into two. STOFS-3D currents at 2 m are linear between its 0.5 m and 4.5 m levels; ECCOFS stores 2 m. Model salinity is the surface value.
- **Same forecast hours for both models.** Hour 0 is the start of a model's forecast. The analysis, hindcast and nowcast hours before it are not used.

  | | Best estimate (day 1) | Day 2 | Day 3, and so on |
  |---|---|---|---|
  | Hours into the forecast | 3 to 27 | 25 to 48 | 49 to 72 |

  The best estimate takes each time from the newest run that is at least 3 hours into its forecast, until the next run takes over 24 hours later: hours 3 to 24 from ECCOFS, which has output every 3 hours, and 3 to 26 from STOFS-3D, which is hourly. ECCOFS forecasts go to day 5 and STOFS-3D's to day 4.
- **Selection.** [Rolodex](https://github.com/dcherian/rolodex) builds the series from the store with every run, with `BestEstimate` and, for later days, `ConstantOffset`. Where a run is missing, `BestEstimate` goes on with the previous, older forecast; [`leads.py`](src/buoyskill/leads.py) blanks those hours. No run is missing in the period scored.
- **Same times for both models.** Every score uses only the times that the buoy and all the compared series have. At a single time the models' forecast hours can still differ by 12, because ECCOFS forecasts start at 00 UTC and STOFS-3D's at 12 UTC.
- **Filter.** Lanczos low-pass, 40-hour cutoff, 60-hour half window, set in hours so that it treats hourly and 3-hourly series alike. It loses 2.5 days at each end and around gaps. Buoy gaps of up to 3 hours (currents) or 4 hours (salinity) are interpolated first.
- **Scores.** Every 3 hours, ECCOFS's time step. Sampling ranges come from resampling blocks of 7 days (currents) or 14 days (salinity).
- **Buoy data.** Only values that pass NERACOOS quality control. [`config.py`](src/buoyskill/config.py) lists the data left out because they are wrong although they pass: B01's 2 m current meter, M01 salinity from 1 to 12 October, and short salinity spikes at F01 and B01.

## Before you draw conclusions

- **ECCOFS assimilates temperature and salinity from these buoys** in the analysis before each forecast, so its first forecast day benefits from them. Later days depend on them less.
- **F01 is sensitive to the exact point.** ECCOFS's mean northward current differs by 7 cm/s between the three grid points around the buoy (−2, −8 and −10 cm/s). Using the nearest point instead of interpolating lowers its error there from 10.8 to 9.7 cm/s. At the other buoys the change is 0.3 cm/s or less.
- **These are not the published best-estimate stores.** `eccofs-qck-best` takes past times from the middle day of ECCOFS's analysis, and `stofs3d-atl-best` from STOFS-3D's nowcast.
- The results cover one autumn and early winter.

## Change or extend it

- Buoys, period, runs and excluded data: [`config.py`](src/buoyskill/config.py). The last run is fixed so that results don't change as the stores grow. Forecast hours of the best estimate: `BEST_HOURS` in [`leads.py`](src/buoyskill/leads.py).
- Another model: add a `Model` entry, and a mesh function for a new grid type, in [`models.py`](src/buoyskill/models.py), its runs in `config.py`, and a color in [`plots.py`](src/buoyskill/plots.py).

Plain xarray indexing is fast here because zarr 3.5 reads only the needed bytes of an uncompressed chunk. With an older zarr the same code works but downloads whole chunks.

The code is Apache-2.0. Buoy data are from NERACOOS and the University of Maine; model output is from NOAA.
