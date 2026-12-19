import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';

// DOM tests verify data and interaction; actual canvas rendering is covered by browser smoke tests.
vi.mock('echarts/core', () => ({ use: vi.fn(), init: vi.fn(() => ({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() })) }));

vi.mock('echarts/charts', () => ({ LineChart: {} }));
vi.mock('echarts/components', () => ({ GridComponent: {}, TooltipComponent: {}, LegendComponent: {}, DataZoomComponent: {}, AriaComponent: {} }));
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }));

let triggerMapError: ((event: { error?: { message?: string } }) => void) | null = null;

vi.mock('maplibre-gl', () => {
  class MockMap {
    on(event: string, cb: (e: { error?: { message?: string } }) => void) {
      if (event === 'error') triggerMapError = cb;
      if (event === 'load') setTimeout(() => cb({}), 0);
    }
    getStyle() {
      return { layers: [] };
    }
    getZoom() {
      return 10.5;
    }
    easeTo() {}
    addControl() {}
    fitBounds() {}
    remove() {}
  }
  class MockMarker {
    setLngLat() {
      return this;
    }
    addTo() {
      return this;
    }
    remove() {}
  }
  class MockNavigationControl {}
  return {
    default: {
      Map: MockMap,
      Marker: MockMarker,
      NavigationControl: MockNavigationControl,
    },
    Map: MockMap,
    Marker: MockMarker,
    NavigationControl: MockNavigationControl,
  };
});

const baseEnvelope = {
  generated_at_utc: '2026-12-19T06:00:00Z',
  as_of_utc: '2024-12-01T02:00:00Z',
  snapshot_id: 'snap-test-1',
  mode: 'historical_replay_only',
  schema_version: '1.0.0',
  provenance: 'Test Archive Attribution',
};

