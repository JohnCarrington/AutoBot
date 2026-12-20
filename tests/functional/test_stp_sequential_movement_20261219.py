"""STP_SEQUENTIAL_MOVEMENT and STP_SEQUENTIAL_FAILED_PASSAGE (owner, 18 December 2026: "Approve ID-1 to ID-5; build
after the queue and A-C deployment"; design autobot_reports stp_sequential_movement_implementation_design_20261218.md,
fa2786e). Both off if left out.

Through the REAL order sender (paper), trade manager and records around the executor, as test_stp_zone_entry_20261214.py,
with the planner file also carrying last_plans (the cadence build's per-direction outcome: the current plan). The quiet
store sits at 13100: a BUY zone below it is approached FALLING (qualifies), a SELL zone above it RISING (qualifies).
Design section 12: one movement; every transition explained; completion close before the successor's order; SQ-4;
SQ-5 (tick order, the spread); SQ-2 precision; preservation; off parity; restart."""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from stp import movement as mv
from tests.functional.test_stp_zone_entry_20261214 import (U, Clock, Engine, File, Store, c5, decisions, iso,  # noqa
                                                           make_settings, opp, trades)
from trading import stp_zone_entry as ze

ON = dict(stp_sequential_movement=True)
FP = dict(stp_sequential_movement=True, stp_sequential_failed_passage=True)


class SFile(File):
    """STP's file with last_plans: each direction's latest evaluation outcome."""
    def __init__(self, clock):
        super().__init__(clock)
        self.plans = {}
        self.cadence = None

    def current(self):
        st = super().current()
        st["last_plans"] = json.loads(json.dumps(self.plans))
        if self.cadence:
            st["last_plans_cadence"] = {"cadence": self.cadence}
        return st

    def choose(self, at, status="issued", cadence=None, **ids):
        """The latest evaluation (at `at`, "hourly" or "15-minute") chose these plans: SELL=..., BUY=... (None: no
        recommendation)."""
        self.cadence = cadence
        for d in ("SELL", "BUY"):
            if d in ids:
                i = ids[d]
                self.plans[d] = {"trade": d, "outcome": ({"status": status, "id": i, "time_utc": iso(at)} if i else
                                                         {"status": "no recommendation", "time_utc": iso(at)})}


@pytest.fixture
def world(tmp_path):
    def make(t0=U(10), **sw):
        clock = Clock(t0)
        s = make_settings(tmp_path, **sw)
        store = Store(t0.replace(minute=0))
        src = SFile(clock)
        return SimpleNamespace(s=s, clock=clock, store=store, src=src, engine=lambda: Engine(s, store, clock, src))
    return make


def moves(s, event=None):
    return [d for d in decisions(s) if d["kind"] == mv.KIND and (event is None or d["event"] == event)]


def open_dirs(e):
    return [(t.direction, t.recovery["stp_plan"]["opportunity"]) for t in trades(e) if t.status == "open"]


def m_open(e):
    return {(mt.direction, mt.reference) for mt in e.manager.trades.values() if mt.open}


def buy_world(world, **sw):
    """M BUY from A (13040-13050, primary 13070) by initial selection at 10:01; SELL X terminal (13065-13075)."""
    w = world(**(sw or ON))
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9), primary=13070)]
    w.src.choose(U(9), BUY="A", SELL=None)
    e = w.engine()
    e.tick(U(10, 1), "13043.5")                                   # ask 13045 inside A
    return w, e


# ---- the pure rules (stp/movement.py) -------------------------------------------------------------------------------

def M(direction, low, high, primary):
    return {"dir": direction, "origin": "O", "zone": [str(low), str(high)], "primary": str(primary), "state": "ADVANCING"}


