"""Simulate a bounce idea with the bot's own exit code (trade_manager.manager plan/step + the emerging ladder), on
stored candles, with the level-rejection triggers and bands from rej.py. Read only."""
import pickle, sys
from datetime import timedelta
from decimal import Decimal
sys.path.insert(0, "/opt/autobot")
from config.settings_loader import load_or_exit
from prices.store import CandleStore
from prices.model import parse_iso
from analyser.trend_day import trend_day_at
from trade_manager.manager import Bar, Rejection, plan, step, ladder_applies, ladder_stop_pips

S = load_or_exit().for_pair("GBPUSD")
STORE = CandleStore(S.candles.folder, S.candles.compress_after_days)
PPP = Decimal(S.market.points_per_pip)
_cache = {}

def candles(a, b):
    k = (a.date(), b.date())
    if k not in _cache: _cache[k] = STORE.read_range("5m", a - timedelta(minutes=10), b)
    return _cache[k]

def load_rej(path):
    d = pickle.load(open(path, "rb"))
    rej = {t: [Rejection(x[0], x[1], x[2]) for x in v] for t, v in d["rej"].items()}
    return rej, d["bands"]

def simulate(strategy, direction, t_idea, entry, fill, stop_pips, market_state, rej, bands, until=None):
    start = t_idea.replace(second=0, microsecond=0, minute=t_idea.minute - t_idea.minute % 5)
    cs = candles(start, until or (start + timedelta(days=3)))
    td = trend_day_at(S, STORE, t_idea).direction
    t = plan(S, "sim", strategy, direction, t_idea, Decimal(str(entry)), Decimal(str(fill)), Decimal(str(stop_pips)),
             trend_day=td, market_state=market_state)
    prev = None; mae = Decimal(0)
    for c in cs:
        if c.start < start: prev = c; continue
        step(S, t, Bar.of(c), bands.get(prev.start) if prev else None, rej.get(c.start, []))
        if not t.open:
            d = t.decisions[-1]
            return dict(pips=float(t.total_pips()), kind=d.kind, why=d.why, at=c.start, best=float(t.best or 0))
        if ladder_applies(S, t):
            lp = ladder_stop_pips(S, t)
            if lp is not None:
                lvl = (t.fill - lp * PPP) if direction == "sell" else (t.fill + lp * PPP)
                cur = t.stop_level
                if cur is None or (lvl < cur if direction == "sell" else lvl > cur): t.stop_level = lvl
        prev = c
    return dict(pips=None, kind="open at data end", why="", at=None, best=float(t.best or 0))
