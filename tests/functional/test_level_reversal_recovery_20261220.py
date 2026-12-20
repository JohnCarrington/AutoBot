"""The level reversal's recovery (owner, 20 December 2026), four switches, each off if left out:

  LEVEL_REVERSAL_HOURLY_STRUCTURE
    L1(a) "Remove the Market Analyser state-table restriction entirely for Level Reversal": the analyser's 5-minute
          state table is not applied to the level reversal in any regime; the regime's admission (A-2, A-3, B, X-1,
          RT-3) and C still run after it; RT-1 keeps its place in RANGING.
    L2(a) "Use hourly structural direction for the counter-trend assessment. During a correction, reference the
          established trend being corrected.": rule 3's "against the trend" for the level reversal from the hourly
          layer; the MACD tiring test unchanged; every other strategy unchanged.
  LEVEL_REVERSAL_SIDE_CHECK
          "Restore the previously approved approach-direction check from commit 51e1960": the tests of 51e1960.
  LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE
          "Level Reversal must recognise valid rejections at its own significant levels inside an hourly range":
          in RANGING, A-2's "needs the range's latest edge event" refusal is replaced, for the level reversal only, by
          the plain A-2 band from its own level's zone; refusals carry the limit C keeps.
  LEVEL_REVERSAL_OWN_LEVEL_REACH (not yet approved: "Not approving RT-3 parity yet. Put it on its own switch")
          only with OWN_LEVEL_IN_RANGE: RT-3's reach rule for the own level's zone. Alone: no effect.

With every switch off: exactly as e6e8fad. B (18 Dec 06:10) and C (18 Dec 08:00 at 12800.6) still refuse with the
switches on, on the real candles. Ideas only; never contacts the broker."""

import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from analyser.journey import ARRIVED
from analyser.regime import Refusal
from config.settings_loader import load_settings
from rejection.watch import Setup
from strategies import entry_filters as ef
from strategies.common import (BOLLINGER_BOUNCE, BUY, LEVEL_REVERSAL, RANGE_TRADE, SELL, SESSION_SWEEP, Candidate,
                               Idea, check, level_reversal_hourly_movement, range_admission, range_regime_decides)
from strategies.level_reversal.chase import ChaseLimits
from strategies.level_reversal.strategy import LevelReversal
from tests.functional.test_counter_trend_tiring import AT, GROWING_DOWN, store_of
from tests.technical.test_regime_management import B, Z, ctx, edge, journey, ranging, regime
from tests.technical.test_strategies import LR0, C
from tests.technical.test_trade_manager import Over

UTC = timezone.utc
LR3 = ("level_reversal_hourly_structure", "level_reversal_side_check", "level_reversal_own_level_in_range")
REACH = "level_reversal_own_level_reach"
MINE = LR3 + (REACH,)
T0 = datetime(2026, 12, 8, 7, 40, tzinfo=UTC)
NO_EDGE = "needs the range's latest edge event at the top"


@pytest.fixture
def S(pretend_switches):
    return load_settings(switches_from=pretend_switches).for_pair("GBPUSD")


def sw(S, **on):
    """The programme as in production (regime admission, exhaustion, RT-1, RT-3, B, C on) and the new switches as
    given (off unless named)."""
    base = {"regime_admission": True, "regime_exhaustion": True, "regime_management": True, "edge_reach": True,
            "range_regime_timing": True, "trend_strategies_independent": True, "rejection_arrived_refusal": True,
            "level_reversal_chase_limit_kept": True}
    return Over(S, switches=base | {k: on.get(k, False) for k in MINE})


def ALL(S, reach=False):
    """The three level reversal switches on; REACH as given."""
    return sw(S, **{k: True for k in LR3}, **{REACH: reach})


def state(name="trend", direction="down"):
    return SimpleNamespace(state=name, direction=direction, trend_type=None, since=None)


def lr(price, direction=SELL, level="12992", t=T0, pierce=None, strategy=LEVEL_REVERSAL):
    pierce = pierce or t - timedelta(minutes=15)
    return Candidate(strategy, direction, t, D(price), ["made-up"],
                     context={"level": D(level), "pierce_utc": pierce.strftime("%Y-%m-%dT%H:%M:%SZ")})


