"""Bar building from 5-minute candles, identical to the reference
(research/demark_methodology_20261205/bars.py, commit 1dc1fb0: _key, _key2, build, closed).

Input: 5-minute candles as dicts t (start, UTC), o, h, l, c (floats, chart price), in time order.
Each bar: t (start), known (close time: the moment it is known), o h l c, i0/i1 (its 5-minute candle index range).

  15m, 30m, 1h, 2h, 4h: UTC buckets (4h at 00/04/08/12/16/20 UTC, as the bot's own 4-hour candles);
  1d / 1w: FX day 22:00 UTC / week Sunday 22:00 to Friday 22:00 UTC (reference's fixed-UTC reading);
  1dfx / 1wfx: FX day and week, 17:00 New York (daylight saving by the time-zone database);
  1duk: midnight-to-midnight UK.
A daily or weekly (_key2) bar that ends at the weekly close is known when its last candle closes, not at its
nominal end; the last bar of the data keeps its nominal end (as the reference).
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc
NY, UK = ZoneInfo("America/New_York"), ZoneInfo("Europe/London")


def _key(t, tf):
    if tf.endswith("m") or tf.endswith("h"):
        mins = int(tf[:-1]) * (60 if tf.endswith("h") else 1)
        ep = int(t.timestamp()) // (mins * 60) * (mins * 60)
        s = datetime.fromtimestamp(ep, UTC)
        return s, s + timedelta(minutes=mins)
    d = (t + timedelta(hours=2)).date()                # FX trading date: the day ends 22:00 UTC
    if d.weekday() == 6:
        d += timedelta(days=1)                         # Sunday-evening candles open Monday's day
    if d.weekday() == 5:
        d -= timedelta(days=1)                         # anything after Friday 22:00 stays with Friday
    if tf == "1d":
        s = datetime(d.year, d.month, d.day, tzinfo=UTC) - timedelta(hours=2)
        return s, s + timedelta(days=1)
    if tf == "1w":
        mon = d - timedelta(days=d.weekday())
        s = datetime(mon.year, mon.month, mon.day, tzinfo=UTC) - timedelta(hours=2)
        return s, s + timedelta(days=5)
    raise ValueError(tf)


def _key2(t, tf):
    if tf in ("1dfx", "1wfx"):
        ny = t.astimezone(NY)
        d = (ny + timedelta(hours=7)).date()            # 17:00 New York becomes midnight of the next trading date
        if d.weekday() == 6:
            d += timedelta(days=1)
        if d.weekday() == 5:
            d -= timedelta(days=1)
        if tf == "1dfx":
            p = d - timedelta(days=1)
            s = datetime(p.year, p.month, p.day, 17, tzinfo=NY).astimezone(UTC)
            return s, datetime(d.year, d.month, d.day, 17, tzinfo=NY).astimezone(UTC)
        mon = d - timedelta(days=d.weekday())
        sun = mon - timedelta(days=1)
        fri = mon + timedelta(days=4)
        return (datetime(sun.year, sun.month, sun.day, 17, tzinfo=NY).astimezone(UTC),
                datetime(fri.year, fri.month, fri.day, 17, tzinfo=NY).astimezone(UTC))
    if tf == "1duk":
        d = t.astimezone(UK).date()
        n = d + timedelta(days=1)
        return (datetime(d.year, d.month, d.day, tzinfo=UK).astimezone(UTC),
                datetime(n.year, n.month, n.day, tzinfo=UK).astimezone(UTC))
    raise ValueError(tf)


def build(c5, tf):
    """Bars of timeframe tf from 5-minute candles (see the module docstring)."""
    out = []
    kf = _key2 if tf in ("1dfx", "1duk", "1wfx") else _key
    if kf is _key and (tf.endswith("m") or tf.endswith("h")):
        # identical to calling _key per candle; the bucket arithmetic is inlined for speed
        mins = int(tf[:-1]) * (60 if tf.endswith("h") else 1)
        span = mins * 60
        length = timedelta(minutes=mins)
        cur_ep = None
        b = None
        for i, c in enumerate(c5):
            ep = int(c["t"].timestamp()) // span * span
            if b is not None and ep == cur_ep:
                if c["h"] > b["h"]:
                    b["h"] = c["h"]
                if c["l"] < b["l"]:
                    b["l"] = c["l"]
                b["c"] = c["c"]
                b["i1"] = i
            else:
                s = datetime.fromtimestamp(ep, UTC)
                cur_ep = ep
                b = dict(t=s, known=s + length, o=c["o"], h=c["h"], l=c["l"], c=c["c"], i0=i, i1=i)
                out.append(b)
        return out
    day_cache = {}
    for i, c in enumerate(c5):
        if kf is _key2:
            # _key2 depends on the candle only through its New York hour-shifted date: memoised per (date, hour)
            ck = (c["t"].date(), c["t"].hour)
            se = day_cache.get(ck)
            if se is None:
                se = day_cache[ck] = kf(c["t"], tf)
            s, e = se
        else:
            s, e = kf(c["t"], tf)
        if out and out[-1]["t"] == s:
            b = out[-1]
            b["h"] = max(b["h"], c["h"])
            b["l"] = min(b["l"], c["l"])
            b["c"] = c["c"]
            b["i1"] = i
        else:
            out.append(dict(t=s, known=e, o=c["o"], h=c["h"], l=c["l"], c=c["c"], i0=i, i1=i))
    if kf is _key2:
        for k in range(len(out) - 1):
            b = out[k]
            last_end = c5[b["i1"]]["t"] + timedelta(minutes=5)
            if c5[b["i1"] + 1]["t"] >= b["known"] and last_end < b["known"]:
                b["known"] = last_end
    return out


def closed(B, at):
    """Bars whose close time is at or before `at` (the information available at that moment)."""
    return [b for b in B if b["known"] <= at]
