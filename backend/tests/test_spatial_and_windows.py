from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from app.forecast_windows import evaluate_windows
from tools.benchmark_forecast import weather_context
from tools.benchmark_spatial import validate

def test_spatial_leaves_out_station_and_never_crosses_time():
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    stations=[SimpleNamespace(station_id=str(i),name=str(i),latitude=13.0,longitude=80.0+i*.01) for i in range(3)]
    obs=[SimpleNamespace(station_id=str(i),parameter_id="pm25",value=v,quality_flags=[],period_end_utc=t,observed_at_utc=t) for i,v in enumerate([10.,20.,30.])]
    obs.append(SimpleNamespace(station_id="0",parameter_id="pm25",value=999.,quality_flags=[],period_end_utc=t+timedelta(hours=1),observed_at_utc=t+timedelta(hours=1)))
    result=validate(SimpleNamespace(stations=stations,observations=obs))[0]
    assert result["eligible"]==3 and result["total_targets"]==4
    first=next(s for s in result["stations"] if s["station_id"]=="0")
    assert first["eligible"]==1 and first["nearest_station"]["mae"]==10
    assert first["network_mean"]["mae"]==15

def test_window_requires_every_hour_and_does_not_rank():
    issue=datetime(2026,1,1,tzinfo=timezone.utc)
    series={"metrics":[{"horizon_hours":h,"samples":8,"beats_persistence":h!=3} for h in range(1,5)],
            "forecast":[{"horizon_hours":h,"target_time_utc":(issue+timedelta(hours=h)).isoformat(),
                         "q50":10+h,"persistence":20} for h in range(1,5)]}
    result=evaluate_windows(series,issue.isoformat(),2)
    assert len(result)==3
    assert result[0]["mean_hourly_medians"]==11.5
    assert result[0]["status"]=="experimental_comparison_only"
    assert result[0]["start_utc"]==issue.isoformat()
    assert result[1]["mean_hourly_medians"] is None
    assert result[2]["mean_hourly_medians"] is None
    series["forecast"].pop(1)
    assert evaluate_windows(series,issue.isoformat(),2)[0]["status"]=="insufficient_evidence"

def test_weather_context_never_uses_current_or_future_hour():
    issue=datetime(2026,1,1,tzinfo=timezone.utc)
    rows={issue+timedelta(hours=h):{"wind":h} for h in range(-3,3)}
    assert weather_context(("wind",),rows,issue,3)=={"wind":[-3,-2,-1]}

def test_spatial_validation_real_report_and_missing_windows(tmp_path):
    from fastapi.testclient import TestClient
    from app.config import get_settings
    from app.main import create_app
    cfg=get_settings().model_copy(update={"pretrained_report_path":tmp_path/"missing.json"})
    client=TestClient(create_app(cfg))
    city=client.get("/api/v1/cities").json()["items"][0]
    station=client.get("/api/v1/stations",params={"city_id":city["city_id"]}).json()["items"][0]
    params={"city_id":city["city_id"],"station_id":station["station_id"],"parameter_id":station["parameters"][0]}
    spatial=client.get("/api/v1/spatial/validation",params={"city_id":params["city_id"],"parameter_id":params["parameter_id"]})
    assert spatial.status_code==200
    if cfg.spatial_report_path.exists():
        assert spatial.json()["status"]=="available"
        assert spatial.json()["result"]["eligible"]>0
    assert client.get("/api/v1/forecast/windows",params=params).json()["windows"]==[]



def test_weather_comparison_endpoint_missing_and_available(tmp_path):
    import json
    from fastapi.testclient import TestClient
    from app.config import get_settings
    from app.main import create_app
    cfg=get_settings().model_copy(update={"weather_comparison_path":tmp_path/"weather.json"})
    client=TestClient(create_app(cfg))
    city=client.get("/api/v1/cities").json()["items"][0]
    parameter=client.get("/api/v1/parameters",params={"city_id":city["city_id"]}).json()["items"][0]
    params={"city_id":city["city_id"],"parameter_id":parameter["parameter_id"]}
    assert client.get("/api/v1/forecast/weather-validation",params=params).json()["status"]=="unavailable"
    row={"parameter_id":params["parameter_id"],"horizons":[]}
    cfg.weather_comparison_path.write_text(json.dumps({"city_id":params["city_id"],"kind":"retrospective_weather_candidate_comparison","parameters":[row]}),encoding="utf-8")
    result=client.get("/api/v1/forecast/weather-validation",params=params).json()
    assert result["status"]=="available" and result["result"]==row