def idea_of(s, c, cx, st=None):
    return check(s, "GBPUSD", c, st or state(), D("12990"), D("12990"), cx)


# ---- the switches ----------------------------------------------------------------------------------------------------

def test_each_switch_is_off_if_left_out_and_reads_on(pretend_switches, tmp_path):
    base = load_settings(switches_from=pretend_switches)
    assert not any(getattr(base.switches, k) for k in MINE)
    p = tmp_path / "on.env"
    p.write_text(pretend_switches.read_text() + "".join(f"{k.upper()}=on\n" for k in MINE))
    on = load_settings(switches_from=p)
    assert all(getattr(on.switches, k) for k in MINE)


# ---- L1: no state table --------------------------------------------------------------------------------------------

def trend_up():
    c = ctx(regime("TREND", "up"), journey(dest=Z("13010", "13020")))
    c.h4_journey = None
    return c


def test_off_a_5_minute_consolidation_refuses_the_level_reversal_outside_ranging_as_before(S):
    i = idea_of(sw(S), lr("12990", BUY), trend_up(), state("consolidation", "none"))
    assert not i.allowed and "the analyser's state is consolidation, which does not allow level reversal" in i.blocked_by
    assert not any("LEVEL_REVERSAL_HOURLY_STRUCTURE" in x for x in i.steps)
    assert "hourly_movement" not in i.context


@pytest.mark.parametrize("name", ["consolidation", "trend", "emerging trend", "possible reversal"])
def test_l1_on_no_5_minute_state_refuses_the_level_reversal(S, name):
    i = idea_of(sw(S, level_reversal_hourly_structure=True), lr("12990", BUY), trend_up(), state(name, "down"))
    assert i.allowed, i.blocked_by
    assert any("the analyser's state table is not applied to level reversal" in x for x in i.steps)


def at_barrier():
    c = ctx(regime("AT BARRIER", "up"), journey(direction="up", status=ARRIVED, dest=Z("13010", "13020"), at=True),
            barriers=[B("12985", "12992")])
    c.h4_journey = None
    return c


def test_l1_on_the_regime_still_decides_b_refuses_a_consolidation_with_the_journey_at_barrier(S):
    """Synthetic: 5-minute consolidation, AT BARRIER up, a level reversal BUY with the journey: refused by B, not by the
    state table (range_admission is not skipped)."""
    s = sw(S, level_reversal_hourly_structure=True)
    i = idea_of(s, lr("13008", BUY, level="13000"), at_barrier(), state("consolidation", "none"))
    assert not i.allowed and "REJECTION_ARRIVED_REFUSAL" in i.blocked_by
    assert "the analyser's state is" not in i.blocked_by
    off = idea_of(sw(S), lr("13008", BUY, level="13000"), at_barrier(), state("consolidation", "none"))
    assert "the analyser's state is consolidation" in off.blocked_by and "REJECTION_ARRIVED_REFUSAL" in off.blocked_by


def test_l1_on_the_a3_band_still_applies(S):
    s = sw(S, level_reversal_hourly_structure=True)
    i = idea_of(s, lr("12990", SELL, level="13010"), at_barrier(), state("consolidation", "none"))
    assert not i.allowed and "chasing after the rejection" in i.blocked_by       # past A-3's band (12992)


def test_l1_other_strategies_keep_the_state_table(S):
    for strategy in (RANGE_TRADE, BOLLINGER_BOUNCE, SESSION_SWEEP):
        i = idea_of(ALL(S, True), lr("12990", BUY, strategy=strategy), trend_up(), state("consolidation", "none"))
        j = idea_of(sw(S), lr("12990", BUY, strategy=strategy), trend_up(), state("consolidation", "none"))
        assert (i.allowed, i.blocked_by, i.steps, i.context) == (j.allowed, j.blocked_by, j.steps, j.context)


def test_rt1_keeps_its_place_with_every_switch_on(S):
    s = ALL(S, True)
    c = ctx(ranging(last_edge=edge("top", "rejected", T0 - timedelta(minutes=10))), barriers=[])
    c.h4_journey = None
    assert range_regime_decides(s, LEVEL_REVERSAL, c)
    i = idea_of(s, lr("13002", SELL, level="13000"), c, state("consolidation", "none"))
    assert any("(RT-1, RANGE_REGIME_TIMING)" in x for x in i.steps)


