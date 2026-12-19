# Clear Air Window — Phase 0 execution report
Audit date: 19 December 2026 (IST)

## Decision
PASS for a historical-replay MVP in Chennai; HOLD for current/live recommendations and cloud deployment until account and API access checks pass.
This is a real retrieval audit, not simulated data. Historical archive values are preliminary network measurements, not validated health guidance. Do not use a November 2026 result as a December 2026 observation. No model, interpolation or safety recommendation is approved.

## Actual API probes
- XKDR metadata, eight city catalogues and bounded historical measurements: HTTP 200. Archive response reports 647 stations, 447,092,214 rows and last partition November 2026 (provider metadata, not an independently inspected full archive). Public demo access was used for limited tests, not production credentials.
- Chennai raw CPCB samples: PM2.5 and PM10, Nov 1 through Nov 8, 2026 IST (8 calendar days). 1,258 PM2.5 rows and 1,229 PM10 rows. 2,487 valid unique observations, no duplicates, no null/negative values within returned records, one unit (µg/m³). Seven of nine catalogued CPCB stations had samples. Two had no rows in this window. Checks are structural, not calibration or physical ground truth.
- Alternate December 1–8, 2024 sample: 2,814 valid unique observations from eight CPCB-network stations. Both samples can be used for offline replay.
- OpenAQ v3 anonymous probe: HTTP 401. OGD government endpoint anonymous probe: HTTP 400, authorization missing. Need user-managed keys; do not publish keys or share them in chat.
- OpenCity Chennai dataset listing exists, but CKAN API request returned HTTP 403. Do not depend on it.
- OpenFreeMap bright style: HTTP 200, source openmaptiles, building and building-top fill layers. MapLibre extrusion must be added using verified tile properties; actual tile rendering and device performance not tested.

## City inventory (actual queries)
See results/city_inventory.csv. Metadata records are catalogued stations and not evidence of current reporting. Counts are provider city-filter results (not exhaustive national census). Coordinate bounds checked for numerical geographic range only, not independent site location accuracy.

| City | CPCB stations | Catalog includes both PM2.5 and PM10 |
|---|---:|---:|
| Delhi | 59 | 59 |
| Mumbai | 30 | 30 |
| Bengaluru | 14 | 12 |
| Hyderabad | 14 | 13 |
| Chennai | 9 | 9 |
| Pune | 9 | 9 |
| Kolkata | 7 | 7 |
| Coimbatore | 2 | 2 |

Chennai is first because real raw measurement samples were retrieved and audited there. Other cities require pollutant-specific samples and geographic audit before enabling. Delhi is a good expansion candidate, not verified for measurement availability yet.

## Chennai audit
Each station/pollutant expected 192 hourly bins (eight days). Sampled-station completeness is 92.52% across seven stations and two pollutants; all-catalog completeness is 71.96% across nine. A zero count means no observation returned for the window, not zero pollution. Archive last_seen is any-parameter metadata, not necessarily a valid recent PM value.

See results/station_quality.csv. Manali CPCB and Royapuram have 192/192 for both pollutants. Perungudi has 191 PM2.5 / 123 PM10. Velachery has 128 PM2.5 / 170 PM10. Alandur and Gandhi Nagar Ennore have 0/192 in both. These gaps are useful genuine replay cases for the reliability interface.

CPCB archive timestamps are naive IST, stamped at start of hour per returned metadata. Normalizer generates UTC period_start/period_end; excludes the embassy source to avoid mixing conventions. No values filled or fabricated. Recheck source revisions when refreshing.

## AWS readiness
User confirmed new AWS Free Plan, credits unchecked. AWS CLI/SAM not installed in this workspace and no AWS environment credentials/profile detected. No resources created, credits consumed, or account upgrades performed. Published eligibility list covers core planned services; actual access/permissions/region/features untested.

Owner: open https://console.aws.amazon.com/billing/home and record credit balance, expiration and plan (redact identifiers). Verify Lambda, DynamoDB, API Gateway, EventBridge, S3, Amplify and CloudWatch console access, in one region selected by the team; do not create expensive resources merely to test eligibility. Install AWS CLI and SAM CLI locally where needed. Configure approved short-lived credentials on your own machine. OpenAQ key signup: https://explore.openaq.org/register ; official OGD catalogue: https://data.gov.in/resource/real-time-air-quality-index-various-locations . Use environment variables/secure secret management, not committed plaintext.

## Phase 1 handoff
1. Build local repository and a provider adapter with actual raw response structure in evidence/.
2. Consume results/observations.csv and station manifest from archive only in historical replay mode. Derive cities/stations/parameters/time ranges from registry and actual observations, not fixed UI lists. Add live adapters after credential-based bounded tests.
3. Expose station, latest-as-of-replay, history and comparison contracts. Compare dates and distances, not unvalidated ground-level concentration estimates. Use freshness relative to replay clock and visibly label original dates.
4. Build MapLibre map with station markers; add native 3D extrusion after verifying building tile attributes. Use list/2D fallback.
5. Cloud deploy only after account readiness check. Forecasts and spatial estimates remain off until evaluation.

## Reproduce locally
Python 3.9+ with time zone data, standard library only. From this directory run:
    python tools/audit.py --evidence evidence --output results --city Chennai --start 2026-11-01T00:00:00 --end 2026-11-09T00:00:00 --stations evidence/stations_chennai.json --measurements evidence/chennai_nov2026_PM25.json evidence/chennai_nov2026_PM10.json

Arguments specify a bounded audit sample; production selection must derive from data/configuration. Output schema is an audit/replay handoff, not final production schema. Script checks basic unit, coordinate range, timestamps, duplicates, values and expected bins; it does not validate sensor calibration, ground exposure or spatial interpolation. Evidence includes raw API responses and sanitized request logs, not secrets.

## Attribution and references
- XKDR Forum, India Air Quality Database (https://github.com/xKDR/Air-Quality-Database; https://doi.org/10.5281/zenodo.24869180). Compilation CC BY 4.0 as documented; credit Central Pollution Control Board (CAAQM) and US Department of State via AirNow where used. Preliminary measurements are provided as received. https://github.com/xKDR/Air-Quality-Database/blob/main/docs/PUBLIC_API.md .
- OpenAQ key and rate limits: https://docs.openaq.org/using-the-api/api-key ; https://docs.openaq.org/using-the-api/rate-limits .
- OpenCity catalogue: https://data.opencity.in/dataset/chennai-hourly-air-quality-reports
- OpenFreeMap: https://openfreemap.org/ ; attribution: https://www.openstreetmap.org/copyright . Style response retained for audit; do not redistribute map assets without applicable licence compliance.
- MapLibre 3D example: https://maplibre.org/maplibre-gl-js/docs/examples/display-buildings-in-3d/
- AWS free plan: https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html ; https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html
