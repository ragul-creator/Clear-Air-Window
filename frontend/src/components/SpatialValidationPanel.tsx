import { useEffect, useState } from 'react';
import { getSpatialValidation } from '../api/client';
import { formatUtc } from '../utils/time';

type Scores = {samples:number; mae:number|null; rmse:number|null; bias:number|null};
type Result = {eligible:number; total_targets:number; abstention_rate:number|null;
  nearest_station:Scores; idw:Scores; network_mean:Scores; idw_beats_nearest:boolean;
  median_nearest_km:number|null; mean_contributors:number|null};
export type SpatialValidation = {status:string; message?:string;
  report?:{archive_source:string; start_utc:string; end_utc:string; method:string; scope:string; min_neighbors:number};
  result?: (Result & {stations:(Result&{station_id:string; station_name:string})[]})|null};
const num=(n:number|null|undefined)=>n==null?'—':n.toFixed(2);

export function SpatialValidationPanel({cityId,parameterId}:{cityId?:string;parameterId:string}) {
  const [data,setData]=useState<SpatialValidation|null>(null);
  const [opened,setOpened]=useState(false);
  useEffect(()=>{
    let active=true; setData(null);
    if(!cityId||!parameterId) return;
    getSpatialValidation(cityId,parameterId).then(r=>{if(active)setData(r);})
      .catch(()=>{if(active)setData({status:'unavailable',message:'Spatial validation evidence unavailable.'});});
    return()=>{active=false;};
  },[cityId,parameterId]);
  const result=data?.result, report=data?.report;
  return <div className="detail-card" aria-label="Spatial interpolation validation">
    <h3>Spatial interpolation · station holdout</h3>
    <p className="muted">Predict each observed station from other stations in the same hour. Compare distance-weighted interpolation to two simpler baselines.</p>
    {!data && <p>Loading spatial validation…</p>}
    {data && !result && <p>{data.message??'Insufficient validation data.'}</p>}
    {report && result && <>
      <p className="muted">{report.archive_source} · {formatUtc(report.start_utc)} – {formatUtc(report.end_utc)} · At least {report.min_neighbors} distinct neighbors.</p>
      <div className="evidence-table"><table className="data-table"><thead><tr><th>Estimator</th><th>MAE</th><th>RMSE</th><th>Bias</th><th>Held-out samples</th></tr></thead>
      <tbody>{([['Nearest station',result.nearest_station],['Inverse-distance weighting',result.idw],['Network mean',result.network_mean]] as [string,Scores][]).map(([label,s])=><tr key={label}><td>{label}</td><td>{num(s.mae)}</td><td>{num(s.rmse)}</td><td>{num(s.bias)}</td><td>{s.samples}</td></tr>)}</tbody></table></div>
      <p>Evaluated {result.eligible} of {result.total_targets} observed targets. Median nearest station distance: {num(result.median_nearest_km)} km.</p>
      {result.idw.mae!=null&&result.network_mean.mae!=null&&result.idw.mae>result.network_mean.mae&&<p className="alert alert--warn">The simple network mean outperforms IDW on these holdouts. No spatial interpolation release is justified.</p>}
      <button className="btn" type="button" onClick={()=>setOpened(!opened)} aria-expanded={opened}>{opened?'Hide':'Show'} station-level errors</button>
      {opened&&<div className="evidence-table"><table className="data-table"><thead><tr><th>Held-out station</th><th>Count</th><th>Nearest MAE</th><th>IDW MAE</th><th>Mean MAE</th></tr></thead><tbody>{result.stations.map(s=><tr key={s.station_id}><td>{s.station_name}</td><td>{s.eligible}</td><td>{num(s.nearest_station.mae)}</td><td>{num(s.idw.mae)}</td><td>{num(s.network_mean.mae)}</td></tr>)}</tbody></table></div>}
      <p className="muted">{report.scope} Values are pollutant concentrations in the station parameter's recorded unit; no AQI or street-level predictions.</p>
    </>}
  </div>;
}
