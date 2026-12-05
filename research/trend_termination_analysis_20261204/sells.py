"""Evidence available before each SELL opened 4 Dec 2026 (finished candles only)."""
from load import *
entries=[("06:13 reference forecast","2026-12-04T06:13:00Z",None),("07:10 Asian BO","2026-12-04T07:10:01Z",12944.9),("07:40 EMA PB","2026-12-04T07:40:33Z",12936.8),
("07:45 slow grind","2026-12-04T07:45:17Z",12936.3),("08:50 EMA PB","2026-12-04T08:50:24Z",12940.9),("09:29 slow grind","2026-12-04T09:29:45Z",12925.4),("14:17 BB 5m","2026-12-04T14:17:06Z",12983.6)]
allc=five(); ADR=77.4
def rsi_w(cl,n):
    return rsi(cl,n)[-1]
for name,t,px in entries:
    T=P(t); c5=[c for c in allc if c["e"]<=T]; day=[c for c in c5 if c["t"]>=P("2026-12-04T00:00:00Z")]
    h1=agg(c5,H1); h1=[b for b in h1 if b["t"]+timedelta(hours=1)<=T]; h4=[b for b in agg(c5,H4) if b["t"]+timedelta(hours=4)<=T]
    cl5=[c["sc"] for c in c5]; r3=rsi(cl5[-300:],3)[-1]; r14_5=rsi(cl5[-300:],14)[-1]
    cl1=[b["c"] for b in h1]; r1=rsi(cl1,14); e20=ema(cl1,20)[-1]
    r4=rsi([b["c"] for b in h4],14)[-1]
    p=px or c5[-1]["sc"]; dh=max(c["sh"] for c in day); dl=min(c["sl"] for c in day)
    last2h=[c for c in c5 if c["t"]>=T-timedelta(hours=2)]
    # 1h divergence: lowest low in last 6 finished hours vs RSI at that bar, compare to previous low bar 6-24h back
    def lowbar(rng):
        i=min(rng,key=lambda k:h1[k]["l"]); return h1[i]["l"],r1[i]
    n=len(h1); a=lowbar(range(n-6,n)); b=lowbar(range(n-30,n-6))
    div = a[0]<b[0] and a[1]>b[1]
    print(f"{name:<17} px {p:.1f} | 5m RSI3 {r3:4.1f} RSI14 {r14_5:4.1f} | 1h RSI14 {r1[-1]:4.1f} 4h {r4:4.1f} | below H1 EMA20 {e20-p:5.1f} | "
          f"day range {dh-dl:4.1f} ({(dh-dl)/ADR:.2f} ADR), room to high-ADR {p-(dh-ADR):5.1f} | vs S1 {p-12938.7:+.1f} S2 {p-12912.6:+.1f} midS1S2 {p-12925.6:+.1f} | "
          f"2h move {last2h[-1]['sc']-last2h[0]['so']:+.1f} | 1h div {'YES' if div else 'no'} ({b[0]:.1f}@{b[1]:.0f} -> {a[0]:.1f}@{a[1]:.0f})")
