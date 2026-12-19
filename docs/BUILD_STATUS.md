# Build status
- M0: historical-only gate passed; live and AWS readiness pending.
- M1: completed backend core contracts and real historical replay API under `backend/`:
  - Version-locked config: `backend/pyproject.toml`, `backend/requirements.txt`, `backend/.env.example`.
  - Canonical Pydantic models: `backend/app/models.py`.
  - Validated XKDR archive adapter (UTF-8, naive IST -> UTC, deterministic SHA-256 ID, unit/quality checks, dedup & quarantine): `backend/app/adapters/xkdr.py`.
  - Env-configured filesystem repository: `backend/app/repository.py`.
  - FastAPI `/api/v1` endpoints (`health`, `sources`, `cities`, `cities/{city_id}`, `parameters`, `stations`, `stations/{station_id}`, `observations/latest`, `observations/history`, `snapshots/{city_id}`): `backend/app/main.py`.
  - Tests: `python -X utf8 -m pytest -v backend/tests` -> 9 passed (reproduces 9 stations, 7 sampled, 2 no-sample, 2,487 valid unique observations: 1,258 PM2.5 + 1,229 PM10, 92.52% sampled completeness, 71.96% all-catalog completeness).
  - Run locally: `python -X utf8 -m uvicorn app.main:app --app-dir backend --reload`.
- Next: frontend vertical slice consuming `/api/v1` historical replay endpoints.

- M1 independently verified in isolated backend/.venv: 9 tests passed; replay input selection lives in config/replay.env; snapshot hash includes actual data.
- M2 explorer implemented: API-driven filters, historical timeline, station map/list, station detail and missing/stale evidence. Build passed; 3 tests passed. Real local Edge browser smoke test: map loaded, 9 markers, list fallback, no uncaught JS errors.
- Local endpoints: frontend http://127.0.0.1:5173 and backend http://127.0.0.1:8000/api/v1/health.
- Pending: native 3D building extrusion, comparator, AWS, live sources, remaining dashboards. Warnings: React act in tests, Starlette TestClient dependency, frontend chunk size.
