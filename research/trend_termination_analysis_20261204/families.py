"""For each external analyst level: nearest candidate from each technique family, known before issue; and how often a random level
at a similar distance from price gets as close (chance). Families fixed in advance, no tuning to the external analyst's levels."""
import random
from load import *
CASES=[("11 Nov pivot","2026-11-11T11:51:00Z",13295),("17 Nov resistance","2026-11-17T07:32:00Z",13245),
("20 Nov SELL entry","2026-11-20T08:57:00Z",13111.4),("20 Nov support","2026-11-20T08:57:00Z",13078),("20 Nov extended","2026-11-20T08:57:00Z",12981),
("23 Nov BUY entry","2026-11-23T09:11:00Z",13081),("23 Nov support","2026-11-23T09:11:00Z",13075),("23 Nov stop","2026-11-23T09:11:00Z",13029),("23 Nov target","2026-11-23T09:11:00Z",13222),
("4 Dec BUY entry","2026-12-04T06:13:00Z",12925),("4 Dec stop","2026-12-04T06:13:00Z",12900),("4 Dec target","2026-12-04T06:13:00Z",13000)]
def zigzag(bars, th):
    piv=[]; d=0; ext=bars[0]; ei=0
    for i,b in enumerate(bars):
        if d>=0:
            if b["h"]>=ext["h"] if d==1 else False: pass
        # simple: track swing with threshold
    hi=lo=None; pts=[]; mode=None; cur=bars[0]
    hi=(bars[0]["h"],0); lo=(bars[0]["l"],0)
    for i,b in enumerate(bars):
        if mode in (None,"up"):
            if b["h"]>hi[0]: hi=(b["h"],i)
            if mode=="up" and hi[0]-b["l"]>=th: pts.append(("H",hi[0],hi[1])); mode="down"; lo=(b["l"],i); continue
        if mode in (None,"down"):
            if b["l"]<lo[0]: lo=(b["l"],i)
            if mode=="down" and b["h"]-lo[0]>=th: pts.append(("L",lo[0],lo[1])); mode="up"; hi=(b["h"],i); continue
        if mode is None:
            if hi[0]-b["l"]>=th and hi[1]<i: pts.append(("H",hi[0],hi[1])); mode="down"; lo=(b["l"],i)
            elif b["h"]-lo[0]>=th and lo[1]<i: pts.append(("L",lo[0],lo[1])); mode="up"; hi=(b["h"],i)
    return pts
def families(c5):
    d1=agg(c5,D1); w1=agg(c5,W1); mo=agg(c5,M1); h4=agg(c5,H4)[:-1]; h1=agg(c5,H1)[:-1]
    F={"pivots":[],"fib retr":[],"fib ext / AB=CD":[],"hist swings":[],"round 25":[],"session/day hi-lo":[]}
    for b in (d1[-2],w1[-2],mo[-2]):
        h,l,c=b["h"],b["l"],b["c"]; p=(h+l+c)/3; r=h-l
        s=[p,2*p-l,2*p-h,p+r,p-r,h+2*(p-l),l-2*(h-p)]; s+= [(s[2]+s[4])/2,(s[4]+s[6])/2,(p+s[2])/2,(p+s[1])/2,(s[1]+s[3])/2,(s[3]+s[5])/2]
        s+=[c-r*1.1/4,c-r*1.1/2,c+r*1.1/4,c+r*1.1/2,p-.382*r,p-.618*r,p+.382*r,p+.618*r]
        F["pivots"]+=s
    for bars,th in ((h1,20),(h4,40),(d1[:-1],100)):
        z=zigzag(bars,th)[-6:]
        last=bars[-1]
        # include current unfinished extreme as last point
        for (k1,a,_),(k2,b,_) in zip(z,z[1:]):
            for f in (.236,.382,.5,.618,.786): F["fib retr"].append(b+(a-b)*f)
        for (k1,a,_),(k2,b,_),(k3,c,_) in zip(z,z[1:],z[2:]):
            for f in (1.0,1.272,1.618,0.618): F["fib ext / AB=CD"].append(c+(b-a)*f)
        # leg from last pivot to latest extreme since then
        if z:
            k,a,i=z[-1]; seg=bars[i:]; ext=min(x["l"] for x in seg) if k=="H" else max(x["h"] for x in seg)
            for f in (.236,.382,.5,.618,.786): F["fib retr"].append(ext+(a-ext)*f)
            if len(z)>=2:
                k0,a0,_=z[-2]
                for f in (1.0,1.272,1.618,0.618): F["fib ext / AB=CD"].append(a+(a-a0)*f)
    dd=d1[:-1]
    for i in range(3,len(dd)-3):
        if all(dd[i]["l"]<=dd[j]["l"] for j in range(i-3,i+4)): F["hist swings"].append(dd[i]["l"])
        if all(dd[i]["h"]>=dd[j]["h"] for j in range(i-3,i+4)): F["hist swings"].append(dd[i]["h"])
    base=int(c5[-1]["sc"]//25*25)
    F["round 25"]=[base+25*k for k in range(-12,13)]
    F["session/day hi-lo"]=[d1[-2]["h"],d1[-2]["l"],w1[-2]["h"],w1[-2]["l"],d1[-1]["h"],d1[-1]["l"],w1[-1]["h"],w1[-1]["l"]]
    return F
random.seed(7); allc=five(); tally={}
print(f"{'level':<20}{'off':>7} " + " ".join(f"{k[:14]:>16}" for k in ["pivots","fib retr","fib ext / AB=CD","hist swings","round 25","session/day hi-lo"]))
for name,t,lvl in CASES:
    c5=[c for c in allc if c["e"]<=P(t)]; price=c5[-1]["sc"]; F=families(c5); off=lvl-price
    cells=[]
    for k,V in F.items():
        V=[v for v in V if abs(v-price)<400]
        if not V: cells.append(f"{'-':>16}"); continue
        d=min(abs(v-lvl) for v in V)
        sims=[min(abs(v-(price+random.choice([-1,1])*random.uniform(5,max(60,abs(off)*1.3)))) for v in V) for _ in range(4000)]
        pc=sum(s<=d for s in sims)/len(sims); tally.setdefault(k,[]).append(pc)
        cells.append(f"{d:6.1f}p ({pc:4.0%})".rjust(16))
    print(f"{name:<20}{off:+7.1f} "+" ".join(cells))
print("\nmean chance share per family (lower = closer than chance; 50% = what chance gives):")
for k,v in tally.items(): print(f"  {k:<20} {sum(v)/len(v):.0%}  (n={len(v)})")
