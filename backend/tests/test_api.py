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


def _dynamic_compare_fixture() -> tuple[dict, list[dict]]:
    city = client.get("/api/v1/cities").json()["items"][0]
    param = client.get("/api/v1/parameters", params={"city_id": city["city_id"]}).json()["items"][0]
    stations = client.get(
        "/api/v1/stations",
        params={"city_id": city["city_id"], "parameter_id": param["parameter_id"]},
    ).json()["items"]
    sampled = [s for s in stations if s["has_sample_data"]]
    assert len(sampled) >= 2
    candidates = [
        {"id": "c1", "label": sampled[0]["name"], "lat": sampled[0]["latitude"], "lon": sampled[0]["longitude"]},
        {"id": "c2", "label": sampled[1]["name"], "lat": sampled[1]["latitude"], "lon": sampled[1]["longitude"]},
    ]
    payload = {
        "city_id": city["city_id"],
        "parameter_id": param["parameter_id"],
        "mode": "historical",
        "as_of": city["window_end_utc"],
        "window": {
            "start": city["window_start_utc"],
            "end": city["window_end_utc"],
            "duration_minutes": 192 * 60,
        },
        "activity": "walk",
        "candidates": candidates,
    }
    return payload, stations


def test_compare_valid_observation_only_never_recommends() -> None:
    payload, _stations = _dynamic_compare_fixture()
    # Use a 60-minute window ending at archive window_end_utc
    end = payload["window"]["end"]
    payload["window"] = {
        "start": "2026-11-08T17:30:00Z",
        "end": end,
        "duration_minutes": 60,
    }
    r = client.post("/api/v1/compare", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "observation_comparison_only"
    assert body["recommendation"] is None
    assert body["model_version"] is None
    assert body["distance_policy_km"] is None
    assert "UNSET_DISTANCE_POLICY" in body["reasons"]
    assert "NO_GROUND_ESTIMATE_MODEL" in body["reasons"]
    assert body["snapshot_id"]
    assert len(body["candidates"]) == 2
    for c in body["candidates"]:
        assert c["ground_estimate"] is None
        assert c["nearest_station"] is not None
        assert c["nearest_station"]["distance_km"] >= 0


def test_compare_future_window_is_unsupported() -> None:
    payload, _ = _dynamic_compare_fixture()
    payload["as_of"] = "2099-01-01T01:00:00Z"
    payload["window"] = {
        "start": "2099-01-01T00:00:00Z",
        "end": "2099-01-01T01:00:00Z",
        "duration_minutes": 60,
    }
    r = client.post("/api/v1/compare", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "unsupported_time_window"
    assert body["recommendation"] is None
    assert "FUTURE_WINDOW_UNSUPPORTED" in body["reasons"]


def test_compare_stale_or_missing_returns_insufficient_evidence() -> None:
    payload, stations = _dynamic_compare_fixture()
    # Early cutoff before observations are available -> no_sample / insufficient_evidence
    city = client.get("/api/v1/cities").json()["items"][0]
    early = city["window_start_utc"]
    from datetime import datetime, timedelta
    at = datetime.fromisoformat(early) + timedelta(minutes=30)
    payload["as_of"] = at.isoformat()
    payload["window"] = {
        "start": early,
        "end": at.isoformat(),
        "duration_minutes": 30,
    }
    r = client.post("/api/v1/compare", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "insufficient_evidence"
    assert body["recommendation"] is None
    assert any(c["evidence_status"] == "insufficient_evidence" for c in body["candidates"])
    assert stations  # referenced for clarity


def test_compare_rejects_duplicate_and_out_of_bounds_candidates() -> None:
    payload, _ = _dynamic_compare_fixture()
    payload["window"] = {
        "start": "2026-11-08T17:30:00Z",
        "end": payload["window"]["end"],
        "duration_minutes": 60,
    }
    # Duplicate ID
    dup_id = {**payload, "candidates": [payload["candidates"][0], {**payload["candidates"][1], "id": "c1"}]}
    assert client.post("/api/v1/compare", json=dup_id).status_code == 422

    # Duplicate point
    dup_pt = {
        **payload,
        "candidates": [
            payload["candidates"][0],
            {**payload["candidates"][1], "lat": payload["candidates"][0]["lat"], "lon": payload["candidates"][0]["lon"]},
        ],
    }
    assert client.post("/api/v1/compare", json=dup_pt).status_code == 422

    # Out of city bounds
    oob = {
        **payload,
        "candidates": [
            payload["candidates"][0],
            {**payload["candidates"][1], "lat": 0.0, "lon": 0.0},
        ],
    }
    assert client.post("/api/v1/compare", json=oob).status_code == 422

    # Naive timestamp rejected
    naive = {**payload, "as_of": "2026-11-08T18:30:00"}
    assert client.post("/api/v1/compare", json=naive).status_code == 422


def test_compare_window_cannot_extend_past_replay_clock():
    from datetime import datetime, timedelta
    payload, _ = _dynamic_compare_fixture()
    end = datetime.fromisoformat(payload["window"]["end"])
    payload["as_of"] = (end - timedelta(hours=1)).isoformat()
    payload["window"] = {"start": payload["as_of"], "end": end.isoformat(), "duration_minutes": 60}
    body = client.post("/api/v1/compare", json=payload).json()
    assert body["status"] == "unsupported_time_window"
    assert body["recommendation"] is None

def test_compare_nonmatching_interval_abstains_and_never_uses_later_data():
    from datetime import datetime, timedelta
    payload, _ = _dynamic_compare_fixture()
    end = datetime.fromisoformat(payload["window"]["end"]) - timedelta(hours=3)
    payload["window"] = {"start": (end - timedelta(minutes=30)).isoformat(), "end": end.isoformat(), "duration_minutes": 30}
    body = client.post("/api/v1/compare", json=payload).json()
    assert body["status"] == "insufficient_evidence"
    for candidate in body["candidates"]:
        obs = candidate["nearest_station"]
        if obs and obs["period_end_utc"]:
            assert datetime.fromisoformat(obs["period_end_utc"]) <= end

def test_compare_all_candidates_must_have_distinct_evidence():
    from app.config import get_settings
    from app.main import create_app
    from datetime import datetime, timedelta
    payload, stations = _dynamic_compare_fixture()
    end = datetime.fromisoformat(payload["window"]["end"])
    payload["window"] = {"start": (end - timedelta(hours=1)).isoformat(), "end": end.isoformat(), "duration_minutes": 60}
    absent = next(s for s in stations if not s["has_sample_data"])
    payload["candidates"].append({"id":"missing", "label":"Missing station", "lat": absent["latitude"], "lon": absent["longitude"]})
    scoped = TestClient(create_app(get_settings().model_copy(update={"compare_max_station_distance_km": 0.001})))
    body = scoped.post("/api/v1/compare", json=payload).json()
    assert body["status"] == "insufficient_evidence"
    assert body["recommendation"] is None


def test_analytics_real_data_bins_counts_and_cutoff():
    from datetime import datetime, timedelta

    city = client.get("/api/v1/cities").json()["items"][0]
    city_id = city["city_id"]
    param = client.get("/api/v1/parameters", params={"city_id": city_id}).json()["items"][0]["parameter_id"]
    stations = client.get("/api/v1/stations", params={"city_id": city_id, "parameter_id": param, "limit": 200}).json()["items"]
    sampled = next(s for s in stations if s["has_sample_data"])
    missing = next(s for s in stations if not s["has_sample_data"])

    win_start = city["window_start_utc"]
    win_end = city["window_end_utc"]
    res = client.get(
        "/api/v1/analytics",
        params=[
            ("city_id", city_id),
            ("parameter_id", param),
            ("from", win_start),
            ("to", win_end),
            ("as_of", win_end),
            ("station_ids", sampled["station_id"]),
            ("station_ids", missing["station_id"]),
        ],
    )
    assert res.status_code == 200
    body = res.json()
    assert body["expected_hours"] > 0
    assert body["city_timezone"] == city["timezone"]
    assert len(body["stations"]) == 2
    assert "weather" in body["unavailable_capabilities"]
    assert "forecast" in body["unavailable_capabilities"]

    by_id = {s["station_id"]: s for s in body["stations"]}
    s_bins = by_id[sampled["station_id"]]["bins"]
    assert len(s_bins) == body["expected_hours"]
    assert by_id[sampled["station_id"]]["count"] + by_id[sampled["station_id"]]["flagged_count"] + by_id[sampled["station_id"]]["missing_count"] == body["expected_hours"]
    m_series = by_id[missing["station_id"]]
    assert m_series["count"] == 0
    assert m_series["missing_count"] == body["expected_hours"]
    assert all(b["value"] is None and b["status"] == "missing" for b in m_series["bins"])

    # Earlier as_of cutoff must exclude later observations
    cutoff = (datetime.fromisoformat(win_start) + timedelta(hours=2)).isoformat()
    cut_res = client.get(
        "/api/v1/analytics",
        params=[
            ("city_id", city_id),
            ("parameter_id", param),
            ("from", win_start),
            ("to", win_end),
            ("as_of", cutoff),
            ("station_ids", sampled["station_id"]),
        ],
    )
    assert cut_res.status_code == 200
    cut_body = cut_res.json()
    assert cut_body["expected_hours"] == 2
    assert len(cut_body["stations"][0]["bins"]) == 2


def test_analytics_validation_rejects_invalid_inputs():
    city = client.get("/api/v1/cities").json()["items"][0]
    city_id = city["city_id"]
    param = client.get("/api/v1/parameters", params={"city_id": city_id}).json()["items"][0]["parameter_id"]
    win_start = city["window_start_utc"]
    win_end = city["window_end_utc"]

    # Missing station_ids
    assert (
        client.get(
            "/api/v1/analytics",
            params={"city_id": city_id, "parameter_id": param, "from": win_start, "to": win_end, "as_of": win_end},
        ).status_code
        == 422
    )
    # Unknown station
    assert (
        client.get(
            "/api/v1/analytics",
            params=[
                ("city_id", city_id),
                ("parameter_id", param),
                ("from", win_start),
                ("to", win_end),
                ("as_of", win_end),
                ("station_ids", "nonexistent-station"),
            ],
        ).status_code
        == 404
    )
    # Non-hourly aligned timestamp
    assert (
        client.get(
            "/api/v1/analytics",
            params=[
                ("city_id", city_id),
                ("parameter_id", param),
                ("from", "2026-11-08T18:45:00Z"),
                ("to", win_end),
                ("as_of", win_end),
                ("station_ids", "any"),
            ],
        ).status_code
        == 422
    )


def test_quality_includes_all_registry_stations_and_network_totals():
    city = client.get("/api/v1/cities").json()["items"][0]
    city_id = city["city_id"]
    param = client.get("/api/v1/parameters", params={"city_id": city_id}).json()["items"][0]["parameter_id"]
    all_stations = client.get("/api/v1/stations", params={"city_id": city_id, "limit": 200}).json()["items"]

    res = client.get(
        "/api/v1/quality",
        params={
            "city_id": city_id,
            "parameter_id": param,
            "from": city["window_start_utc"],
            "to": city["window_end_utc"],
            "as_of": city["window_end_utc"],
        },
    )
    assert res.status_code == 200
    body = res.json()
    net = body["network"]
    assert len(body["stations"]) == len(all_stations)
    assert net["catalog_station_count"] == len(all_stations)
    assert (
        net["valid_stations_as_of"]
        + net["stale_stations_as_of"]
        + net["flagged_stations_as_of"]
        + net["no_sample_stations_as_of"]
        == net["catalog_station_count"]
    )
    assert net["valid_bins_total"] + net["flagged_bins_total"] + net["missing_bins_total"] == net["expected_bins_total"]
    assert "coverage_radius" in body["unavailable_capabilities"]
    assert "model_reliability" in body["unavailable_capabilities"]

def test_quality_unknown_completeness_before_first_completed_hour():
    from datetime import datetime, timedelta
    city = client.get("/api/v1/cities").json()["items"][0]
    param = client.get("/api/v1/parameters", params={"city_id": city["city_id"]}).json()["items"][0]
    start = datetime.fromisoformat(city["window_start_utc"])
    r = client.get("/api/v1/quality", params={"city_id":city["city_id"],"parameter_id":param["parameter_id"],"from":start.isoformat(),"to":(start+timedelta(hours=1)).isoformat(),"as_of":(start+timedelta(minutes=30)).isoformat()})
    assert r.status_code == 200
    body = r.json()
    assert body["network"]["completeness_denominator"] == 0
    assert body["network"]["completeness_pct"] is None
    assert all(st["completeness_pct"] is None for st in body["stations"])
