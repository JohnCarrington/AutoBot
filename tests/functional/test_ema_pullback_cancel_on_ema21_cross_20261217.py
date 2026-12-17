"""Functional tests for EMA_PULLBACK_CANCEL_ON_EMA21_CROSS (owner, 17 December 2026: "cancel immediately upon an
adverse EMA21 crossing"), off if left out of .env.

On: a waiting EMA pullback setup is cancelled as soon as the price trades beyond the 5-minute 21 EMA against it
(below it for a buy, above it for a sell), not at a candle's close. Live (EmaPullback.on_live_price): a price reaching
the entry first marks the setup reached and it opens as before; a price beyond the line first cancels it at once. On
a finished candle (the replay, or a gap in the live prices) a setup not reached live is cancelled when the candle
traded beyond the line unless the candle opened past the entry. A touch candle that itself traded beyond the line
starts no setup. Off: rule 2 on the close, as before.

The made-up buy (tests/technical/test_strategies.py): the 5 candles before the touch have a highest high of 106, so the
entry is 109; the touch candle reaches the 8 EMA 103 and closes 103.5; the 21 EMA is 98 throughout. Made-up candles;
contacts nobody."""

from datetime import timedelta
from decimal import Decimal as D

import pytest

from strategies.common import BUY, SELL
from strategies.ema_pullback.strategy import EmaPullback
from tests.functional.test_ema_pullback_trend_rules import settings as ema_settings
from tests.technical.test_strategies import BEFORE, FAST, SLOW, TOUCH, C, Hourly

SW = "EMA_PULLBACK_CANCEL_ON_EMA21_CROSS"


@pytest.fixture
def ON(tmp_path, pretend_switches):
    return ema_settings(tmp_path, pretend_switches, **{SW: "on"})


@pytest.fixture
def OFF(tmp_path, pretend_switches):
    return ema_settings(tmp_path, pretend_switches, **{SW: "off"})


def feed(p, candles, start=0):
    out = []
    for i, c in enumerate(candles, start):
        out += p.on_candle(c, FAST if i >= 4 else D(90), SLOW)
    return out


def armed(s, hourly=None):
    """The strategy after the touch candle: one buy setup waiting, entry 109."""
    p = EmaPullback(s, hourly or Hourly())
    assert feed(p, BEFORE + [TOUCH]) == []
    (st,) = p.setups
    assert (st.direction, st.entry) == (BUY, D(109))
    return p


WICK = C(6, 103.5, 104, D("97.9"), 103)       # trades to 97.9, below the 21 EMA 98, closes back above it
REACH = C(7, 104, D("109.5"), 103.8, 109)     # reaches the entry 109


def test_the_switch_is_off_if_left_out_of_env(pretend_switches):
    from config.settings_loader import load_settings
    assert load_settings(switches_from=pretend_switches).switches.ema_pullback_cancel_on_ema21_cross is False


def test_off_a_wick_below_the_21_ema_does_not_cancel_as_before(OFF):
    p = armed(OFF)
    xs = feed(p, [WICK, REACH], 6)          # the wick candle is itself a new touch (both setups enter at 109)
    assert [(x.direction, x.entry_price) for x in xs] == [(BUY, D(109))] * 2


def test_on_a_wick_below_the_21_ema_on_a_finished_candle_cancels(ON):
    p = armed(ON)
    assert feed(p, [WICK, REACH], 6) == []
    assert "below the 21 EMA 98.0: cancelled (EMA_PULLBACK_CANCEL_ON_EMA21_CROSS)" in p.notes[-1][2]


def test_on_a_price_exactly_on_the_21_ema_is_not_beyond_it(ON):
    p = armed(ON)
    p.on_live_price(TOUCH.start + timedelta(minutes=6), D(98))
    xs = feed(p, [C(6, 103.5, 104, 98, 103), REACH], 6)   # candle 6 is also a new touch (entry 109)
    assert [x.entry_price for x in xs] == [D(109)] * 2


def test_on_live_a_price_below_the_21_ema_cancels_at_once(ON):
    p = armed(ON)
    p.on_live_price(TOUCH.start + timedelta(minutes=6), D("97.9"))
    assert p.setups == []
    assert "cancelled at once (EMA_PULLBACK_CANCEL_ON_EMA21_CROSS)" in p.notes[-1][2]
    # the price recovers and reaches the entry in the same and the next candle: nothing opens
    p.on_live_price(TOUCH.start + timedelta(minutes=7), D("109.5"))
    assert feed(p, [C(6, 103.5, D("109.5"), D("97.9"), 109), REACH], 6) == []


def test_on_live_the_entry_reached_first_still_opens(ON):
    p = armed(ON)
    p.on_live_price(TOUCH.start + timedelta(minutes=6), D(109))      # the entry first
    p.on_live_price(TOUCH.start + timedelta(minutes=8), D(97))       # then below the 21 EMA
    assert len(p.setups) == 1 and p.setups[0].reached_live
    (x,) = feed(p, [C(6, 103.5, D("109.5"), 97, 100)], 6)
    assert (x.direction, x.entry_price) == (BUY, D(109))


