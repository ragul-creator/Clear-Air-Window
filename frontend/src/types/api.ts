export type DataKind = 'historical_observation';
export type DataMode = 'historical_replay_only';
export type QualityStatus = 'valid' | 'stale' | 'no_sample' | 'flagged';
export type GapState = 'complete' | 'partial' | 'no_sample';

export interface SourceRecord {
  source_id: string;
  display_name: string;
  docs_url: string;
  license_id: string;
  attribution: string;
  allowed_operations: string[];
  adapter_version: string;
  enabled: boolean;
  last_health: string;
  notes?: string | null;
}

export interface CityRecord {
  city_id: string;
  display_name: string;
  state?: string | null;
  country: string;
  bbox_wgs84?: number[] | null;
  timezone: string;
  enabled: boolean;
  capabilities: Record<string, boolean>;
  data_audit_version: string;
  window_start_utc?: string | null;
  window_end_utc?: string | null;
  window_start_ist?: string | null;
  window_end_exclusive_ist?: string | null;
  station_count: number;
  stations_with_samples: number;
  comparison_limits?: { min_candidates: number; max_candidates: number; max_duration_minutes: number };
  analytics_limits?: { max_stations: number; max_hours: number };
}

export interface ParameterRecord {
  parameter_id: string;
  name: string;
  canonical_unit: string;
  averaging_interval_seconds: number;
  display_precision: number;
  aqi_standard_support: boolean;
}

export interface StationRecord {
  station_id: string;
  city_id: string;
  provider: string;
  name: string;
  latitude: number;
  longitude: number;
  station_type: string;
  coordinate_quality: string;
  parameters: string[];
  source_id: string;
  active: boolean;
  catalog_last_seen_ist?: string | null;
  coord_source?: string | null;
  has_sample_data: boolean;
  sample_observation_count: number;
  gap_state: GapState;
}

export interface ObservationRecord {
  observation_id: string;
  source_id: string;
  sensor_id: string;
  station_id: string;
  city_id: string;
  parameter_id: string;
  value: number | null;
  unit: string;
  period_start_utc: string;
  period_end_utc: string;
  observed_at_utc: string;
  native_timestamp: string;
  native_timezone: string;
  native_unit: string;
  native_value: number | null;
  quality_flags: string[];
  source_ref: string;
  attribution: string;
  revision: number;
  kind: DataKind;
  schema_version: string;
}

export interface LatestObservationItem {
  station_id: string;
  station_name: string;
  parameter_id: string;
  status: QualityStatus;
  age_seconds?: number | null;
  observation?: ObservationRecord | null;
  reason?: string | null;
}

export interface ResponseEnvelope {
  generated_at_utc: string;
  as_of_utc?: string | null;
  snapshot_id?: string | null;
  mode: DataMode;
  schema_version: string;
  provenance: string;
}

export interface SourcesResponse extends ResponseEnvelope {
  items: SourceRecord[];
}

export interface CitiesResponse extends ResponseEnvelope {
  items: CityRecord[];
  total: number;
}

export interface ParametersResponse extends ResponseEnvelope {
  items: ParameterRecord[];
  total: number;
}

export interface StationsResponse extends ResponseEnvelope {
  items: StationRecord[];
  total: number;
  limit: number;
  offset: number;
  next_offset?: number | null;
}

export interface LatestObservationsResponse extends ResponseEnvelope {
  city_id: string;
  parameter_id?: string | null;
  items: LatestObservationItem[];
  total: number;
}

export interface HistoryResponse extends ResponseEnvelope {
  station_id: string;
  parameter_id: string;
  unit?: string | null;
  from_utc: string;
  to_utc: string;
  expected_hours: number;
  valid_count: number;
  missing_hours: number;
  gap_state: GapState;
  items: ObservationRecord[];
  total: number;
  limit: number;
  offset: number;
  next_offset?: number | null;
}

export type CompareStatus = 'observation_comparison_only' | 'insufficient_evidence' | 'unsupported_time_window';
export type CandidateEvidenceStatus = 'comparable_observation' | 'insufficient_evidence';

export interface CompareWindow {
  start: string;
  end: string;
  duration_minutes: number;
}

export interface CompareCandidateInput {
  id: string;
  label: string;
  lat: number;
  lon: number;
}

export interface CompareRequest {
  city_id: string;
  parameter_id: string;
  mode: 'historical';
  as_of: string;
  window: CompareWindow;
  activity: string;
  candidates: CompareCandidateInput[];
}

export interface CandidateStationEvidence {
  station_id: string;
  station_name: string;
  distance_km: number;
  status: QualityStatus;
  value?: number | null;
  unit?: string | null;
  period_start_utc?: string | null;
  period_end_utc?: string | null;
  age_seconds?: number | null;
  source_id: string;
  source_ref?: string | null;
  attribution?: string | null;
  quality_flags: string[];
  reasons: string[];
}

export interface CompareCandidateResult {
  id: string;
  label: string;
  lat: number;
  lon: number;
  evidence_status: CandidateEvidenceStatus;
  nearest_station?: CandidateStationEvidence | null;
  excluded_reasons: string[];
  ground_estimate: null;
}

export interface CompareResponse extends ResponseEnvelope {
  status: CompareStatus;
  recommendation: null;
  model_version: null;
  policy_version: string;
  algorithm_version: string;
  distance_policy_km?: number | null;
  city_id: string;
  parameter_id: string;
  activity: string;
  window: CompareWindow;
  candidates: CompareCandidateResult[];
  reasons: string[];
  disclaimer: string;
}

export type BinStatus = 'available' | 'missing' | 'flagged';

