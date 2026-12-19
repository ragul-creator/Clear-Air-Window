import { useEffect, useMemo, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import type { CityRecord, LatestObservationItem, QualityStatus, StationRecord } from '../types/api';
import { formatUtc } from '../utils/time';

interface MapPanelProps {
  city: CityRecord | null;
  stations: StationRecord[];
  latestByStation: Map<string, LatestObservationItem>;
  selectedStationId: string | null;
  onSelectStation: (stationId: string) => void;
  onStyleError: (message: string) => void;
  onMapClickCandidate?: (lat: number, lon: number) => void;
  candidatePoints?: Array<{ id: string; label: string; lat: number; lon: number }>;
}

const DEFAULT_STYLE_URL = import.meta.env.VITE_MAP_STYLE_URL || 'https://tiles.openfreemap.org/styles/liberty';

function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}

function detectExtrusionLayer(map: maplibregl.Map): { id: string; minzoom?: number } | null {
  try {
    const layers = map.getStyle()?.layers;
    if (!Array.isArray(layers)) return null;
    const found = layers.find((layer) => layer.type === 'fill-extrusion' && ('source-layer' in layer && layer['source-layer'] === 'building' || /building/i.test(layer.id)));
    if (!found) return null;
    return {
      id: found.id,
      minzoom: typeof (found as { minzoom?: number }).minzoom === 'number'
        ? (found as { minzoom?: number }).minzoom
        : undefined,
    };
  } catch {
    return null;
  }
}

function interpolateRgb(a: [number, number, number], b: [number, number, number], t: number): string {
  const clamped = Math.max(0, Math.min(1, t));
  const r = Math.round(a[0] + (b[0] - a[0]) * clamped);
  const g = Math.round(a[1] + (b[1] - a[1]) * clamped);
  const bl = Math.round(a[2] + (b[2] - a[2]) * clamped);
  return `rgb(${r}, ${g}, ${bl})`;
}

function relativeConcentrationColor(value: number, min: number, max: number): string {
  if (!Number.isFinite(value) || !Number.isFinite(min) || !Number.isFinite(max)) return '#64748b';
  if (max <= min) return '#0f766e';
  const t = (value - min) / (max - min);
  // Scientific sequential ramp (not health/AQI categories): teal -> amber -> violet
  if (t <= 0.5) {
    return interpolateRgb([15, 118, 110], [217, 119, 6], t * 2);
  }
  return interpolateRgb([217, 119, 6], [126, 34, 206], (t - 0.5) * 2);
}

function statusNeutralColor(status?: QualityStatus): string {
  switch (status) {
    case 'stale':
      return '#94a3b8';
    case 'flagged':
      return '#9ca3af';
    default:
      return '#cbd5e1';
  }
}

