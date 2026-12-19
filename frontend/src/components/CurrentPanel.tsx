import { lazy, Suspense, useEffect, useState } from 'react';
import { getCurrentMeasured, getCurrentModel } from '../api/client';
import type { CityRecord, CurrentMeasuredResponse, CurrentModelResponse } from '../types/api';
import { formatUtc, formatLocalDateTime } from '../utils/time';
const EvidenceChart = lazy(() => import('./EvidenceChart'));

interface CurrentPanelProps {
  city: CityRecord | null;
  parameterId: string;
}

export function CurrentPanel({ city, parameterId }: CurrentPanelProps) {
  const [measured, setMeasured] = useState<CurrentMeasuredResponse | null>(null);
  const [model, setModel] = useState<CurrentModelResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    if (!city?.city_id || !parameterId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    setMeasured(null);
    setModel(null);
    Promise.allSettled([
      getCurrentMeasured(city.city_id, parameterId),
      getCurrentModel(city.city_id, parameterId),
    ]).then(([measuredResult, modelResult]) => {
      if (cancelled) return;
      if (measuredResult.status === 'fulfilled') setMeasured(measuredResult.value);
      if (modelResult.status === 'fulfilled') setModel(modelResult.value);
      if (measuredResult.status === 'rejected' || modelResult.status === 'rejected') {
        setError('One or more current evidence feeds could not be loaded. Available results remain separate.');
      }
      setLoading(false);
    });
    return () => { cancelled = true; };
  }, [city?.city_id, parameterId, refresh]);

  const cityTimezone = city?.timezone ?? 'UTC';
  const displayTime = (value?: string | null) => value ? formatLocalDateTime(value, cityTimezone) : 'Unavailable';

  return (
    <section className="detail-panel dashboard-panel evidence-panel" data-testid="current-panel" aria-label="Current evidence">
      <div className="panel-header">
        <div>
          <h2>Current Evidence (Separate from Historical Archive)</h2>
          <p className="muted">
            Observed station readings (OpenAQ v3) and modeled grid context (Copernicus CAMS via Open-Meteo) are strictly separated.
          </p>
        </div>
        <button type="button" onClick={() => setRefresh(i => i + 1)} disabled={loading || !city || !parameterId}>
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {error && (
        <div className="alert alert--error" role="alert">
          {error}
        </div>
      )}

      <div className="current-grid">
        <article className="detail-card" aria-label="Observed station data">
          <div className="station-card__top">
            <h3>Observed — OpenAQ v3 Stations</h3>
            <span className={`badge badge--${measured?.status === 'ok' ? 'valid' : 'no_sample'}`}>
              {measured?.status ?? (loading ? 'loading' : 'idle')}
            </span>
          </div>
          {measured?.message && <p className="muted">{measured.message}</p>}
          {measured && (
            <p className="muted">
              Fetched: {formatUtc(measured.fetched_at_utc)}
              {measured.cached ? ' · cached' : ''} · {measured.attribution}
            </p>
          )}
          {measured && measured.items.length > 0 ? (
            <div className="evidence-table"><table className="data-table">
              <thead>
                <tr>
                  <th>Location</th>
                  <th>Provider</th>
                  <th>Value</th>
                  <th>Observed (local time)</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {measured.items.map((item) => (
                  <tr key={`${item.location_id}-${item.sensor_id ?? 's'}`}>
                    <td>{item.name}</td>
                    <td>{item.provider ?? '—'}</td>
                    <td>
                      {item.value !== null && item.value !== undefined
                        ? `${item.value.toFixed(1)} ${item.unit ?? ''}`
                        : '—'}
                    </td>
                    <td>{displayTime(item.observed_at_utc)}</td>
                    <td>{item.status}{item.license && <div className="muted">{item.license}</div>}{item.reason ? ` (${item.reason})` : ''}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          ) : (
            !loading && <p className="muted">No live measured station observations available.</p>
          )}
        </article>

        <article className="detail-card" aria-label="Modeled grid context">
          <div className="station-card__top">
            <h3>Modeled — Copernicus CAMS Global Grid</h3>
            <span className={`badge badge--${model?.status === 'ok' ? 'valid' : 'no_sample'}`}>
              {model?.status ?? (loading ? 'loading' : 'idle')}
            </span>
          </div>
          {model?.resolution_note && <p className="muted"><strong>Model context:</strong> {model.resolution_note}</p>}
          {model?.message && <p className="muted">{model.message}</p>}
          {model && (
            <p className="muted">
              Grid: {model.grid_lat ?? '—'}, {model.grid_lon ?? '—'} (req {model.requested_lat}, {model.requested_lon}) ·
              Fetched: {formatUtc(model.fetched_at_utc)}{model.cached ? ' · cached' : ''} · {model.attribution}
            </p>
          )}
          {model?.status === 'ok' && (
            <>
              <p>
                <strong>Current grid value:</strong>{' '}
                {model.current_value !== null && model.current_value !== undefined
                  ? `${model.current_value.toFixed(1)} ${model.unit ?? ''}`
                  : 'null'}{' '}
                <span className="muted">({displayTime(model.current_time_utc)})</span>
              </p>
              {model.hourly.length > 0 && (<>
                <Suspense fallback={<p>Loading forecast chart?</p>}>
                  <EvidenceChart label="CAMS regional grid forecast" unit={model.unit ?? ''} hours={model.hourly.map(pt => displayTime(pt.time_utc))}
                    series={[{name:'CAMS provider forecast',values:model.hourly.map(pt => pt.value ?? null),color:'#127a85'}]} />
                </Suspense>
                <details><summary>Hourly forecast values</summary><div className="evidence-table"><table className="data-table">
                  <thead>
                    <tr>
                      <th>Forecast hour (local time)</th>
                      <th>Grid Value ({model.unit ?? ''})</th>
                    </tr>
                  </thead>
                  <tbody>
                    {model.hourly.map((pt) => (
                      <tr key={pt.time_utc}>
                        <td>{displayTime(pt.time_utc)}</td>
                        <td>{pt.value !== null ? pt.value.toFixed(1) : 'null'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table></div></details></>
              )}
            </>
          )}
        </article>
      </div>
    </section>
  );
}
