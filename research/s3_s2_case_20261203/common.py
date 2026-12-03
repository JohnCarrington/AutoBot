"""Shared loaders for the 3 Dec 2026 S3->S2 case study (read-only)."""
import csv, gzip, json, os, glob
from datetime import datetime, timedelta, timezone

ROOT = "/opt/autobot/data"

def ts(s):
    return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)

def _open(p):
    return gzip.open(p, "rt") if p.endswith(".gz") else open(p)

def load_5m(dirs):
    """{start datetime: (o,h,l,c) sell side} from one or more 5m folders (later folders win)."""
    out = {}
    for d in dirs:
        for p in sorted(glob.glob(os.path.join(d, "*.csv*"))):
            for r in csv.DictReader(_open(p)):
                out[ts(r["start_utc"])] = tuple(float(r[k]) for k in ("sell_open", "sell_high", "sell_low", "sell_close"))
    return dict(sorted(out.items()))

def live_5m():
    return load_5m([f"{ROOT}/candles/GBPUSD/5m"])

def daily_from_5m(c5):
    """UTC-day H/L/C from 5m candles (weekdays with >= 100 candles)."""
    days = {}
    for t, (o, h, l, c) in c5.items():
        d = t.date()
        if d not in days: days[d] = [h, l, c, 0]
        x = days[d]; x[0] = max(x[0], h); x[1] = min(x[1], l); x[2] = c; x[3] += 1
    return {d: tuple(v[:3]) for d, v in days.items() if v[3] >= 100}

def pivots(h, l, c):
    p = (h + l + c) / 3
    return {"P": p, "R1": 2*p - l, "S1": 2*p - h, "R2": p + (h - l), "S2": p - (h - l),
            "R3": h + 2*(p - l), "S3": l - 2*(h - p), "PDH": h, "PDL": l}

def pivot_table(daily):
    """{day: levels from the previous trading day}."""
    ds = sorted(daily); out = {}
    for a, b in zip(ds, ds[1:]):
        out[b] = pivots(*daily[a])
    return out

def bot_trades():
    rows = [json.loads(l) for l in open(f"{ROOT}/records/GBPUSD/trades.jsonl")]
    opened = {r["reference"]: r for r in rows if r["event"] == "opened"}
    out = []
    for r in rows:
        if r["event"] != "closed": continue
        r = dict(opened.get(r["reference"], {}), **r)
        r["owner"] = r.get("closed_by") == "owner" or r.get("how_closed") == "closed by owner"
        r["t_open"] = ts(r["opened_utc"]); r["t_close"] = ts(r["closed_utc"])
        for k in ("entry_price", "close_price", "pips", "best_pips"):
            r[k] = float(r[k]) if r.get(k) not in (None, "") else None
        out.append(r)
    return out
