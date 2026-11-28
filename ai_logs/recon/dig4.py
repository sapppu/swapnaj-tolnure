import csv, os, datetime as dt, statistics as s, math
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])
def slp(p,h): return p*(1-2.25577e-5*h)**-5.25588

print("---- sea-level pressure daily mean per station (should agree) ----")
data={sid:load(sid) for sid in st}
for sid in sorted(st):
    h=float(st[sid]["elevation_m"]); d={}
    for x in data[sid]:
        d.setdefault(x["timestamp_utc"][:10],[]).append(slp(f(x,"pressure_hpa"),h))
    print(sid, " ".join("%.0f"%s.mean(d[k]) for k in sorted(d)[::3]))

print("\n---- S02 vs network mean slp, around 03-21 ----")
def daily_slp(sid):
    h=float(st[sid]["elevation_m"]); d={}
    for x in data[sid]:
        d.setdefault(x["timestamp_utc"][:10],[]).append(slp(f(x,"pressure_hpa"),h))
    return {k:s.mean(v) for k,v in d.items()}
D={sid:daily_slp(sid) for sid in st}
for day in sorted(D["S02"]):
    if day>="2025-03-15" and day<="2025-03-27":
        others=s.mean([D[sid][day] for sid in st if sid!="S02"])
        print(day, "S02 %.1f  net %.1f  diff %+.1f"%(D["S02"][day], others, D["S02"][day]-others))

print("\n---- GHI nonzero at night (solar elev < -1deg) ----")
for sid in sorted(st):
    lat=float(st[sid]["lat"]); lon=float(st[sid]["lon"])
    bad=[]
    for x in data[sid]:
        t=dt.datetime.strptime(x["timestamp_utc"],"%Y-%m-%d %H:%M")
        doy=t.timetuple().tm_yday
        g=float(x["ghi_wm2"])
        if g<=0: continue
        decl=math.radians(23.44)*math.sin(2*math.pi*(doy-81)/365)
        ha=math.radians((t.hour+t.minute/60-12)*15+(lon-0)*0)  # local solar approx
        la=math.radians(lat)
        el=math.asin(math.sin(la)*math.sin(decl)+math.cos(la)*math.cos(decl)*math.cos(ha))
        if math.degrees(el)< -3: bad.append((x["timestamp_utc"],g,round(math.degrees(el),1)))
    print(sid,"night-positive GHI:",len(bad), bad[:4])
