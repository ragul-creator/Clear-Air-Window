import { useEffect, useMemo, useRef, useState } from 'react';
import * as echarts from 'echarts/core';
import type { EChartsOption } from 'echarts';
import { LineChart } from 'echarts/charts';
import { GridComponent, TooltipComponent, LegendComponent, DataZoomComponent, AriaComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
echarts.use([LineChart, GridComponent, TooltipComponent, LegendComponent, DataZoomComponent, AriaComponent, CanvasRenderer]);
import { getAnalytics } from '../api/client';
import type { AnalyticsResponse, CityRecord, StationRecord } from '../types/api';
import { buildCsv, downloadCsv } from '../utils/csv';
import { formatUtc } from '../utils/time';

interface AnalyticsPanelProps {
  city: CityRecord | null;
  parameterId: string;
  activeAsOf?: string;
  stations: StationRecord[];
}

function toDatetimeLocalUtc(iso?: string | null): string {
  if (!iso) return '';
  return iso.slice(0, 16);
}

function fromDatetimeLocalUtc(value: string): string {
  if (!value) return '';
  return `${value}:00Z`;
}

export function AnalyticsPanel({ city, parameterId, activeAsOf, stations }: AnalyticsPanelProps) {
  const maxStations = city?.analytics_limits?.max_stations ?? 0;
  const maxHours = city?.analytics_limits?.max_hours ?? 0;
  const defaultFrom = toDatetimeLocalUtc(city?.window_start_utc);
  const defaultTo = toDatetimeLocalUtc(activeAsOf ?? city?.window_end_utc);

  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [fromLocal, setFromLocal] = useState<string>(defaultFrom);
  const [toLocal, setToLocal] = useState<string>(defaultTo);
  const [applied, setApplied] = useState<{ from: string; to: string; ids: string[] } | null>(null);

  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [showTable, setShowTable] = useState<boolean>(false);

  const chartRef = useRef<HTMLDivElement | null>(null);
  const chartInstance = useRef<echarts.EChartsType | null>(null);

  const validRange = (from: string, to: string) => {
    const start = Date.parse(fromDatetimeLocalUtc(from));
    const end = Date.parse(fromDatetimeLocalUtc(to));
    const base = Date.parse(city?.window_start_utc ?? '');
    const cutoff = Date.parse(activeAsOf ?? '');
    return Number.isFinite(start) && Number.isFinite(end) && Number.isFinite(base) &&
      start >= base && end <= cutoff && end > start &&
      (end - start) / 3600000 <= maxHours &&
      (start - base) % 3600000 === 0 && (end - base) % 3600000 === 0;
  };
  const dirty = !applied || applied.from !== fromLocal || applied.to !== toLocal ||
    applied.ids.join('|') !== selectedIds.join('|');
  const validDraft = validRange(fromLocal, toLocal) && selectedIds.length > 0 && selectedIds.length <= maxStations;

  useEffect(() => {
    const from = toDatetimeLocalUtc(city?.window_start_utc);
    const to = toDatetimeLocalUtc(activeAsOf ?? city?.window_end_utc);
    const sampled = stations.filter((st) => st.has_sample_data).slice(0, Math.min(2, maxStations));
    const ids = (sampled.length ? sampled : stations.slice(0, Math.min(1, maxStations))).map(st => st.station_id);
    setFromLocal(from);
    setToLocal(to);
    setSelectedIds(ids);
    setApplied({ from, to, ids });
  }, [city?.city_id, city?.window_start_utc, city?.window_end_utc, activeAsOf, stations, maxStations, parameterId]);

  useEffect(() => {
    setData(null);
    setError(null);
    setLoading(false);
    if (!city?.city_id || !parameterId || !applied || !activeAsOf ||
      !validRange(applied.from, applied.to) || !applied.ids.length || applied.ids.length > maxStations) return;
    const controller = new AbortController();
    setLoading(true);

    getAnalytics({
      cityId: city.city_id, parameterId,
      fromUtc: fromDatetimeLocalUtc(applied.from),
      toUtc: fromDatetimeLocalUtc(applied.to),
      asOfUtc: activeAsOf, stationIds: applied.ids,
    }, controller.signal)
      .then(res => { if (!controller.signal.aborted) setData(res); })
      .catch(err => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Failed to load analytics.');
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [city?.city_id, parameterId, applied, activeAsOf, maxHours, maxStations]);

  useEffect(() => {
    if (!chartRef.current || !data || dirty || loading || data.stations.length === 0) return;
    if (typeof window === 'undefined') return;
    let observer: ResizeObserver | null = null;
    try {
      if (!chartInstance.current) {
        chartInstance.current = echarts.init(chartRef.current);
      }
      const xLabels = data.stations[0].bins.map((b) => b.period_start_utc.slice(5, 16).replace('T', ' '));
      const option: EChartsOption = {
        aria: { enabled: true },
        tooltip: {
          trigger: 'axis',
          renderMode: 'richText',
          axisPointer: { type: 'line' },
        },
        legend: {
          top: 0,
          type: 'scroll',
        },
        grid: { left: 48, right: 20, top: 40, bottom: 60 },
        dataZoom: [
          { type: 'inside' },
          { type: 'slider', height: 18, bottom: 12 },
        ],
        xAxis: {
          type: 'category',
          data: xLabels,
          name: 'UTC',
        },
        yAxis: {
          type: 'value',
          name: data.unit ?? '',
        },
        series: data.stations.map((st) => ({
          name: st.station_name,
          type: 'line',
          connectNulls: false,
          showSymbol: true,
          symbolSize: 5,
          data: st.bins.map((b) => (b.status === 'available' ? b.value : null)),
        })),
      };
      chartInstance.current.setOption(option, true);
      if (typeof ResizeObserver !== "undefined") { observer = new ResizeObserver(() => chartInstance.current?.resize()); observer.observe(chartRef.current); }
    } catch {
      // jsdom or canvas-less environments can safely skip ECharts rendering
    }
    return () => {
      observer?.disconnect();
      chartInstance.current?.dispose();
      chartInstance.current = null;
    };
  }, [data, dirty, loading]);

  const toggleStation = (stationId: string) => {
    setSelectedIds((prev) => {
      if (prev.includes(stationId)) {
        return prev.length > 1 ? prev.filter((id) => id !== stationId) : prev;
      }
      if (prev.length >= maxStations) return prev;
      return [...prev, stationId];
    });
  };

  const handleReset = () => {
    const sampled = stations.filter(st => st.has_sample_data).slice(0, Math.min(2, maxStations));
    const ids = (sampled.length ? sampled : stations.slice(0, Math.min(1, maxStations))).map(st => st.station_id);
    setFromLocal(defaultFrom);
    setToLocal(defaultTo);
    setSelectedIds(ids);
    setApplied({ from: defaultFrom, to: defaultTo, ids });
  };

  const handleExportCsv = () => {
    if (!data || dirty) return;
    const headers = [
      'city_id',
      'parameter_id',
      'station_id',
      'station_name',
      'period_start_utc',
      'period_end_utc',
      'value',
      'unit',
      'status',
      'quality_flags',
      'source_ref',
      'provenance',
    ];
    const rows: unknown[][] = [];
    for (const st of data.stations) {
      for (const b of st.bins) {
        rows.push([
          data.city_id,
          data.parameter_id,
          st.station_id,
          st.station_name,
          b.period_start_utc,
          b.period_end_utc,
          b.value ?? '',
          st.unit ?? '',
          b.status,
          b.quality_flags.join(';'),
          b.source_ref ?? '',
          st.provenance,
        ]);
      }
    }
    const csv = buildCsv(headers, rows);
    downloadCsv(`analytics_${data.city_id}_${data.parameter_id}.csv`, csv);
  };

  const tabularRows = useMemo(() => {
    if (!data) return [];
    const out: Array<{
      station_name: string;
      station_id: string;
      period_start_utc: string;
      value: number | null;
      status: string;
      unit: string;
    }> = [];
    for (const st of data.stations) {
      for (const b of st.bins) {
        out.push({
          station_name: st.station_name,
          station_id: st.station_id,
          period_start_utc: b.period_start_utc,
          value: b.value,
          status: b.status,
          unit: st.unit ?? '',
        });
      }
    }
    return out;
  }, [data]);

  return (
    <section className="detail-panel dashboard-panel" aria-label="Environmental Analytics">
      <div className="detail-panel__header">
        <div>
          <h2>Environmental Analytics</h2>
          <p className="muted">
            Measured hourly values; gaps remain empty. Local pattern timezone:{' '}
            {data?.city_timezone ?? city?.timezone ?? 'UTC'} · Input times in UTC.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <button type="button" onClick={() => setShowTable((v) => !v)}>
            {showTable ? 'Hide table' : 'Show table'}
          </button>
          <button type="button" onClick={handleExportCsv} disabled={!data || dirty || loading}>
            Export CSV
          </button>
        </div>
      </div>

      <div className="controls" style={{ marginBottom: '12px', flexWrap: 'wrap' }}>
        <label className="control">
          <span>From (UTC)</span>
          <input
            type="datetime-local"
            aria-label="Analytics from UTC"
            min={defaultFrom}
            max={defaultTo}
            step={3600}
            value={fromLocal}
            onChange={(e) => setFromLocal(e.target.value)}
          />
        </label>
        <label className="control">
          <span>To (UTC)</span>
          <input
            type="datetime-local"
            aria-label="Analytics to UTC"
            min={defaultFrom}
            max={defaultTo}
            step={3600}
            value={toLocal}
            onChange={(e) => setToLocal(e.target.value)}
          />
        </label>
        <button type="button" disabled={!validDraft || loading} onClick={() => setApplied({ from: fromLocal, to: toLocal, ids: [...selectedIds] })}>
          Apply
        </button>
        <button type="button" onClick={handleReset}>
          Reset
        </button>
      </div>

      <fieldset style={{ marginBottom: '12px', border: '1px solid #d0d7de', borderRadius: '6px', padding: '8px 12px' }}>
        <legend>
          Stations ({selectedIds.length} / {maxStations} max)
        </legend>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
          {stations.map((st) => {
            const checked = selectedIds.includes(st.station_id);
            return (
              <label key={st.station_id} style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '0.85rem' }}>
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={!checked && selectedIds.length >= maxStations}
                  onChange={() => toggleStation(st.station_id)}
                />
                <span>{st.name}</span>
              </label>
            );
          })}
        </div>
      </fieldset>

      {!validDraft && <p className="muted">Choose a completed hourly range within the archive and replay clock, and at least one station.</p>}
      {dirty && validDraft && <p className="muted">Filters changed. Apply to load matching observations.</p>}
      {error && (
        <div className="alert alert--error" role="alert">
          {error}
        </div>
      )}
      {loading && <div className="inline-loading">Loading analytics series…</div>}

      {!loading && data && !dirty && (
        <>
          <div
            ref={chartRef}
            aria-label="Time series chart"
            style={{ width: '100%', height: '320px', marginBottom: '16px' }}
          />

          <div style={{ overflowX: 'auto', marginBottom: '16px' }}>
            <h3>Per-station metrics</h3>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Station</th>
                  <th>Valid / Expected</th>
                  <th>Missing</th>
                  <th>Flagged</th>
                  <th>Coverage</th>
                  <th>Min</th>
                  <th>Median</th>
                  <th>Max</th>
                  <th>Latest (UTC)</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {data.stations.map((st) => (
                  <tr key={st.station_id}>
                    <td>{st.station_name}</td>
                    <td>
                      {st.count} / {st.completeness_denominator}
                    </td>
                    <td>{st.missing_count}</td>
                    <td>{st.flagged_count}</td>
                    <td>{st.completeness_pct == null ? "Unknown" : `${st.completeness_pct}%`}</td>
                    <td>{st.min_value ?? '—'}</td>
                    <td>{st.median_value ?? '—'}</td>
                    <td>{st.max_value ?? '—'}</td>
                    <td>{st.latest_observed_at_utc ? formatUtc(st.latest_observed_at_utc) : '—'}</td>
                    <td>{st.latest_status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div style={{ overflowX: 'auto', marginBottom: '16px' }}>
            <h3>Hour-of-day pattern ({data.city_timezone})</h3>
            {data.stations.map((st) => {
              const nonEmpty = st.hour_of_day.filter((h) => h.count > 0);
              return (
                <div key={st.station_id} style={{ marginBottom: '12px' }}>
                  <strong>{st.station_name}</strong>
                  {nonEmpty.length === 0 ? (
                    <p className="muted">No available samples in selected window.</p>
                  ) : (
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Hour</th>
                          <th>n</th>
                          <th>Min</th>
                          <th>Median</th>
                          <th>Mean</th>
                          <th>Max</th>
                        </tr>
                      </thead>
                      <tbody>
                        {nonEmpty.map((h) => (
                          <tr key={h.hour}>
                            <td>{String(h.hour).padStart(2, '0')}:00</td>
                            <td>{h.count}</td>
                            <td>{h.min ?? '—'}</td>
                            <td>{h.median ?? '—'}</td>
                            <td>{h.mean ?? '—'}</td>
                            <td>{h.max ?? '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              );
            })}
          </div>

          {showTable && (
            <div style={{ overflowX: 'auto', marginBottom: '16px' }}>
              <h3>Hourly bins table</h3>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Station</th>
                    <th>Period start (UTC)</th>
                    <th>Value</th>
                    <th>Unit</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {tabularRows.map((row) => (
                    <tr key={`${row.station_id}-${row.period_start_utc}`}>
                      <td>{row.station_name}</td>
                      <td>{formatUtc(row.period_start_utc)}</td>
                      <td>{row.value ?? 'null'}</td>
                      <td>{row.unit}</td>
                      <td>{row.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="alert alert--warn" role="status">
            <strong>Unavailable capabilities:</strong> Weather ({data.unavailable_capabilities.weather}) · Forecast (
            {data.unavailable_capabilities.forecast})
          </div>
        </>
      )}
    </section>
  );
}
