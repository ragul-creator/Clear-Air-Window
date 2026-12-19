import { useEffect, useState } from 'react';
import { getForecastWindows } from '../api/client';
import type { StationRecord } from '../types/api';
import { formatLocalDateTime, formatUtc } from '../utils/time';

export type ForecastWindowResponse = {status:string; message?:string; station_name?:string; unit?:string; issued_at_utc?:string; model?:string;
  windows:{start_utc:string; end_utc:string; duration_hours:number; status:string; mean_hourly_medians:number|null; persistence_mean:number|null; reasons:string[];calibrated_interval?:{lower:number;upper:number;nominal_coverage:number;calibration_samples:number;test_samples:number;test_coverage:number}}[]};
export function ClearAirWindowsPanel({cityId,parameterId,stations,maxDurationMinutes,timeZone}:{cityId?:string;parameterId:string;stations:StationRecord[];maxDurationMinutes:number;timeZone?:string}) {
  const [station,setStation]=useState('');
  const [duration,setDuration]=useState(2);
  const [data,setData]=useState<ForecastWindowResponse|null>(null);
  const [loading,setLoading]=useState(false);
  const eligible=stations.filter(s=>s.parameters.includes(parameterId));
  const chosen=eligible.some(s=>s.station_id===station)?station:'';
  const format=(iso:string)=>timeZone?formatLocalDateTime(iso,timeZone):formatUtc(iso);
  const maxDuration=Math.min(24,Math.floor(maxDurationMinutes/60));
  const hours=Math.max(1,Math.min(duration,maxDuration));
  useEffect(()=>{
    let active=true;
    setData(null);setLoading(false);
    if(!chosen||!cityId||!parameterId||maxDuration<1)return;
    setLoading(true);
    getForecastWindows(cityId,chosen,parameterId,hours).then(r=>{if(active)setData(r);})
      .catch(()=>{if(active)setData({status:'unavailable',message:'Forecast window service unavailable.',windows:[]});})
      .finally(()=>{if(active)setLoading(false);});
    return()=>{active=false;};
  },[chosen,cityId,parameterId,hours,maxDuration]);
  return <div className="detail-card" aria-label="Archived forecast time-window comparison">
    <h3>Forecast time windows · experimental</h3>
    <p className="muted">Compare archived model outputs at a monitored station. These targets are historical and are independent of the replay slider.</p>
    <div className="toolbar">
      <label className="control">Monitoring station<select aria-label="Time window station" value={chosen} onChange={e=>setStation(e.target.value)}><option value="">Choose a station</option>{eligible.map(s=><option key={s.station_id} value={s.station_id}>{s.name}</option>)}</select></label>
      <label className="control">Window length<select aria-label="Forecast window duration" value={hours} onChange={e=>setDuration(Number(e.target.value))} disabled={maxDuration<1}>{Array.from({length:Math.max(1,maxDuration)},(_,i)=><option key={i+1} value={i+1}>{i+1}h</option>)}</select></label>
    </div>
    {loading&&<p>Checking forecast evidence…</p>}
    {data&&<>
      {data.issued_at_utc&&<p className="muted">Archive issue: {format(data.issued_at_utc)} · {data.model} · {data.station_name}</p>}
      <p className="muted">{data.message}</p>
      {data.windows.length>0&&<div className="evidence-table"><table className="data-table"><thead><tr><th>Window (local time)</th><th>Mean hourly medians ({data.unit})</th><th>Persistence mean</th><th>Experimental interval / test coverage</th><th>Evidence</th></tr></thead><tbody>{data.windows.map(w=><tr key={w.start_utc}><td>{format(w.start_utc)} – {format(w.end_utc)}</td><td>{w.mean_hourly_medians==null?'—':w.mean_hourly_medians.toFixed(2)}</td><td>{w.persistence_mean==null?'—':w.persistence_mean.toFixed(2)}</td><td>{w.calibrated_interval? w.calibrated_interval.lower.toFixed(2)+' – '+w.calibrated_interval.upper.toFixed(2)+' / '+(w.calibrated_interval.test_coverage*100).toFixed(0)+'% ('+w.calibrated_interval.test_samples+' tests)':'Unavailable'}</td><td>{w.status==='experimental_comparison_only'?'Historical comparison only':w.reasons.join(', ').replaceAll('_',' ').toLowerCase()}</td></tr>)}</tbody></table></div>}
    </>}
  </div>;
}
