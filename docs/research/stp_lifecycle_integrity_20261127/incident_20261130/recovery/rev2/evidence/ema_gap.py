import csv, gzip, os, sys
from datetime import datetime, timedelta, timezone
D="/opt/autobot/data/candles/GBPUSD"
def rd(tf):
    out={}
    for f in sorted(os.listdir(f"{D}/{tf}")):
        if f[:10] < "2026-11-01": continue
        p=f"{D}/{tf}/{f}"
        txt=gzip.open(p,"rt").read() if f.endswith(".gz") else open(p).read()
        for r in csv.DictReader(txt.splitlines()):
            out[r["start_utc"]]=r
    return out
five=rd("5m")
gaps=[("2026-11-29T21:00:00Z","2026-11-29T21:55:00Z"),("2026-11-29T22:05:00Z","2026-11-29T23:05:00Z"),("2026-11-29T23:10:00Z","2026-11-30T11:55:00Z")]
rec={k:v for k,v in five.items() if not any(a<=k<b for a,b in gaps)}
def series(d): 
    ks=sorted(d); return ks,[float(d[k]["sell_close"]) for k in ks]
def ema(vals,p):
    a=2/(p+1); out=[None]*len(vals)
    if len(vals)<p: return out
    e=sum(vals[:p])/p; out[p-1]=e
    for i in range(p,len(vals)): e+=(vals[i]-e)*a; out[i]=e
    return out
def hourly(d):
    h={}
    for k in sorted(d):
        hk=k[:13]+":00:00Z"; h.setdefault(hk,[]).append(float(d[k]["sell_close"]))
    return {k:{"sell_close":str(v[-1])} for k,v in h.items()}
times5=["2026-11-30T12:00:00Z","2026-11-30T12:15:00Z","2026-11-30T12:55:00Z","2026-11-30T14:00:00Z","2026-11-30T16:00:00Z","2026-11-30T20:00:00Z","2026-12-01T00:00:00Z","2026-12-01T04:00:00Z","2026-12-01T08:00:00Z"]
print("as-recorded minus recovered store, pips (1 point = 1 pip)")
for name,d in (("rec",rec),("full",five)):
    pass
kr,vr=series(rec); kf,vf=series(five)
for p in (8,21,100):
    er=dict(zip(kr,ema(vr,p))); ef=dict(zip(kf,ema(vf,p)))
    print(f"EMA{p}:", " ".join(f"{t[8:10]}T{t[11:16]}={(er[t]-ef[t]):+.1f}" for t in times5 if t in er and t in ef))
hr,hf=hourly(rec),hourly(five)
kr,vr=series(hr); kf,vf=series(hf)
th=["2026-11-30T12:00:00Z","2026-11-30T14:00:00Z","2026-11-30T18:00:00Z","2026-12-01T00:00:00Z","2026-12-01T08:00:00Z"]
for p in (8,20,50):
    er=dict(zip(kr,ema(vr,p))); ef=dict(zip(kf,ema(vf,p)))
    print(f"1h EMA{p}:", " ".join(f"{t[8:10]}T{t[11:13]}={(er[t]-ef[t]):+.1f}" for t in th if t in er and t in ef))
fri=[k for k in sorted(rec) if k<"2026-11-29"][-1]
print("last Fri close",fri,rec[fri]["sell_close"],"first post-gap 11:55 open",rec["2026-11-30T11:55:00Z"]["sell_open"])
