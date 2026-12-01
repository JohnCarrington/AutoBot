"""Which hour of the Sunday session sets the Sunday sell high / low (1h store, Aug 2026 on). Read-only."""
import csv, gzip
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
UK = ZoneInfo("Europe/London")
SRC = Path("/opt/autobot/data/candles/GBPUSD/1h")
rows = []
for f in sorted(SRC.iterdir()):
    if not f.name.endswith((".csv", ".csv.gz")): continue
    op = gzip.open if f.name.endswith(".gz") else open
    with op(f, "rt") as fh:
        for r in csv.DictReader(fh):
            s = datetime.fromisoformat(r["start_utc"].replace("Z", "+00:00")).astimezone(UK)
            if s.weekday() == 6:
                rows.append((s, {k: float(r[k]) for k in ("buy_high","buy_low","sell_high","sell_low","buy_open","sell_open","buy_close","sell_close")}, r["parts"], r["expected_parts"]))
by = {}
for s, d, p, e in rows:
    by.setdefault(s.date(), []).append((s, d, p, e))
out = []
for day, hs in sorted(by.items()):
    hs.sort(key=lambda x: x[0])
    sh = max(hs, key=lambda x: x[1]["sell_high"]); sl = min(hs, key=lambda x: x[1]["sell_low"])
    sp = {h[0].strftime("%H"): round(h[1]["buy_close"]-h[1]["sell_close"],1) for h in hs}
    mid_hi = max((h[1]["buy_high"]+h[1]["sell_high"])/2 for h in hs); mid_lo = min((h[1]["buy_low"]+h[1]["sell_low"])/2 for h in hs)
    sell_rng = sh[1]["sell_high"] - sl[1]["sell_low"]
    out.append((day, len(hs), sh[0].strftime("%H"), sl[0].strftime("%H"), round(sell_rng,1), round(mid_hi-mid_lo,1), sp, [f"{h[2]}/{h[3]}" for h in hs]))
    print(*out[-1])
n = len(out)
print(f"Sundays {n}; sell low set in 21:00 hour {sum(o[3]=='21' for o in out)}; sell high in 21:00 hour {sum(o[2]=='21' for o in out)}")
