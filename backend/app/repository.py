"""Filesystem repository for historical replay data loaded from Phase 0 evidence."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import math

from app.adapters.xkdr import AdapterResult, XkdrArchiveAdapter
from app.config import Settings
from app.models import (
    CandidateStationEvidence,
    CityRecord,
    CompareCandidateInput,
    CompareCandidateResult,
    CompareResponse,
    CompareWindow,
    LatestObservationItem,
    ObservationRecord,
    ParameterRecord,
    SnapshotManifest,
    SourceRecord,
    StationQualitySummary,
    StationRecord,
)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class ReplayRepository:
    """In-memory index backed by immutable archived files configured via Settings."""

    def __init__(self, settings: Settings, result: AdapterResult) -> None:
        self.settings = settings
        self.result = result
        self.generated_at_utc = datetime.now(timezone.utc)

        self._stations_by_id: dict[str, StationRecord] = {s.station_id: s for s in result.stations}
        self._params_by_id: dict[str, ParameterRecord] = {p.parameter_id: p for p in result.parameters}

        self._obs_by_station_param: dict[tuple[str, str], list[ObservationRecord]] = defaultdict(list)
        for obs in result.observations:
            self._obs_by_station_param[(obs.station_id, obs.parameter_id)].append(obs)

        self.snapshot_id = self._compute_snapshot_id()
        self.city = self._build_city_record()

    @classmethod
    def from_settings(cls, settings: Settings) -> ReplayRepository:
        evidence_dir = settings.evidence_dir
        station_file = evidence_dir / settings.replay_station_file
        measurement_files = [evidence_dir / name for name in settings.measurement_file_list]
        adapter = XkdrArchiveAdapter(
            city=settings.replay_city,
            start_ist=settings.replay_start_ist,
            end_ist=settings.replay_end_ist,
            source_timezone=settings.source_timezone,
            adapter_version=settings.adapter_version,
            schema_version=settings.schema_version,
        )
        result = adapter.load_from_files(station_file, measurement_files)
        return cls(settings, result)

    def _compute_snapshot_id(self) -> str:
        digest = hashlib.sha256()
        for value in (self.settings.schema_version, self.settings.adapter_version, self.result.window_start_utc.isoformat(), self.result.window_end_utc.isoformat()):
            digest.update(value.encode("utf-8") + b"\n")
        for station in self.result.stations:
            digest.update(station.model_dump_json().encode("utf-8") + b"\n")
        for observation in self.result.observations:
            digest.update(observation.model_dump_json().encode("utf-8") + b"\n")
        return f"replay-{self.result.stations[0].city_id if self.result.stations else 'unknown'}-{digest.hexdigest()[:12]}"

    def _build_city_record(self) -> CityRecord:
        stations = self.result.stations
        bbox: list[float] | None = None
        if stations:
            lats = [s.latitude for s in stations]
            lons = [s.longitude for s in stations]
            bbox = [min(lons), min(lats), max(lons), max(lats)]
        stations_with_samples = sum(1 for s in stations if s.has_sample_data)
        return CityRecord(
            city_id=stations[0].city_id if stations else self.settings.replay_city.lower(),
            display_name=self.settings.replay_city,
            state=self.result.city_state,
            country="IN",
            bbox_wgs84=bbox,
            timezone=self.settings.source_timezone,
            enabled=True,
            window_start_utc=self.result.window_start_utc,
            window_end_utc=self.result.window_end_utc,
            window_start_ist=self.result.window_start_ist,
            window_end_exclusive_ist=self.result.window_end_exclusive_ist,
            station_count=len(stations),
            stations_with_samples=stations_with_samples,
            comparison_limits={"min_candidates": self.settings.compare_min_candidates, "max_candidates": self.settings.compare_max_candidates, "max_duration_minutes": self.settings.compare_max_duration_minutes},
        )

    def effective_as_of(self, as_of_utc: datetime | None) -> datetime:
        if as_of_utc is None:
            return self.result.window_end_utc
        return _ensure_utc(as_of_utc)

    def list_sources(self) -> list[SourceRecord]:
        return [self.result.source]

    def list_cities(self) -> list[CityRecord]:
        return [self.city]

    def get_city(self, city_id: str) -> CityRecord | None:
        return self.city if city_id == self.city.city_id else None

    def list_parameters(self, city_id: str | None = None) -> list[ParameterRecord]:
        if city_id is not None and city_id != self.city.city_id:
            return []
        return list(self.result.parameters)

    def list_stations(
        self,
        *,
        city_id: str,
        parameter_id: str | None = None,
        gap_state: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[StationRecord], int]:
        if city_id != self.city.city_id:
            return [], 0
        items = list(self.result.stations)
        if parameter_id is not None:
            items = [s for s in items if parameter_id in s.parameters]
        if gap_state is not None:
            items = [s for s in items if s.gap_state == gap_state]
        total = len(items)
        return items[offset : offset + limit], total

    def get_station(self, station_id: str) -> StationRecord | None:
        return self._stations_by_id.get(station_id)

    def get_latest_as_of(
        self,
        *,
        city_id: str,
        parameter_id: str | None = None,
        station_id: str | None = None,
        as_of_utc: datetime | None = None,
    ) -> list[LatestObservationItem]:
        if city_id != self.city.city_id:
            return []
        cutoff = self.effective_as_of(as_of_utc)
        target_params = [parameter_id] if parameter_id else list(self._params_by_id.keys())
        target_stations = (
            [self._stations_by_id[station_id]]
            if station_id and station_id in self._stations_by_id
            else list(self.result.stations)
        )
        items: list[LatestObservationItem] = []
        for st in target_stations:
            for p_id in target_params:
                if p_id not in st.parameters:
                    continue
                series = self._obs_by_station_param.get((st.station_id, p_id), [])
                # No future data: period_end_utc <= cutoff
                eligible = [o for o in series if o.period_end_utc <= cutoff]
                if not eligible:
                    items.append(
                        LatestObservationItem(
                            station_id=st.station_id,
                            station_name=st.name,
                            parameter_id=p_id,
                            status="no_sample",
                            age_seconds=None,
                            observation=None,
                            reason="NO_OBSERVATION_AS_OF",
                        )
                    )
                    continue
                latest = eligible[-1]
                age_s = max(0, int((cutoff - latest.period_end_utc).total_seconds()))
                status = (
                    "valid"
                    if age_s <= self.settings.freshness_tolerance_seconds
                    else "stale"
                )
                reason = None if status == "valid" else "STALE_RELATIVE_TO_AS_OF"
                items.append(
                    LatestObservationItem(
                        station_id=st.station_id,
                        station_name=st.name,
                        parameter_id=p_id,
                        status=status,
                        age_seconds=age_s,
                        observation=latest,
                        reason=reason,
                    )
                )
        return items

    def get_history(
        self,
        *,
        station_id: str,
        parameter_id: str,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
        as_of_utc: datetime | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> tuple[list[ObservationRecord], int, datetime, datetime, int, str]:
        start = _ensure_utc(from_utc) if from_utc else self.result.window_start_utc
        end = _ensure_utc(to_utc) if to_utc else self.result.window_end_utc
        cutoff = self.effective_as_of(as_of_utc)
        # Never return observations after as_of_utc
        effective_end = min(end, cutoff)

        series = self._obs_by_station_param.get((station_id, parameter_id), [])
        filtered = [
            o
            for o in series
            if o.period_start_utc >= start and o.period_end_utc <= effective_end
        ]
        total = len(filtered)
        expected_hours = max(0, int((effective_end - start).total_seconds() // 3600))
        if total == 0:
            gap_state = "no_sample"
        elif expected_hours > 0 and total >= expected_hours:
            gap_state = "complete"
        else:
            gap_state = "partial"
        return (
            filtered[offset : offset + limit],
            total,
            start,
            effective_end,
            expected_hours,
            gap_state,
        )

    def build_snapshot(self, city_id: str, as_of_utc: datetime | None = None) -> SnapshotManifest | None:
        if city_id != self.city.city_id:
            return None
        cutoff = self.effective_as_of(as_of_utc)
        counts_by_param: Counter[str] = Counter()
        observed_stations: set[str] = set()
        station_quality: list[StationQualitySummary] = []

        valid_as_of = 0
        total_expected = 0
        sampled_expected = 0

        for st in self.result.stations:
            for p_id in sorted(self._params_by_id.keys()):
                if p_id not in st.parameters:
                    continue
                series = [
                    o
                    for o in self._obs_by_station_param.get((st.station_id, p_id), [])
                    if o.period_end_utc <= cutoff
                ]
                n = len(series)
                valid_as_of += n
                counts_by_param[p_id] += n
                if n > 0:
                    observed_stations.add(st.station_id)
                expected = self.result.expected_hours
                total_expected += expected
                pct = round(100.0 * n / expected, 2) if expected else 0.0
                if n == 0:
                    gap = "no_sample"
                elif n >= expected:
                    gap = "complete"
                else:
                    gap = "partial"
                station_quality.append(
                    StationQualitySummary(
                        station_id=st.station_id,
                        station_name=st.name,
                        parameter_id=p_id,
                        eligible_hours=n,
                        expected_hours=expected,
                        missing_hours=max(0, expected - n),
                        completeness_pct=pct,
                        first_in_sample_utc=series[0].period_start_utc if series else None,
                        last_in_sample_utc=series[-1].period_start_utc if series else None,
                        catalog_last_seen_ist=st.catalog_last_seen_ist,
                        gap_state=gap,
                    )
                )

        for sq in station_quality:
            if sq.station_id in observed_stations:
                sampled_expected += sq.expected_hours

        return SnapshotManifest(
            snapshot_id=self.snapshot_id,
            city_id=self.city.city_id,
            as_of_utc=cutoff,
            window_start_utc=self.result.window_start_utc,
            window_end_utc=self.result.window_end_utc,
            window_start_ist=self.result.window_start_ist,
            window_end_exclusive_ist=self.result.window_end_exclusive_ist,
            expected_hours_per_station_parameter=self.result.expected_hours,
            catalog_station_count=len(self.result.stations),
            stations_with_samples=len(observed_stations),
            valid_observations_total=len(self.result.observations),
            valid_observations_as_of=valid_as_of,
            records_by_parameter_as_of=dict(counts_by_param),
            duplicates_dropped=self.result.duplicates_dropped,
            quarantined_count=len(self.result.quarantined),
            completeness_all_catalog_pct=(
                round(100.0 * valid_as_of / total_expected, 2) if total_expected else 0.0
            ),
            completeness_sampled_stations_pct=(
                round(100.0 * valid_as_of / sampled_expected, 2) if sampled_expected else None
            ),
            source_attribution=self.result.source.attribution,
            schema_version=self.settings.schema_version,
            station_quality=station_quality,
        )

    def compare_candidates(
        self,
        *,
        city_id: str,
        parameter_id: str,
        as_of_utc: datetime,
        window: CompareWindow,
        activity: str,
        candidates: list[CompareCandidateInput],
    ) -> CompareResponse:
        cutoff = _ensure_utc(as_of_utc)
        win_start = _ensure_utc(window.start)
        win_end = _ensure_utc(window.end)
        normalized_window = CompareWindow(
            start=win_start,
            end=win_end,
            duration_minutes=window.duration_minutes,
        )

        reasons: list[str] = []
        if self.settings.compare_max_station_distance_km is None:
            reasons.append("UNSET_DISTANCE_POLICY")
        reasons.append("NO_GROUND_ESTIMATE_MODEL")

        disclaimer = (
            "Observation-only historical comparison. No ground-level concentration model, "
            "calibrated distance policy, ranking, recommendation, or health/safety claim is applied."
        )

        window_unsupported = (
            win_end > cutoff
            or win_end > self.result.window_end_utc
            or cutoff > self.result.window_end_utc
            or win_start < self.result.window_start_utc
        )
        if window_unsupported:
            unsupported_reason = (
                "FUTURE_WINDOW_UNSUPPORTED"
                if (win_end > cutoff or win_end > self.result.window_end_utc or cutoff > self.result.window_end_utc)
                else "WINDOW_BEFORE_REPLAY_ARCHIVE"
            )
            reasons.insert(0, unsupported_reason)
            return CompareResponse(
                generated_at_utc=datetime.now(timezone.utc),
                as_of_utc=cutoff,
                snapshot_id=self.snapshot_id,
                mode="historical_replay_only",
                schema_version=self.settings.schema_version,
                provenance=self.result.source.attribution,
                status="unsupported_time_window",
                recommendation=None,
                model_version=None,
                policy_version=self.settings.compare_policy_version,
                algorithm_version=self.settings.compare_algorithm_version,
                distance_policy_km=self.settings.compare_max_station_distance_km,
                city_id=city_id,
                parameter_id=parameter_id,
                activity=activity,
                window=normalized_window,
                candidates=[
                    CompareCandidateResult(
                        id=c.id,
                        label=c.label,
                        lat=c.lat,
                        lon=c.lon,
                        evidence_status="insufficient_evidence",
                        nearest_station=None,
                        excluded_reasons=[unsupported_reason],
                        ground_estimate=None,
                    )
                    for c in candidates
                ],
                reasons=reasons,
                disclaimer=disclaimer,
            )

        param_stations = [s for s in self.result.stations if parameter_id in s.parameters]
        latest_by_station: dict[str, LatestObservationItem] = {
            item.station_id: item
            for item in self.get_latest_as_of(
                city_id=city_id,
                parameter_id=parameter_id,
                as_of_utc=win_end,
            )
        }

        candidate_results: list[CompareCandidateResult] = []
        comparable_count = 0
        dist_limit = self.settings.compare_max_station_distance_km

        for cand in candidates:
            ranked = sorted(
                (
                    (_haversine_km(cand.lat, cand.lon, st.latitude, st.longitude), st)
                    for st in param_stations
                ),
                key=lambda pair: (pair[0], pair[1].station_id),
            )

            excluded_reasons: list[str] = []
            chosen_evidence: CandidateStationEvidence | None = None

            for dist_km, st in ranked:
                item = latest_by_station.get(st.station_id)
                obs = item.observation if item else None
                item_reasons: list[str] = []
                if dist_limit is not None and dist_km > dist_limit:
                    item_reasons.append("EXCEEDS_DISTANCE_POLICY")
                if item is None or obs is None:
                    item_reasons.append("NO_OBSERVATION_AS_OF")
                else:
                    age_seconds = max(0, int((cutoff - obs.period_end_utc).total_seconds()))
                    if age_seconds > self.settings.freshness_tolerance_seconds:
                        item_reasons.append("STALE_RELATIVE_TO_AS_OF")
                    elif item.status == "flagged" or obs.quality_flags or obs.value is None:
                        item_reasons.append("FLAGGED_OBSERVATION")
                    # A single archived hourly interval is not a complete arbitrary-duration window.
                    if obs.period_start_utc != win_start or obs.period_end_utc != win_end:
                        item_reasons.append("TIME_MISMATCH_WITH_WINDOW")

                if item_reasons:
                    for code in item_reasons:
                        tagged = f"{st.station_id}:{code}"
                        if tagged not in excluded_reasons:
                            excluded_reasons.append(tagged)
                    if chosen_evidence is None and obs is not None:
                        chosen_evidence = CandidateStationEvidence(
                            station_id=st.station_id,
                            station_name=st.name,
                            distance_km=round(dist_km, 3),
                            status="stale" if "STALE_RELATIVE_TO_AS_OF" in item_reasons else "flagged" if "FLAGGED_OBSERVATION" in item_reasons else item.status,
                            value=obs.value,
                            unit=obs.unit,
                            period_start_utc=obs.period_start_utc,
                            period_end_utc=obs.period_end_utc,
                            age_seconds=age_seconds,
                            source_id=obs.source_id,
                            source_ref=obs.source_ref,
                            attribution=obs.attribution,
                            quality_flags=list(obs.quality_flags),
                            reasons=item_reasons,
                        )
                    continue

                # Found nearest qualifying measured station
                chosen_evidence = CandidateStationEvidence(
                    station_id=st.station_id,
                    station_name=st.name,
                    distance_km=round(dist_km, 3),
                    status=item.status,
                    value=obs.value,
                    unit=obs.unit,
                    period_start_utc=obs.period_start_utc,
                    period_end_utc=obs.period_end_utc,
                    age_seconds=age_seconds,
                    source_id=obs.source_id,
                    source_ref=obs.source_ref,
                    attribution=obs.attribution,
                    quality_flags=list(obs.quality_flags),
                    reasons=[],
                )
                break

            is_comparable = (
                chosen_evidence is not None
                and len(chosen_evidence.reasons) == 0
                and chosen_evidence.status == "valid"
            )
            if is_comparable:
                comparable_count += 1
            elif not param_stations:
                excluded_reasons.append("NO_STATIONS_FOR_PARAMETER")
            elif chosen_evidence is None:
                excluded_reasons.append("NO_OBSERVATION_AS_OF")

            candidate_results.append(
                CompareCandidateResult(
                    id=cand.id,
                    label=cand.label,
                    lat=cand.lat,
                    lon=cand.lon,
                    evidence_status="comparable_observation" if is_comparable else "insufficient_evidence",
                    nearest_station=chosen_evidence,
                    excluded_reasons=excluded_reasons,
                    ground_estimate=None,
                )
            )

        status = (
            "observation_comparison_only"
            if comparable_count == len(candidates) and len({c.nearest_station.station_id for c in candidate_results if c.nearest_station is not None}) == len(candidates) and len({c.nearest_station.unit for c in candidate_results if c.nearest_station is not None}) == 1
            else "insufficient_evidence"
        )
        if comparable_count == len(candidates) and len({c.nearest_station.station_id for c in candidate_results if c.nearest_station is not None}) < len(candidates):
            reasons.append("SAME_STATION_REUSED")
        if status == "insufficient_evidence" and "INSUFFICIENT_QUALIFYING_CANDIDATES" not in reasons:
            reasons.append("INSUFFICIENT_QUALIFYING_CANDIDATES")

        return CompareResponse(
            generated_at_utc=datetime.now(timezone.utc),
            as_of_utc=cutoff,
            snapshot_id=self.snapshot_id,
            mode="historical_replay_only",
            schema_version=self.settings.schema_version,
            provenance=self.result.source.attribution,
            status=status,
            recommendation=None,
            model_version=None,
            policy_version=self.settings.compare_policy_version,
            algorithm_version=self.settings.compare_algorithm_version,
            distance_policy_km=self.settings.compare_max_station_distance_km,
            city_id=city_id,
            parameter_id=parameter_id,
            activity=activity,
            window=normalized_window,
            candidates=candidate_results,
            reasons=reasons,
            disclaimer=disclaimer,
        )
