"""STP_EXACT_DESTINATION (owner, 14 December 2026; defect register autobot_reports 5fbe2ee, D6): the primary destination
counts as reached only when the chart price actually reaches it: no 3-pip allowance. One rule for issuing (D-1,
planner/assess.py via planner/zones.py reached), the lifecycle (planner/keeper.py five_minute through
planner/opportunities.py: COMPLETED and "destination reached before entry") and STP structural's catch-up
(stp/authorise.py _catch_up). The functional audit's tests (test_stp_audit_20261214.py A3_01-A3_04) keep asserting
today's behaviour with the switch OFF; the same cases are inverted here with it ON, and the exact touch is shown to still
count. Near misses of 0.1 to 3.0 pips are covered; the entry-zone allowance (FC-01, T-16) is shown unchanged."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from planner.opportunities import ACTIVE, WAITING
from planner.zones import destination_touch, exact_destination, interacts, reached
from stp.authorise import authorise
from tests.technical.test_stp_integration import (AT, NOW, REJ_SELL, Bi, auth_settings, auth_store, ev, five, idea,
                                                  ok, opp, opps, pd, src, auth_state, store_with)

ON = {"stp_exact_destination": True}


def _activate_sell(tmp, **sw):
    ok(tmp, store_with(NOW), Bi(SELL=[pd()]), **sw).run(NOW)
    t = NOW + timedelta(minutes=10)
    up = [five(NOW + timedelta(minutes=5), 13230, 13241, 13229, 13238)]
    ok(tmp, store_with(t, extra5=up), Bi(SELL=[pd()]), **sw).run(t)
    assert opps(tmp)[0]["status"] == ACTIVE
    return up


# ---- the rule itself -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("short", ["0.1", "1.0", "2.9", "3.0"])
def test_a_near_miss_is_not_a_destination_touch_when_exact(short, tmp_path):
    """A SELL's destination zone 13165-13170 (primary 13170): a bid low 0.1-3.0 pips above 13170."""
    from tests.technical.test_stp_integration import KS
    c = five(NOW, 13180, 13181, D("13170") + D(short), 13175)
    assert destination_touch(KS(tmp_path), c, D(13165), D(13170), from_below=False)           # off: as before
    assert not destination_touch(KS(tmp_path, **ON), c, D(13165), D(13170), from_below=False)  # on: not reached


@pytest.mark.parametrize("low", ["13170", "13169.9", "13165"])
def test_an_exact_touch_or_beyond_is_a_destination_touch(low, tmp_path):
    from tests.technical.test_stp_integration import KS
    c = five(NOW, 13180, 13181, D(low), 13175)
    assert destination_touch(KS(tmp_path, **ON), c, D(13165), D(13170), from_below=False)


def test_a_buy_destination_mirror(tmp_path):
    from tests.technical.test_stp_integration import KS
    s = KS(tmp_path, **ON)
    assert not destination_touch(s, five(NOW, 13310, D("13319.9"), 13309, 13315), D(13320), D(13325), True)
    assert destination_touch(s, five(NOW, 13310, D("13320"), 13309, 13315), D(13320), D(13325), True)


def test_a_candle_wholly_past_the_destination_is_not_a_touch_either_way(tmp_path):
    from tests.technical.test_stp_integration import KS
    c = five(NOW, 13160, 13164, 13150, 13155)                    # wholly below a SELL's destination zone 13165-13170
    assert not destination_touch(KS(tmp_path, **ON), c, D(13165), D(13170), from_below=False)
    assert not destination_touch(KS(tmp_path), c, D(13165), D(13170), from_below=False)


def test_the_entry_zone_touch_keeps_its_approved_3_pip_allowance(tmp_path):
    """FC-01 / T-16 unchanged: the switch touches destinations only."""
    from tests.technical.test_stp_integration import KS
    c = five(NOW, 13230, 13237, 13229, 13235)                    # 3.0 short of a SELL zone bottom 13240
    assert interacts(KS(tmp_path, **ON), c, D(13240), D(13250), from_below=True)


def test_issuing_D1_uses_the_same_exact_rule(tmp_path):
    """planner/zones.py reached (assess.py D-1 admission): a near miss does not stop the recommendation being issued."""
    from tests.technical.test_stp_integration import KS
    c = five(NOW, 13180, 13181, D("13171.5"), 13175)
    assert reached(KS(tmp_path), c, D(13180), D(13165), D(13170), toward_low=True)
    assert reached(KS(tmp_path, **ON), c, D(13180), D(13165), D(13170), toward_low=True) is None
    hit = reached(KS(tmp_path, **ON), five(NOW, 13180, 13181, D("13170"), 13175), D(13180), D(13165), D(13170), True)
    assert hit and "STP_EXACT_DESTINATION" in hit