# ---- L2: rule 3 from the hourly structure -----------------------------------------------------------------------------

def hourly(st, direction, trend=None, since=None):
    return SimpleNamespace(state=st, direction=direction, trend=trend, since_utc=since)


@pytest.mark.parametrize("h, moving", [
    (hourly("established up trend", "up"), "up"),
    (hourly("established down trend", "down"), "down"),
    (hourly("temporary correction", "up", trend="down"), "down"),       # the trend being corrected, not the correction
    (hourly("temporary correction", "down", trend="up"), "up"),
    (hourly("emerging trend", "down"), "down"),
    (hourly("developing reversal", "up", trend="down"), "up"),
    (hourly("ranging", "none"), None),
    (hourly("not enough structure", "none"), None),
    (None, None)])
def test_l2_the_mapping(h, moving):
    assert level_reversal_hourly_movement(h) == moving


def rule3_settings(tmp_path, pretend_switches, on):
    from tests.functional.test_counter_trend_tiring import settings
    s = settings(tmp_path, pretend_switches)
    return Over(s, switches={"level_reversal_hourly_structure": on})


def r3_idea(strategy=LEVEL_REVERSAL, direction=BUY, st="trend", sd="down", hm=None):
    i = Idea("GBPUSD", strategy, direction, AT, D("13000"), st, sd, "slow grind", "sell side", [])
    if hm is not None:
        i.context["hourly_movement"] = hm
    return i


def hm(st, direction, trend=None):
    return {"state": st, "direction": direction, "trend": trend, "since_utc": None,
            "moving": level_reversal_hourly_movement(hourly(st, direction, trend))}


@pytest.fixture
def GROWING(tmp_path):
    return store_of(tmp_path, GROWING_DOWN, "growing")       # hourly histogram below zero and growing: not tiring


def test_l2_off_rule_3_reads_the_5_minute_state_as_before(tmp_path, pretend_switches, GROWING):
    s = rule3_settings(tmp_path, pretend_switches, False)
    v = ef.check(s, GROWING, r3_idea(hm=hm("ranging", "none")))
    assert not v.allowed and v.rule == ef.COUNTER_TREND_TIRING and v.details["analyser_state"] == "trend"
    assert "trend_from" not in v.details


def test_l2_on_an_established_down_trend_refuses_a_buy_when_not_tiring(tmp_path, pretend_switches, GROWING):
    s = rule3_settings(tmp_path, pretend_switches, True)
    v = ef.check(s, GROWING, r3_idea(st="consolidation", sd="none", hm=hm("established down trend", "down")))
    assert not v.allowed and v.rule == ef.COUNTER_TREND_TIRING
    assert v.details["trend_from"].startswith("hourly structure") and v.details["analyser_direction"] == "down"
    assert "hourly established down trend" in v.why


def test_l2_on_a_temporary_correction_uses_the_trend_being_corrected(tmp_path, pretend_switches, GROWING):
    s = rule3_settings(tmp_path, pretend_switches, True)
    up_correction_of_down = hm("temporary correction", "up", trend="down")
    v = ef.check(s, GROWING, r3_idea(direction=BUY, st="trend", sd="up", hm=up_correction_of_down))
    assert not v.allowed and "correcting the down trend" in v.why          # a buy against the corrected down trend
    v = ef.check(s, GROWING, r3_idea(direction=SELL, st="trend", sd="up", hm=up_correction_of_down))
    assert v.allowed and any("not against it (LEVEL_REVERSAL_HOURLY_STRUCTURE)" in x for x in v.checked)


@pytest.mark.parametrize("st", ["emerging trend", "developing reversal"])
def test_l2_on_emerging_trend_and_developing_reversal_use_their_direction(tmp_path, pretend_switches, GROWING, st):
    s = rule3_settings(tmp_path, pretend_switches, True)
    v = ef.check(s, GROWING, r3_idea(st="possible reversal", sd="up", hm=hm(st, "down", "up")))
    assert not v.allowed and v.rule == ef.COUNTER_TREND_TIRING


@pytest.mark.parametrize("h", [hm("ranging", "none"), hm("not enough structure", "none"),
                               {"state": None, "direction": None, "trend": None, "since_utc": None, "moving": None},
                               None])
