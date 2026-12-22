"""Trade management by structure (owner's approval, 8 December 2026: market intelligence Phase 5, P5-D1 to P5-D6;
phase5_trade_management_design_20261208.md): the premise (M-1), the structural events (M-2 to M-5) on synthetic
contexts, and the trade manager acting on them through its existing paths (M-6), with the switch and STP structural
(M-7). P5-FAC-8 and P5-FAC-9; the real candles are in tests/functional/test_regime_management_real_candles.py."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from analyser.journey import ARRIVED, REJECTED, UNDER_WAY, ZoneRef
from analyser.regime import (ARRIVAL, CONTINUATION, CONTINUATION_EVENT, EDGE, INVALIDATION, JOURNEY, REJECTION,
                             REJECTION_EVENT, TURN, EdgeEvent, management_event, premise, premise_text)
from config.settings_loader import load_settings
from strategies.common import (EMA_PULLBACK, LEVEL_REVERSAL, SELL, STP_STRUCTURAL, trade_premise)
from tests.technical.test_trade_manager import AnswerSender, MovingSender, Over, decisions, trade
from trade_manager.manager import CLOSE, CLOSE_NOT_DONE, HALF_CLOSE, HOLD, STOP_MOVED, TradeManager

UTC = timezone.utc
T0 = datetime(2026, 12, 8, 7, 40, tzinfo=UTC)          # the last candle the premise read
NEAR = D("3")


def T(m):
    return T0 + timedelta(minutes=m)


def Z(lo, hi, klass="Major", ref="r"):
    return ZoneRef(D(lo), D(hi), klass, ref)


def B(lo, hi, klass="Major"):
    return SimpleNamespace(low=D(lo), high=D(hi), klass=klass, reference="ref")


def regime(name="RANGING", direction="none", since=None, last_edge=None, top=None, bottom=None, low="12975",
           high="13007", cause="", detail=""):
    return SimpleNamespace(regime=name, direction=direction, since_utc=since or T(-60), cause=cause,
                           cause_detail=detail, range_low=D(low) if name == "RANGING" else None,
                           range_high=D(high) if name == "RANGING" else None,
                           top_zone=top if name == "RANGING" else None, bottom_zone=bottom if name == "RANGING" else None,
                           last_edge=last_edge)


def journey(direction="up", status=UNDER_WAY, dest=None, at=False, rejected=None, passed=(), changed=None, tests=1):
    return SimpleNamespace(direction=direction, status=status, live=status not in ("REVERSED", "INVALIDATED"),
                           destination=dest, at_destination=at, rejected_at=rejected, passed=tuple(passed),
                           changed_utc=changed, started_utc=T(-120), reason="its reason", destination_tests=tests)


def ctx(reg, j=None, barriers=(), candle=T0):
    return SimpleNamespace(regime=reg, journey=j, barriers=list(barriers), points_per_pip=D("1"), candle_utc=candle)


TOP, BOTTOM = Z("12999", "13010"), Z("12972", "12980")


def edge(e, kind, t, zone=None):
    return EdgeEvent(e, kind, t, D("13005") if e == "top" else D("12974"), 2, zone or (TOP if e == "top" else BOTTOM))


def ranging(**kw):
    return regime("RANGING", top=TOP, bottom=BOTTOM, **kw)


# ---- M-1 the premise ---------------------------------------------------------------------------------------------

def test_m1_ranging_rejection_sell_is_an_edge_trade_from_the_top_with_the_bottom_as_destination():
    p = premise(ctx(ranging(last_edge=edge("top", "rejected", T(-10)))), REJECTION, "sell")
    assert p["kind"] == EDGE and p["edge"] == "top" and p["far_edge"] == "bottom"
    assert p["destination"]["low"] == "12972" and "above 13007" in p["invalidation"]
    assert p["read_candle_utc"] == "2026-12-08T07:40:00Z" and not p["arrived"]
    assert "edge trade from the top" in premise_text(p)


def test_m1_continuation_in_a_range_has_no_premise():
    assert premise(ctx(ranging()), CONTINUATION, "buy") is None


def test_m1_journey_trade_records_its_destination_and_whether_it_had_already_arrived():
    d = Z("13010", "13020")
    p = premise(ctx(regime("EMERGING", "up"), journey(dest=d)), CONTINUATION, "buy")
    assert p["kind"] == JOURNEY and p["destination"]["high"] == "13020" and not p["arrived"]
    p = premise(ctx(regime("AT BARRIER", "up"), journey(status=ARRIVED, dest=d, at=True)), REJECTION, "buy")
    assert p["arrived"] and p["arrived_before_entry"] and "already arrived at entry" in premise_text(p)


def test_m1_turn_trade_against_the_journey_takes_the_first_inner_zone():
    d = Z("13010", "13020")
    c = ctx(regime("AT BARRIER", "up"), journey(status=ARRIVED, dest=d, at=True),
            barriers=[B("12988", "12998", "Moderate"), B("12960", "12970")])
    p = premise(c, REJECTION, "sell")
    assert p["kind"] == TURN and p["destination"]["high"] == "12998" and p["from_zone"]["low"] == "13010"


@pytest.mark.parametrize("reg", ["CORRECTION", "UNKNOWN"])
def test_m1_no_premise_in_correction_or_unknown_or_without_context(reg):
    assert premise(ctx(regime(reg, "up")), CONTINUATION, "buy") is None
    assert premise(None, CONTINUATION, "buy") is None
    assert premise(ctx(None), CONTINUATION, "buy") is None


def test_m1_against_a_trend_has_no_premise():
    assert premise(ctx(regime("TREND", "up"), journey()), REJECTION, "sell") is None


def test_m1_the_switch_off_and_stp_structural_give_no_premise(pretend_switches):
    base = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    c = ctx(ranging(last_edge=edge("top", "rejected", T(-10))))
    on = Over(base, switches={"regime_management": True})
    off = Over(base, switches={"regime_management": False})
    assert trade_premise(off, LEVEL_REVERSAL, "sell", c) is None
    assert trade_premise(on, STP_STRUCTURAL, "sell", c) is None                     # M-7
    assert trade_premise(on, LEVEL_REVERSAL, "sell", c)["kind"] == EDGE


# ---- M-2 to M-5 the events ------------------------------------------------------------------------------------------

def edge_premise():
    return premise(ctx(ranging(last_edge=edge("top", "rejected", T(-10)))), REJECTION, "sell")


def test_edge_trade_arrival_once_then_rejection_events_before_entry_ignored():
    p = edge_premise()
    ev, _, p = management_event(p, ctx(ranging(last_edge=edge("bottom", "testing", T0))), None, None, NEAR)
    assert ev is None                                        # the candle the premise read: before the trade
    ev, why, p = management_event(p, ctx(ranging(last_edge=edge("bottom", "testing", T(5)))), None, None, NEAR)
    assert ev == ARRIVAL and "testing the bottom" in why
    ev, _, p = management_event(p, ctx(ranging(last_edge=edge("bottom", "testing", T(5)))), None, None, NEAR)
    assert ev is None                                        # never given twice
    ev, why, p = management_event(p, ctx(ranging(last_edge=edge("bottom", "rejected", T(20)))), None, None, NEAR)
    assert ev == REJECTION_EVENT and "rejected at the destination" in why and p["done"]
    assert management_event(p, ctx(ranging(last_edge=edge("bottom", "rejected", T(30)))), None, None, NEAR)[0] is None


def test_edge_trade_a_retest_of_its_own_edge_is_not_an_invalidation():
    ev, _, _ = management_event(edge_premise(), ctx(ranging(last_edge=edge("top", "testing", T(5)))), None, None, NEAR)
    assert ev is None


def test_edge_trade_breakout_through_its_edge_invalidates_and_a_breakout_its_way_is_continuation():
    up = ctx(regime("EMERGING", "up", since=T(10), cause="breakout", detail="2 closes above 13007"))
    ev, why, p = management_event(edge_premise(), up, None, None, NEAR)
    assert ev == INVALIDATION and "gave way" in why and "2 closes above 13007" in why and p["done"]
    down = ctx(regime("EMERGING", "down", since=T(10), cause="breakout"))
    ev, _, p = management_event(edge_premise(), down, None, None, NEAR)
    assert ev == CONTINUATION_EVENT and p["done"]


def journey_premise(dest=Z("13010", "13020"), arrived=False):
    j = journey(status=ARRIVED if arrived else UNDER_WAY, dest=dest, at=arrived)
    return premise(ctx(regime("AT BARRIER" if arrived else "EMERGING", "up"), j), CONTINUATION, "buy")


def test_journey_trade_arrival_then_rejection_at_the_destination():
    d = Z("13010", "13020")
    p = journey_premise(d)
    ev, why, p = management_event(p, ctx(regime("AT BARRIER", "up"), journey(status=ARRIVED, dest=d, at=True)),
                                  None, None, NEAR)
    assert ev == ARRIVAL and "arrived at its destination Major 13010-13020" in why
    ra = {"time_utc": "2026-12-08T08:00:00Z", "low": "13010", "high": "13020", "class": "Major", "test": 1}
    ev, why, p = management_event(p, ctx(regime("REVERSAL RISK", "up"), journey(status=REJECTED, dest=d,
                                                                             rejected=ra)), None, None, NEAR)
    assert ev == REJECTION_EVENT and "rejected at Major 13010-13020 (08:00, test 1)" in why


def test_journey_trade_already_arrived_gets_no_arrival_but_its_rejection_counts():
    d = Z("13010", "13020")
    p = journey_premise(d, arrived=True)
    ev, _, p = management_event(p, ctx(regime("AT BARRIER", "up"), journey(status=ARRIVED, dest=d, at=True)),
                                None, None, NEAR)
    assert ev is None
    old = {"time_utc": "2026-12-08T07:00:00Z", "low": "13010", "high": "13020", "class": "Major", "test": 1}
    ev, _, p = management_event(p, ctx(regime("REVERSAL RISK", "up"), journey(status=REJECTED, dest=d, rejected=old)),
                                None, None, NEAR)
    assert ev is None                                        # a rejection before the trade is not its event


def test_journey_trade_ranging_after_entry_is_protected_and_handed_to_the_range_with_the_cause():
    """Decision E (owner, 22 December 2026): consolidation during the movement protects the trade and manages it on
    the range's edges (before: closed as invalidated)."""
    from analyser.regime import EDGE, PROTECT
    c = ctx(regime("RANGING", since=T(15), cause="false breakout", detail="FALSE BREAKOUT: 2 closes back below"))
    ev, why, p = management_event(journey_premise(), c, None, None, NEAR)
    assert ev == PROTECT and "FALSE BREAKOUT" in why and not p["done"]
    assert p["kind"] == EDGE and p["far_edge"] == "top" and p["from_journey"] == "up"


