"""FastAPI application for Clear Air Window M1 historical replay API."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.models import (
    CitiesResponse,
    CityRecord,
    ErrorResponse,
    HealthResponse,
    HistoryResponse,
    LatestObservationsResponse,
    ParametersResponse,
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

    app.include_router(router)
    return app


app = create_app()
