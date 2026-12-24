"""The one input every profile reads: python -m financial.feed ASSESS TRIGGERS FRED_FOLDER OUT.pickle"""
from __future__ import annotations

import hashlib
import json
import pickle
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

UTC = timezone.utc
START = datetime(2023, 12, 20, tzinfo=UTC)      # the readers' own warm-up starts here


def main(argv: list[str]) -> int:
    from config.settings_loader import load_settings
    from financial.market import STORE, DollarProxy, big_news
    from financial.replay import ns
    from market_structure.htf import ReadOnlyStore
    from prices.indicators import macd
    assess, trig, fred, out = (Path(x) for x in argv)
    s = load_settings(switches_from=Path(__file__).parents[1] / "deploy/rebuild_v115.env.example").for_pair("GBPUSD")
    st, side = ReadOnlyStore(STORE, 10**6), s.chart.price
    sha, rows, last = hashlib.sha256(), {}, 0
    for f in sorted(assess.glob("*.jsonl")):
        raw = f.read_bytes()
        sha.update(raw)
        for line in raw.splitlines():
            r = json.loads(line)
            if r["t"] <= last:
                raise ValueError(f"{f.name}: {r['t']} is not after {last}")
            last = r["t"]
            rows[r["t"]] = r
    a, b = START, datetime.fromtimestamp(last, UTC)
    cs = sorted(st.read_range("5m", a, b), key=lambda c: c.start)
    ind = s.indicators
    hist = macd(cs, side, ind.macd_fast_periods, ind.macd_slow_periods, ind.macd_signal_periods)
    five = [(c.end, getattr(c, f"{side}_close"), None if (m := hist.get(c.start)) is None else m.histogram, rows.get(int(c.end.timestamp()))) for c in cs]
    hourly = [c for c in sorted(st.read_range("1h", a, b), key=lambda c: c.start) if c.end <= b]
    proxy = DollarProxy(fred)
    got = []
    for f in sorted(trig.glob("*.jsonl")):
        raw = f.read_bytes()
        sha.update(raw)
        for line in raw.splitlines():
            r = json.loads(line)
            got.append((ns(datetime.fromisoformat(r["t"])), r["strategy"].lower(), r["direction"], Decimal(r["trigger"]), Decimal(r["stop"]),
                        Decimal(r["target"]), None if r["lock"] is None else tuple(r["lock"])))
    got.sort(key=lambda x: x[0])
    news: dict = {}
    for at, name in big_news(s, a, b + timedelta(days=3))[0]:
        news.setdefault(at.date(), []).append((at, name))
    missing = sum(r[3] is None and r[0].timestamp() >= min(rows) for r in five)
    about = {"sha256": sha.hexdigest(), "five": len(five), "hourly": len(hourly), "triggers": len(got), "from": a.isoformat(), "to": b.isoformat(),
             "without_reading": missing}
    with out.open("wb") as f:
        pickle.dump({"five": five, "hourly": hourly, "cross": [proxy(c.end) for c in hourly], "triggers": got, "news": news, "about": about}, f, 5)
    print(about)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
