import csv, os, statistics as s
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])
data={sid:load(sid) for sid in st}
def slp(p,h): return p*(1-2.25577e-5*h)**-5.25588
S={sid:{x["timestamp_utc"]:slp(f(x,"pressure_hpa"),float(st[sid]["elevation_m"])) for x in data[sid]} for sid in st}
print("---- S02 step ----")
for ts in sorted(S["S02"]):
    if "2025-03-21 14:00"<=ts<="2025-03-21 17:55":
        o=[S[sid][ts] for sid in st if sid!="S02" and ts in S[sid]]
        print(ts,"S02 %.1f diff %+.1f"%(S["S02"][ts], S["S02"][ts]-s.mean(o)))
print("\n---- S03 temp flatline ----")
d=data["S03"]
for i in range(3360,3520,8):
    print(d[i]["timestamp_utc"], d[i]["temp_c"], d[i]["rh_pct"], d[i]["ghi_wm2"], d[i]["pressure_hpa"])
print("\nS03 temp around 03-17..03-22, count of each value")
from collections import Counter
c=Counter(x["temp_c"] for x in d if "2025-03-17"<=x["timestamp_utc"][:10]<="2025-03-22")
print(c.most_common(5))
