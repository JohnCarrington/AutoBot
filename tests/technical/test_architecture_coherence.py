"""Architecture coherence (owner, 4 December 2026; docs/design/architecture_coherence_20261204: DESIGN.md rev 2,
DECISION_REGISTER.md D-1..D-7 with CL-1 and CL-2, IMPLEMENTATION_PLAN.md). Synthetic tests of the rules, one by one:
the global market phase (planner/phase.py), the held destination (planner/destination.py), the per-trade admission
(stp/alignment.py), the turning-area horizon (planner/assess.py choose_zone), the trend-day exemption
(trading/engine.py) and the switches. The recorded 3-4 December journey is in
tests/functional/test_architecture_coherence_real_data.py. FA-nn: the plan's functional acceptance test numbers."""

from __future__ import annotations

import inspect
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from planner import destination as dest
from planner import phase
from planner.zones import HTF_STRUCTURE, MAJOR, MINOR, MODERATE, PIVOT, PSYCHOLOGICAL, SESSION, MapLevel, Zone
from stp.alignment import check, own_stop_pips, phase_admission
from tests.technical.test_planner import C, S, T
from tests.technical.test_stp_integration import AT, auth_settings, auth_state, auth_store, five, src

# ---- helpers ---------------------------------------------------------------------------------------------------------


def lv(price, name="daily S2", family=PIVOT, fixed=True):
    return MapLevel(D(str(price)), name, family, "daily", "daily R/S", None, True, fixed)


def zone(low, high, klass=MINOR, names=("daily S2",)):
    members = [lv(low, names[0])] + [lv(high, n, SESSION) for n in names[1:]]
    return Zone(D(str(low)), D(str(high)), members, [m.family for m in members], klass, True)


def zd(low, high, klass=MINOR, bear=True):
    return dest.zone_dict(zone(low, high, klass), bear)


def phase_of(**kw):
    base = dict(direction="BEARISH", trend="BEARISH", condition_4h="CONTINUATION", exhaustion_1h=False, tiring=False,
                new_extremes=True, destination_status=dest.PENDING, analyser_ended=False)
    return phase.market_phase(**(base | kw))[0]


# ---- FA-20, FA-21: the precedence, one case per row ------------------------------------------------------------------

def test_FA20_each_row_of_the_precedence_gives_its_phase():
    assert phase_of(condition_4h="REVERSAL_RISK") == phase.REVERSED
    assert phase_of(direction="TRANSITIONAL") == phase.REVERSED                      # D-20 structure break
    assert phase_of(condition_4h="CORRECTION_ACTIVE") == phase.CORRECTING
    assert phase_of(analyser_ended=True) == phase.CORRECTING
    assert phase_of(condition_4h="EXHAUSTION") == phase.EXHAUSTED
    assert phase_of(condition_4h="CORRECTION_LIKELY") == phase.EXHAUSTED
    assert phase_of(exhaustion_1h=True) == phase.EXHAUSTED
    assert phase_of(destination_status=dest.REACHED) == phase.DESTINATION_REACHED
    assert phase_of(tiring=True, new_extremes=True) == phase.APPROACHING_EXHAUSTION
    assert phase_of() == phase.HEALTHY
    assert phase_of(condition_4h="INDETERMINATE") == phase.INDETERMINATE
    assert phase_of(destination_status=None) == phase.INDETERMINATE
    assert phase_of(trend=None, direction="NEUTRAL") == phase.INDETERMINATE


def test_FA20_higher_rows_take_precedence():
    assert phase_of(condition_4h="REVERSAL_RISK", analyser_ended=True, exhaustion_1h=True) == phase.REVERSED
    assert phase_of(condition_4h="CORRECTION_ACTIVE", exhaustion_1h=True, destination_status=dest.REACHED) == phase.CORRECTING
    assert phase_of(exhaustion_1h=True, destination_status=dest.REACHED) == phase.EXHAUSTED
    assert phase_of(destination_status=dest.REACHED, tiring=True) == phase.DESTINATION_REACHED


