"""Research 5 data access (read-only). 5-minute and daily GBPUSD candles with IG-style buy and sell prices:
  * 2024-01-01 .. 2026-11-17: the STP validation store (data/research/stp_validation_store; 2024-2025 from the
    vendor ticks of the 161 history, 2026 the replay store; see its PROVENANCE.md);
  * 2026-11-18 .. 2026-12-03: the production candle store, copied on 4 Dec (Research 3 snapshot).
Daily candles are the bot's: midnight to midnight UK, Monday's previous day = the short Sunday candle. Pivots use
the bot's formula (levels/rules.py daily_pivots) on the sell (chart) price."""
import csv, gzip, glob, os
from datetime import datetime

VAL = "/opt/autobot/data/research/stp_validation_store/GBPUSD"
LIVE = "/home/autobot/research/remaining_travel_20261204/snap/candles/GBPUSD"
SPLIT = "2026-11-18"


def P(x):
    return datetime.fromisoformat(x.replace("Z", "+00:00"))


def _files(tf):
    out = {}
    for f in glob.glob(os.path.join(VAL, tf, "*.csv*")):
        d = os.path.basename(f)[:10]
        if d < SPLIT:
            out[d] = f
    for f in glob.glob(os.path.join(LIVE, tf, "*.csv*")):
        d = os.path.basename(f)[:10]
        if SPLIT <= d <= "2026-12-03":
            out[d] = f
    return [out[k] for k in sorted(out)]


def read(tf):
    rows = []
    for f in _files(tf):
        op = gzip.open if f.endswith(".gz") else open
        with op(f, "rt") as fh:
            for r in csv.DictReader(fh):
                if not r.get("sell_high"):
                    continue
                rows.append(dict(t=P(r["start_utc"]), e=P(r["end_utc"]),
                                 bo=float(r["buy_open"]), bh=float(r["buy_high"]), bl=float(r["buy_low"]), bc=float(r["buy_close"]),
                                 so=float(r["sell_open"]), sh=float(r["sell_high"]), sl=float(r["sell_low"]), sc=float(r["sell_close"]),
                                 parts=int(r.get("parts") or 0), exp=int(r.get("expected_parts") or 0)))
    rows.sort(key=lambda r: r["t"])
    return rows


def pivots(d):
    h, l, c = d["sh"], d["sl"], d["sc"]
    p = (h + l + c) / 3
    return dict(P=p, R1=2 * p - l, S1=2 * p - h, R2=p + (h - l), S2=p - (h - l), R3=h + 2 * (p - l), S3=l - 2 * (h - p))
