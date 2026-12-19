# Clear Air Window
## Product requirements and engineering implementation specification

Version 1.0 | 19 December 2026 | Proposed build baseline

Owner: Clear Air Window project team. Audience: product, frontend, backend, data engineering, ML, QA and cloud maintainers. Status: design approved by conversation; data readiness, account eligibility and scientific performance remain unverified.

**Build decision.** Develop a public, browser-based, India-focused environmental intelligence product. Use lightweight geospatial 3D rendering and a transparent decision engine to compare outdoor activity locations and time windows. Put the trustworthiness of evidence ahead of impressive but unsupported predictions. Start with one verified city and expand through configuration, not city-specific code. The complete target comprises five dashboards and 32 functional sections; the hackathon release deliberately delivers a smaller vertical slice.

**How to use this document.** Sections 1–4 define the problem, scope, users and complete interaction requirements. Sections 5–12 specify data, algorithms, contracts, UI architecture and cloud infrastructure. Sections 13–18 explain delivery, verification, operation, impact, risks and release gates. The glossary and reference register provide a common vocabulary and accessible implementation resources. This is a requirements and implementation guide, not a claim that the software, API integration or models already exist. Examples are synthetic contract/test fixtures, never observations.

## Contents

1. Product context and objectives
2. Release boundaries and decision log
3. Personas, permissions and journeys
4. Dashboard and detailed interaction requirements (32 sections)
5. Data acquisition and readiness audit
6. Data processing and storage contracts
7. Scientific decision engine and machine learning
8. Geospatial rendering and visualisation
9. Backend interfaces and API contracts
10. Frontend implementation and common behaviour
11. AWS architecture and credit protection
12. Repository, local setup and deployment
13. Security, privacy, licensing and accessibility
14. Quality engineering and acceptance tests
15. Delivery plan, priorities and ownership
16. Operations and incident response
17. Impact, differentiation and demo
18. Risks, unresolved decisions and launch gates
19. Glossary, requirements index and reference register

# 1. Product context and objectives

## 1.1 Problem

During winter pollution episodes, an outdoor sports organiser must choose a ground and practice period. A report from a nearby station may be recent; a lower reported concentration elsewhere may be several kilometres away or hours old. A map displaying both as equally representative creates false confidence. The problem is not just the availability of air-quality values: it is making a defensible decision when evidence differs in age, location, completeness and relevance.

