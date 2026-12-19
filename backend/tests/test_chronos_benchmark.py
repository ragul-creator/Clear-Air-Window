from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from tools.benchmark_forecast import build_jobs, metrics

def test_jobs_do_not_consume_future_observations():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = start + timedelta(hours=96)
    observations = []
    for i in range(1,97):
        hour = start+timedelta(hours=i)
        observations.append(SimpleNamespace(station_id="example", parameter_id="pm25",
            value=float(i), quality_flags=[], period_end_utc=hour, observed_at_utc=hour))
    data = SimpleNamespace(observations=observations,window_start_utc=start,window_end_utc=end)
    jobs=list(build_jobs(data,24,24,12,3))
    assert jobs
    for key,issue,history,actuals,final in jobs:
        assert history[-1] == (issue-start).total_seconds()/3600
        if final:
            assert all(value is None for value in actuals)
        else:
            assert actuals[0] == history[-1]+1

def test_metrics_require_evidence_and_compare_same_actuals():
    rows=[(10,7,9,12,15)]*5
    scores=metrics(rows)
    assert scores["mae"]==1 and scores["persistence_mae"]==5
    assert scores["interval_coverage"]==1 and scores["beats_persistence"]
    assert not metrics(rows[:4])["beats_persistence"]
    assert metrics([])["mae"] is None


def test_pretrained_endpoint_is_explicit_about_missing_report(tmp_path):
    from fastapi.testclient import TestClient
    from app.config import get_settings
    from app.main import create_app
    cfg=get_settings().model_copy(update={"pretrained_report_path":tmp_path/"report.json"})
    client=TestClient(create_app(cfg))
    city=client.get("/api/v1/cities").json()["items"][0]
    station=client.get("/api/v1/stations",params={"city_id":city["city_id"]}).json()["items"][0]
    params={"city_id":city["city_id"],"station_id":station["station_id"],"parameter_id":station["parameters"][0]}
    response=client.get("/api/v1/forecast/pretrained",params=params)
    assert response.status_code==200 and response.json()["status"]=="unavailable"
    import json
    series={"station_id":params["station_id"],"parameter_id":params["parameter_id"],"metrics":[],"forecast":[]}
    cfg.pretrained_report_path.write_text(json.dumps({"city_id":params["city_id"],"kind":"retrospective_zero_shot","series":[series]}),encoding="utf-8")
    result=client.get("/api/v1/forecast/pretrained",params=params).json()
    assert result["status"]=="available" and result["series"]==series
    assert "series" not in result["report"]