function mockFetch(urlStr: string) {
  const url = new URL(urlStr, 'http://localhost');
  if (url.pathname === '/api/v1/cities') {
    return Promise.resolve({
      ok: true,
      json: async () => ({
        ...baseEnvelope,
        items: [
          {
            city_id: 'city-a',
            display_name: 'City Alpha',
            country: 'IN',
            bbox_wgs84: [80.1, 12.9, 80.3, 13.2],
            timezone: 'Asia/Kolkata',
            enabled: true,
            capabilities: { historical_replay: true, live_mode: false },
            data_audit_version: 'phase0',
            window_start_utc: '2024-12-01T00:00:00Z',
            window_end_utc: '2024-12-01T02:00:00Z',
            window_start_ist: '2024-12-01 05:30 IST',
            window_end_exclusive_ist: '2024-12-01 08:30 IST',
            station_count: 2,
            stations_with_samples: 1,
            analytics_limits: { max_stations: 10, max_hours: 720 },
            comparison_limits: { min_candidates: 2, max_candidates: 5, max_duration_minutes: 1440 },
          },
        ],
        total: 1,
      }),
    });
  }
  if (url.pathname === '/api/v1/sources') {
    return Promise.resolve({
      ...baseEnvelope,
      ok: true,
      json: async () => ({
        ...baseEnvelope,
        items: [
          {
            source_id: 'src-1',
            display_name: 'XKDR Archive',
            docs_url: 'https://example.org',
            license_id: 'CC-BY-4.0',
            attribution: 'Test Archive Attribution',
            allowed_operations: ['read'],
            adapter_version: '1.0',
            enabled: true,
            last_health: 'archived_offline',
          },
        ],
      }),
    });
  }
  if (url.pathname === '/api/v1/parameters') {
    return Promise.resolve({
      ok: true,
      json: async () => ({
        ...baseEnvelope,
        items: [
          { parameter_id: 'pm25', name: 'PM2.5', canonical_unit: 'ug/m3', averaging_interval_seconds: 3600, display_precision: 1, aqi_standard_support: false },
          { parameter_id: 'pm10', name: 'PM10', canonical_unit: 'ug/m3', averaging_interval_seconds: 3600, display_precision: 1, aqi_standard_support: false },
        ],
        total: 2,
      }),
    });
  }
  if (url.pathname === '/api/v1/stations') {
    return Promise.resolve({
      ok: true,
      json: async () => ({
        ...baseEnvelope,
        items: [
          {
            station_id: 'st-1',
            city_id: 'city-a',
            provider: 'CPCB',
            name: 'Station One',
            latitude: 13.0,
            longitude: 80.2,
            station_type: 'regulatory_cpcb_caaqm',
            coordinate_quality: 'range_verified_only',
            parameters: ['pm25', 'pm10'],
            source_id: 'src-1',
            active: true,
            has_sample_data: true,
            sample_observation_count: 3,
            gap_state: 'complete',
          },
          {
            station_id: 'st-2',
            city_id: 'city-a',
            provider: 'CPCB',
            name: 'Station Two',
            latitude: 13.1,
            longitude: 80.25,
            station_type: 'regulatory_cpcb_caaqm',
            coordinate_quality: 'range_verified_only',
            parameters: ['pm25', 'pm10'],
            source_id: 'src-1',
            active: true,
            has_sample_data: false,
            sample_observation_count: 0,
            gap_state: 'no_sample',
          },
        ],
        total: 2,
        limit: 200,
        offset: 0,
        next_offset: null,
      }),
    });
  }
  if (url.pathname === '/api/v1/observations/latest') {
    const param = url.searchParams.get('parameter_id') || 'pm25';
    return Promise.resolve({
      ok: true,
      json: async () => ({
        ...baseEnvelope,
        city_id: 'city-a',
        parameter_id: param,
        items: [
          {
            station_id: 'st-1',
            station_name: 'Station One',
            parameter_id: param,
            status: 'valid',
            age_seconds: 600,
            observation: {
              observation_id: `obs-${param}`,
              source_id: 'src-1',
              sensor_id: 'sen-1',
              station_id: 'st-1',
              city_id: 'city-a',
              parameter_id: param,
              value: param === 'pm10' ? 88.4 : 42.5,
              unit: 'ug/m3',
              period_start_utc: '2024-12-01T01:00:00Z',
              period_end_utc: '2024-12-01T02:00:00Z',
              observed_at_utc: '2024-12-01T02:00:00Z',
              native_timestamp: '2024-12-01T07:30:00+05:30',
              native_timezone: 'Asia/Kolkata',
              native_unit: 'ug/m3',
              native_value: param === 'pm10' ? 88.4 : 42.5,
              quality_flags: [],
              source_ref: 'ref',
              attribution: 'Test Archive Attribution',
              revision: 1,
              kind: 'historical_observation',
              schema_version: '1.0.0',
            },
          },
          {
            station_id: 'st-2',
            station_name: 'Station Two',
            parameter_id: param,
            status: 'no_sample',
            age_seconds: null,
            observation: null,
            reason: 'No sample in archive',
          },
        ],
        total: 2,
      }),
    });
  }
  if (url.pathname === '/api/v1/observations/history') {
    const stationId = url.searchParams.get('station_id');
    return Promise.resolve({
      ok: true,
      json: async () => ({
        ...baseEnvelope,
        station_id: stationId,
        parameter_id: url.searchParams.get('parameter_id'),
        unit: 'ug/m3',
        from_utc: '2024-12-01T00:00:00Z',
        to_utc: '2024-12-01T02:00:00Z',
        expected_hours: 3,
        valid_count: stationId === 'st-1' ? 1 : 0,
        missing_hours: stationId === 'st-1' ? 2 : 3,
        gap_state: stationId === 'st-1' ? 'partial' : 'no_sample',
        items: [],
        total: stationId === 'st-1' ? 1 : 0,
        limit: 168,
        offset: 0,
        next_offset: null,
      }),
    });
  }
  if (url.pathname === '/api/v1/compare') {
    return Promise.resolve({
      ok: true,
      json: async () => ({
        ...baseEnvelope,
        status: 'observation_comparison_only',
        recommendation: null,
        model_version: null,
        policy_version: 'obs-only-unset-distance-policy-v1',
        algorithm_version: 'haversine-nearest-station-v1',
        distance_policy_km: null,
        city_id: 'city-a',
        parameter_id: 'pm25',
        activity: 'outdoor walk',
        window: {
          start: '2024-12-01T01:00:00Z',
          end: '2024-12-01T02:00:00Z',
          duration_minutes: 60,
        },
        candidates: [
          {
            id: 'c1',
            label: 'Station One',
            lat: 13.0,
            lon: 80.2,
            evidence_status: 'comparable_observation',
            nearest_station: {
              station_id: 'st-1',
              station_name: 'Station One',
              distance_km: 0,
              status: 'valid',
              value: 42.5,
              unit: 'ug/m3',
              period_start_utc: '2024-12-01T01:00:00Z',
              period_end_utc: '2024-12-01T02:00:00Z',
              age_seconds: 600,
              source_id: 'src-1',
              quality_flags: [],
              reasons: [],
            },
            excluded_reasons: [],
            ground_estimate: null,
          },
          {
            id: 'c2',
            label: 'Station Two',
            lat: 13.1,
            lon: 80.25,
            evidence_status: 'comparable_observation',
            nearest_station: {
              station_id: 'st-1',
              station_name: 'Station One',
              distance_km: 12.345,
              status: 'valid',
              value: 42.5,
              unit: 'ug/m3',
              period_start_utc: '2024-12-01T01:00:00Z',
              period_end_utc: '2024-12-01T02:00:00Z',
              age_seconds: 600,
              source_id: 'src-1',
              quality_flags: [],
              reasons: [],
            },
            excluded_reasons: ['st-2:NO_OBSERVATION_AS_OF'],
            ground_estimate: null,
          },
        ],
        reasons: ['UNSET_DISTANCE_POLICY', 'NO_GROUND_ESTIMATE_MODEL'],
        disclaimer: 'Observation-only historical comparison.',
      }),
    });
  }
  if (url.pathname === '/api/v1/analytics') {
    return Promise.resolve({
      ok: true,
      json: async () => ({
        ...baseEnvelope,
        city_id: 'city-a',
        city_timezone: 'Asia/Kolkata',
        parameter_id: url.searchParams.get('parameter_id') || 'pm25',
        unit: 'ug/m3',
        from_utc: '2024-12-01T00:00:00Z',
        to_utc: '2024-12-01T02:00:00Z',
        expected_hours: 2,
        max_stations: 10,
        max_hours: 720,
        station_ids: ['st-1'],
        stations: [
          {
            station_id: 'st-1',
            station_name: 'Station One',
            latitude: 13.0,
            longitude: 80.2,
            source_id: 'src-1',
            coord_source: 'cpcb',
            coordinate_quality: 'range_verified_only',
            parameter_id: 'pm25',
            unit: 'ug/m3',
            count: 1,
            flagged_count: 0,
            missing_count: 1,
            expected_hours: 2,
            completeness_denominator: 2,
            completeness_pct: 50,
            min_value: 42.5,
            max_value: 42.5,
            median_value: 42.5,
            latest_observed_at_utc: '2024-12-01T02:00:00Z',
            latest_status: 'valid',
            latest_age_seconds: 0,
            provenance: 'Test Archive Attribution',
            bins: [
              { period_start_utc: '2024-12-01T00:00:00Z', period_end_utc: '2024-12-01T01:00:00Z', value: null, status: 'missing', quality_flags: [] },
              { period_start_utc: '2024-12-01T01:00:00Z', period_end_utc: '2024-12-01T02:00:00Z', value: 42.5, status: 'available', quality_flags: [] },
            ],
            hour_of_day: [{ hour: 6, count: 1, mean: 42.5, median: 42.5, min: 42.5, max: 42.5 }],
          },
        ],
        unavailable_capabilities: {
          weather: 'No weather archive is integrated.',
          forecast: 'Forecasting is unavailable.',
        },
      }),
    });
  }
  if (url.pathname === '/api/v1/quality') {
    return Promise.resolve({
      ok: true,
      json: async () => ({
        ...baseEnvelope,
        city_id: 'city-a',
        city_timezone: 'Asia/Kolkata',
        parameter_id: url.searchParams.get('parameter_id') || 'pm25',
        unit: 'ug/m3',
        from_utc: '2024-12-01T00:00:00Z',
        to_utc: '2024-12-01T02:00:00Z',
        expected_hours: 2,
        freshness_tolerance_seconds: 7200,
        network: {
          catalog_station_count: 2,
          stations_reporting_parameter: 2,
          stations_with_samples_in_window: 1,
          valid_stations_as_of: 1,
          stale_stations_as_of: 0,
          flagged_stations_as_of: 0,
          no_sample_stations_as_of: 1,
          expected_bins_total: 4,
          valid_bins_total: 1,
          flagged_bins_total: 0,
          missing_bins_total: 3,
          completeness_denominator: 4,
          completeness_pct: 25,
          as_of_coverage_pct: 50,
        },
        stations: [
          {
            station_id: 'st-1',
            station_name: 'Station One',
            latitude: 13.0,
            longitude: 80.2,
            source_id: 'src-1',
            coordinate_quality: 'range_verified_only',
            parameter_id: 'pm25',
            unit: 'ug/m3',
            parameter_catalogued: true,
            status: 'valid',
            expected_hours: 2,
            valid_count: 1,
            flagged_count: 0,
            missing_count: 1,
            completeness_denominator: 2,
            completeness_pct: 50,
            latest_observed_at_utc: '2024-12-01T02:00:00Z',
            latest_age_seconds: 0,
            gap_state: 'partial',
            gaps: [{ start_utc: '2024-12-01T00:00:00Z', end_utc: '2024-12-01T01:00:00Z', hours: 1, status: 'missing' }],
            provenance: 'Test Archive Attribution',
          },
          {
            station_id: 'st-2',
            station_name: 'Station Two',
            latitude: 13.1,
            longitude: 80.25,
            source_id: 'src-1',
            coordinate_quality: 'range_verified_only',
            parameter_id: 'pm25',
            unit: 'ug/m3',
            parameter_catalogued: true,
            status: 'no_sample',
            expected_hours: 2,
            valid_count: 0,
            flagged_count: 0,
            missing_count: 2,
            completeness_denominator: 2,
            completeness_pct: 0,
            latest_observed_at_utc: null,
            latest_age_seconds: null,
            gap_state: 'no_sample',
            gaps: [{ start_utc: '2024-12-01T00:00:00Z', end_utc: '2024-12-01T02:00:00Z', hours: 2, status: 'missing' }],
            provenance: 'Test Archive Attribution',
            reason: 'NO_OBSERVATION_AS_OF',
          },
        ],
        unavailable_capabilities: {
          coverage_radius: 'Unvalidated station coverage radius is unavailable.',
          model_reliability: 'No model reliability metrics exist.',
        },
      }),
    });
  }
  if (url.pathname === '/api/v1/current/measured') {
    return Promise.resolve({ ok: true, json: async () => ({
      kind:'current_measured_observation', status:'key_missing', items:[], total:0, attribution:'OpenAQ v3',
      message:'API key is not configured', fetched_at_utc:baseEnvelope.generated_at_utc,
    })});
  }
  if (url.pathname === '/api/v1/current/model') {
    return Promise.resolve({ ok: true, json: async () => ({
      kind:'current_provider_model_cams', status:'ok', attribution:'Copernicus CAMS via Open-Meteo',
      fetched_at_utc:baseEnvelope.generated_at_utc, current_time_utc:baseEnvelope.generated_at_utc,
      unit:'ug/m3',current_value:31.2, grid_lat:13,grid_lon:80.2,requested_lat:13,requested_lon:80.2,
      resolution_note:'Regional model; NOT station data',hourly:[],
    })});
  }
  if (url.pathname === '/api/v1/forecast/experimental') {
    return Promise.resolve({ ok:true, json:async()=>({
      kind:'experimental_archive_forecast',status:'insufficient_data',experimental:true,model_version:'ar-ridge-direct-v1',
      as_of_utc:baseEnvelope.as_of_utc, available_hourly_points:2, provenance:baseEnvelope.provenance,
      disclaimer:'Experimental archive only, NOT a live forecast',
      horizons:[{horizon_hours:1,status:'insufficient_data',train_samples:0,holdout_samples:0,benchmark_label:'insufficient_data'}],
    })});
  }
  return Promise.reject(new Error(`Unexpected URL: ${urlStr}`));
}

