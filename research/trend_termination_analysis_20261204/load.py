"""Trend exhaustion analysis, external analyst case, 4 Dec 2026 (read-only). History: Research 5 loader (to 3 Dec);
2-4 Dec from the production 5m candle files. Sell (chart) price throughout."""
import csv, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "/home/autobot/research/pivot_continuation_20261204")
import data
P = data.P
def five(until=None):
    c5 = [c for c in data.read("5m") if c["t"] < P("2026-12-02T00:00:00Z")]
    for d in ("2026-12-02", "2026-12-03", "2026-12-04"):
        for r in csv.DictReader(open(f"/opt/autobot/data/candles/GBPUSD/5m/{d}.csv")):
            if r.get("sell_high"):
                c5.append(dict(t=P(r["start_utc"]), e=P(r["end_utc"]), so=float(r["sell_open"]), sh=float(r["sell_high"]),
                               sl=float(r["sell_low"]), sc=float(r["sell_close"]), bo=float(r["buy_open"]), bh=float(r["buy_high"]),
                               bl=float(r["buy_low"]), bc=float(r["buy_close"])))
    c5.sort(key=lambda c: c["t"])
    if until: c5 = [c for c in c5 if c["e"] <= until]
    return c5
def agg(c5, key):
    out = {}
    for c in c5:
        k = key(c["t"])
        if k not in out: out[k] = dict(t=k, o=c["so"], h=c["sh"], l=c["sl"], c=c["sc"])
        else:
            b = out[k]; b["h"] = max(b["h"], c["sh"]); b["l"] = min(b["l"], c["sl"]); b["c"] = c["sc"]
    return [out[k] for k in sorted(out)]
H1 = lambda t: t.replace(minute=0, second=0, microsecond=0)
H4 = lambda t: t.replace(hour=t.hour - t.hour % 4, minute=0, second=0, microsecond=0)
def D1(t):  # UK midnight; London time
    from zoneinfo import ZoneInfo
    return t.astimezone(ZoneInfo("Europe/London")).date()
def W1(t):  # weeks start Sunday (UK date)
    d = D1(t); return d - timedelta(days=(d.weekday() + 1) % 7)
def M1(t): d = D1(t); return (d.year, d.month)
def rsi(cl, n=14):
    g = l = 0.0; out = [None] * len(cl)
    for i in range(1, len(cl)):
        ch = cl[i] - cl[i - 1]
        up, dn = max(ch, 0), max(-ch, 0)
        if i <= n: g += up / n; l += dn / n
        else: g = (g * (n - 1) + up) / n; l = (l * (n - 1) + dn) / n
        if i >= n: out[i] = 100 if l == 0 else 100 - 100 / (1 + g / l)
    return out
def ema(cl, n):
    k = 2 / (n + 1); e = cl[0]; out = []
    for x in cl: e = x * k + e * (1 - k); out.append(e)
    return out
def boll(cl, n=20, m=2):
    import statistics as s
    out = []
    for i in range(len(cl)):
        if i < n - 1: out.append(None); continue
        w = cl[i - n + 1:i + 1]; mu = sum(w) / n; sd = s.pstdev(w); out.append((mu - m * sd, mu, mu + m * sd))
    return out
