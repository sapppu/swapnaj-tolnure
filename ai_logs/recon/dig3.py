import csv, os, statistics as s
B="../../pack"
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])

print("---- S04 rain after 03-20 ----")
r=load("S04")
tot=0
for x in r:
    v=f(x,"rain_mm")
    if v>0 and x["timestamp_utc"]>="2025-03-20":
        tot+=v; print(x["timestamp_utc"], v, "ghi", x["ghi_wm2"], "rh", x["rh_pct"])
print("S04 rain total after 03-20:", round(tot,1))
print("S04 rain total before 03-20:", round(sum(f(x,"rain_mm") for x in r if x["timestamp_utc"]<"2025-03-20"),1))

print("\n---- S07 wind pre/post 03-26 (daily) ----")
r=load("S07")
by={}
for x in r: by.setdefault(x["timestamp_utc"][:10],[]).append(f(x,"wind_kmh"))
for day in sorted(by):
    v=by[day]; print(day, "mean %.2f max %.1f zeros %d"%(s.mean(v),max(v),sum(1 for a in v if a==0)))

print("\n---- S03 temp spikes ----")
r=load("S03")
for x in r:
    v=f(x,"temp_c")
    if v>40 or v<-30: print(x["timestamp_utc"], v, "rh",x["rh_pct"],"ghi",x["ghi_wm2"])