def test_l2_on_ranging_not_enough_structure_or_no_context_rule_3_does_not_apply(tmp_path, pretend_switches, GROWING, h):
    s = rule3_settings(tmp_path, pretend_switches, True)
    v = ef.check(s, GROWING, r3_idea(st="trend", sd="down", hm=h))      # the 5-minute trend down is not read
    assert v.allowed and any("rule 3 does not apply (LEVEL_REVERSAL_HOURLY_STRUCTURE)" in x for x in v.checked)


@pytest.mark.parametrize("strategy", [BOLLINGER_BOUNCE, SESSION_SWEEP])
def test_l2_on_other_strategies_keep_the_5_minute_state(tmp_path, pretend_switches, GROWING, strategy):
    on, off = rule3_settings(tmp_path, pretend_switches, True), rule3_settings(tmp_path, pretend_switches, False)
    a = ef.check(on, GROWING, r3_idea(strategy=strategy, hm=hm("ranging", "none")))
    b = ef.check(off, GROWING, r3_idea(strategy=strategy, hm=hm("ranging", "none")))
    assert not a.allowed and (a.allowed, a.rule, a.why, a.details, a.checked) == (b.allowed, b.rule, b.why, b.details,
                                                                                  b.checked)


def test_l2_check_records_what_rule_3_reads(S):
    c = trend_up()
    c.hourly = hourly("temporary correction", "up", trend="down", since=T0 - timedelta(hours=3))
    i = idea_of(sw(S, level_reversal_hourly_structure=True), lr("12990", BUY), c)
    assert i.context["hourly_movement"] == {"state": "temporary correction", "direction": "up", "trend": "down",
                                            "since_utc": "2026-12-08T04:40:00Z", "moving": "down"}


# ---- the side check (51e1960) -----------------------------------------------------------------------------------------

def lr_setup(pierced, highs, direction=SELL, opened=None):
    """51e1960's helper: the pierce candle opens at `opened`; by default 1 below the lowest level (and the high) for a
    sell (price rising into the levels), 1 above the highest (and the low) for a buy, so the side check passes."""
    prices = [p for _, p in pierced]
    if direction == SELL:
        h = highs[0]
        o = min(min(prices), h) - 1 if opened is None else opened
        cs = [C(1 + k, h - 1, h, h - 3, h - 2) for k, h in enumerate(highs)]
        cs[0] = C(1, o, max(h, o), min(h - 3, o), h - 2)
        price = D(96)
    else:
        lo = highs[0]
        o = max(max(prices), lo) + 1 if opened is None else opened
        cs = [C(1 + k, l + 1, l + 3, l, l + 2) for k, l in enumerate(highs)]
        cs[0] = C(1, o, max(lo + 3, o), min(lo, o), lo + 2)
        price = D(104)
    trig = C(1 + len(highs), 97, 97, 95, 95.5) if direction == SELL else C(1 + len(highs), 103, 105, 103, 104.5)
    st = Setup(1, "bounce", direction, cs[0], [{"what": w, "price": D(str(p)), "how": "through"} for w, p in pierced])
    st.reversal, st.confirmation = cs[1], cs[-1]
    ev = SimpleNamespace(setup=1, version="bounce", kind="trigger", direction=direction, time=trig.start, price=price,
                         describe=lambda: "made-up trigger")
    return SimpleNamespace(setups=[st], events=[ev]), [ev], [LR0] + cs + [trig]


def run_lr(s, watcher, events, candles):
    g, out = LevelReversal(s), []
    for c in candles:
        out += g.on_candle(c, watcher, events if c is candles[-1] else [])
    return out


@pytest.fixture
def SC(S):
    return Over(S, switches={"level_reversal_side_check": True})


def test_side_check_off_the_wrong_side_still_counts_as_before(S):
    w, ev, cs = lr_setup([("R2", 100)], [104, 103, 102], opened=101)
    (x,) = run_lr(S, w, ev, cs)
    assert not any("the piercing candle opened" in s for s in x.steps)


