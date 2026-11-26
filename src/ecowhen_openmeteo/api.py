"""
Open-Meteo API calls: forecast, historic forecast and archive, one location per call.

Moved from clean_power_forecast/api.py (2026-11-25). Errors are returned as strings
("error:min_limit", ...) that the caller maps to wait times (config.API_WAIT_TIMES).
"""

import json
import logging

import pandas as pd
import requests

logger = logging.getLogger(__name__)

API_LIMIT_ERRORS = {
    "Minutely API request limit exceeded. Please try again in one minute.": "error:min_limit",
    "Hourly API request limit exceeded. Please try again in the next hour.": "error:hour_limit",
    "Daily API request limit exceeded. Please try again in the next day.": "error:day_limit",
}


def _error_handling_open_meteo(response, data):
    if "error" not in data:
        return None
    error = API_LIMIT_ERRORS.get(data["reason"], "error:unkown")
    logger.warning(f"Open-Meteo error {error}: {data['reason']}")
    return error


def get_open_meteo_forcast(
    variables,
    lon,
    lat,
    tz,
    return_raw=False,
    past_days=2,
    forecast_model="icon_seamless",
):
    """
    Forecast for one location: {forecast_model: DataFrame (variables x time)},
    or an error string. See https://open-meteo.com/en/docs
    """

    rq = list()
    url = "https://api.open-meteo.com/v1/forecast?"
    rq.append(f"latitude={lat:1.2f}")
    rq.append(f"longitude={lon:1.2f}")
    rq.append("hourly=" + ",".join(variables))
    rq.append("current_weather=true")
    rq.append(f"past_days={past_days}")
    rq.append("windspeed_unit=ms")
    rq.append(f"timezone={tz}")
    rq.append("cell_selection=nearest")
    rq.append(f"models={forecast_model}")

    request = url + "&".join(rq)

    try:
        response = requests.get(request, timeout=5)
        data = json.loads(response.text)
    except Exception as ex:
        logger.warning(f"API call failed: {ex!r}")
        return "error:api_call_excution"

    if return_raw:
        return response

    error = _error_handling_open_meteo(response, data)
    if error is not None:
        return error

    time_cols = pd.to_datetime(data["hourly"]["time"])

    fcst_data = dict()
    fcst_data[forecast_model] = pd.DataFrame(
        index=variables, columns=time_cols, dtype=float
    )
    for var in variables:
        if var in data["hourly"].keys():
            fcst_data[forecast_model].loc[var, :] = data["hourly"][var]
        else:
            logger.warning(f"variable {var} not in response")

    if fcst_data[forecast_model].isnull().all().all():
        logger.warning(f"empty forecast for {lat:1.2f}, {lon:1.2f}")
        return "error:empty_data"

    return fcst_data


def _historic_call(url, params):
    response = requests.Session().get(url, params=params)
    try:
        data = json.loads(response.text)
    except Exception as ex:
        logger.warning(f"API call failed: {ex!r}")
        return "error:api_call_excution"

    error = _error_handling_open_meteo(response, data)
    if error is not None:
        return error

    time_cols = pd.to_datetime(data["hourly"]["time"], utc=True).tz_localize(None)

    df = pd.DataFrame(index=params["hourly"], columns=time_cols, dtype=float)
    for var in params["hourly"]:
        df.loc[var, :] = data["hourly"][var]
    return df


def historic_forecast_open_meteo_api(
    variables, lat, lon, start_date, end_date, models, timezone="UTC"
):
    """Archived forecasts of one model (variables x time) or an error string."""
    return _historic_call(
        "https://historical-forecast-api.open-meteo.com/v1/forecast?",
        {
            "latitude": lat,
            "longitude": lon,
            "start_date": start_date,
            "end_date": end_date,
            "hourly": variables,
            "timezone": timezone,
            "models": models,
        },
    )


def historic_open_meteo_api(variables, lat, lon, start_date, end_date, timezone="UTC"):
    """Reanalysis archive (variables x time) or an error string."""
    return _historic_call(
        "https://archive-api.open-meteo.com/v1/archive",
        {
            "latitude": lat,
            "longitude": lon,
            "start_date": start_date,
            "end_date": end_date,
            "hourly": variables,
            "timezone": timezone,
        },
    )
