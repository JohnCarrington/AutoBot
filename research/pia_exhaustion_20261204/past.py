from load import *
cases=[("11 Nov 11:51 'pivot' (down then bounce)","2026-11-11T11:51:00Z",13295,"below"),
("17 Nov 07:32 bespoke resistance (corrective rally)","2026-11-17T07:32:00Z",13245,"above"),
("20 Nov 08:57 SELL entry (with-trend)","2026-11-20T08:57:00Z",13111.4,"above"),
("23 Nov 09:11 BUY entry (exhaustion)","2026-11-23T09:11:00Z",13081,"below"),
("23 Nov 09:11 support 1.3075","2026-11-23T09:11:00Z",13075,"below"),
("4 Dec 06:13 BUY entry (exhaustion)","2026-12-04T06:13:00Z",12925,"below")]
allc=five()
for name,t,lvl,side in cases:
    T=P(t); c5=[c for c in allc if c["e"]<=T]
    d1=agg(c5,D1); w1=agg(c5,W1); mo=agg(c5,M1); h1=agg(c5,H1); h4=agg(c5,H4)
    fams={}
    def add(k,v): fams[k]=v
    for lab,b in (("D",d1[-2]),("W",w1[-2]),("M",mo[-2])):
        h,l,c=b["h"],b["l"],b["c"]; p=(h+l+c)/3; r=h-l
        s=dict(P=p,R1=2*p-l,S1=2*p-h,R2=p+r,S2=p-r,R3=h+2*(p-l),S3=l-2*(h-p))
        for k,v in list(s.items()): add(lab+k,v)
        add(lab+"mid S1/S2",(s["S1"]+s["S2"])/2); add(lab+"mid S2/S3",(s["S2"]+s["S3"])/2); add(lab+"mid P/S1",(p+s["S1"])/2)
        add(lab+"mid R1/R2",(s["R1"]+s["R2"])/2); add(lab+"mid P/R1",(p+s["R1"])/2)
        add(lab+"cam L3",c-r*1.1/4); add(lab+"cam L4",c-r*1.1/2); add(lab+"cam H3",c+r*1.1/4); add(lab+"cam H4",c+r*1.1/2)
        add(lab+" fib S2",p-.618*r); add(lab+" fib R2",p+.618*r)
    full=[b for b in d1[:-1] if b["t"].weekday()<5][-20:]; adr=sum(b["h"]-b["l"] for b in full)/20
    add("day high-ADR20",d1[-1]["h"]-adr); add("day low+ADR20",d1[-1]["l"]+adr)
    for rn in range(int(lvl//50*50)-50,int(lvl//50*50)+101,50): add(f"round {rn}",rn)
    price=c5[-1]["sc"]
    near=sorted([(abs(v-lvl),k,v) for k,v in fams.items() if abs(v-lvl)<=8])
    cl=[b["c"] for b in h1[:-1]]; r1=rsi(cl); cl4=[b["c"] for b in h4[:-1]]; r4=rsi(cl4); cld=[b["c"] for b in d1[:-1]]; rd=rsi(cld)
    hi5=max(b["h"] for b in d1[-6:]); lo5=min(b["l"] for b in d1[-6:])
    print(f"\n{name}: price {price:.1f}, level {lvl} ({lvl-price:+.1f} pips); RSI14 1h {r1[-1]:.0f} 4h {r4[-1]:.0f} 1d {rd[-1]:.0f}; 5-day range {hi5:.1f}-{lo5:.1f}; ADR20 {adr:.0f}")
    for dd,k,v in near: print(f"    {k:<16} {v:.1f} ({v-lvl:+.1f})")
