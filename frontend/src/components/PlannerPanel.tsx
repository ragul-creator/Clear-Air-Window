import { ClearAirWindowsPanel } from './ClearAirWindowsPanel';
import { useEffect, useMemo, useRef, useState } from 'react';
import { compareLocations } from '../api/client';
import type {
  CityRecord,
  CompareCandidateInput,
  CompareResponse,
  StationRecord,
} from '../types/api';
import { formatUtc } from '../utils/time';

export interface PlannerCandidateDraft {
  id: string;
  label: string;
  lat: string;
  lon: string;
}

interface PlannerPanelProps {
  city: CityRecord | null;
  parameterId: string;
  activeAsOf?: string;
  stations: StationRecord[];
  candidates: PlannerCandidateDraft[];
  onCandidatesChange: (next: PlannerCandidateDraft[]) => void;
}

function toUtcIsoFromEndAndDuration(endIso: string, durationMinutes: number): { start: string; end: string } {
  const endDate = new Date(endIso);
  const startDate = new Date(endDate.getTime() - durationMinutes * 60_000);
  return {
    start: startDate.toISOString(),
    end: endDate.toISOString(),
  };
}

export function PlannerPanel({
  city,
  parameterId,
  activeAsOf,
  stations,
  candidates,
  onCandidatesChange,
}: PlannerPanelProps) {
  const [activity, setActivity] = useState<string>('outdoor walk');
  const [durationMinutes, setDurationMinutes] = useState<number>(60);
  const [stationPickId, setStationPickId] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CompareResponse | null>(null);

  const MIN_CANDIDATES = city?.comparison_limits?.min_candidates ?? 0;
  const MAX_CANDIDATES = city?.comparison_limits?.max_candidates ?? 0;
  const maxDuration = city?.comparison_limits?.max_duration_minutes ?? 0;
  const controller = useRef<AbortController | null>(null);
  useEffect(() => {
    controller.current?.abort();
    setResult(null);
    setError(null);
    setLoading(false);
    return () => controller.current?.abort();
  }, [city?.city_id, parameterId, activeAsOf, activity, durationMinutes, candidates]);

  const nextId = () => {
    const used = new Set(candidates.map((c) => c.id));
    let n = candidates.length + 1;
    while (used.has(`c${n}`)) n += 1;
    return `c${n}`;
  };

  const validationErrors = useMemo(() => {
    const errs: string[] = [];
    if (!city) errs.push('No replay city loaded.');
    if (!city?.comparison_limits) errs.push('Comparison limits unavailable from API.');
    if (!parameterId) errs.push('Select a pollutant parameter.');
    if (!activeAsOf) errs.push('No replay timestamp selected.');
    if (!activity.trim()) errs.push('Activity label is required.');
    if (!Number.isInteger(durationMinutes) || durationMinutes < 1 || durationMinutes > maxDuration) {
      errs.push(`Duration must be a whole number between 1 and ${maxDuration} minutes.`);
    }
    if (candidates.length < MIN_CANDIDATES || candidates.length > MAX_CANDIDATES) {
      errs.push(`Provide between ${MIN_CANDIDATES} and ${MAX_CANDIDATES} candidate points.`);
    }

    const seenIds = new Set<string>();
    const seenPts = new Set<string>();
    const bbox = city?.bbox_wgs84;

    candidates.forEach((c, idx) => {
      const label = c.label.trim() || `Candidate ${idx + 1}`;
      if (!c.id.trim() || seenIds.has(c.id.trim())) {
        errs.push(`Duplicate or empty ID on ${label}.`);
      }
      seenIds.add(c.id.trim());

      const lat = Number(c.lat);
      const lon = Number(c.lon);
      if (c.lat.trim() === '' || c.lon.trim() === '' || !Number.isFinite(lat) || !Number.isFinite(lon)) {
        errs.push(`${label}: enter finite latitude and longitude.`);
        return;
      }
      if (lat < -90 || lat > 90 || lon < -180 || lon > 180) {
        errs.push(`${label}: coordinates out of WGS84 range.`);
        return;
      }
      const key = `${lat.toFixed(6)},${lon.toFixed(6)}`;
      if (seenPts.has(key)) {
        errs.push(`${label}: duplicate coordinates.`);
      }
      seenPts.add(key);

      if (bbox && bbox.length === 4) {
        const [minLon, minLat, maxLon, maxLat] = bbox;
        if (lon < minLon || lon > maxLon || lat < minLat || lat > maxLat) {
          errs.push(`${label}: outside city replay bounds.`);
        }
      }
    });
    return errs;
  }, [city, parameterId, activeAsOf, activity, durationMinutes, candidates, MIN_CANDIDATES, MAX_CANDIDATES, maxDuration]);

  const handleAddEmpty = () => {
    if (candidates.length >= MAX_CANDIDATES) return;
    onCandidatesChange([
      ...candidates,
      { id: nextId(), label: `Point ${candidates.length + 1}`, lat: '', lon: '' },
    ]);
  };

  const handleAddFromStation = () => {
    if (candidates.length >= MAX_CANDIDATES) return;
    const st = stations.find((s) => s.station_id === stationPickId);
    if (!st) return;
    onCandidatesChange([
      ...candidates,
      {
        id: nextId(),
        label: st.name,
        lat: String(st.latitude),
        lon: String(st.longitude),
      },
    ]);
    setStationPickId('');
  };

  const handleUpdate = (index: number, patch: Partial<PlannerCandidateDraft>) => {
    onCandidatesChange(candidates.map((c, i) => (i === index ? { ...c, ...patch } : c)));
  };

  const handleRemove = (index: number) => {
    onCandidatesChange(candidates.filter((_, i) => i !== index));
  };

  const handleReset = () => {
    onCandidatesChange([]);
    setResult(null);
    setError(null);
  };

  const handleCompare = async () => {
    if (validationErrors.length > 0 || !city || !activeAsOf) return;
    controller.current?.abort();
    const request = new AbortController();
    controller.current = request;
    setLoading(true);
    setError(null);
    setResult(null);

    const parsed: CompareCandidateInput[] = candidates.map((c) => ({
      id: c.id.trim(),
      label: c.label.trim() || c.id.trim(),
      lat: Number(c.lat),
      lon: Number(c.lon),
    }));

    try {
      const window = toUtcIsoFromEndAndDuration(activeAsOf, durationMinutes);
      const res = await compareLocations({
        city_id: city.city_id,
        parameter_id: parameterId,
        mode: 'historical',
        as_of: activeAsOf,
        window: {
          start: window.start,
          end: window.end,
          duration_minutes: durationMinutes,
        },
        activity: activity.trim(),
        candidates: parsed,
      }, request.signal);
      if (!request.signal.aborted) setResult(res);
    } catch (err) {
      if (!request.signal.aborted) setError(err instanceof Error ? err.message : 'Comparison request failed.');
    } finally {
      if (!request.signal.aborted) setLoading(false);
    }
  };

  return (
    <section className="planner-panel" aria-label="Observation-only location planner" data-testid="planner-panel">
      <div className="planner-header">
        <div>
          <h2>Observation-Only Location Planner</h2>
          <p className="muted">
            Compares nearest measured station observations as of{' '}
            <strong>{formatUtc(activeAsOf)}</strong>. No ranking, recommendation, ground estimate,
            or health/safety claim. Coordinates are never persisted.
          </p>
        </div>
        <div className="planner-actions">
          <button type="button" onClick={handleAddEmpty} disabled={candidates.length >= MAX_CANDIDATES}>
            + Add coordinate
          </button>
          <button type="button" onClick={handleReset} disabled={candidates.length === 0 && !result}>
            Reset
          </button>
        </div>
      </div>

      <div className="planner-form-row">
        <label className="control">
          <span>Activity</span>
          <input
            type="text"
            aria-label="Activity"
            value={activity}
            onChange={(e) => setActivity(e.target.value)}
            maxLength={120}
          />
        </label>
        <label className="control">
          <span>Duration (min)</span>
          <input
            type="number"
            aria-label="Duration minutes"
            min={1}
            max={maxDuration}
            value={durationMinutes}
            onChange={(e) => setDurationMinutes(Number(e.target.value))}
          />
        </label>
        <label className="control">
          <span>Add station as point</span>
          <div className="inline-row">
            <select
              aria-label="Select station to add as candidate"
              value={stationPickId}
              onChange={(e) => setStationPickId(e.target.value)}
              disabled={stations.length === 0 || candidates.length >= MAX_CANDIDATES}
            >
              <option value="">Choose station…</option>
              {stations.map((s) => (
                <option key={s.station_id} value={s.station_id}>
                  {s.name} ({s.gap_state})
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={handleAddFromStation}
              disabled={!stationPickId || candidates.length >= MAX_CANDIDATES}
            >
              Add
            </button>
          </div>
        </label>
      </div>

      {candidates.length === 0 ? (
        <div className="empty-state" role="status">
          Add 2–5 candidate points using a station above, explicit coordinates, or clicking the Explorer map.
        </div>
      ) : (
        <div className="candidate-list">
          {candidates.map((cand, idx) => (
            <div key={cand.id} className="candidate-row">
              <input
                type="text"
                aria-label={`Candidate ${idx + 1} label`}
                placeholder="Label"
                value={cand.label}
                onChange={(e) => handleUpdate(idx, { label: e.target.value })}
              />
              <input
                type="text"
                inputMode="decimal"
                aria-label={`Candidate ${idx + 1} latitude`}
                placeholder="Latitude"
                value={cand.lat}
                onChange={(e) => handleUpdate(idx, { lat: e.target.value })}
              />
              <input
                type="text"
                inputMode="decimal"
                aria-label={`Candidate ${idx + 1} longitude`}
                placeholder="Longitude"
                value={cand.lon}
                onChange={(e) => handleUpdate(idx, { lon: e.target.value })}
              />
              <button type="button" onClick={() => handleRemove(idx)} aria-label={`Remove ${cand.label || cand.id}`}>
                Remove
              </button>
            </div>
          ))}
        </div>
      )}

      {validationErrors.length > 0 && (
        <div className="alert alert--warn" role="alert">
          <ul>
            {validationErrors.map((msg) => (
              <li key={msg}>{msg}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="planner-submit">
        <button
          type="button"
          className="btn-primary"
          disabled={loading || validationErrors.length > 0}
          onClick={handleCompare}
        >
          {loading ? 'Comparing…' : 'Compare observations'}
        </button>
        <span className="muted">
          {candidates.length} / {MAX_CANDIDATES} candidates (min {MIN_CANDIDATES})
        </span>
      </div>

      {error && (
        <div className="alert alert--error" role="alert">
          {error}
        </div>
      )}

      {loading && (
        <div className="loading-box" role="status">
          Loading historical station evidence…
        </div>
      )}

      {result && (
        <div className="compare-results" data-testid="compare-results">
          <div className="compare-summary">
            <span className="pill-status">{result.status}</span>
            <span>Recommendation: <strong>none</strong></span>
            <span>Ground estimate: <strong>none</strong></span>
            <span>Distance policy: <strong>{result.distance_policy_km ?? 'unset'}</strong></span>
            <span>Snapshot: <strong>{result.snapshot_id}</strong></span>
          </div>
          <p className="muted">{result.disclaimer}</p>
          {result.reasons.length > 0 && (
            <p className="muted">Reasons: {result.reasons.join(', ')}</p>
          )}

          <div className="compare-grid">
            {result.candidates.map((cand) => (
              <article key={cand.id} className="compare-card">
                <h3>{cand.label}</h3>
                <div className="muted">
                  ({cand.lat}, {cand.lon}) · {cand.evidence_status}
                </div>
                {cand.nearest_station ? (
                  <dl className="evidence-dl">
                    <dt>Nearest station</dt>
                    <dd>{cand.nearest_station.station_name} ({cand.nearest_station.station_id})</dd>
                    <dt>Distance</dt>
                    <dd>{cand.nearest_station.distance_km.toFixed(3)} km</dd>
                    <dt>Measured value</dt>
                    <dd>
                      {cand.nearest_station.value !== null && cand.nearest_station.value !== undefined
                        ? `${cand.nearest_station.value} ${cand.nearest_station.unit ?? ''}`
                        : 'No value'}
                    </dd>
                    <dt>Period (UTC)</dt>
                    <dd>
                      {formatUtc(cand.nearest_station.period_start_utc)} →{' '}
                      {formatUtc(cand.nearest_station.period_end_utc)}
                    </dd>
                    <dt>Age</dt>
                    <dd>{cand.nearest_station.age_seconds ?? 'n/a'} s</dd>
                    <dt>Status</dt>
                    <dd>{cand.nearest_station.status}</dd>
                    <dt>Source</dt>
                    <dd>{cand.nearest_station.attribution || cand.nearest_station.source_id}</dd>
                    <dt>Record</dt>
                    <dd>{cand.nearest_station.source_ref || "Not provided"}</dd>
                    <dt>Flags</dt>
                    <dd>{cand.nearest_station.quality_flags.length ? cand.nearest_station.quality_flags.join(', ') : 'none'}</dd>
                  </dl>
                ) : (
                  <p className="muted">No qualifying measured station observation.</p>
                )}
                {cand.excluded_reasons.length > 0 && (
                  <p className="muted">Excluded: {cand.excluded_reasons.join(', ')}</p>
                )}
              </article>
            ))}
          </div>
        </div>
      )}
      <ClearAirWindowsPanel cityId={city?.city_id} parameterId={parameterId} stations={stations} maxDurationMinutes={maxDuration} timeZone={city?.timezone} />
    </section>
  );
}
