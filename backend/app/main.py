"""FastAPI application for Clear Air Window M1 historical replay API."""
from __future__ import annotations

from datetime import datetime, timezone
import math
import json
from zoneinfo import ZoneInfo

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from app.adapters.current import (
    CurrentMeasuredResponse,
    CurrentModelResponse,
    fetch_openaq_current,
    fetch_openmeteo_cams,
)
from app.config import Settings, get_settings
from app.forecast_windows import evaluate_windows, attach_calibrated_windows
from app.forecast import ExperimentalForecastResponse, run_experimental_forecast
from app.models import (
    AnalyticsResponse,
    CitiesResponse,
    CityRecord,
    CompareRequest,
    CompareResponse,
    ErrorResponse,
    HealthResponse,
    HistoryResponse,
    LatestObservationsResponse,
    ParametersResponse,
    QualityResponse,
    SnapshotManifest,
    SourcesResponse,
    StationRecord,
    StationsResponse,
)
from app.repository import ReplayRepository


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    repo = ReplayRepository.from_settings(cfg)

    app = FastAPI(
        title="Clear Air Window — Historical Replay API (M1)",
        version=cfg.schema_version,
        description=(
            "Historical-replay-only API backed by audited Phase 0 XKDR/CPCB archive files. "
            "No live data, forecasts, spatial estimates, or health/safety recommendations."
        ),
    )
    app.state.settings = cfg
    app.state.repo = repo

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        code = "NOT_FOUND" if exc.status_code == 404 else "BAD_REQUEST"
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error_code=code,
                message=str(exc.detail),
                retryable=False,
            ).model_dump(),
        )

    router = APIRouter(prefix="/api/v1")

    def _envelope_kwargs(as_of_utc: datetime | None = None) -> dict:
        return {
            "generated_at_utc": datetime.now(timezone.utc),
            "as_of_utc": repo.effective_as_of(as_of_utc),
            "snapshot_id": repo.snapshot_id,
            "mode": "historical_replay_only",
            "schema_version": cfg.schema_version,
            "provenance": repo.result.source.attribution,
        }

    @router.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            **_envelope_kwargs(),
            status="ok",
            replay_city=repo.city.display_name,
            catalog_stations=len(repo.result.stations),
            valid_observations=len(repo.result.observations),
            quarantined_records=len(repo.result.quarantined),
            live_mode_enabled=False,
        )

    @router.get("/sources", response_model=SourcesResponse)
    def list_sources() -> SourcesResponse:
        return SourcesResponse(
            **_envelope_kwargs(),
            items=repo.list_sources(),
        )

    @router.get("/cities", response_model=CitiesResponse)
    def list_cities() -> CitiesResponse:
        items = repo.list_cities()
        return CitiesResponse(
            **_envelope_kwargs(),
            items=items,
            total=len(items),
        )

    @router.get("/cities/{city_id}", response_model=CityRecord)
    def get_city(city_id: str) -> CityRecord:
        city = repo.get_city(city_id)
        if city is None:
            raise HTTPException(status_code=404, detail=f"City '{city_id}' is not enabled for replay")
        return city

    @router.get("/parameters", response_model=ParametersResponse)
    def list_parameters(
        city_id: str | None = Query(default=None),
    ) -> ParametersResponse:
        if city_id is not None and repo.get_city(city_id) is None:
            raise HTTPException(status_code=404, detail=f"City '{city_id}' is not enabled for replay")
        items = repo.list_parameters(city_id=city_id)
        return ParametersResponse(
            **_envelope_kwargs(),
            items=items,
            total=len(items),
        )

    @router.get("/stations", response_model=StationsResponse)
    def list_stations(
        city_id: str = Query(..., description="Audited replay city slug"),
        parameter_id: str | None = Query(default=None),
        gap_state: str | None = Query(default=None, pattern="^(complete|partial|no_sample)$"),
        limit: int = Query(default=cfg.default_page_limit, ge=1, le=cfg.max_page_limit),
        offset: int = Query(default=0, ge=0),
    ) -> StationsResponse:
        if repo.get_city(city_id) is None:
            raise HTTPException(status_code=404, detail=f"City '{city_id}' is not enabled for replay")
        items, total = repo.list_stations(
            city_id=city_id,
            parameter_id=parameter_id,
            gap_state=gap_state,
            limit=limit,
            offset=offset,
        )
        next_offset = offset + limit if (offset + limit) < total else None
        return StationsResponse(
            **_envelope_kwargs(),
            items=items,
            total=total,
            limit=limit,
            offset=offset,
            next_offset=next_offset,
        )

    @router.get("/stations/{station_id}", response_model=StationRecord)
    def get_station(station_id: str) -> StationRecord:
        st = repo.get_station(station_id)
        if st is None:
            raise HTTPException(status_code=404, detail=f"Station '{station_id}' not found")
        return st

    @router.get("/observations/latest", response_model=LatestObservationsResponse)
    def get_latest_observations(
        city_id: str = Query(...),
        parameter_id: str | None = Query(default=None),
        station_id: str | None = Query(default=None),
        as_of: datetime | None = Query(default=None, description="Historical cutoff timestamp (UTC ISO-8601)"),
    ) -> LatestObservationsResponse:
        if repo.get_city(city_id) is None:
            raise HTTPException(status_code=404, detail=f"City '{city_id}' is not enabled for replay")
        if station_id is not None and repo.get_station(station_id) is None:
            raise HTTPException(status_code=404, detail=f"Station '{station_id}' not found")
        items = repo.get_latest_as_of(
            city_id=city_id,
            parameter_id=parameter_id,
            station_id=station_id,
            as_of_utc=as_of,
        )
        return LatestObservationsResponse(
            **_envelope_kwargs(as_of),
            city_id=city_id,
            parameter_id=parameter_id,
            items=items,
            total=len(items),
        )

    @router.get("/observations/history", response_model=HistoryResponse)
    def get_observation_history(
        station_id: str = Query(...),
        parameter_id: str = Query(...),
        from_utc: datetime | None = Query(default=None, alias="from"),
        to_utc: datetime | None = Query(default=None, alias="to"),
        as_of: datetime | None = Query(default=None),
        limit: int = Query(default=cfg.default_page_limit, ge=1, le=cfg.max_page_limit),
        offset: int = Query(default=0, ge=0),
    ) -> HistoryResponse:
        st = repo.get_station(station_id)
        if st is None:
            raise HTTPException(status_code=404, detail=f"Station '{station_id}' not found")
        if parameter_id not in st.parameters:
            raise HTTPException(
                status_code=404,
                detail=f"Parameter '{parameter_id}' is not catalogued for station '{station_id}'",
            )
        items, total, start, effective_end, expected_hours, gap_state = repo.get_history(
            station_id=station_id,
            parameter_id=parameter_id,
            from_utc=from_utc,
            to_utc=to_utc,
            as_of_utc=as_of,
            limit=limit,
            offset=offset,
        )
        if effective_end < start:
            raise HTTPException(status_code=422, detail="'to'/'as_of' must be >= 'from'")
        span_hours = (effective_end - start).total_seconds() / 3600.0
        if span_hours > cfg.max_history_hours:
            raise HTTPException(
                status_code=422,
                detail=f"History window exceeds maximum of {cfg.max_history_hours} hours",
            )
        next_offset = offset + limit if (offset + limit) < total else None
        unit = items[0].unit if items else None
        return HistoryResponse(
            **_envelope_kwargs(as_of),
            station_id=station_id,
            parameter_id=parameter_id,
            unit=unit,
            from_utc=start,
            to_utc=effective_end,
            expected_hours=expected_hours,
            valid_count=total,
            missing_hours=max(0, expected_hours - total),
            gap_state=gap_state,
            items=items,
            total=total,
            limit=limit,
            offset=offset,
            next_offset=next_offset,
        )

    @router.get("/snapshots/{city_id}", response_model=SnapshotManifest)
    def get_snapshot(
        city_id: str,
        as_of: datetime | None = Query(default=None),
    ) -> SnapshotManifest:
        manifest = repo.build_snapshot(city_id, as_of_utc=as_of)
        if manifest is None:
            raise HTTPException(status_code=404, detail=f"City '{city_id}' is not enabled for replay")
        return manifest

    @router.post("/compare", response_model=CompareResponse)
    def compare_locations(payload: CompareRequest) -> CompareResponse:
        city = repo.get_city(payload.city_id)
        if city is None:
            raise HTTPException(status_code=404, detail=f"City '{payload.city_id}' is not enabled for replay")

        param_ids = {p.parameter_id for p in repo.list_parameters(city_id=payload.city_id)}
        if payload.parameter_id not in param_ids:
            raise HTTPException(
                status_code=404,
                detail=f"Parameter '{payload.parameter_id}' is not available for city '{payload.city_id}'",
            )

        # Require timezone-aware timestamps
        for label, dt in (
            ("as_of", payload.as_of),
            ("window.start", payload.window.start),
            ("window.end", payload.window.end),
        ):
            if dt.tzinfo is None or dt.utcoffset() is None:
                raise HTTPException(
                    status_code=422,
                    detail=f"'{label}' must be timezone-aware ISO-8601 (e.g. ending in 'Z')",
                )

        if payload.window.end <= payload.window.start:
            raise HTTPException(status_code=422, detail="'window.end' must be after 'window.start'")
        if payload.window.duration_minutes > cfg.compare_max_duration_minutes:
            raise HTTPException(
                status_code=422,
                detail=f"'window.duration_minutes' exceeds max {cfg.compare_max_duration_minutes}",
            )
        window_minutes = (payload.window.end - payload.window.start).total_seconds() / 60.0
        if window_minutes != payload.window.duration_minutes:
            raise HTTPException(
                status_code=422,
                detail=f"'window.duration_minutes' ({payload.window.duration_minutes}) does not match window span ({window_minutes})",
            )

        if not (cfg.compare_min_candidates <= len(payload.candidates) <= cfg.compare_max_candidates):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Candidates count must be between {cfg.compare_min_candidates} "
                    f"and {cfg.compare_max_candidates}"
                ),
            )

        if not payload.activity.strip() or any(not c.label.strip() for c in payload.candidates):
            raise HTTPException(status_code=422, detail="Activity and candidate labels must be non-empty")
        seen_ids: set[str] = set()
        seen_points: set[tuple[float, float]] = set()
        bbox = city.bbox_wgs84

        for cand in payload.candidates:
            cid = cand.id.strip()
            if not cid or cid in seen_ids:
                raise HTTPException(status_code=422, detail=f"Duplicate or empty candidate id '{cand.id}'")
            seen_ids.add(cid)

            if not (math.isfinite(cand.lat) and math.isfinite(cand.lon)):
                raise HTTPException(status_code=422, detail=f"Candidate '{cid}' has non-finite coordinates")
            if not (-90.0 <= cand.lat <= 90.0 and -180.0 <= cand.lon <= 180.0):
                raise HTTPException(status_code=422, detail=f"Candidate '{cid}' coordinates out of WGS84 range")

            point_key = (round(cand.lat, 6), round(cand.lon, 6))
            if point_key in seen_points:
                raise HTTPException(status_code=422, detail=f"Duplicate candidate coordinates for '{cid}'")
            seen_points.add(point_key)

            if bbox and len(bbox) == 4:
                min_lon, min_lat, max_lon, max_lat = bbox
                if not (min_lon <= cand.lon <= max_lon and min_lat <= cand.lat <= max_lat):
                    raise HTTPException(
                        status_code=422,
                        detail=f"Candidate '{cid}' is outside city replay bounds",
                    )

        return repo.compare_candidates(
            city_id=payload.city_id,
            parameter_id=payload.parameter_id,
            as_of_utc=payload.as_of,
            window=payload.window,
            activity=payload.activity.strip(),
            candidates=payload.candidates,
        )

    def _validate_window_params(
        *,
        city_id: str,
        parameter_id: str,
        from_utc: datetime,
        to_utc: datetime,
        as_of: datetime,
    ) -> tuple[datetime, datetime, datetime]:
        city = repo.get_city(city_id)
        if city is None:
            raise HTTPException(status_code=404, detail=f"City '{city_id}' is not enabled for replay")
        param_ids = {p.parameter_id for p in repo.list_parameters(city_id=city_id)}
        if parameter_id not in param_ids:
            raise HTTPException(
                status_code=404,
                detail=f"Parameter '{parameter_id}' is not available for city '{city_id}'",
            )
        for label, dt in (("from", from_utc), ("to", to_utc), ("as_of", as_of)):
            if dt.tzinfo is None or dt.utcoffset() is None:
                raise HTTPException(
                    status_code=422,
                    detail=f"'{label}' must be timezone-aware ISO-8601 (e.g. ending in 'Z')",
                )
        start = from_utc.astimezone(timezone.utc)
        end = to_utc.astimezone(timezone.utc)
        cutoff = as_of.astimezone(timezone.utc)

        tz = ZoneInfo(city.timezone)
        start_local = start.astimezone(tz)
        end_local = end.astimezone(tz)
        if (
            start_local.minute != 0
            or start_local.second != 0
            or start_local.microsecond != 0
            or end_local.minute != 0
            or end_local.second != 0
            or end_local.microsecond != 0
        ):
            raise HTTPException(
                status_code=422,
                detail=f"'from' and 'to' must be aligned to exact hour boundaries in {city.timezone}",
            )
        if end <= start:
            raise HTTPException(status_code=422, detail="'to' must be after 'from'")
        if cutoff < start:
            raise HTTPException(status_code=422, detail="'as_of' must be >= 'from'")

        archive_start = repo.result.window_start_utc
        archive_end = repo.result.window_end_utc
        if start < archive_start or end > archive_end or cutoff > archive_end:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Requested period must lie within archive window "
                    f"[{archive_start.isoformat()}, {archive_end.isoformat()}]"
                ),
            )
        effective_end = min(end, cutoff)
        span_hours = (end - start).total_seconds() / 3600.0
        if span_hours > cfg.analytics_max_hours:
            raise HTTPException(
                status_code=422,
                detail=f"Requested window exceeds max {cfg.analytics_max_hours} hours",
            )
        return start, end, cutoff

    @router.get("/analytics", response_model=AnalyticsResponse)
    def get_analytics(
        city_id: str = Query(...),
        parameter_id: str = Query(...),
        from_utc: datetime = Query(..., alias="from"),
        to_utc: datetime = Query(..., alias="to"),
        as_of: datetime = Query(...),
        station_ids: list[str] = Query(default=[]),
    ) -> AnalyticsResponse:
        start, end, cutoff = _validate_window_params(
            city_id=city_id,
            parameter_id=parameter_id,
            from_utc=from_utc,
            to_utc=to_utc,
            as_of=as_of,
        )
        deduped: list[str] = []
        seen: set[str] = set()
        for sid in station_ids:
            cleaned = sid.strip()
            if not cleaned:
                continue
            if cleaned not in seen:
                seen.add(cleaned)
                deduped.append(cleaned)
        if len(deduped) < 1 or len(deduped) > cfg.analytics_max_stations:
            raise HTTPException(
                status_code=422,
                detail=f"Provide between 1 and {cfg.analytics_max_stations} station_ids",
            )
        for sid in deduped:
            st = repo.get_station(sid)
            if st is None or st.city_id != city_id:
                raise HTTPException(
                    status_code=404,
                    detail=f"Station '{sid}' not found for city '{city_id}'",
                )
            if parameter_id not in st.parameters:
                raise HTTPException(status_code=422, detail="Selected station does not catalogue this parameter")
        return repo.get_analytics(
            city_id=city_id,
            parameter_id=parameter_id,
            station_ids=deduped,
            from_utc=start,
            to_utc=end,
            as_of_utc=cutoff,
        )

    @router.get("/quality", response_model=QualityResponse)
    def get_quality(
        city_id: str = Query(...),
        parameter_id: str = Query(...),
        from_utc: datetime = Query(..., alias="from"),
        to_utc: datetime = Query(..., alias="to"),
        as_of: datetime = Query(...),
    ) -> QualityResponse:
        start, end, cutoff = _validate_window_params(
            city_id=city_id,
            parameter_id=parameter_id,
            from_utc=from_utc,
            to_utc=to_utc,
            as_of=as_of,
        )
        return repo.get_quality(
            city_id=city_id,
            parameter_id=parameter_id,
            from_utc=start,
            to_utc=end,
            as_of_utc=cutoff,
        )

    @router.get("/current/measured", response_model=CurrentMeasuredResponse)
    def get_current_measured(
        city_id: str = Query(...),
        parameter_id: str = Query(...),
    ) -> CurrentMeasuredResponse:
        city = repo.get_city(city_id)
        if city is None:
            raise HTTPException(status_code=404, detail=f"City '{city_id}' is not enabled")
        param_ids = {p.parameter_id for p in repo.list_parameters(city_id=city_id)}
        if parameter_id not in param_ids:
            raise HTTPException(status_code=404, detail=f"Parameter '{parameter_id}' not found for city '{city_id}'")
        now = datetime.now(timezone.utc)
        if not cfg.current_enabled:
            return CurrentMeasuredResponse(
                status="disabled",
                city_id=city_id,
                parameter_id=parameter_id,
                fetched_at_utc=now,
                freshness_seconds=cfg.current_freshness_seconds,
                message="Current evidence endpoints are disabled (CAW_CURRENT_ENABLED=false).",
            )
        return fetch_openaq_current(
            city_id=city_id,
            bbox_wgs84=city.bbox_wgs84,
            parameter_id=parameter_id,
            api_key=cfg.openaq_api_key,
            base_url=cfg.openaq_base_url,
            timeout_seconds=cfg.current_timeout_seconds,
            cache_ttl_seconds=cfg.current_cache_ttl_seconds,
            max_locations=cfg.current_max_locations,
            freshness_seconds=cfg.current_freshness_seconds,
            now_utc=now,
        )

    @router.get("/current/model", response_model=CurrentModelResponse)
    def get_current_model(
        city_id: str = Query(...),
        parameter_id: str = Query(...),
    ) -> CurrentModelResponse:
        city = repo.get_city(city_id)
        if city is None:
            raise HTTPException(status_code=404, detail=f"City '{city_id}' is not enabled")
        param_ids = {p.parameter_id for p in repo.list_parameters(city_id=city_id)}
        if parameter_id not in param_ids:
            raise HTTPException(status_code=404, detail=f"Parameter '{parameter_id}' not found for city '{city_id}'")
        now = datetime.now(timezone.utc)
        if not cfg.current_enabled:
            bbox = city.bbox_wgs84 or [0.0, 0.0, 0.0, 0.0]
            return CurrentModelResponse(
                status="disabled",
                city_id=city_id,
                parameter_id=parameter_id,
                fetched_at_utc=now,
                requested_lat=round((bbox[1] + bbox[3]) / 2.0, 4),
                requested_lon=round((bbox[0] + bbox[2]) / 2.0, 4),
                message="Current evidence endpoints are disabled (CAW_CURRENT_ENABLED=false).",
            )
        return fetch_openmeteo_cams(
            city_id=city_id,
            bbox_wgs84=city.bbox_wgs84,
            parameter_id=parameter_id,
            base_url=cfg.openmeteo_base_url,
            timeout_seconds=cfg.current_timeout_seconds,
            cache_ttl_seconds=cfg.current_cache_ttl_seconds,
            now_utc=now,
        )

    @router.get("/spatial/validation")
    def get_spatial_validation(city_id: str = Query(...), parameter_id: str = Query(...)) -> dict:
        if repo.get_city(city_id) is None or parameter_id not in {p.parameter_id for p in repo.list_parameters(city_id)}:
            raise HTTPException(status_code=404, detail="City or parameter not catalogued")
        try:
            report = json.loads(cfg.spatial_report_path.read_text(encoding="utf-8"))
            if report["city_id"] != city_id or report["kind"] != "retrospective_station_holdout":
                return {"status": "unavailable", "message": "No archive spatial validation for this city."}
            result = next((p for p in report["parameters"] if p["parameter_id"] == parameter_id), None)
            return {"status": "available" if result else "insufficient_data",
                    "report": {k:v for k,v in report.items() if k!="parameters"}, "result": result}
        except (OSError, ValueError, KeyError, TypeError):
            return {"status": "unavailable", "message": "Spatial validation report unavailable."}


    @router.get("/forecast/pretrained")
    def get_pretrained_forecast(
        city_id: str = Query(...),
        station_id: str = Query(...),
        parameter_id: str = Query(...),
    ) -> dict:
        station = repo.get_station(station_id)
        if station is None or station.city_id != city_id or parameter_id not in station.parameters:
            raise HTTPException(status_code=404, detail="Station or parameter not catalogued")
        if not cfg.pretrained_report_path.is_file():
            return {"status": "unavailable", "message": "The offline model validation report has not been generated."}
        try:
            report = json.loads(cfg.pretrained_report_path.read_text(encoding="utf-8"))
            if report["city_id"] != city_id or report["kind"] != "retrospective_zero_shot":
                return {"status": "unavailable", "message": "No validated archive report for this city."}
            series = next((s for s in report["series"] if s["station_id"] == station_id
                           and s["parameter_id"] == parameter_id), None)
            metadata = {k: v for k, v in report.items() if k != "series"}
            return {"status": "available" if series else "insufficient_data", "report": metadata,
                    "series": series}
        except (OSError, ValueError, KeyError, TypeError):
            return {"status": "unavailable", "message": "The offline report could not be read."}


    @router.get("/forecast/weather-validation")
    def get_weather_validation(city_id: str = Query(...), parameter_id: str = Query(...)) -> dict:
        if repo.get_city(city_id) is None or parameter_id not in {p.parameter_id for p in repo.list_parameters(city_id)}:
            raise HTTPException(status_code=404, detail="City or parameter not catalogued")
        try:
            report=json.loads(cfg.weather_comparison_path.read_text(encoding="utf-8"))
            if report["kind"]!="retrospective_weather_candidate_comparison" or report["city_id"]!=city_id:
                return {"status":"unavailable","message":"No weather candidate report for the city."}
            result=next((p for p in report["parameters"] if p["parameter_id"]==parameter_id),None)
            return {"status":"available" if result else "insufficient_data","report":{k:v for k,v in report.items() if k!="parameters"},"result":result}
        except (OSError,ValueError,KeyError,TypeError):
            return {"status":"unavailable","message":"Past-weather model evaluation is not available yet."}


    @router.get("/forecast/calibration")
    def get_forecast_calibration(city_id: str = Query(...), station_id: str = Query(...),
                                 parameter_id: str = Query(...)) -> dict:
        station=repo.get_station(station_id)
        if station is None or station.city_id!=city_id or parameter_id not in station.parameters:
            raise HTTPException(status_code=404, detail="Station or parameter not catalogued")
        try:
            report=json.loads(cfg.calibration_report_path.read_text(encoding="utf-8"))
            if report["kind"]!="retrospective_split_conformal" or report["city_id"]!=city_id:
                return {"status":"unavailable","message":"No calibration experiment for this city."}
            series=next((s for s in report["series"] if s["station_id"]==station_id and s["parameter_id"]==parameter_id),None)
            return {"status":"available" if series else "insufficient_data",
                    "report":{k:v for k,v in report.items() if k!="series"},"series":series}
        except (OSError,ValueError,KeyError,TypeError):
            return {"status":"unavailable","message":"Calibration report is unavailable."}


    @router.get("/forecast/windows")
    def get_forecast_windows(city_id: str = Query(...), station_id: str = Query(...),
                             parameter_id: str = Query(...), duration_hours: int = Query(ge=1,le=24,default=2)) -> dict:
        evidence = get_pretrained_forecast(city_id,station_id,parameter_id)
        if evidence["status"] != "available":
            return {"status": evidence["status"], "message": evidence.get("message","No eligible forecast series."), "windows":[]}
        try:
            series=evidence["series"]
            report=evidence["report"]
            windows=evaluate_windows(series,report["as_of_utc"],duration_hours)
            calibration=get_forecast_calibration(city_id,station_id,parameter_id)
            try:
                attach_calibrated_windows(windows,calibration,report)
            except (ValueError,TypeError,KeyError,OverflowError):
                pass
            status="experimental_comparison_only" if any(w["status"]=="experimental_comparison_only" for w in windows) else "insufficient_evidence"
            return {"status":status,"station_name":series["station_name"],"unit":series["unit"],
                    "issued_at_utc":report["as_of_utc"],"model":report["model"],"windows":windows,
                    "message":"Historical experiment, not a current forecast. Hourly medians are averaged for comparison; experimental calibrated intervals are shown when matching evidence is available. Small independent test samples and unapproved meaningful effect threshold prevent a ranked recommendation."}
        except (ValueError,KeyError,TypeError,OverflowError):
            return {"status":"unavailable","message":"Forecast window evidence is invalid.","windows":[]}


    @router.get("/forecast/experimental", response_model=ExperimentalForecastResponse)
    def get_experimental_forecast(
        city_id: str = Query(...),
        station_id: str = Query(...),
        parameter_id: str = Query(...),
        as_of: datetime | None = Query(default=None),
    ) -> ExperimentalForecastResponse:
        city = repo.get_city(city_id)
        if city is None:
            raise HTTPException(status_code=404, detail=f"City '{city_id}' is not enabled for replay")
        st = repo.get_station(station_id)
        if st is None or st.city_id != city_id:
            raise HTTPException(status_code=404, detail=f"Station '{station_id}' not found for city '{city_id}'")
        if parameter_id not in st.parameters:
            raise HTTPException(
                status_code=404,
                detail=f"Parameter '{parameter_id}' is not catalogued for station '{station_id}'",
            )
        cutoff = repo.effective_as_of(as_of)
        items, _total, _start, _end, _exp, _gap = repo.get_history(
            station_id=station_id,
            parameter_id=parameter_id,
            from_utc=repo.result.window_start_utc,
            to_utc=cutoff,
            as_of_utc=cutoff,
            limit=cfg.analytics_max_hours,
            offset=0,
        )
        return run_experimental_forecast(
            city_id=city_id,
            station_id=station_id,
            parameter_id=parameter_id,
            observations=items,
            as_of_utc=cutoff,
            provenance=repo.result.source.attribution,
            min_train_samples=cfg.forecast_min_train_samples,
            min_holdout_samples=cfg.forecast_min_holdout_samples,
            ridge_alpha=cfg.forecast_ridge_alpha,
        )

    app.include_router(router)
    return app


app = create_app()