def test_journey_trade_reversal_invalidates():
    c = ctx(regime("EMERGING", "down", since=T(15)), journey("down", changed=T(15)))
    assert management_event(journey_premise(), c, None, None, NEAR)[0] == INVALIDATION


def test_journey_trade_continuation_moves_to_the_next_destination_and_arrival_counts_again():
    d, nxt = Z("13010", "13020"), Z("13040", "13050")
    p = journey_premise(d)
    _, _, p = management_event(p, ctx(regime("AT BARRIER", "up"), journey(status=ARRIVED, dest=d, at=True)),
                               None, None, NEAR)
    ev, why, p = management_event(p, ctx(regime("EMERGING", "up"), journey(dest=nxt, passed=[d])), None, None, NEAR)
    assert ev == CONTINUATION_EVENT and "continued through Major 13010-13020" in why and not p["arrived"]
    ev, _, p = management_event(p, ctx(regime("AT BARRIER", "up"), journey(status=ARRIVED, dest=nxt, at=True)),
                                None, None, NEAR)
    assert ev == ARRIVAL


def test_journey_trade_a_redrawn_destination_keeps_its_arrival():
    d = Z("13010", "13020")
    p = journey_premise(d, arrived=True)
    ev, _, p = management_event(p, ctx(regime("AT BARRIER", "up"), journey(status=ARRIVED, dest=Z("13011", "13021"),
                                                                          at=True)), None, None, NEAR)
    assert ev is None and p["arrived"] and p["destination"]["low"] == "13011"