def test_classification_boundaries_18_december():
    m2 = M("BUY", "12767.6", "12778.7", "12810.5")               # M2 BUY 201
    assert mv.classify(m2, "SELL", "12792.0", "12803.2") == "obstacle"     # 202 at 10:00
    assert mv.classify(m2, "SELL", "12778.7", "12790") == "alternative"   # touching the origin zone's edge
    assert mv.classify(m2, "SELL", "12800", "12810.5") == "terminal"      # contains P, edge included
    assert mv.classify(m2, "SELL", "12750", "12760") == "behind"
    assert mv.classify(m2, "BUY", "12792.0", "12803.2") == "aligned"
    m1 = M("SELL", "12810.5", "12817.2", "12800.6")              # M1 SELL 197
    assert mv.classify(m1, "BUY", "12767.6", "12778.7") == "terminal"     # 201 at 09:00 (H < oL, L <= P)
    assert mv.classify(m1, "BUY", "12804.9", "12815.4") == "alternative"  # 198 at 07:05
    m3 = M("SELL", "12792.2", "12803.2", "12776.2")              # M3 SELL 202
    assert mv.classify(m3, "BUY", "12765.1", "12776.2") == "terminal"     # 205 at 15:00 (contains P at its edge)


def test_failed_passage_precision_18_december():
    """Design 12.6: true only for 202 on the 13:00 candle; false for a superseded plan, an aligned plan, M's origin."""
    m2 = M("BUY", "12767.6", "12778.7", "12810.5") | {"origin": "201"}
    init = U(9, 1, 4)
    cur = {"SELL": "202", "BUY": "203"}
    ok, why = mv.failed_passage(m2, "SELL", "202", U(13), init, cur, (D("12792.2"), D("12803.2")), "ACTIVE",
                                ze.AUTHORISING)
    assert ok and why["class"] == "obstacle"
    assert not mv.failed_passage(m2, "SELL", "193", U(11), init, cur, (D("12795"), D("12801")), "ACTIVE",
                                 ze.AUTHORISING)[0]                                          # superseded
    assert not mv.failed_passage(m2, "BUY", "203", U(11), init, cur, (D("12792"), D("12803")), "ACTIVE",
                                 ze.AUTHORISING)[0]                                          # aligned
    assert not mv.failed_passage(m2, "BUY", "201", U(15), init, cur, (D("12767.6"), D("12778.7")), "ACTIVE",
                                 ze.AUTHORISING)[0]                                          # origin / superseded
    assert not mv.failed_passage(m2, "SELL", "202", U(9), init, cur, (D("12792.2"), D("12803.2")), "ACTIVE",
                                 ze.AUTHORISING)[0]                                          # F1: candle before M
    assert not mv.failed_passage(m2, "SELL", "202", U(13), init, cur, (D("12792.2"), D("12803.2")), "BROKEN",
                                 ze.AUTHORISING)[0]                                          # F5


def _st(cadence, recs, **outcomes):
    return {"opportunities": [{"id": i, "status": st} for i, st in recs.items()],
            "last_plans_cadence": {"cadence": cadence},
            "last_plans": {d: {"trade": d, "outcome": o} for d, o in outcomes.items()}}


