import type { LatestObservationItem, StationRecord } from '../types/api';
import { formatAge } from '../utils/time';

interface StationListProps {
  stations: StationRecord[];
  latestByStation: Map<string, LatestObservationItem>;
  selectedStationId: string | null;
  onSelectStation: (stationId: string) => void;
}

export function StationList({
  stations,
  latestByStation,
  selectedStationId,
  onSelectStation,
}: StationListProps) {
  if (stations.length === 0) {
    return (
      <div className="empty-state" data-testid="station-list-empty">
        No stations returned by the API for this selection.
      </div>
    );
  }

  return (
    <div className="station-list" role="list" data-testid="station-list">
      {stations.map((station) => {
        const latest = latestByStation.get(station.station_id);
        const obs = latest?.observation;
        const isSelected = station.station_id === selectedStationId;
        const status = latest?.status ?? 'no_sample';
        return (
          <button
            key={station.station_id}
            type="button"
            role="listitem"
            className={`station-card${isSelected ? ' station-card--selected' : ''}`}
            onClick={() => onSelectStation(station.station_id)}
            aria-pressed={isSelected}
          >
            <div className="station-card__top">
              <span className="station-card__name">{station.name}</span>
              <span className={`badge badge--${status}`}>{status}</span>
            </div>
            <div className="station-card__reading">
              {obs && obs.value !== null ? (
                <strong>
                  {obs.value.toFixed(1)} {obs.unit}
                </strong>
              ) : (
                <span className="muted">No reading as of cutoff</span>
              )}
              <span className={`badge badge--gap-${station.gap_state}`}>
                gap: {station.gap_state}
              </span>
            </div>
            <div className="station-card__meta">
              <span>{station.station_id}</span>
              <span>age: {formatAge(latest?.age_seconds)}</span>
            </div>
          </button>
        );
      })}
    </div>
  );
}
