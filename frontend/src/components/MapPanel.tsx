import { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import type { CityRecord, LatestObservationItem, QualityStatus, StationRecord } from '../types/api';

interface MapPanelProps {
  city: CityRecord | null;
  stations: StationRecord[];
  latestByStation: Map<string, LatestObservationItem>;
  selectedStationId: string | null;
  onSelectStation: (stationId: string) => void;
  onStyleError: (message: string) => void;
}

const DEFAULT_STYLE_URL = import.meta.env.VITE_MAP_STYLE_URL || 'https://tiles.openfreemap.org/styles/liberty';

function statusColor(status?: QualityStatus): string {
  switch (status) {
    case 'valid':
      return '#0f766e';
    case 'stale':
      return '#b45309';
    case 'flagged':
      return '#b91c1c';
    default:
      return '#64748b';
  }
}

export function MapPanel({
  city,
  stations,
  latestByStation,
  selectedStationId,
  onSelectStation,
  onStyleError,
}: MapPanelProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<Map<string, maplibregl.Marker>>(new Map());
  const [mapState, setMapState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;
    let cancelled = false;

    const initialCenter: [number, number] =
      city?.bbox_wgs84 && city.bbox_wgs84.length === 4
        ? [(city.bbox_wgs84[0] + city.bbox_wgs84[2]) / 2, (city.bbox_wgs84[1] + city.bbox_wgs84[3]) / 2]
        : [78.9629, 20.5937];

    setMapState('loading');
    setErrorMessage(null);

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

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: false }), 'top-right');

    map.on('load', () => {
      if (cancelled) return;
      setMapState('ready');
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
      map.remove();
      mapRef.current = null;
    };
  }, [onStyleError]);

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
      const el = document.createElement('button');
      el.type = 'button';
      el.className = 'map-pin' + (station.station_id === selectedStationId ? ' map-pin--selected' : '');
      el.style.backgroundColor = statusColor(latest?.status);
      el.title = `${station.name} (${latest?.status ?? 'no_sample'})`;
      el.setAttribute('aria-label', `Select station ${station.name}`);
      el.addEventListener('click', () => onSelectStation(station.station_id));

      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([station.longitude, station.latitude])
        .addTo(map);
      markersRef.current.set(station.station_id, marker);
    }
  }, [stations, latestByStation, selectedStationId, onSelectStation]);

  return (
    <div className="map-wrapper" data-testid="map-panel">
      <div ref={containerRef} className="map-canvas" />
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
      <div className="map-legend" aria-label="Marker status legend">
        <span><i style={{ background: '#0f766e' }} /> valid</span>
        <span><i style={{ background: '#b45309' }} /> stale</span>
        <span><i style={{ background: '#b91c1c' }} /> flagged</span>
        <span><i style={{ background: '#64748b' }} /> no sample</span>
      </div>
    </div>
  );
}
