"""STP_MINIMUM_ZONE_WIDTH (owner, 14 December 2026, OD-Z3; off if left out): planner/assess.py executable_width.
A chosen entry zone narrower than [planner] min_executable_zone_pips (3) is published extended symmetrically about its
centre; its levels, class, reference, targets and invalidation stay as built; the structural edges are kept; a widening
that would reach the zone break or the nearest destination is not made and is recorded. Deterministic."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal as D

from planner.assess import Plan, executable_width
from planner.zones import MAJOR, MapLevel, PRIORITY, Zone
from tests.stp.harness import live_settings

T = datetime(2026, 12, 11, 1, 0, tzinfo=timezone.utc)


def lv(price, name="daily S2"):
    return MapLevel(D(price), name, "pivots", "daily", PRIORITY[0], T, True, True)


def zone(low, high, *prices):
    ms = [lv(p) for p in (prices or (low, high))]
    return Zone(D(low), D(high), ms, ["pivots", "structure"], MAJOR, True, reference=ms[0])


def plan(z):
    p = Plan("GBPUSD", T, T, True, "BEARISH", [], "CONTINUATION", [])
    p.zone = z
    p.invalidation = {"zone_break_close": "x"}
    return p


ON = dict(stp_minimum_zone_width=True)


def test_a_zero_width_sell_zone_is_published_three_pips_wide_about_its_level():
    """11 Dec 147: four levels at 12917.3. Zone break 12920.3 (3 pips above the structural top), intermediate
    destination 12890-12895."""
    s = live_settings(None, **ON)
    z = zone("12917.3", "12917.3", "12917.3", "12917.3")
    p = plan(z)
    executable_width(s, p, z, True, D("12920.3"), zone("12890", "12895"))
    w = p.zone
    assert (w.low, w.high) == (D("12915.8"), D("12918.8"))
    assert w.structural == (D("12917.3"), D("12917.3"))
    assert [m.price for m in w.members] == [m.price for m in z.members] and w.klass == z.klass
    assert w.reference is z.reference
    d = w.as_dict()
    assert (d["low"], d["high"], d["structural_low"], d["structural_high"]) == ("12915.8", "12918.8", "12917.3", "12917.3")
    ob = p.observations["executable_width"]
    assert ob["widened"] is True and ob["published"] == ["12915.8", "12918.8"]
    assert ob["room_to_zone_break_pips"] == "1.5" and ob["room_to_destination_pips"] == "20.8"
    assert p.invalidation == {"zone_break_close": "x"}                    # invalidation untouched


def test_a_narrow_zone_is_extended_to_the_minimum_and_a_wide_one_is_unchanged():
    s = live_settings(None, **ON)
    z = zone("12917.3", "12918.1")
    p = plan(z)
    executable_width(s, p, z, True, D("12921.1"), zone("12890", "12895"))
    assert (p.zone.low, p.zone.high) == (D("12916.2"), D("12919.2"))
    z3 = zone("12917.0", "12920.0")
    p3 = plan(z3)
    executable_width(s, p3, z3, True, D("12923"), zone("12890", "12895"))
    assert p3.zone is z3 and "executable_width" not in p3.observations
    assert z3.as_dict().get("structural_low") is None


def test_the_switch_off_changes_nothing():
    s = live_settings(None)
    z = zone("12917.3", "12917.3")
    p = plan(z)
    executable_width(s, p, z, True, D("12920.3"), zone("12890", "12895"))
    assert p.zone is z and p.observations == {}


def test_a_widening_that_would_reach_the_nearest_destination_is_not_made_and_is_recorded():
    """SELL zone 12917.3 with the intermediate destination zone 12912-12916.5: the extension to 12915.8 would reach it."""
    s = live_settings(None, **ON)
    z = zone("12917.3", "12917.3")
    p = plan(z)
    executable_width(s, p, z, True, D("12920.3"), zone("12912", "12916.5"))
    assert p.zone is z
    ob = p.observations["executable_width"]
    assert ob["widened"] is False and ob["conflict"] == ["the destination zone 12912-12916.5"]


def test_a_widening_that_would_reach_the_zone_break_is_not_made_and_is_recorded():
    """The break 1 pip above the structural top (a planner break_beyond_pips of 1): the extension to +1.5 would reach it."""
    s = live_settings(None, **ON)
    z = zone("12917.3", "12917.3")
    p = plan(z)
    executable_width(s, p, z, True, D("12918.3"), zone("12890", "12895"))
    assert p.zone is z
    assert p.observations["executable_width"]["conflict"] == ["the zone break 12918.3"]


def test_buy_mirror():
    """BUY zone 13024.2-13025.2 (1 pip), zone break 13021.2 below, intermediate destination 13040-13045 above."""
    s = live_settings(None, **ON)
    z = zone("13024.2", "13025.2")
    p = plan(z)
    executable_width(s, p, z, False, D("13021.2"), zone("13040", "13045"))
    assert (p.zone.low, p.zone.high) == (D("13023.2"), D("13026.2"))
    z2 = zone("13024.2", "13025.2")
    p2 = plan(z2)
    executable_width(s, p2, z2, False, D("13023.5"), zone("13040", "13045"))
    assert p2.zone is z2 and p2.observations["executable_width"]["conflict"] == ["the zone break 13023.5"]


def test_the_widened_zone_is_what_the_executor_trades():
    """The published edges are the zone's low/high: a bid 1.4 pips above the structural level is inside the published
    zone (executable), 1.6 is not."""
    s = live_settings(None, **ON)
    z = zone("12917.3", "12917.3")
    p = plan(z)
    executable_width(s, p, z, True, D("12920.3"), zone("12890", "12895"))
    low, high = D(p.zone.as_dict()["low"]), D(p.zone.as_dict()["high"])
    assert low <= D("12918.7") <= high and not (low <= D("12918.9") <= high)


def test_the_planner_itself_on_the_recorded_candles_11_december_0100_sell_147():
    """The real planner (plan_at) at 147's publication, on the recorded candles (read only): off, the zero-width zone
    12917.3 exactly as published; on, 12915.8-12918.8 with the same zone break and primary."""
    from planner.assess import plan_at
    from tests.stp.harness import live_store
    t = datetime(2026, 12, 11, 1, 0, 8, tzinfo=timezone.utc)
    out = {}
    for on in (False, True):
        s = live_settings(None, stp_opportunities=True, stp_bidirectional=True, stp_minimum_zone_width=on)
        out[on] = plan_at(s, live_store(s), t, trade="SELL").as_dict()
    off, on = out[False], out[True]
    assert (off["entry_zone"]["low"], off["entry_zone"]["high"]) == ("12917.3", "12917.3")
    assert (on["entry_zone"]["low"], on["entry_zone"]["high"]) == ("12915.8", "12918.8")
    assert (on["entry_zone"]["structural_low"], on["entry_zone"]["structural_high"]) == ("12917.3", "12917.3")
    assert on["invalidation"] == off["invalidation"] and on["destinations"] == off["destinations"]
    assert on["entry_zone"]["levels"] == off["entry_zone"]["levels"]