def test_FA21_tiring_needs_new_extremes_and_healthy_returns_when_it_stops():
    assert phase_of(tiring=True, new_extremes=False) == phase.HEALTHY
    assert phase_of(tiring=False, new_extremes=True) == phase.HEALTHY


# ---- FA-12, FA-15, FA-16: CL-1 at the phase level ------------------------------------------------------------------

def test_FA12_a_reached_destination_is_destination_reached_not_exhausted():
    p, why = phase.market_phase(direction="BEARISH", trend="BEARISH", condition_4h="CONTINUATION", exhaustion_1h=False,
                                tiring=False, new_extremes=True, destination_status=dest.REACHED, analyser_ended=False)
    assert p == phase.DESTINATION_REACHED and p != phase.EXHAUSTED
    assert "continuation assessment" in why[0] and "not exhaustion" in why[0]


def test_FA15_FA16_from_destination_reached_exhaustion_and_correction_take_over():
    assert phase_of(destination_status=dest.REACHED, exhaustion_1h=True) == phase.EXHAUSTED
    assert phase_of(destination_status=dest.REACHED, condition_4h="CORRECTION_LIKELY") == phase.EXHAUSTED
    assert phase_of(destination_status=dest.REACHED, condition_4h="CORRECTION_ACTIVE") == phase.CORRECTING
    assert phase_of(destination_status=dest.REACHED, analyser_ended=True) == phase.CORRECTING


# ---- FA-17: the phase takes no per-trade input (CL-2) -------------------------------------------------------------

def test_FA17_the_phase_has_market_inputs_only():
    params = set(inspect.signature(phase.market_phase).parameters)
    assert params == {"direction", "trend", "condition_4h", "exhaustion_1h", "tiring", "new_extremes",
                      "destination_status", "analyser_ended"}
    for word in ("idea", "strategy", "stop", "entry", "room"):
        assert not any(word in p for p in params)
    for f in (phase.advance, phase.hourly_facts):
        assert not any(w in p for p in inspect.signature(f).parameters for w in ("idea", "strategy", "stop"))


# ---- the held destination: projection, touch, break, replacement, invalidation (D-1, D-2, CL-1) ----------------------

ZS = [zone(12964.5, 12964.5, MINOR), zone(12948.8, 12950, MODERATE), zone(12900, 12900, MINOR),
      zone(12982.4, 12991.8, MAJOR)]
FACTS = {"impulse_start": "4h swing high 13035.6 (Wed 02 Dec 08:00 GMT)", "impulse_extreme": "12970", "new_extreme": True}


def project():
    held, ev = dest.update(S, None, now=T(2026, 12, 3, 4), direction="BEARISH", condition="CONTINUATION", facts=FACTS,
                           continuation_1h=True, zs=ZS, price=D("12971.5"))
    return held, ev


def test_projection_takes_the_nearest_zone_of_any_class_beyond_price_and_the_extreme():
    held, ev = project()
    assert held["zone"]["low"] == "12964.5" and held["zone"]["class"] == MINOR and held["status"] == dest.PENDING
    assert held["next"]["low"] == "12948.8"
    assert held["termination_candidate"]["low"] == "12948.8"           # Moderate with a Major zone above (D-4)
    assert [e["event"] for e in ev] == ["projected"]


def test_no_projection_without_continuation_and_a_new_extreme():
    for cond, ne in (("INDETERMINATE", True), ("CONTINUATION", False), ("EXHAUSTION", True)):
        held, _ = dest.update(S, None, now=T(2026, 12, 3, 4), direction="BEARISH", condition=cond,
                              facts=FACTS | {"new_extreme": ne}, continuation_1h=True, zs=ZS, price=D("12971.5"))
        assert held is None


def test_a_running_so_far_level_is_never_part_of_the_chain():
    assert dest.so_far(MapLevel(D("12931.8"), "London session low (so far)", SESSION, "intraday", "session high/low",
                                None, False, False))
    assert not dest.so_far(lv(12912.6))


