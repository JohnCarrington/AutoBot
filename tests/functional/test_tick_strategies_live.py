"""Functional: LSR and Momentum through the real engine, order sender (paper mode: the broker is never contacted), safety
rules, trade manager, records and dashboard status, one made-up tick at a time as the price service gives them
(Trading.on_tick, then Trading.on_price), on the real settings and the real candle store (owner, 11 December 2026).
The candle strategies are switched off here so that only the tick strategies act on the made-up prices; their
isolation is in test_tick_strategies_isolation.py.

  1. Momentum: a BUY at 05:30 UK (before the universal 06:00 window: their own hours), one market order with no take
     profit and its stop at the 30-pip trail's first level (31.5 from the offer at a 1.5 spread); a signal while it is
     open is dropped ("busy"); the broker's stop follows the trail as a backstop (after 60 s and 5 pips); the ratchet's
     10-pip exit closes it at market on the tick; Telegram, trades.jsonl, decisions.jsonl and the dashboard status;
  2. LSR: a SELL at 07:10 UK, its 18-pip stop sent as a distance, no take profit; protection at +20 moves the broker's
     stop to +10 at once; closed by the trade manager at its own close, 19:55 GMT;
  3. restart: the tick log gives back the open trade's exits and the cooldowns; a gap longer than max_gap_seconds makes
     each strategy wait for its own window ("warming up");
  4. a strategy whose code fails is switched off alone, with an alert; the other trades on;
  5. both switches off: nothing is built, nothing is written;
  6. the price feed hands over every tick of a burst, in order; the service's last-resort guard never stops trading;
  7. the safety rules: no new trade after the strategy's close; the closes at 18:00 UK, 18:55 BST and 19:55 GMT; no
     big-news window and no close before big news (NEWS_ALLOWED, as researched; owner, 11 December 2026: D-18 (a)),
     while the candle strategies keep both.
"""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from prices.model import Tick
from strategies.common import LSR, MOMENTUM
from tests.stp.harness import Alerts, Over, PretendIG, live_settings, live_store

UTC = timezone.utc
CANDLE_STRATEGIES = ("slow_grind", "ema_pullback", "bollinger_bounce", "bollinger_bounce_5m", "range_trade", "breakout",
                     "level_reversal", "asian_range_breakout", "session_sweep", "new_york_open_reversal",
                     "stp_structural")


def U(*a):
    return datetime(*a, tzinfo=UTC)


class Alerts2(Alerts):
    def __init__(self):
        super().__init__()
        self.opened, self.closed = [], []

    def trade_opened(self, t):
        self.opened.append(t)

    def trade_closed(self, c):
        self.closed.append(c)


def settings(tmp: Path, lsr=True, momentum=True, candles=False):
    base = live_settings(tmp / "env", strategy_lsr=lsr, strategy_momentum=momentum)
    s = Over(base, tmp / "run", switches={} if candles else {k: False for k in CANDLE_STRATEGIES})
    s.tick_strategies = SimpleNamespace(**(vars(base.tick_strategies) | {"log_folder": tmp / "ticks"}))
    return s


class Bot:
    """The engine as the price service runs it: every tick to on_tick, then on_price (every second)."""

    def __init__(self, tmp, start, **kw):
        from trading.engine import Trading
        self.s = settings(tmp, **kw)
        store = live_store(self.s)
        if not store.read_range("5m", start - timedelta(days=2), start):
            pytest.skip("the recorded candles are not in this candle store")
        self.clock = {"t": start}
        self.cur = None
        self.alerts = Alerts2()
        self.e = Trading(self.s, store, PretendIG(), self.alerts, trading_on=False, now=lambda: self.clock["t"],
                         quote=lambda: None if self.cur is None else (self.cur.sell, self.cur.buy), calendar=[])
        self.e.start(start)

    def tick(self, t, bid, spread="1.5"):
        tk = Tick(t, buy=D(str(bid)) + D(spread), sell=D(str(bid)))
        self.clock["t"] = t
        self.cur = tk
        self.e.on_tick(tk)
        self.e.on_price(tk)
        return tk

    def flat(self, t0, t1, bid, every=10):
        t = t0
        while t < t1:
            self.tick(t, bid)
            t += timedelta(seconds=every)

    def rows(self, name):
        f = {"decisions": self.e.book.decisions_file, "trades": self.e.book.trades_file,
             "orders": self.e.sender.journal}[name]
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


WED = U(2026, 12, 9, 4, 0)          # Wednesday 9 December 2026, GMT: UK time = UTC


