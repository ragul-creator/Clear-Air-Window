"""Local handler smoke test: API Gateway-shaped requests, no AWS SDK or service call."""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "infra" / "build" / "replay-api"
# Only staged audited configuration controls this test.
for key in list(os.environ):
    if key.startswith("CAW_"):
        os.environ.pop(key)
sys.path.insert(0, str(STAGE))
from lambda_handler import handler

def request(path: str, query: dict | None = None, method: str = "GET", body=None):
    event = {
        "version": "2.0", "routeKey": f"{method} {path}", "rawPath": path,
        "rawQueryString": urlencode(query or {}, doseq=True),
        "headers": {"host": "localhost", "content-type": "application/json"},
        "requestContext": {"stage": "$default", "http": {
            "method": method, "path": path, "protocol": "HTTP/1.1",
            "sourceIp": "127.0.0.1", "userAgent": "local-test"
        }},
        "isBase64Encoded": False, "body": json.dumps(body) if body is not None else None,
    }
    response = handler(event, {})
    assert response["statusCode"] == 200, (path, response)
    return json.loads(response["body"])

if __name__ == "__main__":
    health = request("/api/v1/health")
    assert health["mode"] == "historical_replay_only"
    assert health["valid_observations"] > 0 and not health["live_mode_enabled"]
    city = request("/api/v1/cities")["items"][0]
    param = request("/api/v1/parameters", {"city_id": city["city_id"]})["items"][0]
    latest = request("/api/v1/observations/latest", {"city_id": city["city_id"], "parameter_id": param["parameter_id"]})
    assert latest["items"]
    common = {"city_id": city["city_id"], "parameter_id": param["parameter_id"],
              "from": city["window_start_utc"], "to": city["window_end_utc"], "as_of": city["window_end_utc"]}
    quality = request("/api/v1/quality", common)
    assert len(quality["stations"]) == health["catalog_stations"]
    assert quality["network"]["valid_bins_total"] > 0
    ids = [row["station_id"] for row in quality["stations"] if row["valid_count"] > 0][:2]
    analytics = request("/api/v1/analytics", {**common, "station_ids": ids})
    assert len(analytics["stations"]) == len(ids)
    assert all(st["count"] + st["missing_count"] + st["flagged_count"] == st["expected_hours"] for st in analytics["stations"])
    if (STAGE/"backend"/"data"/"chronos_report.json").is_file():
        spatial=request("/api/v1/spatial/validation",{"city_id":city["city_id"],"parameter_id":param["parameter_id"]})
        assert spatial["status"]=="available" and spatial["result"]["eligible"]>0
        weather=request("/api/v1/forecast/weather-validation",{"city_id":city["city_id"],"parameter_id":param["parameter_id"]})
        assert weather["status"]=="available" and weather["result"]["horizons"]
        forecasts=json.loads((STAGE/"backend"/"data"/"chronos_report.json").read_text(encoding="utf-8"))
        station=next(s for s in forecasts["series"] if s["forecast"])
        query={"city_id":city["city_id"],"parameter_id":station["parameter_id"],"station_id":station["station_id"]}
        forecast=request("/api/v1/forecast/pretrained",query)
        assert forecast["status"]=="available" and forecast["series"]["forecast"]
        calibrated=request("/api/v1/forecast/calibration",query)
        assert calibrated["status"]=="available"
        windows=request("/api/v1/forecast/windows",{**query,"duration_hours":2})
        assert windows["windows"]
        print("Staged forecast, weather, calibration, spatial and planner evidence endpoints passed.")
    print("HTTP API v2 handler smoke passed:", health["valid_observations"], "audited observations;", city["display_name"])
