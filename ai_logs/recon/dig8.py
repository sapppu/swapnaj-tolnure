import csv, os, statistics as s, math
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])
data={sid:load(sid) for sid in st}
print("---- daily rain totals (mm) ----")
R={sid:{} for sid in st}
for sid in st:
    for x in data[sid]:
        d=x["timestamp_utc"][:10]
        R[sid][d]=R[sid].get(d,0)+f(x,"rain_mm")
days=sorted(set().union(*[set(R[sid]) for sid in st]))
print("day        "+" ".join("%5s"%s for s in sorted(st)))
for d in days:
    vals=[R[sid].get(d,float('nan')) for sid in sorted(st)]
    if max([v for v in vals if v==v]+[0])>0.5:
        print(d+" "+" ".join("%5.1f"%(v if v==v else -1) for v in vals))

print("\n---- S07 wind_dir before/after ----")
r=data["S07"]
for lo,hi,lbl in [("2025-03-01","2025-03-25","pre"),("2025-03-27","2025-04-11","post")]:
    v=[f(x,"wind_dir_deg") for x in r if lo<=x["timestamp_utc"][:10]<=hi]
    hist=[0]*12
    for a in v: hist[int(a//30)%12]+=1
    print(lbl,hist)
