"""DeMark methodology study (owner's brief, 5 December 2026): candle access. Read-only.

GBPUSD 5-minute candles, chart (sell) prices:
  * 2024-01-01 .. 2026-11-17: the STP validation store;
  * 2026-11-18 .. 2026-12-03: the production candle store snapshot of 4 Dec (Research 3);
  * 2026-12-04: the production 5-minute file, read only (complete to Friday 21:55 UTC).
Prices are in the bot's units (12925 means 1.2925).

Bars are built causally: a bar is KNOWN only at its close (bucket start + length). Higher timeframes:
  15m, 30m, 1h, 2h, 4h: UTC buckets (4h at 00/04/08/12/16/20 UTC, as the bot's own 4-hour candles);
  1d: the FX trading day 22:00-22:00 UTC (17:00 New York; interpretation, see METHOD.md 2.1), five bars a week;
  1w: Sunday 22:00 UTC to Friday 22:00 UTC.
"""
import csv, glob, os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc
VAL = "/opt/autobot/data/research/stp_validation_store/GBPUSD/5m"
SNAP = "/home/autobot/research/remaining_travel_20261204/snap/candles/GBPUSD/5m"
PROD = "/opt/autobot/data/candles/GBPUSD/5m"
SPLIT, SNAP_END, LAST = "2026-11-18", "2026-12-03", "2026-12-04"


def P(x):
    return datetime.fromisoformat(x.replace("Z", "+00:00"))


def files(start="2024-01-01"):
    out = {}
    for f in glob.glob(os.path.join(VAL, "*.csv")):
        d = os.path.basename(f)[:10]
        if start <= d < SPLIT: out[d] = f
    for f in glob.glob(os.path.join(SNAP, "*.csv")):
        d = os.path.basename(f)[:10]
        if max(start, SPLIT) <= d <= SNAP_END: out[d] = f
    out[LAST] = os.path.join(PROD, LAST + ".csv")
    return [out[k] for k in sorted(out)]


def load5(start="2024-01-01", until=None):
    rows = {}
    for f in files(start):
        with open(f) as fh:
            for r in csv.DictReader(fh):
                if not r.get("sell_high"): continue
                t = P(r["start_utc"])
                rows[t] = (float(r["sell_open"]), float(r["sell_high"]), float(r["sell_low"]), float(r["sell_close"]))
    out = []
    for t in sorted(rows):
        if until is not None and t + timedelta(minutes=5) > until: continue
        o, h, l, c = rows[t]
        out.append(dict(t=t, o=o, h=h, l=l, c=c))
    return out


def _key(t, tf):
    if tf.endswith("m") or tf.endswith("h"):
        mins = int(tf[:-1]) * (60 if tf.endswith("h") else 1)
        ep = int(t.timestamp()) // (mins * 60) * (mins * 60)
        s = datetime.fromtimestamp(ep, UTC)
        return s, s + timedelta(minutes=mins)
    d = (t + timedelta(hours=2)).date()                # FX trading date: the day ends 22:00 UTC (17:00 New York)
    if d.weekday() == 6: d += timedelta(days=1)        # Sunday-evening candles open Monday's day
    if d.weekday() == 5: d -= timedelta(days=1)        # anything after Friday 22:00 stays with Friday
    if tf == "1d":
        s = datetime(d.year, d.month, d.day, tzinfo=UTC) - timedelta(hours=2)
        return s, s + timedelta(days=1)
    if tf == "1w":
        mon = d - timedelta(days=d.weekday())
        s = datetime(mon.year, mon.month, mon.day, tzinfo=UTC) - timedelta(hours=2)
        return s, s + timedelta(days=5)
    raise ValueError(tf)


NY, UK = ZoneInfo("America/New_York"), ZoneInfo("Europe/London")


def _key2(t, tf):
    """Validation conventions (owner's decision 4, 5 Dec 2026), daylight saving handled by the time-zone database:
      1dfx  FX trading day, 17:00 New York to 17:00 New York (22:00 UTC in winter, 21:00 UTC in US summer time);
            Sunday-evening trading joins Monday, anything after the Friday close stays with Friday (five bars a week).
      1duk  AutoBot's own daily candle: midnight to midnight UK time, with its short Sunday candle (prices/calendar.py).
      1wfx  FX week: Sunday 17:00 New York to Friday 17:00 New York."""
    if tf in ("1dfx", "1wfx"):
        ny = t.astimezone(NY)
        d = (ny + timedelta(hours=7)).date()            # 17:00 New York becomes midnight of the next trading date
        if d.weekday() == 6: d += timedelta(days=1)
        if d.weekday() == 5: d -= timedelta(days=1)
        if tf == "1dfx":
            p = d - timedelta(days=1)
            s = datetime(p.year, p.month, p.day, 17, tzinfo=NY).astimezone(UTC)
            return s, datetime(d.year, d.month, d.day, 17, tzinfo=NY).astimezone(UTC)
        mon = d - timedelta(days=d.weekday()); sun = mon - timedelta(days=1); fri = mon + timedelta(days=4)
        return (datetime(sun.year, sun.month, sun.day, 17, tzinfo=NY).astimezone(UTC),
                datetime(fri.year, fri.month, fri.day, 17, tzinfo=NY).astimezone(UTC))
    if tf == "1duk":
        d = t.astimezone(UK).date(); n = d + timedelta(days=1)
        return (datetime(d.year, d.month, d.day, tzinfo=UK).astimezone(UTC),
                datetime(n.year, n.month, n.day, tzinfo=UK).astimezone(UTC))
    raise ValueError(tf)


def build(c5, tf):
    """Bars of timeframe tf from 5-minute candles. Each bar: t (start), known (close time), o h l c, and the index
    range of its 5-minute candles."""
    out = []
    kf = _key2 if tf in ("1dfx", "1duk", "1wfx") else _key
    for i, c in enumerate(c5):
        s, e = kf(c["t"], tf)
        if out and out[-1]["t"] == s:
            b = out[-1]; b["h"] = max(b["h"], c["h"]); b["l"] = min(b["l"], c["l"]); b["c"] = c["c"]; b["i1"] = i
        else:
            out.append(dict(t=s, known=e, o=c["o"], h=c["h"], l=c["l"], c=c["c"], i0=i, i1=i))
    if kf is _key2:
        # a daily or weekly bar that ends at the weekly close is complete when its last candle closes (the Friday
        # close, or UK Friday 22:00/21:00), not at its nominal end; the last bar of the data keeps its nominal end
        for k in range(len(out) - 1):
            b = out[k]; last_end = c5[b["i1"]]["t"] + timedelta(minutes=5)
            if c5[b["i1"] + 1]["t"] >= b["known"] and last_end < b["known"]: b["known"] = last_end
    return out


def closed(B, at):
    """Bars whose close time is at or before `at` (the information available at that moment)."""
    return [b for b in B if b["known"] <= at]
