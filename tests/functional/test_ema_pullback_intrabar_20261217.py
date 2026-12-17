"""Functional tests for EMA_PULLBACK_INTRABAR (owner, 17 December 2026: design 02f8fc9 approved "with both safeguards"),
off if left out of .env, with and without EMA_PULLBACK_CANCEL_ON_EMA21_CROSS.

The made-up buy (tests/technical/test_strategies.py): the 5 candles before have a highest high of 106, so the entry is
109; the 8 EMA line is 103 and the 21 EMA line 98 once the five candles are taken. Made-up candles and ticks; contacts
nobody."""

from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from strategies.common import BUY, EMA_PULLBACK, SELL, Idea
from strategies.ema_pullback.strategy import EmaPullback
from strategies.ema_pullback.ticks import TickLogSource
from tests.functional.test_ema_pullback_trend_rules import settings as ema_settings
from tests.technical.test_strategies import BEFORE, FAST, SLOW, C, Hourly

T0 = BEFORE[-1].end                       # the forming candle after the five (the touch candle)


@pytest.fixture
def ON(tmp_path, pretend_switches):
    return ema_settings(tmp_path, pretend_switches, EMA_PULLBACK_INTRABAR="on", EMA_PULLBACK_CANCEL_ON_EMA21_CROSS="on")


@pytest.fixture
def CLOSE_ONLY(tmp_path, pretend_switches):
    return ema_settings(tmp_path, pretend_switches, EMA_PULLBACK_INTRABAR="on", EMA_PULLBACK_CANCEL_ON_EMA21_CROSS="off")


def ready(s, hourly=None, live=True):
    """The strategy with the five candles taken (lines: 8 EMA 103, 21 EMA 98), live or in a replay."""
    p = EmaPullback(s, hourly or Hourly())
    for i, c in enumerate(BEFORE):
        assert p.on_candle(c, FAST if i >= 4 else D(90), SLOW) == []
    assert p.setups == [] and (p.prev_fast, p.prev_slow) == (FAST, SLOW)
    p.live = live
    return p


def at(sec):
    return T0 + timedelta(seconds=sec)


def ticks(p, *pts):
    out = []
    for sec, price in pts:
        out += p.on_tick(at(sec), D(str(price)))
    return out


def test_the_switch_is_off_if_left_out_of_env(pretend_switches):
    from config.settings_loader import load_settings
    s = load_settings(switches_from=pretend_switches)
    assert s.switches.ema_pullback_intrabar is False
    assert (s.ema_pullback.intrabar_max_quote_age_seconds, s.ema_pullback.intrabar_max_entry_slippage_pips) == (3, 2)


def test_the_touch_tick_arms_at_once_and_the_touch_candle_itself_can_open(ON):
    p = ready(ON)
    assert ticks(p, (10, 104), (20, "102.9")) == []
    (st,) = p.setups
    assert (st.direction, st.entry, st.armed_at) == (BUY, D(109), at(20))
    (x,) = ticks(p, (200, 109))                                          # still the touch candle (T0 to T0+5 min)
    assert (x.strategy, x.direction, x.entry_price, x.time) == (EMA_PULLBACK, BUY, D(109), at(200))
    assert x.context["intrabar"]["trigger_price"] == "109" and p.setups == []


def test_a_crossing_before_the_entry_cancels_at_once(ON):
    p = ready(ON)
    ticks(p, (20, 103), (40, "97.9"))
    assert p.setups == [] and "cancelled at once" in p.notes[-1][2]
    assert ticks(p, (60, 110), (400, 110)) == []


def test_an_entry_before_a_crossing_opens_and_the_crossing_changes_nothing(ON):
    p = ready(ON)
    ticks(p, (20, 103))
    (x,) = ticks(p, (30, "109.2"), (40, 97))
    assert x.entry_price == D(109) and x.context["intrabar"]["trigger_price"] == "109.2"