def momentum_buy(tmp, **kw):
    b = Bot(tmp, WED, **kw)
    b.flat(WED, U(2026, 12, 9, 5, 30), "13000.0")
    b.tick(U(2026, 12, 9, 5, 30), "13030.0")                    # 30 above the 60-minute low at 05:30 UK
    return b


def test_momentum_opens_at_0530_uk_with_no_take_profit_and_the_trail_as_its_stop(tmp_path):
    b = momentum_buy(tmp_path, lsr=False)
    sent = [r for r in b.rows("orders") if r.get("event") == "sending"]
    assert len(sent) == 1 and sent[0]["strategy"] == MOMENTUM and sent[0]["direction"] == "buy"
    body = sent[0]["body"]
    assert body["limitDistance"] is None and body["stopDistance"] == 31.5 and body["orderType"] == "MARKET"
    assert sent[0]["recovery"]["tick"]["bid"] == "13030.0" and sent[0]["take_profit_pips"] is None
    opened = [r for r in b.rows("trades") if r.get("event") == "opened"]
    assert len(opened) == 1 and opened[0]["strategy"] == MOMENTUM and opened[0]["take_profit_price"] is None
    assert D(opened[0]["open_price"]) == D("13031.5") and D(opened[0]["stop_pips"]) == D("31.5")
    st = b.e.status(b.clock["t"])
    ticks = {x["name"]: x for x in st["tick_strategies"]}
    assert ticks[MOMENTUM]["open_trade"]["reference"] == opened[0]["reference"]
    assert ticks[MOMENTUM]["today"] == {"signals": 1, "taken": 1}
    assert any(a["name"].startswith(MOMENTUM) for a in st["strategies_allowed"])
    assert st["open_trades"][0]["take_profit_pips"] is None


def test_momentum_busy_backstop_and_ratchet_exit(tmp_path):
    b = momentum_buy(tmp_path, lsr=False)
    ref = b.e.ticks.exits and next(iter(b.e.ticks.exits))
    b.tick(U(2026, 12, 9, 5, 31, 0), "13031.0")                 # 31 above the low, 60 s later: a signal, dropped
    nt = [r for r in b.rows("decisions") if r.get("kind") == "tick strategy signal not taken"]
    assert len(nt) == 1 and nt[0]["why"].startswith("busy")
    assert len([r for r in b.rows("orders") if r.get("event") == "sending"]) == 1
    b.tick(U(2026, 12, 9, 5, 32, 0), "13065.0")                 # +33.5: the backstop follows (peak - 30)
    mt = b.e.manager.trades[ref]
    assert mt.stop_level == D("13035.0") and mt.stop_moves[-1]["by"] == "tick exit"
    b.tick(U(2026, 12, 9, 5, 32, 20), "13056.0")                # 9 back from 13065: holds (R 10 at +24.5)
    assert mt.open
    b.tick(U(2026, 12, 9, 5, 32, 30), "13055.0")                # 10 back: the ratchet closes at market
    assert not mt.open
    closed = [r for r in b.rows("trades") if r.get("event") == "closed"]
    assert len(closed) == 1 and "Momentum ratchet trail" in closed[0]["close_reason"]
    assert D(closed[0]["pips"]) == D("23.5")                    # 13055 - 13031.5 (paper: the bid then)
    from alerts.trades import opened_text                    # the Telegram message (sent while TRADING is on)
    text = opened_text(b.e._opened_message(b.e.meta[ref]))
    assert "Momentum" in text and "none" in text
    ex = [r for r in b.rows("decisions") if r.get("kind") == "tick strategy exit"]
    assert len(ex) == 1 and ex[0]["rule"] == "ratchet_trail"
    b.tick(U(2026, 12, 9, 5, 33, 40), "13066.0")                # a new signal once flat: taken (stop and reverse)
    assert len([r for r in b.rows("orders") if r.get("event") == "sending"]) == 2


def lsr_sell(tmp, **kw):
    b = Bot(tmp, U(2026, 12, 9, 6, 30), **kw)
    t = U(2026, 12, 9, 6, 30)
    while t < U(2026, 12, 9, 7, 10):
        b.tick(t, "13003.0" if t == U(2026, 12, 9, 7, 0) else "13000.0")
        t += timedelta(seconds=10)
    b.tick(U(2026, 12, 9, 7, 10), "12999.0")                    # 4 back from the 07:00 high: SELL
    return b


