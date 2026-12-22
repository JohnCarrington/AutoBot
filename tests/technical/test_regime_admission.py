"""Strategy admission by the market regime (owner's approval, 8 December 2026: Phase 4 of the market intelligence
roadmap, P4-D1 to P4-D7; PD-09, P4-Q1, P4-R1). Technical tests on made-up contexts: A-1 to A-4 (P4-FAC-6 to P4-FAC-8),
the switch off (P4-FAC-1), every strategy but STP structural grouped (P-STP-IND), and what may read the regime and the
context (P4-FAC-9). The real 4-8 December entries are tested in tests/functional/test_regime_admission_real_candles.py."""
import ast
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from analyser.journey import ZoneRef
from analyser.regime import CONTINUATION, REJECTION, EdgeEvent, admission
from config.settings_loader import load_settings
from strategies.tick import TICK_STRATEGIES
from strategies import common
from strategies.common import (CONTINUATION_STRATEGIES, INDEPENDENT_OF_MARKET_INTELLIGENCE, LEVEL_REVERSAL, NOT_APPLIED,
                               REJECTION_STRATEGIES, STP_STRUCTURAL, SWITCH, Candidate, allowed,
                               check)
from tests.technical.test_trade_manager import Over

U = timezone.utc
ROOT = Path(__file__).resolve().parents[2]
TUE = datetime(2026, 12, 8, 7, 45, tzinfo=U)
NEAR = D("3")


def z(low, high, klass="Major", ref="x"):
    return ZoneRef(D(low), D(high), klass, ref)


def barrier(low, high, klass="Major", ref="x"):
    return SimpleNamespace(low=D(low), high=D(high), klass=klass, reference=ref)


TOP, BOTTOM = z("12999.1", "13010.1", ref="weekly pivot 13000.5"), z("12972.8", "12979.8", ref="daily S1 12975.3")
INNER = barrier("12987.9", "12997.9", ref="daily pivot 12997.9")


def ranging(edge=None, barriers=(INNER,), bottom=BOTTOM):
    reg = SimpleNamespace(regime="RANGING", direction="none", range_low=D("12975.3"), range_high=D("13007.0"),
                          top_zone=TOP, bottom_zone=bottom, last_edge=edge)
    return SimpleNamespace(regime=reg, barriers=list(barriers), journey=None, points_per_pip=D("1"))


def rejected_top(close="12993.3"):
    return EdgeEvent("top", "rejected", datetime(2026, 12, 8, 7, 30, tzinfo=U), D("12998.1"), 2, TOP, D(close))


def top_under_test():
    return EdgeEvent("top", "testing", datetime(2026, 12, 8, 7, 25, tzinfo=U), D("12998.1"), 2, TOP)


# ---- A-1, A-2: RANGING ---------------------------------------------------------------------------------------------

def test_a1_continuation_is_refused_inside_a_confirmed_range():
    why, _ = admission(ranging(rejected_top()), CONTINUATION, "buy", D("12991"), NEAR)
    assert "moves within the range are not a trend" in why
    why, _ = admission(ranging(rejected_top()), CONTINUATION, "sell", D("12991"), NEAR)
    assert why is not None


def test_a2_tuesday_07_45_a_sell_inside_the_inner_zone_after_the_rejection_is_chasing():
    why, read = admission(ranging(rejected_top()), REJECTION, "sell", D("12990.8"), NEAR)
    assert "past the band at the top" in why and "inner zone Major 12987.9-12997.9" in why and "chasing" in why
    assert "rejected at the top Major 12999.1-13010.1" in read


def test_a2_a_sell_still_at_the_top_during_the_test_is_admitted():
    why, read = admission(ranging(top_under_test()), REJECTION, "sell", D("12998.0"), NEAR)
    assert why is None and "the band ends at the inner zone" in read


def test_a2_the_latest_edge_event_must_be_at_the_trades_boundary():
    why, _ = admission(ranging(rejected_top()), REJECTION, "buy", D("12976"), NEAR)
    assert "a buy needs the range's latest edge event at the bottom" in why and "rejected at the top" in why
    why, _ = admission(ranging(None), REJECTION, "sell", D("13005"), NEAR)
    assert "there is none yet" in why


