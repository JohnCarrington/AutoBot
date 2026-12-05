import re, subprocess, random
from load import *
exec(open("past.py").read().split("allc=five()")[0])
allc=five(); random.seed(1)
for name,t,lvl,side in cases:
    T=P(t); c5=[c for c in allc if c["e"]<=T]; d1=agg(c5,D1); w1=agg(c5,W1)
    fams={}
    for lab,b in (("D",d1[-2]),("W",w1[-2])):
        h,l,c=b["h"],b["l"],b["c"]; p=(h+l+c)/3; r=h-l
        s=dict(P=p,R1=2*p-l,S1=2*p-h,R2=p+r,S2=p-r,R3=h+2*(p-l),S3=l-2*(h-p))
        fams.update({lab+k:v for k,v in s.items()})
        fams.update({lab+"m12":(s["S1"]+s["S2"])/2,lab+"m23":(s["S2"]+s["S3"])/2,lab+"mP1":(p+s["S1"])/2,lab+"mR12":(s["R1"]+s["R2"])/2,lab+"mPR":(p+s["R1"])/2,
                     lab+"L3":c-r*1.1/4,lab+"L4":c-r*1.1/2,lab+"H3":c+r*1.1/4,lab+"H4":c+r*1.1/2,lab+"fS2":p-.618*r,lab+"fR2":p+.618*r})
    price=c5[-1]["sc"]; V=list(fams.values())
    nd=lambda x: min(abs(v-x) for v in V)
    act=nd(lvl); sims=[nd(price+random.uniform(-80,80)) for _ in range(20000)]
    print(f"{name:<52} nearest formula level {act:.1f} pips; random level within 80 pips that close: {sum(s<=act for s in sims)/len(sims):.0%} (median random {sorted(sims)[10000]:.1f})")