def test_lsr_sell_protection_and_its_own_close_at_1955_gmt(tmp_path):
    b = lsr_sell(tmp_path, momentum=False)
    sent = [r for r in b.rows("orders") if r.get("event") == "sending"]
    assert len(sent) == 1 and sent[0]["strategy"] == LSR and sent[0]["direction"] == "sell"
    assert sent[0]["body"]["limitDistance"] is None and sent[0]["body"]["stopDistance"] == 18.0
    ref = sent[0]["reference"]
    mt = b.e.manager.trades[ref]
    assert mt.close_at == U(2026, 12, 9, 19, 55) and "LSR close (19:55 UK)" in mt.close_why
    b.tick(U(2026, 12, 9, 7, 20), "12977.5")                    # the ask 12979: +20 on a sell at 12999: protected
    assert mt.stop_level == D("12989.0")                        # at once, to +10
    b.tick(U(2026, 12, 9, 19, 54, 50), "12985.0")
    assert mt.open
    b.tick(U(2026, 12, 9, 19, 55, 5), "12985.0")                # its own close, by the trade manager
    assert not mt.open
    closed = [r for r in b.rows("trades") if r.get("event") == "closed"]
    assert closed[0]["how_closed"] == "forced close" and "LSR close" in closed[0]["close_reason"]


def test_restart_gives_back_the_exits_and_the_cooldown(tmp_path):
    b = momentum_buy(tmp_path, lsr=False)
    b.tick(U(2026, 12, 9, 5, 30, 30), "13050.0")
    ref = next(iter(b.e.ticks.exits))
    peak, last = b.e.ticks.exits[ref].peak, b.e.ticks.det[MOMENTUM].last
    b.e.ticks.flush()
    b2 = Bot(tmp_path, U(2026, 12, 9, 5, 31), lsr=False)        # the same folders: a restart 30 s later
    assert b2.e.ticks.exits[ref].peak == peak and b2.e.ticks.det[MOMENTUM].last == last
    b2.tick(U(2026, 12, 9, 5, 31, 10), "13050.0")
    assert MOMENTUM not in b2.e.ticks.warm_from
    b3 = Bot(tmp_path, U(2026, 12, 9, 5, 45), lsr=False)        # a restart 15 minutes later: a gap
    b3.tick(U(2026, 12, 9, 5, 45), "13050.0")
    assert b3.e.ticks.warm_from[MOMENTUM] == int(U(2026, 12, 9, 6, 45).timestamp()) * 1_000_000_000


def test_a_failing_strategy_is_switched_off_alone(tmp_path):
    b = Bot(tmp_path, WED)

    def boom(*a):
        raise RuntimeError("made up")
    b.e.ticks.det[LSR].on_tick = boom
    b.flat(WED, U(2026, 12, 9, 5, 30), "13000.0")
    b.tick(U(2026, 12, 9, 5, 30), "13030.0")
    assert LSR in b.e.ticks.disabled and MOMENTUM not in b.e.ticks.disabled
    assert [k for k, _ in b.alerts.sent] == ["tick-strategy-LSR"]
    assert len([r for r in b.rows("orders") if r.get("event") == "sending" and r["strategy"] == MOMENTUM]) == 1


def test_both_off_builds_and_writes_nothing(tmp_path):
    b = Bot(tmp_path, WED, lsr=False, momentum=False)
    assert b.e.ticks is None
    b.tick(U(2026, 12, 9, 5, 30), "13030.0")
    assert not (tmp_path / "ticks").exists()
    assert b.e.status(b.clock["t"])["tick_strategies"] is None
    assert not any(str(r.get("kind", "")).startswith("tick strategies") for r in b.rows("decisions"))


def test_the_feed_hands_over_every_tick_of_a_burst_in_order(tmp_path):
    from prices.feed import PriceFeed
    from prices.store import CandleStore
    s = settings(tmp_path)
    feed = PriceFeed(s, CandleStore(tmp_path / "candles" / "GBPUSD", 30))
    seen = []
    feed.on_tick({"BID": "13000.0", "OFR": "13001.5", "UTM": "1796792400000"})    # before the hook: not handed over
    feed.on_each_tick = seen.append
    for k in range(50):
        feed.on_tick({"BID": f"{13000 + k / 10:.1f}", "OFR": "", "UTM": str(1796792400000 + k)})
    assert [t.sell for t in seen] == [D(f"{13000 + k / 10:.1f}") for k in range(50)]
    assert all(t.buy == D("13001.5") for t in seen)