def test_on_a_stored_candle_that_both_reached_the_entry_and_crossed_takes_the_cancel(ON):
    p = armed(ON)
    assert feed(p, [C(6, 103.5, D("109.5"), 97, 100)], 6) == []      # order inside the candle unknown


def test_on_a_stored_candle_that_opened_past_the_entry_enters_at_its_open(ON):
    p = armed(ON)
    (x,) = feed(p, [C(6, D("109.5"), 110, 97, 100)], 6)              # its first price was already past 109
    assert x.entry_price == D("109.5")


def test_on_a_touch_candle_that_traded_below_the_21_ema_starts_no_setup(ON, OFF):
    touch = C(5, 104, 104.5, D("97.9"), 103.5)                          # closes above 98, low below it
    p = EmaPullback(ON, Hourly())
    feed(p, BEFORE + [touch])
    assert p.setups == [] and "cancelled (EMA_PULLBACK_CANCEL_ON_EMA21_CROSS)" in p.notes[-1][2]
    q = EmaPullback(OFF, Hourly())
    feed(q, BEFORE + [touch])
    assert len(q.setups) == 1                                           # off: only the close counts, as before


def test_on_the_expiry_and_the_close_cancel_are_unchanged(ON):
    waits = [C(6 + k, 103.5, 104.4, 103.2, 104) for k in range(3)]
    p = armed(ON)
    assert feed(p, waits + [C(9, 104, 110, 104, 109)], 6) == []      # 20 minutes: expired
    p = armed(ON)
    assert len(feed(p, waits[:2] + [C(8, 104, 110, 104, 109)], 6)) == 1


def test_off_on_live_price_changes_nothing(OFF):
    p = armed(OFF)
    p.on_live_price(TOUCH.start + timedelta(minutes=6), D(90))
    assert len(p.setups) == 1 and not p.setups[0].reached_live


def test_on_the_sell_is_the_mirror_image(ON):
    m = lambda x: 200 - D(str(x))  # noqa: E731
    mir = lambda c, i: C(i, m(c.sell_open), m(c.sell_low), m(c.sell_high), m(c.sell_close))  # noqa: E731
    p = EmaPullback(ON, Hourly(SELL))
    for i, c in enumerate(BEFORE + [TOUCH]):
        p.on_candle(mir(c, i), m(FAST) if i >= 4 else D(110), m(SLOW))
    (st,) = p.setups
    assert (st.direction, st.entry) == (SELL, D(91))
    p.on_live_price(TOUCH.start + timedelta(minutes=6), D(102))      # 21 EMA 102: on it, not above
    assert len(p.setups) == 1
    p.on_live_price(TOUCH.start + timedelta(minutes=7), D("102.1"))  # above it: cancelled at once
    assert p.setups == []


# ---- the live engine: every live price goes to the EMA pullback itself, before the live entry check ----------------

def test_the_engine_gives_each_live_price_to_the_runner_before_the_live_check(pretend_switches, tmp_path, monkeypatch):
    from tests.technical import test_trading as tt
    s = tt.S.__wrapped__(pretend_switches, tmp_path) if hasattr(tt.S, "__wrapped__") else None
    if s is None:
        pytest.skip("the engine test settings fixture cannot be called directly")
    e, ig, tracker, clock, quote = tt.make(s, monkeypatch, tt.C, {})
    order = []
    e.runner.live_price = lambda p, t, price: order.append(("live_price", p.start, t, price))
    real_peek = e.runner.peek
    e.runner.peek = lambda p, levels=None: (order.append(("peek", p.start)), real_peek(p, levels))[1]
    e.start(tt.WED)
    tt.feed(e, clock, tt.C[:2])
    at = tt.C[2].start + timedelta(seconds=7)
    e.on_price(tt.tick(at, 99.25))
    assert order[-2:] == [("live_price", tt.C[2].start, at, D("99.25")), ("peek", tt.C[2].start)]   # the sell price


def test_the_runner_gives_the_live_price_to_the_strategy_itself_only_when_it_looks_at_the_candle(ON):
    from types import SimpleNamespace
    from strategies.replay import StrategyRunner
    seen = []
    r = StrategyRunner.__new__(StrategyRunner)
    r.s = ON
    r.tracker = SimpleNamespace(week_open=TOUCH.start)
    r.week_open, r.week = TOUCH.start, [TOUCH]
    r.pullback = SimpleNamespace(on_live_price=lambda t, price: seen.append((t, price)))
    waiting = {"now": False}
    r.waiting_for_finished_candle = lambda start: waiting["now"]
    forming = C(6, 103, 103, 103, 103)
    r.live_price(forming, forming.start, D(97))
    assert seen == [(forming.start, D(97))]
    waiting["now"] = True                                        # the candle before not taken yet: nothing
    r.live_price(forming, forming.start, D(96))
    r.live_price(TOUCH, TOUCH.start, D(96))                      # a candle already taken: nothing
    assert len(seen) == 1
