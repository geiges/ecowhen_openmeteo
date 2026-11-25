import json

import numpy as np
import pandas as pd
import pytest
import xarray as xr
import yaml

from recast_openmeteo import api, collect

REF = pd.Timestamp("2026-11-25 18:00")
CELLS = [(47.1, 5.6), (47.2, 5.7), (47.3, 5.6)]


@pytest.fixture
def root(tmp_path):
    (tmp_path / "DEU").mkdir()
    geo = dict(lat_min=47.1, lat_max=47.3, n_lat=3, lon_min=5.6, lon_max=5.8, n_lon=3)
    (tmp_path / "DEU" / "geo_config.yaml").write_text(yaml.safe_dump(geo))
    pd.DataFrame(CELLS, columns=["lat", "lon"]).to_csv(
        tmp_path / "DEU" / "active_cells.csv", index=False
    )
    return str(tmp_path)


def value(lat, lon, i, t):
    return i + lat / 100 + lon / 1000 + t / 10000


class FakeResponse:
    def __init__(self, data):
        self.text = json.dumps(data)


def fake_forecast(calls):
    """Like the forecast API: hourly from 2 days before the ref day, 7 days long.
    The first call for the first cell fails with the minute limit."""

    def get(url, timeout=None):
        q = dict(p.split("=") for p in url.split("?")[1].split("&"))
        lat, lon = float(q["latitude"]), float(q["longitude"])
        calls.append((lat, lon))
        if len(calls) == 1:
            return FakeResponse(
                {"error": True, "reason": next(iter(api.API_LIMIT_ERRORS))}
            )
        times = pd.date_range(
            REF.normalize() - pd.Timedelta("2d"), periods=216, freq="1h"
        )
        hourly = {"time": [t.strftime("%Y-%m-%dT%H:%M") for t in times]}
        for i, var in enumerate(q["hourly"].split(",")):
            hourly[var] = [value(lat, lon, i, t) for t in range(len(times))]
        return FakeResponse({"hourly": hourly})

    return get


def test_forecast_contract(root, monkeypatch):
    calls = []
    monkeypatch.setattr(api.requests, "get", fake_forecast(calls))
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)

    ds = collect.to_contract(
        collect.collect_forecast(root, "DEU", "icon_seamless", REF)
    )

    assert len(calls) == len(CELLS) + 1  # one retry after the rate limit
    assert "meteo" not in ds.dims
    assert ds.attrs == {"tz": "UTC", "source": "Open-Meteo", "model": "icon_seamless"}
    assert list(ds.indexes["delta"][[0, -1]]) == [
        pd.Timedelta("-1d"),
        pd.Timedelta("6d"),
    ]
    # the first step (-24 h) is never filled (the API data is cut at > -24 h)
    assert ds["temperature_2m"].sel(delta="-1d").isnull().all()
    # value at delta 0 = API time index of REF (2 days + 18 h after the first time)
    t0 = 2 * 24 + 18
    assert ds["temperature_2m"].sel(
        lat=47.2, lon=5.7, delta="0h"
    ).item() == pytest.approx(value(47.2, 5.7, 0, t0))
    assert np.isnan(ds["temperature_2m"].sel(lat=47.3, lon=5.8)).all()  # inactive cell

    meteo = pytest.importorskip("renewable_models.meteo")
    meteo.validate_meteo(ds)


def test_hist_raises_and_resumes(root, tmp_path, monkeypatch):
    partial = str(tmp_path / "partial.ncdf")
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)

    def hist(variables, lat, lon, start, end, models):
        if lat == 47.3:
            return "error:unkown"
        times = pd.date_range(start, end, freq="1h")
        return pd.DataFrame([np.full(len(times), lat)], index=variables, columns=times)

    monkeypatch.setattr(collect.api, "historic_forecast_open_meteo_api", hist)
    with pytest.raises(RuntimeError, match="1 cells not retrieved"):
        collect.get_historic_meteo_data(
            root, "DEU", "temperature_2m", 2023, "icon_d2", partial
        )

    saved = xr.load_dataarray(partial)
    assert saved.sel(lat=47.2, lon=5.7).notnull().all()
    assert saved.sel(lat=47.3, lon=5.6).isnull().all()

    # resume: only the missing cell is requested again
    requested = []

    def hist_ok(variables, lat, lon, start, end, models):
        requested.append(lat)
        times = pd.date_range(start, end, freq="1h")
        return pd.DataFrame([np.full(len(times), lat)], index=variables, columns=times)

    monkeypatch.setattr(collect.api, "historic_forecast_open_meteo_api", hist_ok)
    da = collect.get_historic_meteo_data(
        root, "DEU", "temperature_2m", 2023, "icon_d2", partial
    )
    assert requested == [47.3]
    assert da.sel(lat=47.3, lon=5.6).notnull().all()


def test_empty_response_is_retried(monkeypatch):
    times = ["2026-11-25T00:00", "2026-11-25T01:00"]
    monkeypatch.setattr(
        api.requests,
        "get",
        lambda url, timeout=None: FakeResponse(
            {"hourly": {"time": times, "temperature_2m": [None, None]}}
        ),
    )
    res = api.get_open_meteo_forcast(["temperature_2m"], lon=5.6, lat=47.1, tz="UTC")
    assert res == "error:empty_data"


def test_forecast_fails_with_too_many_missing_cells(root, monkeypatch):
    monkeypatch.setattr(api.requests, "get", lambda url, timeout=None: 1 / 0)
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="3 of 3 cells not retrieved"):
        collect.collect_forecast(root, "DEU", "icon_seamless", REF)
    # 1 of 3 missing is tolerated with max_missing=0.5
    calls = []
    fake = fake_forecast(calls)

    def get(url, timeout=None):
        if "latitude=47.30" in url:
            return FakeResponse({"error": True, "reason": "other"})
        return fake(url)

    monkeypatch.setattr(api.requests, "get", get)
    ds = collect.collect_forecast(root, "DEU", "icon_seamless", REF, max_missing=0.5)
    assert ds["temperature_2m"].sel(lat=47.3, lon=5.6).isnull().all()
