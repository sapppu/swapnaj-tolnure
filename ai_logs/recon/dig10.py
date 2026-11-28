import csv, os, statistics as s, math
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])
data={sid:load(sid) for sid in st}

print("---- S02 exact step vs network hourly slp ----")
def slp(p,h): return p*(1-2.25577e-5*h)**-5.25588
S={sid:{x["timestamp_utc"]:slp(f(x,"pressure_hpa"),float(st[sid]["elevation_m"])) for x in data[sid]} for sid in st}
prev=None
for ts in sorted(S["S02"]):
    if "2025-03-21 06:00"<=ts<="2025-03-21 16:00":
        o=[S[sid][ts] for sid in st if sid!="S02" and ts in S[sid]]
        print(ts,"S02 %.1f net %.1f diff %+.1f"%(S["S02"][ts], s.mean(o), S["S02"][ts]-s.mean(o)))

print("\n---- flatlines: longest run of identical value ----")
for sid in sorted(st):
    out=[]
    for col in ["temp_c","rh_pct","pressure_hpa","wind_kmh","ghi_wm2"]:
        v=[f(x,col) for x in data[sid]]
        best=1; run=1; end=0
        for i in range(1,len(v)):
            if v[i]==v[i-1]: run+=1
            else: run=1
            if run>best: best=run; end=i
        if best>=12: out.append("%s run %d ending %s"%(col,best,data[sid][end]["timestamp_utc"]))
    print(sid,out)

print("\n---- out-of-range / impossible ----")
for sid in sorted(st):
    d=data[sid]
    checks={
      "ghi>1200":sum(1 for x in d if f(x,"ghi_wm2")>1200),
      "ghi<0":sum(1 for x in d if f(x,"ghi_wm2")<0),
      "rh<0":sum(1 for x in d if f(x,"rh_pct")<0),
      "wind>120":sum(1 for x in d if f(x,"wind_kmh")>120),
      "dir>360":sum(1 for x in d if not 0<=f(x,"wind_dir_deg")<=360),
      "rain<0":sum(1 for x in d if f(x,"rain_mm")<0),
      "rain>5":sum(1 for x in d if f(x,"rain_mm")>5),
      "temp<-35":sum(1 for x in d if f(x,"temp_c")<-35),
      "temp>40":sum(1 for x in d if f(x,"temp_c")>40),
    }
    print(sid,{k:v for k,v in checks.items() if v})
