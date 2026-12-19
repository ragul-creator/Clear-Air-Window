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

Status: M2 build and unit tests passing (`vite build`, `vitest run`). Historical replay only; no live data, forecasts, AQI, or fake 3D layers.

Requirements: [PRD](docs/Clear_Air_Window_PRD.md) · [Phase 0 report](docs/Clear_Air_Window_Phase_0_Report.md).
Verified replay evidence: research/phase0/phase0 (XKDR / CPCB CAAQM; original observation dates, not live data). See archive README for attribution.

## Backend
From repository root: `python -m venv backend/.venv`; then `backend/.venv/Scripts/python -m pip install -r backend/requirements.txt`, `backend/.venv/Scripts/python -m pytest backend/tests`, and `backend/.venv/Scripts/python -m uvicorn app.main:app --app-dir backend`. Replay selection is in config/replay.env, overridable with environment variables.
