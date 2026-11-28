import csv, glob, os, datetime as dt, statistics as s
from collections import Counter
B = "../../pack"
rows = {}
for f in sorted(glob.glob(os.path.join(B,"data","*.csv"))):
    sid = os.path.basename(f)[:-4]
    with open(f) as fh:
        r = list(csv.DictReader(fh))
    rows[sid] = r
    ts = [x["timestamp_utc"] for x in r]
    d = [dt.datetime.strptime(t,"%Y-%m-%d %H:%M") for t in ts]
    diffs = Counter((d[i]-d[i-1]).total_seconds()/60 for i in range(1,len(d)))
    print(sid, len(r), ts[0], ts[-1], "dups", len(ts)-len(set(ts)), "mono", d==sorted(d))
    print("   diff min:", diffs.most_common(5))
print()
for sid,r in rows.items():
    print("==",sid)
    for col in ["temp_c","rh_pct","pressure_hpa","wind_kmh","wind_dir_deg","rain_mm","ghi_wm2"]:
        v = [float(x[col]) for x in r if x[col] not in ("","NA")]
        if not v: print("  ",col,"EMPTY"); continue
        print("   %-14s n=%d min=%.1f p05=%.1f med=%.1f p95=%.1f max=%.1f zeros=%d" % (
            col, len(v), min(v), sorted(v)[int(.05*len(v))], s.median(v),
            sorted(v)[int(.95*len(v))], max(v), sum(1 for x in v if x==0)))
