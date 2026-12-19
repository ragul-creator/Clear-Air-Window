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

- M1 independently verified in isolated backend/.venv: 9 tests passed; replay input selection lives in config/replay.env; snapshot hash includes actual data.
- M2 explorer implemented: API-driven filters, historical timeline, station map/list, station detail and missing/stale evidence. Build passed; 3 tests passed. Real local Edge browser smoke test: map loaded, 9 markers, list fallback, no uncaught JS errors.
- Local endpoints: frontend http://127.0.0.1:5173 and backend http://127.0.0.1:8000/api/v1/health.
- M2 handoff: 3D and comparator moved to M3; AWS, live sources and remaining dashboards pending. Warnings: React act in tests, Starlette TestClient dependency, frontend chunk size.

## M3: 3D Explorer + Observation-Only Location Planner
- **Backend (`POST /api/v1/compare`)**: Added configurable bounds and unset distance policy in [config.py](file:///C:/Users/ragul/Documents/Clear-Air-Window/backend/app/config.py), Pydantic compare models in [models.py](file:///C:/Users/ragul/Documents/Clear-Air-Window/backend/app/models.py), Haversine nearest-station observation comparison in [repository.py](file:///C:/Users/ragul/Documents/Clear-Air-Window/backend/app/repository.py), and strict validation in [main.py](file:///C:/Users/ragul/Documents/Clear-Air-Window/backend/app/main.py). Always returns `recommendation: null`, `model_version: null`, `ground_estimate: null`. No location data is persisted.
- **Frontend**: Added runtime `fill-extrusion` detection, accessible 2D/3D toggle, pitch slider, reduced-motion transitions, licensed provider heights note, and map-click candidate selection in [MapPanel.tsx](file:///C:/Users/ragul/Documents/Clear-Air-Window/frontend/src/components/MapPanel.tsx). Added observation-only [PlannerPanel.tsx](file:///C:/Users/ragul/Documents/Clear-Air-Window/frontend/src/components/PlannerPanel.tsx) reachable via Explorer/Planner navigation in [App.tsx](file:///C:/Users/ragul/Documents/Clear-Air-Window/frontend/src/App.tsx).
- **Tests**: Backend `16 passed` (9 baseline + 7 M3 compare tests); frontend `5 passed` (3 existing + 2 M3 3D fallback & planner tests); `npm --prefix frontend run build` succeeded.

- Independent review: comparison requires full exact measured interval, non-future data, comparable units, fresh observations and distinct station evidence for all candidates. Missing or mismatched data abstains. Candidate limits are returned by city API and consumed dynamically. Edited inputs cancel in-flight comparisons and clear outdated results.
- Real Edge browser smoke: native 3D toggle activated, 9 map markers, two actual measured station observations compared, no recommendation, no uncaught JS errors; changed duration clears stale result.
- Next: historical analytics, coverage/reliability dashboard, then local AWS infrastructure preparation once readiness is verified.