def test_touch_rule_marks_reached_within_three_pips():
    held, _ = project()
    assert dest.touch(S, held, C("5m", T(2026, 12, 3, 4, 10), 1 / 12, 12970, 12971, 12967.6, 12968))["status"] == dest.PENDING
    got = dest.touch(S, held, C("5m", T(2026, 12, 3, 4, 15), 1 / 12, 12970, 12971, 12966.8, 12968))
    assert got["status"] == dest.REACHED and got["reached_utc"] == "2026-12-03T04:20:00Z"


def reached():
    held, _ = project()
    return dest.touch(S, held, C("5m", T(2026, 12, 3, 4, 15), 1 / 12, 12970, 12971, 12966.8, 12968))


def test_FA13_break_plus_hourly_continuation_replaces_the_destination_with_the_next():
    h = dest.zone_broken(S, reached(), C("1h", T(2026, 12, 3, 5), 1, 12966, 12967, 12958, 12960))   # close 12960 <= 12961.5
    assert h["broken_utc"] == "2026-12-03T06:00:00Z"
    new, ev = dest.update(S, h, now=T(2026, 12, 3, 6), direction="BEARISH", condition="CONTINUATION",
                          facts=FACTS | {"impulse_extreme": "12958"}, continuation_1h=True, zs=ZS, price=D("12960"))
    assert new["zone"]["low"] == "12948.8" and new["status"] == dest.PENDING
    assert ev[0]["event"] == dest.REPLACED and ev[0]["zone"]["low"] == "12964.5"
    assert phase_of(destination_status=new["status"]) == phase.HEALTHY


def test_FA14_a_break_without_hourly_continuation_stays_reached():
    h = dest.zone_broken(S, reached(), C("1h", T(2026, 12, 3, 5), 1, 12966, 12967, 12958, 12960))
    new, ev = dest.update(S, h, now=T(2026, 12, 3, 6), direction="BEARISH", condition="CONTINUATION",
                          facts=FACTS, continuation_1h=False, zs=ZS, price=D("12960"))
    assert new["status"] == dest.REACHED and new["zone"]["low"] == "12964.5" and ev == []
    assert phase_of(destination_status=new["status"]) == phase.DESTINATION_REACHED


def test_FA14_hourly_continuation_without_a_confirmed_break_stays_reached():
    h = dest.zone_broken(S, reached(), C("1h", T(2026, 12, 3, 5), 1, 12966, 12967, 12960, 12962))   # 12962 > 12961.5
    assert not h.get("broken_utc")
    new, _ = dest.update(S, h, now=T(2026, 12, 3, 6), direction="BEARISH", condition="CONTINUATION",
                         facts=FACTS, continuation_1h=True, zs=ZS, price=D("12962"))
    assert new["status"] == dest.REACHED


def test_FA23_a_new_impulse_or_a_reversal_invalidates_and_so_far_lows_never_move_it():
    held, _ = project()
    same, ev = dest.update(S, held, now=T(2026, 12, 3, 5), direction="BEARISH", condition="CONTINUATION",
                           facts=FACTS | {"impulse_extreme": "12966"}, continuation_1h=True, zs=ZS, price=D("12967"))
    assert same["zone"] == held["zone"] and ev == []                   # a lower extreme does not move it
    gone, ev = dest.update(S, held, now=T(2026, 12, 3, 5), direction="BEARISH", condition="REVERSAL_RISK",
                           facts=FACTS, continuation_1h=False, zs=ZS, price=D("12967"))
    assert gone is None and ev[0]["event"] == dest.INVALIDATED
    gone, ev = dest.update(S, held, now=T(2026, 12, 3, 5), direction="TRANSITIONAL", condition="CONTINUATION",
                           facts=FACTS, continuation_1h=False, zs=ZS, price=D("12967"))
    assert gone is None
    new, ev = dest.update(S, held, now=T(2026, 12, 3, 5), direction="BEARISH", condition="CONTINUATION",
                          facts=FACTS | {"impulse_start": "4h swing high 13000 (Thu 03 Dec 00:00 GMT)"},
                          continuation_1h=True, zs=ZS, price=D("12967"))
    assert [e["event"] for e in ev] == [dest.INVALIDATED, "projected"]


