"""STP_PUBLICATION_ENTRY (research brief of 13 December 2026; autobot_reports stp_execution_20261213.md): STP
structural's second entry, at the publication of an opportunity of a listed type. Technical tests; contacts nobody.

  * the switch: off if left out; off or STP opportunity types separated by commas; anything else refused;
  * off: the strategy's candidates are exactly the rejection entry's (no publication offer);
  * on: one offer per publication (issued, or back to Watch & Wait after a failed breakout) during the candle read or
    the one before it, for the listed types only, never for a live opportunity published earlier; the finished candle
    uses its open, a fork (the forming candle, live) its latest price, and the two share the offers;
  * the offer goes through the unchanged entry check: the executable price inside the zone, the frozen plan."""

from datetime import timedelta
from decimal import Decimal as D

import pytest

from config.switches import OPTIONAL, SWITCHES, _stp_types
from strategies.common import BUY, SELL, STP_STRUCTURAL, Idea
from strategies.stp_structural.strategy import StpStructural, entry_check
from tests.technical.test_stp_structural_20261207 import (NOW, S, State, Store, candles_sell, cdl, opp,  # noqa: F401
                                                          tick)
from tests.technical.test_trade_manager import WED


def on(S, types=("corrective reversal",)):
    S.sections["switches"].stp_publication_entry = types
    return S


def published(at, event="waiting", **kw):
    """A live opportunity whose own history says it was published (issued) at `at`."""
    t = at.strftime("%Y-%m-%dT%H:%M:%SZ")
    return opp(created_utc=t, history=[{"time_utc": t, "event": "created", "status": "CANDIDATE"},
                                       {"time_utc": t, "event": event, "status": "WAITING"}], **kw)


def pubs(cands):
    return [c for c in cands if c.context.get("stp_entry") == "publication"]


# ---- the switch -----------------------------------------------------------------------------------------------------

def test_the_switch_is_off_if_left_out():
    assert OPTIONAL["STP_PUBLICATION_ENTRY"] == "off"
    assert SWITCHES["STP_PUBLICATION_ENTRY"][0] == "stp_publication_entry"
    assert _stp_types("off") == () and _stp_types(" OFF ") == ()


@pytest.mark.parametrize("v, want", [("corrective reversal", ("corrective reversal",)),
                                     ("corrective reversal, countertrend reversal",
                                      ("corrective reversal", "countertrend reversal")),
                                     ("Healthy-trend pullback", ("healthy-trend pullback",))])
def test_the_switch_takes_stp_opportunity_types(v, want):
    assert _stp_types(v) == want


@pytest.mark.parametrize("v", ["on", "", "corrective", "corrective reversal,corrective reversal", "breakout"])
def test_the_switch_refuses_anything_else(v):
    with pytest.raises(ValueError):
        _stp_types(v)


# ---- off: exactly as before --------------------------------------------------------------------------------------------

def test_off_no_publication_offer_and_the_rejection_entry_unchanged(S):
    strat = StpStructural(S, None)
    o = published(WED + timedelta(seconds=7))
    got = [c for k in candles_sell(WED) for c in strat.on_candle(k, {"opportunities": [o]})]
    assert pubs(got) == [] and len(got) == 1 and got[0].context["rejection_candle"] == "2026-11-04T10:00:00Z"


# ---- on --------------------------------------------------------------------------------------------------------------

def test_on_one_offer_at_the_publication_at_the_candles_open(S):
    strat = StpStructural(on(S), None)
    c0 = cdl(WED, 13400, 13401, 13398, 13399)
    st = {"opportunities": [published(WED + timedelta(seconds=7))]}
    got = pubs(strat.on_candle(c0, st))
    assert len(got) == 1
    g = got[0]
    assert g.strategy == STP_STRUCTURAL and g.direction == SELL and g.entry_price == D("13400") and g.time == WED
    assert g.context == {"rejection_candle": "2026-11-04T10:00:00Z", "stp_candidates": ["STP-T-1"],
                         "stp_entry": "publication"}
    c1 = cdl(WED + timedelta(minutes=5), 13399, 13400, 13397, 13398)
    assert pubs(strat.on_candle(c1, st)) == []                         # once per publication


def test_on_the_fork_offers_at_the_latest_price_and_shares_the_offer(S):
    strat = StpStructural(on(S), None)
    st = {"opportunities": [published(WED + timedelta(seconds=7))]}
    forming = cdl(WED, 13400, 13401, 13398, 13398.6)
    got = pubs(strat.fork().on_candle(forming, st))
    assert len(got) == 1 and got[0].entry_price == D("13398.6")
    assert pubs(strat.on_candle(cdl(WED, 13400, 13401, 13396, 13397), st)) == []   # the finished candle: offered already


