"""Canonical Pydantic models for Clear Air Window M1 historical replay."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


DataKind = Literal["historical_observation"]
DataMode = Literal["historical_replay_only"]
QualityStatus = Literal["valid", "stale", "no_sample", "flagged"]


class SourceRecord(BaseModel):
    source_id: str
    display_name: str
    docs_url: str
    license_id: str
    attribution: str
    allowed_operations: list[str]
    adapter_version: str
    enabled: bool = True
    last_health: str = "archived_offline"
    notes: str | None = None


class CityRecord(BaseModel):
    city_id: str
    display_name: str
    state: str | None = None
    country: str = "IN"
    bbox_wgs84: list[float] | None = None
    timezone: str = "Asia/Kolkata"
    enabled: bool = True
    capabilities: dict[str, bool] = Field(
        default_factory=lambda: {
            "historical_replay": True,
            "live_mode": False,
            "spatial_estimates": False,
            "forecast": False,
        }
    )
    data_audit_version: str = "phase0-2026-12-19"
    window_start_utc: datetime | None = None
    window_end_utc: datetime | None = None
    window_start_ist: str | None = None
    window_end_exclusive_ist: str | None = None
    station_count: int = 0
    stations_with_samples: int = 0
    comparison_limits: dict[str, int] = Field(default_factory=dict)
    analytics_limits: dict[str, int] = Field(default_factory=dict)


class ParameterRecord(BaseModel):
    parameter_id: str
    name: str
    canonical_unit: str
    averaging_interval_seconds: int = 3600
    display_precision: int = 2
    aqi_standard_support: bool = False


class StationRecord(BaseModel):
    station_id: str
    city_id: str
    provider: str
    name: str
    latitude: float
    longitude: float
    station_type: str = "regulatory_cpcb_caaqm"
    coordinate_quality: str = "range_verified_only"
    parameters: list[str]
    source_id: str
    active: bool = True
    catalog_last_seen_ist: str | None = None
    coord_source: str | None = None
    has_sample_data: bool = False
    sample_observation_count: int = 0
    gap_state: Literal["complete", "partial", "no_sample"] = "no_sample"


class SensorRecord(BaseModel):
    sensor_id: str
    station_id: str
    source_id: str
    parameter_id: str
    native_unit: str
    canonical_unit: str
    averaging_period_seconds: int = 3600
    expected_cadence_seconds: int = 3600


class ObservationRecord(BaseModel):
    observation_id: str
    source_id: str
    sensor_id: str
    station_id: str
    city_id: str
    parameter_id: str
    value: float | None
    unit: str
    period_start_utc: datetime
    period_end_utc: datetime
    observed_at_utc: datetime
    native_timestamp: str
    native_timezone: str
    native_unit: str
    native_value: float | None
    quality_flags: list[str] = Field(default_factory=list)
    source_ref: str
    attribution: str
    revision: int = 1
    kind: DataKind = "historical_observation"
    schema_version: str = "1.0.0"


class QuarantineRecord(BaseModel):
    raw_file: str
    reason: str
    station_id: str | None = None
    parameter_name: str | None = None
    collected_at: str | None = None
    unit: str | None = None
    value: object | None = None


class StationQualitySummary(BaseModel):
    station_id: str
    station_name: str
    parameter_id: str
    eligible_hours: int
    expected_hours: int
    missing_hours: int
    completeness_pct: float
    first_in_sample_utc: datetime | None = None
    last_in_sample_utc: datetime | None = None
    catalog_last_seen_ist: str | None = None
    gap_state: Literal["complete", "partial", "no_sample"]


class SnapshotManifest(BaseModel):
    snapshot_id: str
    city_id: str
    mode: DataMode = "historical_replay_only"
    as_of_utc: datetime
    window_start_utc: datetime
    window_end_utc: datetime
    window_start_ist: str
    window_end_exclusive_ist: str
    expected_hours_per_station_parameter: int
    catalog_station_count: int
    stations_with_samples: int
    valid_observations_total: int
    valid_observations_as_of: int
    records_by_parameter_as_of: dict[str, int]
    duplicates_dropped: int
    quarantined_count: int
    completeness_all_catalog_pct: float
    completeness_sampled_stations_pct: float | None = None
    source_attribution: str
    live_mode_enabled: bool = False
    spatial_estimates_enabled: bool = False
    forecast_enabled: bool = False
    schema_version: str = "1.0.0"
    station_quality: list[StationQualitySummary] = Field(default_factory=list)


class ResponseEnvelope(BaseModel):
    generated_at_utc: datetime
    as_of_utc: datetime | None = None
    snapshot_id: str | None = None
    mode: DataMode = "historical_replay_only"
    schema_version: str = "1.0.0"
    provenance: str = "XKDR / CPCB CAAQM (historical archive; preliminary measurements)"


class HealthResponse(ResponseEnvelope):
    status: Literal["ok"] = "ok"
    replay_city: str
    catalog_stations: int
    valid_observations: int
    quarantined_records: int
    live_mode_enabled: bool = False


class SourcesResponse(ResponseEnvelope):
    items: list[SourceRecord]


class CitiesResponse(ResponseEnvelope):
    items: list[CityRecord]
    total: int


class ParametersResponse(ResponseEnvelope):
    items: list[ParameterRecord]
    total: int


class StationsResponse(ResponseEnvelope):
    items: list[StationRecord]
    total: int
    limit: int
    offset: int
    next_offset: int | None = None


class LatestObservationItem(BaseModel):
    station_id: str
    station_name: str
    parameter_id: str
    status: QualityStatus
    age_seconds: int | None = None
    observation: ObservationRecord | None = None
    reason: str | None = None


class LatestObservationsResponse(ResponseEnvelope):
    city_id: str
    parameter_id: str | None = None
    items: list[LatestObservationItem]
    total: int


class HistoryResponse(ResponseEnvelope):
    station_id: str
    parameter_id: str
    unit: str | None = None
    from_utc: datetime
    to_utc: datetime
    expected_hours: int
    valid_count: int
    missing_hours: int
    gap_state: Literal["complete", "partial", "no_sample"]
    items: list[ObservationRecord]
    total: int
    limit: int
    offset: int
    next_offset: int | None = None


class ErrorResponse(BaseModel):
    error_code: str
    message: str
    retryable: bool = False


CompareStatus = Literal["observation_comparison_only", "insufficient_evidence", "unsupported_time_window"]
CandidateEvidenceStatus = Literal["comparable_observation", "insufficient_evidence"]


class CompareWindow(BaseModel):
    start: datetime
    end: datetime
    duration_minutes: int = Field(gt=0)


class CompareCandidateInput(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=120)
    lat: float
    lon: float


class CompareRequest(BaseModel):
    city_id: str = Field(min_length=1, max_length=64)
    parameter_id: str = Field(min_length=1, max_length=64)
    mode: Literal["historical"] = "historical"
    as_of: datetime
    window: CompareWindow
    activity: str = Field(min_length=1, max_length=120)
    candidates: list[CompareCandidateInput]


class CandidateStationEvidence(BaseModel):
    station_id: str
    station_name: str
    distance_km: float
    status: QualityStatus
    value: float | None = None
    unit: str | None = None
    period_start_utc: datetime | None = None
    period_end_utc: datetime | None = None
    age_seconds: int | None = None
    source_id: str
    source_ref: str | None = None
    attribution: str | None = None
    quality_flags: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


class CompareCandidateResult(BaseModel):
    id: str
    label: str
    lat: float
    lon: float
    evidence_status: CandidateEvidenceStatus
    nearest_station: CandidateStationEvidence | None = None
    excluded_reasons: list[str] = Field(default_factory=list)
    ground_estimate: None = None


class CompareResponse(ResponseEnvelope):
    status: CompareStatus
    recommendation: None = None
    model_version: None = None
    policy_version: str
    algorithm_version: str
    distance_policy_km: float | None = None
    city_id: str
    parameter_id: str
    activity: str
    window: CompareWindow
    candidates: list[CompareCandidateResult]
    reasons: list[str] = Field(default_factory=list)
    disclaimer: str


BinStatus = Literal["available", "missing", "flagged"]


class AnalyticsBin(BaseModel):
    period_start_utc: datetime
    period_end_utc: datetime
    value: float | None = None
    status: BinStatus
    quality_flags: list[str] = Field(default_factory=list)
    source_ref: str | None = None


class HourOfDayStat(BaseModel):
    hour: int = Field(ge=0, le=23)
    count: int
    mean: float | None = None
    median: float | None = None
    min: float | None = None
    max: float | None = None


class AnalyticsStationSeries(BaseModel):
    station_id: str
    station_name: str
    latitude: float
    longitude: float
    source_id: str
    coord_source: str | None = None
    coordinate_quality: str
    parameter_id: str
    unit: str | None = None
    count: int
    flagged_count: int
    missing_count: int
    expected_hours: int
    completeness_denominator: int
    completeness_pct: float | None
    min_value: float | None = None
    max_value: float | None = None
    median_value: float | None = None
    latest_observed_at_utc: datetime | None = None
    latest_status: QualityStatus
    latest_age_seconds: int | None = None
    provenance: str
    bins: list[AnalyticsBin]
    hour_of_day: list[HourOfDayStat]


class AnalyticsResponse(ResponseEnvelope):
    city_id: str
    city_timezone: str
    parameter_id: str
    unit: str | None = None
    from_utc: datetime
    to_utc: datetime
    expected_hours: int
    max_stations: int
    max_hours: int
    station_ids: list[str]
    stations: list[AnalyticsStationSeries]
    unavailable_capabilities: dict[str, str] = Field(default_factory=dict)


class QualityGapRange(BaseModel):
    start_utc: datetime
    end_utc: datetime
    hours: int
    status: Literal["missing", "flagged"]


class QualityStationRow(BaseModel):
    station_id: str
    station_name: str
    latitude: float
    longitude: float
    source_id: str
    coord_source: str | None = None
    coordinate_quality: str
    parameter_id: str
    unit: str | None = None
    parameter_catalogued: bool
    status: QualityStatus
    expected_hours: int
    valid_count: int
    flagged_count: int
    missing_count: int
    completeness_denominator: int
    completeness_pct: float | None
    latest_observed_at_utc: datetime | None = None
    latest_age_seconds: int | None = None
    gap_state: Literal["complete", "partial", "no_sample"]
    gaps: list[QualityGapRange] = Field(default_factory=list)
    provenance: str
    reason: str | None = None


class QualityNetworkTotals(BaseModel):
    catalog_station_count: int
    stations_reporting_parameter: int
    stations_with_samples_in_window: int
    valid_stations_as_of: int
    stale_stations_as_of: int
    flagged_stations_as_of: int
    no_sample_stations_as_of: int
    expected_bins_total: int
    valid_bins_total: int
    flagged_bins_total: int
    missing_bins_total: int
    completeness_denominator: int
    completeness_pct: float | None
    as_of_coverage_pct: float


class QualityResponse(ResponseEnvelope):
    city_id: str
    city_timezone: str
    parameter_id: str
    unit: str | None = None
    from_utc: datetime
    to_utc: datetime
    expected_hours: int
    freshness_tolerance_seconds: int
    network: QualityNetworkTotals
    stations: list[QualityStationRow]
    unavailable_capabilities: dict[str, str] = Field(default_factory=dict)
