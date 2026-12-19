"""STP_ONE_ENTRY_PER_PHYSICAL_VISIT (owner, 18 December 2026, item 4: "Prevent duplicate same-direction entries during
the same physical zone visit across re-issued recommendations. Retain existing opposing-entry rules."; C-3 "Overlapping
zones only. Preserve the existing zone departure and revisit rules."). Off if left out.

The real order sender (paper), trade manager and records around the executor, as in test_stp_zone_entry_20261214.py;
SELL zones near 13040-13050, the quiet store at 13100 far from them. The 180 -> 181 -> 182 shape: a recommendation
traded, ended, and the same zone re-issued under a new ID (a new lineage) while price is still in the visit."""

from __future__ import annotations

from tests.functional.test_stp_zone_entry_20261214 import (U, c5, close_all, opp, trades, world,  # noqa: F401
                                                           zone_events)
from trading import stp_zone_entry as ze

ON = dict(stp_one_entry_per_physical_visit=True)


def keys(e):
    return [t.recovery["stp_plan"]["key"] for t in trades(e)]


def reissued(w, e, oid="STP-B", zone=(13040, 13050), trade="SELL", at=U(10, 5)):
    """STP-A traded at 10:00:01 and closed; STP-A ends; `oid` is published at `at` (a new lineage)."""
    e.tick(U(10, 0, 1), "13045")
    close_all(e)
    w.src.end("STP-A", "INVALIDATED", "made up")
    w.src.opps = [opp(oid, trade, zone[0], zone[1], at, primary=12900 if trade == "SELL" else 13200)]


def setup(world, **sw):
    w = world(**sw)
    w.src.opps = [opp("STP-A", "SELL", 13040, 13050, U(9), primary=12900)]
    return w, w.engine()


def test_off_a_re_issued_recommendation_enters_again_in_the_same_physical_visit(world):
    w, e = setup(world)
    reissued(w, e)
    e.tick(U(10, 6), "13045")
    assert keys(e) == ["STP-A#t1", "STP-B#t1"]                           # as today: a fresh key for the new lineage


def test_on_a_re_issued_recommendation_does_not_enter_in_the_same_physical_visit(world):
    w, e = setup(world, **ON)
    reissued(w, e)
    w.store.c["5m"].append(c5(U(10, 0), "13045"))                       # still in the zone
    e.tick(U(10, 6), "13045")
    e.tick(U(10, 7), "13044")
    assert keys(e) == ["STP-A#t1"]
    ev = [d for d in zone_events(w.s, "STP-B") if d["event"] == ze.CONSUMED]
    assert ev and "same physical visit already traded" in ev[0]["why"] and "STP-A#t1" in ev[0]["why"]


def test_on_after_a_finished_5_minute_candle_wholly_clear_it_may_enter(world):
    w, e = setup(world, **ON)
    reissued(w, e)
    w.store.c["5m"].append(c5(U(10, 0), "13045"))
    w.store.c["5m"].append(c5(U(10, 5), "13030"))                       # high 13031: more than 3 pips below 13040
    e.tick(U(10, 10, 5), "13045")
    assert keys(e) == ["STP-A#t1", "STP-B#t1"]


def test_on_a_candle_within_the_departure_distance_does_not_end_the_visit(world):
    w, e = setup(world, **ON)
    reissued(w, e)
    w.store.c["5m"].append(c5(U(10, 0), "13045"))
    w.store.c["5m"].append(c5(U(10, 5), "13038"))                       # high 13039: within 3 pips
    e.tick(U(10, 10, 5), "13045")
    assert keys(e) == ["STP-A#t1"]


def test_on_an_overlapping_zone_of_another_identity_is_the_same_physical_visit(world):
    w, e = setup(world, **ON)
    reissued(w, e, zone=(13048, 13058))                                  # overlaps 13048-13050
    e.tick(U(10, 6), "13049")
    assert keys(e) == ["STP-A#t1"]


def test_on_a_zone_that_does_not_overlap_is_not_affected(world):
    w, e = setup(world, **ON)
    reissued(w, e, zone=(13051, 13060))                                  # adjacent, no shared price (C-3)
    e.tick(U(10, 6), "13055")
    assert keys(e) == ["STP-A#t1", "STP-B#t1"]


def test_on_the_opposite_direction_is_never_affected(world):
    w, e = setup(world, **ON)
    reissued(w, e, oid="STP-BUY", trade="BUY")
    e.tick(U(10, 6), "13043.5", "13045")                                  # the ask inside the BUY zone
    assert [t.direction for t in trades(e)] == ["sell", "buy"]


def test_on_the_same_lineage_keeps_its_own_rules(world):
    """A successor of the same lineage is governed by its own keys (D-8/D-25 and the visit departure rule), unchanged."""
    w, e = setup(world, stp_zone_entry_visit_departure=True, **ON)
    e.tick(U(10, 0, 1), "13045")
    close_all(e)
    w.store.c["5m"].append(c5(U(10, 0), "13045"))
    w.store.c["5m"].append(c5(U(10, 5), "13030"))                       # departed
    e.tick(U(10, 10, 5), "13045")                                        # the lineage's own visit 2
    assert keys(e) == ["STP-A#t1", "STP-A#t1.v2"]


def test_on_it_holds_across_a_restart(world):
    w, e = setup(world, **ON)
    reissued(w, e)
    e2 = w.engine()                                                      # a new executor and sender from the journal
    close_all(e2)
    e2.tick(U(10, 6), "13045")
    assert len(trades(e2)) == 1 and keys(e2) == ["STP-A#t1"]


def test_on_a_refused_submission_does_not_count(world):
    from pathlib import Path
    w, e = setup(world, **ON)
    pause = Path(w.s.trading.pause_file)
    pause.parent.mkdir(parents=True, exist_ok=True)
    pause.write_text("")
    e.tick(U(10, 0, 1), "13045")                                         # paused: refused, not traded
    assert trades(e) == []
    pause.unlink()
    w.src.end("STP-A", "INVALIDATED", "made up")
    w.src.opps = [opp("STP-B", "SELL", 13040, 13050, U(10, 5), primary=12900)]
    e.tick(U(10, 6), "13045")
    assert keys(e) == ["STP-B#t1"]
