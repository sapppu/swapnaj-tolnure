import csv, os, datetime as dt, statistics as s, math
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])
def slp(p,h): return p*(1-2.25577e-5*h)**-5.25588
data={sid:load(sid) for sid in st}

def daily_slp(sid):
    h=float(st[sid]["elevation_m"]); d={}
    for x in data[sid]:
        d.setdefault(x["timestamp_utc"][:10],[]).append(slp(f(x,"pressure_hpa"),h))
    return {k:s.mean(v) for k,v in d.items()}
D={sid:daily_slp(sid) for sid in st}
print("---- S02 vs net slp around board swap 03-21 11:00 ----")
for day in sorted(D["S02"]):
    if "2025-03-16"<=day<="2025-03-27":
        o=[D[sid][day] for sid in st if sid!="S02" and day in D[sid]]
        print(day, "S02 %.1f net %.1f diff %+.1f"%(D["S02"][day], s.mean(o), D["S02"][day]-s.mean(o)))

print("\n---- full-series bias vs network median slp ----")
for sid in sorted(st):
    diffs=[]
    for day in D[sid]:
        o=[D[o][day] for o in st if o!=sid and day in D[o]]
        if len(o)>=5: diffs.append(D[sid][day]-s.median(o))
    print(sid,"median bias %+.2f hPa  IQR %.2f"%(s.median(diffs), sorted(diffs)[int(.75*len(diffs))]-sorted(diffs)[int(.25*len(diffs))]))

print("\n---- GHI at night (solar elevation < -3) ----")
for sid in sorted(st):
    lat=float(st[sid]["lat"]); lon=float(st[sid]["lon"])
    bad=[]
    for x in data[sid]:
        t=dt.datetime.strptime(x["timestamp_utc"],"%Y-%m-%d %H:%M")
        g=float(x["ghi_wm2"])
        doy=t.timetuple().tm_yday
        solar=t.hour+t.minute/60 + lon/15.0
        ha=math.radians((solar-12)*15)
        decl=math.radians(23.44)*math.sin(2*math.pi*(doy-81)/365)
        la=math.radians(lat)
        el=math.degrees(math.asin(math.sin(la)*math.sin(decl)+math.cos(la)*math.cos(decl)*math.cos(ha)))
        if g>0 and el< -3: bad.append((x["timestamp_utc"],g,round(el,1)))
    print(sid,"night-positive:",len(bad),bad[:3])