def test_current_plan_amendment_the_four_cases():
    """Owner, 19 Dec 2026: no new recommendation inside the hour does not withdraw a valid current plan; an ended plan
    is never resurrected; no new opportunity / still valid / genuinely ending / newly published are told apart."""
    prev = {"SELL": "S1", "BUY": "B1"}
    # published: the new plan; still valid: the kept plan
    ids, _ = mv.current_plans(_st("15-minute", {"S1": "ACTIVE", "S2": "WAITING", "B1": "WAITING"},
                                  SELL={"status": "issued", "id": "S2"}, BUY={"status": "kept", "id": "B1"}), prev)
    assert ids == {"SELL": "S2", "BUY": "B1"}
    # no new opportunity at a 15-minute evaluation: the previous plan stays, also when withheld as a duplicate
    ids, notes = mv.current_plans(_st("15-minute", {"S1": "ACTIVE", "B1": "WAITING", "X": "COMPLETED"},
                                      SELL={"status": "no recommendation"},
                                      BUY={"status": "withheld", "duplicate_of": "X"}), prev)
    assert ids == {"SELL": "S1", "BUY": "B1"}
    assert "remains current" in notes["SELL"] and "remains current" in notes["BUY"]
    # genuinely ended (COMPLETED, INVALIDATED, SUPERSEDED, BROKEN, or no longer in the file): never carried
    for st in ("COMPLETED", "INVALIDATED", "SUPERSEDED", "BROKEN", None):
        recs = {"B1": "WAITING"} | ({"S1": st} if st else {})
        ids, notes = mv.current_plans(_st("15-minute", recs, SELL={"status": "no recommendation"},
                                          BUY={"status": "no recommendation"}), prev)
        assert ids == {"SELL": None, "BUY": "B1"} and "has ended" in notes["SELL"]
    # withheld as the duplicate of a plan that still authorises: the same, still-valid opportunity is current
    for cad in ("15-minute", "hourly"):
        ids, _ = mv.current_plans(_st(cad, {"X": "WAITING", "S1": "ACTIVE"},
                                      SELL={"status": "withheld", "duplicate_of": "X"}), prev)
        assert ids["SELL"] == "X"
    # withheld as the duplicate of an ended plan: never resurrected, even with no previous plan
    for st in ("COMPLETED", "INVALIDATED", "SUPERSEDED", None):
        ids, _ = mv.current_plans(_st("15-minute", {"X": st} if st else {},
                                      SELL={"status": "withheld", "duplicate_of": "X"}), {})
        assert ids["SELL"] is None
    # the hourly evaluation is the full re-plan: its choice is the current plan, as approved
    ids, notes = mv.current_plans(_st("hourly", {"S1": "ACTIVE", "B1": "WAITING"}, SELL={"status": "no recommendation"},
                                      BUY={"status": "kept", "id": "B1"}), prev)
    assert ids == {"SELL": None, "BUY": "B1"} and "hourly" in notes["SELL"]
    assert mv.outcome_time({"last_plans": {"SELL": {"outcome": {"time_utc": "t1"}},
                                           "BUY": {"outcome": {"time_utc": "t2"}}}}) == "t2"


def test_break_step_is_the_planners_rule_with_its_window():
    m = M("SELL", 13040, 13050, 13020)
    assert mv.break_step(m, "13052.9", D("3"), 3) is None                # less than 3 pips beyond
    assert mv.break_step(m, "13053", D("3"), 3) == "break pending"       # exactly 3: at the zone break
    assert mv.break_step(m, "13055", D("3"), 3) is None
    assert mv.break_step(m, "13049.9", D("3"), 3) == "break restored" and m["state"] == "ADVANCING"
    mv.break_step(m, "13060", D("3"), 3)
    assert [mv.break_step(m, "13060", D("3"), 3) for _ in range(3)] == [None, None, "invalidated"]


def test_approach_counts_a_candle_that_started_before_creation_and_finished_after(world):
    """The 18 December 06:12 case (peer verification fix): plan created 06:00:03; the 06:00 candle (bid high 12804.1,
    more than 3 pips below 12810.5) is clear and finished after creation: rising. 06:05 is exactly 3.0 below (not
    clear), 06:10 touches the zone."""
    w = world()
    day = U(6)
    cs = [c5(day, "12803.1"), c5(day + timedelta(minutes=5), "12806.5"), c5(day + timedelta(minutes=10), "12809.8")]
    created = U(6, 0, 3)
    assert mv.approach(w.s, cs, "12810.5", "12817.2", created, U(6, 15)) == "rising"
    assert mv.approach(w.s, cs[1:], "12810.5", "12817.2", created, U(6, 15)) == "undetermined"
    assert mv.approach(w.s, cs, "12810.5", "12817.2", U(6, 5, 1), U(6, 15)) == "undetermined"   # 06:00 ended before
    assert mv.approach(w.s, cs, "12810.5", "12817.2", created, U(6, 5)) == "rising"             # forming: excluded


# ---- off parity ----------------------------------------------------------------------------------------------------

def test_off_both_switches_the_pair_suspension_is_unchanged_and_nothing_is_recorded(world):
    w = world()
    w.src.opps = [opp("S", "SELL", 13040, 13050, U(9)), opp("B", "BUY", 13045, 13055, U(9))]
    w.src.choose(U(9), SELL="S", BUY="B")
    e = w.engine()
    e.tick(U(10, 1), "13046", "13047.5")
    assert trades(e) == [] and not moves(w.s)
    assert any(d["event"] == ze.SUSPENDED for d in decisions(w.s) if d["kind"] == ze.KIND)
    st = json.loads(e.zone_entry.path.read_text())
    assert "movement" not in st and "movement" not in e.zone_entry.status()


