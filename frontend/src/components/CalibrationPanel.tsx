import { useEffect, useState } from 'react';
import { getForecastCalibration } from '../api/client';
import { formatUtc } from '../utils/time';

type Calibrated = {horizon_hours:number;calibration_samples:number;test_samples:number;lower:number|null;median:number|null;upper:number|null;
  test_coverage_raw:number|null;test_coverage_expanded:number|null;test_mean_interval_width:number|null;status:string};
export type CalibrationResponse={status:string;message?:string;report?:{nominal_coverage:number;calibration_start_utc:string;test_start_utc:string;test_end_utc:string;scope:string};
  series?:{hourly:Calibrated[];unit:string}|null};
const num=(v:number|null|undefined)=>v==null?'—':v.toFixed(2);
const pct=(v:number|null|undefined)=>v==null?'—':(v*100).toFixed(0)+'%';
export function CalibrationPanel({cityId,stationId,parameterId}:{cityId?:string;stationId:string|null;parameterId:string}) {
  const [data,setData]=useState<CalibrationResponse|null>(null);
  const [horizon,setHorizon]=useState(6);
  useEffect(()=>{
    let active=true;setData(null);
    if(!cityId||!stationId||!parameterId)return;
    getForecastCalibration(cityId,stationId,parameterId).then(r=>{if(active)setData(r);}).catch(()=>{if(active)setData({status:'unavailable',message:'Calibration evidence unavailable.'});});
    return()=>{active=false;};
  },[cityId,stationId,parameterId]);
  const report=data?.report, rows=data?.series?.hourly??[];
  const selected=rows.find(r=>r.horizon_hours===horizon)??rows[0];
  return <div className="detail-card" aria-label="Forecast uncertainty calibration">
    <h3>Uncertainty calibration · independent later test</h3>
    <p className="muted">Older errors expand the model's uncertainty; later observations test how frequently the expanded interval contains actual concentrations.</p>
    {!data&&<p>Loading calibration evidence…</p>}
    {data&&!selected&&<p>{data.message??'No calibration evidence for the selected station.'}</p>}
    {report&&selected&&<>
      <p className="muted">Calibration starts {formatUtc(report.calibration_start_utc)} · Later test: {formatUtc(report.test_start_utc)} – {formatUtc(report.test_end_utc)}.</p>
      <label className="control">Horizon<select aria-label="Calibration horizon" value={selected.horizon_hours} onChange={e=>setHorizon(Number(e.target.value))}>{rows.map(r=><option value={r.horizon_hours} key={r.horizon_hours}>+{r.horizon_hours}h</option>)}</select></label>
      <div className="evidence-table"><table className="data-table"><thead><tr><th>Target coverage</th><th>Raw model coverage</th><th>Expanded coverage</th><th>Calibration / test samples</th><th>Expanded concentration range</th><th>Mean test width</th></tr></thead>
      <tbody><tr><td>{pct(report.nominal_coverage)}</td><td>{pct(selected.test_coverage_raw)}</td><td>{pct(selected.test_coverage_expanded)}</td><td>{selected.calibration_samples} / {selected.test_samples}</td><td>{num(selected.lower)} – {num(selected.upper)} {data?.series?.unit}</td><td>{num(selected.test_mean_interval_width)}</td></tr></tbody></table></div>
      {selected.status==='insufficient_calibration'&&<p className="alert alert--warn">Too few calibration samples to estimate this interval.</p>}
      <p className="muted">{report.scope}</p>
    </>}
  </div>;
}
