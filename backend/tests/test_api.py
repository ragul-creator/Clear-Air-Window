"""Integration tests for the FastAPI /api/v1 historical replay API."""
from fastapi.testclient import TestClient

from app.main import create_app

client = TestClient(create_app())


def test_health_and_sources() -> None:
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["mode"] == "historical_replay_only"
    assert body["live_mode_enabled"] is False
    assert body["catalog_stations"] == 9
    assert body["valid_observations"] == 2487

    s = client.get("/api/v1/sources")
    assert s.status_code == 200
    assert len(s.json()["items"]) == 1
    assert "XKDR" in s.json()["items"][0]["attribution"]


def test_cities_and_parameters_only_audited_replay_city() -> None:
    r = client.get("/api/v1/cities")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["city_id"] == "chennai"
    assert items[0]["capabilities"]["live_mode"] is False

    assert client.get("/api/v1/cities/delhi").status_code == 404

    p = client.get("/api/v1/parameters", params={"city_id": "chennai"})
    assert p.status_code == 200
    param_ids = {x["parameter_id"] for x in p.json()["items"]}
    assert param_ids == {"pm25", "pm10"}


def test_stations_include_no_sample_gaps() -> None:
    r = client.get("/api/v1/stations", params={"city_id": "chennai"})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 9
    by_id = {s["station_id"]: s for s in body["items"]}
    # Alandur Bus Depot and Gandhi Nagar Ennore have 0 rows in Nov 1-8 2026
    assert by_id["site_293"]["has_sample_data"] is False
    assert by_id["site_293"]["gap_state"] == "no_sample"
    assert by_id["site_5618"]["has_sample_data"] is False
    assert by_id["site_5618"]["gap_state"] == "no_sample"
    # Manali CPCB has 192/192 for both PM2.5 and PM10
    assert by_id["site_306"]["gap_state"] == "complete"

    assert client.get("/api/v1/stations/does-not-exist").status_code == 404


def test_latest_as_of_enforces_no_future_data() -> None:
    cutoff = "2026-11-02T00:00:00Z"
    r = client.get(
        "/api/v1/observations/latest",
        params={"city_id": "chennai", "parameter_id": "pm25", "as_of": cutoff},
    )
    assert r.status_code == 200
    for item in r.json()["items"]:
        if item["observation"] is not None:
            assert item["observation"]["period_end_utc"] <= cutoff
        else:
            assert item["status"] == "no_sample"


def test_history_bounds_gaps_and_no_future_data() -> None:
    cutoff = "2026-11-01T12:00:00Z"
    r = client.get(
        "/api/v1/observations/history",
        params={
            "station_id": "site_306",
            "parameter_id": "pm25",
            "as_of": cutoff,
            "limit": 10,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert len(body["items"]) <= 10
    for obs in body["items"]:
        assert obs["period_end_utc"] <= cutoff

    # Station with no sample returns empty list with gap_state=no_sample
    g = client.get(
        "/api/v1/observations/history",
        params={"station_id": "site_293", "parameter_id": "pm25"},
    )
    assert g.status_code == 200
    assert g.json()["valid_count"] == 0
    assert g.json()["gap_state"] == "no_sample"

    # Limit over max rejected
    assert client.get("/api/v1/stations", params={"city_id": "chennai", "limit": 9999}).status_code == 422


def test_snapshot_manifest_matches_phase0_audit() -> None:
    r = client.get("/api/v1/snapshots/chennai")
    assert r.status_code == 200
    snap = r.json()
    assert snap["catalog_station_count"] == 9
    assert snap["stations_with_samples"] == 7
    assert snap["valid_observations_total"] == 2487
    assert snap["completeness_sampled_stations_pct"] == 92.52
    assert snap["completeness_all_catalog_pct"] == 71.96
    assert snap["live_mode_enabled"] is False