def test_off_a_superseded_plan_still_enters(world):
    w = world()
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9))]
    w.src.choose(U(9), BUY="Z")
    e = w.engine()
    e.tick(U(10, 1), "13043.5")
    assert open_dirs(e) == [("buy", "A")]


# ---- section 7: the first direction -----------------------------------------------------------------------------------

def test_initial_selection_buy_approached_falling_initiates_m(world):
    w, e = buy_world(world)
    assert open_dirs(e) == [("buy", "A")]
    zm = e.zone_entry.mv
    assert zm["dir"] == "BUY" and zm["origin"] == "A" and zm["cause"] == "initial selection"
    assert zm["evidence"]["approach"] == "falling"
    sel = moves(w.s, "selection")
    assert sel and sel[0]["result"] == "BUY qualifies"


def test_a_sell_approached_falling_does_not_qualify(world):
    w = world(**ON)
    w.src.opps = [opp("S", "SELL", 13040, 13050, U(9))]           # the quiet store at 13100 lies ABOVE the zone
    w.src.choose(U(9), SELL="S")
    e = w.engine()
    e.tick(U(10, 1), "13045")
    assert trades(e) == [] and e.zone_entry.mv is None
    assert moves(w.s, "selection")[0]["result"] == "none qualifies"


def test_sq5_both_inside_only_the_structurally_consistent_side_enters_whatever_the_tick_order(world):
    """Off, both eligible at the tick suspend each other. On, the approach decides: the BUY (approached falling)
    initiates; the SELL in the same place (approached falling, expecting UP into resistance) does not."""
    for order in (0, 1):
        w = world(**ON)
        w.src.opps = [opp("S", "SELL", 13040, 13050, U(9)), opp("B", "BUY", 13045, 13055, U(9))]
        w.src.choose(U(9), SELL="S", BUY="B")
        e = w.engine()
        ticks = [(U(10, 1), "13046", "13047.5"), (U(10, 1, 30), "13044", "13045.5")]
        for t, b, a in (ticks if order == 0 else ticks[::-1]):
            e.tick(t if order == 0 else U(10, 1) + (U(10, 1, 30) - t), b, a)
        assert open_dirs(e) == [("buy", "B")] and e.zone_entry.mv["origin"] == "B"


def test_superseded_plans_are_never_entered(world):
    w = world(**ON)
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9))]
    w.src.choose(U(9), BUY="Z")                                    # the latest evaluation chose another BUY
    e = w.engine()
    e.tick(U(10, 1), "13043.5")
    assert trades(e) == []
    ev = [d for d in decisions(w.s) if d["kind"] == ze.KIND and d["event"] == ze.MOVEMENT]
    assert ev and "superseded" in ev[0]["why"]


def test_withheld_as_the_duplicate_of_an_ended_plan_at_the_hourly_re_plan_leaves_no_current_plan(world):
    w = world(**ON)
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9))]
    w.src.plans = {"BUY": {"trade": "BUY", "outcome": {"status": "withheld", "duplicate_of": "GONE",
                                                       "time_utc": iso(U(9))}}}
    e = w.engine()
    e.tick(U(10, 1), "13043.5")
    assert trades(e) == []
    assert "hourly" in moves(w.s, "current plans")[0]["why"]["BUY"]


def test_withheld_as_the_duplicate_of_a_live_plan_makes_that_plan_current_and_it_enters(world):
    w = world(**ON)
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9))]
    w.src.plans = {"BUY": {"trade": "BUY", "outcome": {"status": "withheld", "duplicate_of": "A", "time_utc": iso(U(9))}}}
    e = w.engine()
    e.tick(U(10, 1), "13043.5")
    assert moves(w.s, "current plans")[0]["BUY"] == "A"
    assert [t.recovery["stp_plan"]["opportunity"] for t in trades(e)] == ["A"]


