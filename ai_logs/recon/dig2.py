import csv, os, datetime as dt, statistics as s, math
B="../../pack"
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])

print("---- S05 rh>100 or stuck 100 by day ----")
r=load("S05")
by={}
for x in r: by.setdefault(x["timestamp_utc"][:10],[]).append(f(x,"rh_pct"))
for day in sorted(by):
    v=by[day]; print(day, "mean %.1f  n100 %d/%d" % (s.mean(v), sum(1 for a in v if a>=100), len(v)))

print("\n---- S04 rain events ----")
r=load("S04")
tot=0
for x in r:
    v=f(x,"rain_mm")
    if v>0: tot+=v; print(x["timestamp_utc"], v, "ghi", x["ghi_wm2"])
print("total rain", round(tot,1))

print("\n---- S07 wind before/after 03-26 ----")
r=load("S07")
for label,lo,hi in [("pre","2025-03-01","2025-03-26"),("post","2025-03-27","2025-04-11")]:
    v=[f(x,"wind_kmh") for x in r if lo<=x["timestamp_utc"][:10]<=hi]
    dirs=[f(x,"wind_dir_deg") for x in r if lo<=x["timestamp_utc"][:10]<=hi]
    print(label,"n",len(v),"mean %.2f med %.2f p05 %.2f max %.1f zeros %d"%(s.mean(v),s.median(v),sorted(v)[int(.05*len(v))],max(v),sum(1 for a in v if a==0)))

print("\n---- S03 temp spikes ----")
r=load("S03")
for x in r:
    v=f(x,"temp_c")
    if v>40 or v<-30: print(x["timestamp_utc"], v, "rh",x["rh_pct"],"ghi",x["ghi_wm2"])