def turn_premise():
    c = ctx(regime("AT BARRIER", "up"), journey(status=ARRIVED, dest=Z("13010", "13020"), at=True),
            barriers=[B("12988", "12998", "Moderate")])
    return premise(c, REJECTION, "sell")


def test_turn_trade_arrival_by_the_3_pip_touch_and_invalidation_by_the_journey_continuing():
    p = turn_premise()
    reg = ctx(regime("REVERSAL RISK", "up"))
    assert management_event(p, reg, D("13008"), D("13001.1"), NEAR)[0] is None       # 3.1 pips short
    ev, why, p = management_event(p, reg, D("13008"), D("13001"), NEAR)
    assert ev == ARRIVAL and "inner zone Moderate 12988-12998" in why
    ev, why, _ = management_event(turn_premise(), ctx(regime("EMERGING", "up", since=T(10))), None, None, NEAR)
    assert ev == INVALIDATION and "continued through Major 13010-13020" in why


def test_no_regime_or_a_finished_premise_gives_nothing():
    assert management_event(edge_premise(), None, None, None, NEAR)[0] is None
    assert management_event(edge_premise() | {"done": True},
                            ctx(regime("EMERGING", "up", since=T(10))), None, None, NEAR)[0] is None


# ---- M-6 the trade manager ---------------------------------------------------------------------------------------

