"""The accelerator's arithmetic against the deployed functions on real stored candles, exact equality. Read only."""
import random, sys
from datetime import timedelta
from pathlib import Path
sys.dont_write_bytecode = True; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prices.calendar as cal, prices.indicators as ind, analyser.features, planner.measure  # noqa
from config.settings_loader import load_settings
from prices.store import CandleStore
real = {n: getattr(ind, n) for n in ("ema", "macd", "rsi", "bollinger")}
H = (cal.MarketHours.session, cal.MarketHours.open_slots, cal.Boundaries.regular, cal.Boundaries.bucket, cal.Boundaries.expected_parts)
s = load_settings(sys.argv[1] + "/settings.toml", switches_from=sys.argv[1] + "/switches.env").for_pair("GBPUSD")
assert Path(s.news.folder).is_relative_to(Path(sys.argv[1]).resolve()), "this sandbox's settings point at another one"
st = CandleStore(Path(sys.argv[1]) / "data/candles/GBPUSD", 10**6); A = {tf: [c for d in st.days(tf) for c in st.read_day(tf, d)] for tf in ("5m", "1h", "1d")}
from acceptance import fast
fast._ema(ind); fast._calendar(); random.seed(7); n = 0; t = s.indicators
for tf, cs in A.items():
    for walk in range(12):
        a = random.choice((0, 0, random.randrange(len(cs) // 2))); b = a + random.choice((5, 19, 20, 21, 60, 300)); 
        for _ in range(12):
            w = cs[a:b]; side = random.choice(("sell", "sell", "buy"))
            for p in (7, 8, 21, 100): assert ind.ema(w, side, p) == real["ema"](w, side, p); n += 1
            assert ind.macd(w, side, t.macd_fast_periods, t.macd_slow_periods, t.macd_signal_periods) == real["macd"](w, side, t.macd_fast_periods, t.macd_slow_periods, t.macd_signal_periods)
            assert ind.rsi(w, side, t.rsi_periods) == real["rsi"](w, side, t.rsi_periods)
            assert ind.bollinger(w, side, t.bollinger_periods, t.bollinger_std_devs) == real["bollinger"](w, side, t.bollinger_periods, t.bollinger_std_devs); n += 3
            b += random.choice((0, 1, 1, 2)); a += random.choice((0, 0, 0, 1))
from types import SimpleNamespace
from decimal import Decimal
import planner.zones as z
rc = z.count_tests; fast._tests(z); H1 = A["1h"]; m = 0
zs = [(lo := Decimal(random.randrange(12500, 13600)), lo + Decimal(random.randrange(0, 160)) / 10, random.choice((None, H1[random.randrange(2200)].start))) for _ in range(45)]
for e in range(2140, len(H1), 6):
    w = H1[max(0, e - 2000):e]
    for a_, b_, since in zs:
        if (e + int(a_)) % 5: continue
        q = SimpleNamespace(low=a_, high=b_); x = rc(s, q, w, since); m += x; assert z.count_tests(s, q, w, since) == x; n += 1
assert m > 500, m
h = cal.MarketHours(s.market_hours); bo = cal.Boundaries(s.candles, h); base = A["5m"][0].start
for _ in range(6000):
    x = base + timedelta(seconds=random.randrange(50 * 86400)); y = x + timedelta(hours=random.randrange(1, 30))
    for _ in (1, 2): assert h.session(x) == H[0](h, x); n += 1
    if _ % 10 == 0: assert list(h.open_slots(x, y)) == list(H[1](h, x, y)); n += 1
    for tf in ("5m", "1h", "4h", "1d", "1w"):
        assert bo.regular(tf, x) == H[2](bo, tf, x) and bo.bucket(tf, x) == H[3](bo, tf, x); n += 2
day0 = base.replace(hour=0, minute=0)                       # market hours: whole spans, on and off the 5-minute mark, over weekends
class Plain(cal.MarketHours): session, open_slots = H[0], H[1]
ph = Plain(s.market_hours); pb = cal.Boundaries(s.candles, ph); q = 0
for i in range(2500):
    x = day0 + timedelta(minutes=random.choice((5, 5, 5, 1)) * random.randrange(50 * 288)); y = x + timedelta(minutes=random.choice((0, 5, 60, 240, 1440, 1440 * 3, 7, 61)))
    w = list(H[1](ph, x, y)); assert list(h.open_slots(x, y)) == w; assert bo.expected_parts(x, y) == H[4](pb, x, y) == len(w); q += len(w) == 0; n += 2
assert q > 100, q
import news.calendar as nc, news.finnhub as nf, os       # the news windows, for a store as written and written again
os.environ.setdefault("REGR_SANDBOX", sys.argv[1]); rw, rr = nc.big_news_windows, nf.read_store; fast._higher(); fast._news(); hit = 0
full = rr(s)
for keep in (len(full["events"]), len(full["events"]) // 2):
    nf._write(s, {**full, "events": full["events"][:keep]})
    for i in range(400):
        x = base + timedelta(seconds=random.randrange(60 * 86400)); y = x + timedelta(seconds=random.choice((0, 1, 60, 3600, 86400)))
        if i % 2 and hit: x = random.choice(near) + timedelta(minutes=random.choice((-60, -30, -15, 0, 15, 30)), seconds=random.choice((-1, 0, 1))); y = x + timedelta(seconds=random.choice((0, 1)))
        w = rw(s, "GBPUSD", x, y); assert nc.big_news_windows(s, "GBPUSD", x, y) == w; hit += len(w) > 0; n += 1
        if w: near = [z.release_utc for z in w]
assert hit > 30, hit
import copy, json, types                                   # indented json, copies, and the planner's bars
from planner.projection import bars as pbars
rj, rc_, rb_ = json.dumps, copy.deepcopy, pbars.build; fast._json(); fast._copies(); fast._bars()
odd = {"a": [1, 2.5, True, None, (), {}, [], "\u00e9\n", (1, [2])], "z": {"b": Decimal("1.50"), "a": -0.0, "n": 1e22}, "e": {}}
for f in sorted(Path(sys.argv[1]).rglob("*.json")):
    odd[f.name + str(n)] = v = json.loads(f.read_text()); n += 3
    assert json.dumps(v, indent=1) == rj(v, indent=1) and json.dumps(v, indent=1, sort_keys=True) == rj(v, indent=1, sort_keys=True) and copy.deepcopy(v) == v
assert json.dumps(odd, indent=1, default=str) == rj(odd, indent=1, default=str) and json.dumps({1: 2, "x": float("nan")}, indent=2) == rj({1: 2, "x": float("nan")}, indent=2)
class R:                                                    # shared parts stay shared, a loop stays a loop, nothing is left joined
    def __init__(self): self.a = [1, {"k": [2]}]; self.b = self.a; self.me = self; self.t = (1, [3]); self.s = {4}; self.c = A["5m"][0]
x = R(); y = copy.deepcopy(x); z_ = rc_(x)
assert y.a == z_.a == x.a and y.a is y.b and y.a is not x.a and y.a[1]["k"] is not x.a[1]["k"] and y.me is y and y.t == x.t and y.t[1] is not x.t[1] and y.s is not x.s and y.c is x.c; n += 3
c5 = [dict(t=c.start, o=float(c.sell_open), h=float(c.sell_high), l=float(c.sell_low), c=float(c.sell_close)) for c in A["5m"]]
for tf in ("5m", "15m", "30m", "1h", "4h"):
    a = 0
    for e in range(8000, 9400, 7 if tf != "4h" else 3):
        if random.random() < .02: a += 288
        got = pbars.build(c5[a:e], tf); assert got == rb_(c5[a:e], tf); got[-1]["h"] = -1; got[5]["l"] = -1; n += 1     # a reader may change its own copy
print(n, "comparisons, all exactly equal")
