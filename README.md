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

Status: six dashboards with audited historical replay, separate current modeled context, and retrospective forecast evidence. No validated live station forecast, AQI or unsupported ground-level estimates.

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


## M5?M7: Explorer, current evidence, and experimental ML

The original replay API and planner retain historical-only semantics. New current and forecast tabs are separate.

- Explorer: search actual station registry; select city-local date/hour, step or play the replay; relative measured concentration colors with explicit stale/missing states. 3D buildings are tinted for visual clarity, never assigned pollutant values.
- Current: local root .env can contain CAW_CURRENT_ENABLED=true. Model context is the external Copernicus CAMS global model via the Open-Meteo Air Quality API (non-commercial use; approximately 45 km regional grid, three-hour native resolution, interpolated hourly). Manual Refresh uses a bounded backend TTL cache. Not ground measurements or a street-level forecast.
- Measured data: register a free OpenAQ API key at https://explore.openaq.org/register and add CAW_OPENAQ_API_KEY to the local root .env only; restart the backend. Never commit, paste or expose the key. Without it, the dashboard displays key_missing. OpenAQ locations are discovered within the configured city bounding box; provider station IDs are not silently joined to archive IDs. Connection and current geographic coverage remain unverified until a key is supplied.
- Forecast: pure Python AR-ridge model, 1/3/6h horizons, hourly interval-end timestamps, exact contiguous lag and target samples, chronological holdout, MAE/RMSE, persistence benchmark and empirical error bands. Experimental archival backtest only; forecasts withheld without a completed measurement at cutoff and sufficient training/validation data. No current ML forecast with missing live history and no health or safety claims.
- AWS: local current flag lives in gitignored .env; replay bundle does not include it. No deployment, scheduler, or AWS credits used.

Local run from the project root:
```powershell
& backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```
In another terminal:
```powershell
npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --port 5173
```
Open http://localhost:5173.


## M8: pretrained models, archival calibration, and browser verification

- Chronos-2 zero-shot pollutant histories and a separate regional past-weather candidate are compared against persistence on rolling origins. Forecasts cover the 24 hours following the archived report cutoff, not today.
- Calibration uses non-overlapping 24-hour origins, older residuals and a later seven-day test. Reports retain empirical coverage, interval width, sample counts and missing evidence. Neither retrospective calibration nor location holdout qualifies as an operational recommendation.
- Planner offers historical station-specific window comparisons and residual-expanded intervals for matching eligible durations up to the report's maximum. No safety score or ranking.
- Reliability exposes the same-hour station holdout test; distance-weighted estimates lost to a simple network-mean baseline. No unsupported ground-level heatmap.
- For a real browser smoke test, start the backend and frontend as above, install frontend dependencies with npm ci, then run npm --prefix frontend run test:e2e. The default is the installed Edge browser; set CAW_E2E_CHANNEL to another installed supported browser channel when needed.
- Copy the root .env.example into a root .env only if you need local current evidence. Set the current flag and optional key there, never in the frontend. A missing key displays a separate explicit state.

Deployment remains gated on the owner confirming the AWS account credit balance, region, permissions and frontend origin. No cloud resources are created by local staging or ZIP packaging.
