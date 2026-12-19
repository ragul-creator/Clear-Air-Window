"""Download a bounded, provenance-preserving training archive without altering replay evidence.
Run from repository root; set CAW_XKDR_API_KEY privately (or the provider's public demo key).
"""
from __future__ import annotations
import argparse, hashlib, json, os, urllib.parse, urllib.request, urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "replay.env"
XKDR = "https://airquality.xkdr.org"
WEATHER = "https://archive-api.open-meteo.com/v1/archive"
WEATHER_FIELDS = ("temperature_2m", "relative_humidity_2m", "precipitation", "surface_pressure",
                  "wind_speed_10m", "wind_direction_10m")

def request_json(url, params, key=None):
    query = urllib.parse.urlencode(params, doseq=True)
    headers = {"Accept": "application/json", "User-Agent": "Clear-Air-Window archive research"}
    if key:
        headers["Authorization"] = "Bearer " + key
    request = urllib.request.Request(url + "?" + query, headers=headers)
    with urllib.request.urlopen(request, timeout=45) as response:
        body = response.read()
        if response.headers.get("X-Truncated", "").lower() == "true":
            raise ValueError("Provider truncated request; narrow interval")
        return body, json.loads(body), response.headers.get("X-Row-Count")

def save_raw(directory, name, body, params, entries, rows=None):
    path = directory / name
    if path.exists() and path.read_bytes() != body:
        raise FileExistsError(f"Refusing to replace immutable evidence {name}; choose new output directory")
    if not path.exists():
        path.write_bytes(body)
    entries.append({"file": name, "sha256": hashlib.sha256(body).hexdigest(),
                    "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                    "query": params, "rows": rows})

def slices(start, end, days):
    while start < end:
        stop = min(start + timedelta(days=days), end)
        yield start, stop - timedelta(days=1)
        start = stop

def collect(days_before, output=None):
    cfg = dict(line.split("=", 1) for line in CONFIG.read_text(encoding="utf-8").splitlines()
               if line and not line.startswith("#") and "=" in line)
    key = os.environ.get("CAW_XKDR_API_KEY", "").strip()
    if not key:
        raise RuntimeError("CAW_XKDR_API_KEY is not configured; no credentials are stored by this script")
    city = cfg["CAW_REPLAY_CITY"]
    start = date.fromisoformat(cfg["CAW_REPLAY_START_IST"][:10]) - timedelta(days=days_before)
    end = date.fromisoformat(cfg["CAW_REPLAY_END_IST"][:10])
    directory = Path(output) if output else ROOT / "research" / "forecast_data" / f"{city.lower().replace(' ', '-')}_{start}_{end}"
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = directory / "manifest.json"
    if manifest_path.exists():
        raise FileExistsError("Archive already completed; refuse to replace manifest")
    files = []
    station_params = {"city":city, "source":"cpcb_caaqm","format":"json"}
    body, catalog, _ = request_json(XKDR + "/v1/stations", station_params, key)
    stations = [s for s in catalog.get("data", []) if s.get("source") == "cpcb_caaqm"
                and s.get("city_name") == city and isinstance(s.get("latitude"), (int,float))
                and isinstance(s.get("longitude"), (int,float))]
    if not stations:
        raise ValueError("No coordinate-bearing stations from provider")
    save_raw(directory, "stations.json", body, station_params, files, len(stations))
    params = sorted({p for s in stations for p in s.get("parameters", []) if p in ("PM2.5", "PM10")})
    if not params:
        raise ValueError("No supported particle parameters")
    n = 0
    for a,b in slices(start,end,7):
        for parameter in params:
            q = {"city":city,"source":"cpcb_caaqm","parameter":parameter,"start":str(a),
                 "end":str(b),"agg":"raw","format":"json"}
            raw, data, _ = request_json(XKDR + "/v1/measurements", q, key)
            meta = data.get("meta", {})
            if meta.get("truncated") or meta.get("agg") != "raw" or meta.get("filters", {}).get("source") != "cpcb_caaqm":
                raise ValueError("Invalid or incomplete raw archive response")
            records = data.get("data")
            if not isinstance(records,list):
                raise ValueError("Missing data list")
            name = f"{a}_{b}_{parameter.replace('.','')}.json"
            save_raw(directory,name,raw,q,files,len(records))
            n += len(records)
            print(f"{a}..{b} {parameter}: {len(records)} rows",flush=True)
    lat = (min(s["latitude"] for s in stations)+max(s["latitude"] for s in stations))/2
    lon = (min(s["longitude"] for s in stations)+max(s["longitude"] for s in stations))/2
    weather_status = "unavailable"
    weather_params = {"latitude":lat,"longitude":lon,"start_date":str(start),"end_date":str(end-timedelta(days=1)),
                      "hourly":",".join(WEATHER_FIELDS),"timezone":"Asia/Kolkata","wind_speed_unit":"ms"}
    try:
        raw, result, _ = request_json(WEATHER, weather_params)
        hour = result.get("hourly", {})
        times = hour.get("time", [])
        if not times or any(len(hour.get(f, [])) != len(times) for f in WEATHER_FIELDS):
            raise ValueError("Invalid weather response")
        save_raw(directory,"weather.json",raw,weather_params,files,len(times))
        weather_status = "ok"
        print(f"Regional historical weather: {len(times)} hours",flush=True)
    except (urllib.error.URLError, ValueError, TimeoutError) as exc:
        print("Weather unavailable:",type(exc).__name__,flush=True)
    result = {"city":city,"start_ist":str(start)+"T00:00:00","end_exclusive_ist":str(end)+"T00:00:00",
              "station_count":len(stations),"raw_pollution_rows":n,"weather_status":weather_status,
              "kind":"historical_training_archive","source":"XKDR Forum / CPCB CAAQM",
              "license":"CC BY 4.0","weather_source":"Open-Meteo historical weather, regional modeled context; not local measured weather",
              "files":files}
    manifest_path.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(f"Archive: {directory.relative_to(ROOT) if directory.is_relative_to(ROOT) else directory}; raw rows {n}; weather {weather_status}",flush=True)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--days-before",type=int,default=30,choices=range(1,91))
    p.add_argument("--output",type=Path)
    args = p.parse_args()
    collect(args.days_before,args.output)