export interface AnalyticsBin {
  period_start_utc: string;
  period_end_utc: string;
  value: number | null;
  status: BinStatus;
  quality_flags: string[];
  source_ref?: string | null;
}

export interface HourOfDayStat {
  hour: number;
  count: number;
  mean: number | null;
  median: number | null;
  min: number | null;
  max: number | null;
}

export interface AnalyticsStationSeries {
  station_id: string;
  station_name: string;
  latitude: number;
  longitude: number;
  source_id: string;
  coord_source?: string | null;
  coordinate_quality: string;
  parameter_id: string;
  unit?: string | null;
  count: number;
  flagged_count: number;
  missing_count: number;
  expected_hours: number;
  completeness_denominator: number;
  completeness_pct: number | null;
  min_value: number | null;
  max_value: number | null;
  median_value: number | null;
  latest_observed_at_utc?: string | null;
  latest_status: QualityStatus;
  latest_age_seconds?: number | null;
  provenance: string;
  bins: AnalyticsBin[];
  hour_of_day: HourOfDayStat[];
}

export interface AnalyticsResponse extends ResponseEnvelope {
  city_id: string;
  city_timezone: string;
  parameter_id: string;
  unit?: string | null;
  from_utc: string;
  to_utc: string;
  expected_hours: number;
  max_stations: number;
  max_hours: number;
  station_ids: string[];
  stations: AnalyticsStationSeries[];
  unavailable_capabilities: Record<string, string>;
}

export interface QualityGapRange {
  start_utc: string;
  end_utc: string;
  hours: number;
  status: 'missing' | 'flagged';
}

export interface QualityStationRow {
  station_id: string;
  station_name: string;
  latitude: number;
  longitude: number;
  source_id: string;
  coord_source?: string | null;
  coordinate_quality: string;
  parameter_id: string;
  unit?: string | null;
  parameter_catalogued: boolean;
  status: QualityStatus;
  expected_hours: number;
  valid_count: number;
  flagged_count: number;
  missing_count: number;
  completeness_denominator: number;
  completeness_pct: number | null;
  latest_observed_at_utc?: string | null;
  latest_age_seconds?: number | null;
  gap_state: GapState;
  gaps: QualityGapRange[];
  provenance: string;
  reason?: string | null;
}

export interface QualityNetworkTotals {
  catalog_station_count: number;
  stations_reporting_parameter: number;
  stations_with_samples_in_window: number;
  valid_stations_as_of: number;
  stale_stations_as_of: number;
  flagged_stations_as_of: number;
  no_sample_stations_as_of: number;
  expected_bins_total: number;
  valid_bins_total: number;
  flagged_bins_total: number;
  missing_bins_total: number;
  completeness_denominator: number;
  completeness_pct: number | null;
  as_of_coverage_pct: number;
}

export interface QualityResponse extends ResponseEnvelope {
  city_id: string;
  city_timezone: string;
  parameter_id: string;
  unit?: string | null;
  from_utc: string;
  to_utc: string;
  expected_hours: number;
  freshness_tolerance_seconds: number;
  network: QualityNetworkTotals;
  stations: QualityStationRow[];
  unavailable_capabilities: Record<string, string>;
}

export interface CurrentMeasuredStation {
  location_id: number;
  name: string;
  provider?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  sensor_id?: number | null;
  parameter_id: string;
  value?: number | null;
  unit?: string | null;
  observed_at_utc?: string | null;
  age_seconds?: number | null;
  status: string;
  license?: string | null;
  attribution?: string | null;
  reason?: string | null;
}

export interface CurrentMeasuredResponse {
  kind: string;
  status: string;
  city_id: string;
  parameter_id: string;
  fetched_at_utc: string;
  freshness_seconds: number;
  cached: boolean;
  items: CurrentMeasuredStation[];
  total: number;
  message?: string | null;
  source: string;
  attribution: string;
}

export interface ModelForecastPoint {
  time_utc: string;
  value: number | null;
  unit?: string | null;
}

export interface CurrentModelResponse {
  kind: string;
  status: string;
  city_id: string;
  parameter_id: string;
  fetched_at_utc: string;
  cached: boolean;
  model_domain: string;
  resolution_note: string;
  requested_lat: number;
  requested_lon: number;
  grid_lat?: number | null;
  grid_lon?: number | null;
  unit?: string | null;
  current_value?: number | null;
  current_time_utc?: string | null;
  hourly: ModelForecastPoint[];
  message?: string | null;
  source: string;
  attribution: string;
}

export interface HorizonForecast {
  horizon_hours: number;
  status: string;
  issue_time_utc?: string | null;
  target_time_utc?: string | null;
  predicted_value?: number | null;
  persistence_value?: number | null;
  empirical_band_low?: number | null;
  empirical_band_high?: number | null;
  empirical_band_half_width?: number | null;
  empirical_band_note: string;
  train_samples: number;
  holdout_samples: number;
  train_start_utc?: string | null;
  train_end_utc?: string | null;
  holdout_start_utc?: string | null;
  holdout_end_utc?: string | null;
  mae?: number | null;
  rmse?: number | null;
  persistence_mae?: number | null;
  beats_persistence?: boolean | null;
  benchmark_label: string;
  unit?: string | null;
  reason?: string | null;
}

export interface ExperimentalForecastResponse {
  kind: string;
  status: string;
  experimental: boolean;
  model_version: string;
  city_id: string;
  station_id: string;
  parameter_id: string;
  unit?: string | null;
  as_of_utc: string;
  available_hourly_points: number;
  horizons: HorizonForecast[];
  disclaimer: string;
  provenance: string;
}
