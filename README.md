# Ocean model skill at NERACOOS buoys

Compares ocean forecast models with the [NERACOOS](https://www.neracoos.org) buoys in the Gulf of Maine: tide-removed (low-passed) currents at 2 m and salinity at 1 m, for each model's best estimate and for each forecast day.

Models so far:

| Model | Grid | Output | Store with every forecast run |
|---|---|---|---|
| [ECCOFS](https://registry.opendata.aws/noaa-nos-eccofs-pds/) | ROMS | every 3 hours | [`eccofs-qck-fmrc`](https://github.com/ocean-icechunks/eccofs) |
| STOFS-3D-Atlantic | SCHISM | hourly | [`stofs3d-atl-fmrc`](https://github.com/ocean-icechunks/noaa-stofs-3d) |

**See the results in [`notebooks/eccofs_vs_stofs3d.ipynb`](notebooks/eccofs_vs_stofs3d.ipynb)**, or as tables and figures in [`results/`](results).

## Results, 19 August to 30 December 2026

RMS error on the first forecast day, after the low-pass filter. Bold marks a difference larger than the 95 % sampling range.

| Buoy | Current, ECCOFS (cm/s) | Current, STOFS-3D (cm/s) | Salinity, ECCOFS | Salinity, STOFS-3D |
|---|---|---|---|---|
| A01 | 12.6 | **8.3** | **0.19** | 0.74 |
| B01 | no good data | no good data | 0.26 (27 days) | 0.90 (27 days) |
| E01 | 16.1 | **8.9** | 0.32 | 0.31 |
| F01 | 10.8 | 11.7 | 0.32 | 0.38 |
| I01 | 18.7 | **13.7** | **0.27** | 0.53 |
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
- **Same times for both models.** Every score uses only the times that the buoy and all the compared series have, so both models are always judged on the same hours of the same days. What differs is which run, and which part of it, supplies the value for each time.
- **Which part of a run.** [Rolodex](https://github.com/dcherian/rolodex) picks it from the collection of runs. Hours here count from the start of each run's forecast, so negative hours are analysis (ECCOFS) or nowcast (STOFS-3D):

  | Hours from the start of the forecast | ECCOFS | STOFS-3D |
  |---|---|---|
  | Whole run | −72 to +120 | −23 to +96 |
  | Best estimate | −45 to −24 | −23 to 0 |
  | Forecast day 1 | +3 to +24 | +1 to +24 |
  | Forecast day 2, and so on | +27 to +48 | +25 to +48 |

  Forecast days are like for like: the same 24 hours after the forecast starts, joined from every run (ECCOFS has output every 3 hours, STOFS-3D every hour). At a single time the two can still be 12 hours apart in lead, because ECCOFS forecasts start at 00 UTC and STOFS-3D's at 12 UTC.

  **The best estimates are not like for like.** ECCOFS's comes from the middle day of its 3-day analysis, as in the published best-estimate store, and STOFS-3D's from its 1-day nowcast. If a run is missing, the previous run fills in with later hours. Only analysis and nowcast values count in these scores.

  The stores and the code count `step` from the start of the run instead. ECCOFS's forecast starts at `step` = 72 h and STOFS-3D's at `step` = 0.
- **Filter.** Lanczos low-pass, 40-hour cutoff, 60-hour half window, set in hours so that it treats hourly and 3-hourly series alike. It loses 2.5 days at each end and around gaps. Buoy gaps of up to 3 hours (currents) or 4 hours (salinity) are interpolated first.
- **Scores.** Every 3 hours, ECCOFS's time step. Sampling ranges come from resampling blocks of 7 days (currents) or 14 days (salinity).
- **Buoy data.** Only values that pass NERACOOS quality control. [`config.py`](src/buoyskill/config.py) lists the data left out because they are wrong although they pass: B01's 2 m current meter, M01 salinity from 1 to 12 October, and short salinity spikes at F01 and B01.

## Before you draw conclusions

- **ECCOFS assimilates temperature and salinity from these buoys**, so its salinity best estimate is not independent of them. Use the forecast days to compare salinity.
- **F01 is sensitive to the exact point.** ECCOFS's mean northward current differs by 7.5 cm/s between the three grid points around the buoy (−1, −7 and −9 cm/s). Using the nearest point instead of interpolating lowers its best-estimate error there from 12.8 to 11.7 cm/s. At the other buoys the change is about 0.2 cm/s or less.
- The results cover one autumn and early winter.

## Change or extend it

- Buoys, period, runs and excluded data: [`config.py`](src/buoyskill/config.py). The last run is fixed so that results don't change as the stores grow.
- Another model: add a `Model` entry, and a mesh function for a new grid type, in [`models.py`](src/buoyskill/models.py), its runs in `config.py`, and a color in [`plots.py`](src/buoyskill/plots.py).

Plain xarray indexing is fast here because zarr 3.5 reads only the needed bytes of an uncompressed chunk. With an older zarr the same code works but downloads whole chunks.

The code is Apache-2.0. Buoy data are from NERACOOS and the University of Maine; model output is from NOAA.
