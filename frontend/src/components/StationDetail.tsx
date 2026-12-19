import type { HistoryResponse, LatestObservationItem, StationRecord } from '../types/api';
import { formatAge, formatUtc } from '../utils/time';

interface StationDetailProps {
  station: StationRecord | null;
  latest: LatestObservationItem | null;
  history: HistoryResponse | null;
  historyLoading: boolean;
  historyError: string | null;
}

export function StationDetail({
  station,
  latest,
  history,
  historyLoading,
  historyError,
}: StationDetailProps) {
  if (!station) {
    return (
      <aside className="detail-panel" data-testid="station-detail">
        <h2>Station Details</h2>
        <p className="muted">Select a station on the map or list to inspect its historical reading and gap status.</p>
      </aside>
    );
  }

  const obs = latest?.observation;
  const status = latest?.status ?? 'no_sample';

  return (
    <aside className="detail-panel" data-testid="station-detail">
      <div className="detail-panel__header">
        <h2>{station.name}</h2>
        <span className={`badge badge--${status}`}>{status}</span>
      </div>
      <p className="muted small">
        {station.station_id} · {station.provider} · {station.latitude.toFixed(4)}, {station.longitude.toFixed(4)}
      </p>

      <div className="detail-grid">
        <div className="detail-stat">
          <span className="detail-stat__label">Reading (as of cutoff)</span>
          <span className="detail-stat__value">
            {obs && obs.value !== null ? `${obs.value.toFixed(2)} ${obs.unit}` : 'No sample'}
          </span>
        </div>
        <div className="detail-stat">
          <span className="detail-stat__label">Gap state</span>
          <span className="detail-stat__value">{station.gap_state}</span>
        </div>
        <div className="detail-stat">
          <span className="detail-stat__label">Reading age</span>
          <span className="detail-stat__value">{formatAge(latest?.age_seconds)}</span>
        </div>
        <div className="detail-stat">
          <span className="detail-stat__label">Observed at</span>
          <span className="detail-stat__value small">{formatUtc(obs?.observed_at_utc)}</span>
        </div>
      </div>

      {latest?.reason && (
        <p className="detail-note">{latest.reason}</p>
      )}
      {obs?.quality_flags && obs.quality_flags.length > 0 && (
        <p className="detail-note">Quality flags: {obs.quality_flags.join(', ')}</p>
      )}

      <div className="detail-history">
        <h3>History (as of cutoff)</h3>
        {historyLoading && <p className="muted">Loading history…</p>}
        {historyError && <p className="error-text">{historyError}</p>}
        {!historyLoading && !historyError && history && (
          <>
            <p className="muted small">
              {history.valid_count} valid / {history.expected_hours} expected hours ({history.missing_hours} missing) ·{' '}
              gap: {history.gap_state}
            </p>
            {history.items.length === 0 ? (
              <p className="muted">No observations in this historical window.</p>
            ) : (
              <div className="history-table-wrap">
                <table className="history-table">
                  <thead>
                    <tr>
                      <th>Observed (UTC)</th>
                      <th>Value</th>
                      <th>Unit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.items.slice(-12).reverse().map((row) => (
                      <tr key={row.observation_id}>
                        <td>{formatUtc(row.observed_at_utc)}</td>
                        <td>{row.value !== null ? row.value.toFixed(2) : '—'}</td>
                        <td>{row.unit}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
