import csv, os, datetime as dt, statistics as s, glob
B="../../pack"
def dmm(v,hem):
    if not v: return None
    x=float(v); d=int(x//100); m=x-d*100
    val=d+m/60
    return -val if hem in ("S","W") else val
def checksum(sent):
    if "*" not in sent: return False
    body,ck=sent[1:].split("*")
    c=0
    for ch in body: c^=ord(ch)
    try: return int(ck[:2],16)==c
    except: return False
for f in sorted(glob.glob(os.path.join(B,"gps","*.nmea"))):
    sid=os.path.basename(f)[:-5]
    logg=[]; bad=0; badck=0; n=0; nofix=0
    lats=[];lons=[];sats=[]
    for line in open(f):
        n+=1
        parts=line.strip().split(",",1)
        if len(parts)!=2: bad+=1; continue
        ts,sent=parts
        if not sent.startswith("$"): bad+=1; continue
        if not checksum(sent): badck+=1
        p=sent.split(",")
        if p[0].endswith("GPRMC"):
            hhmmss=p[1]; status=p[2]
            if status!="A": nofix+=1; continue
            lat=dmm(p[3],p[4]); lon=dmm(p[5],p[6])
            if lat: lats.append(lat); lons.append(lon)
            try:
                t=dt.datetime.strptime(ts,"%Y-%m-%d %H:%M:%S")
                h=int(hhmmss[0:2]); m=int(hhmmss[2:4]); sec=float(hhmmss[4:])
                gt=t.replace(hour=h,minute=m,second=int(sec),microsecond=0)
                delta=(gt-t).total_seconds()
                logg.append((ts,delta))
            except Exception as e: pass
        if p[0].endswith("GPGGA"):
            try: sats.append(int(p[7]))
            except: pass
    print("==",sid,"lines",n,"malformed",bad,"badck",badck,"nofix",nofix,"rmc",len(logg),
          "lat med %.4f lon med %.4f sats med %.0f"%(s.median(lats) if lats else 0, s.median(lons) if lons else 0, s.median(sats) if sats else 0),
          "lat spread %.4f"%(max(lats)-min(lats)) if lats else "")
    # clock delta stats
    ds=[d for _,d in logg]
    if ds:
        print("   delta(s) min %d max %d"%(min(ds),max(ds)))
        # show changes over time
        prev=None; out=[]
        for ts,d in logg:
            if prev is None or abs(d-prev)>30: out.append((ts,round(d)))
            prev=d
        print("   change points:", out[:12])
