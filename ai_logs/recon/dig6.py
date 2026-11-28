import csv, os, statistics as s, math
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])
data={sid:load(sid) for sid in st}

print("---- S06 duplicate timestamps: same values? ----")
r=data["S06"]
from collections import defaultdict
g=defaultdict(list)
for x in r: g[x["timestamp_utc"]].append(x)
d=[k for k,v in g.items() if len(v)>1]
print("dup ts", len(d), d[:3], d[-1])
for k in d[:3]:
    print(k, [(y["temp_c"],y["ghi_wm2"]) for y in g[k]])

print("\n---- S08 dup day ----")
r=data["S08"]; g=defaultdict(list)
for x in r: g[x["timestamp_utc"]].append(x)
d=[k for k,v in g.items() if len(v)>1]
print("dup ts", len(d), d[:2], d[-1])
print(d[0], [(y["temp_c"],y["ghi_wm2"]) for y in g[d[0]]])

print("\n---- RH >100 counts ----")
for sid in sorted(st):
    v=[f(x,"rh_pct") for x in data[sid]]
    print(sid,"rh>100:",sum(1 for a in v if a>100),"rh==100:",sum(1 for a in v if a==100),"rh<0:",sum(1 for a in v if a<0))

print("\n---- dewpoint > temp ----")
for sid in sorted(st):
    n=0
    for x in data[sid]:
        t=f(x,"temp_c"); rh=f(x,"rh_pct")
        if rh<=0: continue
        a=17.27*t/(237.7+t)+math.log(rh/100.0)
        dp=237.7*a/(17.27-a)
        if dp>t+0.5: n+=1
    print(sid,"dp>t:",n)

print("\n---- S04 temp anomaly vs network daily mean, around 03-15 ----")
def daily(sid,col):
    d={}
    for x in data[sid]: d.setdefault(x["timestamp_utc"][:10],[]).append(f(x,col))
    return {k:s.mean(v) for k,v in d.items()}
T={sid:daily(sid,"temp_c") for sid in st}
for day in sorted(T["S04"]):
    if "2025-03-10"<=day<="2025-03-24":
        o=[T[sid][day] for sid in st if sid!="S04" and day in T[sid]]
        print(day,"S04 %.2f net %.2f diff %+.2f"%(T["S04"][day], s.mean(o), T["S04"][day]-s.mean(o)))
