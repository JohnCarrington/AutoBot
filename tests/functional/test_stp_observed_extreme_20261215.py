"""STP_OBSERVED_EXTREME_REFERENCE (owner, 15 December 2026: Bi of autobot_reports 76f370f; off if left out).

While the price is beyond the last confirmed 4-hour swing on a plan's side (a BUY: below the last swing low; a SELL:
above the last swing high), the observed extreme since that swing replaces it as the reference for reachability
(UNLIKELY) and for the 4-hour structure-break close. The confirmed swing keeps every other role; its confirmation is
unchanged. Once published, a recommendation's structure break stays where it was published.

Unit tests on planner/assess.py structural_reference and planner/keeper.py keep_published_structure_break; tracker
tests with scripted plans (as tests/technical/test_stp_integration.py); and the real planner on the recorded candles
at the investigation's reference moments (read only; skipped where the store is absent)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from planner.assess import ObservedExtreme, reference_words, structural_reference
from planner.keeper import keep_published_structure_break
from planner.structure import Swing
from tests.stp.harness import live_settings
from tests.technical.test_planner import C
from tests.technical.test_stp_integration import Bi, NOW, ev, ok, opps, pd, store_with

UTC = timezone.utc
ON = dict(stp_observed_extreme_reference=True)
STORE = Path("/opt/autobot/data/candles/GBPUSD/5m/2026-12-15.csv")
needs_store = pytest.mark.skipif(not STORE.exists(), reason="the recorded 15 December candles are not on this machine")
T0 = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)


def swing(kind, price, start=T0):
    return Swing(kind, D(str(price)), "4h", start, start + timedelta(hours=16), 0)


def snap(price, h4=(), h1=()):
    return SimpleNamespace(price=D(str(price)), h4=SimpleNamespace(candles=list(h4)), h1=SimpleNamespace(candles=list(h1)))


# ---- the reference (planner/assess.py structural_reference) -----------------------------------------------------------

def test_a_buy_with_price_above_the_swing_low_keeps_the_confirmed_swing():
    s = live_settings(None, **ON)
    conf = swing("low", 12897.3)
    ref, rec = structural_reference(s, snap(12905, [C("4h", T0, 4, 12900, 12910, 12897.3, 12905)]), conf, bear=False)
    assert ref is conf and rec["basis"] == "confirmed swing" and rec["price"] == "12897.3"


def test_a_buy_with_price_below_the_swing_low_uses_the_lowest_low_since_it():
    """4-hour candles from the swing's own candle, then the hourly candles after the last finished 4-hour candle."""
    s = live_settings(None, **ON)
    conf = swing("low", 12897.3)
    h4 = [C("4h", T0, 4, 12900, 12910, 12897.3, 12905), C("4h", T0 + timedelta(hours=4), 4, 12905, 12906, 12850, 12860),
          C("4h", T0 - timedelta(hours=4), 4, 12950, 12960, 12700, 12940)]          # before the swing: never used
    h1 = [C("1h", T0 + timedelta(hours=8), 1, 12860, 12862, 12813.6, 12840),
          C("1h", T0 + timedelta(hours=7), 1, 12860, 12862, 12800, 12840)]          # inside the last 4h: not double-read
    ref, rec = structural_reference(s, snap(12842.1, h4, h1), conf, bear=False)
    assert isinstance(ref, ObservedExtreme) and ref.price == D("12813.6") and ref.confirmed_price == D("12897.3")
    assert rec == {"basis": "observed extreme", "kind": "low", "price": "12813.6", "confirmed_swing": "12897.3",
                   "confirmed_swing_candle_utc": "2026-12-14T00:00:00Z",
                   "why": "price 12842.1 is below the last confirmed 4-hour swing low 12897.3"}