def test_room_reference_is_the_destination_while_pending_then_the_next():
    held, _ = project()
    assert dest.room_reference(held)["low"] == "12964.5"
    assert dest.room_reference(reached())["low"] == "12948.8"
    assert dest.room_reference(None) is None


# ---- FA-12, FA-18, FA-22, FA-24: the per-trade admission (stp/alignment.py) -----------------------------------------

def assessment(phase_=phase.HEALTHY, trend="BEARISH", ref=(12912.6, 12912.6), status=dest.PENDING, nxt=(12900, 12900)):
    bear = trend == "BEARISH"
    d = {"zone": zd(*ref, bear=bear), "status": status, "projected_utc": "2026-11-17T08:00:00Z",
         "reached_utc": "2026-11-17T09:00:00Z" if status == dest.REACHED else None}
    return {"assessment_utc": "2026-11-17T10:00:03Z", "m5_checked_until": "2026-11-17T10:00:00Z", "phase": phase_,
            "trend": trend, "direction": trend, "destination": d, "next_destination": zd(*nxt, bear=bear),
            "room_reference": zd(*ref, bear=bear) if status == dest.PENDING else zd(*nxt, bear=bear)}


ADMIT = {"stp_trend_phase": True, "stp_phase_admission": True, "stop_loss_pips": 12, "stop_loss_pips_ema_pullback": 12}


def idea(direction, price, strategy="slow grind", context=None):
    return SimpleNamespace(strategy=strategy, direction=direction, time=AT, entry_price=D(str(price)),
                           context=context or {}, steps=[])


def run(i, ma, **sw):
    s = auth_settings(None, **(ADMIT | sw))
    return check(s, auth_store(), i, AT, src(auth_state() | {"market_assessment": ma}))


def test_FA05_FA18_same_phase_different_stops_give_different_results():
    ma = assessment()
    slow = run(idea("sell", 12925.4, "slow grind"), ma)                 # own stop 15, room 12.8
    ema = run(idea("sell", 12925.4, "EMA pullback"), ma)                # own stop 12, room 12.8
    assert not slow.allowed and "12.8 pips, less than the slow grind's own 15-pip stop" in slow.reasons[0]
    assert ema.allowed
    assert slow.assessment["phase"] == ema.assessment["phase"] == phase.HEALTHY
    assert slow.assessment["assessment_utc"] == ema.assessment["assessment_utc"]
    assert slow.assessment["room_pips"] == ema.assessment["room_pips"] == "12.8"
    assert slow.assessment["refused_by"] == "room"


def test_FA12_destination_reached_suspends_with_trend_pending_the_continuation_assessment():
    r = run(idea("sell", 12960, "EMA pullback"), assessment(phase.DESTINATION_REACHED, status=dest.REACHED))
    assert not r.allowed and "pending the continuation assessment" in r.reasons[0]
    assert r.assessment["refused_by"] == "phase"


@pytest.mark.parametrize("ph", [phase.APPROACHING_EXHAUSTION, phase.EXHAUSTED, phase.REVERSED])
def test_suspending_phases_refuse_with_trend_ideas(ph):
    assert not run(idea("sell", 12960, "EMA pullback"), assessment(ph)).allowed


@pytest.mark.parametrize("ph", [phase.HEALTHY, phase.CORRECTING, phase.INDETERMINATE])
def test_other_phases_apply_only_the_room_check(ph):
    assert run(idea("sell", 12960, "EMA pullback"), assessment(ph)).allowed            # room 47.4
    assert not run(idea("sell", 12920, "EMA pullback"), assessment(ph)).allowed        # room 7.4


def test_counter_trend_ideas_are_not_affected_in_any_phase():
    for ph in phase.PHASES:
        assert run(idea("buy", 12915, "Bollinger bounce"), assessment(ph)).allowed


