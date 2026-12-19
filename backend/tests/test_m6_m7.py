"""Focused tests for M6 current evidence adapters and M7 experimental forecast."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

from fastapi.testclient import TestClient
import httpx
from pydantic import SecretStr

from app.adapters.current import clear_current_cache, fetch_openaq_current, fetch_openmeteo_cams
from app.forecast import run_experimental_forecast
from app.main import app
from app.models import ObservationRecord


def _make_obs(ts: datetime, value: float, unit: str = "µg/m³") -> ObservationRecord:
    return ObservationRecord(
        observation_id=f"obs-{ts.isoformat()}",
        source_id="xkdr_cpcb",
        sensor_id="s1",
        station_id="st1",
        city_id="chennai",
        parameter_id="pm25",
        value=value,
        unit=unit,
        period_start_utc=ts,
        period_end_utc=ts + timedelta(hours=1),
        observed_at_utc=ts + timedelta(hours=1),
        native_timestamp=ts.isoformat(),
        native_timezone="Asia/Kolkata",
        native_unit=unit,
        native_value=value,
        quality_flags=[],
        source_ref="test",
        attribution="test",
    )


def test_openaq_missing_key() -> None:
    clear_current_cache()
    res = fetch_openaq_current(
        city_id="chennai",
        bbox_wgs84=[80.1, 12.8, 80.4, 13.2],
        parameter_id="pm25",
        api_key=None,
    )
    assert res.status == "key_missing"
    assert res.items == []
    assert "CAW_OPENAQ_API_KEY" in (res.message or "")


def test_openaq_quality_filters_and_freshness() -> None:
    now = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/locations":
            return httpx.Response(200, json={
                "results": [
                    {
                        "id": 1,
                        "name": "Valid Station",
                        "isMobile": False,
                        "provider": {"name": "CPCB"},
                        "coordinates": {"latitude": 13.0, "longitude": 80.2},
                        "sensors": [{"id": 101, "parameter": {"name": "pm25", "units": "µg/m³"}}],
                    },
                    {
                        "id": 2,
                        "name": "Mobile Sensor",
                        "isMobile": True,
                        "sensors": [{"id": 102, "parameter": {"name": "pm25", "units": "µg/m³"}}],
                    },
                    {
                        "id": 3,
                        "name": "Negative Station",
                        "isMobile": False,
                        "sensors": [{"id": 103, "parameter": {"name": "pm25", "units": "µg/m³"}}],
                    },
                    {
                        "id": 4,
                        "name": "Future Station",
                        "isMobile": False,
                        "sensors": [{"id": 104, "parameter": {"name": "pm25", "units": "µg/m³"}}],
                    },
                ]
            })
        if request.url.path == "/v3/locations/1/latest":
            return httpx.Response(200, json={
                "results": [{"sensorsId": 101, "value": 42.5, "datetime": {"utc": "2026-12-19T09:00:00Z"}}]
            })
        if request.url.path == "/v3/locations/3/latest":
            return httpx.Response(200, json={
                "results": [{"sensorsId": 103, "value": -5.0, "datetime": {"utc": "2026-12-19T09:00:00Z"}}]
            })
        if request.url.path == "/v3/locations/4/latest":
            return httpx.Response(200, json={
                "results": [{"sensorsId": 104, "value": 10.0, "datetime": {"utc": "2026-12-19T12:00:00Z"}}]
            })
        return httpx.Response(404)

    res = fetch_openaq_current(
        city_id="chennai",
        bbox_wgs84=[80.1, 12.8, 80.4, 13.2],
        parameter_id="pm25",
        api_key=SecretStr("dummy-test-key"),
        transport=httpx.MockTransport(handler),
        now_utc=now,
        freshness_seconds=7200,
    )
    assert res.status == "ok"
    by_id = {item.location_id: item for item in res.items}
    assert 2 not in by_id  # mobile excluded
    assert by_id[1].status == "valid"
    assert by_id[1].value == 42.5
    assert by_id[3].status == "rejected"
    assert by_id[4].status == "rejected"


def test_openaq_rate_limit_and_auth_error() -> None:
    def rl_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(429)

    res_rl = fetch_openaq_current(
        city_id="chennai",
        bbox_wgs84=[80.1, 12.8, 80.4, 13.2],
        parameter_id="pm25",
        api_key=SecretStr("dummy"),
        transport=httpx.MockTransport(rl_handler),
    )
    assert res_rl.status == "rate_limited"

    def auth_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(401)

    res_auth = fetch_openaq_current(
        city_id="chennai",
        bbox_wgs84=[80.1, 12.8, 80.4, 13.2],
        parameter_id="pm25",
        api_key=SecretStr("dummy"),
        transport=httpx.MockTransport(auth_handler),
    )
    assert res_auth.status == "unavailable"


def test_openmeteo_cams_valid_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get("domains") == "cams_global"
        return httpx.Response(200, content=json.dumps({
            "latitude": 13.0,
            "longitude": 80.2,
            "current_units": {"pm2_5": "µg/m³"},
            "current": {"time": "2026-12-19T08:00", "pm2_5": 31.2},
            "hourly_units": {"pm2_5": "µg/m³"},
            "hourly": {
                "time": ["2026-12-19T08:00", "2026-12-19T09:00"],
                "pm2_5": [31.2, None],
            },
        }))

    res = fetch_openmeteo_cams(
        city_id="chennai",
        bbox_wgs84=[80.0, 12.8, 80.4, 13.2],
        parameter_id="pm25",
        transport=httpx.MockTransport(handler),
        now_utc=datetime(2026, 12, 19, 8, 30, tzinfo=timezone.utc),
    )
    assert res.status == "ok"
    assert res.current_value == 31.2
    assert res.hourly[1].value is None
    assert "CAMS" in res.attribution


def test_forecast_insufficient_data_abstains() -> None:
    start = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)
    obs = [_make_obs(start + timedelta(hours=i), 20.0 + i) for i in range(10)]
    res = run_experimental_forecast(
        city_id="chennai",
        station_id="st1",
        parameter_id="pm25",
        observations=obs,
        as_of_utc=start + timedelta(hours=10),
        provenance="test",
        min_train_samples=24,
        min_holdout_samples=6,
    )
    assert res.status == "insufficient_data"
    assert all(h.status == "insufficient_data" for h in res.horizons)


def test_forecast_chronology_no_leakage_and_baseline() -> None:
    start = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)
    # Deterministic gentle linear+sin wave so AR-ridge fits cleanly
    obs = [
        _make_obs(start + timedelta(hours=i), 30.0 + 0.5 * i + 5.0 * ((i % 6) - 2.5))
        for i in range(60)
    ]
    cutoff = start + timedelta(hours=50)
    res = run_experimental_forecast(
        city_id="chennai",
        station_id="st1",
        parameter_id="pm25",
        observations=obs,
        as_of_utc=cutoff,
        provenance="test",
        min_train_samples=20,
        min_holdout_samples=6,
    )
    assert res.status == "ok"
    assert res.available_hourly_points == 50  # 50 completed intervals, not the open hour
    for h in res.horizons:
        assert h.status == "ok"
        assert h.train_end_utc is not None and h.holdout_start_utc is not None
        assert h.train_end_utc <= h.holdout_start_utc  # no target leakage
        assert h.mae is not None and h.persistence_mae is not None
        assert h.benchmark_label in ("beats_persistence", "not_better_than_persistence")


def test_current_endpoints_disabled_by_default() -> None:
    from app.config import Settings
    from app.main import create_app
    client = TestClient(create_app(Settings(current_enabled=False)))
    r_m = client.get("/api/v1/current/measured", params={"city_id": "chennai", "parameter_id": "pm25"})
    assert r_m.status_code == 200
    assert r_m.json()["status"] == "disabled"
    r_mod = client.get("/api/v1/current/model", params={"city_id": "chennai", "parameter_id": "pm25"})
    assert r_mod.status_code == 200
    assert r_mod.json()["status"] == "disabled"


def test_real_archive_forecast_and_ist_cutoff():
    from app.repository import ReplayRepository
    from app.config import get_settings
    repo = ReplayRepository.from_settings(get_settings())
    client = TestClient(app)
    city = repo.city
    st = next(s for s in repo.result.stations if "Royapuram" in s.name)
    params = {"city_id":city.city_id,"station_id":st.station_id,"parameter_id":"pm25",
              "as_of":city.window_end_utc.isoformat()}
    payload = client.get("/api/v1/forecast/experimental", params=params).json()
    assert payload["status"] == "ok", payload
    assert payload["available_hourly_points"] > 100
    for horizon in payload["horizons"]:
        assert horizon["status"] == "ok", horizon
        issue = datetime.fromisoformat(horizon["issue_time_utc"])
        target = datetime.fromisoformat(horizon["target_time_utc"])
        assert issue == city.window_end_utc
        assert target - issue == timedelta(hours=horizon["horizon_hours"])
        assert datetime.fromisoformat(horizon["train_end_utc"]) <= datetime.fromisoformat(horizon["holdout_start_utc"])
        assert datetime.fromisoformat(horizon["holdout_end_utc"]) <= issue
    # Earliest archival cutoff and unsampled stations must not produce predictions.
    early = client.get("/api/v1/forecast/experimental", params={**params,"as_of":city.window_start_utc.isoformat()}).json()
    assert early["status"] == "insufficient_data"
    assert early["available_hourly_points"] == 0
    missing = next(s for s in repo.result.stations if not s.has_sample_data)
    none = client.get("/api/v1/forecast/experimental", params={**params,"station_id":missing.station_id}).json()
    assert none["status"] == "insufficient_data"


def test_forecast_excludes_open_interval_and_future_evidence():
    start = datetime(2026, 11, 1, 0, 30, tzinfo=timezone.utc)
    obs = [_make_obs(start + timedelta(hours=i), 30.0 + i) for i in range(60)]
    cutoff = start + timedelta(hours=50)
    args = dict(city_id="chennai", station_id="st1", parameter_id="pm25", as_of_utc=cutoff, provenance="test")
    before = run_experimental_forecast(observations=obs[:50], **args)
    after = run_experimental_forecast(observations=obs, **args)
    assert before == after
    assert after.available_hourly_points == 50


def test_bad_provider_response_no_fake_live_values():
    for payload in ({"current": {"pm2_5": -5, "time": "2026-12-19T07:00"},
                     "current_units": {"pm2_5": "ug/m3"},
                     "hourly": {"time": ["2026-12-19T08:00"], "pm2_5": [42]},
                     "hourly_units": {"pm2_5": "ppm"}}, []):
        result = fetch_openmeteo_cams(city_id="chennai", bbox_wgs84=[80,12,81,13], parameter_id="pm25",
            transport=httpx.MockTransport(lambda req: httpx.Response(200, json=payload)),
            now_utc=datetime(2026, 12, 19, 7, 30, tzinfo=timezone.utc))
        assert result.status == "unavailable"
        assert result.current_value is None
