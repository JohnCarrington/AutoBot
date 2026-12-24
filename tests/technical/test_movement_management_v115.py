"""Open positions under section 6 of the v1.15 specification: the EMA pullback on the direct model's rules, P4 for slow
grind, both ways, through the trade manager's own close, with refusal, retry and restart."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from market_structure.lifecycle import EXHAUSTION, FAILED_MOVEMENT, Lifecycle, Stop
from prices.model import Candle, Tick
from strategies.common import EMA_PULLBACK, RANGE_TRADE, SLOW_GRIND, STP_STRUCTURAL
from trading.movement_management import MovementManagement, premise_failed

T = datetime(2026, 12, 22, 10, tzinfo=timezone.utc)
FIVE = timedelta(minutes=5)


def tick(p, sec=0):
    return Tick(T + timedelta(seconds=sec), D(str(p)) + 1, D(str(p)))


def candle(o, c, t=T):
    o, c = D(str(o)), D(str(c))
    h, lo = max(o, c), min(o, c)
    return Candle("5m", t, t + FIVE, o + 1, h + 1, lo + 1, c + 1, o, h, lo, c)


def trade(ref="a", strategy=EMA_PULLBACK, direction="buy", state=None):
    return NS(reference=ref, open=True, strategy=strategy, direction=direction, fill=D(13000), stop_level=D(12988),
              direct_state=state, opened_at=T, retry_close_at=None)


class Desk:
    """The engine as far as this module sees it, with IG answering `ok`."""

    def __init__(self, *trades, ok=True):
        self.t, self.ok, self.asked = T, ok, []
        self.manager = NS(trades={x.reference: x for x in trades}, close_now=self.close)
        self.failed = []
        self.authority = NS(life=Lifecycle(), trade_failed=lambda *a: self.failed.append(a))
        self._after_bars = lambda: None
        self.m = MovementManagement(self)

    def now(self):
        return self.t

    def close(self, ref, price, why, at):
        self.asked.append((ref, price, why))
        x = self.manager.trades[ref]
        if self.ok:
            x.open = False
        else:
            x.retry_close_at = self.t + timedelta(seconds=30)

    def price(self, p, sec=0, prev=None, levels=None, shared=None):
        self.t = T + timedelta(seconds=sec)
        self.m.tick(tick(p, sec), None if prev is None else D(str(prev)), levels or {}, None, D(1), shared or {}, observe=True)


@pytest.mark.parametrize("k,direction", [(1, "buy"), (-1, "sell")])
@pytest.mark.parametrize("depth,closes", [(4, True), (9, True), (10, False), (12, False)])
def test_ema_pullback_failed_passage_both_ways(k, direction, depth, closes):
    d = Desk(trade(direction=direction))
    level = D(13000 + 5 * k)
    lv = {"R1": level}
    d.price(13000, 0, 13000, lv)
    d.price(level + k * depth, 1, 13000, lv)
    d.m.candle(candle(level + k * 2, level - k), lv, None, D(1))
    d.price(level - k, 2, level, lv)
    assert bool(d.asked) == closes
    if closes:
        assert "failed passage at R1" in d.asked[0][2]
        assert d.failed == [(T + FIVE, "up" if k == 1 else "down", "R1", level + k * depth)]


def test_a_reversing_candle_that_stays_beyond_the_level_closes_nothing():
    d = Desk(trade())
    lv = {"R1": D(13005)}
    d.price(13000, 0, 13000, lv)
    d.price(13009, 1, 13000, lv)
    d.m.candle(candle(13009, 13006), lv, None, D(1))
    d.price(13006, 2, 13009, lv)
    assert d.asked == []


@pytest.mark.parametrize("direction,way,swing,beyond", [("buy", "up", 12995, 12994), ("sell", "down", 13005, 13006)])
def test_ema_pullback_protected_swing_even_when_losing(direction, way, swing, beyond):
    d = Desk(trade(direction=direction))
    shared = {"5m": {"direction": way, "protected": {"price": str(swing)}}}
    d.price(13000, 0, 13000, shared=shared)
    d.m.candle(candle(13000, swing), {}, None, D(1))
    d.price(swing, 1, 13000, shared=shared)
    assert d.asked == []                                    # a close on the swing is not a break
    d.m.candle(candle(swing, beyond), {}, None, D(1))
    d.price(beyond, 2, swing, shared=shared)
    assert "protected M5 swing" in d.asked[0][2]
    assert d.failed == [(T + FIVE, way, f"protected M5 swing {swing}", None)]     # and that movement is stopped for every strategy


def test_hourly_range_destination():
    d = Desk(trade())
    shared = {"1h": {"range": {"lower": "12980", "upper": "13020"}, "status": "range"}}
    d.price(13000, 0, 13000, shared=shared)
    d.price(13019, 1, 13000, shared=shared)
    assert d.asked == []
    d.price(13020, 2, 13019, shared=shared)
    assert d.asked[0][2] == "hourly range destination reached"


def test_a_refused_close_is_tried_again_after_the_wait_and_not_before():
    d = Desk(trade(state={"pending_close": "x"}), ok=False)
    d.price(13000, 0)
    d.price(13000, 10)
    d.price(13000, 29)
    assert len(d.asked) == 1 and d.manager.trades["a"].open
    d.ok = True
    d.price(13000, 30)
    assert len(d.asked) == 2 and not d.manager.trades["a"].open
    d.price(13000, 61)
    assert len(d.asked) == 2


def test_the_state_survives_a_restart():
    one = trade()
    a = Desk(one)
    lv = {"R1": D(13005)}
    shared = {"5m": {"direction": "up", "protected": {"price": "12990"}},
              "1h": {"range": {"lower": "12980", "upper": "13030"}, "status": "range"}}
    a.price(13000, 0, 13000, lv, shared)
    a.price(13009, 1, 13000, lv, shared)
    b = Desk(trade(state=dict(one.direct_state)))
    b.price(13008, 2, 13009, lv, {})
    p = b.m.held["a"]
    assert p.attempts == {"R1": (D(13005), D(4))} and p.protected == D(12990) and p.destination == D(13030)
    b.m.candle(candle(13008, 13004), lv, None, D(1))
    b.price(13004, 3, 13008, lv, {})
    assert "failed passage" in b.asked[0][2]


def test_several_pullback_trades_are_each_managed_on_their_own():
    d = Desk(trade("a"), trade("b", direction="sell"))
    shared = {"5m": {"direction": "up", "protected": {"price": "12995"}}}
    d.price(13000, 0, 13000, shared=shared)
    d.m.candle(candle(13000, 12990), {}, None, D(1))
    d.price(12990, 1, 13000, shared=shared)
    assert [x[0] for x in d.asked] == ["a"]


@pytest.mark.parametrize("direction,way", [("buy", "up"), ("sell", "down")])
def test_p4_closes_slow_grind_only_when_its_own_movement_failed_after_it_opened(direction, way):
    def life(kind, at, d=way):
        x = Lifecycle()
        x.stops[d] = Stop(d, kind, at, D(13000), "its protected swing was broken")
        return x
    after = T + FIVE
    other = "down" if way == "up" else "up"
    assert premise_failed(life(FAILED_MOVEMENT, after), SLOW_GRIND, way, T)
    assert premise_failed(life(FAILED_MOVEMENT, T), SLOW_GRIND, way, T) is None             # before it opened
    assert premise_failed(life(EXHAUSTION, after), SLOW_GRIND, way, T) is None              # exhaustion closes nothing
    assert premise_failed(life(FAILED_MOVEMENT, after, other), SLOW_GRIND, way, T) is None  # the other movement
    for s in (STP_STRUCTURAL, RANGE_TRADE, EMA_PULLBACK):
        assert premise_failed(life(FAILED_MOVEMENT, after), s, way, T) is None              # they have their own exit
    d = Desk(trade(strategy=SLOW_GRIND, direction=direction))
    d.authority.life = life(FAILED_MOVEMENT, after)
    d.m.structure()
    d.price(13000, 301)
    assert "has failed" in d.asked[0][2]