def test_FA22_mirror_bullish():
    ma = assessment(trend="BULLISH", ref=(13087.4, 13087.4), nxt=(13100, 13100))
    assert not run(idea("buy", 13074.6, "slow grind"), ma).allowed                     # room 12.8 < 15
    assert run(idea("buy", 13074.6, "EMA pullback"), ma).allowed                       # 12.8 >= 12
    assert not run(idea("buy", 13040, "EMA pullback"), assessment(phase.DESTINATION_REACHED, trend="BULLISH",
                                                                  ref=(13087.4, 13087.4), status=dest.REACHED)).allowed
    assert run(idea("sell", 13080, "Bollinger bounce"), ma).allowed


def test_FA24_no_assessment_or_not_current_refuses_nothing():
    s = auth_settings(None, **ADMIT)
    r = check(s, auth_store(), idea("sell", 12920), AT, src(auth_state()))
    assert r.allowed and "none published" in r.note
    r = check(s, auth_store(), idea("sell", 12920), AT, src(auth_state() | {"current": False,
                                                                            "market_assessment": assessment()}))
    assert r.allowed and not r.checked
    ma = assessment(phase.INDETERMINATE) | {"destination": None, "room_reference": None}
    assert run(idea("sell", 12920), ma).allowed


def test_reported_only_without_the_admission_switch():
    r = run(idea("sell", 12925.4, "slow grind"), assessment(), stp_phase_admission=False)
    assert r.allowed and r.assessment["room_pips"] == "12.8" and "reported only" in r.note


def test_switches_off_leave_the_result_exactly_as_before():
    s = auth_settings(None)
    st = auth_state() | {"market_assessment": assessment()}
    r = check(s, auth_store(), idea("sell", 12925.4), AT, src(st))
    assert r.allowed and r.assessment is None and r.note == "STP alignment: no unresolved opposing STP zone reached"


def test_a_destination_reached_since_the_last_run_is_caught_up_by_the_touch_rule():
    store = auth_store(extra5=[five(T(2026, 11, 17, 10, 0), 12918, 12919, 12914, 12916)], until=AT + timedelta(minutes=5))
    s = auth_settings(None, **ADMIT)
    st = auth_state(written=AT - timedelta(minutes=1)) | {"market_assessment": assessment()}
    later = AT + timedelta(minutes=3)
    r = check(s, store, idea("sell", 12917, "EMA pullback"), later, src(st))
    assert not r.allowed and "DESTINATION_REACHED" in r.reasons[0] and "caught up" in r.assessment["caught_up"]


def test_a_stage_b_authorised_idea_is_never_refused_by_the_phase():
    r = check(auth_settings(None, **ADMIT), auth_store(), idea("sell", 12920, "Bollinger bounce 5m"), AT,
              src(auth_state() | {"market_assessment": assessment(phase.EXHAUSTED)}), authorised=True)
    assert r.allowed and r.assessment["phase"] == phase.EXHAUSTED


def test_own_stop_is_the_strategys_stop_or_the_distance_to_its_stop_price():
    s = auth_settings(None, **ADMIT)
    assert own_stop_pips(s, idea("sell", 12925.4, "slow grind")) == D(S.slow_grind.stop_loss_pips) == D(15)
    assert own_stop_pips(s, idea("sell", 12925.4, "EMA pullback")) == D(12)
    i = idea("sell", 12925.4, "level reversal", {"stop_price": D("12933.4")})
    assert own_stop_pips(s, i) == D("8.0")


# ---- C-3: the turning-area horizon (planner/assess.py choose_zone) ---------------------------------------------------