def test_on_only_the_listed_types(S):
    strat = StpStructural(on(S, ("countertrend reversal",)), None)
    st = {"opportunities": [published(WED + timedelta(seconds=7))]}               # a corrective reversal
    assert pubs(strat.on_candle(cdl(WED, 13400, 13401, 13398, 13399), st)) == []
    o = published(WED + timedelta(seconds=7), opportunity=None)                    # unlabelled: never
    assert pubs(StpStructural(on(S, ("corrective reversal",)), None).on_candle(cdl(WED, 13400, 13401, 13398, 13399),
                                                                               {"opportunities": [o]})) == []


def test_on_not_for_an_opportunity_published_earlier_nor_one_not_live(S):
    strat = StpStructural(on(S), None)
    old = published(WED - timedelta(minutes=10))
    assert pubs(strat.on_candle(cdl(WED, 13400, 13401, 13398, 13399), {"opportunities": [old]})) == []
    broken = published(WED + timedelta(seconds=7), status="BROKEN")
    assert pubs(strat.on_candle(cdl(WED, 13400, 13401, 13398, 13399), {"opportunities": [broken]})) == []


def test_on_a_failed_breakout_is_a_new_publication(S):
    strat = StpStructural(on(S), None)
    o = published(WED - timedelta(hours=2))
    o["history"].append({"time_utc": "2026-11-04T10:00:00Z", "event": "failed breakout", "status": "ACTIVE"})
    got = pubs(strat.on_candle(cdl(WED, 13400, 13401, 13398, 13399), {"opportunities": [o]}))
    assert len(got) == 1


def test_on_a_buy_is_the_mirror(S):
    strat = StpStructural(on(S), None)
    o = published(WED + timedelta(seconds=7), trade="BUY",
                  invalidation={"zone_break_close": "13392", "structure_break_close": "13350"},
                  destinations={"intermediate": {"price": "13408"},
                                "primary": {"price": "13420", "zone": {"low": "13420", "high": "13425"}},
                                "extended": {"price": "13440"}})
    got = pubs(strat.on_candle(cdl(WED, 13400, 13401, 13398, 13399), {"opportunities": [o]}))
    assert len(got) == 1 and got[0].direction == BUY


# ---- the unchanged entry check ------------------------------------------------------------------------------------

def idea_from(c, price):
    return Idea("GBPUSD", STP_STRUCTURAL, c.direction, NOW, D(price), "trend", "down", None, "sell side", ["x"], True,
                "", dict(c.context))


def test_the_offer_passes_the_entry_check_inside_the_zone_and_freezes_the_plan(S):
    strat = StpStructural(on(S), None)
    o = published(WED + timedelta(seconds=7))
    c = pubs(strat.on_candle(cdl(WED, 13400, 13401, 13398, 13399), {"opportunities": [o]}))[0]
    e = entry_check(S, Store(), idea_from(c, "13400"), NOW, State(o), (D("13400"), D("13401.5")),
                    cdl(WED, 13400, 13401, 13398, 13399), tick())
    assert e.ok and e.plan["opportunity"] == "STP-T-1" and e.plan["key"].endswith("#t1")


def test_the_offer_is_refused_outside_the_zone(S):
    strat = StpStructural(on(S), None)
    o = published(WED + timedelta(seconds=7))
    k = cdl(WED, 13390, 13396, 13388, 13389)               # the candle reached the zone; the price at publication not
    c = pubs(strat.on_candle(k, {"opportunities": [o]}))[0]
    e = entry_check(S, Store(), idea_from(c, "13390"), NOW, State(o), (D("13390"), D("13391.5")), k, tick())
    assert not e.ok and "outside the entry zone" in e.reasons[0]


def test_the_offer_is_refused_when_the_candle_never_reached_the_zone(S):
    strat = StpStructural(on(S), None)
    o = published(WED + timedelta(seconds=7))
    k = cdl(WED, 13390, 13391, 13388, 13389)
    c = pubs(strat.on_candle(k, {"opportunities": [o]}))[0]
    e = entry_check(S, Store(), idea_from(c, "13390"), NOW, State(o), (D("13390"), D("13391.5")), k, tick())
    assert not e.ok and "no live STP SELL opportunity whose zone the rejection candle" in e.reasons[0]