def test_a_15_minute_evaluation_without_a_recommendation_keeps_the_current_plan_and_it_enters(world):
    w = world(**ON)
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9))]
    w.src.choose(U(9), BUY="A")
    e = w.engine()
    e.tick(U(9, 1), "13100")                                       # current BUY A, price above
    w.src.choose(U(9, 45, 3), cadence="15-minute", BUY=None)        # no new opportunity inside the hour
    e.tick(U(10, 1), "13043.5")
    assert moves(w.s, "current plans")[-1]["BUY"] == "A"
    assert [t.recovery["stp_plan"]["opportunity"] for t in trades(e)] == ["A"]


def test_an_ended_plan_is_never_resurrected_by_a_15_minute_evaluation(world):
    w = world(**ON)
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9))]
    w.src.choose(U(9), BUY="A")
    e = w.engine()
    e.tick(U(9, 1), "13100")
    w.src.end("A", "INVALIDATED", "destination reached before entry")
    w.src.choose(U(9, 45, 3), cadence="15-minute", BUY=None)
    e.tick(U(9, 46), "13100")
    assert moves(w.s, "current plans")[-1]["BUY"] is None
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9))]             # even if the record came back in the file
    w.src.choose(U(10, 0, 3), cadence="15-minute", BUY=None)
    e.tick(U(10, 1), "13043.5")
    assert trades(e) == []


# ---- sections 3, 4, 6: within a movement --------------------------------------------------------------------------

def test_sq4_an_aligned_intermediate_plan_never_enters(world):
    w, e = buy_world(world)
    w.src.opps.append(opp("A2", "BUY", 13055, 13060, U(10, 2)))
    w.src.choose(U(10, 2), BUY="A2")                               # A2 is now the current BUY; A superseded
    e.tick(U(10, 8), "13056")
    assert open_dirs(e) == [("buy", "A")]
    ev = [d for d in decisions(w.s) if d["kind"] == ze.KIND and d.get("opportunity") == "A2"]
    assert any("aligned with movement A" in (d.get("why") or "") for d in ev)


def test_an_obstacle_or_alternative_arrival_does_nothing(world):
    w, e = buy_world(world)
    w.src.opps += [opp("OB", "SELL", 13055, 13062, U(10, 2), primary=13030),     # obstacle: before P 13070
                   opp("AL", "SELL", 13048, 13054, U(10, 2), primary=13030)]     # alternative: overlaps the origin
    w.src.choose(U(10, 2), SELL="OB")
    e.tick(U(10, 8), "13058")
    w.src.choose(U(10, 3), SELL="AL")
    e.tick(U(10, 14), "13052")
    assert open_dirs(e) == [("buy", "A")] and e.zone_entry.mv["origin"] == "A"
    cls = {(d["opportunity"], d["cls"]) for d in moves(w.s, "class")}
    assert ("OB", "obstacle") in cls and ("AL", "alternative") in cls


def test_terminal_arrival_completion_close_precedes_the_successor_order(world):
    w, e = buy_world(world)
    w.src.opps.append(opp("X", "SELL", 13065, 13075, U(10, 2), primary=13030))
    w.src.choose(U(10, 2), SELL="X")
    e.tick(U(10, 7), "13070")
    assert [d for d, _ in m_open(e)] == ["sell"]                    # A closed, X open: never both
    assert open_dirs(e) == [("sell", "X")]
    ev = [d["event"] for d in moves(w.s) if d["event"] in ("concluded", "completion close", "initiated")]
    assert ev == ["initiated", "concluded", "completion close", "initiated"]
    con = moves(w.s, "concluded")[0]
    assert con["by"] == "terminal arrival" and con["at"] == "X" and con["origin"] == "A"
    closes = [r for r in decisions(w.s) if r["kind"] in ("order", mv.KIND)]
    i_close = next(k for k, r in enumerate(closes) if r.get("event") == "completion close")
    i_order = next(k for k, r in enumerate(closes) if r["kind"] == "order" and r.get("opportunity") == "X")
    assert i_close < i_order
    assert e.zone_entry.mv["origin"] == "X" and e.zone_entry.mv["cause"] == "terminal arrival"


