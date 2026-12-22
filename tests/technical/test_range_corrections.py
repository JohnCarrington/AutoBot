"""Range trading corrections (owner's approval, 8 December 2026: RT-D1 to RT-D5; design
range_trading_corrections_design_20261208.md). Technical tests on made-up contexts and candles:
  * RT-FAC-7: with no context, UNKNOWN or any regime other than RANGING, the 5-minute state table applies as before
    (RT-1), and continuation strategies keep it in RANGING too;
  * RT-FAC-8: one edge entry per edge test, none after a gap, the band checked at the executable price (a spread can
    take it past the band), the band with and without the edge's reach both ways (RT-2, RT-3);
  * the edge entry opens at its candle's open and is never sent late (trading/engine.py);
  * each switch off: nothing changes (RT-FAC-9 on made-up data; the real candles are in
    tests/functional/test_range_corrections_real_candles.py)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from analyser.journey import ZoneRef
from analyser.regime import CONTINUATION, REJECTION, EdgeEvent, admission, reach_override
from config.settings_loader import load_settings
from strategies.common import (CONTINUATION_STRATEGIES, RANGE_TRADE, REJECTION_STRATEGIES, STP_STRUCTURAL, SWITCH,
                               Candidate, allowed, check, range_admission, range_regime_decides, regime_admission)
from strategies.range_trade.strategy import edge_entry
from tests.technical.test_trade_manager import Over

U = timezone.utc
NEAR = D("3")
T1510 = datetime(2026, 12, 8, 15, 10, tzinfo=U)
T1515 = T1510 + timedelta(minutes=5)


def z(low, high, klass="Major", ref="x"):
    return ZoneRef(D(low), D(high), klass, ref)


def barrier(low, high, klass="Major", ref="x"):
    return SimpleNamespace(low=D(low), high=D(high), klass=klass, reference=ref)


# today's range (8 December 2026 afternoon): the top's zone, the daily pivot zone inside it, the bottom's zone
TOP = z("12999.1", "13010.1", ref="weekly pivot 13000.5")
BOTTOM = z("12972.8", "12981.6", ref="daily S1 12975.3")
PIVOT = barrier("12987.9", "12997.9", ref="daily pivot 12997.9")


def ctx(regime="RANGING", edge=None, barriers=(PIVOT,), candle_utc=T1510):
    reg = SimpleNamespace(regime=regime, direction="none", range_low=D("12977.1"), range_high=D("13010.9"),
                          top_zone=TOP, bottom_zone=BOTTOM, last_edge=edge)
    return SimpleNamespace(regime=reg, barriers=list(barriers), journey=None, points_per_pip=D("1"),
                           candle_utc=candle_utc)


def bottom_rejected(t=T1510, test=3):
    return EdgeEvent("bottom", "rejected", t, D("12983.9"), test, BOTTOM, D("12985.7"))


def top_rejected(t=datetime(2026, 12, 8, 14, 20, tzinfo=U)):
    return EdgeEvent("top", "rejected", t, D("12997.2"), 3, TOP, D("12995.5"))


def top_testing():
    return EdgeEvent("top", "testing", datetime(2026, 12, 8, 14, 15, tzinfo=U), D("12997.2"), 3, TOP)


def candle(start, sell_open, buy_open):
    return SimpleNamespace(start=start, end=start + timedelta(minutes=5), sell_open=D(sell_open),
                           buy_open=D(buy_open))


@pytest.fixture
def S(pretend_switches):
    return load_settings(switches_from=pretend_switches).for_pair("GBPUSD")


def on(S, timing=True, entry=True, reach=True, admission_on=True):
    return Over(S, switches={**{k: True for k in SWITCH.values()}, "regime_admission": admission_on,
                             "range_regime_timing": timing, "edge_entry": entry, "edge_reach": reach})


EMERGING_DOWN = SimpleNamespace(state="emerging trend", direction="down", trend_type=None, since=None)
CONSOLIDATING = SimpleNamespace(state="consolidation", direction="none", trend_type=None, since=None)


# ---- RT-1 (RT-FAC-7) -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", sorted(set(REJECTION_STRATEGIES) - {STP_STRUCTURAL}))
def test_rt1_in_ranging_the_state_table_is_not_applied_to_a_rejection_strategy(S, strategy):
    c = ctx(edge=bottom_rejected())
    assert range_regime_decides(on(S), strategy, c)
    reasons, _ = allowed(on(S), strategy, "buy", D("12985.8"), EMERGING_DOWN, None, None, T1515, c)
    assert not any("analyser's state" in r or "trend's direction" in r for r in reasons), (strategy, reasons)
    assert reasons == [], (strategy, reasons)                         # A-2 admits: inside the band at the bottom


@pytest.mark.parametrize("strategy", sorted(CONTINUATION_STRATEGIES))
def test_rt1_does_not_change_continuation_strategy_admission(S, strategy):
    c = ctx(edge=bottom_rejected())
    assert not range_regime_decides(on(S), strategy, c)
    reasons, _ = allowed(on(S), strategy, "buy", D("12985.8"), CONSOLIDATING, None, None, T1515, c)
    assert reasons == allowed(on(S, False, False, False), strategy, "buy", D("12985.8"), CONSOLIDATING, None, None,
                              T1515, c)[0]                          # exactly as before (the session ones unchecked)
    assert any("moves within the range are not a trend" in r for r in reasons), (strategy, reasons)
    if strategy in ("EMA pullback", "slow grind"):
        assert not any("analyser's state" in r for r in reasons), (strategy, reasons)
    elif strategy != "Asian range breakout":
        assert any("analyser's state is consolidation" in r for r in reasons), (strategy, reasons)


@pytest.mark.parametrize("regime", ["TREND", "EMERGING", "AT BARRIER", "REVERSAL RISK", "CORRECTION", "UNKNOWN"])
def test_rt1_rt_fac7_outside_ranging_ordinary_strategy_admission_applies(S, regime):
    c = ctx(regime=regime, edge=bottom_rejected())
    for strategy in (RANGE_TRADE, "Bollinger bounce 5m", "level reversal"):
        assert not range_regime_decides(on(S), strategy, c)
        with_rt = allowed(on(S), strategy, "buy", D("12985.8"), CONSOLIDATING, None, None, T1515, c)[0]
        without = allowed(on(S, False, False, False), strategy, "buy", D("12985.8"), CONSOLIDATING, None, None, T1515,
                          c)[0]
        assert with_rt == without, (regime, strategy)
        if strategy == RANGE_TRADE:
            assert not any("analyser's state" in r for r in with_rt)
            reasons, _ = allowed(on(S), strategy, "buy", D("12985.8"), CONSOLIDATING, None, None, T1515,
                                 c, validate=contradicted)
            assert any("contradicted by price" in r for r in reasons)
        else:
            assert any("analyser's state is consolidation" in r for r in with_rt)


def test_rt1_rt_fac7_no_context_the_state_table_applies_as_before(S):
    for strategy in REJECTION_STRATEGIES:
        assert not range_regime_decides(on(S), strategy, None)
        assert allowed(on(S), strategy, "buy", D("12985.8"), CONSOLIDATING, None, None, T1515, None)[0] == \
            allowed(on(S, False, False, False), strategy, "buy", D("12985.8"), CONSOLIDATING, None, None, T1515, None)[0]


def contradicted(*args):
    return {"outcome": "contradicted", "basis": "strategy's own movement", "why": "test price evidence"}


def test_rt1_needs_both_switches(S):
    c = ctx(edge=bottom_rejected())
    assert not range_regime_decides(on(S, timing=False), RANGE_TRADE, c)
    assert not range_regime_decides(on(S, admission_on=False), RANGE_TRADE, c)
    reasons, _ = allowed(on(S, timing=False), RANGE_TRADE, "buy", D("12985.8"), EMERGING_DOWN, None, None, T1515,
                         c, validate=contradicted)
    assert len(reasons) == 1 and "contradicted by price" in reasons[0]
    reasons, _ = allowed(on(S), RANGE_TRADE, "buy", D("12985.8"), EMERGING_DOWN, None, None, T1515,
                         c, validate=contradicted)
    assert reasons == []  # confirmed-range branch takes precedence as in the deployed release


def test_rt1_the_idea_records_the_5_minute_state_as_timing(S):
    cand = Candidate(RANGE_TRADE, "buy", T1515, D("12985.8"), ["x"], {})
    idea = check(on(S), "GBPUSD", cand, EMERGING_DOWN, None, None, ctx(edge=bottom_rejected()))
    assert idea.allowed
    assert any("5-minute state emerging trend down: timing only" in st and "RT-1" in st for st in idea.steps)
    idea = check(on(S, timing=False), "GBPUSD", cand, EMERGING_DOWN, None, None, ctx(edge=bottom_rejected()))
    assert not any("RT-1" in st for st in idea.steps)


def test_rt1_the_regime_still_refuses_mid_range_and_chasing(S):
    c = ctx(edge=bottom_rejected())
    reasons, _ = allowed(on(S), RANGE_TRADE, "buy", D("12989.2"), EMERGING_DOWN, None, None, T1515, c)
    assert len(reasons) == 1 and "chasing after the rejection" in reasons[0]       # Tue 09:22 type: inner zone
    reasons, _ = allowed(on(S), RANGE_TRADE, "sell", D("12985.8"), EMERGING_DOWN, None, None, T1515, c)
    assert len(reasons) == 1 and "a sell needs the range's latest edge event at the top" in reasons[0]


# ---- RT-2 (RT-FAC-8) -----------------------------------------------------------------------------------------------

def test_rt2_one_buy_at_the_open_of_the_candle_straight_after_a_bottom_rejection(S):
    (cand,) = edge_entry(on(S), ctx(edge=bottom_rejected()), candle(T1515, "12985.8", "12986.7"))
    assert (cand.strategy, cand.direction, cand.time, cand.entry_price) == (RANGE_TRADE, "buy", T1515, D("12985.8"))
    assert cand.context["executable_price"] == D("12986.7") and cand.context["edge_entry"]
    assert (cand.context["edge"], cand.context["edge_test"]) == ("bottom", 3)
    assert any("executable 12986.7 (offer)" in st for st in cand.steps)


def test_rt2_a_sell_after_a_top_rejection_is_executable_at_the_bid(S):
    t = datetime(2026, 12, 8, 14, 20, tzinfo=U)
    (cand,) = edge_entry(on(S), ctx(edge=top_rejected(t), candle_utc=t), candle(t + timedelta(minutes=5), "12995.6",
                                                                                 "12997.1"))
    assert cand.direction == "sell" and cand.context["executable_price"] == D("12995.6")


def test_rt2_once_per_edge_test_only_the_candle_straight_after(S):
    c = ctx(edge=bottom_rejected(), candle_utc=T1515)                 # the context one candle later: same rejection
    assert edge_entry(on(S), c, candle(T1515 + timedelta(minutes=5), "12984.2", "12985.7")) == []


def test_rt2_none_after_a_gap(S):
    assert edge_entry(on(S), ctx(edge=bottom_rejected()), candle(T1515 + timedelta(minutes=5), "12984.2", "12985.7")) == []


@pytest.mark.parametrize("make", [lambda: ctx(regime="AT BARRIER", edge=bottom_rejected()),
                                  lambda: ctx(regime="EMERGING", edge=bottom_rejected()),
                                  lambda: ctx(edge=EdgeEvent("bottom", "testing", T1510, D("12983.9"), 3, BOTTOM)),
                                  lambda: ctx(edge=None), lambda: None])
def test_rt2_nothing_on_a_test_outside_ranging_or_without_context(S, make):
    assert edge_entry(on(S), make(), candle(T1515, "12985.8", "12986.7")) == []


def test_rt2_needs_its_switch_and_regime_admission(S):
    assert edge_entry(on(S, entry=False), ctx(edge=bottom_rejected()), candle(T1515, "12985.8", "12986.7")) == []
    assert edge_entry(on(S, admission_on=False), ctx(edge=bottom_rejected()), candle(T1515, "12985.8", "12986.7")) == []


def test_rt2_the_band_is_checked_at_the_executable_price(S):
    c = ctx(edge=bottom_rejected())
    (inside,) = edge_entry(on(S), c, candle(T1515, "12985.8", "12986.7"))
    idea = check(on(S), "GBPUSD", inside, EMERGING_DOWN, None, None, c)
    assert idea.allowed and any("an entry below 12987.9" in st for st in idea.steps)
    (spread_out,) = edge_entry(on(S), c, candle(T1515, "12986.9", "12988.4"))   # chart inside, offer past the band
    idea = check(on(S), "GBPUSD", spread_out, EMERGING_DOWN, None, None, c)
    assert not idea.allowed and "the entry 12988.4 is past the band at the bottom" in idea.blocked_by
    assert idea.entry_price == D("12986.9")                          # the idea keeps the chart price (the fill adds it)


def test_rt2_without_rt1_uses_pma_validation(S):
    c = ctx(edge=bottom_rejected())
    (cand,) = edge_entry(on(S, timing=False), c, candle(T1515, "12985.8", "12986.7"))
    idea = check(on(S, timing=False), "GBPUSD", cand, EMERGING_DOWN, None, None, c, validate=contradicted)
    assert not idea.allowed and "contradicted by price" in idea.blocked_by


# ---- RT-3 (RT-FAC-8) -----------------------------------------------------------------------------------------------

def test_rt3_adjacent_inner_zone_the_band_ends_at_the_rejection_line():
    c = ctx(edge=top_rejected())
    assert admission(c, REJECTION, "sell", D("12996.8"), NEAR)[0] is not None               # A-2 alone: refused
    why, read = reach_override(c, REJECTION, "sell", D("12996.8"), NEAR)
    assert why is None and "the band ends at the rejection line 12996.1 (RT-3)" in read
    assert reach_override(c, REJECTION, "sell", D("12996.1"), NEAR)[0] is None               # at the line
    why, _ = reach_override(c, REJECTION, "sell", D("12996.0"), NEAR)
    assert "below the rejection line 12996.1" in why and "chasing after the rejection" in why


def test_rt3_tuesday_07_45_stays_refused():
    c = ctx(edge=EdgeEvent("top", "rejected", datetime(2026, 12, 8, 7, 30, tzinfo=U), D("12998.1"), 2, TOP,
                           D("12994.4")))
    for price in ("12990.8", "12990.1", "12991"):
        why, _ = reach_override(c, REJECTION, "sell", D(price), NEAR)
        assert why is not None and "chasing" in why


def test_rt3_inner_zone_beyond_the_reach_changes_nothing():
    c = ctx(edge=bottom_rejected())                                  # bottom 12981.6 + 3 = 12984.6 < 12987.9
    assert reach_override(c, REJECTION, "buy", D("12986.7"), NEAR) is None
    assert reach_override(c, REJECTION, "buy", D("12989.2"), NEAR) is None                   # Tue 09:22: A-2 decides


def test_rt3_the_buy_mirrors_the_sell():
    near_above = barrier("12983.0", "12990.0")                       # inside the bottom's reach (12984.6)
    c = ctx(edge=bottom_rejected(), barriers=(near_above,))
    assert admission(c, REJECTION, "buy", D("12984.0"), NEAR)[0] is not None
    assert reach_override(c, REJECTION, "buy", D("12984.6"), NEAR)[0] is None
    assert "above the rejection line 12984.6" in reach_override(c, REJECTION, "buy", D("12984.7"), NEAR)[0]


def test_rt3_during_a_test_too():
    c = ctx(edge=top_testing())
    assert reach_override(c, REJECTION, "sell", D("12996.5"), NEAR)[0] is None


@pytest.mark.parametrize("make, group, side", [
    (lambda: ctx(regime="AT BARRIER", edge=top_rejected()), REJECTION, "sell"),         # RT-D3: ranging only
    (lambda: ctx(regime="REVERSAL RISK", edge=top_rejected()), REJECTION, "sell"),
    (lambda: ctx(edge=top_rejected()), CONTINUATION, "sell"),
    (lambda: ctx(edge=top_rejected()), REJECTION, "buy"),                                # the other edge: A-2 decides
    (lambda: ctx(edge=top_rejected(), barriers=()), REJECTION, "sell"),                  # no inner zone: A-2's own
    (lambda: None, REJECTION, "sell")])
def test_rt3_does_not_apply(make, group, side):
    assert reach_override(make(), group, side, D("12996.8"), NEAR) is None


def test_rt3_through_the_admission_path_and_its_switch(S):
    c = ctx(edge=top_rejected())
    assert range_admission(on(S), "range trade", "sell", D("12996.8"), c)[0] is None
    why, _ = range_admission(on(S, reach=False), "range trade", "sell", D("12996.8"), c)
    assert "at or below the inner zone Major 12987.9-12997.9" in why
    assert range_admission(on(S, reach=False), "range trade", "sell", D("12996.8"), c) == \
        range_admission(Over(S, switches={**{k: True for k in SWITCH.values()}, "regime_admission": True}),
                        "range trade", "sell", D("12996.8"), c)


# ---- each switch off: nothing changes (RT-FAC-9, made-up data) ----------------------------------------------------

@pytest.mark.parametrize("strategy", sorted(SWITCH))
@pytest.mark.parametrize("edge", [bottom_rejected(), top_rejected(), top_testing(), None])
def test_rt_fac9_all_three_off_is_phase4_exactly(S, strategy, edge):
    phase4 = Over(S, switches={**{k: True for k in SWITCH.values()}, "regime_admission": True})
    off = on(S, False, False, False)
    for side in ("buy", "sell"):
        for price in ("12985.8", "12996.8", "12990.8"):
            for st in (EMERGING_DOWN, CONSOLIDATING):
                a = allowed(off, strategy, side, D(price), st, None, None, T1515, ctx(edge=edge))
                b = allowed(phase4, strategy, side, D(price), st, None, None, T1515, ctx(edge=edge))
                assert a[0] == b[0]
    cand = Candidate(strategy, "sell", T1515, D("12996.8"), ["x"], {})
    assert check(off, "GBPUSD", cand, EMERGING_DOWN, None, None, ctx(edge=edge)).as_dict() == \
        check(phase4, "GBPUSD", cand, EMERGING_DOWN, None, None, ctx(edge=edge)).as_dict()


# ---- the engine: the edge entry opens at its candle's open, never sent late ----------------------------------------

def engine_settings(pretend_switches, tmp_path):
    """The engine tests' settings (tests/technical/test_trading.py S), the range trade on, paper records in tmp."""
    from tests.technical.test_orders import Over as O
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    return O(s, switches={"range_trade": True, "trading": False}, orders={"folder": tmp_path / "orders"},
             trade_manager={"folder": tmp_path / "tm"}, safety={"folder": tmp_path / "safety"},
             records={"folder": tmp_path / "records"}, trading={"pause_file": tmp_path / "control" / "pause"},
             dashboard={"status_folder": tmp_path / "status"})


