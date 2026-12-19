"""Filesystem repository for historical replay data loaded from Phase 0 evidence."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib

from app.adapters.xkdr import AdapterResult, XkdrArchiveAdapter
from app.config import Settings
from app.models import (
    CityRecord,
    LatestObservationItem,
    ObservationRecord,
    ParameterRecord,
    SnapshotManifest,
    SourceRecord,
    StationQualitySummary,
    StationRecord,
)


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
