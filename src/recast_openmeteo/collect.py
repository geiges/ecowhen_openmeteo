"""
Collect Open-Meteo forecasts and history for the active cells of the model grid.

Moved from clean_power_forecast (2026-11-25): meteo.Meteo_reference.create_new,
init_forecast_data, _add_data_at_position, save_multi_data, check_completeness,
init_historic_dataarray, data_management.get_historic_meteo_data and the
meteo/collector dicts of config.py. Grid and active cells come from the data root
(geo_config.yaml, active_cells.csv, both written by ecowhen_capacity).
"""

import logging
import os
import time
from datetime import datetime

import numpy as np
import pandas as pd
import xarray as xr
import yaml

from recast_openmeteo import api

logger = logging.getLogger(__name__)

# was config.meteo_config
BACKCAST = "-1 days +00:00:00"
FORECAST = "6 days 00:00:00"
TIME_DELTA = "1h"
API_RETRIES = 5
DIMENSIONS = ["lat", "lon", "ref_time", "delta", "meteo"]
HISTORIC_VARIABLES = [
    "windspeed_80m",
    "temperature_2m",
    "direct_normal_irradiance",
    "diffuse_radiation",
    "shortwave_radiation",
    "wind_direction_80m",
    "snow_depth",
    "snowfall",
]

# was config.open_meteo_model_variabels (second definition, the one in effect)
MODEL_VARIABLES = {
    "icon_seamless": [
        "temperature_2m",
        "direct_normal_irradiance",
        "diffuse_radiation",
        "shortwave_radiation",
        "windspeed_80m",
        "windspeed_120m",
        "wind_direction_80m",
        "snow_depth",
        "snowfall",
    ],
    "meteofrance_seamless": [
        "temperature_2m",
        "direct_normal_irradiance",
        "diffuse_radiation",
        "shortwave_radiation",
        "windspeed_10m",
        "windspeed_100m",
        "wind_direction_100m",
        "snowfall",
    ],
    "ecmwf_ifs025": [
        "temperature_2m",
        "direct_normal_irradiance",
        "diffuse_radiation",
        "shortwave_radiation",
        "windspeed_10m",
        "wind_direction_10m",
    ],
    "knmi_seamless": [
        "temperature_2m",
        "direct_normal_irradiance",
        "diffuse_radiation",
        "shortwave_radiation",
        "windspeed_10m",
        "wind_direction_10m",
    ],
    "metno_nordic": [
        "temperature_2m",
        "direct_normal_irradiance",
        "diffuse_radiation",
        "shortwave_radiation",
        "windspeed_10m",
        "wind_direction_10m",
    ],
}

# share of active cells that may be missing after API_RETRIES rounds
MAX_MISSING = 0.05

# was config.open_meteo_api_wait_times, seconds
API_WAIT_TIMES = {
    "error:min_limit": 15,
    "error:hour_limit": 60 * 15,
    "error:day_limit": 60 * 60 * 6,
}


# %% grid


def load_geo(root, geo_id):
    """(geo_config dict, active cells DataFrame with lat, lon)."""
    with open(os.path.join(root, geo_id, "geo_config.yaml")) as fid:
        geo_cfg = yaml.safe_load(fid)
    active_cells = pd.read_csv(os.path.join(root, geo_id, "active_cells.csv"))
    return geo_cfg, active_cells


def generate_grid_coordinates(geo_cfg):
    lats = np.linspace(geo_cfg["lat_min"], geo_cfg["lat_max"], geo_cfg["n_lat"]).round(
        1
    )
    lons = np.linspace(geo_cfg["lon_min"], geo_cfg["lon_max"], geo_cfg["n_lon"]).round(
        1
    )
    return lats, lons


def ref_folder(root, geo_id, ref_time):
    return os.path.join(
        root, geo_id, "meteo_data", ref_time.round("60min").strftime("%Y/%m/%dH%H")
    )


# %% forecast


def init_forecast_data(geo_cfg, ref_time, forecast_model):
    td_coord = pd.timedelta_range(BACKCAST, FORECAST, freq=TIME_DELTA)
    lat_coord, lon_coord = generate_grid_coordinates(geo_cfg)

    ds = xr.Dataset()
    for var in MODEL_VARIABLES[forecast_model]:
        ds[var] = xr.DataArray(
            None,
            dims=DIMENSIONS,
            coords=dict(
                lat=(["lat"], lat_coord),
                lon=(["lon"], lon_coord),
                ref_time=(["ref_time"], [ref_time]),
                delta=(["delta"], td_coord),
                meteo=(["meteo"], [forecast_model]),
            ),
        )
    return ds


def _add_data_at_position(ds, meteo_data_full, lat, lon, ref_time, forecast_model):
    meteo_data = meteo_data_full[forecast_model]
    meteo_data.columns = (meteo_data.columns - ref_time).round("60min")

    mask = meteo_data.columns > BACKCAST
    meteo_data = meteo_data.loc[:, meteo_data.columns[mask]]
    cols = meteo_data.columns.intersection(ds.coords["delta"])

    for var in meteo_data.index:
        ds[var].loc[lat, lon, ref_time, cols, forecast_model] = meteo_data.loc[
            var, cols
        ]
    return ds


