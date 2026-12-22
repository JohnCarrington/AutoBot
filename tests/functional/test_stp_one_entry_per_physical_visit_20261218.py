"""The physical-visit rule, independent of the sequential movement's own
eligibility rules. The previously traded zone is entered by the real
sequential executor; the cross-lineage guard is then checked separately.
"""
from decimal import Decimal as D

import pytest

from tests.functional.test_stp_sequential_movement_20261219 import buy_world, world  # noqa: F401
from tests.functional.test_stp_zone_entry_20261214 import U, c5, close_all, trades


def check(e, oid="B", direction="buy", low="13040", high="13050", at=U(10, 6)):
    return e.zone_entry._same_visit_traded({"id": oid}, direction, D(low), D(high), at)


@pytest.fixture
def entered(world):
    w, e = buy_world(world)
    assert len(trades(e)) == 1
    close_all(e)
    w.store.c["5m"].append(c5(U(10), "13045"))
    return w, e


def test_reissued_zone_does_not_enter_same_physical_visit(entered):
    w, e = entered
    hit = check(e)
    assert hit and hit["key"] == "A#t1"


def test_after_finished_candle_wholly_clear(entered):
    w, e = entered
    w.store.c["5m"].append(c5(U(10, 5), "13030"))
    assert check(e, at=U(10, 10, 5)) is None


def test_candle_within_departure_distance_does_not_end_visit(entered):
    w, e = entered
    w.store.c["5m"].append(c5(U(10, 5), "13038"))
    assert check(e, at=U(10, 10, 5)) is not None


def test_overlapping_zone_other_identity(entered):
    _, e = entered
    assert check(e, low="13048", high="13058") is not None


def test_nonoverlapping_zone(entered):
    _, e = entered
    assert check(e, low="13051", high="13060") is None


def test_opposite_direction_is_not_affected(entered):
    _, e = entered
    assert check(e, direction="sell") is None


def test_same_lineage_keeps_own_visit_keys(entered):
    _, e = entered
    assert check(e, oid="A") is None


def test_holds_across_restart(entered):
    w, _ = entered
    e2 = w.engine()
    assert check(e2) is not None


def test_refused_submission_does_not_count(world):
    from pathlib import Path
    from tests.functional.test_stp_zone_entry_20261214 import opp
    w = world()
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9), primary=13070)]
    w.src.choose(U(9), BUY="A")
    e = w.engine()
    pause = Path(w.s.trading.pause_file)
    pause.parent.mkdir(parents=True, exist_ok=True)
    pause.write_text("")
    e.tick(U(10, 1), "13043.5")
    assert not trades(e)
    assert check(e) is None
