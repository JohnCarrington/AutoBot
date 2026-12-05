"""Each recorded external analyst turning level: reached before 21:00 UK expiry? reaction after the first touch (sell price):
max move away in the forecast direction and max move beyond, until 21:00."""
from load import *
C=[("11 Nov 'pivot' 13295 (bounce expected)","2026-11-11T11:51:00Z",13295,"buy",None,None),
("17 Nov resistance 13245 (rally then down)","2026-11-17T07:32:00Z",13245,"sell",None,None),
("20 Nov SELL 13111.4","2026-11-20T08:57:00Z",13111.4,"sell",13116.1,13078),
("23 Nov BUY 13081","2026-11-23T09:11:00Z",13081,"buy",13029,13222),
("4 Dec BUY 12925","2026-12-04T06:13:00Z",12925,"buy",12900,13000)]
allc=five()
for name,t,lvl,side,stop,tgt in C:
    T=P(t); end=T.replace(hour=21,minute=0)
    w=[c for c in allc if T<=c["t"]<end]
    touch=next((c for c in w if (c["sl"]<=lvl if side=="buy" else c["sh"]>=lvl)),None)
    if not touch: 
        best=min(c["sl"] for c in w) if side=="buy" else max(c["sh"] for c in w)
        print(f"{name:<44} NOT reached by 21:00 (closest {best:.1f}, {abs(best-lvl):.1f} pips short)"); continue
    after=[c for c in w if c["t"]>=touch["t"]]
    if side=="buy": fav=max(c["sh"] for c in after)-lvl; adv=lvl-min(c["sl"] for c in after)
    else: fav=lvl-min(c["sl"] for c in after); adv=max(c["sh"] for c in after)-lvl
    out=""
    if stop:
        for c in after:
            hs = c["sl"]<=stop if side=="buy" else c["sh"]>=stop
            ht = c["sh"]>=tgt if side=="buy" else c["sl"]<=tgt
            if hs: out=f"stop first {c['t']:%H:%M}"; break
            if ht: out=f"target first {c['t']:%H:%M}"; break
        else: out="neither by 21:00"
    print(f"{name:<44} touched {touch['t']:%H:%M}; reaction {fav:5.1f} pips, went beyond {adv:5.1f} pips by 21:00 {out}")
