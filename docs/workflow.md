# Workflow

| target | does |
|---|---|
| `latest` | forecast of the current hour (UTC) for each model in `OPENMETEO_MODELS` |
| `hist` | one year of history for all variables: `--config year=2023 model=icon_d2` (default: last year, `icon_seamless`) |

| rule | output |
|---|---|
| `collect_openmeteo` | `meteo_data/{ref}/openmeteo-{model}_grid_meteo_data.ncdf` + `.done`, log `openmeteo-{model}.log` next to it (progress every 500 cells and per round, API waits; the journal only shows Snakemake) |
| `collect_openmeteo_hist` | `{model}/meteo_hist/{year}/meteo_hist_data_{variable}.ncdf` |

## Forecast collection

For each active cell, one call to `api.open-meteo.com/v1/forecast` (`past_days=2`, m/s,
nearest grid cell). The run goes over all cells in rounds, up to 5 (`API_RETRIES`); each round
only asks for the cells still missing. On an error the run waits before the next cell:

| error | wait |
|---|---|
| minute limit | 15 s |
| hour limit | 15 min |
| day limit | 6 h |
| anything else (timeout, empty response, …) | 10 s |

After the rounds, more than 5 % missing cells (`MAX_MISSING`) fail the job (no file, no
`.done`); fewer are logged and left NaN.

The API only serves the current forecast, so `collect_openmeteo` refuses a ref more than 1 h
away from now. A failed hour cannot be collected later.

**API quota**: one run is about 5,000 calls; the free limit is 10,000 per day. Two runs a day
per host (e.g. two models, or the old and the new collector on one host) already reach it.

## History collection

One call per cell and variable to the historic forecast API for the whole year. It counts calls
(2.65 per call, a factor from the old code) and pauses 6 h above 10,000 a day. Progress
is saved to `.partial` every 250 cells and when cells are still missing after 5 rounds; then
the job fails and the next run resumes from the `.partial` file.

## Running on a host

The old `Collector_Bot` ran once a day at a fixed hour per host (`cpt-powerhouse`,
`ecowhenpi`: 18 h, `icon_seamless`). The replacement is `deploy/openmeteo-collector.timer`
(daily 18:00, another hour per host with `systemctl edit`; install: see the runbook
`ecowhen_forecast/docs/deployment.md`). It calls

```bash
cd ecowhen_openmeteo && OPENMETEO_MODELS=icon_seamless uv run snakemake -s workflow/Snakefile -c1 latest
```

The forecast host pulls the data and then the `.done` markers (`ecowhen_forecast/deploy/meteo-sync.sh`).

## Configuration

| env var | meaning |
|---|---|
| `RECAST_OUTPUT_PATH` | shared data root, required |
| `OPENMETEO_MODELS` | comma-separated models for `latest` (default `icon_seamless`); must be keys of `collect.MODEL_VARIABLES` |

Constants in `collect.py`: `MODEL_VARIABLES`, `API_RETRIES`, `MAX_MISSING`, `API_WAIT_TIMES`,
`BACKCAST`/`FORECAST` (the `delta` range), `HISTORIC_VARIABLES` (also listed in the `hist` target).