def test_level_reversal_side_check_sell_only_when_price_rose_into_the_level(SC):
    """Owner's rule (October; built 16 November 2026): rising into a level, only a sell."""
    w, ev, cs = lr_setup([("R2", 100)], [104, 103, 102], opened=99)            # opened below: rose into it
    (x,) = run_lr(SC, w, ev, cs)
    assert "the piercing candle opened at 99, below it: price rose into it" in x.steps[-3]
    w, ev, cs = lr_setup([("R2", 100)], [104, 103, 102], opened=101)           # opened above: fell into it
    assert run_lr(SC, w, ev, cs) == []


def test_level_reversal_side_check_buy_only_when_price_fell_into_the_level(SC):
    w, ev, cs = lr_setup([("S2", 100)], [96, 97, 98], direction=BUY, opened=101)   # opened above: fell into it
    (x,) = run_lr(SC, w, ev, cs)
    assert "the piercing candle opened at 101, above it: price fell into it" in x.steps[-3]
    w, ev, cs = lr_setup([("S2", 100)], [96, 97, 98], direction=BUY, opened=99)    # opened below: rose into it
    assert run_lr(SC, w, ev, cs) == []


def test_level_reversal_side_check_opening_on_the_level_counts_both_ways(SC):
    """Owner, 16 November 2026: a candle opening exactly on the level counts both ways."""
    w, ev, cs = lr_setup([("R2", 100)], [104, 103, 102], opened=100)
    (x,) = run_lr(SC, w, ev, cs)
    assert "opened at 100, on the level" in x.steps[-3]
    w, ev, cs = lr_setup([("S2", 100)], [96, 97, 98], direction=BUY, opened=100)
    assert len(run_lr(SC, w, ev, cs)) == 1


def test_level_reversal_side_check_per_level(SC):
    """Each level is checked on its own: the wrong-side level is skipped, a right-side one can still count."""
    w, ev, cs = lr_setup([("R2", 98), ("round_number", 200)], [201, 200, 199], opened=199)   # above R2, below the 00
    (x,) = run_lr(SC, w, ev, cs)
    assert x.context["level"] == D(200)


def test_level_reversal_side_check_16_november_2026(SC):
    """The 16 Nov 06:35 sell: the piercing candle opened at 13202.5, above the 00 at 13200, as price fell into it; it is
    no longer a sell. The buy off the same levels still counts."""
    w, ev, cs = lr_setup([("round_number", 13200)], [13203, 13202.5, 13201.9], opened=13202.5)
    assert run_lr(SC, w, ev, cs) == []
    w, ev, cs = lr_setup([("S2", 13196.3), ("round_number", 13200)], [13195.6, 13195.9, 13200.5],
                         direction=BUY, opened=13198.8)
    (x,) = run_lr(SC, w, ev, cs)
    assert x.context["level_name"].startswith("S2")


def test_the_level_set_is_s2_r2_and_00(S):
    assert set(S.level_reversal.level_types) == {"S2", "R2", "round_number"}
    assert S.level_reversal.round_numbers_every_pips == 100
    assert not hasattr(S.level_reversal, "allowance_pips_pivot")                    # withdrawn 15 Nov (b5ca37a)
    assert not hasattr(S.level_reversal, "max_open_trades")


# ---- LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE and LEVEL_REVERSAL_OWN_LEVEL_REACH ------------------------------------------------

def in_range(barriers, last="bottom", **kw):
    """RANGING 12975-13007, top zone 12999-13010, bottom zone 12972-12980 (points_per_pip 1: prices are pips)."""
    c = ctx(ranging(last_edge=edge(last, "testing", T0 - timedelta(minutes=10)) if last else None, **kw),
            barriers=barriers)
    c.h4_journey = None
    c.hourly = None
    return c


S2_ZONE, INNER = B("12991", "12993", "Moderate"), B("12983", "12985", "Moderate")
NEAR_INNER = B("12986", "12989", "Moderate")             # within the reach: rejection line 12991 - 3 = 12988


def test_own_level_off_the_edge_event_refusal_is_unchanged_and_c_keeps_nothing(S):
    c = in_range([S2_ZONE, INNER])
    why, _ = range_admission(sw(S), LEVEL_REVERSAL, SELL, D("12988"), c, D("12992"))
    assert NO_EDGE in why and getattr(why, "limit", None) is None
    chase = ChaseLimits(sw(S))
    cand = lr("12984")
    chase.note(cand, idea_of(sw(S), cand, c), c)
    assert chase.kept == []