def test_a2_the_buy_mirrors_the_sell():
    edge = EdgeEvent("bottom", "rejected", TUE, D("12977.1"), 1, BOTTOM, D("12985.0"))
    above = barrier("12987.9", "12998.4")
    assert admission(ranging(edge, (above,)), REJECTION, "buy", D("12987.1"), NEAR)[0] is None
    assert "past the band at the bottom" in admission(ranging(edge, (above,)), REJECTION, "buy", D("12989.2"), NEAR)[0]


def test_a2_without_an_inner_zone_the_band_ends_at_the_rejections_own_close_or_line():
    c = ranging(rejected_top(close="12994.0"), barriers=())
    assert admission(c, REJECTION, "sell", D("12994.0"), NEAR)[0] is None
    why, _ = admission(c, REJECTION, "sell", D("12993.9"), NEAR)
    assert "the close that confirmed the rejection 12994" in why
    c = ranging(top_under_test(), barriers=())
    assert admission(c, REJECTION, "sell", D("12996.1"), NEAR)[0] is None                 # 12999.1 less 3 pips
    assert "the rejection line 12996.1" in admission(c, REJECTION, "sell", D("12996.0"), NEAR)[0]


def test_a2_only_zones_inside_the_range_bound_the_band():
    # a zone at or beyond the opposite edge zone is not an inner zone; Minor zones do not count
    c = ranging(rejected_top(close="12994.0"), barriers=(barrier("12970", "12976"), barrier("12990", "12995", "Minor")))
    assert admission(c, REJECTION, "sell", D("12994.5"), NEAR)[0] is None


# ---- A-3: at a journey's destination -----------------------------------------------------------------------------

def journey_ctx(regime, direction, destination=None, rejected=None, barriers=()):
    reg = SimpleNamespace(regime=regime, direction=direction)
    j = SimpleNamespace(destination=destination, rejected_at=rejected)
    return SimpleNamespace(regime=reg, journey=j, barriers=list(barriers), points_per_pip=D("1"))


def test_a3_continuation_into_the_destination_waits_for_the_journey_to_continue_through():
    c = journey_ctx("AT BARRIER", "down", destination=z("12938.7", "12950"))
    assert "continuation into the journey's destination" in admission(c, CONTINUATION, "sell", D("12940.8"), NEAR)[0]
    assert admission(c, CONTINUATION, "buy", D("12940.8"), NEAR)[0] is None               # against: existing checks
    assert admission(c, REJECTION, "sell", D("12940.8"), NEAR)[0] is None                 # with: existing checks


def test_a3_a_rejection_against_the_journey_is_positioned_against_the_rejected_zone():
    rej = {"low": 13003.8, "high": 13014.2, "class": "Major", "test": 1, "time_utc": "2026-12-04T13:50:00Z"}
    c = journey_ctx("REVERSAL RISK", "up", rejected=rej, barriers=(barrier("12989.9", "13000"),))
    assert "past the band at the top" in admission(c, REJECTION, "sell", D("12983.7"), NEAR)[0]
    assert admission(c, REJECTION, "sell", D("13001.0"), NEAR)[0] is None


# ---- A-4 and no context ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("regime, direction", [("TREND", "down"), ("EMERGING", "down"), ("CORRECTION", "up"),
                                               ("UNKNOWN", "none")])
def test_a4_no_regime_reason_in_a_trend_emerging_correction_or_unknown(regime, direction):
    c = SimpleNamespace(regime=SimpleNamespace(regime=regime, direction=direction), journey=None, barriers=[],
                        points_per_pip=D("1"))
    for group in (CONTINUATION, REJECTION):
        for side in ("buy", "sell"):
            assert admission(c, group, side, D("12940"), NEAR)[0] is None


def test_no_context_gives_no_reason_and_says_so():
    assert admission(None, CONTINUATION, "buy", D("12991"), NEAR) == (None, "no regime (the existing checks decide)")
    assert admission(SimpleNamespace(regime=None), REJECTION, "buy", D("12991"), NEAR)[0] is None


