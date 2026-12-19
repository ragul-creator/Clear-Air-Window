import { lazy, Suspense, useEffect, useState } from 'react';
import { getPretrainedForecast } from '../api/client';
import { formatUtc } from '../utils/time';

const EvidenceChart = lazy(() => import('./EvidenceChart'));

type Metric = {horizon_hours: number; samples: number; mae: number|null; rmse: number|null;
  persistence_mae: number|null; interval_coverage: number|null; beats_persistence: boolean};
type Point = {horizon_hours: number; target_time_utc: string; q10: number; q50: number; q90: number; persistence: number};
export type PretrainedResponse = {
  status: 'available'|'unavailable'|'insufficient_data'; message?: string;
  report?: { model: string; as_of_utc: string; archive_start_utc: string; archive_source: string;
    model_inputs: string; context_hours: number; validation_days: number; stride_hours: number;
    interval: string; limitations: string; aggregate_metrics: Metric[]};
  series?: { station_name: string; unit: string; metrics: Metric[]; forecast: Point[] } | null;
};
const number = (n: number|null|undefined) => n == null ? '—' : n.toFixed(2);
export function PretrainedPanel({cityId, stationId, parameterId}: {cityId?: string; stationId: string|null; parameterId: string}) {
  const [result,setResult] = useState<PretrainedResponse|null>(null);
  const [error,setError] = useState('');
  useEffect(() => {
    let active=true;
    setResult(null); setError('');
    if (!cityId || !stationId || !parameterId) return;
    getPretrainedForecast(cityId,stationId,parameterId).then(data => {
      if(active) setResult(data);
    }).catch(() => {if(active) setError('Pretrained forecast evidence unavailable.');});
    return () => {active=false;};
  },[cityId,stationId,parameterId]);
  const report=result?.report, series=result?.series;
  return <div className="detail-card" aria-label="Pretrained model evidence">
    <h3>Amazon Chronos-2 · AI forecast validation</h3>
    <p className="muted">Independent historical evaluation at a fixed archive cutoff; changing replay time does not change this report.</p>
    {error && <p role="status">{error}</p>}
    {!error && !result && <p>Loading model evidence…</p>}
    {result?.status==='unavailable' && <p>{result.message}</p>}
    {result?.status==='insufficient_data' && <p>No eligible evaluation history for this station and pollutant.</p>}
    {report && <p className="muted">Source: {report.archive_source} · Cutoff: {formatUtc(report.as_of_utc)} · Context: {report.context_hours}h · Validation: {report.validation_days} days, rolling every {report.stride_hours}h. {report.model_inputs}</p>}
    {series && <>
      <p><strong>{series.station_name}</strong> · {series.unit}</p>
      {series.forecast.length>0 ? <Suspense fallback={<p>Loading forecast chart…</p>}>
        <EvidenceChart label="Historical Chronos forecast and persistence baseline" unit={series.unit}
          hours={series.forecast.map(p=>'+'+p.horizon_hours+'h')}
          series={[
            {name:'Chronos median',values:series.forecast.map(p=>p.q50),color:'#127a85'},
            {name:'Persistence',values:series.forecast.map(p=>p.persistence),color:'#718096'},
            {name:'Model q10',values:series.forecast.map(p=>p.q10),color:'#9bb8c7'},
            {name:'Model q90',values:series.forecast.map(p=>p.q90),color:'#b58a55'},
          ]} />
      </Suspense> : <p className="alert alert--warn">No eligible history at the final archive cutoff. Only historical validation metrics are available.</p>}
      <div className="evidence-table"><table className="data-table"><thead><tr>
        <th>Horizon</th><th>Median forecast</th><th>Model q10–q90</th><th>MAE</th><th>Persistence MAE</th><th>Samples / coverage</th><th>Benchmark</th>
      </tr></thead><tbody>{series.metrics.map(m=>{
        const p=series.forecast.find(x=>x.horizon_hours===m.horizon_hours);
        return <tr key={m.horizon_hours}><td>+{m.horizon_hours}h {p && <div className="muted">{formatUtc(p.target_time_utc)}</div>}</td>
          <td>{number(p?.q50)}</td><td>{number(p?.q10)} – {number(p?.q90)}</td><td>{number(m.mae)}</td><td>{number(m.persistence_mae)}</td>
          <td>{m.samples} / {m.interval_coverage==null?'—':(m.interval_coverage*100).toFixed(0)+'%'}</td>
          <td><span className={'badge badge--'+(m.beats_persistence?'valid':'stale')}>{m.samples<5?'Limited evidence':m.beats_persistence?'Better than persistence':'Not better than persistence'}</span></td>
        </tr>;
      })}</tbody></table></div>
    </>}
    {report && <p className="muted">{report.interval} {report.limitations}</p>}
  </div>;
}