def test_own_level_an_s2_sell_inside_the_range_is_admitted_in_the_band_and_refused_past_the_inner_zone(S):
    s, c = ALL(S), in_range([S2_ZONE, INNER])
    why, read = range_admission(s, LEVEL_REVERSAL, SELL, D("12988"), c, D("12992"))
    assert why is None and "own level 12992 in Moderate 12991-12993" in read and "the inner zone Moderate 12983-12985" in read
    why, _ = range_admission(s, LEVEL_REVERSAL, SELL, D("12984"), c, D("12992"))
    assert isinstance(why, Refusal) and why.limit == D("12985") and "chasing after the rejection" in why
    i = idea_of(s, lr("12988"), c)
    assert i.allowed, i.blocked_by
    # the buy mirror at a level near the bottom with the latest edge event at the top
    c2 = in_range([B("12986", "12988", "Moderate"), B("12993", "12995", "Moderate")], last="top")
    assert range_admission(s, LEVEL_REVERSAL, BUY, D("12990"), c2, D("12987"))[0] is None
    why, _ = range_admission(s, LEVEL_REVERSAL, BUY, D("12994"), c2, D("12987"))
    assert why.limit == D("12993")


def test_own_level_c_keeps_that_limit_through_note_for_the_same_rejection(S):
    s, c = ALL(S), in_range([S2_ZONE, INNER])
    chase = ChaseLimits(s)
    first = lr("12984")
    i1 = chase.apply(first, idea_of(s, first, c))
    chase.note(first, i1, c)
    assert not i1.allowed and [k.limit for k in chase.kept] == [D("12985")]
    later = lr("12984.5", t=T0 + timedelta(minutes=20), pierce=T0 - timedelta(minutes=10))   # the same rejection
    i2 = chase.apply(later, idea_of(s, later, trend_up()))                         # the regime changed: TREND admits
    assert not i2.allowed and "LEVEL_REVERSAL_CHASE_LIMIT_KEPT" in i2.blocked_by and "12985" in i2.blocked_by


def test_own_level_no_inner_zone_up_to_the_far_edge_zone_and_with_no_far_zone_the_range_boundary(S):
    s = ALL(S)
    c = in_range([S2_ZONE])
    assert range_admission(s, LEVEL_REVERSAL, SELL, D("12981"), c, D("12992"))[0] is None
    why, _ = range_admission(s, LEVEL_REVERSAL, SELL, D("12979"), c, D("12992"))
    assert why.limit == D("12980") and "the bottom edge zone Major 12972-12980 (r), its near side" in why
    c = ctx(regime("RANGING", last_edge=edge("bottom", "testing", T0 - timedelta(minutes=10))), barriers=[S2_ZONE])
    c.h4_journey, c.hourly = None, None
    assert c.regime.bottom_zone is None                                            # far = None
    assert range_admission(s, LEVEL_REVERSAL, SELL, D("12976"), c, D("12992"))[0] is None
    why, _ = range_admission(s, LEVEL_REVERSAL, SELL, D("12974"), c, D("12992"))
    assert why.limit == D("12975") and "hourly range boundary 12975" in why


def test_own_level_in_or_beyond_the_far_edge_zone_is_refused_at_once(S):
    s, c = ALL(S), in_range([])
    why, _ = range_admission(s, LEVEL_REVERSAL, SELL, D("12979"), c, D("12978"))
    assert why.limit == D("12980") and "in or beyond the bottom edge zone" in why


def test_reach_alone_has_no_effect(S):
    """(1) REACH on, OWN_LEVEL_IN_RANGE off: identical to e6e8fad."""
    reach_only = sw(S, level_reversal_own_level_reach=True)
    for c in (in_range([S2_ZONE, NEAR_INNER]), in_range([S2_ZONE, NEAR_INNER], last="top"), in_range([], last=None)):
        for d, p in ((SELL, "12988"), (SELL, "12987.5"), (BUY, "12978"), (BUY, "12990")):
            a = range_admission(reach_only, LEVEL_REVERSAL, d, D(p), c, D("12992"))
            b = range_admission(sw(S), LEVEL_REVERSAL, d, D(p), c, D("12992"))
            assert (a, getattr(a[0], "limit", None)) == (b, getattr(b[0], "limit", None))
            i, j = idea_of(reach_only, lr(p, d), c), idea_of(sw(S), lr(p, d), c)
            assert (i.allowed, i.blocked_by, i.steps) == (j.allowed, j.blocked_by, j.steps)