def test_the_switch_is_off_if_left_out(tmp_path):
    from tests.technical.test_stp_integration import KS
    assert exact_destination(KS(tmp_path)) is False
    assert exact_destination(SimpleNamespace()) is False


# ---- the lifecycle (A3_01 and A3_02 inverted) --------------------------------------------------------------------------

def test_A3_01_inverted_not_completed_2_9_pips_short_then_completed_at_the_primary(tmp_path):
    up = _activate_sell(tmp_path, **ON)
    t = NOW + timedelta(minutes=15)
    near = [five(NOW + timedelta(minutes=10), 13238, 13238, D("13172.9"), 13180)]
    ok(tmp_path, store_with(t, extra5=up + near), Bi(SELL=[pd()]), **ON).run(t)
    assert opps(tmp_path) and opps(tmp_path)[0]["status"] == ACTIVE            # still authorising
    assert not [e for e in ev(tmp_path) if e["event"] == "completed"]
    t2 = NOW + timedelta(minutes=20)
    hit = [five(NOW + timedelta(minutes=15), 13180, 13181, D("13170"), 13175)]  # the primary itself
    ok(tmp_path, store_with(t2, extra5=up + near + hit), Bi(SELL=[pd()]), **ON).run(t2)
    done = [e for e in ev(tmp_path) if e["event"] == "completed"]
    assert opps(tmp_path) == [] and len(done) == 1 and "13170" in done[0]["why"]


def test_A3_02_inverted_a_near_miss_before_entry_keeps_the_opportunity_and_the_zone_visit_activates_it(tmp_path):
    ok(tmp_path, store_with(NOW), Bi(SELL=[pd()]), **ON).run(NOW)
    t = NOW + timedelta(minutes=10)
    near = [five(NOW + timedelta(minutes=5), 13200, 13200, D("13172.9"), 13180)]
    ok(tmp_path, store_with(t, extra5=near), Bi(SELL=[pd()]), **ON).run(t)
    assert [o["status"] for o in opps(tmp_path)] == [WAITING]
    assert not any("destination reached before entry" in (e.get("why") or "") for e in ev(tmp_path))
    t2 = NOW + timedelta(minutes=15)
    visit = [five(NOW + timedelta(minutes=10), 13180, 13245, 13180, 13244)]
    ok(tmp_path, store_with(t2, extra5=near + visit), Bi(SELL=[pd()]), **ON).run(t2)
    assert [o["status"] for o in opps(tmp_path)] == [ACTIVE]


def test_destination_before_entry_still_ends_it_when_the_primary_is_really_reached(tmp_path):
    ok(tmp_path, store_with(NOW), Bi(SELL=[pd()]), **ON).run(NOW)
    t = NOW + timedelta(minutes=10)
    hit = [five(NOW + timedelta(minutes=5), 13200, 13200, D("13169.5"), 13180)]
    ok(tmp_path, store_with(t, extra5=hit), Bi(SELL=[pd()]), **ON).run(t)
    assert opps(tmp_path) == []
    assert any("destination reached before entry" in (e.get("why") or "") for e in ev(tmp_path))


# ---- the executor's catch-up (A3_03 and A3_04 inverted) ----------------------------------------------------------------

def test_A3_03_inverted_the_forming_candle_1_9_pips_short_does_not_end_it(tmp_path):
    partial = five(AT.replace(minute=0, second=0), 13200, 13201, D("13171.9"), 13199)
    v = authorise(auth_settings(tmp_path, **ON), auth_store(), idea("sell", REJ_SELL), AT,
                  src(auth_state(opp("SELL", (13240, 13250)))), partial=partial)
    assert v.allowed


@pytest.mark.parametrize("bid,allowed", [("13173", True), ("13170.1", True), ("13170", False), ("13169.9", False)])
def test_A3_04_inverted_the_live_bid_must_reach_the_primary_itself(tmp_path, bid, allowed):
    tick = SimpleNamespace(time=AT, sell=D(bid), buy=D(bid) + D("1.5"))
    v = authorise(auth_settings(tmp_path, **ON), auth_store(), idea("sell", REJ_SELL), AT,
                  src(auth_state(opp("SELL", (13240, 13250)))), tick=tick)
    assert v.allowed is allowed
    if not allowed:
        assert "the live price" in v.reasons[0]
