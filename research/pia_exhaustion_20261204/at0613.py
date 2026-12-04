from load import *
T = P("2026-12-04T06:13:00Z")
c5 = five(T)
last = c5[-1]; print("last finished 5m candle", last["t"], "close", last["sc"], "buy", last["bc"])
d1 = agg(c5, D1); w1 = agg(c5, W1); mo = agg(c5, M1); h1 = agg(c5, H1); h4 = agg(c5, H4)
def piv(b, name):
    h, l, c = b["h"], b["l"], b["c"]; p = (h + l + c) / 3; r = h - l
    std = dict(P=p, R1=2*p-l, S1=2*p-h, R2=p+r, S2=p-r, R3=h+2*(p-l), S3=l-2*(h-p))
    std["M_S1S2"] = (std["S1"] + std["S2"]) / 2; std["M_S2S3"] = (std["S2"] + std["S3"]) / 2; std["M_PS1"] = (p + std["S1"]) / 2
    fib = dict(fS1=p-.382*r, fS2=p-.618*r, fS3=p-r)
    cam = dict(L3=c-r*1.1/4, L4=c-r*1.1/2, L5=c - r*1.1/2 - (r*1.1/2)*0.5)
    wood_p = (h + l + 2*c) / 4; wood = dict(wP=wood_p, wS1=2*wood_p-h, wS2=wood_p-r)
    print(f"{name} from {b['t']}: H {h:.1f} L {l:.1f} C {c:.1f} range {r:.1f}")
    for dct in (std, fib, cam, wood):
        print("   ", "  ".join(f"{k} {v:.1f}" + (" <==" if abs(v - 12925) <= 8 else "") for k, v in dct.items()))
piv(d1[-2], "DAILY (for 4 Dec)"); piv(w1[-2], "WEEKLY (week of 29 Nov)"); piv(mo[-2], "MONTHLY (Dec, from Nov)")
print("current day so far", d1[-1]); print("current week so far", w1[-1]); print("month so far", mo[-1])
# ADR (last 10 weekday days, excl. Sunday stubs)
full = [b for b in d1[:-1] if b["t"].weekday() < 5][-20:]
adr10 = sum(b["h"] - b["l"] for b in full[-10:]) / 10; adr20 = sum(b["h"] - b["l"] for b in full) / 20
print(f"ADR10 {adr10:.1f} ADR20 {adr20:.1f}; today high so far {d1[-1]['h']:.1f} -> high-ADR10 {d1[-1]['h']-adr10:.1f}, high-ADR20 {d1[-1]['h']-adr20:.1f}")
wk = [b for b in w1[:-1]][-10:]; awr = sum(b["h"] - b["l"] for b in wk if b["h"] - b["l"] > 60) / len([b for b in wk if b["h"] - b["l"] > 60])
print(f"avg weekly range (10w) {awr:.1f}; this week high {w1[-1]['h']:.1f} -> high-AWR {w1[-1]['h']-awr:.1f}")
# momentum
for name, bars in (("1h", h1[:-1]), ("4h", h4[:-1]), ("1d", d1[:-1])):
    cl = [b["c"] for b in bars]; r = rsi(cl); bb = boll(cl); e20 = ema(cl, 20); e50 = ema(cl, 50)
    print(f"{name}: last closed {bars[-1]['t']} close {cl[-1]:.1f} RSI14 {r[-1]:.1f} (prev {r[-2]:.1f},{r[-3]:.1f}) lowerBB {bb[-1][0]:.1f} mid {bb[-1][1]:.1f} EMA20 {e20[-1]:.1f} EMA50 {e50[-1]:.1f}; dist EMA20 {cl[-1]-e20[-1]:.1f}")
# 1h lows and RSI at lows (divergence check) last 3 days
cl = [b["c"] for b in h1[:-1]]; r = rsi(cl)
print("1h bars since 2 Dec with RSI:")
for i, b in enumerate(h1[:-1]):
    if b["t"] >= P("2026-12-02T00:00:00Z"): print(f"   {b['t']:%d %H:%M} o{b['o']:.1f} h{b['h']:.1f} l{b['l']:.1f} c{b['c']:.1f} rsi {r[i]:.1f}")
cl4 = [b["c"] for b in h4[:-1]]; r4 = rsi(cl4)
print("4h bars since 24 Nov with RSI:")
for i, b in enumerate(h4[:-1]):
    if b["t"] >= P("2026-11-24T00:00:00Z"): print(f"   {b['t']:%a %d %H:%M} o{b['o']:.1f} h{b['h']:.1f} l{b['l']:.1f} c{b['c']:.1f} rsi {r4[i]:.1f}")
cld = [b["c"] for b in d1[:-1]]; rd = rsi(cld)
print("daily since 1 Oct with RSI:")
for i, b in enumerate(d1[:-1]):
    if str(b["t"]) >= "2026-10-01": print(f"   {b['t']} o{b['o']:.1f} h{b['h']:.1f} l{b['l']:.1f} c{b['c']:.1f} rsi {rd[i]:.1f}")
print("weekly since Jul with RSI:")
clw = [b["c"] for b in w1[:-1]]; rw = rsi(clw)
for i, b in enumerate(w1):
    if str(b["t"]) >= "2026-06-01": print(f"   {b['t']} o{b['o']:.1f} h{b['h']:.1f} l{b['l']:.1f} c{b['c']:.1f} rsi {rw[i] if i < len(rw) and rw[i] else 0:.1f}")