# ---- the admission path: strategies/common.py --------------------------------------------------------------------

@pytest.fixture
def S(pretend_switches):
    return load_settings(switches_from=pretend_switches).for_pair("GBPUSD")


def on(S, value=True):
    return Over(S, switches={**{k: True for k in SWITCH.values()}, "regime_admission": value})


STATE = SimpleNamespace(state="emerging trend", direction="down", trend_type=None, since=None)


def test_every_strategy_but_stp_structural_is_in_exactly_one_group():
    """P4-Q1 superseded (owner, 8 December 2026): STP structural is independent of the programme, in neither group.
    LSR and Momentum (owner, 11 December 2026: "Do not impose existing candle-based recognition, directional or exit
    logic on these strategies") are independent too: their own tick recognition only."""
    names = set(SWITCH) - set(INDEPENDENT_OF_MARKET_INTELLIGENCE)
    assert INDEPENDENT_OF_MARKET_INTELLIGENCE == (STP_STRUCTURAL, *TICK_STRATEGIES)
    assert set(CONTINUATION_STRATEGIES) | set(REJECTION_STRATEGIES) == names
    assert not set(CONTINUATION_STRATEGIES) & set(REJECTION_STRATEGIES)


@pytest.mark.parametrize("strategy", sorted(set(SWITCH) - set(INDEPENDENT_OF_MARKET_INTELLIGENCE)))
def test_the_regime_reason_reaches_every_strategy_but_stp_structural(S, strategy):
    reasons, _ = allowed(on(S), strategy, "sell", D("12990.8"), STATE, None, None, TUE, ranging(rejected_top()))
    assert any("regime RANGING 12975.3-13007" in r for r in reasons), strategy


def test_switch_off_nothing_changes(S):
    for strategy in SWITCH:
        with_ctx = allowed(on(S, False), strategy, "sell", D("12990.8"), STATE, None, None, TUE, ranging(rejected_top()))
        without = allowed(on(S, False), strategy, "sell", D("12990.8"), STATE, None, None, TUE)
        assert with_ctx[0] == without[0]
    cand = Candidate(STP_STRUCTURAL, "sell", TUE, D("12990.8"), ["x"], {})
    idea = check(on(S, False), "GBPUSD", cand, STATE, None, None, ranging(rejected_top()))
    assert not any("market regime" in st for st in idea.steps)


def test_stp_structural_gets_no_regime_reason_in_any_regime_and_the_idea_says_not_applied(S):
    """P4-Q1 superseded: the same mid-range sell the regime refuses for the level reversal is not refused for STP
    structural; its idea records that the regime was not applied."""
    for ctx in (ranging(rejected_top()), None):
        reasons, _ = allowed(on(S), STP_STRUCTURAL, "sell", D("12990.8"), STATE, None, None, TUE, ctx)
        assert not any("regime" in r for r in reasons)
    lr, _ = allowed(on(S), LEVEL_REVERSAL, "sell", D("12990.8"), STATE, None, None, TUE, ranging(rejected_top()))
    assert any("chasing after the rejection" in r for r in lr)
    idea = check(on(S), "GBPUSD", Candidate(STP_STRUCTURAL, "sell", TUE, D("12990.8"), ["x"], {}), STATE, None, None,
                 ranging(rejected_top()))
    assert "regime" not in (idea.blocked_by or "")
    assert f"market regime at entry: {NOT_APPLIED}" in idea.steps


def test_the_idea_records_what_the_regime_read(S):
    cand = Candidate(LEVEL_REVERSAL, "sell", TUE, D("12990.8"), ["x"], {})
    idea = check(on(S), "GBPUSD", cand, STATE, None, None, ranging(rejected_top()))
    assert not idea.allowed and "chasing after the rejection" in idea.blocked_by
    assert any(st.startswith("market regime at entry: regime RANGING") for st in idea.steps)
    idea = check(on(S), "GBPUSD", cand, STATE, None, None, None)
    assert "market regime at entry: no regime (the existing checks decide)" in idea.steps


# ---- what may read the regime and the context (P4-FAC-9) ---------------------------------------------------------

