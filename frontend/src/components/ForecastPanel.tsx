import { CalibrationPanel } from './CalibrationPanel';
import { WeatherCandidatePanel } from './WeatherCandidatePanel';
import { PretrainedPanel } from './PretrainedPanel';
import { lazy, Suspense, useEffect, useState } from 'react';
import { getExperimentalForecast } from '../api/client';
import type { CityRecord, ExperimentalForecastResponse, StationRecord } from '../types/api';
import { formatUtc } from '../utils/time';
const EvidenceChart = lazy(() => import('./EvidenceChart'));

interface ForecastPanelProps {
  city: CityRecord | null;
  stations: StationRecord[];
  selectedStationId: string | null;
  onSelectStation: (stationId: string) => void;
  parameterId: string;
  activeAsOf?: string;
}

export function ForecastPanel({
  city,
  stations,
  selectedStationId,
  onSelectStation,
  parameterId,
  activeAsOf,
}: ForecastPanelProps) {
  const [data, setData] = useState<ExperimentalForecastResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!city?.city_id || !selectedStationId || !parameterId) {
      setData(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setData(null);
    setError(null);
    getExperimentalForecast(city.city_id, selectedStationId, parameterId, activeAsOf)
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setData(null);
          setError(err instanceof Error ? err.message : 'Failed to run experimental forecast.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [city?.city_id, selectedStationId, parameterId, activeAsOf]);

  return (
    <section className="detail-panel dashboard-panel evidence-panel" data-testid="forecast-panel" aria-label="Experimental forecast">
      <div className="panel-header">
        <div>
          <h2>Experimental Forecast (Archive AR-Ridge Model)</h2>
          <p className="muted">
            Separate from Copernicus CAMS provider forecast. Purely experimental historical backtest — NOT a live forecast or safety guidance.
          </p>
        </div>
        <label className="control">
          <span>Station</span>
          <select
            aria-label="Forecast station"
            value={selectedStationId ?? ''}
            onChange={(e) => onSelectStation(e.target.value)}
            disabled={stations.length === 0}
          >
            {stations.map((s) => (
              <option key={s.station_id} value={s.station_id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
      </div>

      <PretrainedPanel cityId={city?.city_id} stationId={selectedStationId} parameterId={parameterId} />
      <WeatherCandidatePanel cityId={city?.city_id} parameterId={parameterId} />
      <CalibrationPanel cityId={city?.city_id} stationId={selectedStationId} parameterId={parameterId} />

      {data && (
        <div className="alert alert--warn" role="status">
          <strong>EXPERIMENTAL ({data.model_version})</strong> · {data.disclaimer}
        </div>
      )}

      {error && (
        <div className="alert alert--error" role="alert">
          {error}
        </div>
      )}

      {loading && <div className="inline-loading">Running chronological backtest…</div>}

      {data && (
        <div className="detail-card">
          <p className="muted">
            Cutoff (as of): <strong>{formatUtc(data.as_of_utc)}</strong> · Available hourly points: {data.available_hourly_points} ·
            Unit: {data.unit ?? '—'} · Source: {data.provenance}
          </p>
          {data.horizons.some(h => h.predicted_value != null) && <Suspense fallback={<p>Loading model chart?</p>}>
            <EvidenceChart label="Experimental archive forecast compared with persistence" unit={data.unit ?? ''}
              hours={data.horizons.map(h => `+${h.horizon_hours}h`)}
              series={[
                {name:'Experimental ML',values:data.horizons.map(h=>h.predicted_value ?? null),color:'#127a85'},
                {name:'Persistence baseline',values:data.horizons.map(h=>h.persistence_value ?? null),color:'#718096'},
              ]}/>
          </Suspense>}
          <div className="evidence-table"><table className="data-table">
            <thead>
              <tr>
                <th>Horizon / Target (UTC)</th>
                <th>Status</th>
                <th>Predicted</th>
                <th>Persistence</th>
                <th>Empirical Band</th>
                <th>Train / Holdout</th>
                <th>MAE / RMSE / Persist MAE</th>
                <th>Benchmark</th>
              </tr>
            </thead>
            <tbody>
              {data.horizons.map((h) => (
                <tr key={h.horizon_hours}>
                  <td>+{h.horizon_hours}h <div className="muted">{formatUtc(h.target_time_utc)}</div></td>
                  <td>{h.status}{h.reason ? ` (${h.reason})` : ''}</td>
                  <td>
                    {h.predicted_value !== null && h.predicted_value !== undefined
                      ? `${h.predicted_value.toFixed(2)} ${h.unit ?? ''}`
                      : '—'}
                  </td>
                  <td>
                    {h.persistence_value !== null && h.persistence_value !== undefined
                      ? `${h.persistence_value.toFixed(2)} ${h.unit ?? ''}`
                      : '—'}
                  </td>
                  <td>
                    {h.empirical_band_low != null && h.empirical_band_high != null
                      ? `${h.empirical_band_low.toFixed(1)}–${h.empirical_band_high.toFixed(1)}`
                      : '—'}
                  </td>
                  <td>{h.train_samples} / {h.holdout_samples}
                    {h.train_end_utc && <div className="muted">Train until {formatUtc(h.train_end_utc)}</div>}
                    {h.holdout_end_utc && <div className="muted">Holdout until {formatUtc(h.holdout_end_utc)}</div>}
                  </td>
                  <td>
                    {h.mae != null && h.rmse != null && h.persistence_mae != null
                      ? `${h.mae.toFixed(2)} / ${h.rmse.toFixed(2)} / ${h.persistence_mae.toFixed(2)}`
                      : '—'}
                  </td>
                  <td>
                    <span className={`badge badge--${h.beats_persistence ? 'valid' : 'stale'}`}>
                      {h.benchmark_label}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table></div><p className="muted">Empirical error bands are historical holdout errors, not calibrated probabilities. A model that fails the persistence benchmark is not validated.</p>
        </div>
      )}
    </section>
  );
}
