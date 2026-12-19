"""Chronological split-conformal retrospective validation, never a live release gate."""
from __future__ import annotations
import argparse, hashlib, json, math, os, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.benchmark_forecast import ROOT, HOUR, HORIZONS, MODEL, QUANTILES, build_jobs, load_archive

def radius(scores, coverage):
    clean=sorted(s for s in scores if math.isfinite(s) and s>=0)
    rank=math.ceil((len(clean)+1)*coverage)
    return clean[rank-1] if 1<=rank<=len(clean) else None

def score_interval(actual,low,high):
    return max(0.0,low-actual,actual-high)

def calibrated_stats(cal_rows,test_rows,final,coverage):
    # Calibrated score is a nonnegative expansion of the original bounds
    # (for a window mean, original bounds equal its predicted mean).
    expansion=radius([score_interval(a,l,u) for a,l,p,u,b in cal_rows],coverage)
    result={"calibration_samples":len(cal_rows),"test_samples":len(test_rows),"expansion":expansion,
            "test_coverage_raw":mean(l<=a<=u for a,l,p,u,b in test_rows) if test_rows else None,
            "test_coverage_expanded":None,"test_mae":None,"persistence_mae":None,
            "test_mean_interval_width":None,"lower":None,"upper":None,"median":None,
            "status":"insufficient_calibration" if expansion is None else "retrospective_experiment_only"}
    if test_rows:
        result["test_mae"]=mean(abs(p-a) for a,l,p,u,b in test_rows)
        result["persistence_mae"]=mean(abs(b-a) for a,l,p,u,b in test_rows)
        if expansion is not None:
            result["test_coverage_expanded"]=mean(max(0,l-expansion)<=a<=u+expansion for a,l,p,u,b in test_rows)
            result["test_mean_interval_width"]=mean(u+expansion-max(0,l-expansion) for a,l,p,u,b in test_rows)
    if final is not None and expansion is not None:
        l,p,u=final
        result.update(lower=max(0,l-expansion),median=p,upper=u+expansion)
    return result

def mean_window(points,actuals,first,duration,last_value):
    hs=range(first,first+duration)
    if any(h not in points for h in hs): return None
    med=mean(points[h][1] for h in hs)
    if actuals is None: return med,med,med
    if any(actuals.get(h) is None for h in hs): return None
    return mean(actuals[h] for h in hs),med,med,med,last_value

