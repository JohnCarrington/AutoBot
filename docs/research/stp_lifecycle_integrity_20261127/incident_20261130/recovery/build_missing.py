"""One-off: build the 1h/4h candles of the recorded higher-timeframe gaps (Mon 30 Nov 00:00-11:00) from the stored
5-minute candles, with the production builder (prices.builder.build_from, store.add: never replaces a stored candle).
build_due skips buckets before the newest stored candle, so the gap fill could not build them. Contacts nobody."""
import sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "/opt/autobot")
from config.settings_loader import load_or_exit
from prices.builder import build_from
from prices.calendar import Boundaries, MarketHours
from prices.store import CandleStore
UTC = timezone.utc
dry = "--apply" not in sys.argv
s = load_or_exit().for_pair("GBPUSD")
store = CandleStore(s.candles.folder, s.candles.compress_after_days)
b = Boundaries(s.candles, MarketHours(s.market_hours))
start, end = datetime(2026, 11, 30, 0, tzinfo=UTC), datetime(2026, 11, 30, 12, tzinfo=UTC)
for tf, step in (("1h", timedelta(hours=1)), ("4h", timedelta(hours=4))):
    t = start
    while t < end:
        bs, be = b.bucket(tf, t)
        if store.get(tf, bs) is None:
            parts = store.read_range("5m", bs, be)
            exp = b.expected_parts(bs, be)
            if parts:
                c = build_from(tf, bs, be, parts, exp)
                res = store.add(c) if not dry else "dry run"
                print(f"{tf} {bs:%a %H:%M}-{be:%H:%M} UTC: {len(parts)}/{exp} -> {res}: {c.describe()}")
            else:
                print(f"{tf} {bs:%H:%M}: no 5-minute candles")
        t = be