def test_turning_area_horizon_extends_counter_trend_reach_beyond_the_4h_swing_never_nearer():
    from planner.assess import NEAR, PLAUSIBLE, UNLIKELY, choose_zone
    last_low = SimpleNamespace(kind="low", price=D("12951.5"))
    zs = [zone(12912.6, 12922.5, MODERATE, ("daily S2", "London session low")),
          zone(12869.9, 12873.6, MODERATE, ("historical daily swing low", "daily S3")),
          zone(12800, 12805, MODERATE, ("x", "y"))]
    looked, good = choose_zone(S, zs, D("12930"), False, last_low, D("70"))
    assert [r for _, r, _, _ in looked][:2] == [UNLIKELY, UNLIKELY]
    looked, good = choose_zone(S, zs, D("12930"), False, last_low, D("70"),
                               horizon={"price": "12869.9", "what": "the termination candidate"})
    reach = {str(z.low): r for z, r, _, _ in looked}
    assert reach["12912.6"] in (NEAR, PLAUSIBLE) and reach["12869.9"] in (NEAR, PLAUSIBLE)
    assert reach["12800"] == UNLIKELY
    nearer = choose_zone(S, zs, D("12930"), False, last_low, D("70"), horizon={"price": "12990", "what": "x"})[0]
    assert [r for _, r, _, _ in nearer][:2] == [UNLIKELY, UNLIKELY]   # never nearer than the 4-hour swing


# ---- the switches (FA-26, part) ---------------------------------------------------------------------------------------

def test_the_four_switches_exist_and_are_off_if_left_out(tmp_path):
    from config.switches import OPTIONAL, SWITCHES
    for k in ("STP_TREND_PHASE", "STP_TURNING_AREAS", "STP_PHASE_ADMISSION", "TREND_DAY_FOLLOWS_PHASE"):
        assert k in SWITCHES and OPTIONAL[k] == "off"
    from tests.stp.harness import live_settings                       # a switches file without the four keys
    sw = live_settings(tmp_path).switches
    assert not any(getattr(sw, n) for n in ("stp_trend_phase", "stp_turning_areas", "stp_phase_admission",
                                            "trend_day_follows_phase"))


def test_the_tracker_writes_no_assessment_with_the_switch_off(tmp_path):
    from planner.keeper import Keeper
    from tests.technical.test_stp_integration import store_with
    from tests.planner_helpers import Over
    s = Over(S, planner=SimpleNamespace(**(vars(S.planner) | {"folder": tmp_path})))
    k = Keeper(s, store_with(T(2026, 11, 17, 10)))
    k.run(T(2026, 11, 17, 10, 0, 3))
    assert "market_assessment" not in k.state and "market" not in k.state


# ---- FA-09 (unit): the trend-day exemption follows the phase ------------------------------------------------------

class _Book:
    def __init__(self):
        self.rows = []

    def decision(self, kind, t, **d):
        self.rows.append((kind, t, d))


def _engine(phase_, on=True):
    from trading.engine import Trading
    e = Trading.__new__(Trading)
    sw = SimpleNamespace(trend_day_follows_phase=on, stp_trend_phase=on, stp_authorises_entries=True)
    e.s = SimpleNamespace(**{k: getattr(S, k) for k in ("analyser", "market", "chart", "rejection", "planner")}, switches=sw)
    e.store = auth_store()
    e.replay = True
    e.now = lambda: AT
    e._td_exemption = {}
    e.book = _Book()
    e.trend_watch = SimpleNamespace(day=AT.date())
    st = auth_state() | {"market_assessment": assessment(phase_)}
    e.runner = SimpleNamespace(stp=src(st))
    return e


def test_FA09_exemption_applies_while_healthy_lapses_otherwise_and_returns_recorded_once():
    e = _engine(phase.HEALTHY)
    assert e._trend_exemption(AT, "sell") == "sell" and e.book.rows == []
    e.runner.stp = src(auth_state() | {"market_assessment": assessment(phase.CORRECTING)})
    assert e._trend_exemption(AT, "sell") is None
    assert e._trend_exemption(AT, "sell") is None
    assert [r[0] for r in e.book.rows] == ["trend-day exemption lapsed"]
    e.runner.stp = src(auth_state() | {"market_assessment": assessment(phase.HEALTHY)})
    assert e._trend_exemption(AT, "sell") == "sell"
    assert [r[0] for r in e.book.rows] == ["trend-day exemption lapsed", "trend-day exemption returned"]


