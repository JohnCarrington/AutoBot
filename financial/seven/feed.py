"""One pair's inputs put together week by week: python -m financial.seven.feed OUT PAIR     (OUT holds assess/ and triggers/)

-> OUT/feed/<PAIR>/<week's Sunday>.pkl: the finished 5-minute candles with their MACD histogram and shared assessment line, the finished
hourly candles, and the native triggers. Every profile reads these same files; about.json holds their hash and the counts."""
from __future__ import annotations

import hashlib
import json
import pickle
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

UTC = timezone.utc
START = datetime(2023, 12, 11, tzinfo=UTC)


def main(argv: list[str]) -> int:
    from financial.seven.market import STORE, hours, settings
    from market_structure.htf import ReadOnlyStore
    from prices.indicators import macd
    root, pair = Path(argv[0]), argv[1]
    out = root / "feed" / pair
    out.mkdir(parents=True, exist_ok=True)
    s = settings(pair)
    st, side, week_of, sha, rows, last = ReadOnlyStore(STORE / pair, 10**6), s.chart.price, hours(s), hashlib.sha256(), {}, 0
    for f in sorted((root / "assess" / pair).glob("*.jsonl")):
        raw = f.read_bytes()
        sha.update(raw)
        for line in raw.splitlines():
            r = json.loads(line)
            if r["t"] <= last:
                raise ValueError(f"{pair} {f.name}: {r['t']} is not after {last}")
            last = r["t"]
            rows[last] = r
    end = datetime.fromtimestamp(last, UTC)
    cs = sorted(st.read_range("5m", START, end), key=lambda c: c.start)
    ind = s.indicators
    hist = macd(cs, side, ind.macd_fast_periods, ind.macd_slow_periods, ind.macd_signal_periods)
    weeks: dict = {}
    at = lambda t: weeks.setdefault(week_of.session(t)[0], {"five": [], "hourly": [], "triggers": []})        # noqa: E731
    missing = 0
    for c in cs:
        r = rows.get(int(c.end.timestamp()))
        missing += r is None
        at(c.start)["five"].append((c, None if (m := hist.get(c.start)) is None else m.histogram, r))
    n = 0
    for c in sorted(st.read_range("1h", START, end), key=lambda c: c.start):
        if c.end <= end:
            at(c.start)["hourly"].append(c)
    before = 0
    for f in sorted((root / "triggers" / pair).glob("*.jsonl")):
        raw = f.read_bytes()
        sha.update(raw)
        for line in raw.splitlines():
            r = json.loads(line)
            t = datetime.fromtimestamp(r["t"] // 10**9, UTC)
            if r["t"] < before:
                raise ValueError(f"{pair} {f.name}: triggers out of order")
            before = r["t"]
            if START <= t < end:
                n += 1
                at(t)["triggers"].append((r["t"], r["source"], r["direction"], Decimal(r["trigger"]), Decimal(r["stop"]), Decimal(r["target"]),
                                          None if r["lock"] is None else tuple(r["lock"])))
    for w, x in weeks.items():
        with (out / f"{w:%Y-%m-%d}.pkl").open("wb") as f:
            pickle.dump(x, f, 5)
    with (out / "before.pkl").open("wb") as f:          # the hourly history before the first week, for the 4-hour direction, ATR and swings
        pickle.dump(sorted((c for c in st.read_range("1h", datetime(2023, 1, 1, tzinfo=UTC), START) if c.end <= START), key=lambda c: c.start), f, 5)
    closes = {}
    fives = {c.end for c in cs}
    for tf in ("1d", "4h", "1h"):               # an end point counts when the last five minutes of the candle were quoted
        closes[tf] = [(c.end, float(c.sell_close + c.buy_close) / 2) for c in sorted(st.read_range(tf, START, end), key=lambda c: c.start)
                      if c.end in fives]
    with (out / "closes.pkl").open("wb") as f:
        pickle.dump(closes, f, 5)
    about = {"sha256": sha.hexdigest(), "five": len(cs), "without_reading": missing, "triggers": n, "from": START.isoformat(), "to": end.isoformat(),
             "whole_ends": {tf: len(v) for tf, v in closes.items()}}
    (out / "about.json").write_text(json.dumps(about))
    print(pair, about)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
