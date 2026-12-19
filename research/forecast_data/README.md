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