def imports(p):
    out = []
    for n in ast.walk(ast.parse(p.read_text())):
        if isinstance(n, ast.Import):
            out += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            out += [f"{n.module}.{a.name}" for a in n.names]
    return out


TRADING = ("trading", "strategies", "safety", "orders", "trade_manager", "stp", "planner", "market_structure")


def test_only_the_admission_path_reads_the_regime_and_the_context():
    """Phase 4's admission and, since Phase 5 (owner, 8 December 2026: P5-D1 to P5-D6), the trade's premise and its
    structural events, all through strategies/common.py; the context source in the runner and the engine."""
    allowed_reads = {"strategies/common.py": {"analyser.regime.CONTINUATION", "analyser.regime.REJECTION",
                                              "analyser.regime.admission", "analyser.regime.premise",
                                              "analyser.regime.premise_text", "analyser.regime.management_event",
                                              "analyser.regime.JOURNEY", "analyser.regime.h4_premise",
                                              "analyser.regime.exhaustion_event", "analyser.regime.reach_override",
                                              "analyser.regime.exhaustion_admission"},
                     "strategies/replay.py": {"analyser.context.ContextBefore"},
                     "trading/engine.py": {"analyser.context.ContextBefore"},
                     # O-1 (OPPORTUNITY_RECORDING; owner, 16 December 2026): the recording-only reader; nothing that
                     # decides a trade consumes what it records (tests/functional/test_opportunity_recording_20261215.py)
                     "trading/opportunity.py": {"analyser.context.ContextBefore", "analyser.context.published_before"},
                     # BREAKOUT_HOURLY_RANGE_SETUP: the breakout's setup is the SHARED hourly layer (owner, 20 December
                     # 2026: no independent copies of market structure), which steps the context's own engine (its
                     # hourly layer only); tests/functional/test_market_structure_shared_20261220.py
                     "market_structure/hourly.py": {"analyser.context.ContextEngine"},
                     # the shared five-scale assessment: context and recording only (P6-D3 level 1), producer only;
                     # it reads the Market Intelligence higher layers as context; ContextEngine only for anchor_for,
                     # the start-up warm-up's anchor (owner, 21 December 2026: "initialise the shared 5-minute
                     # structure from existing completed historical candles at startup"; Live.warmed)
                     "market_structure/htf.py": {"analyser.context.higher_layers", "analyser.context.hour_mark",
                                                 "analyser.context.ContextEngine"}}
    for pkg in TRADING:
        for p in (ROOT / pkg).rglob("*.py"):
            rel = str(p.relative_to(ROOT))
            mine = {x for x in imports(p) if x.startswith(("analyser.context", "analyser.regime", "analyser.journey"))}
            assert mine <= allowed_reads.get(rel, set()), (rel, mine)


def test_the_admission_never_reads_stp_authority_c2_or_the_broker():
    for name in ("strategies/common.py", "analyser/regime.py"):
        src = (ROOT / name).read_text()
        for bad in ("stp.authorise", "stp.alignment", "planner.keeper", "planner.opportunities", "ig."):
            assert f"import {bad}" not in src and f"from {bad}" not in src
    src = (ROOT / "analyser" / "regime.py").read_text()
    assert "stp_authorises" not in src and "stp_alignment" not in src


def test_live_the_context_of_exactly_the_candles_before_the_idea_is_used(S, monkeypatch):
    import analyser.context as context
    from analyser.context import RECENT_KEPT, ContextBefore, publish
    monkeypatch.setattr(context, "_LATEST", {})                   # this test's own publications only
    monkeypatch.setattr(context, "_RECENT", {})
    t0 = datetime(2026, 12, 8, 7, 40, tzinfo=U)
    for k in range(RECENT_KEPT + 2):                              # the last 12 are kept
        publish(SimpleNamespace(pair="GBPUSD", candle_utc=t0 + timedelta(minutes=5 * k), k=k))
    last = t0 + timedelta(minutes=5 * (RECENT_KEPT + 1))
    live = ContextBefore(S)                                       # no store: live
    assert live(last + timedelta(minutes=5)).k == RECENT_KEPT + 1  # the forming candle's ideas: the last finished
    assert live(last).k == RECENT_KEPT                            # at the close: the context before that candle
    assert ContextBefore(S)(t0) is None                           # no longer kept: no regime


