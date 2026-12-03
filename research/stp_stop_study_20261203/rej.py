"""Bands and the trade manager's level-rejection triggers over stored candles (rejection/replay.py, read only)."""
import pickle, sys, time
from datetime import timedelta
from decimal import Decimal
sys.path.insert(0, "/opt/autobot")
from config.settings_loader import load_or_exit
from prices.store import CandleStore
from prices.model import parse_iso
from prices.indicators import bollinger
from rejection.replay import replay

s = load_or_exit().for_pair("GBPUSD")
store = CandleStore(s.candles.folder, s.candles.compress_after_days)
a, b = parse_iso(sys.argv[1]), parse_iso(sys.argv[2])
t0 = time.time()
w = replay(s, store, a, b)
rej = {}
for e in w.events:
    if e.version == "bounce" and e.kind == "trigger":
        st = w.setups[e.setup - 1]
        lv = [p for p in st.pierced if "Bollinger" not in p["what"]]
        if lv and st.counts:
            rej.setdefault(e.time, []).append((e.direction, e.price, ", ".join(f"{p['what']} {p['price']}" for p in lv)))
ind = s.indicators
cs = store.read_range("5m", a - timedelta(days=3), b)
bands = {k: (v.upper, v.lower) if hasattr(v, "upper") else v for k, v in bollinger(cs, s.chart.price, ind.bollinger_periods, ind.bollinger_std_devs).items()}
pickle.dump({"rej": rej, "bands": bands}, open(sys.argv[3], "wb"))
print(len(rej), "rejection times", len(bands), "bands", round(time.time() - t0), "s")
