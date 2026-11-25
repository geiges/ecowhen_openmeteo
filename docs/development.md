# Development

```bash
uv sync --group contract      # contract group: renewable_models (validate_meteo), private repo
uv run pytest
uvx ruff check src workflow
uvx ruff format src workflow tests
uv run zensical serve         # these docs at http://localhost:8000
uv run zensical build -s      # strict docs build
```

CI (`.github/workflows/python-app.yml`) runs `uv sync` and `pytest` without the contract
group; the `validate_meteo` check is then skipped.

## Tests

All tests use a fake API (no network).

| test | guards |
|---|---|
| `test_forecast_contract` | values land at the right cell and `delta`, -24 h filled, inactive cells NaN, retry after a rate limit, `validate_meteo` |
| `test_forecast_fails_with_too_many_missing_cells` | the 5 % rule |
| `test_empty_response_is_retried` | an empty response is an error, not a crash |
| `test_hist_raises_and_resumes` | history fails with missing cells and resumes from `.partial` |

The move from cpf was checked by running the old and the new collector against the same fake
API: identical datasets (see the cpf `REFACTOR_PLAN.md`, Phase 3).

## Dependencies

- `pandas <3`, `xarray <=2025.7.1`, `snakemake 9.0`, `snakemake_tools` from GitHub.
- `contract` group: `renewable_models` from the local checkout `../renewable_models` until its
  branch `feat/meteo-contract` is pushed (then switch to the git source); `tqdm` because
  `renewable_models` imports it without declaring it.

## Open points

From the review at the repo split (2026-11-25):

- History wind speeds are km/h, forecasts m/s. Switch the history to m/s together with its
  reader (cpf `load_hist_meteo`, Phase 4/5 of the cpf plan).
- One call per cell: a run takes long and uses half the daily free quota. The API accepts many
  coordinates per call (same quota weight), which would only shorten the run.
- NumPy warns about a generic timedelta unit during collection.
- Cosmetic ruff findings (C408, BLE001, SIM118, TRY002).