def run(args):
    manifest,data,digest=load_archive(args.archive.resolve())
    boundary=data.window_end_utc-timedelta(days=args.test_days)
    jobs=list(build_jobs(data,args.context_hours,args.minimum_points,24,args.calibration_days+args.test_days))
    print("Calibration boundary",boundary.isoformat(),"jobs",len(jobs),flush=True)
    if args.inspect:return
    os.environ.setdefault("HF_HOME",str(ROOT/"backend"/".model-cache"))
    os.environ.setdefault("HF_HUB_OFFLINE","1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY","1")
    import torch
    from chronos import Chronos2Pipeline
    torch.set_num_threads(args.threads)
    pipeline=Chronos2Pipeline.from_pretrained(MODEL,device_map="cpu")
    cal=defaultdict(list);test=defaultdict(list);final_points={}
    cal_window=defaultdict(list);test_window=defaultdict(list);final_windows={}
    counts=defaultdict(int)
    for pos in range(0,len(jobs),args.batch_size):
        batch=jobs[pos:pos+args.batch_size]
        q,_=pipeline.predict_quantiles([{"target":torch.tensor(j[2],dtype=torch.float32)} for j in batch],
                         prediction_length=max(HORIZONS),quantile_levels=list(QUANTILES),
                         batch_size=args.batch_size,cross_learning=False)
        for (key,issue,history,actual,final),pred in zip(batch,q,strict=True):
            if final: split="final"
            elif issue+HOUR*max(HORIZONS)<=boundary: split="calibration"
            elif issue>=boundary and issue+HOUR*max(HORIZONS)<=data.window_end_utc: split="test"
            else: continue
            counts[split]+=1
            points={}
            actuals=dict(zip(HORIZONS,actual))
            for h in HORIZONS:
                vals=pred[0,h-1,:].tolist()
                if len(vals)!=3 or not all(math.isfinite(v) for v in vals):continue
                points[h]=tuple(sorted(max(0.0,v) for v in vals))
                l,p,u=points[h]
                if final:final_points[(key,h)]=(l,p,u)
                elif actuals[h] is not None:
                    (cal if split=="calibration" else test)[(key,h)].append((actuals[h],l,p,u,history[-1]))
            for duration in range(1,min(args.max_window,max(HORIZONS))+1):
                for first in range(1,max(HORIZONS)-duration+2):
                    row=mean_window(points,None if final else actuals,first,duration,history[-1])
                    if row is None: continue
                    wk=(key,first,duration)
                    if final:final_windows[wk]=row
                    else:(cal_window if split=="calibration" else test_window)[wk].append(row)
        print(f"Calibration inference {min(pos+args.batch_size,len(jobs))}/{len(jobs)}",flush=True)
    station_names={s.station_id:s.name for s in data.stations}
    units={p.parameter_id:p.canonical_unit for p in data.parameters}
    series=[]
    for key in sorted({j[0] for j in jobs}):
        hourly=[{"horizon_hours":h,**calibrated_stats(cal[(key,h)],test[(key,h)],final_points.get((key,h)),args.coverage)} for h in HORIZONS]
        windows=[{"first_horizon":first,"duration_hours":duration,
                  **calibrated_stats(cal_window[(key,first,duration)],test_window[(key,first,duration)],final_windows.get((key,first,duration)),args.coverage)}
                 for duration in range(1,min(args.max_window,max(HORIZONS))+1)
                 for first in range(1,max(HORIZONS)-duration+2)]
        series.append({"station_id":key[0],"station_name":station_names[key[0]],"parameter_id":key[1],"unit":units[key[1]],"hourly":hourly,"windows":windows})
    report={"kind":"retrospective_split_conformal","model":MODEL,"city_id":data.stations[0].city_id,
            "archive_sha256":digest,"archive_source":manifest["source"],"as_of_utc":data.window_end_utc.isoformat(),
            "calibration_start_utc":max(data.window_start_utc+HOUR*args.context_hours,data.window_end_utc-timedelta(days=args.calibration_days+args.test_days)).isoformat(),
            "test_start_utc":boundary.isoformat(),"test_end_utc":data.window_end_utc.isoformat(),
            "generated_at_utc":datetime.now(timezone.utc).isoformat(),"nominal_coverage":args.coverage,
            "issue_stride_hours":24,"context_hours":args.context_hours,"minimum_points":args.minimum_points,
            "split_counts":dict(counts),"max_window_hours":args.max_window,
            "scope":"Chronological calibration and independent later test at non-overlapping daily forecast origins; temporal dependence and short holdout limit coverage claims. Hourly bounds use quantile expansion; window means use absolute residual expansion. No health, safety, or live ranking.",
            "series":series}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    temp=args.output.with_suffix(".tmp")
    temp.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8");temp.replace(args.output)
    print("Split counts",dict(counts),flush=True)
    for p in sorted({s["parameter_id"] for s in series}):
        rows=[m for s in series if s["parameter_id"]==p for m in s["hourly"] if m["test_coverage_expanded"] is not None]
        n=sum(m["test_samples"] for m in rows)
        print(p,"matched hourly test targets",n,"expanded coverage",sum(m["test_samples"]*m["test_coverage_expanded"] for m in rows)/n if n else None,flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--output",type=Path,default=ROOT/"backend"/"data"/"calibration_report.json")
    p.add_argument("--calibration-days",type=int,default=21)
    p.add_argument("--test-days",type=int,default=7)
    p.add_argument("--context-hours",type=int,default=168)
    p.add_argument("--minimum-points",type=int,default=126)
    p.add_argument("--coverage",type=float,default=.9)
    p.add_argument("--max-window",type=int,default=6)
    p.add_argument("--threads",type=int,default=4)
    p.add_argument("--batch-size",type=int,default=16)
    p.add_argument("--inspect",action="store_true")
    args=p.parse_args()
    if not 0<args.coverage<1 or not 1<=args.minimum_points<=args.context_hours or not 1<=args.max_window<=max(HORIZONS) or min(args.calibration_days,args.test_days,args.threads,args.batch_size)<1:
        p.error("Invalid calibration settings")
    run(args)
