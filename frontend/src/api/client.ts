import type {
  AnalyticsResponse,
  CitiesResponse,
  CompareRequest,
  CompareResponse,
  CurrentMeasuredResponse,
  CurrentModelResponse,
  ExperimentalForecastResponse,
  HistoryResponse,
  LatestObservationsResponse,
  ParametersResponse,
  QualityResponse,
  SourcesResponse,
  StationsResponse,
} from '../types/api';

import { resolveApiBase } from './base';

const API_BASE = resolveApiBase(import.meta.env.VITE_API_BASE_URL || '');

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function fetchJson<T>(path: string, params?: Record<string, string | number | undefined | null>): Promise<T> {
  const url = new URL(`${API_BASE}${path}`, window.location.origin);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== '') {
        url.searchParams.set(key, String(value));
      }
    }
  }
  const response = await fetch(url.toString(), {
    headers: { Accept: 'application/json' },
  });
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { message?: string; detail?: string };
      detail = body.message || body.detail || detail;
    } catch {
      // keep fallback message
    }
    throw new ApiError(detail, response.status);
  }
  return (await response.json()) as T;
}

export function getSources(): Promise<SourcesResponse> {
  return fetchJson<SourcesResponse>('/sources');
}

export function getCities(): Promise<CitiesResponse> {
  return fetchJson<CitiesResponse>('/cities');
}

export function getParameters(cityId?: string): Promise<ParametersResponse> {
  return fetchJson<ParametersResponse>('/parameters', { city_id: cityId });
}

export function getStations(cityId: string, parameterId?: string, limit = 200): Promise<StationsResponse> {
  return fetchJson<StationsResponse>('/stations', {
    city_id: cityId,
    parameter_id: parameterId,
    limit,
    offset: 0,
  });
}

export function getLatestObservations(
  cityId: string,
  parameterId?: string,
  asOf?: string,
): Promise<LatestObservationsResponse> {
  return fetchJson<LatestObservationsResponse>('/observations/latest', {
    city_id: cityId,
    parameter_id: parameterId,
    as_of: asOf,
  });
}

export function getObservationHistory(
  stationId: string,
  parameterId: string,
  asOf?: string,
  limit = 168,
): Promise<HistoryResponse> {
  return fetchJson<HistoryResponse>('/observations/history', {
    station_id: stationId,
    parameter_id: parameterId,
    as_of: asOf,
    limit,
    offset: 0,
  });
}

export async function compareLocations(payload: CompareRequest, signal?: AbortSignal): Promise<CompareResponse> {
  const url = new URL(`${API_BASE}/compare`, window.location.origin);
  const response = await fetch(url.toString(), {
    method: 'POST',
    signal,
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let detail = `Compare request failed (${response.status})`;
    try {
      const body = (await response.json()) as { message?: string; detail?: string };
      detail = body.message || body.detail || detail;
    } catch {
      // keep fallback
    }
    throw new ApiError(detail, response.status);
  }
  return (await response.json()) as CompareResponse;
}

export function getAnalytics(
  params: {
    cityId: string;
    parameterId: string;
    fromUtc: string;
    toUtc: string;
    asOfUtc: string;
    stationIds: string[];
  },
  signal?: AbortSignal,
): Promise<AnalyticsResponse> {
  const url = new URL(`${API_BASE}/analytics`, window.location.origin);
  url.searchParams.set('city_id', params.cityId);
  url.searchParams.set('parameter_id', params.parameterId);
  url.searchParams.set('from', params.fromUtc);
  url.searchParams.set('to', params.toUtc);
  url.searchParams.set('as_of', params.asOfUtc);
  for (const sid of params.stationIds) {
    url.searchParams.append('station_ids', sid);
  }
  return fetch(url.toString(), {
    headers: { Accept: 'application/json' },
    signal,
  }).then(async (response) => {
    if (!response.ok) {
      let detail = `Analytics request failed (${response.status})`;
      try {
        const body = (await response.json()) as { message?: string; detail?: string };
        detail = body.message || body.detail || detail;
      } catch {
        // keep fallback
      }
      throw new ApiError(detail, response.status);
    }
    return (await response.json()) as AnalyticsResponse;
  });
}

export function getQuality(
  params: {
    cityId: string;
    parameterId: string;
    fromUtc: string;
    toUtc: string;
    asOfUtc: string;
  },
  signal?: AbortSignal,
): Promise<QualityResponse> {
  const url = new URL(`${API_BASE}/quality`, window.location.origin);
  url.searchParams.set('city_id', params.cityId);
  url.searchParams.set('parameter_id', params.parameterId);
  url.searchParams.set('from', params.fromUtc);
  url.searchParams.set('to', params.toUtc);
  url.searchParams.set('as_of', params.asOfUtc);
  return fetch(url.toString(), {
    headers: { Accept: 'application/json' },
    signal,
  }).then(async (response) => {
    if (!response.ok) {
      let detail = `Quality request failed (${response.status})`;
      try {
        const body = (await response.json()) as { message?: string; detail?: string };
        detail = body.message || body.detail || detail;
      } catch {
        // keep fallback
      }
      throw new ApiError(detail, response.status);
    }
    return (await response.json()) as QualityResponse;
  });
}

export function getCurrentMeasured(cityId: string, parameterId: string): Promise<CurrentMeasuredResponse> {
  return fetchJson<CurrentMeasuredResponse>('/current/measured', {
    city_id: cityId,
    parameter_id: parameterId,
  });
}

export function getCurrentModel(cityId: string, parameterId: string): Promise<CurrentModelResponse> {
  return fetchJson<CurrentModelResponse>('/current/model', {
    city_id: cityId,
    parameter_id: parameterId,
  });
}

export function getExperimentalForecast(
  cityId: string,
  stationId: string,
  parameterId: string,
  asOf?: string,
): Promise<ExperimentalForecastResponse> {
  return fetchJson<ExperimentalForecastResponse>('/forecast/experimental', {
    city_id: cityId,
    station_id: stationId,
    parameter_id: parameterId,
    as_of: asOf,
  });
}

export function getPretrainedForecast(cityId: string, stationId: string, parameterId: string) {
  return fetchJson<import('../components/PretrainedPanel').PretrainedResponse>('/forecast/pretrained', { city_id: cityId, station_id: stationId, parameter_id: parameterId });
}

export function getSpatialValidation(cityId: string, parameterId: string) {
  return fetchJson<import('../components/SpatialValidationPanel').SpatialValidation>('/spatial/validation', { city_id: cityId, parameter_id: parameterId });
}

export function getForecastWindows(cityId: string, stationId: string, parameterId: string, durationHours: number) {
  return fetchJson<import('../components/ClearAirWindowsPanel').ForecastWindowResponse>('/forecast/windows', { city_id: cityId, station_id: stationId, parameter_id: parameterId, duration_hours: durationHours });
}

export function getWeatherValidation(cityId: string, parameterId: string) {
  return fetchJson<import('../components/WeatherCandidatePanel').WeatherValidation>('/forecast/weather-validation', { city_id: cityId, parameter_id: parameterId });
}

export function getForecastCalibration(cityId: string, stationId: string, parameterId: string) {
  return fetchJson<import('../components/CalibrationPanel').CalibrationResponse>('/forecast/calibration', { city_id: cityId, station_id: stationId, parameter_id: parameterId });
}