def test_the_service_guard_never_stops_trading(tmp_path):
    from prices.service import _tick_hook
    feed = SimpleNamespace(on_each_tick=None)
    alerts = Alerts()

    class E:
        ticks = SimpleNamespace(names=[LSR])

        def on_tick(self, t):
            raise ValueError("made up")
    trading = {"engine": E()}
    _tick_hook(trading, feed, alerts)
    feed.on_each_tick(object())
    assert trading["engine"] is not None and feed.on_each_tick is None
    assert alerts.sent[0][0] == "tick-strategies-stopped"


def test_safety_rules_their_hours_and_the_news_window(tmp_path):
    from strategies.common import forced_close_at, may_open
    s = settings(tmp_path)
    pair = s.market.pair
    assert may_open(s, pair, MOMENTUM, U(2026, 12, 9, 5, 30), []) == []          # before NEW_TRADES_FROM 06:00
    assert may_open(s, pair, "EMA pullback", U(2026, 12, 9, 5, 30), [])          # the candle strategies: refused
    assert may_open(s, pair, MOMENTUM, U(2026, 12, 9, 18, 0), [])                # at its close
    assert may_open(s, pair, LSR, U(2026, 12, 9, 19, 54), []) == []
    assert may_open(s, pair, LSR, U(2026, 12, 9, 19, 55), [])
    assert forced_close_at(s, LSR, U(2026, 7, 8, 9, 0)) == U(2026, 7, 8, 17, 55)  # 18:55 BST
    assert forced_close_at(s, LSR, U(2026, 12, 9, 9, 0)) == U(2026, 12, 9, 19, 55)  # 19:55 GMT
    assert forced_close_at(s, MOMENTUM, U(2026, 7, 8, 9, 0)) == U(2026, 7, 8, 17, 0)  # 18:00 BST
    assert forced_close_at(s, MOMENTUM, U(2026, 12, 9, 9, 0)) == U(2026, 12, 9, 18, 0)
    # big news (owner, 11 December 2026: D-18 (a), "to match the research", which had no news rule): they may open in
    # the window (15 minutes before to 30 after a big release) and are not closed before it; the candle strategies are
    from trade_manager.manager import plan
    cal = [{"time_utc": "2026-12-09T12:00:00Z", "country": "GB", "event": "BoE Interest Rate Decision", "estimate": 4.0,
            "prev": 4.0, "actual": None, "impact": "high", "unit": "%"}]
    for name in (LSR, MOMENTUM):
        assert may_open(s, pair, name, U(2026, 12, 9, 11, 50), cal) == []
        mt = plan(s, "r", name, "buy", U(2026, 12, 9, 11, 0), D(13000), D(13000), D(18), cal)
        assert mt.close_at == forced_close_at(s, name, U(2026, 12, 9, 11, 0)) and "big news" not in mt.close_why
    assert any("big-news" in r for r in may_open(s, pair, "Level reversal", U(2026, 12, 9, 11, 50), cal))
    mt = plan(s, "r", "Level reversal", "buy", U(2026, 12, 9, 11, 0), D(13000), D(13000), D(18), cal)
    assert mt.close_at == U(2026, 12, 9, 11, 45) and mt.close_why == "closed 15 minutes before big news"


def test_a_refused_stop_move_is_not_asked_again_on_every_tick(tmp_path):
    """The broker refuses LSR's protection move: the bot's own tick exits are unchanged, and the move is asked again
    only backstop_min_seconds later, never on every tick."""
    b = lsr_sell(tmp_path, momentum=False)
    asked = []

    def refuse(ref, level, why=""):
        asked.append(b.clock["t"])
        return SimpleNamespace(ok=False, what="stop refused", reasons=["made up"], level=None)
    b.e.sender.move_stop = refuse
    t = U(2026, 12, 9, 7, 20)
    for k in range(0, 90):                                      # 90 ticks a second apart, the protection due
        b.tick(t + timedelta(seconds=k), "12977.5")
    assert asked == [t, t + timedelta(seconds=60)]
    mt = next(iter(b.e.manager.trades.values()))
    assert mt.open and b.e.ticks.exits[mt.reference].protected


def test_a_tick_log_that_cannot_be_written_never_stops_trading(tmp_path):
    b = Bot(tmp_path, WED, lsr=False)

    def full(*a):
        raise OSError(28, "No space left on device")
    b.e.ticks.log.append = full
    b.flat(WED, U(2026, 12, 9, 5, 30), "13000.0")
    b.tick(U(2026, 12, 9, 5, 30), "13030.0")
    assert b.e.ticks.log_broken.startswith("OSError")
    assert [k for k, _ in b.alerts.sent] == ["tick-log"]                  # once
    assert len([r for r in b.rows("orders") if r.get("event") == "sending"]) == 1
    assert MOMENTUM not in b.e.ticks.disabled
