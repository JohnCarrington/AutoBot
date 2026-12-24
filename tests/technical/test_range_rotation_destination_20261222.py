"""The rotation destination (owner, 22 December 2026: "Build the rotation destination display and record release";
"Complete the agreed rotation destination work within the existing components, without additional switches"): inside a
range Market Intelligence recognises, a movement's destination is the opposite edge; the room to it; "reached" when
Market Intelligence's latest edge event is at that edge. In the PMA reading (R1), the structural opportunity record
(R2) and the open positions in pma.json (M1). Display and record only; no switch; no verdict changes."""

import ast
import inspect
from datetime import datetime, timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS

from pma import direction as P
from pma import opportunity as O
from tests.technical.test_pma_direction_20261221 import T, mi, ob, r

UTC = timezone.utc


def ranging(edge=None, kind="testing", test=8, at=datetime(2026, 12, 22, 1, 15, tzinfo=UTC)):
    m = mi()
    m.regime = NS(regime="RANGING", range_low=D("12756.5"), range_high=D("12793.1"),
                  last_edge=None if edge is None else NS(edge=edge, kind=kind, test=test, extreme=D("12757.8"),
                                                          time_utc=at))
    return m


def test_r1_a_rotation_toward_an_edge_not_yet_reached():
    m = r(ob(leg="down", reading="down", price="12783.4"), ranging("top", "rejected", 1))["materialising"]
    assert (m["category"], m["direction"], m["destination"]) == (P.ROTATION, "down", "12756.5")
    assert m["destination_room"] == "26.9" and m["destination_reached"] is False


def test_r1_a_rotation_whose_destination_is_already_being_tested():
    m = r(ob(leg="down", reading="down", price="12764.3"), ranging("bottom"))["materialising"]
    assert m["destination_reached"] is True and "already reached" in m["why"] and "test 8" in m["why"]


def test_r1_the_verdict_is_unchanged_by_it():
    a = r(ob(leg="down", reading="down", price="12764.3"), ranging("bottom"))
    assert P.verdict(a, "sell")["outcome"] == "supported" and P.verdict(a, "buy")["outcome"] == "contradicted"


def test_range_destination_for_either_side_and_outside_a_range():
    m = ranging("bottom")
    up = P.range_destination(m, "buy", "12764.3", 1)
    down = P.range_destination(m, "sell", "12764.3", 1)
    assert (up["destination"], up["room_pips"], up["reached"]) == ("12793.1", "28.8", False)
    assert (down["destination"], down["room_pips"], down["reached"]) == ("12756.5", "7.8", True)
    assert P.range_destination(m, "sell", "12750.0", 1)["beyond"] == "bottom"
    assert P.range_destination(mi(state="established trend", hdir="down"), "sell", "12764.3", 1) is None
    assert P.range_destination(None, "sell", "1", 1) is None


def test_r2_the_record_carries_it_with_the_ratio_to_it():
    m = ranging("bottom")
    a = O.assess("sell", "12764.3", "12779.3", "12744.3", NS(barriers=(), hourly=None, h4=None, journey=None),
                 ppp=1, range_dest=P.range_destination(m, "sell", "12764.3", 1))
    rd = a["information"]["range_destination"]
    assert rd["room_pips"] == "7.8" and rd["reached"] is True and rd["rr_to_destination"] == "0.5"
    assert a["available_rr"] == "1.3"                   # O1's reward stays Major-zone and own-target only


def _recorder(premise=None):
    from trading.prospective_recording import ProspectiveRecorder
    rec = ProspectiveRecorder.__new__(ProspectiveRecorder)
    rec.s = NS(market=NS(points_per_pip="1"), switches=NS())
    rec.warned = True
    m = ranging("bottom", at=datetime(2026, 12, 22, 2, 45, tzinfo=UTC))
    rec.e = NS(context_source=NS(last=(None, m)), manager=NS(trades={"AB1": NS(premise=premise)}))
    return rec


def _trade(opened):
    return NS(reference="AB1", direction="sell", opened_at=opened)


def test_m1_an_open_trade_shows_its_destination_and_what_the_existing_management_does_there():
    rec = _recorder()
    rot = rec._rotation(_trade(datetime(2026, 12, 22, 2, 35, tzinfo=UTC)), {"immediate": {"price": "12754.3"}})
    assert rot["destination"] == "12756.5" and rot["at_destination_since_open"] is True
    dm = rot["destination_management"]
    assert dm["event"].startswith("M-2 arrival") and dm["acts_on_this_trade"] is False and "no premise" in dm["why"]


def test_m1_an_edge_event_before_the_open_is_not_an_arrival_and_a_premise_trade_is_named():
    rec = _recorder(premise={"side": "sell"})
    rot = rec._rotation(_trade(datetime(2026, 12, 22, 3, 0, tzinfo=UTC)), {"immediate": {"price": "12760.0"}})
    assert rot["at_destination_since_open"] is False and rot["destination_management"]["event"] is None
    assert rot["destination_management"]["acts_on_this_trade"] is True


def test_no_switch_and_only_the_recorder_reads_the_pma():
    import pathlib
    import re
    from config.switches import SWITCHES
    assert not [k for k in SWITCHES if "ROTATION" in k or "RANGE_DESTINATION" in k]
    root = pathlib.Path(__file__).resolve().parents[2]
    for f in ("safety/rules.py", "strategies/common.py", "orders/sender.py", "trading/engine.py",
              "trade_manager/manager.py", "analyser/regime.py"):
        text = (root / f).read_text()
        assert not re.search(r"^\s*(from pma[. ]|import pma\b(?!_))", text, re.M)   # read through the one assessment only