def test_FA09_switch_off_or_no_assessment_keeps_the_trend_day_as_before():
    e = _engine(phase.CORRECTING, on=False)
    assert e._trend_exemption(AT, "sell") == "sell" and e.book.rows == []
    e = _engine(phase.CORRECTING)
    e.runner.stp = src(auth_state())
    assert e._trend_exemption(AT, "sell") == "sell"
    e = _engine(phase.HEALTHY)
    assert e._trend_exemption(AT, "buy") is None                 # HEALTHY in the other direction does not count


# ---- the independent review's findings (R1-R7) and the BULLISH mirror of the lifecycle ------------------------------

def test_R1_a_failing_assessment_never_stops_the_tracker_and_is_withdrawn(tmp_path, monkeypatch):
    from planner.opportunities import OpportunityKeeper
    from tests.planner_helpers import Over
    from tests.technical.test_stp_integration import store_with
    s = Over(S, planner=SimpleNamespace(**(vars(S.planner) | {"folder": tmp_path})),
             switches=SimpleNamespace(stp_trend_phase=True, stp_turning_areas=True, stp_bidirectional=False,
                                      stp_opportunities=True))
    monkeypatch.setattr(phase, "advance", lambda *a, **k: (_ for _ in ()).throw(ValueError("boom")))
    k = OpportunityKeeper(s, store_with(T(2026, 11, 17, 10)))
    k.state["market_assessment"] = assessment()
    k.run(T(2026, 11, 17, 10, 0, 3))                                   # no exception
    assert "market_assessment" not in k.state and k.state.get("written_utc")


def test_R1_a_damaged_assessment_refuses_nothing_and_never_raises():
    for bad in ({"phase": "SOMETHING_ELSE", "assessment_utc": "2026-11-17T10:00:03Z"},
                assessment() | {"room_reference": {"low": "1", "high": "1"}}):
        r = run(idea("sell", 12925.4), bad)
        assert r.allowed


def test_R2_a_stale_assessment_refuses_nothing_and_switching_off_removes_it(tmp_path):
    r = run(idea("sell", 12925.4), assessment() | {"assessment_utc": "2026-11-17T09:00:03Z"})
    assert r.allowed and "not current" in r.note
    k = SimpleNamespace(s=SimpleNamespace(switches=SimpleNamespace(stp_trend_phase=False)),
                        state={"market": {}, "market_assessment": assessment()})
    phase.tracker_step(k, AT)
    assert "market" not in k.state and "market_assessment" not in k.state


def test_R3_a_gap_past_a_pending_destination_marks_it_reached():
    held, _ = project()
    got = dest.touch(S, held, C("5m", T(2026, 12, 3, 4, 15), 1 / 12, 12950, 12955, 12948, 12950))   # wholly below
    assert got["status"] == dest.REACHED and "gap" in got["reached_how"]


def _journal(tmp_path, lines):
    folder = tmp_path / "ms"
    (folder / "GBPUSD").mkdir(parents=True)
    (folder / "GBPUSD" / "state_changes.jsonl").write_text("\n".join(__import__("json").dumps(x) for x in lines))
    return SimpleNamespace(market_states=SimpleNamespace(folder=folder), market=SimpleNamespace(pair="GBPUSD"))


