"""Tests for the XKDR archived payload adapter and validation/quarantine rules."""
from pathlib import Path
from collections import Counter

from app.adapters.xkdr import XkdrArchiveAdapter

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = REPO_ROOT / "research" / "phase0" / "phase0" / "evidence"


def _make_adapter() -> XkdrArchiveAdapter:
    return XkdrArchiveAdapter(
        city="Chennai",
        start_ist="2026-11-01T00:00:00",
        end_ist="2026-11-09T00:00:00",
    )


def test_real_phase0_replay_counts() -> None:
    adapter = _make_adapter()
    result = adapter.load_from_files(
        EVIDENCE_DIR / "stations_chennai.json",
        [
            EVIDENCE_DIR / "chennai_nov2026_PM25.json",
            EVIDENCE_DIR / "chennai_nov2026_PM10.json",
        ],
    )
    assert len(result.stations) == 9
    assert sum(1 for s in result.stations if s.has_sample_data) == 7
    assert sum(1 for s in result.stations if not s.has_sample_data) == 2
    assert len(result.observations) == 2487
    by_param = Counter(o.parameter_id for o in result.observations)
    assert by_param["pm25"] == 1258
    assert by_param["pm10"] == 1229
    assert result.duplicates_dropped == 0
    assert len(result.quarantined) == 0


def test_deterministic_observation_ids() -> None:
    adapter = _make_adapter()
    r1 = adapter.load_from_files(
        EVIDENCE_DIR / "stations_chennai.json",
        [EVIDENCE_DIR / "chennai_nov2026_PM25.json"],
    )
    r2 = adapter.load_from_files(
        EVIDENCE_DIR / "stations_chennai.json",
        [EVIDENCE_DIR / "chennai_nov2026_PM25.json"],
    )
    assert [o.observation_id for o in r1.observations[:10]] == [
        o.observation_id for o in r2.observations[:10]
    ]


def test_quarantine_and_dedup_rules() -> None:
    adapter = _make_adapter()
    raw_stations = {
        "site_1": {
            "station_id": "site_1",
            "station_name": "Test Station",
            "city_name": "Chennai",
            "source": "cpcb_caaqm",
            "latitude": 13.0,
            "longitude": 80.2,
            "parameters": ["PM2.5"],
        }
    }
    payload = {
        "meta": {"agg": "raw", "truncated": False, "filters": {"source": "cpcb_caaqm", "parameter": ["PM2.5"]}},
        "data": [
            # Valid
            {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2026-11-01T00:00:00", "value": 25.0},
            # Duplicate of valid
            {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2026-11-01T00:00:00", "value": 25.0},
            # Missing field
            {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³"},
            # Unknown station
            {"station_id": "unknown", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2026-11-01T01:00:00", "value": 10.0},
            # Unknown unit
            {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "ppm", "collected_at": "2026-11-01T02:00:00", "value": 10.0},
            # Null value
            {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2026-11-01T03:00:00", "value": None},
            # Negative value
            {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2026-11-01T04:00:00", "value": -5.0},
            # Bool value
            {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2026-11-01T05:00:00", "value": True},
            # Unaligned timestamp
            {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2026-11-01T06:30:00", "value": 15.0},
            # Tz-aware timestamp (rejected for naive CPCB contract)
            {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2026-11-01T07:00:00+05:30", "value": 15.0},
            # Future timestamp (beyond end_ist)
            {"station_id": "site_1", "parameter_name": "PM2.5", "unit": "µg/m³", "collected_at": "2026-11-10T00:00:00", "value": 15.0},
        ],
    }
    res = adapter.parse_measurements(raw_stations, [("synthetic.json", payload)])
    assert len(res.observations) == 1
    assert res.duplicates_dropped == 1
    reasons = Counter(q.reason for q in res.quarantined)
    assert reasons["INVALID_SCHEMA"] == 1
    assert reasons["UNKNOWN_STATION"] == 1
    assert reasons["UNKNOWN_UNIT"] == 1
    assert reasons["MISSING_VALUE"] == 1
    assert reasons["NEGATIVE_VALUE"] == 1
    assert reasons["INVALID_VALUE"] == 1
    assert reasons["UNALIGNED_TIMESTAMP"] == 1
    assert reasons["INVALID_TIMESTAMP"] == 1
    assert reasons["FUTURE_TIMESTAMP"] == 1
