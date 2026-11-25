# Data contract

Everything lives under `$RECAST_OUTPUT_PATH/{geo_id}/` (only `DEU` is real).

## Inputs (from `ecowhen_capacity`)

| file | used for |
|---|---|
| `geo_config.yaml` | the grid: `lat_min/lat_max/n_lat`, `lon_min/lon_max/n_lon` (0.1°) |
| `active_cells.csv` | `lat,lon` of the cells to download (about 5,000; one API call each) |

## Forecast

`meteo_data/{YYYY}/{MM}/{DD}H{HH}/openmeteo-{model}_grid_meteo_data.ncdf` (+ `.done`), next to
the DWD files of the same ref (`icon-d2_grid_meteo_data.ncdf`, …).

It follows the meteo contract owned by `renewable_models` (`validate_meteo`):

- dims `(lat, lon, ref_time, delta)`: the full grid, `ref_time` of length 1 (naive UTC, the hour
  of collection), `delta` hourly from -24 h to +6 days (169 steps).
- cells that are not active are NaN; so are cells still missing after the retries (at most 5 %,
  otherwise the run fails).
- attrs: `source = "Open-Meteo"`, `model`, `tz = "UTC"`.
- variables (`icon_seamless`): `temperature_2m` [°C], `direct_normal_irradiance`,
  `diffuse_radiation`, `shortwave_radiation` [W/m², mean of the preceding hour],
  `windspeed_80m`, `windspeed_120m` [m/s], `wind_direction_80m` [°], `snow_depth` [m],
  `snowfall` [cm]. `meteofrance_seamless` has `windspeed_10m/100m`, `wind_direction_100m`,
  no `snow_depth`. The list per model is `collect.MODEL_VARIABLES`.

`.done` exists only when the file is complete: Snakemake removes it when the job starts and
touches it after success. Consumers (and rsync, as its last pass) must check the marker.

The old collector wrote `meteo_data.ncdf` (`icon_seamless`) or `{model}_meteo_data.ncdf` with an
extra `meteo` dim; the cpf pipeline still reads those until Phase 5 of the cpf refactor plan.

## History

`{model}/meteo_hist/{YYYY}/meteo_hist_data_{variable}.ncdf`: one DataArray (unnamed) with dims
`(lat, lon, time)`, hourly UTC over the year, from the historic forecast API of `model`.
**Wind speeds are in km/h** (as in the existing files; readers divide by 3.6). A running or
failed download keeps its progress in `….ncdf.partial`.

The older calibration base `meteo_hist/{YYYY}/meteo_hist_data_*.ncdf` (2020–2024, without a
model folder) came from the archive API; `api.historic_open_meteo_api` is kept for it, no rule
uses it.