def test_a_touch_tick_beyond_the_21_ema_arms_nothing_and_the_candle_has_had_its_touch(ON):
    p = ready(ON)
    ticks(p, (20, "97.5"), (30, 103), (40, 109))
    assert p.setups == [] and "cancelled at once" in p.notes[-1][2]


def test_one_arming_per_candle_per_direction_and_a_new_candle_can_arm_another(ON):
    p = ready(ON)
    ticks(p, (20, 103), (30, 104), (40, "102.5"))
    assert len(p.setups) == 1
    p.on_candle(C(5, 104, 104.5, 102.5, 104), FAST, SLOW)               # lines stay 103 / 98
    ticks(p, (320, 103))                                                 # the next candle
    assert len(p.setups) == 2 and p.setups[1].armed_at == at(320)


def test_expiry_is_20_minutes_from_the_touch_tick(ON):
    p = ready(ON)
    ticks(p, (20, 103))
    assert len(ticks(p, (20 + 1199, 109))) == 1
    p = ready(ON)
    ticks(p, (20, 103))
    assert ticks(p, (20 + 1200, 109)) == [] and "expired" in p.notes[-1][2]


def test_an_unqualified_hourly_trend_arms_nothing(ON):
    p = ready(ON, Hourly(BUY, qualified=False))
    ticks(p, (20, 103))
    assert p.setups == [] and "not qualified" in p.notes[-1][2]


def test_with_the_immediate_cancel_off_a_tick_below_the_21_does_not_cancel_but_a_close_below_does(CLOSE_ONLY):
    p = ready(CLOSE_ONLY)
    ticks(p, (20, 103), (40, 97))
    assert len(p.setups) == 1
    p.on_candle(C(5, 104, 104.5, 97, "97.5"), FAST, D(98))               # closes below the 21 EMA 98
    assert p.setups == [] and "cancelled" in p.notes[-1][2]


def test_live_a_finished_candle_arms_and_sends_nothing(ON):
    p = ready(ON)
    p.last_tick = at(299)
    assert p.on_candle(C(5, 104, D("109.5"), 102.5, 109), FAST, SLOW) == []
    assert p.setups == []


def test_live_a_gap_in_the_prices_cancels_a_setup_if_the_candle_crossed_the_21(ON):
    p = ready(ON)
    p.on_live_tick(at(20), D(103), 120)
    assert len(p.setups) == 1
    p.on_candle(C(5, 104, 104.5, 102.5, 104), FAST, SLOW)
    p.on_live_tick(at(300 + 250), D(104), 120)                           # 9 minutes silent: the 5-10 min candle gapped
    p.on_candle(C(6, 104, 104.5, 97, 104), FAST, SLOW)                   # traded to 97 in the gap
    assert p.setups == [] and "during a gap in the live prices" in p.notes[-1][2]


def test_live_without_a_gap_the_finished_candle_does_not_cancel(ON):
    p = ready(ON)
    for k in range(0, 300, 30):
        p.on_live_tick(at(k), D(103) if k == 30 else D(104), 120)
    assert len(p.setups) == 1
    p.on_candle(C(5, 104, 104.5, 97, 104), FAST, SLOW)                   # a crossing the ticks did not show
    assert len(p.setups) == 1


def test_replay_candle_path_buy_open_low_high_close_opens_in_the_touch_candle(ON):
    p = ready(ON, live=False)
    (x,) = p.on_candle(C(5, 104, D("109.5"), "102.5", 109), FAST, SLOW)
    assert x.entry_price == D(109) and x.context["intrabar"]["live"] is False


def test_replay_candle_path_is_adverse_first_a_low_below_the_21_cancels_before_the_high(ON):
    p = ready(ON, live=False)
    assert p.on_candle(C(5, 104, D("109.5"), "97.9", 109), FAST, SLOW) == []


