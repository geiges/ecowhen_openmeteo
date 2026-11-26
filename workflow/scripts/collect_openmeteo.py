"""Open-Meteo forecast of all active cells for one ref (was the Collector_Bot)."""

import logging
import os

import pandas as pd

from ecowhen_openmeteo import collect

if __name__ == "__main__":
    if "snakemake" not in globals():
        from _helpers import mock_snakemake

        snakemake = mock_snakemake(
            rulename="collect_openmeteo",
            geo_id="DEU",
            year="2026",
            month="11",
            day="25",
            hour="18",
            model="icon_seamless",
        )
    logging.basicConfig(
        filename=snakemake.log[0],
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    w = snakemake.wildcards
    ref_time = pd.Timestamp(f"{w.year}-{w.month}-{w.day} {w.hour}:00")
    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    # the API only gives the current forecast: never store it under another ref
    if abs(now - ref_time) > pd.Timedelta("1h"):
        raise ValueError(
            f"ref {ref_time} is not the current hour ({now:%Y-%m-%d %H:%M})"
        )

    root = os.environ["RECAST_OUTPUT_PATH"]
    ds = collect.collect_forecast(root, w.geo_id, w.model, ref_time, tz="UTC")
    ds = collect.to_contract(ds)
    n_cells = len(pd.read_csv(snakemake.input.active_cells))
    logging.info(collect.check_completeness(ds, n_cells))
    collect.save_forecast(ds, snakemake.output.data)
