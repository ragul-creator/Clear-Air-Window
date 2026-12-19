"""Bounded smoke test for an approved deployed API. Does not create resources."""
from __future__ import annotations
import argparse
import json
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from build_frontend_release import validated_api_url

def check(base: str, origin: str) -> None:
    parsed=urlsplit(origin)
    if parsed.scheme not in ("http","https") or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValueError("Specify exact approved frontend origin with no path or credentials")
    def get(path,params=None):
        url=base+path+("?" + urlencode(params) if params else "")
        request=Request(url,headers={"Origin":origin,"Accept":"application/json"})
        with urlopen(request,timeout=25) as response:
            if response.headers.get("Access-Control-Allow-Origin")!=origin:
                raise RuntimeError("API CORS does not permit the approved origin")
            payload=response.read(2_000_000)
            return json.loads(payload)
    health=get("/health")
    if health["mode"]!="historical_replay_only" or health["live_mode_enabled"] or health["valid_observations"]<1:
        raise RuntimeError("Unexpected API data mode or replay readiness")
    city=get("/cities")["items"][0]
    parameter=get("/parameters",{"city_id":city["city_id"]})["items"][0]
    query={"city_id":city["city_id"],"parameter_id":parameter["parameter_id"]}
    stations=get("/stations",query)["items"]
    if not stations: raise RuntimeError("No station registry")
    for path in ("/spatial/validation","/forecast/weather-validation"):
        if get(path,query)["status"]!="available": raise RuntimeError(f"Missing report: {path}")
    for station in stations:
        sq={**query,"station_id":station["station_id"]}
        data=get("/forecast/pretrained",sq)
        if data["status"]=="available" and data["series"]["forecast"]:
            if get("/forecast/calibration",sq)["status"]!="available": raise RuntimeError("Missing calibration artifact")
            if not get("/forecast/windows",{**sq,"duration_hours":2})["windows"]: raise RuntimeError("Missing window evidence")
            print("Deployed replay, station catalog, model reports, planner and CORS passed")
            return
    raise RuntimeError("No eligible archived forecast series")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--api-base",required=True)
    p.add_argument("--origin",required=True)
    args=p.parse_args()
    check(validated_api_url(args.api_base),args.origin)