def test_replay_logged_ticks_are_used_in_their_order(ON):
    p = ready(ON, live=False)
    c = C(5, 104, D("109.5"), 97, 100)
    p.ticks_for = lambda cc: [(at(10), D(103)), (at(20), D("109.5")), (at(30), D(97))]
    (x,) = p.on_candle(c, FAST, SLOW)                                    # the entry came before the crossing
    assert x.entry_price == D(109) and x.context["intrabar"]["live"] is True


def test_start_up_drops_setups_armed_on_the_candle_path(ON):
    p = ready(ON, live=False)
    p.on_candle(C(5, 104, 104.5, "102.5", 104), FAST, SLOW)
    assert len(p.setups) == 1 and not p.setups[0].from_ticks
    assert p.drop_candle_path_setups(at(400)) == 1 and p.setups == []


def test_the_sell_is_the_mirror_image(ON):
    m = lambda x: 200 - D(str(x))  # noqa: E731
    p = EmaPullback(ON, Hourly(SELL))
    for i, c in enumerate(BEFORE):
        p.on_candle(C(i, m(c.sell_open), m(c.sell_low), m(c.sell_high), m(c.sell_close)),
                    m(FAST) if i >= 4 else D(110), m(SLOW))
    p.live = True
    ticks(p, (20, 97))                                                   # at the 8 EMA line 97: armed
    (st,) = p.setups
    assert (st.direction, st.entry) == (SELL, D(91))
    (x,) = ticks(p, (60, "90.9"))
    assert (x.direction, x.entry_price) == (SELL, D(91))
    p2 = EmaPullback(ON, Hourly(SELL))
    for i, c in enumerate(BEFORE):
        p2.on_candle(C(i, m(c.sell_open), m(c.sell_low), m(c.sell_high), m(c.sell_close)),
                     m(FAST) if i >= 4 else D(110), m(SLOW))
    p2.live = True
    ticks(p2, (20, 97), (30, "102.1"))                                    # above the 21 EMA line 102: cancelled
    assert p2.setups == []


def test_off_the_candle_rules_are_unchanged(tmp_path, pretend_switches):
    s = ema_settings(tmp_path, pretend_switches)
    p = EmaPullback(s, Hourly())
    out = []
    for i, c in enumerate(BEFORE + [C(5, 104, 104.5, 102.5, 103.5), C(6, 104, D("109.5"), 103.8, 109)]):
        out += p.on_candle(c, FAST if i >= 4 else D(90), SLOW)
    (x,) = out
    assert x.time == BEFORE[-1].end + timedelta(minutes=5)               # from the candle after the touch, as before


# ---- the tick log source --------------------------------------------------------------------------------------------

def test_tick_log_source_covers_a_candle_only_without_long_gaps(tmp_path):
    from datetime import datetime, timezone
    day = datetime(2026, 12, 15, tzinfo=timezone.utc)
    f = tmp_path / "GBPUSD" / "2026-12-15.csv"
    f.parent.mkdir(parents=True)
    ms = lambda t: int(t.timestamp() * 1000)  # noqa: E731
    c0 = SimpleNamespace(start=day.replace(hour=10), end=day.replace(hour=10, minute=5))
    lines = [f"{ms(c0.start + timedelta(seconds=k))},12700.{k % 10},12701.{k % 10}" for k in range(0, 300, 60)]
    lines += ["garbage"]
    c1 = SimpleNamespace(start=day.replace(hour=11), end=day.replace(hour=11, minute=5))
    lines += [f"{ms(c1.start + timedelta(seconds=k))},12710,12711" for k in (0, 200)]   # a 200 s gap
    f.write_text("\n".join(lines) + "\n")
    src = TickLogSource(tmp_path, "GBPUSD", "sell", 120, today=lambda: day.date() + timedelta(days=1))
    got = src(c0)
    assert [p for _, p in got] == [D("12700.0")] * 5 and got[0][0] == c0.start
    assert src(c1) is None
    assert src(SimpleNamespace(start=day.replace(hour=12), end=day.replace(hour=12, minute=5))) is None