def test_own_level_without_reach_an_inner_zone_within_the_reach_refuses_at_its_near_side_and_c_keeps_it(S):
    """(2) OWN_LEVEL on, REACH off: the plain band; refused as chasing at the inner zone's near side (12989)."""
    s, c = ALL(S, reach=False), in_range([S2_ZONE, NEAR_INNER])
    why, read = range_admission(s, LEVEL_REVERSAL, SELL, D("12988"), c, D("12992"))
    assert isinstance(why, Refusal) and why.limit == D("12989") and "chasing after the rejection" in why
    assert "RT-3" not in read
    assert range_admission(s, LEVEL_REVERSAL, SELL, D("12989.5"), c, D("12992"))[0] is None
    chase = ChaseLimits(s)
    cand = lr("12988")
    chase.note(cand, chase.apply(cand, idea_of(s, cand, c)), c)
    assert [k.limit for k in chase.kept] == [D("12989")]


def test_own_level_with_reach_the_band_ends_at_the_rejection_line_and_c_keeps_it(S):
    """(3) Both on: admitted up to the rejection line 12988; past it refused with the line as its limit, kept by C."""
    s, c = ALL(S, reach=True), in_range([S2_ZONE, NEAR_INNER])
    why, read = range_admission(s, LEVEL_REVERSAL, SELL, D("12988"), c, D("12992"))
    assert why is None and "(RT-3)" in read
    why, _ = range_admission(s, LEVEL_REVERSAL, SELL, D("12987.5"), c, D("12992"))
    assert isinstance(why, Refusal) and why.limit == D("12988") and "RT-3" in why
    chase = ChaseLimits(s)
    cand = lr("12987.5")
    chase.note(cand, chase.apply(cand, idea_of(s, cand, c)), c)
    assert [k.limit for k in chase.kept] == [D("12988")]
    no_edge_reach = Over(s, switches={"edge_reach": False})                   # RT-3 itself off: the plain band
    assert range_admission(no_edge_reach, LEVEL_REVERSAL, SELL, D("12988"), c, D("12992"))[0].limit == D("12989")


@pytest.mark.parametrize("reach", [False, True])
def test_own_level_with_the_edge_event_at_its_boundary_a2_and_rt3_are_unchanged(S, reach):
    c = in_range([S2_ZONE, INNER, B("13002", "13004", "Moderate")], last="top")
    for price in ("13004", "12998", "12990", "12984"):
        a = range_admission(ALL(S, reach), LEVEL_REVERSAL, SELL, D(price), c, D("12992"))
        b = range_admission(sw(S), LEVEL_REVERSAL, SELL, D(price), c, D("12992"))
        assert (a, getattr(a[0], "limit", None)) == (b, getattr(b[0], "limit", None))


@pytest.mark.parametrize("strategy", [RANGE_TRADE, BOLLINGER_BOUNCE, SESSION_SWEEP])
def test_own_level_other_strategies_are_byte_identical(S, strategy):
    for c in (in_range([S2_ZONE, INNER]), in_range([S2_ZONE, NEAR_INNER], last="top"), in_range([], last=None)):
        for d, p in ((SELL, "12988"), (SELL, "12984"), (BUY, "12978"), (BUY, "12990")):
            a = range_admission(ALL(S, True), strategy, d, D(p), c, D("12992"))
            b = range_admission(sw(S), strategy, d, D(p), c, D("12992"))
            assert (a, type(a[0]), getattr(a[0], "limit", None)) == (b, type(b[0]), getattr(b[0], "limit", None))
            i = idea_of(ALL(S, True), lr(p, d, strategy=strategy), c)
            j = idea_of(sw(S), lr(p, d, strategy=strategy), c)
            assert (i.allowed, i.blocked_by, i.steps) == (j.allowed, j.blocked_by, j.steps)


# ---- the real candles of 18 December 2026: B and C still refuse ---------------------------------------------------------

from tests.functional.test_admission_corrections_real_candles_20261218 import (  # noqa: E402
    PROGRAMME, level_reversal_candidates)
