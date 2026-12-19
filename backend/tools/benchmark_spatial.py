"""Same-hour leave-one-station-out spatial benchmark; never produces public grid estimates."""
from __future__ import annotations
import argparse, json, math, sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.benchmark_forecast import ROOT, load_archive

EARTH_RADIUS_KM=6371.0088

def distance_km(a,b):
    lat1,lat2=math.radians(a.latitude),math.radians(b.latitude)
    dlat=lat2-lat1
    dlon=math.radians(b.longitude-a.longitude)
    x=math.sin(dlat/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    return 2*EARTH_RADIUS_KM*math.asin(math.sqrt(min(1,max(0,x))))

def score(rows):
    if not rows:
        return {"samples":0,"mae":None,"rmse":None,"bias":None}
    errors=[prediction-actual for prediction,actual in rows]
    return {"samples":len(rows),"mae":mean(abs(x) for x in errors),
            "rmse":math.sqrt(mean(x*x for x in errors)),"bias":mean(errors)}

def estimate(neighbors,power):
    # Each entry is (distance, value); colocated sensors are withheld rather than treated as independent.
    if not neighbors:
        return None
    weights=[1/d**power for d,v in neighbors]
    return sum(w*v for w,(d,v) in zip(weights,neighbors))/sum(weights)

def validate(data, min_neighbors=2, power=2):
    catalog={s.station_id:s for s in data.stations}
    slices=defaultdict(dict)
    for item in data.observations:
        if (item.station_id in catalog and item.value is not None and math.isfinite(item.value)
            and not item.quality_flags and item.observed_at_utc<=item.period_end_utc):
            slices[(item.parameter_id,item.period_end_utc)][item.station_id]=item.value
    distances={(a,b):distance_km(catalog[a],catalog[b]) for a in catalog for b in catalog if a!=b}
    records=defaultdict(list)
    counts=defaultdict(int)
    per_station=defaultdict(list)
    station_counts=defaultdict(int)
    for (parameter,time),observations in sorted(slices.items()):
        for held_out,actual in observations.items():
            counts[parameter]+=1
            station_counts[(parameter,held_out)]+=1
            neighbors=sorted((distances[(held_out,s)],v) for s,v in observations.items()
                             if s!=held_out and distances[(held_out,s)]>0)
            if len(neighbors)<min_neighbors:
                continue
            nearest=neighbors[0][1]
            idw=estimate(neighbors,power)
            item=(actual,nearest,idw,mean(v for _,v in neighbors),neighbors[0][0],len(neighbors))
            records[parameter].append(item)
            per_station[(parameter,held_out)].append(item)
    def summary(rows,count):
        n=len(rows)
        nearest=score([(r[1],r[0]) for r in rows])
        idw=score([(r[2],r[0]) for r in rows])
        average=score([(r[3],r[0]) for r in rows])
        return {"eligible":n,"total_targets":count,"abstention_rate":1-n/count if count else None,
                "nearest_station":nearest,"idw":idw,"network_mean":average,
                "idw_beats_nearest":bool(n and idw["mae"]<nearest["mae"]),
                "median_nearest_km":median(r[4] for r in rows) if n else None,
                "mean_contributors":mean(r[5] for r in rows) if rows else None}
    return [{"parameter_id":p,**summary(records[p],counts[p]),
             "stations":[{"station_id":s,"station_name":catalog[s].name,**summary(per_station[(p,s)],count)}
                         for (param,s),count in sorted(station_counts.items()) if param==p]}
            for p in sorted(counts)]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--min-neighbors",type=int,default=2)
    parser.add_argument("--power",type=float,default=2)
    parser.add_argument("--output",type=Path,default=ROOT/"backend"/"data"/"spatial_report.json")
    args=parser.parse_args()
    if args.min_neighbors<2 or not math.isfinite(args.power) or args.power<=0:
        parser.error("Need at least two distinct non-colocated stations and positive IDW exponent")
    manifest,data,digest=load_archive(args.archive.resolve())
    report={"kind":"retrospective_station_holdout","city_id":data.stations[0].city_id,
            "city":manifest["city"],"archive_source":manifest["source"],"archive_sha256":digest,
            "start_utc":data.window_start_utc.isoformat(),"end_utc":data.window_end_utc.isoformat(),
            "generated_at_utc":datetime.now(timezone.utc).isoformat(),"method":"fixed IDW vs nearest station and network mean on identical same-hour holdouts",
            "min_neighbors":args.min_neighbors,"idw_power":args.power,
            "scope":"Retrospective station holdouts only; no calibrated distance radius, uncertainty interval, grid or ground-level estimate. Publication delay unknown.",
            "parameters":validate(data,args.min_neighbors,args.power)}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    temp=args.output.with_suffix(".tmp")
    temp.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    temp.replace(args.output)
    for result in report["parameters"]:
        print(json.dumps({k:v for k,v in result.items() if k!="stations"}),flush=True)

if __name__=="__main__":
    main()