# ---- the engine: tick entries and the two safeguards ------------------------------------------------------------------

@pytest.fixture
def E(pretend_switches, tmp_path, monkeypatch):
    from tests.technical import test_trading as tt
    s = tt.S.__wrapped__(pretend_switches, tmp_path)
    s.switches = SimpleNamespace(**(vars(s.switches) | {"ema_pullback_intrabar": True}))
    e, ig, tracker, clock, quote = tt.make(s, monkeypatch, tt.C, {}, trading_on=True)
    e.start(tt.WED)
    tt.feed(e, clock, tt.C[:2])
    return e, ig, clock, tt


def tick_idea(direction=BUY, price="100.0", allowed=True, at_=None):
    return Idea("GBPUSD", EMA_PULLBACK, direction, at_, D(price), "trend", "up", None, "buy side", ["made up"],
                allowed, "" if allowed else "made up block", {})


def send(E, trigger, age=0.2, direction=BUY, entry="100.0", allowed=True):
    e, ig, clock, tt = E
    t = tt.C[2].start + timedelta(seconds=30)
    clock["t"] = t + timedelta(seconds=age)
    tk = tt.tick(t, trigger)
    e.runner.pullback_tick = lambda tick: [(tick_idea(direction, entry, allowed, t), tick)]
    e.on_tick(tk)
    return e, ig


def decisions(e, kind):
    import json
    rows = []
    for f in (e.s.records.folder).rglob("decisions.jsonl"):
        rows += [json.loads(x) for x in f.read_text().splitlines()]
    return [r for r in rows if r.get("kind") == kind]


def test_engine_a_tick_entry_is_sent_on_the_tick(E):
    e, ig = send(E, "100.4")
    (o,) = ig.orders_sent()
    assert o[3]["direction"] == "BUY"


def test_engine_a_tick_over_3_seconds_old_is_refused(E):
    e, ig = send(E, "100.4", age=3.2)
    assert ig.orders_sent() == []
    (r,) = decisions(e, "EMA pullback refused")
    assert "3.2 s old" in r["why"]


def test_engine_a_tick_exactly_3_seconds_old_is_sent(E):
    e, ig = send(E, "100.4", age=3.0)
    assert len(ig.orders_sent()) == 1


def test_engine_a_tick_over_2_pips_beyond_the_entry_is_refused(E):
    e, ig = send(E, "102.1")
    assert ig.orders_sent() == []
    (r,) = decisions(e, "EMA pullback refused")
    assert "2.1 pips beyond the entry" in r["why"]


def test_engine_a_sell_slippage_is_measured_downwards(E):
    e, ig = send(E, "97.9", direction=SELL)
    assert ig.orders_sent() == [] and decisions(e, "EMA pullback refused")


def test_engine_a_blocked_idea_is_recorded_and_not_sent(E):
    e, ig = send(E, "100.4", allowed=False)
    assert ig.orders_sent() == []
    assert [r for r in decisions(e, "idea") if r.get("tick")]


def test_engine_one_try_per_direction_per_candle(E):
    e, ig = send(E, "100.4")
    e, ig = send(E, "100.4")
    assert len(ig.orders_sent()) == 1 and decisions(e, "idea not sent again")


def test_engine_with_the_switch_off_ticks_do_not_reach_the_pullback(pretend_switches, tmp_path, monkeypatch):
    from tests.technical import test_trading as tt
    s = tt.S.__wrapped__(pretend_switches, tmp_path)
    e, ig, tracker, clock, quote = tt.make(s, monkeypatch, tt.C, {}, trading_on=True)
    e.start(tt.WED)
    tt.feed(e, clock, tt.C[:2])
    called = []
    e.runner.pullback_tick = lambda tick: called.append(tick) or []
    e.on_tick(tt.tick(tt.C[2].start + timedelta(seconds=5), 100))
    assert called == []