def test_sell_mirror_uses_the_highest_high_since_the_swing_high():
    s = live_settings(None, **ON)
    conf = swing("high", 13020.5)
    h4 = [C("4h", T0, 4, 13010, 13020.5, 13000, 13015), C("4h", T0 + timedelta(hours=4), 4, 13015, 13061.2, 13010, 13050)]
    ref, rec = structural_reference(s, snap(13045, h4, [C("1h", T0 + timedelta(hours=8), 1, 13050, 13072.4, 13040, 13045)]),
                                    conf, bear=True)
    assert ref.price == D("13072.4") and rec["basis"] == "observed extreme"
    assert rec["why"] == "price 13045 is above the last confirmed 4-hour swing high 13020.5"
    ref2, rec2 = structural_reference(s, snap(13019, h4), conf, bear=True)
    assert ref2 is conf and rec2["basis"] == "confirmed swing"


def test_the_price_itself_counts_when_it_is_beyond_every_finished_candle():
    s = live_settings(None, **ON)
    ref, _ = structural_reference(s, snap(12790, [C("4h", T0, 4, 12900, 12910, 12897.3, 12905)]), swing("low", 12897.3),
                                  bear=False)
    assert ref.price == D("12790")


def test_the_words_for_a_confirmed_swing_are_exactly_as_before():
    assert reference_words(swing("low", 12897.3)) == "the last 4-hour swing low 12897.3"
    assert reference_words(ObservedExtreme("low", D("12813.6"), T0, D("12897.3"))) == (
        "the observed low 12813.6 (price is beyond the last confirmed 4-hour swing low 12897.3; not a confirmed swing)")


# ---- the published level (planner/keeper.py keep_published_structure_break) ---------------------------------------

def inv(sb, basis="observed extreme", ref="12813.6", zb="12836.6"):
    return {"zone_break_close": zb, "structure_break_close": sb, "structure_break_timeframe": "4h",
            "structure_reference": {"basis": basis, "kind": "low", "price": ref},
            "conditions": [f"an hourly close at or below {zb}", f"a 4-hour close at or below {sb} (beyond x)", "ctx"]}


def test_a_re_plan_does_not_move_a_published_observed_structure_break():
    s = live_settings(None, **ON)
    published = inv("12810.6")
    rec = {"invalidation": inv("12790.0", ref="12793", zb="12836.1")}
    keep_published_structure_break(s, rec, published)
    i = rec["invalidation"]
    assert i["structure_break_close"] == "12810.6" and i["structure_reference"]["price"] == "12813.6"
    assert i["conditions"][1] == "a 4-hour close at or below 12810.6 (beyond x)"
    assert i["zone_break_close"] == "12836.1" and i["conditions"][0] == "an hourly close at or below 12836.1"
    assert rec["observations"]["structure_break_replan"]["structure_break_close"] == "12790.0"
    assert "structure_break_replan" not in i


def test_a_confirmed_published_level_is_not_replaced_by_an_observed_one():
    s = live_settings(None, **ON)
    rec = {"invalidation": inv("12790.0")}
    keep_published_structure_break(s, rec, inv("12894.3", basis="confirmed swing", ref="12897.3"))
    assert rec["invalidation"]["structure_break_close"] == "12894.3"


def test_two_confirmed_levels_and_the_switch_off_update_as_before():
    rec = {"invalidation": inv("12880.0", basis="confirmed swing")}
    keep_published_structure_break(live_settings(None, **ON), rec, inv("12894.3", basis="confirmed swing"))
    assert rec["invalidation"]["structure_break_close"] == "12880.0"
    rec2 = {"invalidation": inv("12790.0")}
    keep_published_structure_break(live_settings(None), rec2, inv("12810.6"))
    assert rec2["invalidation"]["structure_break_close"] == "12790.0" and "observations" not in rec2


# ---- the tracker: fixed level, then invalidation after further extension -------------------------------------------

def buy_plan(sb, ref_price):
    p = pd("BUY", zone=(13150, 13160), primary=13320)
    p["invalidation"].update(structure_break_close=str(sb), structure_reference={
        "basis": "observed extreme", "kind": "low", "price": str(ref_price), "confirmed_swing": "13190"})
    p["invalidation"]["conditions"] = ["an hourly close at or below 13147", f"a 4-hour close at or below {sb} (beyond o)"]
    return p


