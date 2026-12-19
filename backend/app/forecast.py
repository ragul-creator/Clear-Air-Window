"""M7 Experimental station-specific autoregressive ridge regression forecast.

Pure Python (no extra dependencies), CPU-light, strictly chronological, no gap filling,
no future leakage. Historical archive backtest/forecast only unless live history exists.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
from typing import Sequence

from pydantic import BaseModel, Field

from app.models import ObservationRecord

MODEL_VERSION = "ar-ridge-direct-v1"
LAGS = (0, 1, 2, 3)  # relative to issue time t (in hours)
HORIZONS = (1, 3, 6)


class HorizonForecast(BaseModel):
    horizon_hours: int
    status: str  # ok | insufficient_data
    issue_time_utc: datetime | None = None
    target_time_utc: datetime | None = None
    predicted_value: float | None = None
    persistence_value: float | None = None
    empirical_band_low: float | None = None
    empirical_band_high: float | None = None
    empirical_band_half_width: float | None = None
    empirical_band_note: str = "Empirical 90th-percentile absolute residual from chronological holdout (NOT calibrated probability)."
    train_samples: int = 0
    holdout_samples: int = 0
    train_start_utc: datetime | None = None
    train_end_utc: datetime | None = None
    holdout_start_utc: datetime | None = None
    holdout_end_utc: datetime | None = None
    mae: float | None = None
    rmse: float | None = None
    persistence_mae: float | None = None
    beats_persistence: bool | None = None
    benchmark_label: str = "insufficient_data"  # beats_persistence | not_better_than_persistence | insufficient_data
    unit: str | None = None
    reason: str | None = None


class ExperimentalForecastResponse(BaseModel):
    kind: str = "experimental_archive_forecast"
    status: str  # ok | insufficient_data
    experimental: bool = True
    model_version: str = MODEL_VERSION
    city_id: str
    station_id: str
    parameter_id: str
    unit: str | None = None
    as_of_utc: datetime
    available_hourly_points: int
    horizons: list[HorizonForecast] = Field(default_factory=list)
    disclaimer: str = (
        "EXPERIMENTAL historical archive model only. NOT a live forecast, NOT validated for "
        "safety or health decisions. Compare MAE against persistence baseline before trusting."
    )
    provenance: str


def _solve_linear_system(a: list[list[float]], b: list[float]) -> list[float] | None:
    """Gaussian elimination with partial pivoting for small dense systems."""
    n = len(b)
    mat = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(mat[r][col]))
        if abs(mat[pivot_row][col]) < 1e-12:
            return None
        mat[col], mat[pivot_row] = mat[pivot_row], mat[col]
        pivot = mat[col][col]
        for j in range(col, n + 1):
            mat[col][j] /= pivot
        for r in range(n):
            if r == col:
                continue
            factor = mat[r][col]
            for j in range(col, n + 1):
                mat[r][j] -= factor * mat[col][j]
    return [mat[i][n] for i in range(n)]


def _fit_ridge(x: list[list[float]], y: list[float], alpha: float) -> list[float] | None:
    """Fit ridge regression with intercept (intercept unpenalized)."""
    p = len(x[0])  # includes bias column at index 0
    xtx = [[0.0] * p for _ in range(p)]
    xty = [0.0] * p
    for row, yi in zip(x, y):
        for i in range(p):
            xty[i] += row[i] * yi
            ri = row[i]
            for j in range(p):
                xtx[i][j] += ri * row[j]
    for i in range(1, p):
        xtx[i][i] += alpha
    return _solve_linear_system(xtx, xty)


def _predict(weights: list[float], row: list[float]) -> float:
    return sum(w * v for w, v in zip(weights, row))


def _features(series: dict[datetime, float], issue_dt: datetime) -> list[float] | None:
    vals: list[float] = []
    for lag in LAGS:
        key = issue_dt - timedelta(hours=lag)
        if key not in series:
            return None
        vals.append(series[key])
    hour = issue_dt.hour
    angle = 2.0 * math.pi * (hour / 24.0)
    # bias + lags + cyclical hour
    return [1.0, *vals, math.sin(angle), math.cos(angle)]


def _build_hourly_map(
    observations: Sequence[ObservationRecord],
    as_of_utc: datetime,
) -> tuple[dict[datetime, float], str | None]:
    cutoff = as_of_utc.astimezone(timezone.utc)
    hourly: dict[datetime, float] = {}
    unit: str | None = None
    for obs in observations:
        if obs.value is None or not math.isfinite(obs.value) or obs.value < 0:
            continue
        if obs.quality_flags:
            continue
        # A one-hour sample is available only once its interval has closed.
        # IST hour boundaries are UTC :30; never require a UTC :00 timestamp.
        ts = obs.period_end_utc.astimezone(timezone.utc)
        if ts > cutoff or obs.observed_at_utc.astimezone(timezone.utc) > cutoff:
            continue
        if obs.period_end_utc - obs.period_start_utc != timedelta(hours=1):
            continue
        if unit is not None and unit != obs.unit:
            continue
        hourly[ts] = float(obs.value)
        if unit is None:
            unit = obs.unit
    return hourly, unit


def run_experimental_forecast(
    *,
    city_id: str,
    station_id: str,
    parameter_id: str,
    observations: Sequence[ObservationRecord],
    as_of_utc: datetime,
    provenance: str,
    min_train_samples: int = 24,
    min_holdout_samples: int = 6,
    ridge_alpha: float = 1.0,
) -> ExperimentalForecastResponse:
    cutoff = as_of_utc.astimezone(timezone.utc)
    series, unit = _build_hourly_map(observations, cutoff)
    sorted_times = sorted(series.keys())
    horizons_out: list[HorizonForecast] = []

    for h in HORIZONS:
        # Build strictly contiguous (issue, target) supervised examples <= cutoff
        examples: list[tuple[datetime, datetime, list[float], float, float]] = []
        for issue_dt in sorted_times:
            target_dt = issue_dt + timedelta(hours=h)
            if target_dt > cutoff or any(
                issue_dt + timedelta(hours=step) not in series
                for step in range(1, h + 1)
            ):
                continue
            feats = _features(series, issue_dt)
            if feats is None:
                continue
            y_target = series[target_dt]
            y_persist = series[issue_dt]
            examples.append((issue_dt, target_dt, feats, y_target, y_persist))

        needed = min_train_samples + min_holdout_samples
        if len(examples) < needed:
            horizons_out.append(HorizonForecast(
                horizon_hours=h,
                status="insufficient_data",
                unit=unit,
                reason=f"Need >= {needed} contiguous hourly examples (train {min_train_samples} + holdout {min_holdout_samples}); found {len(examples)}.",
            ))
            continue

        # Chronological split: train strictly before holdout target period
        split_idx = max(min_train_samples, int(len(examples) * 0.75))
        if len(examples) - split_idx < min_holdout_samples:
            split_idx = len(examples) - min_holdout_samples
        holdout = examples[split_idx:]
        holdout_start_issue = holdout[0][0]
        # Ensure zero target leakage: every train example's target_dt < holdout_start_issue
        train = [ex for ex in examples[:split_idx] if ex[1] <= holdout_start_issue]
        if len(train) < min_train_samples:
            horizons_out.append(HorizonForecast(
                horizon_hours=h,
                status="insufficient_data",
                unit=unit,
                reason=f"Strict non-overlapping train set has {len(train)} examples (need {min_train_samples}).",
            ))
            continue

        x_train = [ex[2] for ex in train]
        y_train = [ex[3] for ex in train]
        weights = _fit_ridge(x_train, y_train, ridge_alpha)
        if weights is None:
            horizons_out.append(HorizonForecast(
                horizon_hours=h,
                status="insufficient_data",
                unit=unit,
                reason="Ridge linear system was singular.",
            ))
            continue

        abs_errors: list[float] = []
        sq_errors: list[float] = []
        persist_abs_errors: list[float] = []
        for _issue, _target, feats, y_true, y_persist in holdout:
            pred = max(0.0, _predict(weights, feats))
            err = abs(y_true - pred)
            abs_errors.append(err)
            sq_errors.append(err * err)
            persist_abs_errors.append(abs(y_true - y_persist))

        mae = sum(abs_errors) / len(abs_errors)
        rmse = math.sqrt(sum(sq_errors) / len(sq_errors))
        persist_mae = sum(persist_abs_errors) / len(persist_abs_errors)
        beats = mae < persist_mae
        sorted_err = sorted(abs_errors)
        p90_idx = min(len(sorted_err) - 1, max(0, math.ceil(0.9 * len(sorted_err)) - 1))
        band_hw = sorted_err[p90_idx]

        # Issue forecast from the latest contiguous point <= cutoff
        latest_issue: datetime | None = None
        latest_feats: list[float] | None = None
        if sorted_times:
            cand = sorted_times[-1]
            f = _features(series, cand)
            if f is not None and cand == cutoff:
                latest_issue = cand
                latest_feats = f

        pred_val: float | None = None
        persist_val: float | None = None
        target_time: datetime | None = None
        band_lo: float | None = None
        band_hi: float | None = None
        if latest_issue is not None and latest_feats is not None:
            # Refit on all available examples <= cutoff for the issue forecast
            all_weights = _fit_ridge([ex[2] for ex in examples], [ex[3] for ex in examples], ridge_alpha) or weights
            pred_val = round(max(0.0, _predict(all_weights, latest_feats)), 2)
            persist_val = round(series[latest_issue], 2)
            target_time = latest_issue + timedelta(hours=h)
            band_lo = round(max(0.0, pred_val - band_hw), 2)
            band_hi = round(pred_val + band_hw, 2)

        horizons_out.append(HorizonForecast(
            horizon_hours=h,
            status="ok" if pred_val is not None else "insufficient_data",
            issue_time_utc=latest_issue,
            target_time_utc=target_time,
            predicted_value=pred_val,
            persistence_value=persist_val,
            empirical_band_low=band_lo,
            empirical_band_high=band_hi,
            empirical_band_half_width=round(band_hw, 2),
            train_samples=len(train),
            holdout_samples=len(holdout),
            train_start_utc=train[0][0],
            train_end_utc=train[-1][1],
            holdout_start_utc=holdout[0][0],
            holdout_end_utc=holdout[-1][1],
            mae=round(mae, 3),
            rmse=round(rmse, 3),
            persistence_mae=round(persist_mae, 3),
            beats_persistence=beats,
            benchmark_label="beats_persistence" if beats else "not_better_than_persistence",
            unit=unit,
            reason=None if pred_val is not None else "Cutoff lacks a completed measurement and contiguous lag history; forecast withheld.",
        ))

    any_ok = any(h.status == "ok" for h in horizons_out)
    return ExperimentalForecastResponse(
        status="ok" if any_ok else "insufficient_data",
        city_id=city_id,
        station_id=station_id,
        parameter_id=parameter_id,
        unit=unit,
        as_of_utc=cutoff,
        available_hourly_points=len(series),
        horizons=horizons_out,
        provenance=provenance,
    )
