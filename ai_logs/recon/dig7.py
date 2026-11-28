import csv, os, statistics as s, math
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])
data={sid:load(sid) for sid in st}
def daily(sid,col):
    d={}
    for x in data[sid]: d.setdefault(x["timestamp_utc"][:10],[]).append(f(x,col))
    return {k:s.mean(v) for k,v in d.items()}
T={sid:daily(sid,"temp_c") for sid in st}
h={sid:float(st[sid]["elevation_m"]) for sid in st}
print("---- S04 temp bias vs lapse-corrected network (0.0065 C/m) ----")
for day in sorted(T["S04"]):
    ref=h["S04"]
    o=[]
    for sid in st:
        if sid=="S04" or day not in T[sid]: continue
        o.append(T[sid][day] + 0.0065*(h[sid]-ref))
    if len(o)>=5: print(day, "S04 %6.2f  adj-net %6.2f  diff %+.2f"%(T["S04"][day], s.mean(o), T["S04"][day]-s.mean(o)))
