# Extended archive and pretrained forecasting

This is an offline retrospective experiment, separate from the audited replay snapshot.
The training archive is provider evidence from XKDR / CPCB CAAQM (CC BY 4.0).
The manifest records date bounds, provider query parameters, timestamps and file hashes.
Regional historical weather comes from Open-Meteo and is modeled weather, not station measurements.
The first Chronos experiment uses particulate history only; no weather covariates or future weather are passed.

## Run from the repository root (Windows PowerShell)

    & backend/.venv/Scripts/python.exe -m pip install torch==2.9.1+cpu --index-url https://download.pytorch.org/whl/cpu
    & backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-forecast.txt

To download additional data, set CAW_XKDR_API_KEY privately, then invoke
backend/tools/fetch_forecast_archive.py with --days-before and an optional --output.
Never commit the key. An existing evidence directory is not overwritten.

Run backend/tools/benchmark_forecast.py with the archive directory as its positional
argument. The --inspect switch validates archive hashes and counts eligible jobs without
downloading a model. The default report output is backend/data/chronos_report.json.
The model cache is excluded from Git. Model weights and inference dependencies are not
required by the existing API or AWS deployment bundle.

The report evaluates 1, 3, 6, 12 and 24 hour horizons using chronological cutoffs and
actual held-out readings. Missing targets are excluded; missing context is not imputed.
Quantile bounds are uncalibrated model outputs. The dashboard retains persistence as the
comparison and identifies insufficient evidence. Model pretraining overlap and publication
latency are unknown. This is not an operational live station forecast or safety recommendation.

Sources: https://github.com/xKDR/Air-Quality-Database
https://open-meteo.com/en/docs/historical-weather-api
https://huggingface.co/amazon/chronos-2



## Spatial holdout benchmark

Run backend/tools/benchmark_spatial.py with the same manifest-bearing archive directory.
The report (backend/data/spatial_report.json) compares fixed inverse-distance weighting
(power 2) with nearest station and unweighted network mean on the same held-out targets.
Every test target is excluded from its same-hour neighbors; colocated samples and flagged
observations are excluded. The default minimum of two distinct neighbors is an experimental
benchmark setting, not a calibrated geographic coverage policy. Target counts refer to
available actual observations, not all expected station-hours. Results do not establish
a validated coverage radius or interpolation interval. The Reliability dashboard shows
aggregate and per-station error, not a pollution heatmap.

## Time-window experiments and weather candidate

The primary Chronos benchmark covers all 24 hourly horizons. Planner allows station-specific
duration comparisons only when each interval is present, timestamp-aligned, and improves
historical MAE against persistence with at least five matched targets. The mean of the hourly
medians is not a calibrated window-level quantile. No recommendation or rank is emitted.
Forecasts are anchored to the archived report issue time, not today's date.

To run the separate regional past-weather candidate, pass --past-weather to
backend/tools/benchmark_forecast.py with the same archive path. It writes
backend/data/chronos_weather_report.json by default. It supplies preceding-hour weather
context only; the weather archive is retrospective modeled data, so operational as-of
availability is not established. No future observed weather is passed. This report is not
automatically promoted or merged into the public primary forecast.


After both forecasts complete, run backend/tools/compare_weather_reports.py with the archive path. It verifies the manifest and exact expected case count per station and horizon before calculating paired pollutant-level MAE. The Forecast dashboard exposes the comparison without auto-promoting either candidate.
