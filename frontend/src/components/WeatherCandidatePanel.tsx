import { useEffect, useState } from 'react';
import { getWeatherValidation } from '../api/client';
type Horizon = {horizon_hours:number; matched_samples:number; excluded_samples:number; primary_mae:number|null; weather_mae:number|null;
  persistence_mae:number|null; primary_coverage:number|null; weather_coverage:number|null};
export type WeatherValidation = {status:string; message?:string; report?:{scope:string; as_of_utc:string}; result?:{horizons:Horizon[]}|null};
const num=(value:number|null|undefined)=>value==null?'—':value.toFixed(2);
export function WeatherCandidatePanel({cityId,parameterId}:{cityId?:string;parameterId:string}) {
  const [data,setData]=useState<WeatherValidation|null>(null);
  const [horizon,setHorizon]=useState(6);
  useEffect(()=>{
    let active=true;setData(null);
    if(!cityId||!parameterId)return;
    getWeatherValidation(cityId,parameterId).then(r=>{if(active)setData(r);}).catch(()=>{if(active)setData({status:'unavailable',message:'Weather candidate evidence unavailable.'});});
    return()=>{active=false;};
  },[cityId,parameterId]);
  const horizons=data?.result?.horizons??[];
  const selected=horizons.find(h=>h.horizon_hours===horizon)??horizons[0];
  return <div className="detail-card" aria-label="Weather model comparison">
    <h3>Does weather improve the forecast?</h3>
    <p className="muted">Compare Chronos with historical regional weather to the pollutant-only model and persistence, on the same held-out cases.</p>
    {!data&&<p>Loading weather evaluation…</p>}
    {data&&!selected&&<p>{data.message??'No matched evaluation cases.'}</p>}
    {selected&&<>
      <label className="control">Forecast horizon<select aria-label="Weather benchmark horizon" value={selected.horizon_hours} onChange={e=>setHorizon(Number(e.target.value))}>{horizons.map(h=><option key={h.horizon_hours} value={h.horizon_hours}>+{h.horizon_hours}h</option>)}</select></label>
      <div className="evidence-table"><table className="data-table"><thead><tr><th>Pollutant-only MAE</th><th>Past-weather MAE</th><th>Persistence MAE</th><th>Matched / excluded</th></tr></thead><tbody><tr><td>{num(selected.primary_mae)}</td><td>{num(selected.weather_mae)}</td><td>{num(selected.persistence_mae)}</td><td>{selected.matched_samples} / {selected.excluded_samples}</td></tr></tbody></table></div>
      <p className="muted">{data?.report?.scope}</p>
    </>}
  </div>;
}
