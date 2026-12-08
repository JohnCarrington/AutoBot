"""The market regime (analyser/regime.py; owner's approval, 8 December 2026: Phase 3 of the market intelligence roadmap,
decisions P3-D1 to P3-D5 and the ranging-market requirements PD-09). Technical tests on made-up inputs: R-2, R-3, R-6,
R-7, the range's edges (RB-1), the 5-minute state as timing (R-5), and that nothing in trading reads the regime yet
(P3-FAC-8). The real 4-8 December regime is tested in tests/functional/test_market_context_real_candles.py."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from analyser.journey import ARRIVED, REJECTED, UNDER_WAY
from analyser.regime import (AT_BARRIER, CORRECTION, EMERGING, RANGING, REVERSAL_RISK, TREND, UNKNOWN, RegimeTracker,
                             cause_of, classify, edge_zone, five_state, regime_layer)
from config.settings_loader import load_settings

U = timezone.utc
T0 = datetime(2026, 12, 7, 9, 20, tzinfo=U)
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def S(pretend_switches):
    return load_settings(switches_from=pretend_switches).for_pair("GBPUSD")


def journey(direction="up", status=UNDER_WAY, live=True, resumed=None, rejected=None):
    return SimpleNamespace(direction=direction, status=status, live=live, resumed_utc=resumed,
                           rejected_at=None if rejected is None else {"time_utc": rejected})


def zone(low, high, klass="Major", ref="R3"):
    return SimpleNamespace(low=D(str(low)), high=D(str(high)), klass=klass, reference=ref)


def higher(at, *zones, direction="BEARISH", condition="CORRECTION_ACTIVE"):
    return SimpleNamespace(at=at, barriers=list(zones), h4=SimpleNamespace(direction=direction, condition=condition))


def test_the_hourly_layer_decides_the_family():
    assert classify("ranging", "none", journey()) == (RANGING, "none")
    assert classify("not enough structure", "none", None) == (UNKNOWN, "none")
    assert classify("temporary correction", "down", None) == (CORRECTION, "up")     # the trend's direction
    assert classify("developing reversal", "down", None) == (REVERSAL_RISK, "up")   # the direction at risk
    assert classify("emerging trend", "up", None) == (EMERGING, "up")
    assert classify("established up trend", "up", journey()) == (TREND, "up")


def test_the_journey_refines_a_directional_regime():
    assert classify("emerging trend", "up", journey(status=ARRIVED)) == (AT_BARRIER, "up")
    assert classify("emerging trend", "up", journey(status=REJECTED, rejected="2026-12-07T09:40:00Z")) == \
        (REVERSAL_RISK, "up")
    # rejected before the latest resumption: that rejection is history, the resumed journey is under way
    assert classify("emerging trend", "up", journey(status=REJECTED, rejected="2026-12-04T13:50:00Z",
                                                    resumed=datetime(2026, 12, 7, 8, 40, tzinfo=U))) == (EMERGING, "up")
    assert classify("emerging trend", "up", journey(direction="down", status=ARRIVED)) == (EMERGING, "up")
    assert classify("emerging trend", "up", journey(status=ARRIVED, live=False)) == (EMERGING, "up")
    # inside RANGING the journey never changes the regime (P3-D2)
    assert classify("ranging", "none", journey(status=ARRIVED)) == (RANGING, "none")


def test_the_five_state_equivalent_r7():
    assert five_state(TREND, "up", False) == ("trend", "up")
    assert five_state(EMERGING, "down", False) == ("emerging trend", "down")
    assert five_state(AT_BARRIER, "up", False) == ("possible reversal", "down")
    assert five_state(REVERSAL_RISK, "up", False) == ("possible reversal", "down")
    assert five_state(CORRECTION, "up", False) == ("trend", "up")
    assert five_state(RANGING, "none", False) == ("ranging", "none")
    assert five_state(RANGING, "none", True) == ("consolidation", "none")
    assert five_state(UNKNOWN, "none", False) == (None, "none")


def test_every_change_carries_its_cause(S):
    r = RegimeTracker(S)
    assert r.transition(T0, RANGING, "none", ("false breakout", "FALSE BREAKOUT: 2 closes back below 13012.7"))
    assert not r.transition(T0 + timedelta(minutes=5), RANGING, "none", None)       # no change, no event
    (t, e), = r.take_events()
    assert (t, e["layer"], e["to"], e["from"], e["cause"]) == (T0, "regime", "RANGING", "UNKNOWN", "false breakout")
    assert (r.since, r.cause) == (T0, "false breakout")


def test_the_cause_is_the_hourly_event_with_the_journeys_or_the_journeys_alone():
    h = [{"kind": "state change", "detail": "breakout confirmed: 2 closes above the range top 13012.7"}]
    j = [{"kind": "arrived", "detail": "the up journey arrived at its destination Major 13007.6-13018"}]
    kind, detail = cause_of(h, j)
    assert kind == "breakout" and "arrived at its destination" in detail
    assert cause_of([], j)[0] == "arrival"
    assert cause_of([{"kind": "state change", "detail": "FALSE BREAKOUT: 2 closes back"}], [])[0] == "false breakout"
    assert cause_of([{"kind": "state change", "detail": "the emerging trend up stalled"}], [])[0] == "stall"
    assert cause_of([{"kind": "range boundaries", "detail": "x"}], []) is None


def test_the_edge_zone_is_the_major_zone_holding_the_boundary_else_the_boundary():
    z = edge_zone([zone("12999.1", "13010.1"), zone("13005", "13008", "Moderate")], D("13007.0"))
    assert (z.low, z.high, z.klass) == (D("12999.1"), D("13010.1"), "Major")
    z = edge_zone([zone("13020", "13030")], D("13007.0"))
    assert (z.low, z.high, z.klass) == (D("13007.0"), D("13007.0"), "boundary")


class Range:
    """Steps the edges of the range 12975.3 - 13007.0 with the zones of Tuesday 8 December."""

    def __init__(self, S):
        self.r = RegimeTracker(S)
        self.r.transition(T0, RANGING, "none", ("false breakout", ""))
        self.r.take_events()
        self.h = higher(T0, zone("12999.1", "13010.1", ref="weekly pivot 13000.5"),
                        zone("12972.8", "12979.8", ref="daily S1 12975.3"))
        self.n = 0

    def candle(self, high, low, close, upper="13007.0", lower="12975.3"):
        t = T0 + timedelta(minutes=5 * self.n)
        self.n += 1
        self.r.edges(t, D(high), D(low), D(close), D(upper), D(lower), self.h)
        return [e["kind"] for _, e in self.r.take_events()]


def test_a_test_of_the_top_and_its_rejection_outside_the_3_pip_distance(S):
    g = Range(S)
    assert g.candle("12998.7", "12990.5", "12997.7") == ["testing the top"]     # within 3 pips of 12999.1
    assert g.candle("12997.9", "12991.2", "12996.5") == []                      # 12996.5 is not below 12996.1
    assert g.candle("12996.0", "12992.0", "12994.4") == []                      # first close back below 12996.1
    assert g.candle("12994.7", "12992.4", "12993.2") == ["rejected at the top"]
    e = g.r.last_edge
    assert (e.edge, e.kind, e.test, e.extreme, e.zone.low) == ("top", "rejected", 1, D("12998.7"), D("12999.1"))


def test_a_new_test_needs_a_candle_wholly_clear_of_the_zone(S):
    g = Range(S)
    g.candle("12998.7", "12990.5", "12994.0")
    g.candle("12996.5", "12992.0", "12993.0")
    assert g.r.last_edge.kind == "rejected"
    assert g.candle("12997.0", "12992.0", "12993.0") == []                      # not wholly clear: no new test
    assert g.candle("12995.0", "12990.0", "12991.0") == []                      # wholly clear (below 12996.1)
    assert g.candle("12998.1", "12992.0", "12993.3") == ["testing the top"]
    assert g.r.last_edge.test == 2


def test_closes_beyond_the_edge_end_the_test_without_a_rejection(S):
    g = Range(S)
    g.candle("13001", "12996", "13000")
    assert g.candle("13012", "13004", "13011") == []                            # above 13010.1: not a rejection
    assert g.candle("13005", "12990", "12992") == []
    assert g.r.last_edge.kind == "testing"


def test_the_bottom_mirrors_the_top(S):
    g = Range(S)
    assert g.candle("12990", "12982.6", "12982.0") == ["testing the bottom"]    # within 3 pips of 12979.8
    assert g.candle("12986", "12981", "12983.5") == []                          # 12983.5 is above 12982.8: one
    assert g.candle("12988", "12984", "12986") == ["rejected at the bottom"]


def test_a_boundary_moving_inside_its_edge_zone_keeps_the_count(S):
    g = Range(S)
    g.candle("12990", "12982.6", "12984")
    g.candle("12990", "12984", "12986")
    g.candle("12990", "12984", "12986")
    assert g.r.last_edge.test == 1
    g.candle("12995", "12986", "12990", lower="12976.0")                        # still inside 12972.8 - 12979.8
    assert g.candle("12990", "12982.0", "12984", lower="12976.0") == ["testing the bottom"]
    assert g.r.last_edge.test == 2


def test_leaving_ranging_drops_the_edges(S):
    g = Range(S)
    g.candle("12998.7", "12990.5", "12997.7")
    g.r.transition(T0 + timedelta(hours=1), EMERGING, "up", ("breakout", "2 closes above 13007.0"))
    assert g.r.last_edge is None and g.r.edge_zones() == (None, None) and not g.r.tracking


def test_the_layer_carries_the_range_and_reads_the_5_minute_state_as_timing(S):
    g = Range(S)
    g.candle("12998.1", "12992.0", "12993.3")
    g.candle("12995.0", "12992.0", "12994.4")
    g.candle("12993.0", "12990.0", "12991.5")
    hourly = SimpleNamespace(state="ranging", direction="none", upper=D("13007.0"), lower=D("12975.3"))
    m5 = SimpleNamespace(state="emerging trend", direction="down")
    lay = regime_layer(g.r, hourly, g.h, D("12991.5"), False, m5)
    assert (lay.regime, lay.position, lay.range_low, lay.range_high) == (RANGING, 51, D("12975.3"), D("13007.0"))
    assert (lay.top_zone.low, lay.bottom_zone.high) == (D("12999.1"), D("12979.8"))
    assert (lay.five_state, lay.relation_to_h4, lay.h4_condition) == ("ranging", "none", "CORRECTION_ACTIVE")
    assert lay.timing_state == "emerging trend" and "a move within the range, not a new trend" in lay.disagreement
    assert "rejected at the top Major 12999.1-13010.1" in lay.describe()


def test_the_layer_relates_a_directional_regime_to_the_4_hour_journey(S):
    r = RegimeTracker(S)
    r.transition(T0, EMERGING, "up", ("breakout", ""))
    hourly = SimpleNamespace(state="emerging trend", direction="up", upper=None, lower=None)
    lay = regime_layer(r, hourly, higher(T0, direction="BEARISH"), D("12954"), False,
                       SimpleNamespace(state="emerging trend", direction="down"))
    assert (lay.relation_to_h4, lay.position, lay.last_edge) == ("against", None, None)
    assert lay.disagreement == "5-minute emerging trend down against the EMERGING up regime"
    lay = regime_layer(r, hourly, higher(T0, direction="BULLISH"), D("12954"), False, None)
    assert (lay.relation_to_h4, lay.disagreement) == ("with", None)


def test_only_the_admission_path_reads_the_regime():
    """Phase 4 (owner, 8 December 2026): strategies/common.py reads the regime's admission, behind REGIME_ADMISSION
    (tests/technical/test_regime_admission.py); nothing else in trading does."""
    for folder in ("strategies", "trading", "orders", "trade_manager", "safety", "stp", "planner"):
        for f in (ROOT / folder).rglob("*.py"):
            src = f.read_text()
            if f.relative_to(ROOT).as_posix() == "strategies/common.py":
                assert "regime_layer" not in src and 'switch_on(settings, "regime_admission")' in src
                continue
            assert "analyser.regime" not in src and "regime_layer" not in src, f"{f} reads the regime"


def test_the_regime_never_imports_stp_authority_or_the_broker():
    src = (ROOT / "analyser" / "regime.py").read_text()
    for bad in ("stp.authorise", "stp.alignment", "planner.keeper", "planner.opportunities", "planner.panel", "ig."):
        assert f"import {bad}" not in src and f"from {bad}" not in src
    assert "PLANNER_AUTHORISES" not in src
