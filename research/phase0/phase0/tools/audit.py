"""Audit already downloaded XKDR CPCB samples. No external dependencies."""
import argparse, csv, hashlib, json, math
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

def write_csv(path, records, fields):
    with path.open('w', encoding='utf-8', newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(records)

def parse_time(value, zone):
    t=datetime.fromisoformat(value)
    if t.tzinfo is not None: raise ValueError("Expected documented naive CPCB timestamp")
    return t.replace(tzinfo=zone)

def run(evidence, output, start, end, data_files, station_file, city):
    output.mkdir(parents=True, exist_ok=True)
    zone=ZoneInfo('Asia/Kolkata') # CPCB source contract, not observation data
    start_dt=parse_time(start,zone);end_dt=parse_time(end,zone)
    period=timedelta(hours=1) # XKDR hourly archive contract
    if end_dt<=start_dt or (end_dt-start_dt)%period: raise ValueError('Window must contain whole hours')
    expected=int((end_dt-start_dt)/period)
    inventory=json.loads(station_file.read_text())['data']
    stations={s['station_id']:s for s in inventory if s['source']=='cpcb_caaqm' and s['city_name']==city}
    in_window=defaultdict(set);counts=Counter();rejects=Counter();output_rows=[];seen=set();duplicates=0
    parameters=set()
    for file in data_files:
        payload=json.loads(file.read_text());meta=payload['meta']
        if meta.get('truncated') or meta.get('agg')!='raw' or meta['filters'].get('source')!='cpcb_caaqm':
            raise ValueError('Expected complete CPCB raw data')
        parameters.update(meta['filters']['parameter'])
        for r in payload['data']:
            try:
                s=stations[r['station_id']]; param=r['parameter_name'];v=r['value']
                if param not in s['parameters'] or r['unit']!='µg/m³': raise ValueError('unit_or_parameter')
                if not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) or v<0: raise ValueError('invalid_value')
                dt=parse_time(r['collected_at'],zone)
                if dt.minute or dt.second or dt.microsecond: raise ValueError('unaligned_timestamp')
                if not start_dt<=dt<end_dt: continue
                lat,lon=s['latitude'],s['longitude']
                if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in (lat,lon)) or not -90<=lat<=90 or not -180<=lon<=180: raise ValueError('invalid_coordinates')
                logical=(r['station_id'],param,dt.isoformat(),r['unit'])
                if logical in seen:
                    duplicates+=1; continue
                seen.add(logical);in_window[(r['station_id'],param)].add(dt);counts[param]+=1
                output_rows.append({'observation_id':hashlib.sha256('|'.join(logical).encode()).hexdigest(),'station_id':s['station_id'],'city':city,'parameter':param,'unit':r['unit'],'value':v,'period_start_utc':dt.astimezone(timezone.utc).isoformat(),'period_end_utc':(dt+period).astimezone(timezone.utc).isoformat(),'source':'XKDR / CPCB CAAQM','kind':'historical_observation','native_timestamp':r['collected_at'],'raw_file':file.name})
            except KeyError: rejects['missing_or_unknown_field']+=1
            except (ValueError,TypeError) as exc: rejects[str(exc)]+=1
    per_station=[]
    for sid,s in sorted(stations.items()):
        for param in sorted(parameters):
            if param not in s['parameters']: continue
            bins=in_window[(sid,param)];n=len(bins)
            per_station.append({'station_id':sid,'station_name':s['station_name'],'latitude':s['latitude'],'longitude':s['longitude'],'parameter':param,'eligible_hours':n,'expected_hours':expected,'missing_hours':expected-n,'completeness_pct':round(100*n/expected,2),'first_in_sample':min(bins).isoformat() if bins else '', 'last_in_sample':max(bins).isoformat() if bins else '', 'catalog_last_seen':s['last_seen']})
    observed_stations={r['station_id'] for r in output_rows}
    total_expected=sum(r['expected_hours'] for r in per_station)
    sampled_expected=sum(r['expected_hours'] for r in per_station if r['station_id'] in observed_stations)
    summary={'city':city,'window_start_ist':start_dt.isoformat(),'window_end_exclusive_ist':end_dt.isoformat(),'expected_hours_per_station_parameter':expected,'catalog_cpcb_stations':len(stations),'stations_with_sample_observations':len(observed_stations),'records_by_parameter':dict(counts),'valid_unique_records':len(output_rows),'duplicates':duplicates,'rejected':dict(rejects),'completeness_all_catalog_pct':round(100*len(output_rows)/total_expected,2),'completeness_sampled_stations_pct':round(100*len(output_rows)/sampled_expected,2) if sampled_expected else None,'mode':'historical_replay_only','live_mode_enabled':False,'spatial_estimates_enabled':False,'forecast_enabled':False}
    write_csv(output/'station_quality.csv',per_station,list(per_station[0]))
    write_csv(output/'observations.csv',output_rows,list(output_rows[0]))
    (output/'sample_summary.json').write_text(json.dumps(summary,indent=2))
    return summary

def city_catalog(evidence,output):
    records=[]
    for f in sorted(evidence.glob('stations_*.json')):
        payload=json.loads(f.read_text());data=payload['data'];c=[x for x in data if x['source']=='cpcb_caaqm']
        both=[x for x in c if {'PM2.5','PM10'}<=set(x['parameters'])]
        coords=[x for x in c if isinstance(x.get('latitude'),(int,float)) and isinstance(x.get('longitude'),(int,float)) and -90<=x['latitude']<=90 and -180<=x['longitude']<=180]
        records.append({'city':payload['meta']['filters']['city'],'catalog_stations_all_sources':len(data),'catalog_cpcb_stations':len(c),'cpcb_catalog_with_both_pm':len(both),'cpcb_with_valid_coordinate_range':len(coords),'latest_catalog_timestamp_any_pollutant_ist':max((x['last_seen'] for x in c if x.get('last_seen')),default=''),'live_verified':False})
    write_csv(output/'city_inventory.csv',records,list(records[0]))
    return records

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--city',required=True);p.add_argument('--start',required=True);p.add_argument('--end',required=True);p.add_argument('--stations',type=Path,required=True);p.add_argument('--measurements',type=Path,nargs='+',required=True)
    a=p.parse_args();print(json.dumps(run(a.evidence,a.output,a.start,a.end,a.measurements,a.stations,a.city),indent=2));city_catalog(a.evidence,a.output)