The official [Winter Hacks project page](https://www.wemakedevs.org/aws/winter) identifies the campus cricket scenario, uneven monitoring evidence and starter stack (EventBridge, Lambda, DynamoDB, Amplify). It permits other winter-related ideas and AWS open-source tools. The event's [rules](https://www.wemakedevs.org/aws/winter/rules) require a newly built project during the event window, AWS usage visible in the demo, public repository, short write-up and YouTube video under three minutes. The published window is 17–20 December 2026; confirm the exact cutoff in the submission form. The original uploaded PDF could not be retrieved for this document; the public event brief and prior conversation are the basis instead.

## 1.2 Product statement

Clear Air Window is a map-led, no-login web application where citizens select a supported city, inspect station-level observations, understand reliability and compare outdoor locations. It delivers either a supported comparative result or an explicit insufficient-evidence status. Where validated models are available, it offers bounded estimates and forecasts separately from measurements. It is a 3D urban environmental intelligence interface; call it a connected digital twin only when actual observations update its model and that model has been validated at the stated resolution.

## 1.3 Objectives and measurable outcomes

| Objective | Proposed success criteria (targets, not measured results) |
|---|---|
| Useful decision | User can choose ≥2 locations and time window, receive comparison and inspect reasons without login. |
| Trust | Every displayed value has data type, unit, applicable time and provenance. Every unsupported comparison abstains. |
| Scientific rigor | Benchmark spatial and temporal models; release estimates only if pre-registered validation gates pass. |
| Engineering | Repeat ingestion does not duplicate logical samples or overwrite newer observations with older ones. |
| Public access | Responsive usable mobile/desktop, keyboard-accessible comparison and non-map alternative. |
| Budget | No required paid subscription, no always-on server, no automatic account upgrade; verify actual account access. |
| Multi-city capability | Add a city through a validated configuration + station/geometry records; no UI source changes. |
| Impact evidence | Record coverage, abstention, error, baseline comparison and usability results; do not claim health improvements without study. |

## 1.4 Non-goals and safety boundary

- No IoT devices, air sensors, field surveys, mandatory organisational partnerships or commercial geospatial subscription.
- No diagnosis, personalised medical recommendations, guarantees of safe outdoor conditions or automated instructions contradicting official advisories.
- No fabricated street-scale concentration, building-level emission attribution, real CFD simulation, photorealistic city reconstruction or claim of national coverage before verification.
- No user accounts, health profiles, location history, social feed or paid features for public MVP.
- No requirement for LLM, SageMaker, Bedrock, GPU cloud, custom rendering engine or a nationwide data copy. Do not add AI solely for branding.
- No scraping unsupported endpoints, bypassing authentication or republishing restricted data. Source permissions govern public downloads.

# 2. Release boundaries and decisions

P0 = required working demo. P1 = competitive expansion after P0 passes. P2 = long-term feature. A feature is not done because its UI exists: it must use actual permitted data or an explicitly labeled replay fixture, function end-to-end, have tests and handle failures. Hide unavailable controls or explain why they cannot run.

| Release | Included | Exit gate |
|---|---|---|
| P0 core | One verified city; registered source; latest/replay station views; 2D/3D MapLibre; station freshness and distances; location comparator; source/limitations; AWS pipeline; public no-login UX. | Actual source sample recorded, comparator test suite passes, 3-minute demo shows actual AWS or allowed local AWS tooling. |
| P1 | Historical charting; coverage / data-health view; playback; additional cities that pass audit; evaluated ML forecasts; export where allowed. | Quality reports and held-out results; optional features remain disabled until verified. |
| P2 | Separate admin UI, model version promotion, Three.js wind animations, self-hosted regional tiles, developer API, scale and operational hardening. | Access control, budget, provider permissions and model validation complete. |

## 2.1 Architecture decisions

| Decision | Chosen starting point and trade-off |
|---|---|
| Public web | React + TypeScript + Vite; responsive desktop/map-first and mobile/list-first; no app store. |
| Map | MapLibre GL JS with OpenFreeMap candidate tiles, native extrusion and markers; deck.gl only for added layers. Three.js optional and lazy loaded. |
| Data | Python Polars and DuckDB locally; Parquet/S3 archival; DynamoDB latest and compact history; JSON small API payloads. |
| Rust | Use Polars' native engine first. Add standalone Rust CLI only after repeatable profiling demonstrates benefit; no duplicate processing path. |
| ML | Persistence and seasonal baseline, then XGBoost quantiles and weighted spatial model; train locally. Forecast inference precomputed/batch first. |
| AWS | SAM-managed Lambda, API Gateway HTTP API, DynamoDB, EventBridge, S3 where eligible, Amplify for hosting if accessible; CloudWatch, IAM. |
| Admin | AWS Console + scripts for P0; optional protected Cognito/API admin UI after eligibility and authentication testing. |
| Data availability | City status generated from actual audit. Chennai and Delhi are candidates, not promises; other cities unlocked only after verification. |
| Evidence policy | No ranking from stale/distant reads alone. Separate observation, estimate, forecast, simulation and replay. |

# 3. Personas, permissions and end-to-end journeys

| Persona | Primary jobs | User interface |
|---|---|---|
| Citizen | See nearby station readings, compare ambient conditions, understand gaps. | Explorer, Planner |
| Sports organiser | Select candidate grounds and time, compare supported evidence, share plan. | Planner, Explorer |
| School/college coordinator | Evaluate options for a group activity without collecting student records. | Planner, Analytics |
| Researcher/student | Compare historical series, download allowed data, examine model error. | Analytics, Reliability |
| Urban planner | Find under-monitored areas for further investigation; review evidence and methodology. | Reliability, Explorer |
| Administrator | Configure sources/cities, monitor jobs, evaluate and promote models. | Protected Admin |

Actual permissions are PUBLIC (anonymous read/query; no writes or log access) and ADMIN (authenticated maintenance). Personas do not create separate logins or duplicated dashboards. A public client may submit a transient comparison request; it does not persist personal preferences. Admin actions must be authorised by server token/role or AWS IAM, never by hiding buttons alone. Use operator and reviewer permissions in a later release if separation of duties becomes necessary.

## 3.1 Essential journeys

- J1 Explore: open site → choose verified city → switch pollutant → select station → inspect value, unit, original interval, last observation time and source → open history or coverage.
- J2 Plan (critical): choose city → search or click two map points → enter date, preferred time range and duration → compare → receive supported ranking, indistinguishable result or insufficient evidence → inspect contributing stations → optionally copy a summary without disclosing location history.
- J3 Research: select stations, matching pollutant, date and aggregation → inspect gaps and counts → compare series → export licensed data with attribution.
- J4 Reliability: inspect station list, freshness, missingness and coverage → select a station or cell → see supporting observations, limits and validation.
- J5 Maintain: use authorised console/script to register source → test and ingest → quarantine invalid records → review metrics → activate city or model only after gates pass.
- J6 Failure: user opens an unsupported city, source times out, map tiles fail or model is absent → show appropriate emptiness/fallback, not synthetic live data → allow retry/change city/inspect last verified history.

# 4. Dashboard and interaction specification

## 4.1 Information architecture and shared shell

| Route | Dashboard | Section count | Access |
|---|---|---:|---|
| /explore (root redirects here) | 3D City Explorer | 8 | Public |
| /analytics | Environmental Analytics | 6 | Public |
| /planner | Outdoor Activity Planner | 6 | Public |
| /reliability | Data Reliability & Coverage | 6 | Public |
| /admin | System Administration | 6 | Protected, P2 UI |
| | Total | 32 | |

Supporting routes: /sources, /methodology, /about, /privacy, /admin/login (if custom admin enables), 404 and error page. The global shell comprises logo/home, navigation, searchable city selector, optional location search, latest/historical mode, timestamp, source status, refresh, theme and help. City selection updates all views and URLs; preserve filters only when compatible with the new city. Persist theme in device-local storage, not precise coordinates. Browser back/forward restores safe query state. On mobile use top bar, bottom tab navigation, map bottom sheet and a list alternative. Sidebar collapses; filters accessible via drawer. No unnecessary landing page or decorative statistics.

All rows below define required section, inputs/rendered information, actions and result/acceptance. P0 means a subset of the complete section is required; unavailable advanced capabilities must be hidden or visibly disabled with reason. Buttons must perform named actions, show pending/error/success and be keyboard accessible. A refresh reads the application cache/snapshot, never directly polls upstream.

## 4.2 D1 – 3D City Explorer (8 sections)

| ID / priority | Inputs and output | Controls and behaviour |
|---|---|---|
| D1.1 P0 City overview | Selected city, snapshot health: reporting, stale, unknown, coverage; aggregate only when method is defined. | Refresh (read cache), station list (opens table), View analytics (route + current city). Empty status if no eligible data. |
| D1.2 P0 Map | Vector basemap, roads, buildings, parks, stations with available measured pollutant. | Zoom ±, rotate/pitch, compass reset, fit city, fullscreen, 2D/3D toggle, select point, optional My location (browser permission), search; Escape closes popup. 2D/list fallback if WebGL fails. |
| D1.3 P0 Layer selector | Backend capability flags; base geography, station markers, coverage, estimates/weather/forecast if valid. | Checkboxes, opacity slider where relevant, Reset layers. Toggle changes visibility only; map source reused. Disable unavailable layers with reason. |
| D1.4 P0 Pollutant selector | Dynamic parameter catalog filtered to selected city/time; legend unit and averaging period. | Search/dropdown, reset, colour scale details; selection refreshes markers and chart. No AQI colour scale on raw mass concentration. |
| D1.5 P0 Station drawer | Name, source, coordinates, measurement interval/time, age, unit, flags, relevant values, history availability. | View history, Compare, zoom, copy coordinates, source link, close. Missing value shows N/A; stale reading labelled. |
| D1.6 P1 Timeline | Actual available times and gaps; historical snapshot, source coverage. | Date/range picker, previous/next, play/pause, speed, seek, return to latest. Discrete referenced timestamps; no value invention across gaps. |
| D1.7 P1 Weather | Wind vector, temperature, humidity, precipitation when available; observation vs forecast type and time. | Toggle wind, expand weather, open source. Show regional/grid resolution. Missing weather never blocks measured station display. |
| D1.8 P0 Legend/provenance | Colour + pattern, observed/estimated/forecast distinction, freshness states, attribution, caveats. | Expand/collapse, methodology link, report issue (public repo instructions; do not ask for location). Always show attribution. |

Explorer flow: station marker click sets station ID and opens drawer; selecting different city clears invalid station and map time. Selected time is a snapshot query, not device clock. Cluster markers at low zoom; separate overlapping markers by popup list. Unknown/stale markers use a distinct grey outline or pattern so colour is not the only channel.

## 4.3 D2 – Environmental Analytics (6 sections)

| ID / priority | Inputs and output | Controls and behaviour |
|---|---|---|
| D2.1 P1 Filters | City, one/multiple stations, compatible pollutant, date range, aggregation, data kind. | Apply, reset, add/remove station, date presets/custom. Reject inverted/excessive ranges; enforce data availability from catalog. |
| D2.2 P1 Trend chart | Time series with unit, measured/estimated types, actual gaps, count/min/max/median. | Zoom/pan/reset, series toggle, hover/keyboard details, fullscreen, export plot/CSV. Never join long gaps by a solid line. |
| D2.3 P1 Comparison | Like-for-like station/city metrics over a common period, exposure of coverage differences. | Add/remove comparison, metric selector, sort, change shared interval. If incompatible units or periods, refuse comparison. |
| D2.4 P1 Time patterns | Hour-of-day/day-of-week/month summaries from actual observations with sample counts. | Change grouping, previous/next period, download; no hidden imputation. |
| D2.5 P1 Weather relationship | Paired observations or documented gridded context, time alignment, scatter/correlation with sample count. | Select weather variable and pollutant, show correlation, reset; correlation does not establish causation. |
| D2.6 P1 Forecast evaluation | Issued-at and target timestamp, point/interval, actual when available, error by horizon, baseline and model version. | Horizon selector, show interval, compare baseline, model card, export. Disable if no validated forecast. |

Chart interactions use Apache ECharts; provide tabular alternative and labelled series. CSV downloads are derived from the same filtered dataset as chart, not a hidden static report.

## 4.4 D3 – Outdoor Activity Planner (6 sections)

| ID / priority | Inputs and output | Controls and behaviour |
|---|---|---|
| D3.1 P0 Activity configuration | city_id; activity label or category; date, preferred start/end in IST; duration; ≥2 named locations with coordinates (configurable max). | Search, add/remove location, edit label, select map point, reset, Compare. Validate city bounds, unique points, time range, duration fits window. No personal medical inputs. |
| D3.2 P0 Candidate map | Candidate positions, measured stations, station distances and data availability. | Add pin, remove, fit all, nearby stations toggle, select candidate. Map alternative accepts coordinates/candidate catalog. |
| D3.3 P0 Comparison result | Each candidate: pollutant, comparable period, station value(s), distance, age, eligibility, estimate/interval if validated. | Compare/recalculate, expand evidence, inspect source. Show result status and reasons; do not order by raw lowest number. |
| D3.4 P1 Time-window analysis | Candidate × feasible time windows; actual/replay or forecast values with issued time and interval. | Previous/next window, duration change, uncertainty toggle, compare alternative times. Future requires supported forecast; no current reading as future prediction. |
| D3.5 P0 Explainable decision | Contributing/excluded evidence; data age, distance, quality, algorithm version; outcome and limitations. | Why this result, contributing stations, methodology, limitations. Explanation generated deterministically from decision trace. |
| D3.6 P1 Share/export | Transient comparison summary and attribution; optional share link with user-selected location info. | Copy summary, download permitted data, print, return to map, start new. No sharing of precise coordinates by default. |

Acceptance example (synthetic): nearby fresh station A reports 42 µg/m³ PM2.5; distant old station B reports 25 µg/m³. Under a fixture policy where B fails eligibility, the comparator must return insufficient comparative evidence, not select B or claim A cleaner. If both qualify but intervals overlap or effect is too small, return indistinguishable; when only measured station observations are available, compare observations with their distinct locations, not inferred ground values. User chooses final activity plan. See section 7 for exact decision rules.

## 4.5 D4 – Data Reliability & Coverage (6 sections)

| ID / priority | Inputs and output | Controls and behaviour |
|---|---|---|
| D4.1 P1 Network health | Pollutant-specific reporting/stale/unavailable counts, observation coverage by period. | Refresh, city and pollutant selector, view unavailable, methodology. Denominator and timestamp visible. |
| D4.2 P1 Station health table | Station, provider, sensor, timestamp, age, quality, completeness, state and coordinates. | Search, status/provider/pollutant filter, sort, pagination, select period, inspect, export allowed inventory. |
| D4.3 P1 Geographic coverage | H3 or grid coverage cells and nearest qualifying station distance. | Toggle grid, stations, inspect cell, select coverage metric, reset. Label monitoring-support map, not pollution map. |
| D4.4 P1 Missingness | Expected vs actual time bins per station; missing, flagged, available. | Date range, station, granularity, inspect gap, export report. Unknown cadence yields unknown completeness. |
| D4.5 P1 Model reliability | Held-out station/time metrics, interval coverage, errors by horizon/city, baseline, supported zones. | Select model version, comparison baseline, validation report, export evaluation. No confidence percentage without calibration. |
| D4.6 P0 Provenance | Source/operator, license, data type/units, retrieved and observed time, schema/model revisions and limits. | Original source, docs, licence, preprocessing methodology, report issue. Available via /methodology and /sources even without full D4. |

## 4.6 D5 – System Administration (6 sections)

P0 operations are provided through AWS Console and authenticated scripts, not exposed as public routes. The following describes the complete P2 custom maintenance interface. Every mutation needs validation, explicit confirmation for risky operations, job ID/idempotency token, audit record and server-side authorization.

| ID / priority | Inputs and output | Controls and behaviour |
|---|---|---|
| D5.1 P2 Overview | Job/API health, last success, current snapshot, failures, permitted billing links. | Refresh, inspect failures, CloudWatch, Billing. No secrets or AWS credential strings. |
| D5.2 P2 Sources | Source registry, permitted polling intervals, adapter type, credential reference, enable flag. | Add/edit, test, enable/disable, trigger ingestion, inspect errors/limits. No plaintext secret input persisted in records. |
| D5.3 P2 Cities/stations | City config, bounds, station mapping, eligibility report/feature flags. | Add/edit, import, validate, preview, enable/disable, rebuild artifacts. Reject activation if gates fail. |
| D5.4 P2 Jobs | Job ID, source, snapshot, counters, manifest, elapsed time, error class. | View details, retry idempotently, revalidate, inspect quarantined records, download report. |
| D5.5 P2 Models | Version, artifact digest, evaluation metrics, baseline, status, scope, rollback pointer. | Register artifact, evaluate, compare, promote, disable forecast, rollback. Never auto-promote untested models. |
| D5.6 P2 Logs/settings | Role mapping, operational limits, config versions, audit logs and retention. | Search/filter/export authorised logs, adjust limits, review roles, update config. No unrestricted delete or arbitrary commands. |

## 4.7 Supporting pages and common control rules

Sources: source list, licence links, last retrieved, coverage notes and status. Methodology: observed vs estimated, mathematical rules, model card, test results and disclaimers. About: purpose, team, contact via repository issue and credits. Privacy: local storage, optional geolocation, third-party tiles, data retention and sharing. Admin sign-in (optional) uses Cognito or verified identity provider, session expiry and sign-out. Export modal shows type, time range, estimated size, fields, licence and confirmation.

All controls have clear labels, focus state, disabled reason, loading feedback and accessible names. Destructive admin actions require confirmation, while normal public filter changes do not. Use errors with actionable explanations: offline/retry, unsupported/select different area, stale/view historical, forecast missing/change time. No fake buttons, pretend loading, or hard-coded KPI cards. 

# 5. Data acquisition and readiness audit

## 5.1 Source candidates and constraints

| Source / link | Obtain and use | Verification and fallback |
|---|---|---|
| [CPCB via data.gov.in](https://data.gov.in/resource/real-time-air-quality-index-various-locations) | Primary recent-data candidate; API key, pagination, city/station, coordinates, observation timestamp, pollutant fields. | Confirm field meanings and units, actual update intervals, auth/quota, terms and source timestamp. Source may contain preliminary or abnormal values. Do not treat pollutant min/max/avg fields as instantaneous observations or a complete AQI history. |
| [OpenAQ v3](https://docs.openaq.org/) | Secondary source; locations, sensors, measurements, latest values. X-API-Key server-side. | Verify country/city geo coverage, sensor units, source license, time/aggregation. Latest endpoint alone can miss backfilled rows; retrieve incremental series with overlap and deduplication. |
| [XKDR archive](https://github.com/xKDR/Air-Quality-Database) | Historical hourly samples, station and parameter metadata; query API / monthly Parquet. | Inspect export dates and coverage via metadata. Historical archive is not a current feed. IST documented; raw values not independently validated for health use. Credit compilation and original providers. |
| [CPCB station catalogue](https://app.cpcbccr.com/ccr_docs/caaqms_list_All_India.pdf) and [TNPCB](https://www.tnpcb.gov.in/airquality.php) | Station location/identity reference and local coverage. | Station listed ≠ active. Verify coordinate accuracy against data provider and observation series; manual vs continuous network must be distinguished. |
| [Open-Meteo weather](https://open-meteo.com/) | Time-aligned wind speed/direction, temperature, humidity, precipitation, optional pressure; weather forecast covariates. | Check terms and free non-commercial limits, temporal and geographic grid, model/version, data issue time. Source outages may disable weather-dependent models only. |
| [Open-Meteo air quality](https://open-meteo.com/en/docs/air-quality-api) | Optional CAMS global regional context / baseline forecast. | India global model's native resolution roughly 45 km. Never use as proof of ground-level differences. Source/license/attribution shown. |
| [OpenStreetMap](https://www.openstreetmap.org/) / [OpenFreeMap](https://openfreemap.org/) | Basemap, roads, park/ground POIs, footprints and available building heights. | Verify regional tile coverage and style/provider terms, attribution, WebGL performance, actual building height semantics. |
| [Protomaps](https://protomaps.com/) / [Google Open Buildings](https://sites.research.google/open-buildings/) | Optional regional PMTiles or open footprint geometry. | Size, license and hosting/range requests; Google Open Buildings footprints are not automatically measured heights. Store only permitted derived assets. |

OpenAQ documents API keys, [rate limits](https://docs.openaq.org/using-the-api/rate-limits) (free general access currently 60/min and 2,000/hour), and [latest resource caveat](https://docs.openaq.org/resources/latest). Treat these as upper bounds, use lower configurable request budgets and respect Retry-After. No actual authenticated station response was tested in this document. Do not request paid access or make a new account automatically.

## 5.2 Initial city audit

Candidate order: Chennai, Delhi NCR, Mumbai, Pune, Hyderabad, Bengaluru, Kolkata; Coimbatore or another city may be added if audit passes. Which city launches depends on evidence, not hometown assumptions. Define a city polygon/bounds and data scope; large metros must not accidentally mix incompatible administrative regions. No requirement for all candidates to be active. For Chennai, use published station names as discovery hints only (e.g., Alandur, Velachery, Manali, Royapuram); identify actual provider IDs, coordinates and recent samples through discovery.

| Inventory fields | Test procedure |
|---|---|
| source_id, source_station_id, sensor_id, canonical_station_id | Retrieve station/sensor catalog; exact source ID match first; coordinate/name cross-check; flag duplicates for review. |
| city_id, state, coordinates, operator, station type | Validate WGS84 longitude/latitude order, bounds, coordinate plausibility, name/operator; avoid treating manual network as continuous. |
| parameter, native unit, averaging interval | Retrieve payload and documentation; resolve semantics before conversion. Reject ambiguous units or unknown averaging intervals from comparative processing. |
| first/last observed UTC, last retrieved UTC, cadence | Pull recent measurements, record original timezone, distinct intervals, age and retrieval delay; inspect overlap with provider status. |
| completeness / flagged / duplicate rates | Audit last 24h/7d/30d when available, historical 90d and 12m for modelling; expected bins only if cadence known. |
| coverage metrics | Compute station distribution and nearest eligible distance across representative activity locations; record city gaps. |
| permissions and quota | Save terms, attribution, key access, request and export policies, reasonable polling cadence, API errors. |

## 5.3 Audit procedure and go/no-go

1. Register source with enabled=false, documentation, operator, license, credentials reference and adapter version. Request a key manually where required. Test a small metadata request, then one bounded measurements request. Capture status code, redacted raw body, retrieval time and response checksum.
2. Build canonical city/station inventory from source data, not a hand-entered station array. Map identifiers using stable IDs; separate providers if linkage is uncertain.
3. Query candidate-city station list, PM2.5 and PM10 availability, latest observation and time series windows. Record missingness and observed cadence. Repeat calls at two different times (or longer where possible) to assess updates; a single successful request cannot prove continuous service.
4. Compute per-station readiness: eligible current; historical only; intermittent/stale; unknown; unavailable; unsupported schema/license. Record audit timestamp and reasons. Derive city capabilities: map only, recent station view, historical replay, station comparison, validated spatial, validated forecast.
5. Verify relevant city map extent, candidate areas and at least two monitoring locations for a meaningful contrast, including failure scenarios. A single-station city may display measurements but not claim differentiated ground estimates.
6. Save station_manifest.csv, source_register.json, city_readiness.json, raw redacted fixture, missingness report, retrieval log and spatial-validation report (if applicable). Do not commit keys or restricted raw data.

P0 go: one permitted provider yields real, timestamped, unit-labelled observations for a candidate city and station coordinates. Two qualifying candidate comparisons are not guaranteed; the system must demonstrate abstention as a valid result. If only historical data is accessible, release explicit historical replay with original dates and no live/forecast claim. If neither permitted current nor historical data is available, stop the environmental-data release and revise scope. P1 spatial/forecast uses separate quantitative gates in section 7.

## 5.4 Provider integration recipe (validate against the actual returned payload)

| Adapter | Request pattern and response mapping |
|---|---|
| OGD | On the official resource page, use the displayed API resource identifier and API sample; store base URL and resource ID in provider config. Send server-side key, bounded limit/offset and documented filters. Parse record list; resolve station/pollutant metadata, last_update and source min/max/average semantics from the actual documentation. Treat unknown units/averaging as unqualified evidence. Never assume feed average is a raw instant reading. |
| OpenAQ | Base https://api.openaq.org/v3; X-API-Key request header. Discover location resources for the chosen country/geo region using documented filters; query location/sensor metadata and location latest resource for recent values. For history retrieve relevant sensor measurement series over bounded datetime range with overlap, pagination and revision handling. Persist native location and sensor IDs, parameter units, datetime/period and provider attribution; verify exact field paths from sampled v3 JSON before writing parser. |
| XKDR | Base https://airquality.xkdr.org; bearer key from provider. GET /v1/meta for export timestamps/schema, /v1/stations for station IDs and coordinates, /v1/parameters for units, /v1/measurements with city/station, parameter, start/end, aggregation and format, or /v1/files for licensed bulk Parquet. Convert reported IST timestamps respecting documented interval semantics. Store data cutoff and use for historical replay/training, not a current feed. |
| Weather | Use provider's documented weather/forecast endpoint with configured grid point(s), variable list and range. Preserve timezone, model/grid resolution, issue time and target time; convert wind direction convention before arrow rendering. Do not fetch for each building or visitor. |

Adapter fixture design: record a small redacted response per provider and at least one malformed/empty/rate-limited response. Assert exact parsed fields against expected output. Include original sample date and source license. Keys are read from secure runtime configuration, never embedded into fetch code, fixture or frontend. Provider URL changes are reviewed/allowlisted, never editable by anonymous users.

# 6. Data engineering and storage contracts

## 6.1 Source adapters and ingestion

Use one interface for providers: discover(config), fetch(cursor, bounds, time_range), parse(raw), normalise(records), health(). Each adapter owns mapping from native fields to canonical fields. Keep raw responses immutable and separate from normalized records. Central fetch, not per visitor. EventBridge runs at a provider-permitted cadence; initial configurable example is hourly for an hourly source. Do not assume every source permits the same schedule.

Ingestion flow:
- Acquire per-source/job lease with expiry and conditional write; if active lease exists, exit or retry deliberately. Create deterministic run and batch IDs from scheduled window/source or replay token. Record start.
- Fetch with timeout and bounded pagination. Use checkpoint of last successful cursor, overlap lookback for late data, exponential backoff plus jitter on transient errors, Retry-After on throttles; 401/403 disable and alert instead of repeated requests. Validate source response structure and record counts.
- Put immutable raw object (content digest key) in S3 if license/storage eligibility allows. Redact credentials from headers, URLs and logs. Parse to candidate records; route invalid entries to quarantine with machine-readable reason and provenance.
- Normalize IDs, timestamp, unit and period; deduplicate; derive status flags; update historical and latest stores. Handle data corrections via revision policy. Update latest only if observation period is newer, or same id with approved newer source revision. Never write retrieval time as observation time.
- Build city snapshot manifest, counts, generated time and source freshness; atomically update active pointer only after all expected files/items for that snapshot exist. On partial failures keep previous coherent snapshot, expose degraded status and individual source age. Do not advance cursor past failed pages.
- Release lease and emit job status metrics. Replays must not duplicate observations or regress latest pointer.

## 6.2 Canonical schema (implementation contract)

| Entity | Required fields and semantics |
|---|---|
| City | city_id stable slug from registry; display_name, state, country, bbox_wgs84 [west,south,east,north], optional boundary GeoJSON URI, timezone IANA, enabled, capabilities, data_audit_version, updated_at. |
| Source | source_id, display_name, docs_url, license_id/url, attribution, allowed_operations, poll_interval_s, request_budget, adapter_version, enabled, credential_ref (private), last_health. |
| Station | station_id stable opaque canonical; city_id, provider/operator, name, latitude, longitude, type, coordinate_quality, measurements/capabilities, source_links, active status, version. |
| Sensor | sensor_id, station_id, source_id/native_sensor_id, parameter_id, native unit, averaging period, expected cadence, validity dates. |
| Parameter | parameter_id, name, canonical_unit, native conversions, expected averaging intervals, display precision, AQI standard support. |
| Observation | observation_id, source_id, sensor_id, station_id, parameter_id, value or null, unit, period_start_utc, period_end_utc, observed_at_utc (= documented representative time), retrieved_at_utc, original timestamp/unit/value, quality_flags, source_ref, revision, kind=observed, schema_version. |
| Weather | source, grid/station ref, coordinates/grid resolution, time period, issue_time if forecast, variable, value, unit, observed/forecast kind, quality flags. |
| Estimate / Forecast | estimate_id, city, target coordinate/grid/station, parameter, estimate, lower/upper or null, period, issued_at, model_version, validation_scope, source refs, coverage assessment, kind=estimated/forecast. |
| Quality / Coverage | snapshot_id, station/parameter or coverage_cell, expected_count, valid_count, missing_count nullable, flagged_count, data age and nearest qualifying distance, reason flags, policy version, time range. |
| Model manifest | model_id/version, artifact URI/checksum, parameter/horizon, scope, train/test dates, feature schema, metrics, uncertainty method, eligible policy, status, creation time. |
| Job run | run_id, source, window/cursor, start/end, status, fetched/normalized/rejected/writes, retry count, error_code, manifest version. |
| Decision response | request_id, city, as_of, data mode, status, ordered candidate summaries only if justified, evidence refs, exclusion reasons, algorithm/policy versions and disclaimer. |

Canonical unit per pollutant is configurable and explicit; typically particulate and gaseous mass concentration µg/m³, except CO often mg/m³. Convert exact mass units mathematically. Do not convert ppm/ppb to mass without documented molecular mass and applicable temperature/pressure convention. Keep original units. Distinguish instantaneous, rolling average, interval aggregate, manual samples and forecasts. UTC in storage/API, display local IANA timezone with offset and timezone label. Preserve original timestamps, especially XKDR IST. Store source attribution and data kind on every response.

Dedup identity: provider + stable sensor + pollutant + measurement period/aggregation + source record ID if available; compute deterministic hash for observation_id. If same logical record changes value, retain revision and audit old raw record, not two simultaneous samples in an average. Do not merge two providers claiming same station unless verified; use canonical station links to avoid double-weighting overlapping source measurements.

## 6.3 Validation and preprocessing rules

| Rule | Action |
|---|---|
| Schema missing mandatory fields | Reject to quarantine; issue INVALID_SCHEMA. |
| Coordinates invalid/outside declared city | Flag mismatch; never silently move station to city centre. |
| Sentinel string / NaN / null | Store null + MISSING; never zero-fill. |
| Negative concentration / impossible timestamp | Reject or quarantine; keep raw for review. |
| High plausible pollution | Flag SUSPECT_OUTLIER using source limits/context; do not automatically erase extreme events. |
| Unit or period unknown | Keep raw but exclude from comparison; UNKNOWN_UNIT or UNKNOWN_PERIOD. |
| Future observation beyond configured clock skew | Flag FUTURE_TIMESTAMP and exclude; do not confuse forecast timestamp. |
| Duplicate or late revision | Idempotent update; retain correction provenance, do not regress latest. |
| Known provider invalid quality flag | Exclude from analytical/decision dataset; retain flag. |
| Incomplete expected intervals | Mark gap; calculate completeness over known eligible bins only. |
| Cross-source conflict | Show disagreement, avoid averaging noncomparable measures; investigate and exclude if policy dictates. |

Completeness = distinct eligible bins / expected bins for chosen period and verified reporting cadence. Track valid, flagged and total separately; do not produce a fabricated percentage when cadence or station activation period is unknown. Freshness = as_of_utc minus observation period end; separate source retrieval age. Derive status per pollutant at request/snapshot time from configured freshness tolerance and data quality, not from a permanently stored age number.

Preprocessing local: Polars scan_parquet / scan_csv, lazy filter by city/station/parameter/date, cast and validate, group/deduplicate, chronological sort, as-of join weather with maximum permitted age and known forecast issue time, generate missingness reports, write partitioned Parquet. DuckDB queries archive and benchmarks; use Arrow or Parquet as exchange. Feature generation happens after split boundaries and uses only information available at prediction issue time. Avoid leakage through centered rolling windows, future weather observations, interpolation from future readings or target-station values in holdout.

Optional Rust: profile representative batches with Python Polars first; measure wall time, CPU, peak RSS and output hash. If necessary implement Rust CLI using Polars/Serde/Rayon for bounded parsing or spatial computations, preserving schema and golden fixtures. CLI reads input path/config and writes manifest + Parquet, invoked from local ETL; no requirement to compile Rust Lambda. Compare identical results, handle process exit and version compatibility; choose only if measurable benefit exceeds integration time.

## 6.4 Physical storage (AWS and local)

| Storage | Key / organization and purpose |
|---|---|
| DynamoDB CityRegistry | PK city_id. Source registry private in separate table/config; city public projection excludes secrets. Geometry pointer and feature flags. |
| DynamoDB Stations | PK station_id; GSI city_id + station_id for city catalog queries. Sensor metadata as compact items or separate sensor table; do not exceed item size. |
| DynamoDB Latest | PK CITY#city_id#PARAM#parameter_id, SK STATION#station_id#SENSOR#sensor_id; values, times, snapshot/ref/quality. Conditional update by observation end/revision; paginate queries. Deduplicate canonical stations in service. |
| DynamoDB History (optional compact recent cache) | PK SENSOR#sensor_id#MONTH#YYYY-MM, SK UTC period_end#aggregation#observation_id. Query bounded range; older history served from precomputed allowed aggregates. |
| DynamoDB Manifests / Jobs | PK snapshot/job/lease ID with status, cursors and active-pointer items; conditional writes for leases and publication. Use TTL only for disposable leases/cache, not correctness-critical deletion. |
| S3 raw | raw/source_id/yyyy/mm/dd/run_id/digest.json.gz, immutable under policy. |
| S3 cleaned/features | clean/city_id/parameter_id/year/month/part.parquet ; features/model_scope/version/partition.parquet. |
| S3 public derived | snapshots/city_id/snapshot_id/manifest.json + station/series/coverage JSON chunks; forecasts/model_version/issue_time/...; geometry/city/version/... . Serve only licensed projection, not raw bucket. |
| S3 models/reports | private models/version/artifact + checksum + validation manifest; audit and quality reports; export only authorized summaries. |
| Local equivalents | Same repository contracts using filesystem JSON/Parquet and in-memory or JSON adapters; inject repository implementations. Never connect local tests to production by default. |

P0 may omit History table and use precomputed historical series files. Keep browser/API reads small and city/parameter bounded; use query/index rather than full table scans or unbounded S3 reads per request. Cap record count and query duration. If coherent snapshot publishing is used for public reads, pointer changes only after candidate artifacts validated; Latest table is staging/current per-record cache and cannot be presented as a coherent snapshot without version/time disclosure.

# 7. Scientific decision engine and machine learning

## 7.1 Distinguish data types

Observed = actual reported reading at station and documented interval. Estimated = modelled spatial value with validation scope and uncertainty. Forecast = future prediction issued at a prior timestamp. Simulation = hypothetical scenario, never included in evidence rankings. Replay = original history presented as historical using historical as_of, never called live. Regional model context remains separate from station/ground predictions.

## 7.2 Observation eligibility engine (P0)

For candidate point x, pollutant p and target interval t: discover known sensors; compute great-circle distance in km from validated coordinates (Haversine or existing geo library); reconcile measurement interval/unit/pollutant. Filter observations by quality, freshness as-of, distance limit and applicable measurement period. Use only available observations at decision time. Exclusion reasons are returned even when no candidate qualifies.

Configuration fields per city + pollutant + data mode: max_distance_km, max_age_s, min_distinct_stations, min_coverage, min_effect, require_same_period, freshness_policy_version, model_validation_scope and fallback policy. Numerical limits must be calibrated from historic holdouts or conservatively approved for evidence filtering; no universal distance threshold proves representativeness. When no validated policy exists, default to showing actual observations and abstain from estimated-ground ranking. Fixture limits may be set in tests but must be explicitly non-production.

Haversine: Δlat, Δlon in radians; a = sin²(Δlat/2) + cos(lat1)cos(lat2)sin²(Δlon/2); distance = 2R asin(sqrt(a)). Use a documented earth radius or library; clamp floating-point a to [0,1]. Distinct stations, not multiple sensors of same station, count toward coverage. Show closest station coordinates and distance; never infer station placement from user point.

## 7.3 Spatial estimation (P1)

Start with a nearest-station baseline and distance-only IDW; compare an age-aware weighting baseline. Proposed weighting: w_i = q_i exp(-d_i/L) exp(-age_i/T), estimate = Σ(w_i c_i)/Σw_i, after eligibility gating. q_i is a documented quality weight, not a probability. L/T derived from training only and evaluated in station holdout; zero/near-zero weight sum → abstain. An exact colocated station reading remains observed, not interpolated. Account for same-provider/same-station duplication. Report nearest distance, number of distinct contributing stations, time range, concentration spread and model scope. Avoid drawing a full heatmap when evidence is absent.

P1 alternatives: regression with station and meteorological covariates, gradient boosted trees, regression kriging (PyKrige). Start with simple model; use advanced only if out-of-sample evidence improves performance. Land-use/road/building features are optional and may not be available. Do not treat visualization resolution or H3 cell size as validated physical resolution. No street-scale assertion. Mask unsupported cells and show uncertainty pattern. Geostatistical prediction outside coverage zone should abstain.

## 7.4 Temporal forecast (P1) and local training

Target: PM2.5 and PM10 separately (other pollutants only if validated). Predict concentration at station or validated zone at explicit horizons (initial experimental 1–6h, configured per model). Candidate features: prior measurements at lag intervals; prior rolling mean/std; missing flags; hour/day/month encoded cyclically; weather forecast features available at issue time; station coordinates and metadata where relevant. Define target shift per horizon. All historical queries use known timestamps and units. Training artifact includes feature order, dtypes, transformation/version, target/units, scope, issue convention, missing handling and SHA-256 hash.

Baselines: persistence = latest valid value; seasonal naive = same time from prior comparable day when available. Train XGBoost regression on local CPU/GPU where helpful; use quantile XGBoost or conformal residual intervals calibrated on separate chronological data. Prediction interval is for concentration, not probability a ground is safe. Use quantile crossing checks and correct/order intervals only with documented method; clip impossible negative outputs (report impact). Model depends on input flags; unsupported station/horizon/time/weather → abstain or clearly labelled validated baseline.

Validation protocol:
- Define outer chronological train/validation/test ranges before tuning. For generalization across locations, hold out entire stations (and if claiming city transfer, cities) from training and spatial neighbor-feature construction. Avoid random-row split.
- For each held-out station/time, simulate realistic missingness and delay using only observations available at that historical as_of; compare with actual withheld reading at matching interval. Avoid feeding target station readings to spatial estimator. Temporal persistence forecast may use station's valid past for that distinct experiment; never future observations.
- Evaluate MAE, RMSE, signed bias, interval coverage, interval width, abstention rate, error by station/horizon/season/coverage, baseline error on same eligible set, high concentration episodes and missingness. Report denominator and N; avoid cherry-picking.
- Proposed release targets to ratify before training: no degradation against relevant baseline on common held-out test cases (MAE), meaningful improvement where claimed, nominal 90% interval evaluated against observed coverage with sample count and calibration tolerance determined before test, bounded prediction availability and no unsupported geography. If insufficient samples or unreliable intervals, do not release model; retain observations-only comparison. Absolute MAE and eligibility limits must be set from domain needs, not invented here.
- Run deterministic golden fixture test locally and in Lambda artifact processing; promote only via manifest after reviewing validation. Version model and policy independently. Record validation report including failure cases. No online training per user request. P1 batch inference on local job or lightweight scheduled cloud task after package/credit evaluation.

## 7.5 AQI calculation boundary

Do not label PM2.5 concentration as AQI. CPCB's [AQI calculation methodology](https://www.cpcb.nic.in/displaypdf.php?id=bmF0aW9uYWwtYWlyLXF1YWxpdHktaW5kZXgvSG93X0FRSV9DYWxjdWxhdGVkLnBkZg%3D%3D#page=1) defines sub-indices using specified averages (typically 24h; CO and ozone use 8h), required data sufficiency, and highest sub-index as overall AQI; overall requires at least three qualifying pollutants including particulate matter. Use verified official pollutant-specific breakpoints, averaging window, rounding and valid-hour rules (including stated minimum data requirements) in versioned configuration only after checking full official methodology. Sub-index interpolation inside breakpoint bracket: (I_hi-I_lo)/(C_hi-C_lo)*(C-C_lo)+I_lo. Boundary/rounding tests required for each supported pollutant. Don't extrapolate beyond official rules. If official reported AQI available, show as reported with source, standard and time. Otherwise P0 display individual measured concentrations; if requirements for AQI aren't met, show unavailable, not fabricated city AQI. Never average station AQIs into a city AQI without documented method.

## 7.6 Decision engine contract

Decision status enum: supported_relative_comparison, indistinguishable, insufficient_evidence, observation_comparison_only, unsupported_time_window, provider_unavailable, invalid_request. Status must be derived from inputs and policy. Prefer pollutant-specific window statistic over combining incomparable indices. If future, require forecasts covering complete window, eligible scope and issue-time currency. For historical use replay as_of. If immediate, evaluate recent comparable observed values; don't present them as a forecast covering future hours. Time window with gaps/mixed comparability → insufficient or current-only observation view.

Algorithm pseudocode:
~~~text
validate request and capability
resolve target intervals and compatible pollutant/unit
for each candidate:
    gather and filter observations using policy at as_of
    attach evidence and exclusions
    if validated spatial/forecast model supports interval:
        calculate or load estimate and validated interval
    else:
        retain station observations only
if future and no eligible complete forecast: unsupported_time_window
if missing comparable evidence for any candidate: insufficient_evidence
if no eligible ground-level model: observation_comparison_only
if intervals unavailable or overlap beyond pre-defined ranking rule:
    indistinguishable
if comparable bounds support a meaningful difference:
    supported_relative_comparison
return status, supporting evidence, excluded evidence, reasons, versions
~~~
A conservative proposed pairwise rule compares uncertainty bounds plus pre-registered minimum meaningful difference, e.g. upper(A) + margin < lower(B) for a lower concentration preference. This is not a proof of causal effect or individual safety. For >2 candidates report pairwise dominance/ties or no total ranking rather than forced ordering. Do not mix different pollutants into an unexplained compound score. Output may include "earlier/later window has lower modelled concentration with stated uncertainty" only if all applicable evidence gates pass. Official warnings and health guidance links are separate; no green safe badge. Decision trace lists policy inputs, measured period, data kind, selected/excluded station identifiers and reasons; use deterministic templates instead of LLM claims. User can inspect evidence and choose whether to act.

# 8. Geospatial rendering and visualisation

## 8.1 Map engine

Use [MapLibre GL JS](https://maplibre.org/maplibre-gl-js/docs/examples/display-buildings-in-3d/) building extrusion example and OpenFreeMap style; verify exact version and source-layer names from active style. Use existing map camera/navigation controls and data-driven styling. React owns map lifecycle in a single shared viewport instance; map source IDs stable per layer, update GeoJSON or tile data on selection, dispose event listeners and map on route teardown. Do not rebuild map on every render. 2D sets pitch=0, hides extrusions; 3D uses configurable camera tilt. Use native attribution control. Add deck.gl MapboxOverlay using [documented integration](https://deck.gl/docs/api-reference/mapbox/mapbox-overlay) only when large analytical layers need it; verify WebGL2, context/depth support and fallback. Three.js custom layer uses map projection and camera synchronization; optional particles visualise wind vectors schematically and are labelled simulation, not pollution physics. No Leaflet/Cesium/Google Earth runtime required.

## 8.2 Geometry, data layers and performance

GeoJSON uses WGS84 [longitude,latitude]. Distances use geodesic computation; do not subtract degrees as km. City camera bbox and default view derive from config/catalog. Buildings with known height and units extrude appropriately; unknown height omit or use visually labelled approximation mode. Roads, coastline, water and greenery from licensed map tiles. No photorealistic claim or manually constructed landmark geometry.

Layer order: basemap, terrain/geometry, coverage pattern, estimated regional/validated spatial layer, roads/labels, stations/candidates, user controls. Point markers encode measured pollutant with accessible legend; stale/unknown state uses outline/pattern, not a red/green safety promise. For regional forecast show native resolution; do not artificially smooth into high-resolution detail. Time-dependent data fetch uses abort/cancel on filter change; invalidate only affected sources and avoid per-frame API calls.

Use vector tile streaming, viewport-bounded sources, marker clustering, level-of-detail, lazy route imports, throttled camera events, cap device pixel ratio, reduce animations on low-power/reduced-motion devices. Do not batch entire country building data into browser. If provider becomes unavailable, show station list/search and optionally cached permitted basemap. Optional PMTiles regional archive requires correct CORS and HTTP Range support, versioned artifacts, license and storage/egress quota verification.

# 9. Backend interfaces and API contracts

Use JSON/HTTPS, version /api/v1. API Gateway HTTP API routes to Python Lambda handlers; small functions share domain services, schema validators and injected repositories. Pydantic or equivalent validates request and response. Heavy data manipulations happen locally or scheduled, not in synchronous comparison Lambda. Set CORS to deployed site and configured local development origins; GET and POST only as needed. OpenAPI generated or checked in and validated in CI. JSON numeric values are numbers or null, never NaN or an empty string. Timestamps ISO-8601 UTC; geographic coordinates WGS84. Public API never includes internal secret references or raw provider auth data.

## 9.1 Endpoints

| Method and route | Parameters / body | Outcome / priority |
|---|---|---|
| GET /health | none | Public service status, schema version, published snapshot age; no internals. P0 |
| GET /cities | query, enabled, cursor | verified city registry public projection, capabilities, bounds, audit time. P0 |
| GET /cities/{city_id} | valid city ID | city config, available parameters/periods and feature flags. P0 |
| GET /parameters | city_id optional | dynamic parameter/unit/averaging/AQI policy catalogue. P0 |
| GET /stations | city_id required, parameter_id, bbox, status, limit, cursor | station metadata and current data availability; paginated. P0 |
| GET /stations/{id} | as_of optional | metadata, source and latest eligible observation by sensor/parameter. P0 |
| GET /observations/latest | city_id, parameter_id, optional station_id | latest snapshot and individual station observations; original timestamp. P0 |
| GET /observations/history | station_id, parameter_id, from/to, aggregation, cursor, limit | time series + missingness, count, units, provenance. P1; P0 bounded replay sample. |
| GET /snapshots/{city_id} | as_of optional | manifest ID, snapshot time, source completeness, public derived URLs if appropriate. P0 |
| POST /compare | candidate list, mode, interval, city_id, parameter, activity/duration | evidence cards + decision status and trace; transient no storage. P0 |
| GET /coverage | city_id, parameter, as_of, bbox, grid_resolution | supported cells + nearest-distance/quality; capabilities and limits. P1 |
| GET /quality | city_id, parameter, from/to, station_id, cursor | readiness, valid/missing counts and states. P1 |
| GET /forecast | city_id, station_id or supported grid_id, parameter, issue_time, horizon | forecast + intervals, model scope and metadata. P1 |
| GET /models | city_id, parameter | public model cards, evaluations and active status, no private artifacts. P1 |
| GET /weather | city_id, from/to | source/time/grid and available variables. P1 |
| GET /sources | none or source_id | public license links/attribution, audit timestamp. P0 |
| GET /places | city_id, q, optional bbox | P1 search from licensed local POI/station catalog. P0 map pin and city/station search. |
| POST /exports | filters, format | permitted bounded CSV or short-lived export descriptor, otherwise disabled. P1 |

No public arbitrary URL fetch or proxy. Bboxes/date ranges/limits bounded by server config. Cursor opaque/validated and tied to query; no SQL interpolation or user-supplied Dynamo expressions. No unpaginated all-station endpoint. If historical partition not available return explicit state. Query maximum duration/configurable point count set after load test. Capability flags control frontend visibility, but backend always enforces them.

## 9.2 Request/response example (synthetic test fixture)

Example only; IDs, coordinates, times and values are test fixtures, not production data. Values illustrate insufficient evidence. Frontend must fetch selectable parameters/cities dynamically.

~~~json
{
  "city_id": "fixture-city",
  "parameter_id": "pm25",
  "mode": "historical",
  "as_of": "2026-12-19T03:30:00Z",
  "window": {
    "start": "2026-12-19T03:00:00Z",
    "end": "2026-12-19T03:30:00Z",
    "duration_minutes": 30
  },
  "activity": "cricket",
  "candidates": [
    {"id": "a", "label": "Ground A", "lat": 13.01, "lon": 80.21},
    {"id": "b", "label": "Ground B", "lat": 13.08, "lon": 80.31}
  ]
}
~~~

Response sketch (actual OpenAPI schema must include all required types/nullability):

~~~json
{
  "request_id": "fixture-run",
  "snapshot_id": "fixture-snapshot",
  "mode": "historical",
  "status": "insufficient_evidence",
  "parameter_id": "pm25",
  "unit": "ug/m3",
  "as_of": "2026-12-19T03:30:00Z",
  "policy_version": "fixture-policy",
  "model_version": null,
  "recommendation": null,
  "candidates": [
    {
      "id": "a",
      "estimate": null,
      "interval": null,
      "evidence_status": "observation_only",
      "observations": [{
        "station_id": "fixture-station-a",
        "kind": "observed",
        "value": 42,
        "period_start": "2026-12-19T03:00:00Z",
        "period_end": "2026-12-19T03:18:00Z",
        "distance_km": 0.8,
        "age_seconds": 720,
        "source_id": "fixture-source",
        "flags": []
      }],
      "reasons": ["NO_VALIDATED_GROUND_ESTIMATE"]
    },
    {
      "id": "b",
      "estimate": null,
      "interval": null,
      "evidence_status": "insufficient",
      "observations": [{
        "station_id": "fixture-station-b",
        "kind": "observed",
        "value": 25,
        "period_start": "2026-12-19T00:00:00Z",
        "period_end": "2026-12-19T00:30:00Z",
        "distance_km": 7.5,
        "age_seconds": 10800,
        "source_id": "fixture-source",
        "flags": ["STALE", "DISTANT"]
      }],
      "reasons": ["NO_QUALIFYING_OBSERVATIONS"]
    }
  ],
  "reasons": ["COMPARISON_NOT_SUPPORTED"],
  "disclaimer": "Station readings do not establish ground-level safety."
}
~~~

For real mode, as_of on latest is set by server time and snapshot provenance; historical requires valid historical date. Future forecasts require explicit issue time and target interval. Response supports evidence source references via source catalogue; each observation also has retrieval time and logical observation ID in full schema; simplified fixture intentionally omits these for readability. API clients must not infer future or missing data from this sample.

## 9.3 Errors and caching

| HTTP | Usage |
|---|---|
| 200 | Valid query, even if insufficient evidence; decision status explains absence. |
| 400/422 | Invalid fields, incompatible period/parameter or invalid bounds. |
| 401/403 | Auth/authorization denied for protected routes. |
| 404 | Unknown city/station; known city without data returns appropriate 200 state. |
| 429 | Request budget exceeded; retry with backoff where permitted. |
| 503 | No usable application snapshot/service unavailable; include retry guidance and safe timestamp if cached. |

Error envelope: error_code, safe message, request_id, retryable, field_errors when applicable. Do not echo credential-bearing URLs or stack traces. 200 responses include generated_at, snapshot_id, source statuses, data mode and schema version; numeric fields nullable. Idempotency for admin mutations, not necessary for read-only comparator. Public latest GET can use Cache-Control and ETag tied to snapshot; browser never relabels stale cached data as fresh. Historical immutable assets cache longer. Transient POST compare not stored in shared cache; prevent exact user coordinates in request logs. Debounce user search, cap pagination and reject arbitrary queries. Provide timeouts and abort stale frontend requests.

Admin API (P2) separate authenticated namespace /admin/v1: GET /jobs, POST /jobs/{source_id}/run, POST /jobs/{id}/retry, POST/PATCH /sources, POST/PATCH /cities, POST /cities/{id}/validate, POST /models/{id}/evaluate, POST /models/{id}/promote, POST /models/{id}/rollback. Use allowlisted body schemas, server authz, job records and action confirmation; never accept shell commands, arbitrary URLs or secrets in logs. If admin service not deployed, routes absent, not exposed.

# 10. Frontend implementation

## 10.1 Stack and module boundaries

Use React TypeScript, Vite, React Router, Tailwind and shadcn/ui components, Lucide icons, TanStack Query for server state, Zustand or React context for shared UI state, ECharts for charts, MapLibre GL JS, optional deck.gl/Three.js. Reuse existing docs and pin compatible versions in lockfile; test import/build in actual browser. Use Vitest and React Testing Library for UI; Playwright for user journeys. No application-specific numerical observations embedded in production JS bundles. Test fixture mode separate and visually prominent; not a hidden default.

Component structure:
- AppShell (navigation, global filters, source status, theme, error boundary); CitySelector; ParameterSelector; ModeSwitch; SourceStatus; ProvenanceLink; TimestampLabel.
- MapViewport, MapControls, LayerManager, StationMarker/Cluster, CandidateMarker, StationDetailPanel, MapLegend, MapFallbackList.
- Filters, DateRangePicker, TimeSlider, MetricCard, ChartWithTable, ObservationTable, ComparisonCard, EvidenceList, DecisionStatus, UncertaintyBand, MissingnessGrid, CoverageLayer, ExportDialog.
- AuthGuard (P2), AdminJobList, SourceForm, CityForm, ModelRegistry, ConfirmationDialog.
- LoadingSkeleton, EmptyState, ErrorState, PermissionDenied, UnsupportedFeature, StaleDataBanner, OfflineStatus; shared report issue link.
- pages /explore, /analytics, /planner, /reliability, /admin, supporting help pages. Public pages share query cache and city selection.

## 10.2 State and configuration

City, pollutant, mode, date range, selected station, layer visibility and map camera are UI state. Data, station status, model performance and capabilities are fetched server state; do not duplicate as static Zustand defaults. URL encodes non-sensitive city/parameter/time filters and optional explicit user-generated share identifiers. Geolocation permission is opt-in; no automatic tracking; keep local point in memory and only send when comparison is requested. Theme local storage only. When user changes city, reset incompatible selected station/parameter/time, derive valid replacements from capabilities, cancel in-flight queries and fit new bounds. Map layers independent of data source retrieval; changing map camera does not trigger per-tile pollution calls.

Public configuration: VITE_API_BASE_URL, VITE_MAP_STYLE_URL, public app mode, schema compatibility, public documentation/attribution; no keys. Backend config: region/stack environment, table/bucket names, provider enable flags and secret references, provider-specific polling/quota, date range and response limits, city registry and policy versions, model scope/version, allowed origins, log retention, budget control flags. Config schema validated on startup; missing required config fails clearly; no default fabricated data. Store config templates and fields, deploy actual values through SAM parameters or approved registry; secrets through secure deployment mechanism. Production cannot enable fixture mode accidentally.

### Configuration template (illustrative; not production defaults)

This skeleton represents discovery output and health policy structure. null values must produce capabilities disabled until audited. Registry values are filled by audit/import and validated by schemas; no dummy station IDs in operational code. Configure test policy separately with explicit fixture-only thresholds.

~~~json
{
  "city_id": null,
  "display_name": null,
  "bbox_wgs84": null,
  "timezone": "Asia/Kolkata",
  "enabled": false,
  "sources": [],
  "capabilities": {
    "station_view": false,
    "history": false,
    "spatial_estimates": false,
    "forecast": false,
    "export": false
  },
  "policy": {
    "version": null,
    "max_distance_km": null,
    "max_age_seconds": null,
    "min_distinct_stations": null,
    "min_coverage": null,
    "min_effect": null
  }
}
~~~

A city record cannot activate station_view until necessary registry fields/source samples pass audit; estimation/forecast flags require independent validation. Configuration updates are schema-checked, versioned and reflected in clients via catalogue cache invalidation. Never provide a universal fallback threshold that silently enables a decision engine.

## 10.3 Visual and UX specification

Dark navy base, teal interaction accents and light mode; pollution colours reflect applicable concentration scale or AQI standard with text and units, not generic safety. Grey/pattern for stale/unknown/insufficient; forecast hatching, solid observed point, dashed estimated line, translucent validated prediction interval. Accessible contrasts, especially legend labels. Responsive desktop map with left navigation and right details drawer, mobile map or station list with bottom navigation; analytics charts scroll within view and have keyboard/tabular data.

All controls provide hover/focus/keyboard/ARIA states and visible active selection. Numeric formatting respects unit precision and source precision. Show timestamps in local timezone with original date and age; recompute age from observed timestamps when time changes. Do not animate fake real-time values. Data update indicator shows last successful ingest and observation time separately. Route-level errors remain recoverable; map context loss triggers fallback. Screen-reader summary gives same meaningful comparison as graphical layer.

## 10.4 Reuse and dependency strategy

| Need | Use existing module | Avoid |
|---|---|---|
| City map / building extrusions | MapLibre native controls, OpenFreeMap | Custom WebGL city engine, Google Earth scraping |
| Analytics | ECharts series/zoom/legend/export; accessible table | Hand-built chart library |
| Spatial indexes / distances | Turf.js for client convenience, backend geodesic library, H3 when validated | Incorrect planar degree math |
| Dataframes and Parquet | Python Polars, DuckDB, Arrow | Custom CSV/Parquet parser |
| ML / metrics | XGBoost, scikit-learn, SciPy; PyKrige/MAPIE optional | Training deep networks or own ML framework |
| Schemas, testing | Pydantic, pytest, Vitest, Playwright, OpenAPI | Hand-rolled validators everywhere |
| AWS orchestration | AWS SAM and boto3 | Kubernetes, permanent compute, bespoke deploy platform |
| Search | local licensed city/station/POI catalog + manual map pin | Unapproved bulk public geocoder/autocomplete |

Before adding any dependency, verify licence, maintenance, bundle/runtime compatibility, size and security. Pin versions with lockfiles, include third-party acknowledgements. Use one map engine initially, no extra libraries solely to impress judges.

# 11. AWS architecture and credit protection

## 11.1 Plan constraints and target topology

[AWS Free Plan supported services](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html) and [account plan details](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) are authoritative starting points. Available service features vary by account and region. New-plan credits are conditional; free accounts have a limited duration or credit exhaustion, and expiry can remove access to resources. Do not assume $200 already available or upgrade to Paid Plan. Verify account type, remaining balance, expiry, region, service creation permissions and quotas using console before deployment. No user credentials were inspected. Budget alert is not guaranteed hard cap.

Normal topology: source APIs → EventBridge scheduled event → Ingest Lambda → private S3 raw + normalized artifacts / DynamoDB → derived snapshot manifest → read-only API Gateway + API Lambda → Amplify-hosted Vite frontend → browser MapLibre vector tiles. Local Python/Polars/XGBoost generates cleaned history, validated forecasts and artifacts → approved S3/model manifest. CloudWatch observes runs. IAM isolates roles. The browser never uses provider secret keys. Separate network calls to map tiles disclose standard network metadata to map provider; document this. No VPC/NAT by default; Lambda outbound HTTP for permitted public APIs. No public raw bucket. Use S3/private access through API or approved derived-public delivery configuration.

| Service | Required responsibility / settings |
|---|---|
| Lambda | Two functions initially: ingest and public query/compare; processing split only if needed. Supported Python runtime chosen at deploy, explicit timeout/memory, bounded reserved concurrency if eligible, no long ML training. |
| EventBridge Scheduler or scheduled rule | Trigger ingestion with source config; cadence <= provider permitted budget. Disable when project idle. Manual trigger fallback if inaccessible. |
| DynamoDB | On-demand or appropriate available capacity; bounded queries, conditional updates, least IAM scope; no expensive scans. |
| API Gateway HTTP API | GET and POST routes; stage limits/throttle, CORS, HTTPS; protect admin separately. |
| S3 | Private encrypted raw/derived/model storage, block public access; lifecycle retention based on license/credits. Serve only authorized small derived assets via approved access. |
| Amplify Hosting | Vite build output dist, configurable API URL, SPA fallback, HTTPS. No public secret variables. If not eligible, use another permitted static host or local frontend plus actual AWS backend. |
| CloudWatch | Function duration/errors, ingestion counts, freshness, request errors, credits/usage links and limited log retention. |
| IAM | Separate ingestion write role and API read role; admin operator via IAM. Use least privilege and no long-lived broad keys. |
| AWS Budgets / Billing | Check actual credits and expiry daily during event. Configure alerts and conservative application limits; stop scheduled ingestion near budget thresholds. |

Logical data paths (all resources configurable):

~~~text
Public sources -> EventBridge -> Ingest Lambda
                    |-> private S3 raw / clean archives
                    |-> DynamoDB station and latest records
                              |-> published snapshot manifest
Local training -> validated artifacts -> S3 / manifest
Public request -> API Gateway -> Read/Compare Lambda
                              |-> DynamoDB / approved snapshots
Amplify web app <- HTTPS JSON API
               <- licensed vector tiles (browser)
CloudWatch <- scheduled and API function logs
~~~

Optional CloudFront only if serving self-hosted licensed assets and available; Amplify hosting already handles frontend delivery. Avoid RDS/PostGIS, EC2, ECS/Fargate, SageMaker endpoints, Bedrock, OpenSearch, Kinesis, NAT, dedicated always-on processes and paid maps for initial scope. Model training locally. SAM local supports Lambda event testing; [SAM local start-api](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-local-start-api.html) is fallback allowed by event if cloud feature access fails. Do not label local emulation as cloud deployment.

## 11.2 Eligibility and fallback matrix

| Gate | If unavailable |
|---|---|
| Scheduled EventBridge | Manually invoke ingestion Lambda/approved scheduled local script, show update mode explicitly. |
| Lambda/API Gateway | SAM local with local repository adapters; demonstrate actual SAM execution and disclose no public cloud endpoint. |
| DynamoDB | S3/published JSON snapshots or local repository adapter for demo; no simulated cloud persistence claims. |
| S3 | Use bounded DynamoDB data / local permitted fixtures; reduce history and assets. |
| Amplify | Use eligible static host with CORS or local frontend; prove AWS compute elsewhere. Do not buy subscription. |
| CloudWatch | Local structured logs and run reports where cloud monitoring absent. |
| Cognito/admin auth | Keep custom administration undeployed; IAM CLI/console only. |
| Provider key | Alternate permitted source; historic replay if eligible; no fake live feed. |

## 11.3 Example workload budget (planning assumptions)

Assume 1 source job / hour, 24/day × 30 = 720 scheduled ingestions/month. With two independently scheduled sources, 1,440 invocations before retries. Assume 1,000 public visits/day × 5 API calls × 30 = 150,000 requests/month. At 0.5 MB transferred per visit from application APIs, 30,000 visits ≈ 15 GB application payload/month (not map tiles loaded from provider). These are illustrative, not expected traffic or cost. Actual cost depends on region, requests, GB-seconds, DynamoDB R/W sizes, S3 operations/storage/egress, hosting build minutes and logs; calculate using AWS pricing and observed usage. No promise of $0.

Set environment-specific configurable caps: polling interval; max request pages, retry count/time; max city/stations per request; max date range; API rate limits, per-request timeout and concurrency; data retention days (only after license and scientific needs approved); export bytes; browser cache times. Daily review billing alerts and activity. If credit balance falls under team-defined reserve, disable schedule, disable new heavy exports, serve last permitted snapshot with stale label or shut down; export project data and artifacts before account expiration. Never turn on paid plan or external paid API without explicit user approval.

# 12. Repository, local setup and deployment

## 12.1 Monorepo blueprint

The following is target layout, not currently generated code. Paths may be chosen by the team but contracts and separation should remain.

~~~text
clear-air-window/
  README.md
  LICENSE
  THIRD_PARTY_NOTICES.md
  .gitignore
  .env.example
  docs/
    prd.md
    architecture.md
    openapi.yaml
    methodology.md
    threat-model.md
    runbook.md
    model-cards/
    source-register/
  config/
    schemas/
    cities/
    providers/
    parameters/
    policies/
    environments/
  frontend/
    package.json
    package-lock.json
    src/
      app/ routes/ components/ features/
      api/ hooks/ state/ maps/ charts/ types/
    tests/
  backend/
    requirements.txt
    src/
      handlers/ adapters/ repositories/ schemas/
      domain/ decisions/ ingestion/ security/
    tests/
  data_engine/
    pyproject.toml
    adapters/ audit/ normalise/ features/
    validation/ publish/ optional_rust/
  ml/
    pyproject.toml
    baseline/ training/ evaluation/ inference/
    tests/ manifests/
  infra/
    template.yaml
    samconfig.example.toml
    scripts/
  tests/
    fixtures/ contracts/ integration/ e2e/
  research/
    README.md
    station-audits/ evaluation-reports/
  scripts/
    bootstrap/ audit/ replay/ seed/ deploy/ teardown/
  .github/workflows/
    ci.yml
~~~

Define ports for city registry, station repository, observation repository, snapshot store, provider adapter, policy registry and model repository. Implement filesystem/local adapters for test, AWS adapters for deploy. Core domain package is pure and testable without networking. Frontend cannot depend on raw source schemas.

## 12.2 Setup sequence (implementation recipe)

1. Install supported Node LTS, Python 3.x matching chosen Lambda runtime (verify account), Git, AWS CLI, SAM CLI and Docker-compatible local runtime as needed. Optional Rust toolchain only for profiling path. Configure local environment and use version lockfiles. Work in a new repo with authentic event-time commits.
2. Initialize Vite React TypeScript, router/query/UI/map/chart modules; build minimal shell from section 4. Add public config schema and local API proxy. Use fake data only inside tests or explicitly named fixture replay.
3. Create Python virtual environment, dependency files, Pydantic records and provider interfaces; define local filesystem stores. Implement fixture parser, tests and real metadata audit. Add canonical observation conversion and quarantine. Do not proceed to city model until real permitted data sample and original source information exist.
4. Implement city/station catalogue endpoints, latest snapshot and comparator pure function, then connect frontend. Use browser/manual map pins and station search. One vertical slice before charts. Validate timeline and API against sample response.
5. Add SAM template: parameters for stage, allowed origin, config, bucket/table names generated by stack, provider settings/secrets; DynamoDB tables/indexes, Lambda roles/functions, HTTP API permissions/routes, scheduled trigger, output endpoint, CloudWatch retention. No embedded credentials or account IDs.
6. Test locally with dedicated env vars and fixture/local repository mode. Build native libraries in compatible runtime/container if necessary; keep Polars/ML out of lightweight Lambda bundle when not needed. Check binary architecture, package size and execution limits before adding dependencies.
7. Deploy only after verifying service eligibility and credits. Create IAM-limited profile/user session; use approved key/secret configuration, no plaintext git commits. Validate deployment logs and endpoint access; turn schedule on only after successful manual invocation.
8. Build frontend with deployed API endpoint and licensed style. Amplify: connect repo branch (if authorized), app root frontend, build npm ci / npm run build, output dist, SPA fallback route to index.html, HTTPS and correct API CORS. Test direct deep links, sign-out public access, map attribution and source status.
9. Execute end-to-end and scenario tests. Record AWS evidence and demo only after actual results; if cloud deployment unavailable, use SAM local and accurately identify components. Tag release, record model/dataset versions, export artifacts.

Illustrative command sequence (adapt to the repository files once implemented; this is not a pre-existing project):
~~~bash
# Frontend after package.json and lockfile exist
cd frontend
npm ci
npm run dev
npm run build
npm run test
cd ..

# Backend local environment
python -m venv .venv
# Activate for your shell, then:
python -m pip install -r backend/requirements.txt
python -m pytest backend/tests tests/contracts

# Local AWS function/API verification
sam validate --template-file infra/template.yaml
sam build --template-file infra/template.yaml --use-container
sam local start-api --env-vars infra/local-env.json

# Deploy only after account, region, credits and permissions verified
aws sts get-caller-identity --profile YOUR_APPROVED_PROFILE
sam deploy --guided --profile YOUR_APPROVED_PROFILE
~~~

Use actual scripts/package scripts as implemented; tests may use mocks and local store, not live credentials. sam local environment file is ignored by git and contains isolated local settings, not provider keys committed to source. CLI profile placeholder must be chosen by account owner. Do not delete/remove assets silently. Teardown requires explicit approval for data deletion and should disable schedules before stack removal; S3 buckets with objects may need deliberate archival/deletion decisions.

## 12.3 CI/CD and release artefacts

CI on pull request: formatting/lint, TypeScript type-check, unit tests, contract tests, synthetic data parser/golden scenario, frontend build, dependency/secret scanning, SAM validate, E2E using local mock server; avoid paid integration jobs. Protected deployment manual or approved branch after tests. Version API/data schemas and migrate with compatibility window. Keep deployment reproducible from config, lockfile and actual commit. Pin model/dataset manifests and capture validation report digest. Release artifact: commit hash, build timestamp, schema/data/policy/model versions, allowed source provenance, test evidence, deploy status, performance/cost snapshot. Document feature flags by city (not global promises).

# 13. Security, privacy, accessibility and responsible use

## 13.1 Threat model and controls

| Threat | Required control |
|---|---|
| Public user calls admin routes | Server-side verified IAM or Cognito JWT claims + role authorisation; ACL tests; no admin endpoints in P0. |
| Provider credential theft | Secret refs / protected server environment or eligible managed secret storage; redact logs; no frontend key; rotate compromised key. |
| Injection / malformed requests | Strict schemas, length/numeric bounds, allowlisted IDs, parameterized queries, safe text rendering; no unsafe HTML content. |
| SSRF via source URL | Adapters use approved provider endpoint allowlist; prevent arbitrary user URLs, internal metadata IPs and redirects to untrusted hosts. |
| Abuse / cost denial | API throttle, bounded range/limit, scheduled ingest instead of request fan-out, caching, concurrency/time limits; alarm and pause policy. |
| Data exposure | Block public access on raw/private buckets; purpose-specific IAM, encrypt at rest and in transit, only licensed public projection. |
| Data poisoning | Validate source/quality/units/timestamps, quarantine anomalies, revision log, no auto-model promotion. |
| Misleading / manipulated UI | Source attribution, observed vs simulated labels, traceable versions, no uncalibrated safety confidence, failure states; no fake metrics. |
| Supply-chain compromise | Pin dependencies, check licences, scan code/locks, periodic updates; no unknown third-party scripts with secret access. |
| Location leakage | No public accounts or location history; opt-in browser permission, transient comparison, do not log exact coordinates; explicit share. |
| Excessive logs | Structured redacted logs, short configured retention, no raw user data, no bearer headers; access limited to maintainers. |

Responsible use: user sees an informational environmental comparison only; link official sources and applicable public guidance. No personalised advice or unsupported guarantee that a specific activity is safe. All predictions, confidence intervals and simulation outputs labelled. Data-source caveat visible near results, not buried only in Terms. A station outage cannot be interpreted as zero air pollution.

## 13.2 Accessibility and privacy acceptance

Keyboard navigation and visible focus for all filters, map alternative as table/list, accessible chart description, labels with units, colour plus text/pattern, contrast target WCAG 2.2 AA, reduced-motion preference, pause animated layers and timeline controls, meaningful error announcements, mobile touch targets and reflow. Verify at representative mobile/tablet/desktop screen sizes, no horizontal page scroll except intentional data table. No autoplay motion necessary. Privacy page explains optional device location, server comparison requests, third-party tile requests, local preference storage, exports/share choices, retention and how to report concerns. Avoid tracking/analytics cookies for MVP. Environment metrics do not need private accounts.

Data source rights: store licences and terms by source, version, redistribution flag, attribution text and last verified date; verify upstream OpenAQ data terms individually. Open-Meteo free hosted service is non-commercial as documented by provider; check whether your use is eligible. OpenStreetMap-derived tiles require applicable attribution/licence obligations; separate data licence from tile service terms. Do not treat public availability as unrestricted reuse. If source disallows export, show link and metadata rather than redistribute. Use original map data and own design; credit any starter examples.

# 14. Quality engineering and acceptance testing

Every requirement should be covered by unit, integration or browser tests plus manual exploratory testing. Test fixtures must be deterministic and separate from operational data. Count actual tests executed and preserve logs; the following specifies expected results, not tests already run.

| Test ID | Scenario | Expected result |
|---|---|---|
| T01 | Unknown city / no city capabilities | Render unsupported, no fabricated observations. |
| T02 | Valid provider sample | Correct schema, provenance, unit, original timestamps and normalized UTC. |
| T03 | Duplicate page/retry | Logical record count unchanged, deterministic IDs. |
| T04 | Out-of-order older observation | Retain history; newer Latest value unchanged. |
| T05 | Source correction same interval | Revision tracked, update only if authorized newer revision. |
| T06 | Null, sentinel, negative and malformed unit | Quarantine/flag, no fabricated zero, not eligible. |
| T07 | High but plausible pollution spike | Retain with appropriate quality flag; avoid silent suppression. |
| T08 | Date/zone conversion including IST | UTC correct, UI local time with zone, freshness from observed timestamp. |
| T09 | Coordinates swapped / outside city | Reject mismatch/unknown, no city-centre fallback. |
| T10 | API 401/403 | Disable or flag source auth error; no retry loop. |
| T11 | API 429/5xx/timeouts | Bounded backoff, retain prior snapshot + stale/degraded status. |
| T12 | Partial ingestion / failed manifest | Previous published pointer remains; no inconsistent snapshot. |
| T13 | Concurrent duplicate job | One lease or idempotent outcome; no duplicate observations. |
| T14 | Fresh nearby vs stale distant | Insufficient/observation-only; never choose lower stale reading as cleaner. |
| T15 | All readings stale / missing | No eligible comparison; evidence reason shown. |
| T16 | Opposite/comparable units and periods | Normalize only valid exact conversions; reject incompatible aggregates. |
| T17 | Two candidate stations share canonical station | Do not double-weight evidence; report limited distinct coverage. |
| T18 | Equal/overlapping estimated intervals | Indistinguishable, no forced order. |
| T19 | Qualified non-overlapping fixture intervals | Relative lower concentration result with conditions/versions, no safe claim. |
| T20 | Future request no forecast | unsupported_time_window; latest observations not extrapolated. |
| T21 | Date range outside archive | Explicit unavailable response with supported range; no chart fill. |
| T22 | Spatial holdout and out-of-scope point | Report error; model disabled outside validated geography. |
| T23 | Temporal leakage test | Lag/feature input never after issue time; chronological split. |
| T24 | Model error / interval missing / incompatible feature schema | Abstain or approved validated baseline with label; never fake prediction. |
| T25 | AQI missing required pollutants or interval | Overall unavailable; raw concentrations still valid. |
| T26 | AQI breakpoint edges | Match official table/rounding test vectors for verified standard. |
| T27 | Map tiles unavailable / WebGL context loss | List/2D alternative; planner remains usable. |
| T28 | Change city during request | Cancel/ignore previous result; correct new city data. |
| T29 | Pollutant change | Unit, legend, stations and chart update consistently. |
| T30 | Mobile, keyboard and screen reader | Access comparable non-map workflow; error/empty state announced. |
| T31 | API query too large / invalid input | 400/422 or throttled; no unbounded queries. |
| T32 | Public admin route attempt | 401/403/404 with no side effect or private data. |
| T33 | CORS and secret scan | Approved origins only; keys absent from frontend bundle, logs and repo. |
| T34 | Export restricted source | Export denied/disabled; attribution preserved for permitted data. |
| T35 | Geolocation denied | Manual location picker works; no repeated permission demands. |
| T36 | Retry and refresh UI | Reads current app snapshot; does not trigger upstream fetches. |
| T37 | Share and logs | Exact location not persisted/shared by default. |
| T38 | Cloud quota/cost cap or schedule pause | Graceful stale history/maintenance mode, documented alarms. |
| T39 | Add new valid city config | New city appears with appropriate capabilities without frontend code changes. |
| T40 | Complete P0 browser journey | Open → station → compare → explanation → source → refresh; actual AWS trace or local SAM disclosed. |

## 14.1 Non-functional objectives (initial targets, measure on actual workload)

| Dimension | Target and measurement |
|---|---|
| Initial experience | Useful shell/list before tiles complete; aim for usable view in <=3 s on representative connection/device; record actual timings. |
| API latency | p95 <=1 s for bounded cache/catalog GET, <=2 s comparison under agreed test load, distinguish cold starts; report actual. |
| Rendering | Aim ≥30 FPS on representative desktop during pan/zoom; mobile graceful reduction of geometry/animation. Use profiling instead of guaranteed FPS claims. |
| Load | Initial synthetic test 20 concurrent users on local or authorized environment, with budget limits; record p95/error rate. No unauthorized/large provider load test. |
| Reliability | No duplicate logical records or latest regression across repeated jobs; 100% safety-critical fixture cases pass. |
| Data integrity | Every non-null numerical output linked to source/model version and units; all missing values clearly labelled. |
| Accessibility | Keyboard and list alternatives pass manual checks; contrast/reduced motion and responsive layout tested. |
| Cost | Actual incurred costs and remaining credits reviewed before demo, no automatic paid upgrade. |

Release criteria P0: T01–T21 relevant to supported features, T25/T26 only if AQI feature enabled (otherwise explicit unavailable), T27–T40 applicable pass; zero critical unresolved security or misleading-recommendation issues; build opens via tested URL or disclosed SAM process; capture raw source sample and no secrets. P1/P2 release only after related tests and feature-specific gates. Separate test data from live data; provide CI logs and validation report.

# 15. Delivery sequence, priorities and team ownership

## 15.1 Critical path and scope cuts

At the time of this design the event is already underway (19 December 2026). Full 32-section product is unlikely in remaining hackathon time. Build the smallest working vertical slice first and treat the full PRD as the longer-term engineering roadmap. Suggested timeboxes below are effort estimates, not guarantees; work can overlap by role. Validate source before spending time on ML/3D polish.

| Milestone | Tasks and deliverable | Exit condition |
|---|---|---|
| M0 Data and account gates (1–2h) | Official source docs/key test, sample + station manifest, AWS eligibility, license, select first city. | Permitted real recent or historical sample + known bounds and deployment fallback. |
| M1 Core contracts (2–4h) | Repo, schema, provider adapter, parser, local stores, fixtures, city/station/observations API. | Ingest and retrieve one validated sample; tests T02–T09 pass. |
| M2 Interface (parallel 3–5h) | Shell, city selector, MapLibre map and 3D, station markers, drawer, fallback list. | Data from API; actual station/source/time displayed; map fails gracefully. |
| M3 Comparator (2–4h) | Distance, freshness, eligibility, observation-only/insufficient states; planner location/time inputs and explanations. | Required stale/distant case passes plus supported fixture case appropriately labelled. |
| M4 AWS integration (parallel 2–4h) | SAM template, Lambda/DynamoDB/EventBridge, API, permitted hosting, monitoring. | Manual ingestion and visible AWS trace; if limited use verified local SAM and honest disclosure. |
| M5 QA and submission (2–3h) | Actual run, screenshots/video, verify links, source credits, README and scope limitations. | Public repo, real demo video under 3 minutes, submission before confirmed deadline. |
| M6 Post-hackathon P1 | Data audit and historical analytics, coverage, validation and optional model; more verified cities. | Scientific gates and relevant tests; no launch until validated. |
| M7 P2 | Full admin, advanced visualisation, open API/exports, resilience, cost hardening. | Security/ops/scale gates passed. |

Cut order if time short: Three.js effects → forecast → additional cities → historical playback → full analytics → full reliability page → custom admin. Do not cut provenance, stale-state handling, real source or permitted replay, comparison explanation, actual AWS usage, basic accessibility or documentation. P0 no custom account system. Optional P1 quality table can be a simple section, not a full route if time.

## 15.2 Suggested team of up to four

| Member | Responsibility and deliverable |
|---|---|
| A – data engineer | Source registry, live/historical audit, normalization, duplicate/quality tests, snapshot publish. |
| B – backend/cloud | Lambda/API/SAM, DynamoDB, ingestion schedule, permissions, monitoring, integrations. |
| C – frontend/map | Shell, MapLibre, station detail, city capability filters, responsive controls and planner UI. |
| D – algorithms/QA/product | Comparison policy, distance and validation fixtures, model feasibility, QA, benchmark and demo narrative. |

Every member documents interfaces in shared contracts before coding. If team smaller combine A+D and B+C as realistic. Maintain small branches/PRs; integrate end-to-end early. Role assignment is proposed, not confirmation of team size. Daily/interval sync: current gate, blocker, test result, next commit. Maintain explicit decisions log (why chosen, alternatives, date, owner, evidence).

# 16. Operations and incident response

## 16.1 Monitoring and status

Record source_success, source_error by class, request count, fetched/accepted/rejected/duplicate counts, ingest duration, last successful retrieval, latest observation age by pollutant, completeness unknown/known, manifest publish time, API latency/error/429, comparison status counts (no location data), forecast version and error when actual becomes available, cloud resource usage. Structured logs with request/run ID, source ID and safe error; no precise user location or secret. Public health endpoint is a sanitized status summary, not raw logs.

Define alarms from source expected cadence and actual normal performance; config thresholds per provider. Monitor if no successful job in agreed schedule multiple, high rejected rate, quota exceeded, snapshot not updated, repeated errors, unexpected credit drop, model drift or interval miscalibration. No automatic fabricated recovery.

## 16.2 Failure playbooks

| Incident | Immediate behavior | Recovery |
|---|---|---|
| Provider outage/expired key | Cached permitted observations with timestamps and stale banner; stop unsupported comparison; bounded retry. | Verify provider status/terms, rotate key manually, test small sample, replay gap if permitted. |
| Bad payload/schema change | Quarantine and leave active snapshot coherent; alert. | Update adapter with golden fixture, review revisions, reprocess safely. |
| Job overlap/retry | Lease/idempotency prevents duplicate update. | Inspect job ID, expire/release lease safely, replay same logical window. |
| Wrong estimate/model drift | Disable forecast/spatial layer; serve observed values. | Compare baseline, recalibrate/retrain locally, validate new version, human promote. |
| Map provider fails | List-first fallback and station details. | Check style/attribution/network, switch approved provider or regional archive. |
| Credit or quota exhaustion | Pause schedule/exports, announce stale or maintenance view. | Review usage, reduce scope, export artifacts; no automatic upgrade. |
| Security/key leak | Revoke/rotate, disable affected route/config, investigate safe logs. | Correct IAM, scan repository and builds, assess exposure, restore after validation. |
| Account expiration | Stop dependent service, preserve authorized data before expiry. | Re-deploy only with approved account/plan, restore manifests; disclose downtime. |

Backup/restore: version code and config, retain licensed raw/snapshots/manifests per approved retention, export active model/evaluation, verify artifact checksums. DynamoDB backup or export only where eligible/affordable and necessary; local reproducible artifacts provide MVP recovery. Exercise restoring an older known-good snapshot/model; rollback uses manifest pointer not overwrite. Do not delete raw source evidence without retention approval.

# 17. Impact, competition differentiation and submission

## 17.1 Existing solutions and hypothesis

| Comparator | Established capability | What Clear Air Window must demonstrate |
|---|---|---|
| [CPCB National AQI](https://app.cpcbccr.com/AQIIndia) | Official station reporting and AQI. | Explicit comparison of distance, freshness and suitability of evidence between selected grounds, clearly credit official data. |
| [OpenAQ Explorer](https://explore.openaq.org/) | Public station/measurement exploration. | A decision-oriented workflow with transparent insufficient-data results and source-linked uncertainty. |
| [IQAir](https://www.iqair.com/) | Established public air-quality visualisations and guidance. | Reproducible local evidence trace and coverage audit, not simply a 3D map. |
| [Google Air Quality API](https://developers.google.com/maps/documentation/air-quality/overview) | Documented modelled conditions, history, forecasts and heatmaps with high-resolution coverage in supported regions. | Low-cost, inspectable open-data approach for supported cities, not a claim of higher spatial accuracy. |

No claim that competitors lack all similar features or that Clear Air Window is first. Differentiation hypothesis: explicit evidence eligibility, refusal to rank without supported comparisons, and visible quality/coverage report make decisions more understandable and less misleading. Verify through feature walkthrough and small usability tests (remote volunteers/team or public sample scenarios; no fieldwork required). Test if users correctly distinguish station observations from estimates and stale versus fresh. Track time and task completion; do not claim actual improved health/exposure without a real study.

## 17.2 Impact and product metrics

Track active city/station count from registry, percentage of stations with usable current data per pollutant, observed update lag, history completeness, unsupported recommendation rate, proportion of decisions with complete trace, forecast error and baseline improvement on matched test set, interval coverage, API latency and error. Use aggregate comparison-status counts with no personal coordinates. A high abstention rate is not necessarily failure: it may reflect sparse evidence; report coverage/accuracy trade-off. Report modeled lower concentrations only with validated evidence, not avoided illness or lives saved. Publish reproducible tests, not illustrative data as actual results.

## 17.3 Three-minute demo narrative

| Approx. duration | Scene and evidence |
|---|---|
| 0:00–0:25 | Cricket organiser's problem; two grounds, distant old station vs recent near. |
| 0:25–0:55 | Open real app, city map and station drawer; show timestamp/unit/source and live/replay badge. |
| 0:55–1:40 | Planner selects locations/time; runs comparator; explains why weaker evidence cannot justify cleaner-ground claim. |
| 1:40–2:10 | Show quality or source panel and actual tested failure scenario; optionally historical chart only if implemented. |
| 2:10–2:40 | Show actual Lambda, DynamoDB state and scheduled ingestion/CloudWatch trace or actual SAM local invocation (disclose); repository and test evidence. |
| 2:40–2:55 | Explain outcome, limits, supported cities and next steps; short link to public repo. |

Use actual working product; simulated scenario clearly labelled. Record secrets-free screen. Verify video public/unlisted signed-out and under 3 minutes, public repo README includes setup/architecture/source credits, AI coding tools used, implementation dates and limitations, writeup describes problem/build/AWS. Verify eligibility and exact form deadline from event rules. Do not imply unavailable features are complete. A single reliable core feature beats several unfinished dashboards.

# 18. Risk register, decisions and launch gates

| Risk / severity | Mitigation / stopping condition |
|---|---|
| Critical: no permitted recent data | Verify before development; historical replay only if allowed; stop live claims. |
| Critical: sparse stations or false-safe advice | Observations-only by default; validate spatial scope; abstain with insufficient evidence; no safety guarantee. |
| High: data quality/units/time mismatch | Strict adapter schemas, raw retention, flagging and compatible comparison. |
| High: uncalibrated confidence / invalid forecast | Calibrated intervals and holdout tests, baseline comparison, disable model if fails. |
| High: Free Plan restrictions/expiry | Verify account and region, fallback SAM/limited cloud, export before expiry, no paid upgrade. |
| High: scope creep | P0 vertical slice, cut list, peer test, honest demo. |
| High: credit/API quota | Central fetching, caches, caps, logs, disable schedules, no per-visitor upstream polling. |
| High: licence and attribution | Source registry, verified rights, export gates, disable unapproved providers. |
| Medium: 3D performance | MapLibre vector tiles, LOD, 2D/list, optional effects only. |
| Medium: novelty/competition | Focus on explainable comparison and test evidence, do not claim world-first. |
| High: malicious data/access | Secure IAM, source allowlist, auth, validation, audit and rotation. |
| Medium: city expansion | Config schema and readiness tests for each city, feature-specific enablement. |

Open decisions requiring actual team verification: source key/account access, first supported city and active station count, station cadence and unit semantics, applicable license/export policy, verified map style/bounds/building assumptions, account plan/credits/region, AWS service eligibility, max application query limits under load, evidence policy thresholds and benchmark tolerances, whether forecasts/estimated areas have enough data, team composition, verified event deadline. None of these is silently fixed by this PRD.

Launch checklist:
- [ ] Official brief and event eligibility reviewed; current submission cutoff confirmed.
- [ ] Real permitted source response, observations/coordinates, freshness and coverage audit archived.
- [ ] City and parameter catalog derived from data; no unsupported city marketed as active.
- [ ] Data comparisons have unit/time/source and rigorous missingness/stale handling.
- [ ] All eligible P0 tests pass; no critical security/accessibility defect.
- [ ] Map/2D fallback and all shipped controls work; no static fake metric cards.
- [ ] Forecast/spatial estimates gated by validation or disabled.
- [ ] AWS actual accessible services tested; no unsupported paid resources; credits reviewed.
- [ ] Public repo, documented deployment/teardown, source licensing and AI tool acknowledgments.
- [ ] Demonstration video of real implementation, honest mode labels, tested submission materials.
- [ ] Plan for maintenance or stop scheduling and preserve authorised artifacts before credits expire.

# 19. Glossary, traceability and reference register

## 19.1 Glossary

AQI: Air Quality Index calculated according to named standard; not the same as concentration. PM2.5 / PM10: particulate matter classes measured as mass concentration. WGS84: latitude/longitude reference system. UTC / IST: storage/display time conventions. Snapshot: coherent published data version as of time. Observation: reported station reading. Estimate: modelled spatial value. Forecast: future prediction with issue time. Simulation: hypothetical visualisation. Replay: past measurements at historical as_of. Abstention: explicit refusal to rank when evidence does not support comparison. Provenance: origin, retrieval/measurement times, transformation and model/policy revision. IDW: inverse-distance-weighting baseline. MAE/RMSE: error metrics. Conformal interval: calibrated prediction interval method, not certainty of safety. P0/P1/P2: release priorities. H3: geographic cell indexing, not physical resolution. ETL: extract, transform, load. SAM: AWS Serverless Application Model.

## 19.2 Requirements traceability

| Goal | Dashboard requirements | Engineering requirements | Verification |
|---|---|---|---|
| G1 Original cricket decision | D3.1–D3.5, D1.5, D1.8 | Section 7 decision/eligibility; /compare; provenance | T14–T21, T40 |
| G2 Public view / no fieldwork | D1.1–D1.5, D1.8 | Source adapter, dynamic registry, frontend map | T01–T12, T27–T30 |
| G3 Transparency | D4.1–D4.6, D3.5 | Quality, coverage and evidence manifest | T06–T09, T14–T18, T22–T26 |
| G4 Research/history | D2.1–D2.6, D1.6 | History/forecast and export APIs | T21–T26, T34 |
| G5 Multi-city | D1.2, D5.3 | Registry capabilities, schema/config, readiness gates | T01, T28, T39 |
| G6 AWS low-credit | D5.1–D5.6 / console | Lambda/EventBridge/storage/monitoring with fallback | T10–T13, T31–T38, T40 |
| G7 Privacy/accessibility | All dashboards, support pages | Role authorization, data-minimisation, accessible controls | T27–T37 |

## 19.3 Implementation reference register

Use official documentation directly; check current versions, exact APIs and licences before implementing. Sources were reviewed at document preparation for key official brief, data semantics, AWS plan, map capability and product comparison. API credentials, actual coverage, source licensing in every case and performance have not been independently tested. The following links are implementation starting points rather than proof of feature availability.

- [Winter Hacks](https://www.wemakedevs.org/aws/winter) and [competition rules](https://www.wemakedevs.org/aws/winter/rules).
- [CPCB data.gov.in catalog](https://data.gov.in/catalog/real-time-air-quality-index), [CPCB AQI national dashboard](https://app.cpcbccr.com/AQIIndia), [CPCB AQI methodology](https://www.cpcb.nic.in/displaypdf.php?id=bmF0aW9uYWwtYWlyLXF1YWxpdHktaW5kZXgvSG93X0FRSV9DYWxjdWxhdGVkLnBkZg%3D%3D#page=1).
- [XKDR API documentation](https://github.com/xKDR/Air-Quality-Database/blob/main/docs/PUBLIC_API.md), archive and quickstart notebook in that repository; [OpenAQ API docs](https://docs.openaq.org/).
- [Open-Meteo weather](https://open-meteo.com/) and [CAMS air-quality API](https://open-meteo.com/en/docs/air-quality-api).
- [MapLibre GL JS](https://maplibre.org/projects/gl-js/), [OpenFreeMap](https://openfreemap.org/), [deck.gl](https://deck.gl/), [Three.js](https://threejs.org/), [OSM copyright/attribution](https://www.openstreetmap.org/copyright), [Protomaps](https://protomaps.com/), [Turf.js](https://turfjs.org/), [H3](https://h3geo.org/).
- [Polars](https://pola.rs/), [DuckDB](https://duckdb.org/), [Apache Arrow](https://arrow.apache.org/), [Pydantic](https://docs.pydantic.dev/), [Rust](https://www.rust-lang.org/), [Rayon](https://docs.rs/rayon/).
- [XGBoost](https://xgboost.readthedocs.io/), [scikit-learn](https://scikit-learn.org/), [SciPy](https://scipy.org/), [PyKrige](https://github.com/GeoStat-Framework/PyKrige), [MAPIE](https://mapie.readthedocs.io/).
- [React](https://react.dev/), [Vite](https://vite.dev/), [TanStack Query](https://tanstack.com/query/latest), [Apache ECharts](https://echarts.apache.org/), [shadcn/ui](https://ui.shadcn.com/), [Playwright](https://playwright.dev/), [pytest](https://docs.pytest.org/).
- [AWS supported free-plan services](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html), [AWS plans](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html), [AWS pricing calculator](https://calculator.aws/), [SAM](https://docs.aws.amazon.com/serverless-application-model/), [Lambda](https://docs.aws.amazon.com/lambda/), [DynamoDB](https://docs.aws.amazon.com/amazondynamodb/), [EventBridge Scheduler](https://docs.aws.amazon.com/scheduler/), [Amplify Hosting](https://docs.aws.amazon.com/amplify/), [API Gateway](https://docs.aws.amazon.com/apigateway/), [S3](https://docs.aws.amazon.com/s3/), [CloudWatch](https://docs.aws.amazon.com/cloudwatch/).
- [WCAG 2.2](https://www.w3.org/TR/WCAG22/), [OpenAPI specification](https://spec.openapis.org/oas/latest.html).

**Final engineering instruction:** ship the verified data-to-decision workflow first. A public 3D city is an effective way to explore evidence, but the actual product is the ability to explain what the data supports and when it supports no conclusion. All optional features remain conditional on verified inputs, test results and available credits.