def test_an_edge_entry_the_live_prices_did_not_show_is_never_sent_late(pretend_switches, tmp_path, monkeypatch):
    from tests.technical import test_trading as tt
    edge = tt.idea(RANGE_TRADE, tt.C[2].start)
    edge.context.update({"edge_entry": True})
    e, ig, tracker, clock, quote = tt.make(engine_settings(pretend_switches, tmp_path), monkeypatch, tt.C,
                                           {tt.C[2].start: [edge]}, trading_on=True)
    e.start(tt.WED)
    tt.feed(e, clock, tt.C[:4])                                     # only seen when its candle finished
    assert ig.orders_sent() == [] and e.manager.trades == {}
    (d,) = [d for d in tt.decisions(e) if d["kind"] == "not sent late"]
    assert d["strategy"] == RANGE_TRADE and "not sent late" in d["why"]


def test_the_range_trades_own_trigger_is_still_sent_when_its_candle_finishes(pretend_switches, tmp_path, monkeypatch):
    from tests.technical import test_trading as tt
    own = tt.idea(RANGE_TRADE, tt.C[2].start)
    e, ig, tracker, clock, quote = tt.make(engine_settings(pretend_switches, tmp_path), monkeypatch, tt.C,
                                           {tt.C[2].start: [own]}, trading_on=True)
    e.start(tt.WED)
    tt.feed(e, clock, tt.C[:4])
    assert not [d for d in tt.decisions(e) if d["kind"] == "not sent late"]
    assert len(ig.orders_sent()) == 1


