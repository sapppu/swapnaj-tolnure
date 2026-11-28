import csv, os, statistics as s, datetime as dt
B="../../pack"
st={r["station_id"]:r for r in csv.DictReader(open(os.path.join(B,"stations.csv")))}
def load(sid):
    with open(os.path.join(B,"data",sid+".csv")) as fh: return list(csv.DictReader(fh))
def f(r,k): return float(r[k])
data={sid:load(sid) for sid in st}
print("S03 flatline window check")
d=data["S03"]
run=[]; best=[]; cur=[]
for x in d:
    if cur and x["temp_c"]==cur[-1]["temp_c"]: cur.append(x)
    else:
        if len(cur)>len(best): best=cur
        cur=[x]
if len(cur)>len(best): best=cur
print("longest:",best[0]["timestamp_utc"],"->",best[-1]["timestamp_utc"],len(best),best[0]["temp_c"])
print()
print("local-time check on notes:")
for note,utc in [("S02 board swap ~11am local","2025-03-21 17:20"),("S04 funnel clean ~10 local","2025-04-02 16:10"),("S08 back in evening 03-17","2025-03-18 01:40"),("S06 reboot","2025-03-24 16:00")]:
    t=dt.datetime.strptime(utc,"%Y-%m-%d %H:%M")-dt.timedelta(hours=6)
    print("  %-32s UTC %s = MDT %s"%(note,utc,t.strftime("%H:%M")))