def collect_forecast(
    root, geo_id, forecast_model, ref_time, tz="UTC", max_missing=MAX_MISSING
):
    """Forecast of all active cells for `ref_time` (naive, in `tz`); was
    Meteo_reference.create_new. Cells still missing after API_RETRIES rounds stay NaN;
    raises if that is more than `max_missing` (share) of the active cells."""
    geo_cfg, active_cells = load_geo(root, geo_id)
    ds = init_forecast_data(geo_cfg, ref_time, forecast_model)
    ds.attrs["tz"] = tz

    cells = list(zip(active_cells.lat, active_cells.lon))
    api_success = pd.Series({cell: False for cell in cells})

    for _ in range(API_RETRIES):
        for lat, lon in cells:
            if api_success.loc[lat, lon]:
                continue

            meteo_data = api.get_open_meteo_forcast(
                MODEL_VARIABLES[forecast_model],
                lat=lat,
                lon=lon,
                tz=tz,
                forecast_model=forecast_model,
            )

            if isinstance(meteo_data, str):
                wait_in_sec = API_WAIT_TIMES.get(meteo_data, 10)
                logger.info(f"{meteo_data}: wait for {wait_in_sec} seconds")
                time.sleep(wait_in_sec)
                continue

            ds = _add_data_at_position(
                ds, meteo_data, lat, lon, ref_time, forecast_model
            )
            api_success.loc[lat, lon] = True

        if api_success.all():
            logger.info("All cells retrieved")
            break
    else:
        n_missing = sum(~api_success)
        msg = f"{n_missing} of {len(cells)} cells not retrieved"
        if n_missing > max_missing * len(cells):
            raise RuntimeError(msg)
        logger.warning(msg)

    return ds


def to_contract(ds):
    """Dataset in the meteo contract (renewable_models.validate_meteo): no `meteo` dim,
    float values, the model in the attrs as in recast_dwd."""
    model = ds["meteo"].item()
    ds = ds.squeeze("meteo", drop=True).astype(float)
    ds.attrs.update(source="Open-Meteo", model=model)
    return ds


def save_forecast(ds, path):
    encoding = {var: {"zlib": True, "complevel": 3} for var in ds.data_vars}
    ds.to_netcdf(path, encoding=encoding)


def check_completeness(ds, n_active_cells):
    """Share of filled values per variable, as a text report."""
    n_all_data = n_active_cells * len(ds.delta)
    share_complete = (~ds.isnull()).sum(dim=["lon", "lat", "delta"]) / n_all_data * 100
    lines = [f"Collection Report {pd.DatetimeIndex(ds.ref_time)[0]}", "Completeness:"]
    lines += [f"{var}: {share_complete[var].item():2.2f}%" for var in ds.data_vars]
    return "\n".join(lines)


# %% history


def init_historic_dataarray(geo_cfg, year):
    time_index = pd.date_range(f"{year}-01-01", f"{int(year) + 1}-01-01", freq="1h")
    time_index = time_index[time_index.year == year]
    lat_coord, lon_coord = generate_grid_coordinates(geo_cfg)
    return xr.DataArray(
        None,
        dims=["lat", "lon", "time"],
        coords=dict(
            lat=(["lat"], lat_coord),
            lon=(["lon"], lon_coord),
            time=(["time"], time_index),
        ),
    )


open_meteo_calls = dict()


def count_api_calls(factor):
    today_str = datetime.now().strftime("%Y-%m-%d")
    open_meteo_calls[today_str] = open_meteo_calls.get(today_str, 0) + factor


def api_above_limit(api_limit=10000):
    return open_meteo_calls.get(datetime.now().strftime("%Y-%m-%d"), 0) > api_limit


def get_historic_meteo_data(root, geo_id, variable, year, model, file_path):
    """One variable for one year from the historic forecast API of `model`.

    Resumes from `file_path` if it exists and saves there every 250 cells, and when
    cells are still missing after API_RETRIES rounds (then it raises)."""
    geo_cfg, active_cells = load_geo(root, geo_id)

    if os.path.exists(file_path):
        hist_da = xr.load_dataarray(file_path)
    else:
        hist_da = init_historic_dataarray(geo_cfg, year=year)

    hist_da = hist_da.assign_coords({"variable": variable})
    hist_da = hist_da.transpose("lat", "lon", "time")
    start_date = f"{year}-01-01"
    end_date = f"{int(year) + 1}-01-01"

    cells = list(zip(active_cells.lat, active_cells.lon))
    api_success = pd.Series({cell: False for cell in cells})
    for lat, lon in cells:
        if (~hist_da.loc[{"lat": lat, "lon": lon}].isnull()).any():
            api_success.loc[lat, lon] = True

    if api_success.all():
        return hist_da

    for _ in range(API_RETRIES):
        n_to_save = 0
        for lat, lon in cells:
            if api_success.loc[lat, lon]:
                continue

            while api_above_limit():
                logger.info("Daily limit exceeded, waiting for 6 hours")
                hist_da.to_netcdf(file_path)
                time.sleep(60 * 60 * 6)

            meteo_data = api.historic_forecast_open_meteo_api(
                [variable], lat, lon, start_date, end_date, models=model
            )
            count_api_calls(2.65)

            if isinstance(meteo_data, str):
                wait_in_sec = API_WAIT_TIMES.get(meteo_data, 0)
                logger.info(f"{meteo_data}: wait for {wait_in_sec} seconds")
                time.sleep(wait_in_sec)
                continue

            time_intersection = meteo_data.columns.intersection(hist_da.time)
            hist_da.loc[lat, lon, time_intersection] = meteo_data.loc[
                variable, time_intersection
            ]
            api_success.loc[lat, lon] = True
            n_to_save += 1
            if n_to_save == 250:
                hist_da.to_netcdf(file_path)
                n_to_save = 0

        if api_success.all():
            logger.info("All cells retrieved")
            break
    else:
        hist_da.to_netcdf(file_path)
        raise RuntimeError(
            f"{sum(~api_success)} cells not retrieved, saved {file_path}"
        )

    return hist_da