def test_the_successor_is_withheld_until_the_close_is_confirmed(world):
    w, e = buy_world(world)
    w.src.opps.append(opp("X", "SELL", 13065, 13075, U(10, 2), primary=13030))
    w.src.choose(U(10, 2), SELL="X")
    real = e.manager.close_now
    e.manager.close_now = lambda *a, **k: None                    # the broker does not confirm the close
    e.tick(U(10, 7), "13070")
    e.tick(U(10, 7, 5), "13070")
    assert open_dirs(e) == [("buy", "A")] and e.zone_entry.mv is None
    assert moves(w.s, "completion close pending")
    e.manager.close_now = real
    for ref, mt in e.manager.trades.items():                       # the manager's own retry closes it
        real(ref, D("13070"), "retry", U(10, 8))
    e.tick(U(10, 8, 1), "13070")
    assert open_dirs(e) == [("sell", "X")] and e.zone_entry.mv["origin"] == "X"


def test_other_strategies_trades_are_never_closed(world):
    w, e = buy_world(world)
    from trade_manager.manager import ManagedTrade  # noqa: F401
    other = next(iter(e.manager.trades.values()))
    other.strategy = "ema pullback"                               # pretend A's trade belongs to another strategy
    w.src.opps.append(opp("X", "SELL", 13065, 13075, U(10, 2), primary=13030))
    w.src.choose(U(10, 2), SELL="X")
    e.tick(U(10, 7), "13070")
    assert other.open and not moves(w.s, "completion close")


# ---- section 5: failed passage -----------------------------------------------------------------------------------

def sweep(o, candle_start, ext, close, edge):
    o.setdefault("history", []).append({"time_utc": iso(candle_start + timedelta(hours=1)), "event": "wick sweep",
                                        "why": f"the hourly candle went to {ext}, beyond the zone edge {edge}, and "
                                               f"closed back at {close} (recorded only)"})


def fp_world(world, **sw):
    w, e = buy_world(world, **sw)
    ob = opp("OB", "SELL", 13055, 13062, U(10, 2), primary=13030)
    w.src.opps.append(ob)
    w.src.choose(U(10, 30), SELL="OB")                            # current at the 11:00 candle's end
    e.tick(U(10, 31), "13045")
    return w, e, ob


def test_failed_passage_concludes_m_at_the_obstacle_and_its_zone_entry_follows(world):
    w, e, ob = fp_world(world, **FP)
    sweep(ob, U(11), "13064", "13060", "13062")
    w.src.choose(U(12, 0, 3), SELL="OB")
    e.tick(U(12, 0, 10), "13050")                                 # read of the file with the sweep
    zm = e.zone_entry.mv
    assert zm["dir"] == "SELL" and zm["origin"] == "OB" and zm["cause"] == "failed passage"
    assert [d for d, _ in m_open(e)] == []                          # A closed by the completion close
    ws = moves(w.s, "wick sweep")[0]
    assert ws["qualifies"] and ws["F1"] and ws["F2"] and ws["F3"] and ws["extreme"] == "13064"
    e.tick(U(12, 0, 15), "13058")                                 # direct zone entry, no confirmation
    assert open_dirs(e) == [("sell", "OB")]


def test_failed_passage_switch_off_records_but_does_nothing(world):
    w, e, ob = fp_world(world, **ON)
    sweep(ob, U(11), "13064", "13060", "13062")
    e.tick(U(12, 0, 10), "13050")
    assert e.zone_entry.mv["origin"] == "A" and open_dirs(e) == [("buy", "A")]
    ws = moves(w.s, "wick sweep")[0]
    assert ws["F3"] and ws["qualifies"] is False and ws["failed_passage_switch"] is False


def test_a_sweep_on_a_plan_that_was_not_current_at_the_candle_end_does_not_count(world):
    w, e, ob = fp_world(world, **FP)
    w.src.choose(U(10, 45), SELL="OTHER")                          # at 11:00 the current SELL was another plan
    e.tick(U(10, 46), "13045")
    sweep(ob, U(11), "13064", "13060", "13062")
    w.src.choose(U(12, 0, 3), SELL="OB")
    e.tick(U(12, 0, 10), "13050")
    assert e.zone_entry.mv["origin"] == "A"
    assert moves(w.s, "wick sweep")[0]["F2"] is False


