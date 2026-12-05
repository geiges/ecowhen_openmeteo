# ecowhen_openmeteo

Downloads weather forecasts from [Open-Meteo](https://open-meteo.com) for every active cell of
the ecowhen model grid (0.1°, Germany) and writes them in the same format as
[`recast_dwd`](https://github.com/geiges/recast_dwd), so the forecast pipeline can use either
provider. It also downloads one year of archived forecasts per variable (`meteo_hist`), the
basis of the model calibration.

```mermaid
flowchart LR
  C[ecowhen_capacity: geo_config.yaml, active_cells.csv] --> O[collect_openmeteo]
  A[Open-Meteo API, one call per cell] --> O
  O --> M["meteo_data/{ref}/openmeteo-{model}_grid_meteo_data.ncdf + .done"]
  M --> F[forecast pipeline]
```

Moved from `clean_power_forecast` (`Collector_Bot`, `meteo.Meteo_reference.create_new`,
`api.get_open_meteo_forcast`, `data_management.get_historic_meteo_data`) in November 2026.

## Quick start

```bash
uv sync
export RECAST_OUTPUT_PATH=/home/and/python/ecowhen/output_data   # shared data root
uv run snakemake -s workflow/Snakefile -c1 latest    # forecast for the current hour
uv run pytest
```

See [Workflow](workflow.md) for all targets and how it runs on a host.