describe('Clear Air Window M2 Explorer', () => {
  beforeEach(() => {
    triggerMapError = null;
    vi.stubGlobal('fetch', vi.fn(mockFetch));
  });

  it('loads city, parameter, replay banner, and attribution from API', async () => {
    render(<App />);
    expect(await screen.findByText('HISTORICAL REPLAY ONLY')).toBeInTheDocument();
    expect(await screen.findByText(/2024-12-01 05:30 IST/)).toBeInTheDocument();
    expect(screen.getByLabelText('City')).toHaveValue('city-a');
    await waitFor(() => {
      expect(screen.getByLabelText('Parameter')).toHaveValue('pm25');
    });
    expect(screen.getByText(/Test Archive Attribution/)).toBeInTheDocument();
    expect(await screen.findByText('42.50 ug/m3')).toBeInTheDocument();
  });

  it('switches to 2D list fallback on map style error and supports station selection', async () => {
    render(<App />);
    await screen.findByTestId('map-panel');

    await screen.findByText(/3D unavailable: no fill-extrusion layer/i);
    expect(triggerMapError).not.toBeNull();
    act(() => { triggerMapError?.({ error: { message: 'Style 404' } }); });
    expect(await screen.findByText(/Map style unavailable/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Open 2D List fallback' }));
    const list = await screen.findByTestId('station-list');
    expect(list).toBeInTheDocument();

    fireEvent.click(within(list).getByText('Station Two'));
    await waitFor(() => {
      expect(screen.getByTestId('station-detail')).toHaveTextContent('Station Two');
      expect(screen.getByTestId('station-detail')).toHaveTextContent('no_sample');
    });
  });

  it('updates readings when parameter selector changes', async () => {
    render(<App />);
    await screen.findByText('42.50 ug/m3');

    fireEvent.change(screen.getByLabelText('Parameter'), { target: { value: 'pm10' } });
    expect(await screen.findByText('88.40 ug/m3')).toBeInTheDocument();
  });

  it('disables 3D toggle with fallback message when no fill-extrusion layer exists', async () => {
    render(<App />);
    await screen.findByTestId('map-panel');
    await waitFor(() => {
      expect(screen.getByText(/3D unavailable: no fill-extrusion layer/i)).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: '3D' })).toBeDisabled();
  });

  it('navigates to Planner, validates candidates, and renders observation-only results', async () => {
    render(<App />);
    await screen.findByText('42.50 ug/m3');

    fireEvent.click(screen.getByRole('tab', { name: 'Planner' }));
    expect(await screen.findByTestId('planner-panel')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Compare observations' })).toBeDisabled();

    const pick = screen.getByLabelText('Select station to add as candidate');
    fireEvent.change(pick, { target: { value: 'st-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    fireEvent.change(pick, { target: { value: 'st-2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));

    const compareBtn = screen.getByRole('button', { name: 'Compare observations' });
    expect(compareBtn).not.toBeDisabled();
    fireEvent.click(compareBtn);

    const results = await screen.findByTestId('compare-results');
    expect(results).toHaveTextContent('observation_comparison_only');
    expect(results).toHaveTextContent('Recommendation: none');
    expect(results).toHaveTextContent('Ground estimate: none');
    expect(results).toHaveTextContent('12.345 km');
    expect(results).toHaveTextContent('st-2:NO_OBSERVATION_AS_OF');
    fireEvent.change(screen.getByLabelText('Duration minutes'), { target: { value: '30' } });
    expect(screen.queryByTestId('compare-results')).not.toBeInTheDocument();
  });

  it('renders Analytics tab with metrics, table toggle, and unavailable weather/forecast states', async () => {
    render(<App />);
    await screen.findByText('42.50 ug/m3');

    fireEvent.click(screen.getByRole('tab', { name: 'Analytics' }));
    expect(await screen.findByRole('heading', { name: 'Environmental Analytics' })).toBeInTheDocument();
    expect(await screen.findByText('50%')).toBeInTheDocument();
    expect(screen.getByText(/No weather archive is integrated/i)).toBeInTheDocument();
    expect(screen.getByText(/Forecasting is unavailable/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Show table' }));
    expect(await screen.findByRole('heading', { name: 'Hourly bins table' })).toBeInTheDocument();
    expect(screen.getByText('null')).toBeInTheDocument();
  });

  it('renders Reliability tab with network metrics, search/filter, and gap inspection', async () => {
    render(<App />);
    await screen.findByText('42.50 ug/m3');

    fireEvent.click(screen.getByRole('tab', { name: 'Reliability' }));
    expect(await screen.findByRole('heading', { name: 'Data Reliability' })).toBeInTheDocument();
    expect(await screen.findByText(/25% \(1\/4\)/)).toBeInTheDocument();
    expect(screen.getByText(/Unvalidated station coverage radius is unavailable/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Filter by status'), { target: { value: 'no_sample' } });
    expect(screen.queryByText('Station One')).not.toBeInTheDocument();
    expect(screen.getByText(/Station Two/)).toBeInTheDocument();
  });
  it('searches the registry and uses date/hour controls', async () => {
    render(<App />);
    await screen.findByText('42.50 ug/m3');
    fireEvent.change(screen.getByLabelText('Search stations'), {target:{value:'Station Two'}});
    await waitFor(()=>expect(screen.getByLabelText('Station',{exact:true})).toHaveValue('st-2'));
    expect(screen.getByTestId('station-detail')).toHaveTextContent('Station Two');
    fireEvent.click(screen.getByRole('button',{name:'Previous hour'}));
    expect(screen.getByLabelText('Replay hour')).toHaveValue('1');
    expect(screen.getByLabelText('Replay date')).toBeInTheDocument();
  });

  it('keeps current modeled concentrations separate from unavailable measurements', async () => {
    render(<App />);
    await screen.findByText('42.50 ug/m3');
    fireEvent.click(screen.getByRole('tab',{name:'Current'}));
    const panel = await screen.findByTestId('current-panel');
    expect(await within(panel).findByText('key_missing')).toBeInTheDocument();
    expect(await within(panel).findByText(/31.2 ug/)).toBeInTheDocument();
    expect(within(panel).getByText(/NOT station data/)).toBeInTheDocument();
    expect(screen.queryByLabelText('Replay date')).not.toBeInTheDocument();
  });

  it('reports insufficient experimental forecast data without invented predictions', async () => {
    render(<App />);
    await screen.findByText('42.50 ug/m3');
    fireEvent.click(screen.getByRole('tab',{name:'Forecast'}));
    const panel = await screen.findByTestId('forecast-panel');
    expect(await within(panel).findByText(/EXPERIMENTAL \(ar-ridge-direct-v1\)/)).toBeInTheDocument();
    expect(within(panel).getAllByText(/NOT a live forecast/).length).toBeGreaterThan(0);
    expect(within(panel).getAllByText('insufficient_data').length).toBeGreaterThan(0);
  });

});