def test_18_december_14_00_a_15_minute_evaluation_without_a_recommendation_keeps_the_obstacle_current(world):
    """18 Dec: 1000-8 current at 13:00-13:30, the 13:45 evaluation found no recommendation in either direction, the
    13:00 candle swept 1000-8: under the amendment it was still current at the candle's end, so failed passage."""
    w, e, ob = fp_world(world, **FP)
    w.src.choose(U(10, 45, 3), cadence="15-minute", SELL=None, BUY=None)
    e.tick(U(10, 46), "13045")
    sweep(ob, U(11), "13064", "13060", "13062")
    w.src.choose(U(11, 0, 3), cadence="hourly", SELL="OB")
    e.tick(U(11, 0, 10), "13050")
    ev = moves(w.s, "wick sweep")[0]
    assert ev["F2"] is True and ev["qualifies"] is True
    assert moves(w.s, "concluded")[0]["by"] == "failed passage"


def test_a_sweep_on_a_candle_started_before_m_does_not_count(world):
    w, e, ob = fp_world(world, **FP)
    sweep(ob, U(10), "13064", "13060", "13062")                    # the 10:00 candle: M began at 10:01
    e.tick(U(11, 0, 10), "13050")
    assert e.zone_entry.mv["origin"] == "A" and moves(w.s, "wick sweep")[0]["F1"] is False


# ---- section 8: invalidation --------------------------------------------------------------------------------------

def h1(start, close):
    c = c5(start, close)
    return c.__class__("1h", start, start + timedelta(hours=1), c.buy_open, c.buy_high, c.buy_low, c.buy_close,
                       c.sell_open, c.sell_high, c.sell_low, c.sell_close)


def test_break_pending_then_invalidated_by_the_planners_rule(world):
    w, e = buy_world(world)
    for k, close in enumerate(("13036", "13035", "13034", "13033")):  # BUY far edge 13040; 3 pips beyond = 13037
        w.store.c["1h"].append(h1(U(10 + k), close))
        e.tick(U(11 + k, 0, 5), "13100")
    ev = [d["event"] for d in moves(w.s) if d["event"] in ("break pending", "break restored", "invalidated")]
    assert ev == ["break pending", "invalidated"]
    assert e.zone_entry.mv is None
    assert open_dirs(e) == [("buy", "A")]                         # no new exit (V4): A keeps its own management


def test_break_restored_by_a_close_back_inside(world):
    w, e = buy_world(world)
    w.store.c["1h"].append(h1(U(10), "13036"))
    e.tick(U(11, 0, 5), "13100")
    assert e.zone_entry.mv["state"] == "BREAK PENDING"
    w.store.c["1h"].append(h1(U(11), "13042"))
    e.tick(U(12, 0, 5), "13100")
    assert e.zone_entry.mv["state"] == "ADVANCING"


# ---- restart and deployment ---------------------------------------------------------------------------------------

def test_m_survives_a_restart(world):
    w, e = buy_world(world)
    zm = dict(e.zone_entry.mv)
    e2 = w.engine()
    assert e2.zone_entry.mv == zm
    assert moves(w.s, "restored after restart")


def test_deployment_with_trades_open_in_one_direction_initiates_m_from_the_most_recent(world, tmp_path):
    w = world()                                                    # switches off: a BUY trade is opened as today
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9), primary=13070)]
    w.src.choose(U(9), BUY="A")
    e = w.engine()
    e.tick(U(10, 1), "13043.5")
    assert open_dirs(e) == [("buy", "A")]
    w.s.switches.stp_sequential_movement = True                   # deployment: the switch on, the service restarted
    e2 = w.engine()
    zm = e2.zone_entry.mv
    assert zm and zm["dir"] == "BUY" and zm["origin"] == "A" and zm["cause"].startswith("deployment")
    assert zm["primary"] == "13070"
