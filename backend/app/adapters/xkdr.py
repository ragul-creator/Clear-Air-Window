"""Validated provider adapter for archived XKDR CPCB raw JSON payloads."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from app.models import (
    ObservationRecord,
    ParameterRecord,
    QuarantineRecord,
    SensorRecord,
    SourceRecord,
    StationRecord,
)

SOURCE_ID = "xkdr_cpcb_caaqm"
ATTRIBUTION = "XKDR / CPCB CAAQM"
ALLOWED_UNITS = {"µg/m³"}
PERIOD = timedelta(hours=1)

PARAMETER_METADATA: dict[str, tuple[str, str, int]] = {
    "PM2.5": ("pm25", "PM2.5", 2),
    "PM10": ("pm10", "PM10", 2),
}


def normalize_parameter_id(native_name: str) -> str:
    if native_name in PARAMETER_METADATA:
        return PARAMETER_METADATA[native_name][0]
    return native_name.strip().lower().replace(".", "").replace("-", "_").replace(" ", "_")


def make_slug(name: str) -> str:
    return name.strip().lower().replace(" ", "-").replace("_", "-")


def deterministic_observation_id(
    source_id: str,
    station_id: str,
    parameter_id: str,
    period_start_utc: datetime,
    unit: str,
) -> str:
    logical = "|".join(
        [source_id, station_id, parameter_id, period_start_utc.isoformat(), unit]
    )
    return hashlib.sha256(logical.encode("utf-8")).hexdigest()


def parse_naive_ist(value: str, zone: ZoneInfo) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is not None:
        raise ValueError("EXPECTED_NAIVE_TIMESTAMP")
    return dt.replace(tzinfo=zone)


@dataclass
class AdapterResult:
    source: SourceRecord
    stations: list[StationRecord]
    sensors: list[SensorRecord]
    parameters: list[ParameterRecord]
    observations: list[ObservationRecord]
    quarantined: list[QuarantineRecord] = field(default_factory=list)
    city_state: str | None = None
    duplicates_dropped: int = 0
    window_start_utc: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    window_end_utc: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    window_start_ist: str = ""
    window_end_exclusive_ist: str = ""
    expected_hours: int = 0


class XkdrArchiveAdapter:
    """Reads immutable archived XKDR JSON files and emits canonical records."""

    def __init__(
        self,
        *,
        city: str,
        start_ist: str,
        end_ist: str,
        source_timezone: str = "Asia/Kolkata",
        adapter_version: str = "xkdr-cpcb-v1",
        schema_version: str = "1.0.0",
    ) -> None:
        self.city = city
        self.city_id = make_slug(city)
        self.zone = ZoneInfo(source_timezone)
        self.start_dt = parse_naive_ist(start_ist, self.zone)
        self.end_dt = parse_naive_ist(end_ist, self.zone)
        if self.end_dt <= self.start_dt or (self.end_dt - self.start_dt) % PERIOD:
            raise ValueError("Replay window must contain whole hours with end > start")
        self.expected_hours = int((self.end_dt - self.start_dt) / PERIOD)
        self.adapter_version = adapter_version
        self.schema_version = schema_version

    def build_source_record(self) -> SourceRecord:
        return SourceRecord(
            source_id=SOURCE_ID,
            display_name="XKDR India Air Quality Database (CPCB CAAQM archive)",
            docs_url="https://github.com/xKDR/Air-Quality-Database/blob/main/docs/PUBLIC_API.md",
            license_id="CC-BY-4.0",
            attribution="XKDR Forum India Air Quality Database / Central Pollution Control Board (CAAQM)",
            allowed_operations=["historical_replay"],
            adapter_version=self.adapter_version,
            enabled=True,
            last_health="archived_offline",
            notes=(
                "Preliminary network measurements provided as received. "
                "CPCB timestamps are naive IST stamped at start of hour. "
                "US Embassy source excluded to avoid mixing conventions."
            ),
        )

    def load_station_payload(self, payload: dict) -> tuple[dict[str, dict], list[QuarantineRecord]]:
        data = payload.get("data")
        if not isinstance(data, list):
            raise ValueError("Station payload missing 'data' list")
        stations: dict[str, dict] = {}
        quarantined: list[QuarantineRecord] = []
        for raw in data:
            if not isinstance(raw, dict):
                quarantined.append(QuarantineRecord(raw_file="stations", reason="INVALID_SCHEMA"))
                continue
            if raw.get("source") != "cpcb_caaqm" or raw.get("city_name") != self.city:
                continue
            sid = raw.get("station_id")
            name = raw.get("station_name")
            lat = raw.get("latitude")
            lon = raw.get("longitude")
            params = raw.get("parameters")
            if not sid or not name or not isinstance(params, list):
                quarantined.append(
                    QuarantineRecord(
                        raw_file="stations",
                        reason="INVALID_SCHEMA",
                        station_id=str(sid) if sid else None,
                    )
                )
                continue
            if (
                not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in (lat, lon))
                or not (-90.0 <= lat <= 90.0)
                or not (-180.0 <= lon <= 180.0)
            ):
                quarantined.append(
                    QuarantineRecord(
                        raw_file="stations",
                        reason="INVALID_COORDINATES",
                        station_id=sid,
                    )
                )
                continue
            stations[sid] = raw
        return stations, quarantined

    def parse_measurements(
        self,
        raw_stations: dict[str, dict],
        measurement_payloads: list[tuple[str, dict]],
    ) -> AdapterResult:
        quarantined: list[QuarantineRecord] = []
        observations: list[ObservationRecord] = []
        seen_keys: set[str] = set()
        duplicates = 0
        observed_params_native: set[str] = set()

        for raw_file, payload in measurement_payloads:
            meta = payload.get("meta")
            data = payload.get("data")
            if not isinstance(meta, dict) or not isinstance(data, list):
                raise ValueError(f"Malformed measurement payload in {raw_file}")
            filters = meta.get("filters") or {}
            if meta.get("truncated") or meta.get("agg") != "raw" or filters.get("source") != "cpcb_caaqm":
                raise ValueError(f"Expected complete CPCB raw payload in {raw_file}")
            for p in filters.get("parameter") or []:
                observed_params_native.add(p)

            for rec in data:
                if not isinstance(rec, dict):
                    quarantined.append(QuarantineRecord(raw_file=raw_file, reason="INVALID_SCHEMA"))
                    continue
                try:
                    sid = rec["station_id"]
                    native_param = rec["parameter_name"]
                    unit = rec["unit"]
                    value = rec["value"]
                    collected_at = rec["collected_at"]
                except KeyError:
                    quarantined.append(
                        QuarantineRecord(
                            raw_file=raw_file,
                            reason="INVALID_SCHEMA",
                            station_id=rec.get("station_id"),
                            parameter_name=rec.get("parameter_name"),
                            collected_at=rec.get("collected_at"),
                            unit=rec.get("unit"),
                            value=rec.get("value"),
                        )
                    )
                    continue

                station_raw = raw_stations.get(sid)
                if station_raw is None:
                    quarantined.append(
                        QuarantineRecord(
                            raw_file=raw_file,
                            reason="UNKNOWN_STATION",
                            station_id=str(sid),
                            parameter_name=str(native_param),
                            collected_at=str(collected_at),
                            unit=str(unit),
                            value=value,
                        )
                    )
                    continue

                if native_param not in station_raw.get("parameters", []):
                    quarantined.append(
                        QuarantineRecord(
                            raw_file=raw_file,
                            reason="UNKNOWN_PARAMETER",
                            station_id=sid,
                            parameter_name=str(native_param),
                            collected_at=str(collected_at),
                            unit=str(unit),
                            value=value,
                        )
                    )
                    continue

                if unit not in ALLOWED_UNITS:
                    quarantined.append(
                        QuarantineRecord(
                            raw_file=raw_file,
                            reason="UNKNOWN_UNIT",
                            station_id=sid,
                            parameter_name=str(native_param),
                            collected_at=str(collected_at),
                            unit=str(unit),
                            value=value,
                        )
                    )
                    continue

                if value is None:
                    quarantined.append(
                        QuarantineRecord(
                            raw_file=raw_file,
                            reason="MISSING_VALUE",
                            station_id=sid,
                            parameter_name=str(native_param),
                            collected_at=str(collected_at),
                            unit=unit,
                            value=value,
                        )
                    )
                    continue

                if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                    quarantined.append(
                        QuarantineRecord(
                            raw_file=raw_file,
                            reason="INVALID_VALUE",
                            station_id=sid,
                            parameter_name=str(native_param),
                            collected_at=str(collected_at),
                            unit=unit,
                            value=value,
                        )
                    )
                    continue

                if value < 0:
                    quarantined.append(
                        QuarantineRecord(
                            raw_file=raw_file,
                            reason="NEGATIVE_VALUE",
                            station_id=sid,
                            parameter_name=str(native_param),
                            collected_at=str(collected_at),
                            unit=unit,
                            value=value,
                        )
                    )
                    continue

                try:
                    dt_ist = parse_naive_ist(str(collected_at), self.zone)
                except ValueError:
                    quarantined.append(
                        QuarantineRecord(
                            raw_file=raw_file,
                            reason="INVALID_TIMESTAMP",
                            station_id=sid,
                            parameter_name=str(native_param),
                            collected_at=str(collected_at),
                            unit=unit,
                            value=value,
                        )
                    )
                    continue

                if dt_ist.minute or dt_ist.second or dt_ist.microsecond:
                    quarantined.append(
                        QuarantineRecord(
                            raw_file=raw_file,
                            reason="UNALIGNED_TIMESTAMP",
                            station_id=sid,
                            parameter_name=str(native_param),
                            collected_at=str(collected_at),
                            unit=unit,
                            value=value,
                        )
                    )
                    continue

                if dt_ist < self.start_dt:
                    continue
                if dt_ist >= self.end_dt:
                    quarantined.append(
                        QuarantineRecord(
                            raw_file=raw_file,
                            reason="FUTURE_TIMESTAMP",
                            station_id=sid,
                            parameter_name=str(native_param),
                            collected_at=str(collected_at),
                            unit=unit,
                            value=value,
                        )
                    )
                    continue

                param_id = normalize_parameter_id(native_param)
                period_start_utc = dt_ist.astimezone(timezone.utc)
                period_end_utc = (dt_ist + PERIOD).astimezone(timezone.utc)
                obs_id = deterministic_observation_id(
                    SOURCE_ID, sid, param_id, period_start_utc, unit
                )

                if obs_id in seen_keys:
                    duplicates += 1
                    continue
                seen_keys.add(obs_id)

                sensor_id = f"{SOURCE_ID}:{sid}:{param_id}"
                observations.append(
                    ObservationRecord(
                        observation_id=obs_id,
                        source_id=SOURCE_ID,
                        sensor_id=sensor_id,
                        station_id=sid,
                        city_id=self.city_id,
                        parameter_id=param_id,
                        value=float(value),
                        unit=unit,
                        period_start_utc=period_start_utc,
                        period_end_utc=period_end_utc,
                        observed_at_utc=period_start_utc,
                        native_timestamp=str(collected_at),
                        native_timezone=str(self.zone),
                        native_unit=unit,
                        native_value=float(value),
                        quality_flags=[],
                        source_ref=raw_file,
                        attribution=ATTRIBUTION,
                        revision=1,
                        kind="historical_observation",
                        schema_version=self.schema_version,
                    )
                )

        # Build canonical parameter catalogue from observed filters
        parameters: list[ParameterRecord] = []
        for native_p in sorted(observed_params_native):
            param_id, display_name, precision = PARAMETER_METADATA.get(
                native_p, (normalize_parameter_id(native_p), native_p, 2)
            )
            parameters.append(
                ParameterRecord(
                    parameter_id=param_id,
                    name=display_name,
                    canonical_unit="µg/m³",
                    averaging_interval_seconds=3600,
                    display_precision=precision,
                    aqi_standard_support=False,
                )
            )

        # Build canonical stations and sensors (including stations with 0 sample observations)
        obs_count_by_station: dict[str, int] = {}
        obs_count_by_station_param: dict[tuple[str, str], int] = {}
        for obs in observations:
            obs_count_by_station[obs.station_id] = obs_count_by_station.get(obs.station_id, 0) + 1
            key = (obs.station_id, obs.parameter_id)
            obs_count_by_station_param[key] = obs_count_by_station_param.get(key, 0) + 1

        stations: list[StationRecord] = []
        sensors: list[SensorRecord] = []
        for sid, raw in sorted(raw_stations.items()):
            supported_params = [
                normalize_parameter_id(p)
                for p in raw.get("parameters", [])
                if p in observed_params_native
            ]
            total_obs = obs_count_by_station.get(sid, 0)
            expected_for_station = self.expected_hours * len(supported_params)
            if total_obs == 0:
                gap_state = "no_sample"
            elif total_obs >= expected_for_station:
                gap_state = "complete"
            else:
                gap_state = "partial"

            stations.append(
                StationRecord(
                    station_id=sid,
                    city_id=self.city_id,
                    provider="CPCB CAAQM",
                    name=raw["station_name"],
                    latitude=float(raw["latitude"]),
                    longitude=float(raw["longitude"]),
                    station_type="regulatory_cpcb_caaqm",
                    coordinate_quality="range_verified_only",
                    parameters=sorted(supported_params),
                    source_id=SOURCE_ID,
                    active=True,
                    catalog_last_seen_ist=raw.get("last_seen"),
                    coord_source=raw.get("coord_source"),
                    has_sample_data=total_obs > 0,
                    sample_observation_count=total_obs,
                    gap_state=gap_state,
                )
            )
            for p_id in sorted(supported_params):
                sensors.append(
                    SensorRecord(
                        sensor_id=f"{SOURCE_ID}:{sid}:{p_id}",
                        station_id=sid,
                        source_id=SOURCE_ID,
                        parameter_id=p_id,
                        native_unit="µg/m³",
                        canonical_unit="µg/m³",
                        averaging_period_seconds=3600,
                        expected_cadence_seconds=3600,
                    )
                )

        # Sort observations deterministically by (period_start_utc, station_id, parameter_id)
        observations.sort(key=lambda o: (o.period_start_utc, o.station_id, o.parameter_id))

        states = {raw.get("state_name") for raw in raw_stations.values() if raw.get("state_name")}
        return AdapterResult(
            city_state=next(iter(states)) if len(states) == 1 else None,
            source=self.build_source_record(),
            stations=stations,
            sensors=sensors,
            parameters=parameters,
            observations=observations,
            quarantined=quarantined,
            duplicates_dropped=duplicates,
            window_start_utc=self.start_dt.astimezone(timezone.utc),
            window_end_utc=self.end_dt.astimezone(timezone.utc),
            window_start_ist=self.start_dt.isoformat(),
            window_end_exclusive_ist=self.end_dt.isoformat(),
            expected_hours=self.expected_hours,
        )

    def load_from_files(
        self,
        station_file: Path,
        measurement_files: list[Path],
    ) -> AdapterResult:
        station_payload = json.loads(station_file.read_text(encoding="utf-8"))
        raw_stations, station_quarantine = self.load_station_payload(station_payload)
        measurement_payloads = [
            (mf.name, json.loads(mf.read_text(encoding="utf-8"))) for mf in measurement_files
        ]
        result = self.parse_measurements(raw_stations, measurement_payloads)
        if station_quarantine:
            result.quarantined.extend(station_quarantine)
        return result
