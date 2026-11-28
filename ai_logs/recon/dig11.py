import csv, os, statistics as s
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])
data={sid:load(sid) for sid in st}
def slp(p,h): return p*(1-2.25577e-5*h)**-5.25588
S={sid:{x["timestamp_utc"]:slp(f(x,"pressure_hpa"),float(st[sid]["elevation_m"])) for x in data[sid]} for sid in st}
for ts in sorted(S["S02"]):
    if "2025-03-21 14:00"<=ts<="2025-03-22 02:00":
        o=[S[sid][ts] for sid in st if sid!="S02" and ts in S[sid]]
        print(ts,"S02 %.1f net %.1f diff %+.1f"%(S["S02"][ts], s.mean(o), S["S02"][ts]-s.mean(o)))
print()
print("---- flatlines ----")
for sid in sorted(st):
    out=[]
    for col in ["temp_c","rh_pct","pressure_hpa","wind_kmh","ghi_wm2"]:
        v=[f(x,col) for x in data[sid]]
        best=1; run=1; end=0
        for i in range(1,len(v)):
            run = run+1 if v[i]==v[i-1] else 1
            if run>best: best=run; end=i
        if best>=12: out.append("%s run %d end %s"%(col,best,data[sid][end]["timestamp_utc"]))
    print(sid,out)