@pytest.fixture
def S(pretend_switches, tmp_path):
    return Over(load_settings(switches_from=pretend_switches).for_pair("GBPUSD"),
                trade_manager={"folder": tmp_path / "tm"}, switches={"regime_management": True})


def managed(S, sender, live=False, p=None, entry="13000"):
    m = TradeManager(S, sender, now=lambda: T(30), ig_confirms=live)
    t = trade(S, LEVEL_REVERSAL, SELL, t=T0, entry=entry, stop="15")
    t.premise = p if p is not None else edge_premise()
    m.add(t)
    return m, t


ARRIVE = ctx(ranging(last_edge=edge("bottom", "testing", T(5))))
REJECT = ctx(ranging(last_edge=edge("bottom", "rejected", T(20))))


def test_arrival_half_closes_and_moves_the_stop_to_break_even(S):
    sender = MovingSender()
    m, t = managed(S, sender)
    out = m.on_structure(ARRIVE, None, None, lambda tr: D("12980"), T(10))
    assert [e for _, e, _ in out] == [ARRIVAL]
    assert sender.closes == [("REF1", True, sender.closes[0][2])] and "structure: arrival" in sender.closes[0][2]
    assert t.half_done and t.half_pips == D("20") and t.half_share == D("0.5") and t.state == HALF_CLOSE
    assert sender.moves == [("REF1", t.fill)] and t.stop_level == t.fill
    kinds = [d["decision"] for d in decisions(S)]
    assert kinds == [HALF_CLOSE, STOP_MOVED]


def test_rejection_closes_the_rest_after_the_half(S):
    sender = MovingSender()
    m, t = managed(S, sender)
    m.on_structure(ARRIVE, None, None, lambda tr: D("12980"), T(10))
    m.on_structure(REJECT, None, None, lambda tr: D("12985"), T(25))
    assert not t.open and t.state == CLOSE and t.decisions[-1].part == D("0.5")
    assert "structure: rejection" in t.decisions[-1].why
    assert t.total_pips() == D("20") * D("0.5") + D("15") * D("0.5")


def test_a_half_close_already_done_is_never_repeated_break_even_still_applies(S):
    sender = MovingSender()
    m, t = managed(S, sender)
    t.half_done, t.half_pips, t.state = True, D("10"), HALF_CLOSE           # the band's half close, say
    m.on_structure(ARRIVE, None, None, lambda tr: D("12980"), T(10))
    assert sender.closes == [] and sender.moves == [("REF1", t.fill)]


def test_never_loosens_a_tighter_stop_is_kept(S):
    sender = MovingSender()
    m, t = managed(S, sender)
    t.stop_level = t.fill - D("5")                                           # trailed into profit already
    m.on_structure(ARRIVE, None, None, lambda tr: D("12980"), T(10))
    assert sender.moves == [] and t.stop_level == t.fill - D("5")


def test_continuation_is_recorded_and_changes_nothing(S):
    sender = MovingSender()
    m, t = managed(S, sender)
    out = m.on_structure(ctx(regime("EMERGING", "down", since=T(10), cause="breakout")), None, None,
                         lambda tr: D("12960"), T(15))
    assert [e for _, e, _ in out] == [CONTINUATION_EVENT] and t.open and sender.closes == [] and sender.moves == []
    assert decisions(S)[-1]["decision"] == HOLD and "no action" in decisions(S)[-1]["why"]