# ---- STP structural: no RT intervention (owner, 8 December 2026, P-STP-IND) ---------------------------------------

@pytest.mark.parametrize("edge", [bottom_rejected(), top_rejected(), top_testing(), None])
@pytest.mark.parametrize("regime", ["RANGING", "AT BARRIER", "TREND"])
def test_stp_structural_is_unaffected_by_rt1_rt2_rt3(S, edge, regime):
    c = ctx(regime=regime, edge=edge)
    assert not range_regime_decides(on(S), STP_STRUCTURAL, c)
    for side in ("buy", "sell"):
        for price in ("12985.8", "12996.8", "12990.8", "12989.2"):
            assert range_admission(on(S), STP_STRUCTURAL, side, D(price), c) == \
                regime_admission(on(S), STP_STRUCTURAL, side, D(price), c)
            for st in (EMERGING_DOWN, CONSOLIDATING):
                assert allowed(on(S), STP_STRUCTURAL, side, D(price), st, None, None, T1515, c) [0] == \
                    allowed(on(S, False, False, False), STP_STRUCTURAL, side, D(price), st, None, None, T1515, c)[0]
    cand = Candidate(STP_STRUCTURAL, "sell", T1515, D("12996.8"), ["x"], {})
    assert check(on(S), "GBPUSD", cand, EMERGING_DOWN, None, None, c).as_dict() == \
        check(on(S, False, False, False), "GBPUSD", cand, EMERGING_DOWN, None, None, c).as_dict()
    assert all(x.strategy != STP_STRUCTURAL for x in edge_entry(on(S), c, candle(T1515, "12985.8", "12986.7")))