def test_R4_R5_the_analyser_input_counts_only_this_impulse_and_lines_already_written(tmp_path):
    s = _journal(tmp_path, [
        {"time_utc": "2026-12-01T10:00:00Z", "state": "consolidation", "direction": "none",
         "previous_state": "trend", "previous_direction": "down", "recorded_utc": "2026-12-01T10:05:01Z"},
        {"time_utc": "2026-12-04T11:35:00Z", "state": "consolidation", "direction": "none",
         "previous_state": "trend", "previous_direction": "down", "recorded_utc": "2026-12-04T19:00:00Z"}])
    assert phase.analyser_ended(s, T(2026, 12, 3, 12), "down")[0] is True                       # no impulse limit
    assert phase.analyser_ended(s, T(2026, 12, 3, 12), "down", T(2026, 12, 2, 8))[0] is False   # before the impulse
    assert phase.analyser_ended(s, T(2026, 12, 4, 12), "down", T(2026, 12, 2, 8))[0] is False   # written later
    assert phase.analyser_ended(s, T(2026, 12, 4, 19, 30), "down", T(2026, 12, 2, 8))[0] is True
    assert phase.analyser_ended(SimpleNamespace(market_states=SimpleNamespace(folder=tmp_path / "none"),
                                                market=SimpleNamespace(pair="GBPUSD")), AT, "down")[0] is None


def test_a_confirmed_break_is_withdrawn_by_a_close_back_inside():
    h = dest.zone_broken(S, reached(), C("1h", T(2026, 12, 3, 5), 1, 12966, 12967, 12958, 12960))
    assert h.get("broken_utc")
    h = dest.zone_broken(S, h, C("1h", T(2026, 12, 3, 6), 1, 12960, 12968, 12959, 12966))     # back above 12964.5
    assert not h.get("broken_utc")
    new, _ = dest.update(S, h, now=T(2026, 12, 3, 7), direction="BEARISH", condition="CONTINUATION",
                         facts=FACTS, continuation_1h=True, zs=ZS, price=D("12966"))
    assert new["status"] == dest.REACHED


def test_R6_the_trend_day_reads_the_caught_up_phase():
    e = _engine(phase.HEALTHY)
    e.store = auth_store(extra5=[five(T(2026, 11, 17, 10, 0), 12918, 12919, 12914, 12916)], until=AT + timedelta(minutes=5))
    e.now = lambda: AT + timedelta(minutes=3)
    assert e._trend_exemption(AT, "sell") is None
    assert e.book.rows[-1][2]["phase"] == phase.DESTINATION_REACHED


def test_R1_the_trend_day_check_never_raises():
    e = _engine(phase.HEALTHY)
    e.runner = SimpleNamespace(stp=SimpleNamespace(state_at=lambda t=None: (_ for _ in ()).throw(OSError("x"))))
    assert e._trend_exemption(AT, "sell") == "sell"


BZS = [zone(13035.5, 13035.5, MINOR), zone(13050, 13051.2, MODERATE), zone(13100, 13100, MINOR),
       zone(12980, 12990, MAJOR)]
BFACTS = {"impulse_start": "4h swing low 12964.4 (Wed 02 Dec 08:00 GMT)", "impulse_extreme": "13030", "new_extreme": True}


def test_FA22_mirror_bullish_lifecycle():
    held, ev = dest.update(S, None, now=T(2026, 12, 3, 4), direction="BULLISH", condition="CONTINUATION", facts=BFACTS,
                           continuation_1h=True, zs=BZS, price=D("13028.5"))
    assert held["zone"]["low"] == "13035.5" and held["next"]["low"] == "13050"
    assert held["termination_candidate"]["low"] == "13050"
    assert dest.touch(S, held, C("5m", T(2026, 12, 3, 4, 10), 1 / 12, 13030, 13032.4, 13029, 13031))["status"] == dest.PENDING
    r = dest.touch(S, held, C("5m", T(2026, 12, 3, 4, 15), 1 / 12, 13030, 13033.2, 13029, 13031))
    assert r["status"] == dest.REACHED and dest.room_reference(r)["edge"] == "13050"
    h = dest.zone_broken(S, r, C("1h", T(2026, 12, 3, 5), 1, 13034, 13042, 13033, 13040))     # 13040 >= 13038.5
    new, ev = dest.update(S, h, now=T(2026, 12, 3, 6), direction="BULLISH", condition="CONTINUATION",
                          facts=BFACTS | {"impulse_extreme": "13042"}, continuation_1h=True, zs=BZS, price=D("13040"))
    assert new["zone"]["low"] == "13050" and ev[0]["event"] == dest.REPLACED
