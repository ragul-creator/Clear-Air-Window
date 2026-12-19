"""Offline, zero-shot rolling-origin Chronos-2 validation against persistence."""
from __future__ import annotations
import argparse, hashlib, json, math, os, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.adapters.xkdr import XkdrArchiveAdapter

HOUR = timedelta(hours=1)
HORIZONS = tuple(range(1, 25))
QUANTILES = (0.1, 0.5, 0.9)
MODEL = "amazon/chronos-2"

def load_archive(directory):
    raw = (directory / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    files = []
    for entry in manifest["files"]:
        path = directory / entry["file"]
        if path.parent != directory or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError("Archive integrity check failed: " + str(path))
        if entry["query"].get("agg") == "raw":
            files.append(path)
    adapter = XkdrArchiveAdapter(city=manifest["city"], start_ist=manifest["start_ist"],
                                 end_ist=manifest["end_exclusive_ist"])
    data = adapter.load_from_files(directory / "stations.json", files)
    return manifest, data, hashlib.sha256(raw).hexdigest()

def build_jobs(data, context_hours, minimum_points, stride, validation_days):
    series = defaultdict(dict)
    for obs in data.observations:
        if obs.value is not None and not obs.quality_flags and obs.observed_at_utc <= obs.period_end_utc:
            series[(obs.station_id, obs.parameter_id)][obs.period_end_utc] = obs.value
    end = data.window_end_utc
    start = max(data.window_start_utc + HOUR * context_hours, end - timedelta(days=validation_days))
    for key, values in sorted(series.items()):
        issue = start
        while issue <= end:
            final = issue == end
            if not final and issue + HOUR * max(HORIZONS) > end:
                issue = end
                continue
            history = [values.get(issue - HOUR * i, float("nan")) for i in range(context_hours-1,-1,-1)]
            if math.isfinite(history[-1]) and sum(math.isfinite(v) for v in history) >= minimum_points:
                actuals = [values.get(issue + HOUR*h) for h in HORIZONS]
                if final or any(v is not None for v in actuals):
                    yield key, issue, history, actuals, final
            if final:
                break
            issue = min(end, issue + HOUR*stride)

def metrics(rows):
    if not rows:
        return {"samples":0,"mae":None,"rmse":None,"persistence_mae":None,"interval_coverage":None,
                "beats_persistence":False}
    errors = [p-a for a,l,p,u,b in rows]
    mae = mean(abs(e) for e in errors)
    base = mean(abs(b-a) for a,l,p,u,b in rows)
    return {"samples":len(rows),"mae":mae,"rmse":math.sqrt(mean(e*e for e in errors)),
            "persistence_mae":base,"interval_coverage":mean(l<=a<=u for a,l,p,u,b in rows),
            "beats_persistence":len(rows)>=5 and mae<base}


def load_weather(directory):
    """Use verified retrospective regional weather; no operational as-of claim."""
    weather=json.loads((directory/"weather.json").read_bytes())
    zone=ZoneInfo(weather["timezone"])
    hourly=weather["hourly"]
    timestamps=[datetime.fromisoformat(t).replace(tzinfo=zone).astimezone(timezone.utc) for t in hourly["time"]]
    keys=("temperature_2m","relative_humidity_2m","precipitation","surface_pressure","wind_speed_10m")
    fields=keys+("wind_direction_sin","wind_direction_cos")
    rows={}
    for i,t in enumerate(timestamps):
        row={k:float(hourly[k][i]) if hourly[k][i] is not None else float("nan") for k in keys}
        angle=hourly["wind_direction_10m"][i]
        rad=math.radians(angle) if angle is not None else float("nan")
        row["wind_direction_sin"]=math.sin(rad)
        row["wind_direction_cos"]=math.cos(rad)
        rows[t]=row
    return fields,rows

def weather_context(fields, rows, issue, context_hours):
    # Each pollution observation covers the preceding hour; weather samples are aligned
    # to its start. Only weather timestamps strictly before the issue are used.
    return {k:[rows.get(issue-HOUR*i,{}).get(k,float("nan")) for i in range(context_hours,0,-1)] for k in fields}



def run(args):
    manifest, data, digest = load_archive(args.archive.resolve())
    jobs = list(build_jobs(data,args.context_hours,args.minimum_points,args.stride,args.validation_days))
    print(f"Canonical observations: {len(data.observations)}; inference jobs: {len(jobs)}",flush=True)
    if not jobs:
        raise RuntimeError("No eligible histories")
    weather=load_weather(args.archive.resolve()) if args.past_weather else None
    if args.inspect:
        if weather: print(f'Past-weather archive: {len(weather[1])} hours',flush=True)
        return
    os.environ.setdefault("HF_HOME",str(ROOT/"backend"/".model-cache"))
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY","1")
    import torch
    from chronos import Chronos2Pipeline
    torch.set_num_threads(args.threads)
    pipeline = Chronos2Pipeline.from_pretrained(MODEL,device_map="cpu")
    grouped = defaultdict(list)
    final_rows = {}
    for start in range(0,len(jobs),args.batch_size):
        batch = jobs[start:start+args.batch_size]
        inputs=[]
        for job in batch:
            item={'target':torch.tensor(job[2],dtype=torch.float32)}
            if weather:
                item['past_covariates']={k:torch.tensor(v,dtype=torch.float32) for k,v in weather_context(*weather,job[1],len(job[2])).items()}
            inputs.append(item)
        qs,_ = pipeline.predict_quantiles(
            inputs,
            prediction_length=max(HORIZONS),quantile_levels=list(QUANTILES),
            batch_size=args.batch_size,cross_learning=False)
        for (key,issue,history,actuals,final),q in zip(batch,qs,strict=True):
            result=[]
            for h,actual in zip(HORIZONS,actuals):
                vals=q[0,h-1,:].tolist()
                if len(vals)!=3 or not all(math.isfinite(v) for v in vals):
                    continue
                low,med,high=sorted(max(0.0,v) for v in vals)
                if final:
                    result.append({"horizon_hours":h,"target_time_utc":(issue+HOUR*h).isoformat(),
                                  "q10":low,"q50":med,"q90":high,"persistence":history[-1]})
                elif actual is not None:
                    grouped[(key,h)].append((actual,low,med,high,history[-1]))
            if final: final_rows[key]=result
        print(f"Inference {min(start+args.batch_size,len(jobs))}/{len(jobs)}",flush=True)
    names={s.station_id:s.name for s in data.stations}
    units={p.parameter_id:p.canonical_unit for p in data.parameters}
    keys=sorted({j[0] for j in jobs})
    results=[]
    for key in keys:
        scores=[{"horizon_hours":h,**metrics(grouped[(key,h)])} for h in HORIZONS]
        results.append({"station_id":key[0],"station_name":names[key[0]],"parameter_id":key[1],
                        "unit":units[key[1]],"metrics":scores,"forecast":final_rows.get(key,[])})
    aggregate=[{"horizon_hours":h,**metrics([r for key in keys for r in grouped[(key,h)]])} for h in HORIZONS]
    report={"model":MODEL,"kind":"retrospective_zero_shot","city_id":data.stations[0].city_id,
            "city":manifest["city"],"as_of_utc":data.window_end_utc.isoformat(),
            "archive_start_utc":data.window_start_utc.isoformat(),
            "archive_sha256":digest,"archive_source":manifest["source"],"model_inputs":("Past particulate and regional retrospective modeled weather; no future weather supplied. Retrospective weather availability at issue time unverified." if weather else "Historical particulate observations only; weather archive not used."),
            "generated_at_utc":datetime.now(timezone.utc).isoformat(),"context_hours":args.context_hours,
            "minimum_points":args.minimum_points,"validation_days":args.validation_days,
            "stride_hours":args.stride,"interval":"Uncalibrated model q10-q90; empirical coverage reported separately.",
            "limitations":"Retrospective experiment; publication latency and training-set overlap unknown. No live forecasts or health recommendations.",
            "aggregate_metrics":aggregate,"series":results}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    temp=args.output.with_suffix(".tmp")
    temp.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    temp.replace(args.output)
    print(json.dumps(aggregate,indent=2),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--output",type=Path)
    p.add_argument("--past-weather",action="store_true",help="Separate retrospective past-weather candidate; not an operational forecast")
    p.add_argument("--context-hours",type=int,default=168)
    p.add_argument("--minimum-points",type=int,default=126)
    p.add_argument("--stride",type=int,default=12)
    p.add_argument("--validation-days",type=int,default=7)
    p.add_argument("--batch-size",type=int,default=16)
    p.add_argument("--threads",type=int,default=4)
    p.add_argument("--inspect",action="store_true")
    args=p.parse_args()
    if args.output is None:
        args.output=ROOT/'backend'/'data'/('chronos_weather_report.json' if args.past_weather else 'chronos_report.json')
    if not 1<=args.minimum_points<=args.context_hours or min(args.stride,args.validation_days,args.batch_size,args.threads)<1:
        p.error("Invalid benchmark settings")
    run(args)
