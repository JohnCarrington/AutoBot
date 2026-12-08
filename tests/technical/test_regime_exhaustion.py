"""Exhaustion and reversal by confirmed structure (owner's approval, 8 December 2026: market intelligence Phase 6,
P6-D1 to P6-D6; phase6_exhaustion_reversal_design_20261208.md): the 4-hour journey's confirmations (X-1), their use in
admission and management, the developing-reversal break-even (X-2), and the switch. P6-FAC-1 and P6-FAC-4 to P6-FAC-7;
the real candles are in tests/functional/test_regime_exhaustion_real_candles.py."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from analyser.journey import ARRIVED, REJECTED, UNDER_WAY, H4JourneyLayer, H4JourneyTracker, ZoneRef, h4_confirmed
from analyser.regime import (ARRIVAL, CONTINUATION, DEVELOPING_REVERSAL, JOURNEY, REJECTION, REJECTION_EVENT, _admission,
                             admission, exhaustion_admission, exhaustion_event, h4_premise, premise)
from config.settings_loader import load_settings
from strategies.common import LEVEL_REVERSAL, SELL, structure_event, trade_premise
from tests.technical.test_trade_manager import MovingSender, Over, decisions, trade
from trade_manager.manager import HOLD, STOP_MOVED, TradeManager

UTC = timezone.utc
T0 = datetime(2026, 12, 4, 7, 40, tzinfo=UTC)
NEAR = D("3")


def T(m):
    return T0 + timedelta(minutes=m)


@pytest.fixture
def base(pretend_switches):
    return load_settings(switches_from=pretend_switches).for_pair("GBPUSD")


def B(lo, hi, klass="Major"):
    return SimpleNamespace(low=D(lo), high=D(hi), klass=klass, reference="ref")


def higher(direction="BEARISH", barriers=(B("12938.7", "12950"), B("12870", "12874", "Moderate"),
                                         B("12900", "12905")), at=T0):
    return SimpleNamespace(h4=SimpleNamespace(direction=direction, last_swing_high=D("13035.6"),
                                              last_swing_low=D("12900")), barriers=list(barriers), at=at)


# ---- X-1: the 4-hour journey's confirmations ---------------------------------------------------------------------

def test_x1_arrival_once_with_tests_then_continuation_to_the_next_major(base):
    tr = H4JourneyTracker(base)
    h = higher()
    tr.step4(T(0), D("12960"), D("12955"), D("12957"), h)             # destination chosen, not touched
    assert tr.journey.destination.low == D("12938.7") and tr.journey.status == UNDER_WAY
    tr.step4(T(5), D("12956"), D("12951"), D("12953"), h)             # within 3 pips of the top 12950: arrival
    assert tr.journey.status == ARRIVED and tr.journey.tests == 1
    tr.step4(T(10), D("12955"), D("12950.5"), D("12952"), h)          # still near: no second test
    assert tr.journey.tests == 1
    tr.step4(T(15), D("12940"), D("12935"), D("12936"), h)
    tr.step4(T(20), D("12937"), D("12930"), D("12931"), h)            # 2 closes below 12938.7: through it
    assert tr.journey.status == UNDER_WAY and tr.journey.destination.low == D("12900")
    events = [e for _, e in tr.take_events()]
    kinds = [e["kind"] for e in events]
    assert kinds.count("arrived") == 1 and "continued through" in kinds
    assert all(e["layer"] == "4-hour journey" for e in events)
    assert any("the down 4-hour journey continued through" in e["detail"] for e in events)


def test_x1_rejection_by_two_closes_back_beyond_the_near_edge(base):
    tr = H4JourneyTracker(base)
    h = higher()
    tr.step4(T(0), D("12956"), D("12951"), D("12953"), h)
    assert tr.journey.status == ARRIVED
    tr.step4(T(5), D("12958"), D("12953.5"), D("12955"), h)
    tr.step4(T(10), D("12960"), D("12954"), D("12956"), h)            # 2 closes above 12950 + 3
    assert tr.journey.status == REJECTED and tr.journey.rejected_at["low"] == 12938.7
    ev = tr.take_events()
    assert ev[-1][1]["layer"] == "4-hour journey" and "the down 4-hour journey was rejected" in ev[-1][1]["detail"]


def test_x1_a_new_4_hour_direction_starts_a_new_journey_and_none_ends_it(base):
    tr = H4JourneyTracker(base)
    tr.step4(T(0), D("12956"), D("12951"), D("12953"), higher())
    assert tr.journey.direction == "down"
    tr.step4(T(5), D("12956"), D("12951"), D("12953"), higher("BULLISH"))
    assert tr.journey.direction == "up" and tr.journey.status == UNDER_WAY
    tr.step4(T(10), D("12956"), D("12951"), D("12953"), higher("NEUTRAL"))
    assert tr.journey is None


def layer(direction="down"):
    return H4JourneyLayer(direction, D("13035.6"), None, D("12931"), D("100"), D("1.3"), "CORRECTION_ACTIVE", None,
                          ZoneRef(D("12900"), D("12905"), "Major", "x"), D("5"), D("10"), True)


def test_x1_the_confirmed_layer_replaces_the_per_candle_reading_and_off_leaves_it(base):
    tr = H4JourneyTracker(base)
    tr.step4(T(0), D("12956"), D("12951"), D("12953"), higher())
    lay = layer()
    assert h4_confirmed(lay, None) is lay and not lay.confirmed and lay.status == ""
    got = h4_confirmed(lay, tr)
    assert got.status == ARRIVED and got.destination.low == D("12938.7") and got.arrived and got.destination_tests == 1
    assert "[ARRIVED, test 1]" in got.describe()


def test_x1_the_context_engine_runs_no_4_hour_tracker_with_the_switch_off(base):
    from analyser.context import ContextEngine
    off = ContextEngine(Over(base, switches={"regime_exhaustion": False}), store=None)
    on = ContextEngine(Over(base, switches={"regime_exhaustion": True}), store=None)
    assert off.h4_journeys is None and isinstance(on.h4_journeys, H4JourneyTracker)


# ---- X-1 in admission ------------------------------------------------------------------------------------------------

def h4(status=ARRIVED, direction="down", dest=("12938.7", "12950"), rejected=None, tests=1):
    z = ZoneRef(D(dest[0]), D(dest[1]), "Major", "daily S1") if dest else None
    return SimpleNamespace(direction=direction, status=status, destination=z, rejected_at=rejected,
                           destination_tests=tests)


def ctx(regime="EMERGING", direction="down", h=None, journey=None, barriers=(), since=None, hourly_state="emerging trend",
        candle=T0):
    reg = SimpleNamespace(regime=regime, direction=direction, since_utc=since or T(-60), cause="", cause_detail="",
                          range_low=None, range_high=None, top_zone=None, bottom_zone=None, last_edge=None)
    return SimpleNamespace(regime=reg, journey=journey, h4_journey=h, barriers=list(barriers), points_per_pip=D("1"), price=None,
                           candle_utc=candle, hourly=SimpleNamespace(state=hourly_state, reason="lower high 12960"))


def test_x1_admission_continuation_into_the_4_hour_destination_waits():
    why, read = exhaustion_admission(ctx(h=h4()), CONTINUATION, "sell", D("12945"), NEAR)
    assert "continuation into the 4-hour journey's destination waits" in why and "test 1" in why
    assert exhaustion_admission(ctx(h=h4(status=UNDER_WAY)), CONTINUATION, "sell", D("12945"), NEAR)[0] is None
    rej = {"low": 12938.7, "high": 12950, "class": "Major", "test": 2, "time_utc": "2026-12-04T08:40:00Z"}
    why, _ = exhaustion_admission(ctx(h=h4(status=REJECTED, rejected=rej)), CONTINUATION, "sell", D("12945"), NEAR)
    assert "was rejected at 12938.7-12950 (08:40, test 2)" in why


def test_x1_admission_against_the_4_hour_journey_is_positioned_by_the_band():
    c = ctx(h=h4(), barriers=[B("12960", "12965", "Moderate")])
    assert exhaustion_admission(c, REJECTION, "buy", D("12952"), NEAR)[0] is None          # between zone and inner
    why, _ = exhaustion_admission(c, REJECTION, "buy", D("12961"), NEAR)
    assert "chasing after the rejection" in why
    assert exhaustion_admission(c, REJECTION, "sell", D("12945"), NEAR)[0] is None         # with it: existing checks


@pytest.mark.parametrize("regime", ["RANGING", "UNKNOWN"])
def test_x1_admission_nothing_in_a_range_or_unknown(regime):
    assert exhaustion_admission(ctx(regime, "none", h=h4()), CONTINUATION, "sell", D("12945"), NEAR)[0] is None


def test_p6_fac1_admission_without_the_switch_is_exactly_phase_4s():
    c = ctx(h=h4())
    assert admission(c, CONTINUATION, "sell", D("12945"), NEAR) == _admission(c, CONTINUATION, "sell", D("12945"), NEAR)
    assert admission(c, CONTINUATION, "sell", D("12945"), NEAR)[0] is None
    assert "4-hour" in admission(c, CONTINUATION, "sell", D("12945"), NEAR, exhaustion=True)[0]


def test_x1_admission_a_phase_4_refusal_stands_first():
    c = ctx("AT BARRIER", "down", h=h4(), journey=SimpleNamespace(destination=None, rejected_at=None))
    why, _ = admission(c, CONTINUATION, "sell", D("12945"), NEAR, exhaustion=True)
    assert why.startswith("regime AT BARRIER down")


# ---- X-1 and X-2 in management ---------------------------------------------------------------------------------------

def jprem(c):
    return premise(c, CONTINUATION, "sell") | h4_premise(c, "sell")


def journey(dest=None, status=UNDER_WAY):
    return SimpleNamespace(direction="down", status=status, live=True, destination=dest, at_destination=False,
                           rejected_at=None, passed=(), changed_utc=None, started_utc=T(-120), reason="",
                           destination_tests=0)


def test_x1_a_journey_trade_with_no_hourly_destination_takes_the_4_hour_one():
    p = jprem(ctx(h=h4(status=UNDER_WAY), journey=journey()))
    assert p["kind"] == JOURNEY and p["destination"] is None and p["h4"]["arrived"] is False
    ev, why, p = exhaustion_event(p, ctx(h=h4(status=ARRIVED), journey=journey(), candle=T(5)))
    assert ev == ARRIVAL and "4-hour down journey arrived at its destination Major 12938.7-12950" in why
    assert exhaustion_event(p, ctx(h=h4(status=ARRIVED), journey=journey()))[0] is None      # once
    rej = {"low": 12938.7, "high": 12950, "class": "Major", "test": 1, "time_utc": "2026-12-04T08:00:00Z"}
    ev, why, p = exhaustion_event(p, ctx(h=h4(status=REJECTED, rejected=rej), journey=journey()))
    assert ev == REJECTION_EVENT and p["done"]


def test_x1_arrived_before_entry_gives_no_arrival_and_an_hourly_destination_decides():
    p = jprem(ctx(h=h4(status=ARRIVED), journey=journey()))
    assert p["h4"]["arrived_before_entry"]
    assert exhaustion_event(p, ctx(h=h4(status=ARRIVED), journey=journey()))[0] is None
    hz = ZoneRef(D("12900"), D("12905"), "Major", "x")
    p = jprem(ctx(h=h4(status=UNDER_WAY), journey=journey(hz)))
    assert exhaustion_event(p, ctx(h=h4(status=ARRIVED), journey=journey(hz)))[0] is None


def test_x2_developing_reversal_after_entry_once():
    p = jprem(ctx(h=None, journey=journey()))
    c = ctx("REVERSAL RISK", "down", journey=journey(), since=T(10), hourly_state="developing reversal")
    ev, why, p = exhaustion_event(p, c)
    assert ev == DEVELOPING_REVERSAL and "lower high 12960" in why
    assert exhaustion_event(p, c)[0] is None
    before = ctx("REVERSAL RISK", "down", journey=journey(), since=T(-5), hourly_state="developing reversal")
    assert exhaustion_event(jprem(ctx(journey=journey())), before)[0] is None                # before entry
    rejected = ctx("REVERSAL RISK", "down", journey=journey(), since=T(10), hourly_state="emerging trend")
    assert exhaustion_event(jprem(ctx(journey=journey())), rejected)[0] is None              # a journey rejection: M-3


@pytest.fixture
def S(base, tmp_path):
    return Over(base, trade_manager={"folder": tmp_path / "tm"},
                switches={"regime_management": True, "regime_exhaustion": True})


def managed(S, price_premise_ctx):
    sender = MovingSender()
    m = TradeManager(S, sender, now=lambda: T(30))
    t = trade(S, LEVEL_REVERSAL, SELL, t=T0, entry="13000", stop="15")
    t.premise = jprem(price_premise_ctx)
    m.add(t)
    return m, t, sender


REV = ctx("REVERSAL RISK", "down", journey=journey(), since=T(10), hourly_state="developing reversal")


def test_x2_in_profit_the_stop_moves_to_break_even_once(S):
    m, t, sender = managed(S, ctx(journey=journey()))
    m.on_structure(REV, None, None, lambda tr: D("12990"), T(15))
    assert sender.moves == [("REF1", t.fill)] and t.open and sender.closes == []
    m.on_structure(REV, None, None, lambda tr: D("12985"), T(20))
    assert len(sender.moves) == 1
    assert decisions(S)[-1]["decision"] == STOP_MOVED and "developing reversal" in decisions(S)[-1]["why"]


def test_x2_not_in_profit_nothing_and_never_loosens(S):
    m, t, sender = managed(S, ctx(journey=journey()))
    m.on_structure(REV, None, None, lambda tr: D("13004"), T(15))
    assert sender.moves == [] and decisions(S)[-1]["decision"] == HOLD and "not in profit" in decisions(S)[-1]["why"]
    m2, t2, s2 = managed(S, ctx(journey=journey()))
    t2.stop_level = t2.fill - D("5")
    m2.on_structure(REV, None, None, lambda tr: D("12990"), T(15))
    assert s2.moves == []


def test_x2_the_confirmed_reversal_still_closes_it(S):
    m, t, sender = managed(S, ctx(journey=journey()))
    m.on_structure(REV, None, None, lambda tr: D("12990"), T(15))
    up = ctx("EMERGING", "up", journey=SimpleNamespace(**{**vars(journey()), "direction": "up", "changed_utc": T(20)}),
             since=T(20))
    m.on_structure(up, None, None, lambda tr: D("12999"), T(25))
    assert not t.open and "structure: invalidation" in t.decisions[-1].why


def test_p6_fac1_without_the_switch_management_is_exactly_phase_5s(base):
    off = Over(base, switches={"regime_management": True, "regime_exhaustion": False})
    c = ctx(journey=journey())
    p = trade_premise(off, LEVEL_REVERSAL, "sell", ctx(h=h4(status=UNDER_WAY), journey=journey()))
    assert "h4" not in p
    assert structure_event(off, p, REV, None, None)[0] is None
    on = Over(base, switches={"regime_management": True, "regime_exhaustion": True})
    assert structure_event(on, trade_premise(on, LEVEL_REVERSAL, "sell", c), REV, None, None)[0] == DEVELOPING_REVERSAL


def test_p6_fac6_nothing_reads_the_4_hour_condition_stp_authority_c2_or_the_broker():
    import inspect
    import analyser.regime as reg
    src = inspect.getsource(reg.exhaustion_admission) + inspect.getsource(reg.exhaustion_event) + \
        inspect.getsource(reg.h4_premise) + inspect.getsource(H4JourneyTracker)
    for bad in (".condition", "stp.authorise", "stp_authorises", "c2", "broker", "ig."):
        assert bad not in src.replace("condition class is not read", ""), bad


def test_x1_a_rejection_no_longer_counts_once_its_zone_is_behind_price():
    """Friday 4 December 07:10: the 4-hour journey's rejection at 12948.8-12960.3 (Thursday 23:00) with price already
    below the zone (the re-plan had redrawn the destination as 12938.7-12950): the trend sells stay admitted (RB-6)."""
    rej = {"low": 12948.8, "high": 12960.3, "class": "Major", "test": 6, "time_utc": "2026-12-03T23:00:00Z"}
    c = ctx(h=h4(status=REJECTED, rejected=rej))
    c.price = D("12944.9")
    assert exhaustion_admission(c, CONTINUATION, "sell", D("12944.9"), NEAR)[0] is None
    c.price = D("12950")
    assert "rejected at 12948.8-12960.3" in exhaustion_admission(c, CONTINUATION, "sell", D("12950"), NEAR)[0]
