"""Case check: TD counts on 15m / 1h / 4h around the 4 Dec 2026 selloff and the external analyst's 06:13 UK BUY.
History from the Research 6 dataset; 3-4 Dec from the production candle files (read only)."""
import csv, sys
from datetime import datetime, timedelta, timezone
from td_core import TFS, bars, td
sys.path.insert(0, "/home/autobot/research/pivot_continuation_20261204")
import data
P = lambda x: datetime.fromisoformat(x.replace("Z", "+00:00"))
c5 = [c for c in data.read("5m") if c["t"] < P("2026-12-03T00:00:00Z") and c["t"] >= P("2026-10-01T00:00:00Z")]
for d in ("2026-12-03", "2026-12-04"):
    for r in csv.DictReader(open(f"/opt/autobot/data/candles/GBPUSD/5m/{d}.csv")):
        if r.get("sell_high"):
            c5.append(dict(t=P(r["start_utc"]), so=float(r["sell_open"]), sh=float(r["sell_high"]), sl=float(r["sell_low"]), sc=float(r["sell_close"])))
c5.sort(key=lambda c: c["t"])
print("last 5m candle", c5[-1]["t"])
since = P("2026-12-03T12:00:00Z")
for tf, m in TFS.items():
    B = bars(c5, m)
    B = [b for b in B if b["known"] <= c5[-1]["t"] + timedelta(minutes=5)]
    for e in td(B):
        if e["known"] >= since:
            print(f"{tf:<3} {e['kind']:<6} {e['side']:<4} (exhausts a {e['D']} move) known {e['known']:%d %b %H:%M} UTC  X {e['X']:.1f} perfected {e['perfected']}")
    # running counts at 06:13
    t613 = P("2026-12-04T06:13:00Z")
    Bk = [b for b in B if b["known"] <= t613]
    C = [b["c"] for b in Bk]; bs = ss = 0
    for i in range(5, len(C)):
        if C[i] < C[i - 4]: bs = bs + 1 if bs else (1 if C[i - 1] > C[i - 5] else 0)
        else: bs = 0
        if C[i] > C[i - 4]: ss = ss + 1 if ss else (1 if C[i - 1] < C[i - 5] else 0)
        else: ss = 0
    print(f"{tf:<3} at 06:13 UTC: running buy setup count {bs}, sell setup count {ss} (last finished bar {Bk[-1]['t']:%H:%M})")
lo = min((c for c in c5 if c["t"] >= P("2026-12-03T12:00:00Z")), key=lambda c: c["sl"])
print("selloff low since 3 Dec 12:00:", lo["sl"], lo["t"])
at = [c for c in c5 if c["t"] >= P("2026-12-04T06:10:00Z")]
if at:
    print("06:10 candle close", at[0]["sc"], "; high since", max(c["sh"] for c in at), "; low since", min(c["sl"] for c in at))