def test_the_engine_gives_the_runner_the_live_context_only_with_the_switch():
    import trading.engine as eng
    src = Path(eng.__file__).read_text()
    assert 'getattr(settings.switches, "regime_admission", False)' in src
    assert "ContextBefore(settings, store if replay_end is not None else None)" in src


# ---- STP structural independent of the Market Intelligence programme (owner, 8 December 2026; P4-Q1 superseded) ---

def every_regime():
    """A context in every regime that refuses a sell somewhere: RANGING after a top rejection (A-1/A-2), AT BARRIER at
    the journey's destination (A-3), REVERSAL RISK after a rejection (A-3), and the 4-hour journey arrived at its
    destination (Phase 6 X-1)."""
    rej = {"low": 13003.8, "high": 13014.2, "class": "Major", "test": 1, "time_utc": "2026-12-04T13:50:00Z"}
    h4 = SimpleNamespace(direction="down", status="ARRIVED", destination=z("12938.7", "12950"), rejected_at=None,
                         destination_tests=1)
    at_barrier = journey_ctx("AT BARRIER", "down", destination=z("12938.7", "12950"))
    emerging = SimpleNamespace(regime=SimpleNamespace(regime="EMERGING", direction="down"), journey=None, h4_journey=h4,
                               barriers=[], points_per_pip=D("1"))
    return [ranging(rejected_top()), at_barrier,
            journey_ctx("REVERSAL RISK", "up", rejected=rej, barriers=(barrier("12989.9", "13000"),)), emerging, None]


@pytest.mark.parametrize("side, price", [("sell", "12990.8"), ("buy", "12990.8"), ("sell", "12940.8"),
                                         ("buy", "12940.8"), ("sell", "12983.7")])
def test_stp_structural_is_never_refused_by_the_programme_whatever_the_classification(S, side, price):
    """Every programme switch on (MARKET_CONTEXT, REGIME_ADMISSION, REGIME_MANAGEMENT, REGIME_EXHAUSTION): no regime
    reason for STP structural in any regime, any side; the same check refuses a subject strategy at least once."""
    from strategies.common import regime_admission
    s = Over(S, switches={**{k: True for k in SWITCH.values()}, "market_context": True, "regime_admission": True,
                          "regime_management": True, "regime_exhaustion": True})
    for c in every_regime():
        assert regime_admission(s, STP_STRUCTURAL, side, D(price), c) == (None, NOT_APPLIED)
        reasons, _ = allowed(s, STP_STRUCTURAL, side, D(price), STATE, None, None, TUE, c)
        assert not any("regime" in r or "journey" in r for r in reasons), (c, reasons)
    refused = [regime_admission(s, g, side, D(price), c)[0] for c in every_regime()
               for g in (LEVEL_REVERSAL, "slow grind")]
    assert any(refused)


def test_stp_structural_gets_no_premise_so_no_phase_5_or_6_management(S):
    from strategies.common import trade_premise
    s = Over(S, switches={**{k: True for k in SWITCH.values()}, "market_context": True, "regime_management": True,
                          "regime_exhaustion": True})
    for c in every_regime():
        assert trade_premise(s, STP_STRUCTURAL, "sell", c) is None


def test_idea_uses_one_regime_decision_for_admission_and_explanation(S, monkeypatch):
    seen = []
    def read(settings, strategy, direction, price, ctx, level=None):
        seen.append((strategy, direction, price, ctx, level))
        return "the regime refused this idea", "the same regime assessment"
    monkeypatch.setattr(common, "range_admission", read)
    ctx = ranging(rejected_top())
    cand = Candidate(LEVEL_REVERSAL, "sell", TUE, D("12990.8"), [], {"level": D("12999")})
    idea = check(on(S), "GBPUSD", cand, STATE, None, None, ctx)
    assert seen == [(LEVEL_REVERSAL, "sell", cand.entry_price, ctx, D("12999"))]
    assert "the regime refused this idea" in idea.blocked_by
    assert "market regime at entry: the same regime assessment" in idea.steps