def test_a_trade_without_a_premise_is_untouched(S):
    sender = MovingSender()
    m, t = managed(S, sender)
    t.premise = None
    assert m.on_structure(REJECT, None, None, lambda tr: D("12985"), T(25)) == [] and t.open and sender.closes == []


def test_the_premise_is_saved_and_restored_after_a_restart(S):
    sender = MovingSender()
    m, t = managed(S, sender)
    m.on_structure(ARRIVE, None, None, lambda tr: D("12980"), T(10))
    m2 = TradeManager(S, sender, now=lambda: T(30))
    t2 = trade(S, LEVEL_REVERSAL, SELL, t=T0, entry="13000", stop="15")
    assert m2.restore(t2) and t2.premise["kind"] == EDGE and t2.premise["arrived"]
    m2.add(t2)
    m2.on_structure(REJECT, None, None, lambda tr: D("12985"), T(25))
    assert not t2.open                                                      # the rejection still applies


def test_p5_fac9_live_a_half_close_ig_does_not_confirm_is_retried_and_the_close_waits_its_retry(S):
    sender = AnswerSender(["refused", "closed"])
    sender.moves = []
    sender.move_stop = lambda ref, level, why="": (sender.moves.append(level),
                                                   SimpleNamespace(ok=True, what="stop moved"))[1]
    clock = {"t": T(10)}
    m = TradeManager(S, sender, now=lambda: clock["t"], ig_confirms=True)
    t = trade(S, LEVEL_REVERSAL, SELL, t=T0, entry="13000", stop="15")
    t.premise = edge_premise()
    m.add(t)
    m.on_structure(ARRIVE, None, None, lambda tr: D("12980"), T(10))
    assert not t.half_done and t.structure_pending == ARRIVAL and decisions(S)[0]["decision"] == CLOSE_NOT_DONE
    assert sender.moves == [t.fill]                                          # the break-even still goes
    clock["t"] = T(10) + timedelta(seconds=S.orders.close_retry_seconds + 1)
    m.on_structure(ARRIVE, None, None, lambda tr: D("12981"), T(15))
    assert t.half_done and t.structure_pending is None and len(sender.closes) == 2


def test_p5_fac9_live_a_close_ig_does_not_confirm_stays_open_and_is_tried_again(S):
    sender = AnswerSender(["refused"])
    m = TradeManager(S, sender, now=lambda: T(25), ig_confirms=True)
    t = trade(S, LEVEL_REVERSAL, SELL, t=T0, entry="13000", stop="15")
    t.premise = edge_premise()
    m.add(t)
    m.on_structure(REJECT, None, None, lambda tr: D("12985"), T(25))
    assert t.open and t.retry_close_at is not None and t.close_at <= T(25)   # the scheduled close retries it
    assert decisions(S)[-1]["decision"] == CLOSE_NOT_DONE


def test_only_the_trade_manager_and_admission_read_the_regime_through_strategies_common():
    """The trade manager reads the structural events through strategies/common.py (structure_event), never the
    regime module itself; STP authority and C2 are not read."""
    from pathlib import Path
    src = (Path(__file__).resolve().parents[2] / "trade_manager" / "manager.py").read_text()
    assert "analyser.regime" not in src and "structure_event" in src
    assert "stp.authorise" not in src and "stp_authorises" not in src


def test_without_a_premise_the_saved_state_is_exactly_as_before(S):
    """The switch off (or a trade with no premise, STP structural included): open_trades.json has the keys it had
    before Phase 5 (d210374), and no "premise" key."""
    import json
    sender = MovingSender()
    m, t = managed(S, sender)
    t.premise = None
    m._saved = None
    m.save_state()
    saved = json.loads(m.state_file.read_text())["REF1"]
    assert set(saved) == {"best", "bars", "half_done", "half_pips", "half_share", "watching", "opened_at", "stop_moves"}
    t2 = trade(S, LEVEL_REVERSAL, SELL, t=T0, entry="13000", stop="15")
    assert m.restore(t2) and t2.premise is None
