from datetime import datetime, timezone, timedelta
from tools.calibrate_forecast import radius, calibrated_stats, mean_window
from app.forecast_windows import attach_calibrated_windows

def test_finite_sample_quantile_requires_enough_cases():
    assert radius(list(range(8)),.9) is None
    assert radius(list(range(9)),.9)==8
    assert radius([0]*19,.9)==0

def test_calibration_scores_do_not_use_test_errors():
    cal=[(15,5,8,10,7)]*9
    test=[(100,5,8,10,7)]
    stats=calibrated_stats(cal,test,(5,8,10),.9)
    assert stats["expansion"]==5
    assert stats["upper"]==15 and stats["lower"]==0
    assert stats["test_coverage_expanded"]==0 and stats["test_samples"]==1

def test_window_uses_complete_same_origin_values():
    points={1:(1,2,3),2:(3,4,5)}
    assert mean_window(points,{1:3,2:5},1,2,6)==(4,3,3,3,6)
    assert mean_window(points,{1:3,2:None},1,2,6) is None
    assert mean_window(points,None,1,2,6)==(3,3,3)

def test_attach_interval_requires_matching_artifact_and_median():
    issue=datetime(2026,1,1,tzinfo=timezone.utc)
    w={"start_utc":issue.isoformat(),"duration_hours":2,"status":"experimental_comparison_only","mean_hourly_medians":5.0}
    primary={"archive_sha256":"example","as_of_utc":issue.isoformat(),"model":"fixture"}
    row={"first_horizon":1,"duration_hours":2,"lower":1,"median":5,"upper":8,"test_coverage_expanded":.8,"test_samples":5,"calibration_samples":12}
    c={"status":"available","report":{**primary,"nominal_coverage":.9},"series":{"windows":[row]}}
    attach_calibrated_windows([w],c,primary)
    assert w["calibrated_interval"]["upper"]==8
    w.pop("calibrated_interval")
    row["median"]=6
    attach_calibrated_windows([w],c,primary)
    assert "calibrated_interval" not in w
    row["median"]=5
    c["report"]["archive_sha256"]="mismatch"
    attach_calibrated_windows([w],c,primary)
    assert "calibrated_interval" not in w

def test_calibration_endpoint_missing(tmp_path):
    from fastapi.testclient import TestClient
    from app.config import get_settings
    from app.main import create_app
    cfg=get_settings().model_copy(update={"calibration_report_path":tmp_path/"missing.json"})
    client=TestClient(create_app(cfg))
    city=client.get("/api/v1/cities").json()["items"][0]
    station=client.get("/api/v1/stations",params={"city_id":city["city_id"]}).json()["items"][0]
    query={"city_id":city["city_id"],"station_id":station["station_id"],"parameter_id":station["parameters"][0]}
    assert client.get("/api/v1/forecast/calibration",params=query).json()["status"]=="unavailable"
