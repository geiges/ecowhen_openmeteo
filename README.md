# ecowhen_openmeteo

Open-Meteo weather forecasts and history on the ecowhen model grid (0.1°, Germany), written in
the same format as `recast_dwd`. Formerly part of `clean_power_forecast`.

```bash
uv sync
export RECAST_OUTPUT_PATH=/path/to/data_root
uv run snakemake -s workflow/Snakefile -c1 latest
uv run pytest
```

Documentation: `docs/` (`uv run zensical serve`).
