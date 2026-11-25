# CLAUDE.md

**Full documentation lives in `docs/`** (Zensical, reading `mkdocs.yml`; `uv run zensical serve`).
Read the page for the area you touch before changing it. This file holds only the rules that
break things when ignored. When you change behavior, update the matching `docs/` page, not this file.

## Commands

```bash
uv sync --group contract
uv run pytest
uv run snakemake -s workflow/Snakefile -n latest         # dry run (needs RECAST_OUTPUT_PATH)
uv run snakemake -s workflow/Snakefile -c1 latest        # live: ~5,000 API calls
uv run zensical build -s                                 # check docs
```

## Where things are documented

| area | page |
|---|---|
| inputs, output files, variables, units, `.done` | `docs/data.md` |
| targets, retries, 5 % rule, quota, hosts, env vars | `docs/workflow.md` |
| tests, dependencies, open points | `docs/development.md` |

## Hard rules

- **Never write to the data root while testing.** Point `RECAST_OUTPUT_PATH` to a scratch root
  with `geo_config.yaml` and a few lines of `active_cells.csv`.
- **Never run a full live collection for testing**: it uses half the daily free API quota and
  the production collector needs it. Test with a handful of cells or the fake API.
- **The output file is a contract** owned by `renewable_models` (`validate_meteo`): dims, units,
  file name and attrs must stay the same as `recast_dwd`'s. A model added to
  `MODEL_VARIABLES` needs wind at 80 or 100 m.
- **Move/refactor and behavior changes go in separate commits.**
