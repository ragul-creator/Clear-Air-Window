import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import {
  getCities,
  getLatestObservations,
  getObservationHistory,
  getParameters,
  getSources,
  getStations,
} from './api/client';
import { CurrentPanel } from './components/CurrentPanel';
import { ForecastPanel } from './components/ForecastPanel';
import { MapPanel } from './components/MapPanel';
import { PlannerPanel, type PlannerCandidateDraft } from './components/PlannerPanel';
import { ReliabilityPanel } from './components/ReliabilityPanel';
import { StationDetail } from './components/StationDetail';
import { StationList } from './components/StationList';
import type {
  CityRecord,
  HistoryResponse,
  LatestObservationItem,
  ParameterRecord,
  SourceRecord,
  StationRecord,
} from './types/api';
import { buildHourlySteps, formatLocalDateKey, formatLocalDateTime, formatLocalHour, formatUtc } from './utils/time';

const AnalyticsPanel = lazy(() => import("./components/AnalyticsPanel").then(module => ({ default: module.AnalyticsPanel })));

export default function App() {
  const [cities, setCities] = useState<CityRecord[]>([]);
  const [parameters, setParameters] = useState<ParameterRecord[]>([]);
  const [sources, setSources] = useState<SourceRecord[]>([]);
  const [provenance, setProvenance] = useState<string>('');
  const [snapshotId, setSnapshotId] = useState<string | null>(null);

  const [selectedCityId, setSelectedCityId] = useState<string>('');
  const [selectedParameterId, setSelectedParameterId] = useState<string>('');
  const [timeSteps, setTimeSteps] = useState<string[]>([]);
  const [timeIndex, setTimeIndex] = useState<number>(0);

  const [stations, setStations] = useState<StationRecord[]>([]);
  const [stationSearch, setStationSearch] = useState<string>('');
  const [latestItems, setLatestItems] = useState<LatestObservationItem[]>([]);
  const [selectedStationId, setSelectedStationId] = useState<string | null>(null);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [playSpeedMs, setPlaySpeedMs] = useState<number>(1500);

  const [history, setHistory] = useState<HistoryResponse | null>(null);
  const [historyLoading, setHistoryLoading] = useState<boolean>(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<'explorer' | 'planner' | 'analytics' | 'reliability' | 'current' | 'forecast'>('explorer');
  const [viewMode, setViewMode] = useState<'map' | 'list'>('map');
  const [mapStyleError, setMapStyleError] = useState<string | null>(null);
  const [candidateDrafts, setCandidateDrafts] = useState<PlannerCandidateDraft[]>([]);

  const [loadingInit, setLoadingInit] = useState<boolean>(true);
  const [loadingData, setLoadingData] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const selectedCity = useMemo(
    () => cities.find((c) => c.city_id === selectedCityId) ?? null,
    [cities, selectedCityId],
  );

  const activeAsOf = timeSteps[timeIndex] ?? selectedCity?.window_end_utc ?? undefined;
  const cityTz = selectedCity?.timezone ?? 'Asia/Kolkata';

  const filteredStations = useMemo(() => {
    const q = stationSearch.trim().toLowerCase();
    if (!q) return stations;
    return stations.filter(
      (s) => s.name.toLowerCase().includes(q) || s.station_id.toLowerCase().includes(q),
    );
  }, [stations, stationSearch]);

  const dateOptions = useMemo(() => {
    const seen = new Set<string>();
    const out: string[] = [];
    for (const step of timeSteps) {
      const key = formatLocalDateKey(step, cityTz);
      if (key && !seen.has(key)) {
        seen.add(key);
        out.push(key);
      }
    }
    return out;
  }, [timeSteps, cityTz]);

  const activeDateKey = activeAsOf ? formatLocalDateKey(activeAsOf, cityTz) : '';

  const hourOptions = useMemo(() => {
    return timeSteps
      .map((step, index) => ({
        step,
        index,
        dateKey: formatLocalDateKey(step, cityTz),
        hourLabel: formatLocalHour(step, cityTz),
      }))
      .filter((item) => item.dateKey === activeDateKey);
  }, [timeSteps, activeDateKey, cityTz]);

  useEffect(() => {
    if (!isPlaying || loadingData || activeTab === 'current') return;
    if (timeIndex >= timeSteps.length - 1) {
      setIsPlaying(false);
      return;
    }
    const id = window.setTimeout(() => setTimeIndex((prev) => Math.min(prev + 1, timeSteps.length - 1)), playSpeedMs);
    return () => window.clearTimeout(id);
  }, [isPlaying, timeIndex, timeSteps.length, playSpeedMs, loadingData, activeTab]);

  useEffect(() => {
    setIsPlaying(false);
  }, [selectedCityId, selectedParameterId, activeTab]);

  useEffect(() => {
    if (activeTab !== 'explorer' || !stationSearch.trim()) return;
    if (filteredStations.length > 0 && !filteredStations.some(s => s.station_id === selectedStationId)) {
      setSelectedStationId(filteredStations[0].station_id);
    }
  }, [activeTab, stationSearch, filteredStations, selectedStationId]);

  const latestByStation = useMemo(() => {
    const map = new Map<string, LatestObservationItem>();
    for (const item of latestItems) {
      map.set(item.station_id, item);
    }
    return map;
  }, [latestItems]);

  const selectedStation = useMemo(
    () => stations.find((s) => s.station_id === selectedStationId) ?? null,
    [stations, selectedStationId],
  );

  const selectedLatest = selectedStationId ? latestByStation.get(selectedStationId) ?? null : null;

  const handleStyleError = useCallback((message: string) => {
    setMapStyleError(message);
  }, []);

  const handleMapClickCandidate = useCallback((lat: number, lon: number) => {
    setCandidateDrafts((prev) => {
      if (prev.length >= (selectedCity?.comparison_limits?.max_candidates ?? 0)) return prev;
      const bounds = selectedCity?.bbox_wgs84;
      if (bounds && (lon < bounds[0] || lat < bounds[1] || lon > bounds[2] || lat > bounds[3])) return prev;
      if (prev.some((c) => c.lat.trim() && c.lon.trim() && Math.abs(Number(c.lat) - lat) < 1e-6 && Math.abs(Number(c.lon) - lon) < 1e-6)) return prev;
      const used = new Set(prev.map((c) => c.id));
      let n = prev.length + 1;
      while (used.has(`c${n}`)) n += 1;
      return [...prev, { id: `c${n}`, label: `Map point ${n}`, lat: String(lat), lon: String(lon) }];
    });
  }, [selectedCity]);

  const validCandidatePoints = useMemo(
    () =>
      candidateDrafts
        .filter((c) => c.lat.trim() !== "" && c.lon.trim() !== "")
        .map((c) => ({ id: c.id, label: c.label || c.id, lat: Number(c.lat), lon: Number(c.lon) }))
        .filter((c) => Number.isFinite(c.lat) && Number.isFinite(c.lon)),
    [candidateDrafts],
  );

  // Load cities & sources dynamically from API
  useEffect(() => {
    let cancelled = false;
    setLoadingInit(true);
    setError(null);

    Promise.all([getCities(), getSources()])
      .then(([citiesRes, sourcesRes]) => {
        if (cancelled) return;
        setCities(citiesRes.items);
        setSources(sourcesRes.items);
        setProvenance(citiesRes.provenance);
        setSnapshotId(citiesRes.snapshot_id ?? null);
        if (citiesRes.items.length > 0) {
          setSelectedCityId(citiesRes.items[0].city_id);
        }
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : 'Failed to load replay metadata from API.');
      })
      .finally(() => {
        if (!cancelled) setLoadingInit(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  // Load parameters and build time slider steps when city changes
  useEffect(() => {
    if (!selectedCityId) return;
    let cancelled = false;

    const city = cities.find((c) => c.city_id === selectedCityId);
    const steps = buildHourlySteps(city?.window_start_utc, city?.window_end_utc);
    setTimeSteps(steps);
    setTimeIndex(Math.max(0, steps.length - 1));
    setSelectedStationId(null);

    getParameters(selectedCityId)
      .then((res) => {
        if (cancelled) return;
        setParameters(res.items);
        if (res.items.length > 0) {
          setSelectedParameterId((prev) =>
            res.items.some((p) => p.parameter_id === prev) ? prev : res.items[0].parameter_id,
          );
        } else {
          setSelectedParameterId('');
        }
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : 'Failed to load parameters.');
      });

    return () => {
      cancelled = true;
    };
  }, [selectedCityId, cities]);

  // Load stations & latest-as-of readings when city, parameter, or time changes
  useEffect(() => {
    if (!selectedCityId || !selectedParameterId) return;
    let cancelled = false;
    setLoadingData(true);
    setError(null);
    setLatestItems([]);

    Promise.all([
      getStations(selectedCityId, selectedParameterId),
      getLatestObservations(selectedCityId, selectedParameterId, activeAsOf),
    ])
      .then(([stationsRes, latestRes]) => {
        if (cancelled) return;
        setStations(stationsRes.items);
        setLatestItems(latestRes.items);
        setProvenance(latestRes.provenance);
        setSnapshotId(latestRes.snapshot_id ?? null);
        setSelectedStationId((prev) =>
          prev && stationsRes.items.some((s) => s.station_id === prev)
            ? prev
            : stationsRes.items[0]?.station_id ?? null,
        );
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : 'Failed to load stations or observations.');
      })
      .finally(() => {
        if (!cancelled) setLoadingData(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedCityId, selectedParameterId, activeAsOf]);

  // Load selected station history as of active cutoff
  useEffect(() => {
    if (!selectedStationId || !selectedParameterId) {
      setHistory(null);
      return;
    }
    let cancelled = false;
    setHistoryLoading(true);
    setHistoryError(null);

    getObservationHistory(selectedStationId, selectedParameterId, activeAsOf)
      .then((res) => {
        if (cancelled) return;
        setHistory(res);
      })
      .catch((err) => {
        if (cancelled) return;
        setHistory(null);
        setHistoryError(err instanceof Error ? err.message : 'Failed to load station history.');
      })
      .finally(() => {
        if (!cancelled) setHistoryLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedStationId, selectedParameterId, activeAsOf]);

  return (
    <div className="app">
      <header className="replay-banner" role="banner">
        <div className="replay-banner__left">
          <span className="pill-historical">{activeTab === 'current' ? 'CURRENT EVIDENCE' : 'HISTORICAL REPLAY ONLY'}</span>
          <span>
            {activeTab === 'current' ? 'Measured stations and regional model context are separate' : selectedCity?.window_start_ist && selectedCity?.window_end_exclusive_ist
              ? `Archive window: ${selectedCity.window_start_ist} to ${selectedCity.window_end_exclusive_ist} (excl.)`
              : 'Historical archive replay — no live data, forecasts, or AQI claims'}
          </span>
        </div>
        <div className="replay-banner__right">
          {activeTab !== 'current' && <span>As of: {formatUtc(activeAsOf)}</span>}
          {activeTab !== 'current' && snapshotId && <span className="muted"> · snapshot: {snapshotId}</span>}
        </div>
      </header>

      <div className="topbar">
        <div>
          <h1>Clear Air Window</h1>
          <p className="subtitle">Air pollution explorer, monitoring and experimental forecasting</p>
        </div>
        <div className="controls" aria-label="Explorer filters">
          <nav className="view-toggle" role="tablist" aria-label="Primary navigation">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'explorer'}
              className={activeTab === 'explorer' ? 'active' : ''}
              onClick={() => setActiveTab('explorer')}
            >
              Explorer
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'planner'}
              className={activeTab === 'planner' ? 'active' : ''}
              onClick={() => setActiveTab('planner')}
            >
              Planner
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'analytics'}
              className={activeTab === 'analytics' ? 'active' : ''}
              onClick={() => setActiveTab('analytics')}
            >
              Analytics
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'reliability'}
              className={activeTab === 'reliability' ? 'active' : ''}
              onClick={() => setActiveTab('reliability')}
            >
              Reliability
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'current'}
              className={activeTab === 'current' ? 'active' : ''}
              onClick={() => setActiveTab('current')}
            >
              Current
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'forecast'}
              className={activeTab === 'forecast' ? 'active' : ''}
              onClick={() => setActiveTab('forecast')}
            >
              Forecast
            </button>
          </nav>

          <label className="control">
            <span>City</span>
            <select
              aria-label="City"
              value={selectedCityId}
              onChange={(e) => setSelectedCityId(e.target.value)}
              disabled={cities.length === 0}
            >
              {cities.map((c) => (
                <option key={c.city_id} value={c.city_id}>
                  {c.display_name}
                </option>
              ))}
            </select>
          </label>

          <label className="control">
            <span>Parameter</span>
            <select
              aria-label="Parameter"
              value={selectedParameterId}
              onChange={(e) => setSelectedParameterId(e.target.value)}
              disabled={parameters.length === 0}
            >
              {parameters.map((p) => (
                <option key={p.parameter_id} value={p.parameter_id}>
                  {p.name} ({p.canonical_unit})
                </option>
              ))}
            </select>
          </label>

          {activeTab === 'explorer' && (
            <>
              <label className="control">
                <span>Find station</span>
                <input
                  type="search"
                  aria-label="Search stations"
                  placeholder="Search station name…"
                  value={stationSearch}
                  onChange={(e) => setStationSearch(e.target.value)}
                />
              </label>

              <label className="control">
                <span>Station</span>
                <select
                  aria-label="Station"
                  value={filteredStations.some(s => s.station_id === selectedStationId) ? selectedStationId ?? '' : ''}
                  onChange={(e) => setSelectedStationId(e.target.value || null)}
                  disabled={filteredStations.length === 0}
                >
                  {filteredStations.length === 0 && <option value="">No matching stations</option>}
                  {filteredStations.map((s) => (
                    <option key={s.station_id} value={s.station_id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}

          {activeTab === 'explorer' && <div className="view-toggle" role="group" aria-label="View mode">
            <button
              type="button"
              className={viewMode === 'map' ? 'active' : ''}
              onClick={() => setViewMode('map')}
            >
              Map
            </button>
            <button
              type="button"
              className={viewMode === 'list' ? 'active' : ''}
              onClick={() => setViewMode('list')}
            >
              2D List
            </button>
          </div>}
        </div>
      </div>

      {activeTab !== 'current' && timeSteps.length > 1 && (
        <div className="time-bar" role="region" aria-label="Replay time controls">
          <div className="time-bar__controls">
            <button
              type="button"
              aria-label="Previous hour"
              disabled={timeIndex <= 0}
              onClick={() => { setIsPlaying(false); setTimeIndex((i) => Math.max(0, i - 1)); }}
            >
              Prev
            </button>
            <button
              type="button"
              aria-label={isPlaying ? 'Pause replay' : 'Play replay'}
              onClick={() => {
                if (timeIndex >= timeSteps.length - 1) setTimeIndex(0);
                setIsPlaying((p) => !p);
              }}
            >
              {isPlaying ? 'Pause' : 'Play'}
            </button>
            <button
              type="button"
              aria-label="Next hour"
              disabled={timeIndex >= timeSteps.length - 1}
              onClick={() => { setIsPlaying(false); setTimeIndex((i) => Math.min(timeSteps.length - 1, i + 1)); }}
            >
              Next
            </button>
            <select
              aria-label="Playback speed"
              value={playSpeedMs}
              onChange={(e) => setPlaySpeedMs(Number(e.target.value))}
            >
              <option value={1500}>1x</option>
              <option value={800}>2x</option>
              <option value={400}>4x</option>
            </select>
            <select
              aria-label="Replay date"
              value={activeDateKey}
              onChange={(e) => {
                const nextIdx = timeSteps.findIndex((s) => formatLocalDateKey(s, cityTz) === e.target.value);
                if (nextIdx >= 0) {
                  setIsPlaying(false);
                  setTimeIndex(nextIdx);
                }
              }}
            >
              {dateOptions.map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
            <select
              aria-label="Replay hour"
              value={timeIndex}
              onChange={(e) => {
                setIsPlaying(false);
                setTimeIndex(Number(e.target.value));
              }}
            >
              {hourOptions.map((h) => (
                <option key={h.index} value={h.index}>{h.hourLabel}</option>
              ))}
            </select>
          </div>
          <label htmlFor="time-slider" className="time-bar__label">
            <strong>{formatLocalDateTime(activeAsOf, cityTz)}</strong> ({formatUtc(activeAsOf)})
          </label>
          <input
            id="time-slider"
            type="range"
            min={0}
            max={timeSteps.length - 1}
            step={1}
            value={timeIndex}
            onChange={(e) => { setIsPlaying(false); setTimeIndex(Number(e.target.value)); }}
          />
          <span className="time-bar__count">
            {timeIndex + 1} / {timeSteps.length}h
          </span>
        </div>
      )}

      {error && (
        <div className="alert alert--error" role="alert">
          {error}
        </div>
      )}

      {activeTab === 'explorer' && mapStyleError && viewMode === 'map' && (
        <div className="alert alert--warn" role="status">
          Map style error detected.{' '}
          <button type="button" className="link-btn" onClick={() => setViewMode('list')}>
            Open 2D List fallback
          </button>
        </div>
      )}

      {loadingInit ? (
        <div className="loading-box" role="status">
          Loading historical replay metadata…
        </div>
      ) : activeTab === 'planner' ? (
        <PlannerPanel
          city={selectedCity}
          parameterId={selectedParameterId}
          activeAsOf={activeAsOf}
          stations={stations}
          candidates={candidateDrafts}
          onCandidatesChange={setCandidateDrafts}
        />
      ) : activeTab === 'analytics' ? (
        <Suspense fallback={<div className="inline-loading">Loading analytics chart?</div>}>
        <AnalyticsPanel
          city={selectedCity}
          parameterId={selectedParameterId}
          activeAsOf={activeAsOf}
          stations={stations}
        />
        </Suspense>
      ) : activeTab === 'reliability' ? (
        <ReliabilityPanel
          city={selectedCity}
          parameterId={selectedParameterId}
          activeAsOf={activeAsOf}
          onOpenExplorer={() => {
            setActiveTab('explorer');
            setViewMode('map');
          }}
        />
      ) : activeTab === 'current' ? (
        <CurrentPanel
          city={selectedCity}
          parameterId={selectedParameterId}
        />
      ) : activeTab === 'forecast' ? (
        <ForecastPanel
          city={selectedCity}
          stations={stations}
          selectedStationId={selectedStationId}
          onSelectStation={setSelectedStationId}
          parameterId={selectedParameterId}
          activeAsOf={activeAsOf}
        />
      ) : (
        <main className="workspace">
          <section className="primary-pane">
            {loadingData && <div className="inline-loading">Refreshing station readings…</div>}
            {viewMode === 'map' ? (
              <MapPanel
                city={selectedCity}
                stations={filteredStations}
                latestByStation={latestByStation}
                selectedStationId={selectedStationId}
                onSelectStation={setSelectedStationId}
                onStyleError={handleStyleError}
                onMapClickCandidate={handleMapClickCandidate}
                candidatePoints={validCandidatePoints}
              />
            ) : (
              <StationList
                stations={filteredStations}
                latestByStation={latestByStation}
                selectedStationId={selectedStationId}
                onSelectStation={setSelectedStationId}
              />
            )}
          </section>

          <StationDetail
            station={selectedStation}
            latest={selectedLatest}
            history={history}
            historyLoading={historyLoading}
            historyError={historyError}
          />
        </main>
      )}

      <footer className="attribution-footer">
        <div>
          <strong>Source attribution:</strong> {provenance || 'Loaded from API'}
          {sources.length > 0 && (
            <>
              {' '}
              —{' '}
              {sources.map((s) => (
                <a key={s.source_id} href={s.docs_url} target="_blank" rel="noreferrer">
                  {s.display_name} ({s.license_id})
                </a>
              ))}
            </>
          )}
        </div>
        <div className="muted">Historical replay only · No AQI, forecast, or health/safety claims</div>
      </footer>
    </div>
  );
}
