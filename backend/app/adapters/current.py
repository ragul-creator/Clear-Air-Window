"""M6 Current evidence adapters: OpenAQ v3 (measured) and Open-Meteo CAMS global (modeled).

Separated strictly from archived Phase 0 replay observations.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
import time
import unicodedata
from typing import Any

import httpx
from pydantic import BaseModel, Field, SecretStr

OPENAQ_ATTRIBUTION = "OpenAQ v3 (provider-reported station observations)"
OPENMETEO_ATTRIBUTION = "Copernicus Atmosphere Monitoring Service (CAMS) via Open-Meteo Air Quality API"

_PARAM_MAP = {
    "pm25": ("pm25", "pm2.5"),
    "pm10": ("pm10",),
}

_OPENMETEO_FIELD = {
    "pm25": "pm2_5",
    "pm10": "pm10",
}


class CurrentMeasuredStation(BaseModel):
    location_id: int
    name: str
    provider: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    sensor_id: int | None = None
    parameter_id: str
    value: float | None = None
    unit: str | None = None
    observed_at_utc: datetime | None = None
    age_seconds: int | None = None
    status: str  # valid | stale | rejected | no_data
    license: str | None = None
    attribution: str | None = None
    reason: str | None = None


class CurrentMeasuredResponse(BaseModel):
    kind: str = "current_measured_observation"
    status: str  # ok | key_missing | empty | rate_limited | unavailable | disabled
    city_id: str
    parameter_id: str
    fetched_at_utc: datetime
    freshness_seconds: int
    cached: bool = False
    items: list[CurrentMeasuredStation] = Field(default_factory=list)
    total: int = 0
    message: str | None = None
    source: str = "openaq_v3"
    attribution: str = OPENAQ_ATTRIBUTION


class ModelForecastPoint(BaseModel):
    time_utc: datetime
    value: float | None = None
    unit: str | None = None


class CurrentModelResponse(BaseModel):
    kind: str = "current_provider_model_cams"
    status: str  # ok | unavailable | disabled | error
    city_id: str
    parameter_id: str
    fetched_at_utc: datetime
    cached: bool = False
    model_domain: str = "cams_global"
    resolution_note: str = "~45 km / 3-hour underlying CAMS global model, interpolated hourly. NOT station data, NOT own AI, NOT street estimates."
    requested_lat: float
    requested_lon: float
    grid_lat: float | None = None
    grid_lon: float | None = None
    unit: str | None = None
    current_value: float | None = None
    current_time_utc: datetime | None = None
    hourly: list[ModelForecastPoint] = Field(default_factory=list)
    message: str | None = None
    source: str = "open_meteo_cams_global"
    attribution: str = OPENMETEO_ATTRIBUTION


class _TTLCache:
    def __init__(self) -> None:
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str, ttl_seconds: int) -> Any | None:
        if ttl_seconds <= 0:
            return None
        entry = self._store.get(key)
        if not entry:
            return None
        ts, val = entry
        if (time.monotonic() - ts) > ttl_seconds:
            self._store.pop(key, None)
            return None
        return val

    def set(self, key: str, value: Any) -> None:
        if len(self._store) > 64:
            self._store.clear()
        self._store[key] = (time.monotonic(), value)


_CACHE = _TTLCache()


def clear_current_cache() -> None:
    _CACHE._store.clear()


def _pm_unit_ok(unit: Any) -> bool:
    if not isinstance(unit, str):
        return False
    normalized = unicodedata.normalize("NFKC", unit).lower().replace(" ", "").replace("\u03bc", "u")
    return normalized == "ug/m3"


def _valid_number(value: Any) -> bool:
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def _parse_utc(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def fetch_openaq_current(
    *,
    city_id: str,
    bbox_wgs84: list[float] | None,
    parameter_id: str,
    api_key: SecretStr | None,
    base_url: str = "https://api.openaq.org/v3",
    timeout_seconds: float = 10.0,
    cache_ttl_seconds: int = 300,
    max_locations: int = 25,
    freshness_seconds: int = 7200,
    transport: httpx.BaseTransport | None = None,
    now_utc: datetime | None = None,
) -> CurrentMeasuredResponse:
    now = now_utc or datetime.now(timezone.utc)
    key_val = api_key.get_secret_value().strip() if api_key else ""
    if not key_val:
        return CurrentMeasuredResponse(
            status="key_missing",
            city_id=city_id,
            parameter_id=parameter_id,
            fetched_at_utc=now,
            freshness_seconds=freshness_seconds,
            message="OpenAQ API key (CAW_OPENAQ_API_KEY) is not configured on the server.",
        )

    if not bbox_wgs84 or len(bbox_wgs84) != 4:
        return CurrentMeasuredResponse(
            status="unavailable",
            city_id=city_id,
            parameter_id=parameter_id,
            fetched_at_utc=now,
            freshness_seconds=freshness_seconds,
            message="City bounding box is unavailable for OpenAQ discovery.",
        )

    cache_key = f"openaq:{city_id}:{parameter_id}"
    if transport is None:
        cached = _CACHE.get(cache_key, cache_ttl_seconds)
        if cached is not None:
            return cached.model_copy(update={"cached": True})

    min_lon, min_lat, max_lon, max_lat = bbox_wgs84
    bbox_param = f"{min_lon},{min_lat},{max_lon},{max_lat}"
    headers = {"X-API-Key": key_val, "Accept": "application/json"}
    target_names = _PARAM_MAP.get(parameter_id.lower(), (parameter_id.lower(),))
    items: list[CurrentMeasuredStation] = []
    deadline = time.monotonic() + 2 * timeout_seconds
    partial = False

    try:
        with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
            resp = client.get(
                f"{base_url.rstrip('/')}/locations",
                params={"bbox": bbox_param, "limit": min(max_locations, 100), "page": 1},
                headers=headers,
            )
            if resp.status_code == 429:
                return CurrentMeasuredResponse(
                    status="rate_limited",
                    city_id=city_id,
                    parameter_id=parameter_id,
                    fetched_at_utc=now,
                    freshness_seconds=freshness_seconds,
                    message="OpenAQ API rate limit reached (HTTP 429). Try again later.",
                )
            if resp.status_code in (401, 403):
                return CurrentMeasuredResponse(
                    status="unavailable",
                    city_id=city_id,
                    parameter_id=parameter_id,
                    fetched_at_utc=now,
                    freshness_seconds=freshness_seconds,
                    message=f"OpenAQ authentication failed (HTTP {resp.status_code}). Check CAW_OPENAQ_API_KEY.",
                )
            if resp.status_code >= 400:
                return CurrentMeasuredResponse(
                    status="unavailable",
                    city_id=city_id,
                    parameter_id=parameter_id,
                    fetched_at_utc=now,
                    freshness_seconds=freshness_seconds,
                    message=f"OpenAQ locations request failed (HTTP {resp.status_code}).",
                )

            payload = resp.json()
            results = payload.get("results") or []
            if not isinstance(results, list):
                results = []

            partial = len(results) >= max_locations
            for loc in results[:max_locations]:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    partial = True
                    break
                if not isinstance(loc, dict):
                    continue
                if loc.get("isMobile") is not False:
                    continue
                loc_id = loc.get("id")
                if not isinstance(loc_id, int):
                    continue
                sensors = loc.get("sensors") or []
                matched_sensor = None
                for s in sensors:
                    p = (s.get("parameter") or {}) if isinstance(s, dict) else {}
                    p_name = str(p.get("name") or "").lower().strip()
                    if p_name in target_names:
                        matched_sensor = s
                        break
                if matched_sensor is None:
                    continue

                sensor_id = matched_sensor.get("id")
                if not isinstance(sensor_id, int):
                    continue
                p_obj = matched_sensor.get("parameter") or {}
                unit = p_obj.get("units")
                coords = loc.get("coordinates") or {}
                lat = coords.get("latitude")
                lon = coords.get("longitude")
                provider_obj = loc.get("provider") or {}
                provider_name = provider_obj.get("name") if isinstance(provider_obj, dict) else None
                licenses = loc.get("licenses") or []
                lic_name = licenses[0].get("name") if licenses and isinstance(licenses[0], dict) else None

                lat_resp = client.get(
                    f"{base_url.rstrip('/')}/locations/{loc_id}/latest",
                    headers=headers,
                    timeout=min(timeout_seconds, max(0.1, remaining)),
                )
                if lat_resp.status_code == 429:
                    return CurrentMeasuredResponse(
                        status="rate_limited",
                        city_id=city_id,
                        parameter_id=parameter_id,
                        fetched_at_utc=now,
                        freshness_seconds=freshness_seconds,
                        items=items,
                        total=len(items),
                        message="OpenAQ API rate limit reached while fetching latest readings.",
                    )
                if lat_resp.status_code >= 400:
                    partial = True
                    continue

                latest_results = (lat_resp.json().get("results") or [])
                matched_reading = None
                for r in latest_results:
                    if isinstance(r, dict) and r.get("sensorsId") == sensor_id:
                        matched_reading = r
                        break

                if matched_reading is None:
                    items.append(CurrentMeasuredStation(
                        location_id=loc_id,
                        name=str(loc.get("name") or f"Location {loc_id}"),
                        provider=provider_name,
                        latitude=lat if isinstance(lat, (int, float)) else None,
                        longitude=lon if isinstance(lon, (int, float)) else None,
                        sensor_id=sensor_id if isinstance(sensor_id, int) else None,
                        parameter_id=parameter_id,
                        unit=unit,
                        status="no_data",
                        license=lic_name,
                        attribution=provider_name or OPENAQ_ATTRIBUTION,
                        reason="No latest reading returned for sensor",
                    ))
                    continue

                raw_val = matched_reading.get("value")
                dt_obj = matched_reading.get("datetime") or {}
                obs_dt = _parse_utc(dt_obj.get("utc") if isinstance(dt_obj, dict) else None)

                # Quality checks: finite, non-negative, not in the future
                if not _valid_number(raw_val) or raw_val < 0 or not _pm_unit_ok(unit):
                    items.append(CurrentMeasuredStation(
                        location_id=loc_id,
                        name=str(loc.get("name") or f"Location {loc_id}"),
                        provider=provider_name,
                        latitude=lat if isinstance(lat, (int, float)) else None,
                        longitude=lon if isinstance(lon, (int, float)) else None,
                        sensor_id=sensor_id if isinstance(sensor_id, int) else None,
                        parameter_id=parameter_id,
                        unit=unit,
                        observed_at_utc=obs_dt,
                        status="rejected",
                        license=lic_name,
                        attribution=provider_name or OPENAQ_ATTRIBUTION,
                        reason="Rejected invalid concentration or unsupported measurement unit",
                    ))
                    continue

                if obs_dt is None or obs_dt > now:
                    items.append(CurrentMeasuredStation(
                        location_id=loc_id,
                        name=str(loc.get("name") or f"Location {loc_id}"),
                        provider=provider_name,
                        latitude=lat if isinstance(lat, (int, float)) else None,
                        longitude=lon if isinstance(lon, (int, float)) else None,
                        sensor_id=sensor_id if isinstance(sensor_id, int) else None,
                        parameter_id=parameter_id,
                        unit=unit,
                        observed_at_utc=obs_dt,
                        status="rejected",
                        license=lic_name,
                        attribution=provider_name or OPENAQ_ATTRIBUTION,
                        reason="Rejected missing or future timestamp",
                    ))
                    continue

                age = int((now - obs_dt).total_seconds())
                st = "valid" if age <= freshness_seconds else "stale"
                items.append(CurrentMeasuredStation(
                    location_id=loc_id,
                    name=str(loc.get("name") or f"Location {loc_id}"),
                    provider=provider_name,
                    latitude=lat if isinstance(lat, (int, float)) else None,
                    longitude=lon if isinstance(lon, (int, float)) else None,
                    sensor_id=sensor_id if isinstance(sensor_id, int) else None,
                    parameter_id=parameter_id,
                    value=float(raw_val),
                    unit=unit,
                    observed_at_utc=obs_dt,
                    age_seconds=age,
                    status=st,
                    license=lic_name,
                    attribution=provider_name or OPENAQ_ATTRIBUTION,
                ))
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        return CurrentMeasuredResponse(
            status="unavailable",
            city_id=city_id,
            parameter_id=parameter_id,
            fetched_at_utc=now,
            freshness_seconds=freshness_seconds,
            message=f"OpenAQ request failed: {type(exc).__name__}",
        )

    out = CurrentMeasuredResponse(
        status="ok" if items else "empty",
        city_id=city_id,
        parameter_id=parameter_id,
        fetched_at_utc=now,
        freshness_seconds=freshness_seconds,
        items=items,
        total=len(items),
        message=("Bounded or incomplete source results; other stations may exist." if partial else None) if items else "No usable stationary OpenAQ locations returned for this query.",
    )
    if transport is None:
        _CACHE.set(cache_key, out)
    return out


def fetch_openmeteo_cams(
    *,
    city_id: str,
    bbox_wgs84: list[float] | None,
    parameter_id: str,
    base_url: str = "https://air-quality-api.open-meteo.com/v1/air-quality",
    timeout_seconds: float = 10.0,
    cache_ttl_seconds: int = 300,
    transport: httpx.BaseTransport | None = None,
    now_utc: datetime | None = None,
) -> CurrentModelResponse:
    now = now_utc or datetime.now(timezone.utc)
    if not bbox_wgs84 or len(bbox_wgs84) != 4:
        return CurrentModelResponse(
            status="unavailable",
            city_id=city_id,
            parameter_id=parameter_id,
            fetched_at_utc=now,
            requested_lat=0.0,
            requested_lon=0.0,
            message="City bounding box is unavailable for Open-Meteo midpoint.",
        )

    mid_lon = round((bbox_wgs84[0] + bbox_wgs84[2]) / 2.0, 4)
    mid_lat = round((bbox_wgs84[1] + bbox_wgs84[3]) / 2.0, 4)
    om_field = _OPENMETEO_FIELD.get(parameter_id.lower())
    if om_field is None:
        return CurrentModelResponse(
            status="unavailable",
            city_id=city_id,
            parameter_id=parameter_id,
            fetched_at_utc=now,
            requested_lat=mid_lat,
            requested_lon=mid_lon,
            message=f"Parameter '{parameter_id}' is not supported by Open-Meteo CAMS adapter (supports pm25, pm10).",
        )

    cache_key = f"openmeteo:{city_id}:{parameter_id}"
    if transport is None:
        cached = _CACHE.get(cache_key, cache_ttl_seconds)
        if cached is not None:
            return cached.model_copy(update={"cached": True})

    try:
        with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
            resp = client.get(
                base_url,
                params={
                    "latitude": mid_lat,
                    "longitude": mid_lon,
                    "domains": "cams_global",
                    "current": om_field,
                    "hourly": om_field,
                    "forecast_hours": 25,
                    "timezone": "UTC",
                },
            )
            if resp.status_code >= 400:
                return CurrentModelResponse(
                    status="unavailable",
                    city_id=city_id,
                    parameter_id=parameter_id,
                    fetched_at_utc=now,
                    requested_lat=mid_lat,
                    requested_lon=mid_lon,
                    message=f"Open-Meteo request failed (HTTP {resp.status_code}).",
                )
            data = resp.json()
            if not isinstance(data, dict) or not isinstance(data.get("hourly"), dict) or not isinstance(data.get("current"), dict):
                raise ValueError("Invalid CAMS payload")
            if not isinstance(data.get("hourly_units"), dict) or not isinstance(data.get("current_units"), dict):
                raise ValueError("Invalid CAMS units")
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        return CurrentModelResponse(
            status="unavailable",
            city_id=city_id,
            parameter_id=parameter_id,
            fetched_at_utc=now,
            requested_lat=mid_lat,
            requested_lon=mid_lon,
            message=f"Open-Meteo request failed: {type(exc).__name__}",
        )

    current_obj = data.get("current") or {}
    current_units = data.get("current_units") or {}
    hourly_obj = data.get("hourly") or {}
    hourly_units = data.get("hourly_units") or {}
    unit = current_units.get(om_field) or hourly_units.get(om_field)

    raw_cur = current_obj.get(om_field)
    cur_val = float(raw_cur) if _valid_number(raw_cur) and raw_cur >= 0 and _pm_unit_ok(current_units.get(om_field)) else None
    cur_time = _parse_utc(current_obj.get("time"))
    if cur_time is None or cur_time > now:
        cur_val = None

    times = hourly_obj.get("time") or []
    vals = hourly_obj.get(om_field) or []
    hourly: list[ModelForecastPoint] = []
    if not isinstance(times, list) or not isinstance(vals, list):
        times, vals = [], []
    for t_raw, v_raw in zip(times[:25], vals[:25]):
        dt = _parse_utc(t_raw)
        if dt is None:
            continue
        v = float(v_raw) if _valid_number(v_raw) and v_raw >= 0 and _pm_unit_ok(hourly_units.get(om_field)) else None
        hourly.append(ModelForecastPoint(time_utc=dt, value=v, unit=unit))

    available = cur_val is not None or any(point.value is not None for point in hourly)
    out = CurrentModelResponse(
        status="ok" if available else "unavailable",
        message=None if available else "CAMS returned no valid model values for this parameter.",
        city_id=city_id,
        parameter_id=parameter_id,
        fetched_at_utc=now,
        requested_lat=mid_lat,
        requested_lon=mid_lon,
        grid_lat=data.get("latitude") if _valid_number(data.get("latitude")) and -90 <= data["latitude"] <= 90 else None,
        grid_lon=data.get("longitude") if _valid_number(data.get("longitude")) and -180 <= data["longitude"] <= 180 else None,
        unit=unit,
        current_value=cur_val,
        current_time_utc=cur_time,
        hourly=hourly,
    )
    if transport is None:
        _CACHE.set(cache_key, out)
    return out
