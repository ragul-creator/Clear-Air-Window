import { SpatialValidationPanel } from './SpatialValidationPanel';
import { Fragment, useEffect, useMemo, useState } from 'react';
import { getQuality } from '../api/client';
import type { CityRecord, QualityResponse, QualityStatus } from '../types/api';
import { buildCsv, downloadCsv } from '../utils/csv';
import { formatUtc } from '../utils/time';

interface ReliabilityPanelProps {
  city: CityRecord | null;
  parameterId: string;
  activeAsOf?: string;
  onOpenExplorer?: () => void;
}

type SortKey = 'station_name' | 'completeness_pct' | 'missing_count' | 'status';

export function ReliabilityPanel({ city, parameterId, activeAsOf, onOpenExplorer }: ReliabilityPanelProps) {
  const [data, setData] = useState<QualityResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<'all' | QualityStatus>('all');
  const [sortKey, setSortKey] = useState<SortKey>('station_name');
  const [sortAsc, setSortAsc] = useState<boolean>(true);
  const [fromLocal, setFromLocal] = useState<string>("");
  const [appliedFrom, setAppliedFrom] = useState<string>("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [expandedStationId, setExpandedStationId] = useState<string | null>(null);

  const defaultFrom = city?.window_start_utc?.slice(0, 16) ?? "";
  const maxHours = city?.analytics_limits?.max_hours ?? 0;
  const validFrom = (value: string) => { const start = Date.parse(value + ":00Z"), base = Date.parse(city?.window_start_utc ?? ""), end = Date.parse(activeAsOf ?? ""); return start >= base && end > start && (end - start) / 3600000 <= maxHours && (start - base) % 3600000 === 0; };
  const dirty = fromLocal !== appliedFrom;
  useEffect(() => { setFromLocal(defaultFrom); setAppliedFrom(defaultFrom); }, [defaultFrom, city?.city_id]);
  useEffect(() => {
    setData(null); setLoading(false); setExpandedStationId(null);
    if (!city?.city_id || !parameterId || !city.window_start_utc || !activeAsOf || !validFrom(appliedFrom)) {
      setData(null);
      return;
    }
    const controller = new AbortController();
    let cancelled = false;
    setLoading(true);
    setError(null);

    getQuality(
      {
        cityId: city.city_id,
        parameterId,
        fromUtc: appliedFrom + ":00Z",
        toUtc: activeAsOf,
        asOfUtc: activeAsOf,
      },
      controller.signal,
    )
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (cancelled || (err instanceof DOMException && err.name === 'AbortError')) return;
        setData(null);
        setError(err instanceof Error ? err.message : 'Failed to load reliability metrics.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [city?.city_id, city?.window_start_utc, parameterId, activeAsOf, appliedFrom, refreshKey, maxHours]);

  const filteredStations = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    const list = data.stations.filter((st) => {
      if (statusFilter !== 'all' && st.status !== statusFilter) return false;
      if (q && !st.station_name.toLowerCase().includes(q) && !st.station_id.toLowerCase().includes(q)) return false;
      return true;
    });
    const sorted = [...list].sort((a, b) => {
      let cmp = 0;
      if (sortKey === 'station_name') cmp = a.station_name.localeCompare(b.station_name);
      else if (sortKey === 'status') cmp = a.status.localeCompare(b.status);
      else cmp = (a[sortKey] ?? -1) - (b[sortKey] ?? -1);
      return sortAsc ? cmp : -cmp;
    });
    return sorted;
  }, [data, search, statusFilter, sortKey, sortAsc]);

  const handleSort = (key: SortKey) => {
    if (sortKey === key) setSortAsc((v) => !v);
    else {
      setSortKey(key);
      setSortAsc(true);
    }
  };

  const handleExportCsv = () => {
    if (!data || dirty) return;
    const headers = [
      'city_id',
      'parameter_id',
      'station_id',
      'station_name',
      'latitude',
      'longitude',
      'source_id',
      'status',
      'valid_count',
      'flagged_count',
      'missing_count',
      'completeness_denominator',
      'completeness_pct',
      'latest_observed_at_utc',
      'gap_state',
      'reason',
      'provenance',
    ];
    const rows = filteredStations.map((st) => [
      data.city_id,
      data.parameter_id,
      st.station_id,
      st.station_name,
      st.latitude,
      st.longitude,
      st.source_id,
      st.status,
      st.valid_count,
      st.flagged_count,
      st.missing_count,
      st.completeness_denominator,
      st.completeness_pct,
      st.latest_observed_at_utc ?? '',
      st.gap_state,
      st.reason ?? '',
      st.provenance,
    ]);
    downloadCsv(`reliability_${data.city_id}_${data.parameter_id}.csv`, buildCsv(headers, rows));
  };

  return (
    <section className="detail-panel dashboard-panel" aria-label="Data Reliability">
      <div className="detail-panel__header">
        <div>
          <h2>Data Reliability</h2>
          <p className="muted">
            Every registry station included (including absent samples). Period:{' '}
            {data ? `${formatUtc(data.from_utc)} to ${formatUtc(data.to_utc)}` : '—'}
          </p>
        </div>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          {onOpenExplorer && (
            <button type="button" onClick={onOpenExplorer}>
              Open Explorer Map
            </button>
          )}
          <button type="button" onClick={handleExportCsv} disabled={!data || dirty || loading}>
            Export CSV
          </button>
        </div>
      </div>

      <div className="controls">
        <label className="control"><span>From (UTC)</span><input type="datetime-local" aria-label="Reliability from UTC" min={defaultFrom} max={activeAsOf?.slice(0, 16)} step={3600} value={fromLocal}
          onChange={e => setFromLocal(e.target.value)} /></label>
        <button type="button" disabled={!validFrom(fromLocal) || loading} onClick={() => { setAppliedFrom(fromLocal); setRefreshKey(k => k + 1); }}>Apply / refresh</button>
        <button type="button" onClick={() => { setFromLocal(defaultFrom); setAppliedFrom(defaultFrom); setRefreshKey(k => k + 1); }}>Reset</button>
      </div>
      {!validFrom(fromLocal) && <p className="muted">Choose a completed archive interval before the replay clock.</p>}
      {dirty && validFrom(fromLocal) && <p className="muted">Apply the selected start time.</p>}
      {error && (
        <div className="alert alert--error" role="alert">
          {error}
        </div>
      )}
      {loading && <div className="inline-loading">Loading station reliability…</div>}

      {!loading && data && !dirty && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '8px', marginBottom: '12px' }}>
            <div className="metric-card">
              <div className="muted">Catalog stations</div>
              <strong>{data.network.catalog_station_count}</strong>
            </div>
            <div className="metric-card">
              <div className="muted">Reporting at replay clock</div>
              <strong>
                {data.network.as_of_coverage_pct}% ({data.network.valid_stations_as_of}/{data.network.catalog_station_count})
              </strong>
            </div>
            <div className="metric-card">
              <div className="muted">Valid / Stale / Flagged / No sample</div>
              <strong>
                {data.network.valid_stations_as_of} / {data.network.stale_stations_as_of} /{' '}
                {data.network.flagged_stations_as_of} / {data.network.no_sample_stations_as_of}
              </strong>
            </div>
            <div className="metric-card">
              <div className="muted">Bin completeness</div>
              <strong>
                {data.network.completeness_pct == null ? "Unknown" : `${data.network.completeness_pct}%`} ({data.network.valid_bins_total}/{data.network.completeness_denominator})
              </strong>
            </div>
          </div>

          <div className="controls" style={{ marginBottom: '12px', flexWrap: 'wrap' }}>
            <label className="control">
              <span>Search station</span>
              <input
                type="search"
                aria-label="Search stations"
                placeholder="Name or ID"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
            <label className="control">
              <span>Status</span>
              <select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as 'all' | QualityStatus)}
              >
                <option value="all">All</option>
                <option value="valid">Valid</option>
                <option value="stale">Stale</option>
                <option value="flagged">Flagged</option>
                <option value="no_sample">No sample</option>
              </select>
            </label>
          </div>

          <div style={{ overflowX: 'auto', marginBottom: '16px' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>
                    <button type="button" className="link-btn" onClick={() => handleSort('station_name')}>
                      Station
                    </button>
                  </th>
                  <th>Coords (lat, lon)</th>
                  <th>
                    <button type="button" className="link-btn" onClick={() => handleSort('status')}>
                      Status
                    </button>
                  </th>
                  <th>Valid / Expected</th>
                  <th>
                    <button type="button" className="link-btn" onClick={() => handleSort('missing_count')}>
                      Missing
                    </button>
                  </th>
                  <th>
                    <button type="button" className="link-btn" onClick={() => handleSort('completeness_pct')}>
                      Completeness
                    </button>
                  </th>
                  <th>Gaps</th>
                </tr>
              </thead>
              <tbody>
                {filteredStations.map((st) => {
                  const isOpen = expandedStationId === st.station_id;
                  return (
                    <Fragment key={st.station_id}>
                      <tr>
                        <td>
                          {st.station_name} <span className="muted">({st.station_id})</span>
                        </td>
                        <td>
                          {st.latitude.toFixed(4)}, {st.longitude.toFixed(4)}
                        </td>
                        <td>{st.status}</td>
                        <td>
                          {st.valid_count} / {st.completeness_denominator}
                        </td>
                        <td>{st.missing_count}</td>
                        <td>{st.completeness_pct == null ? "Unknown" : `${st.completeness_pct}%`}</td>
                        <td>
                          <button
                            type="button"
                            className="link-btn"
                            onClick={() => setExpandedStationId(isOpen ? null : st.station_id)}
                          >
                            {isOpen ? 'Hide' : `${st.gaps.length} range(s)`}
                          </button>
                        </td>
                      </tr>
                      {isOpen && (
                        <tr key={`${st.station_id}-detail`}>
                          <td colSpan={7}>
                            <div>
                              <strong>Latest sample:</strong> {st.latest_observed_at_utc ? formatUtc(st.latest_observed_at_utc) : "None"} ? <strong>Age:</strong> {st.latest_age_seconds ?? "Unknown"} s ? <strong>Source:</strong> {st.source_id} · <strong>Coord quality:</strong>{' '}
                              {st.coordinate_quality} · <strong>Reason:</strong> {st.reason ?? 'OK'} ·{' '}
                              <strong>Provenance:</strong> {st.provenance}
                            </div>
                            {st.gaps.length > 0 && (
                              <ul style={{ margin: '6px 0 0 18px' }}>
                                {st.gaps.map((g) => (
                                  <li key={`${g.start_utc}-${g.status}`}>
                                    {g.status}: {formatUtc(g.start_utc)} to {formatUtc(g.end_utc)} ({g.hours}h)
                                  </li>
                                ))}
                              </ul>
                            )}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="alert alert--warn" role="status">
            <strong>Unavailable capabilities:</strong> Coverage radius ({data.unavailable_capabilities.coverage_radius}) ·
            Model reliability ({data.unavailable_capabilities.model_reliability})
          </div>
        </>
      )}
      <SpatialValidationPanel cityId={city?.city_id} parameterId={parameterId} />
    </section>
  );
}
