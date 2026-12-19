"""Compare Chronos variants only where every expected retrospective case was scored."""
import argparse, json, math, sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.benchmark_forecast import ROOT,HORIZONS,build_jobs,load_archive

def compare(base,weather,data,digest):
    for key in ("model","city_id","archive_sha256","as_of_utc","context_hours","minimum_points","stride_hours","validation_days"):
        if base[key]!=weather[key]:
            raise ValueError("Incompatible model evidence: "+key)
    if base["archive_sha256"]!=digest:
        raise ValueError("Report archive digest mismatch")
    expected=defaultdict(int)
    for key,issue,history,actuals,final in build_jobs(data,base["context_hours"],base["minimum_points"],base["stride_hours"],base["validation_days"]):
        if not final:
            for h,a in zip(HORIZONS,actuals):
                if a is not None: expected[(key[0],key[1],h)]+=1
    def indexed(report):
        return {(s["station_id"],s["parameter_id"],m["horizon_hours"]):m for s in report["series"] for m in s["metrics"]}
    a,b=indexed(base),indexed(weather)
    groups=defaultdict(list)
    exclusions=defaultdict(int)
    for key,n in expected.items():
        bucket=(key[1],key[2])
        x,y=a.get(key),b.get(key)
        if not x or not y or x["samples"]!=n or y["samples"]!=n or not math.isclose(x["persistence_mae"],y["persistence_mae"],rel_tol=1e-9,abs_tol=1e-9):
            exclusions[bucket]+=n
            continue
        groups[bucket].append((n,x["mae"],y["mae"],x["persistence_mae"],x["interval_coverage"],y["interval_coverage"]))
    parameters=[]
    for param in sorted({p for p,h in groups}|{p for p,h in exclusions}):
        horizons=[]
        for h in HORIZONS:
            rows=groups[(param,h)]
            n=sum(r[0] for r in rows)
            vals=[sum(r[0]*r[i] for r in rows)/n if n else None for i in range(1,6)]
            horizons.append(dict(zip(("horizon_hours","matched_samples","excluded_samples","primary_mae","weather_mae","persistence_mae","primary_coverage","weather_coverage"),(h,n,exclusions[(param,h)],*vals))))
        parameters.append({"parameter_id":param,"horizons":horizons})
    return {"kind":"retrospective_weather_candidate_comparison","city_id":base["city_id"],"archive_sha256":digest,
            "as_of_utc":base["as_of_utc"],"generated_at_utc":datetime.now(timezone.utc).isoformat(),
            "scope":"Identical expected cases scored by both model variants, without future weather. Retrospective modeled weather availability at issue time is unverified; no model promotion.",
            "parameters":parameters}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--primary",type=Path,default=ROOT/"backend"/"data"/"chronos_report.json")
    p.add_argument("--weather",type=Path,default=ROOT/"backend"/"data"/"chronos_weather_report.json")
    p.add_argument("--output",type=Path,default=ROOT/"backend"/"data"/"chronos_weather_comparison.json")
    args=p.parse_args()
    _,data,digest=load_archive(args.archive.resolve())
    report=compare(json.loads(args.primary.read_text(encoding="utf-8")),json.loads(args.weather.read_text(encoding="utf-8")),data,digest)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    temp=args.output.with_suffix(".tmp");temp.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8");temp.replace(args.output)
    for p in report["parameters"]:
        print(p["parameter_id"],flush=True)
        for h in p["horizons"]:
            if h["horizon_hours"] in (1,3,6,12,24):
                print(json.dumps(h),flush=True)

if __name__=="__main__":
    main()
