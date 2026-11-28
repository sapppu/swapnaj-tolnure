import csv, os, datetime as dt, statistics as s
from collections import Counter
B="../../pack"
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k]) if r[k] not in ("","NA") else None

print("---- S06 timestamp anomalies ----")
r=load("S06")
d=[dt.datetime.strptime(x["timestamp_utc"],"%Y-%m-%d %H:%M") for x in r]
for i in range(1,len(d)):
    if (d[i]-d[i-1]).total_seconds()!=600:
        print(i, r[i-1]["timestamp_utc"], "->", r[i]["timestamp_utc"])
# find duplicate timestamp range
c=Counter(x["timestamp_utc"] for x in r)
dups=sorted([k for k,v in c.items() if v>1])
print("dup count",len(dups),"first",dups[0],"last",dups[-1])

print("\n---- S08 gap/dup ----")
r=load("S08")
d=[dt.datetime.strptime(x["timestamp_utc"],"%Y-%m-%d %H:%M") for x in r]
for i in range(1,len(d)):
    if (d[i]-d[i-1]).total_seconds()!=600:
        print(i, r[i-1]["timestamp_utc"], "->", r[i]["timestamp_utc"], (d[i]-d[i-1]).total_seconds()/60)
c=Counter(x["timestamp_utc"] for x in r)
dups=sorted([(k,v) for k,v in c.items() if v>1])
print("dup range:",dups[0] if dups else None, dups[-1] if dups else None, len(dups))

print("\n---- S02 pressure step by day ----")
r=load("S02")
by={}
for x in r:
    day=x["timestamp_utc"][:10]
    by.setdefault(day,[]).append(f(x,"pressure_hpa"))
for day in sorted(by):
    v=by[day]; print(day, round(s.mean(v),2), round(min(v),1), round(max(v),1))
