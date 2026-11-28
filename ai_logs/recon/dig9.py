import csv, os, statistics as s, math, datetime as dt
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])

print("---- S02 pressure step timing (hourly mean slp) ----")
d=load("S02"); h=float(st["S02"]["elevation_m"])
for x in d:
    if "2025-03-21 00:00"<=x["timestamp_utc"]<="2025-03-22 06:00" and x["timestamp_utc"].endswith(("0:00","5:00")):
        print(x["timestamp_utc"], x["pressure_hpa"], "slp %.1f"%(f(x,"pressure_hpa")*(1-2.25577e-5*h)**-5.25588))

print("\n---- S04 GHI on 2025-03-20 (peak time) ----")
d=load("S04")
rows=[(x["timestamp_utc"],f(x,"ghi_wm2")) for x in d if x["timestamp_utc"].startswith("2025-03-20")]
pk=max(rows,key=lambda a:a[1])
print("peak",pk,"of",len(rows))
print([ (t,g) for t,g in rows if "17:3"<=t[11:14]<="19:3"])

print("\n---- GPS GGA altitude vs install elevation ----")
import glob
def dmm(v,hem):
    x=float(v); dd=int(x//100); m=x-dd*100; val=dd+m/60
    return -val if hem in ("S","W") else val
for fp in sorted(glob.glob(os.path.join(B,"gps","*.nmea"))):
    sid=os.path.basename(fp)[:-5]; alts=[];lats=[];lons=[]
    for line in open(fp):
        ts,sent=line.strip().split(",",1)
        p=sent.split(",")
        if p[0].endswith("GPGGA") and p[6] not in ("0",""):
            try: alts.append(float(p[9]))
            except: pass
            lats.append(dmm(p[2],p[3])); lons.append(dmm(p[4],p[5]))
    print(sid,"gps alt %.0f"%s.median(alts),"install",st[sid]["elevation_m"],
          "| gps pos %.4f,%.4f install %s,%s"%(s.median(lats),s.median(lons),st[sid]["lat"],st[sid]["lon"]))