export function MapPanel({
  city,
  stations,
  latestByStation,
  selectedStationId,
  onSelectStation,
  onStyleError,
  onMapClickCandidate,
  candidatePoints = [],
}: MapPanelProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<Map<string, maplibregl.Marker>>(new Map());
  const candidateMarkersRef = useRef<maplibregl.Marker[]>([]);
  const onMapClickRef = useRef(onMapClickCandidate);
  onMapClickRef.current = onMapClickCandidate;

  const [mapState, setMapState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [extrusionLayer, setExtrusionLayer] = useState<{ id: string; minzoom?: number } | null>(null);
  const [is3D, setIs3D] = useState<boolean>(false);
  const [pitch, setPitch] = useState<number>(0);

  const valueScale = useMemo(() => {
    let min = Infinity;
    let max = -Infinity;
    let count = 0;
    let unit = '';
    for (const station of stations) {
      const latest = latestByStation.get(station.station_id);
      const val = latest?.observation?.value;
      if (latest?.status === 'valid' && typeof val === 'number' && Number.isFinite(val)) {
        if (val < min) min = val;
        if (val > max) max = val;
        count += 1;
        if (!unit && latest.observation?.unit) unit = latest.observation.unit;
      }
    }
    return count > 0 ? { min, max, count, unit } : null;
  }, [stations, latestByStation]);

  useEffect(() => {
    if (!containerRef.current) return;
    let cancelled = false;

    const initialCenter: [number, number] =
      city?.bbox_wgs84 && city.bbox_wgs84.length === 4
        ? [(city.bbox_wgs84[0] + city.bbox_wgs84[2]) / 2, (city.bbox_wgs84[1] + city.bbox_wgs84[3]) / 2]
        : [78.9629, 20.5937];

    setMapState('loading');
    setErrorMessage(null);
    setExtrusionLayer(null);

    let map: maplibregl.Map;
    try {
      map = new maplibregl.Map({
        container: containerRef.current,
        style: DEFAULT_STYLE_URL,
        center: initialCenter,
        zoom: 10.5,
        attributionControl: { compact: true },
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to initialize MapLibre GL map.';
      setMapState('error');
      setErrorMessage(msg);
      onStyleError(msg);
      return;
    }

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right');

    map.on('load', () => {
      if (cancelled) return;
      const detected = detectExtrusionLayer(map);
      setExtrusionLayer(detected);
      setMapState('ready');
    });

    map.on('click', (event: maplibregl.MapMouseEvent) => {
      if (cancelled || !onMapClickRef.current) return;
      onMapClickRef.current(
        Number(event.lngLat.lat.toFixed(6)),
        Number(event.lngLat.lng.toFixed(6)),
      );
    });

    map.on('error', (event) => {
      if (cancelled) return;
      const msg =
        (event as { error?: { message?: string } })?.error?.message ||
        `Map style failed to load (${DEFAULT_STYLE_URL}).`;
      setMapState('error');
      setErrorMessage(msg);
      onStyleError(msg);
    });

    mapRef.current = map;

    return () => {
      cancelled = true;
      for (const marker of markersRef.current.values()) {
        marker.remove();
      }
      markersRef.current.clear();
      for (const marker of candidateMarkersRef.current) {
        marker.remove();
      }
      candidateMarkersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
  }, [onStyleError]);

  const applyViewMode = (enable3D: boolean, targetPitch?: number) => {
    const map = mapRef.current;
    const nextPitch = enable3D ? (targetPitch ?? 55) : 0;
    setIs3D(enable3D);
    setPitch(nextPitch);
    if (!map) return;

    const minZoom = extrusionLayer?.minzoom ?? 14;
    const duration = prefersReducedMotion() ? 0 : 300;
    const currentZoom = typeof map.getZoom === 'function' ? map.getZoom() : 10.5;
    const nextZoom = enable3D && currentZoom < minZoom ? minZoom + 0.5 : currentZoom;

    if (typeof map.easeTo === 'function') {
      map.easeTo({ pitch: nextPitch, zoom: nextZoom, duration });
    }
    if (extrusionLayer && typeof map.setPaintProperty === 'function') {
      try {
        map.setPaintProperty(extrusionLayer.id, 'fill-extrusion-color', enable3D ? '#527898' : '#d1d5db');
        map.setPaintProperty(extrusionLayer.id, 'fill-extrusion-opacity', enable3D ? 0.85 : 0.6);
      } catch {
        // Ignore paint property errors on incompatible styles
      }
    }
  };

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    for (const marker of candidateMarkersRef.current) {
      marker.remove();
    }
    candidateMarkersRef.current = [];

    for (const cand of candidatePoints) {
      const el = document.createElement('div');
      el.className = 'map-pin map-pin--candidate';
      el.title = `Candidate: ${cand.label}`;
      el.setAttribute('aria-label', `Candidate ${cand.label}`);
      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([cand.lon, cand.lat])
        .addTo(map);
      candidateMarkersRef.current.push(marker);
    }
  }, [candidatePoints]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !city?.bbox_wgs84 || city.bbox_wgs84.length !== 4) return;
    const [minLon, minLat, maxLon, maxLat] = city.bbox_wgs84;
    if ([minLon, minLat, maxLon, maxLat].every(Number.isFinite)) {
      map.fitBounds(
        [
          [minLon, minLat],
          [maxLon, maxLat],
        ],
        { padding: 48, duration: 300, maxZoom: 12.5 },
      );
    }
  }, [city?.city_id, city?.bbox_wgs84]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    for (const marker of markersRef.current.values()) {
      marker.remove();
    }
    markersRef.current.clear();

    for (const station of stations) {
      const latest = latestByStation.get(station.station_id);
      const val = latest?.observation?.value;
      const isValidVal = latest?.status === 'valid' && typeof val === 'number' && Number.isFinite(val);
      const el = document.createElement('button');
      el.type = 'button';
      el.className = 'map-pin' + (station.station_id === selectedStationId ? ' map-pin--selected' : '');
      el.style.backgroundColor = isValidVal && valueScale
        ? relativeConcentrationColor(val, valueScale.min, valueScale.max)
        : statusNeutralColor(latest?.status);
      const valueText = isValidVal
        ? `${val.toFixed(1)} ${latest?.observation?.unit ?? ''}`.trim()
        : 'no valid value';
      const timeText = latest?.observation?.observed_at_utc
        ? formatUtc(latest.observation.observed_at_utc)
        : 'no timestamp';
      el.title = `${station.name} · ${valueText} · ${timeText} · status: ${latest?.status ?? 'no_sample'}`;
      el.setAttribute('aria-label', `Select station ${station.name}`);
      el.addEventListener('click', () => onSelectStation(station.station_id));

      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([station.longitude, station.latitude])
        .addTo(map);
      markersRef.current.set(station.station_id, marker);
    }
  }, [stations, latestByStation, selectedStationId, onSelectStation, valueScale]);

  const focusedStation = stations.find(s => s.station_id === selectedStationId);
  const focusedLat = focusedStation?.latitude;
  const focusedLon = focusedStation?.longitude;
  useEffect(() => {
    const map = mapRef.current;
    if (!map || mapState !== 'ready' || focusedLat == null || focusedLon == null || typeof map.easeTo !== 'function') return;
    const currentZoom = typeof map.getZoom === 'function' ? map.getZoom() : 10.5;
    const targetZoom = Math.max(currentZoom, is3D ? (extrusionLayer?.minzoom ?? 14) + 0.5 : 12.5);
    map.easeTo({
      center: [focusedLon, focusedLat],
      zoom: targetZoom,
      duration: prefersReducedMotion() ? 0 : 250,
    });
  }, [selectedStationId, focusedLat, focusedLon, is3D, extrusionLayer, mapState]);

  return (
    <div className="map-wrapper" data-testid="map-panel">
      <div ref={containerRef} className="map-canvas" />
      <div className="map-3d-controls" role="region" aria-label="Map 3D controls">
        <div className="view-toggle" role="group" aria-label="2D or 3D view">
          <button
            type="button"
            className={!is3D ? 'active' : ''}
            aria-pressed={!is3D}
            onClick={() => applyViewMode(false)}
          >
            2D
          </button>
          <button
            type="button"
            className={is3D ? 'active' : ''}
            aria-pressed={is3D}
            disabled={mapState !== 'ready' || !extrusionLayer}
            title={
              extrusionLayer
                ? `Enable 3D using style layer ${extrusionLayer.id} (minzoom ${extrusionLayer.minzoom ?? 'default'})`
                : '3D building layer unavailable in current style'
            }
            onClick={() => applyViewMode(true, 55)}
          >
            3D
          </button>
        </div>
        {extrusionLayer ? (
          <>
            <label className="map-pitch-control">
              <span>Pitch {pitch}°</span>
              <input
                type="range"
                aria-label="Map pitch"
                min={0}
                max={60}
                step={5}
                value={pitch}
                onChange={(e) => {
                  const next = Number(e.target.value);
                  applyViewMode(next > 0, next);
                }}
              />
            </label>
            <span className="map-3d-note">
              Layer: {extrusionLayer.id} · provider heights (not certified surveyed); building tint is visual only
            </span>
          </>
        ) : (
          <span className="map-3d-note" role="status">
            {mapState === 'ready'
              ? '3D unavailable: no fill-extrusion layer in active style. Use 2D List fallback.'
              : 'Detecting 3D layer…'}
          </span>
        )}
      </div>
      {mapState === 'loading' && (
        <div className="map-overlay" role="status">
          Loading map style…
        </div>
      )}
      {mapState === 'error' && (
        <div className="map-overlay map-overlay--error" role="alert">
          <strong>Map style unavailable</strong>
          <p>{errorMessage}</p>
          <p>Switch to the 2D List fallback to browse and select stations.</p>
        </div>
      )}
      <div className="map-legend" aria-label="Marker concentration and status legend">
        {valueScale ? (
          <span>
            <strong>Relative concentration (displayed stations)</strong>{' '}
            <i
              style={{
                background: 'linear-gradient(90deg, rgb(15,118,110), rgb(217,119,6), rgb(126,34,206))',
                width: '38px',
              }}
            />{' '}
            {valueScale.min === valueScale.max
              ? `${valueScale.min.toFixed(1)} ${valueScale.unit} (all equal)`
              : `${valueScale.min.toFixed(1)}–${valueScale.max.toFixed(1)} ${valueScale.unit}`}
          </span>
        ) : (
          <span>No valid values</span>
        )}
        <span><i style={{ background: '#94a3b8' }} /> stale</span>
        <span><i style={{ background: '#9ca3af' }} /> flagged</span>
        <span><i style={{ background: '#cbd5e1' }} /> no sample</span>
        <span className="muted">Point-only · no interpolation · no health categories</span>
      </div>
    </div>
  );
}