from tests.functional.test_admission_corrections_real_candles_20261218 import NEW as AC  # noqa: E402
from tests.functional.test_range_corrections_real_candles import PROD_20261208, store  # noqa: E402,F401
from tests.functional.test_regime_admission_real_candles import BASE  # noqa: E402

real = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(), reason="the real candle store is only on the server")


def real_settings(mine):
    sw_ = dict(PROD_20261208) | {k: "on" for k in PROGRAMME + AC} | {k.upper(): "on" if mine else "off" for k in MINE}
    p = Path(tempfile.mkdtemp()) / "switches.env"
    p.write_text("".join(f"{k}={v}\n" for k, v in sw_.items()))
    return load_settings(switches_from=p).for_pair("GBPUSD")


def RT(h, m):
    return datetime(2026, 12, 18, h, m, tzinfo=UTC)


@pytest.fixture(scope="module")
def contexts(store):
    from analyser.context import ContextBefore
    before = ContextBefore(real_settings(False), store)
    return {t: before(t) for t in (RT(6, 10), RT(7, 40), RT(8, 0))}


@real
@pytest.mark.parametrize("mine", [False, True])
def test_real_18_dec_06_10_level_reversal_buy_still_refused_by_b(contexts, mine):
    s = real_settings(mine)
    c = Candidate(LEVEL_REVERSAL, BUY, RT(6, 10), D("12807.5"), [], context={"level": D("12800"),
                                                                             "pierce_utc": "2026-12-18T05:55:00Z"})
    for st in (state("consolidation", "none"), state("emerging trend", "up")):
        i = check(s, "GBPUSD", c, st, D("12767.6"), D("12795.9"), contexts[RT(6, 10)])
        assert not i.allowed and ("regime AT BARRIER up: the journey has arrived at its destination Major "
                                  "12810.5-12817.2") in i.blocked_by and "REJECTION_ARRIVED_REFUSAL" in i.blocked_by


@real
@pytest.mark.parametrize("mine", [False, True])
def test_real_18_dec_08_00_sell_still_refused_by_c_at_12800_6_on_the_peek_and_the_step(store, contexts, mine):
    s = real_settings(mine)
    base = real_settings(False)                         # the candidates without the side check (set-ups 22 and 24)
    cands = {(t.strftime("%H:%M"), x.entry_price): x for t, x in level_reversal_candidates(base, store)}
    first, second = cands[("07:40", D("12787.8"))], cands[("08:00", D("12780.3"))]
    st = state("emerging trend", "down")
    chase = ChaseLimits(s)
    i1 = chase.apply(first, check(s, "GBPUSD", first, st, D("12767.6"), D("12795.9"), contexts[RT(7, 40)]))
    chase.note(first, i1, contexts[RT(7, 40)])         # the 07:40 finished-candle step
    assert not i1.allowed and "chasing after the rejection" in i1.blocked_by
    assert [k.limit for k in chase.kept] == [D("12800.6")]
    # the live peek at 08:00 (replay.py peek: chase.apply(check(...)), nothing noted)
    peek = chase.apply(second, check(s, "GBPUSD", second, st, D("12767.6"), D("12795.4"), contexts[RT(8, 0)]))
    assert not peek.allowed and "LEVEL_REVERSAL_CHASE_LIMIT_KEPT" in peek.blocked_by and "12800.6" in peek.blocked_by
    # the 08:00 finished-candle step (replay.py step: apply(check(...)) then note)
    step = chase.apply(second, check(s, "GBPUSD", second, st, D("12767.6"), D("12795.4"), contexts[RT(8, 0)]))
    chase.note(second, step, contexts[RT(8, 0)])
    assert not step.allowed and "LEVEL_REVERSAL_CHASE_LIMIT_KEPT" in step.blocked_by and "12800.6" in step.blocked_by
    assert D("12800.6") in [k.limit for k in chase.kept]


@real
def test_real_18_dec_side_check_only_removes_ideas(store):
    """LEVEL_REVERSAL_SIDE_CHECK only removes level reversal ideas; it never adds one."""
    on = {(t.strftime("%H:%M"), x.entry_price) for t, x in level_reversal_candidates(real_settings(True), store)}
    off = {(t.strftime("%H:%M"), x.entry_price) for t, x in level_reversal_candidates(real_settings(False), store)}
    assert on <= off