def sell_plan(sb, ref_price):
    p = pd("SELL", zone=(13240, 13250), primary=13170)
    p["invalidation"].update(structure_break_close=str(sb), structure_reference={
        "basis": "observed extreme", "kind": "high", "price": str(ref_price), "confirmed_swing": "13210"})
    p["invalidation"]["conditions"] = ["an hourly close at or above 13253", f"a 4-hour close at or above {sb} (beyond o)"]
    return p


@pytest.mark.parametrize("trade", ["BUY", "SELL"])
def test_the_tracker_keeps_the_published_level_and_invalidates_at_it_after_further_extension(tmp_path, trade):
    """Published with the observed extreme 13143 (BUY; SELL mirror 13257): structure break 13140 (13260). Two later
    re-plans see price extend further (observed 13123, then 13103) and would move it to 13120 (13280) and 13100
    (13300). The level stays 13140 (13260); a 4-hour close at 13138 (13262), beyond the published level but not beyond
    the re-plans' levels, invalidates it."""
    buy = trade == "BUY"
    mk = (lambda sb, r: buy_plan(sb, r)) if buy else (lambda sb, r: sell_plan(sb, r))
    first, later, latest = (mk(13140, 13143), mk(13120, 13123), mk(13100, 13103)) if buy else \
        (mk(13260, 13257), mk(13280, 13277), mk(13300, 13297))
    h4a = C("4h", NOW - timedelta(hours=4), 4, 13200, 13201, 13199, 13200)
    ok(tmp_path, store_with(NOW, h4=[h4a]), Bi(**{trade: [first]}), **ON).run(NOW)
    (o,) = opps(tmp_path)
    assert o["invalidation"]["structure_break_close"] == ("13140" if buy else "13260")
    t1 = NOW + timedelta(hours=1)
    ok(tmp_path, store_with(t1, h4=[h4a]), Bi(**{trade: [later]}), **ON).run(t1)
    (o,) = opps(tmp_path)
    assert o["invalidation"]["structure_break_close"] == ("13140" if buy else "13260")
    assert o["observations"]["structure_break_replan"]["structure_break_close"] == ("13120" if buy else "13280")
    t2 = NOW + timedelta(hours=2)
    ok(tmp_path, store_with(t2, h4=[h4a]), Bi(**{trade: [latest]}), **ON).run(t2)
    (o,) = opps(tmp_path)
    first_id = o["id"]
    assert o["invalidation"]["structure_break_close"] == ("13140" if buy else "13260")
    assert o["observations"]["structure_break_replan"]["structure_break_close"] == ("13100" if buy else "13300")
    t4 = NOW + timedelta(hours=4)
    close = 13138 if buy else 13262
    h4b = C("4h", NOW, 4, 13200, max(13201, close), min(13199, close), close)
    ok(tmp_path, store_with(t4, h4=[h4a, h4b]), Bi(**{trade: [pd(trade, no_rec="x")]}), **ON).run(t4)
    assert opps(tmp_path) == []
    ended = [e for e in ev(tmp_path) if e["event"] == "invalidated" and e["id"] == first_id]
    assert len(ended) == 1 and "structure break" in ended[0]["why"] and ("13140" if buy else "13260") in ended[0]["why"]


def test_with_the_switch_off_the_tracker_moves_the_level_as_before(tmp_path):
    h4a = C("4h", NOW - timedelta(hours=4), 4, 13200, 13201, 13199, 13200)
    ok(tmp_path, store_with(NOW, h4=[h4a]), Bi(BUY=[buy_plan(13140, 13143)])).run(NOW)
    t1 = NOW + timedelta(hours=1)
    ok(tmp_path, store_with(t1, h4=[h4a]), Bi(BUY=[buy_plan(13120, 13123)])).run(t1)
    (o,) = opps(tmp_path)
    assert o["invalidation"]["structure_break_close"] == "13120"
    assert "structure_break_replan" not in (o.get("observations") or {})


