"""Retrospective forecast-window evidence; not an operational recommendation engine."""
from datetime import datetime, timedelta
import math
from statistics import mean

def evaluate_windows(series: dict, issue_utc: str, duration_hours: int) -> list[dict]:
    if duration_hours < 1:
        raise ValueError("Window duration must be at least one hour")
    issue = datetime.fromisoformat(issue_utc)
    if issue.tzinfo is None:
        raise ValueError("Forecast cutoff must be timezone-aware")
    metrics = {m["horizon_hours"]: m for m in series["metrics"]}
    points = {p["horizon_hours"]: p for p in series["forecast"]}
    result=[]
    for first in range(1, max(points,default=0)-duration_hours+2):
        horizons=range(first,first+duration_hours)
        end=issue+timedelta(hours=first+duration_hours-1)
        start=issue+timedelta(hours=first-1)
        reasons=[]
        medians=[]
        persistence=[]
        for h in horizons:
            p=points.get(h)
            m=metrics.get(h)
            if p is None or m is None:
                reasons.append("MISSING_HOURLY_FORECAST")
                continue
            if datetime.fromisoformat(p["target_time_utc"])!=issue+timedelta(hours=h):
                reasons.append("INCONSISTENT_TARGET_TIMESTAMP")
                continue
            if not m.get("beats_persistence") or m.get("samples",0)<5:
                reasons.append("HORIZON_BENCHMARK_NOT_MET")
                continue
            if not all(isinstance(p.get(k),(int,float)) and math.isfinite(p[k]) and p[k]>=0
                       for k in ("q50","persistence")):
                reasons.append("INVALID_CONCENTRATION")
                continue
            medians.append(p["q50"])
            persistence.append(p["persistence"])
        eligible=not reasons and len(medians)==duration_hours
        result.append({"start_utc":start.isoformat(),"end_utc":end.isoformat(),
                       "duration_hours":duration_hours,
                       "status":"experimental_comparison_only" if eligible else "insufficient_evidence",
                       "mean_hourly_medians":mean(medians) if eligible else None,
                       "persistence_mean":mean(persistence) if eligible else None,
                       "reasons":sorted(set(reasons))})
    return result


def attach_calibrated_windows(windows: list[dict], calibration: dict, primary: dict) -> None:
    """Add experimental interval evidence only when archive, cutoff and median agree."""
    meta=calibration.get("report",{})
    if calibration.get("status")!="available" or any(meta.get(k)!=primary.get(k) for k in ("archive_sha256","as_of_utc","model")):
        return
    if not all(isinstance(meta.get(k),(int,float)) and math.isfinite(meta[k]) for k in ("nominal_coverage",)):
        return
    rows={(w["first_horizon"],w["duration_hours"]):w for w in calibration["series"]["windows"]}
    issue=datetime.fromisoformat(primary["as_of_utc"])
    for window in windows:
        if window["status"]!="experimental_comparison_only": continue
        first=int((datetime.fromisoformat(window["start_utc"])-issue).total_seconds()/3600)+1
        row=rows.get((first,window["duration_hours"]))
        if not row or not row.get("test_samples"): continue
        values=[row.get(k) for k in ("lower","median","upper","test_coverage_expanded")]
        if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in values): continue
        lower,median,upper,coverage=values
        if not 0<=lower<=median<=upper or not 0<=coverage<=1: continue
        if not math.isclose(median,window["mean_hourly_medians"],rel_tol=1e-4,abs_tol=1e-3): continue
        window["calibrated_interval"]={"lower":lower,"upper":upper,"nominal_coverage":meta["nominal_coverage"],
                                       "calibration_samples":row["calibration_samples"],"test_samples":row["test_samples"],
                                       "test_coverage":coverage}
