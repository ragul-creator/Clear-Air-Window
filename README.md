# Clear Air Window
Air-quality observation explorer and evidence-based planning prototype.

## Frontend (M2 Explorer)
React + TypeScript + Vite explorer with MapLibre GL and 2D list fallback.

From repository root:
- Configure `frontend/.env` from `frontend/.env.example` (`VITE_API_PROXY_TARGET`, optional `VITE_API_BASE_URL`, `VITE_MAP_STYLE_URL`).
- Install: `npm --prefix frontend install`
- Dev server: `npm --prefix frontend run dev`
- Build: `npm --prefix frontend run build`
- Test: `npm --prefix frontend test`

Status: M4 build and unit tests passing (`vite build`, `vitest run`). Historical replay only; no live data, forecasts, AQI, or fake 3D layers.

Requirements: [PRD](docs/Clear_Air_Window_PRD.md) · [Phase 0 report](docs/Clear_Air_Window_Phase_0_Report.md).
Verified replay evidence: research/phase0/phase0 (XKDR / CPCB CAAQM; original observation dates, not live data). See archive README for attribution.

## Backend
From repository root: `python -m venv backend/.venv`; then `backend/.venv/Scripts/python -m pip install -r backend/requirements.txt`, `backend/.venv/Scripts/python -m pytest backend/tests`, and `backend/.venv/Scripts/python -m uvicorn app.main:app --app-dir backend`. Replay selection is in config/replay.env, overridable with environment variables.

## M3: 3D Explorer & Observation-Only Planner
- **Native 3D**: Explorer detects the active MapLibre style's `fill-extrusion` layer at runtime (e.g., `building-3d`), exposes accessible 2D/3D and pitch controls with reduced-motion support, and disables 3D with a fallback message when unavailable. Heights come from licensed map provider data (not certified surveyed heights).
- **Location Planner (`POST /api/v1/compare`)**: Reachable via the Explorer / Planner tabs. Compares 2–5 candidate points (explicit coordinates, station-as-point, or map click) against nearest measured station observations as of the selected replay timestamp. Distance policy is unset by default, so no ranking, recommendation, ground estimate, or health/safety claim is produced. Candidate coordinates are not persisted.

Comparison only supports equally timed measured intervals from distinct stations; missing or incompatible evidence is explicitly insufficient. API bounds are configured in config/replay.env.

## M4 analytics & reliability
Analytics displays measured series with explicit gaps, station metrics, local-hour patterns and CSV export. Reliability displays all audited stations, as-of reporting and interval missingness, with search/filter and CSV. Bounds are supplied by API config. Weather, forecast, spatial coverage and model validation are not fabricated.

## AWS replay-only preparation
See [infra/README.md](infra/README.md). Local source staging, template lint and HTTP API v2 handler smoke tests are implemented; no AWS deployment yet.