# ---- the real planner at the investigation's reference moments (read only) -----------------------------------------

def real(at, trade, on):
    from planner.assess import plan_at
    from tests.stp.harness import live_store
    s = live_settings(None, stp_opportunities=True, stp_bidirectional=True, stp_exact_destination=True,
                      stp_observed_extreme_reference=on)
    return plan_at(s, live_store(s), datetime.fromisoformat(at.replace("Z", "+00:00")), trade=trade).as_dict()


@needs_store
def test_15_december_1000_buy_is_recommended_from_the_observed_low():
    off, on = real("2026-12-15T10:00:07Z", "BUY", False), real("2026-12-15T10:00:07Z", "BUY", True)
    assert off["no_recommendation"] == ("no defensible entry zone: no support zone of at least Moderate class that is "
                                        "NEAR or PLAUSIBLE before the last 4-hour swing low 12897.3")
    assert on["no_recommendation"] is None
    assert (on["entry_zone"]["low"], on["entry_zone"]["high"], on["entry_zone"]["class"], on["reachability"]) == \
        ("12839.6", "12850", "Major", "NEAR")
    assert on["destinations"]["primary"]["price"] == "12869.1"
    assert on["invalidation"]["zone_break_close"] == "12836.6"
    assert on["invalidation"]["structure_break_close"] == "12810.6"
    assert on["invalidation"]["structure_reference"]["basis"] == "observed extreme"
    assert on["invalidation"]["structure_reference"]["price"] == "12813.6"
    for k in ("h4_last_swing", "dominant_direction", "direction_evidence", "condition", "condition_evidence"):
        assert on[k] == off[k], k                     # the confirmed swing keeps every other role


@needs_store
def test_14_december_0800_buy_is_still_refused_with_the_observed_low_named():
    on = real("2026-12-14T08:00:07Z", "BUY", True)
    assert on["no_recommendation"] == (
        "no defensible entry zone: no support zone of at least Moderate class that is NEAR or PLAUSIBLE before the "
        "observed low 12888.5 (price is beyond the last confirmed 4-hour swing low 12897.3; not a confirmed swing)")


@needs_store
def test_15_december_1000_sell_with_price_below_the_swing_high_is_unchanged():
    off, on = real("2026-12-15T10:00:07Z", "SELL", False), real("2026-12-15T10:00:07Z", "SELL", True)
    on.get("observations", {}).pop("structural_reference")
    assert on == off


@needs_store
def test_9_december_sell_mirror_price_above_the_swing_high():
    off, on = real("2026-12-09T12:00:05Z", "SELL", False), real("2026-12-09T12:00:05Z", "SELL", True)
    assert "before the last 4-hour swing high 13020.5" in off["no_recommendation"]
    ref = on["observations"]["structural_reference"]
    assert ref["basis"] == "observed extreme" and D(ref["price"]) > D("13020.5")
    if on["no_recommendation"] is None:
        assert D(on["invalidation"]["structure_break_close"]) == D(ref["price"]) + 3
        assert D(on["entry_zone"]["low"]) <= D(ref["price"])
    else:
        assert "observed high" in on["no_recommendation"] or "already reached" in on["no_recommendation"]


def test_the_executor_version_does_not_change_when_only_the_re_plan_level_moves():
    """trading/stp_zone_entry.py fingerprint (trade, zone, invalidation, destinations): unchanged by a kept level."""
    from trading.stp_zone_entry import fingerprint
    s = live_settings(None, **ON)
    base = {"trade": "BUY", "entry_zone": {"low": "12839.6", "high": "12850"}, "destinations": {"primary": {"price": "12869.1"}}}
    published = inv("12810.6")
    rec = dict(base, invalidation=dict(published))
    before = fingerprint(rec)
    rec["invalidation"] = inv("12790.0", ref="12793")
    keep_published_structure_break(s, rec, published)
    assert fingerprint(rec) == before
