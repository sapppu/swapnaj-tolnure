import csv, os, statistics as s, math, datetime as dt
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])
data={sid:load(sid) for sid in st}
def slp(p,h): return p*(1-2.25577e-5*h)**-5.25588
S={sid:{x["timestamp_utc"]:slp(f(x,"pressure_hpa"),float(st[sid]["elevation_m"])) for x in data[sid]} for sid in st}

print("---- S01 daily slp bias vs net ----")
for day in sorted(set(k[:10] for k in S["S01"]))[::4]:
    ts=[t for t in S["S01"] if t.startswith(day)]
    o=[s.mean([S[sid][t] for sid in st if sid!="S01" and t in S[sid]]) for t in ts if sum(1 for sid in st if sid!="S01" and t in S[sid])>=6]
    if o: print(day,"S01 bias %+.1f"%s.mean([S["S01"][t] for t in ts[:len(o)]] ) )

print("\n---- S07 wind: post/pre of 20-min rolling mean vs neighbours (median ratio) ----")
W={sid:{x["timestamp_utc"]:f(x,"wind_kmh") for x in data[sid]} for sid in st}
pre=[];post=[]
for t,v in W["S07"].items():
    o=[W[sid][t] for sid in st if sid!="S07" and t in W[sid]]
    if len(o)>=6 and s.mean(o)>3:
        (pre if t<"2025-03-26" else post).append(v/s.mean(o))
print("S07 wind ratio pre median %.2f (n=%d), post median %.2f (n=%d)"%(s.median(pre),len(pre),s.median(post),len(post)))

print("\n---- S06: shift post-reboot rows +6h, compare GHI peak hour ----")
r=data["S06"]
rows=[x for x in r if x["timestamp_utc"]>="2025-04-01"]
pk=max(rows,key=lambda x:f(x,"ghi_wm2"))
print("raw peak",pk["timestamp_utc"],pk["ghi_wm2"])
# shift
print("shifted peak", (dt.datetime.strptime(pk["timestamp_utc"],"%Y-%m-%d %H:%M")+dt.timedelta(hours=6)).strftime("%Y-%m-%d %H:%M"))
r4=[x for x in data["S04"] if x["timestamp_utc"].startswith("2025-04-01")]
print("S04 peak 04-01", max(r4,key=lambda x:f(x,"ghi_wm2"))["timestamp_utc"])

print("\n---- S03 temp flatline window ----")
d=data["S03"]
idx=[i for i,x in enumerate(d) if x["temp_c"]=="6.5"]
print("first",d[min(idx)]["timestamp_utc"],"last",d[max(idx)]["timestamp_utc"],"count",len(idx))

print("\n---- rain totals by station 03-15..04-02 ----")
for sid in sorted(st):
    tot=sum(f(x,"rain_mm") for x in data[sid] if "2025-03-15"<=x["timestamp_utc"][:10]<"2025-04-02")
    print(sid, round(tot,1))
