"""One variable of one year from the Open-Meteo historic forecast API.

Was data_management.collect_historic_meteo_data. Snakemake removes the output before
the job starts, so the download resumes from `{output}.partial`. Wind speeds are in
km/h (the call does not set windspeed_unit), as in the existing meteo_hist files."""

import logging
import os

from ecowhen_openmeteo import collect

if __name__ == "__main__":
    if "snakemake" not in globals():
        from _helpers import mock_snakemake

        snakemake = mock_snakemake(
            rulename="collect_openmeteo_hist",
            geo_id="DEU",
            model="icon_d2",
            year="2023",
            variable="temperature_2m",
        )
    logging.basicConfig(level=logging.INFO)
    w = snakemake.wildcards
    out = snakemake.output[0]
    partial = out + ".partial"
    os.makedirs(os.path.dirname(out), exist_ok=True)

    root = os.environ["RECAST_OUTPUT_PATH"]
    hist_da = collect.get_historic_meteo_data(
        root, w.geo_id, w.variable, int(w.year), w.model, partial
    )
    hist_da.to_netcdf(
        out, encoding={"__xarray_dataarray_variable__": {"zlib": True, "complevel": 2}}
    )
    if os.path.exists(partial):
        os.remove(partial)
