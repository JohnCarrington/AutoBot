"""One-off export of the recorded inputs to plain files, so the research simulator imports no AutoBot trading code.
Reads the existing feed (movement_v13_20261225/feed) and the news calendar read-only; writes only to OUT.
    python -m research.profitability.export OUT"""
import json, pickle, sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from financial.seven.market import SEVEN, news
U = timezone.utc; FEED = Path.home() / "research/movement_v13_20261225/feed"
SRC = {"slow grind": 0, "ema pullback A": 1, "ema pullback B": 2}

def candle(c): return [c.start.timestamp(), c.end.timestamp()] + [float(x) for x in (c.sell_open, c.sell_high, c.sell_low, c.sell_close, c.buy_open, c.buy_high, c.buy_low, c.buy_close)]

def main(out):
    out = Path(out); got, _ = news(("GBPUSD",), datetime(2023, 12, 1, tzinfo=U), datetime(2026, 11, 10, tzinfo=U))
    (out / "news.json").write_text(json.dumps([[t.timestamp(), n] for t, n in got["GBPUSD"]]))
    trig, five = [], []; hour = {c.end: candle(c) for c in pickle.loads((FEED / "GBPUSD/before.pkl").read_bytes())}
    for f in sorted((FEED / "GBPUSD").glob("20*.pkl")):
        g = pickle.loads(f.read_bytes())
        five += [candle(c) for c, *_ in g["five"]]; hour.update({c.end: candle(c) for c in g["hourly"]})
        for t, s, d, trg, stop, tgt, lock in g["triggers"]:
            a, b = lock if lock else (np.nan, np.nan)
            trig.append([t / 1e9, SRC[s], 1 if d == "up" else -1, float(trg), float(stop), float(tgt), float(a), float(b)])
    closes = {}
    for p in SEVEN:
        for tf, v in pickle.loads((FEED / p / "closes.pkl").read_bytes()).items(): closes[f"{p}_{tf}"] = np.array([[e.timestamp(), x] for e, x in v])
    np.savez(out / "inputs.npz", trig=np.array(trig), five=np.array(five), hour=np.array([hour[k] for k in sorted(hour)]), **closes)
    print(len(trig), len(five), len(hour))
if __name__ == "__main__": main(sys.argv[1])
