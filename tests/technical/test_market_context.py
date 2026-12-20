"""The Market Context (analyser/context.py, analyser/context_hourly.py; owner's approval, 8 December 2026: Phase 1 of
the market intelligence roadmap). Technical tests: the hourly corrections H-1 to H-3, the switch, the live
publication (current()), the records, and that no trading decision reads the context yet."""
import ast
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from analyser.context import FIVE, ContextUpdater, MarketContext, Recorder, current, publish, switched_on
from analyser.context import Barrier, DailyLayer, H4Layer, HourlyLayer, M5Layer
from analyser.context_hourly import FailedExtreme, HourlyClassifier, sequence_of
from config.settings_loader import load_settings
from structure_watch.classify import CORRECTION, EST_UP, RANGING, Classifier, Hourly, Swing

U = timezone.utc
T0 = datetime(2026, 12, 7, 8, 0, tzinfo=U)
ROOT = Path(__file__).resolve().parents[2]
TOL = D("3")


@pytest.fixture
def S(pretend_switches):
    return load_settings(switches_from=pretend_switches).for_pair("GBPUSD")


def sw(kind, price, hours_ago):
    t = T0 - timedelta(hours=hours_ago)
    return Swing(kind, D(str(price)), t, t + timedelta(hours=3))


# ---- H-2: equal swings are not a trend ---------------------------------------------------------------------------

def test_friday_4_december_equal_highs_are_a_range_not_a_down_trend():
    # the recorder's 20:55 reading: swing highs 13012.7 then 13010.5 (2.2 pips apart), lows 12960.3 then 12917.3
    seq, why = sequence_of((sw("high", "13012.7", 8), sw("high", "13010.5", 4)),
                           (sw("low", "12960.3", 30), sw("low", "12917.3", 11)), TOL, ())
    assert seq == "mixed" and "equal highs" in why


def test_lower_highs_and_lower_lows_beyond_the_break_distance_are_still_a_down_trend():
    seq, why = sequence_of((sw("high", "13035.6", 40), sw("high", "13012.7", 8)),
                           (sw("low", "12960.3", 30), sw("low", "12917.3", 11)), TOL, ())
    assert seq == "down" and why.startswith("lower highs and lower lows")


def test_equal_lows_make_a_range_too():
    seq, _ = sequence_of((sw("high", "13010.5", 20), sw("high", "13020.5", 4)),
                         (sw("low", "12972.8", 30), sw("low", "12975.3", 10)), TOL, ())
    assert seq == "mixed"


def test_exactly_the_break_distance_apart_counts_as_equal():
    seq, _ = sequence_of((sw("high", "100.0", 20), sw("high", "103.0", 4)),
                         (sw("low", "90.0", 30), sw("low", "95.0", 10)), TOL, ())
    assert seq == "mixed"
    seq, _ = sequence_of((sw("high", "100.0", 20), sw("high", "103.1", 4)),
                         (sw("low", "90.0", 30), sw("low", "95.0", 10)), TOL, ())
    assert seq == "up"


# ---- H-3: a failed breakout's extreme is not a higher high --------------------------------------------------------

def test_monday_7_december_the_failed_breakout_high_is_the_outer_limit_not_a_higher_high():
    failed = (FailedExtreme("up", D("13020.5"), T0 + timedelta(minutes=40), T0 + timedelta(minutes=80)),)
    highs = (sw("high", "13010.5", 60), sw("high", "13020.5", 0))
    lows = (sw("low", "12960.0", 70), sw("low", "12975.3", 10))
    seq, why = sequence_of(highs, lows, TOL, failed)
    assert seq == "mixed" and "failed breakout's extreme" in why
    assert sequence_of(highs, lows, TOL, ())[0] == "up"                # without the false breakout: a higher high


def test_a_swing_made_after_the_false_breakout_is_not_affected():
    failed = (FailedExtreme("up", D("13020.5"), T0 - timedelta(hours=30), T0 - timedelta(hours=29)),)
    highs = (sw("high", "13010.5", 60), sw("high", "13020.5", 2))       # made 27 hours after the failure
    lows = (sw("low", "12960.0", 70), sw("low", "12975.3", 10))
    assert sequence_of(highs, lows, TOL, failed)[0] == "up"


# ---- H-1: corrections from the hourly chart, not the analyser -----------------------------------------------------

class View:
    """A stand-in HourlyView: a fixed structure and a given hourly call."""

    def __init__(self, h, call="none"):
        self.h, self.c = h, call

    def at(self, t, failed):
        return self.h

    def call(self, t):
        return self.c, f"hourly call {self.c}"


UP_H = Hourly("up", (sw("high", 1.2700, 20), sw("high", 1.2750, 10)), (sw("low", 1.2650, 25), sw("low", 1.2690, 15)),
              "up")


def step(c, view, close, k):
    t = T0 + timedelta(minutes=5 * k)
    return c.step_hourly(t, D(str(close)), view, t + FIVE, False, D(str(close)), D(str(close)))


def test_a_correction_starts_from_an_hourly_close_beyond_the_middle_band_and_ends_when_it_is_back(S):
    c = HourlyClassifier(S)
    assert step(c, View(UP_H, "up"), 1.272, 0).state == EST_UP
    r = step(c, View(UP_H, "down"), 1.271, 1)
    assert (r.state, r.direction, r.trend) == (CORRECTION, "down", "up") and "hourly call down" in r.reason
    r = step(c, View(UP_H, "up"), 1.271, 2)
    assert r.state == EST_UP and "back with the trend" in r.reason


def test_the_analysers_5_minute_calls_do_not_start_a_correction(S):
    # the recorder's classifier (unchanged) goes to a correction on the analyser's call; the context's does not
    rec = Classifier(S)
    rec.step(T0, D("1.272"), UP_H, "consolidation", "none", False)
    assert rec.step(T0 + FIVE, D("1.271"), UP_H, "emerging trend", "down", False).state == CORRECTION
    ctx = HourlyClassifier(S)
    step(ctx, View(UP_H, "none"), 1.272, 0)
    assert step(ctx, View(UP_H, "none"), 1.271, 1).state == EST_UP


def test_a_false_breakout_is_remembered_and_becomes_real_after_two_closes_beyond_it(S):
    mix = Hourly("mixed", (sw("high", 1.2760, 20), sw("high", 1.2740, 10)),
                 (sw("low", 1.2680, 25), sw("low", 1.2700, 15)), "mixed")
    c = HourlyClassifier(S)
    k = 0
    for x in (1.2750, 1.2765, 1.2770, 1.2780, 1.2755, 1.2750):        # breakout above 1.2760, then 2 closes back
        r = step(c, View(mix), x, k)
        k += 1
    assert r.state == RANGING and "FALSE BREAKOUT" in r.reason
    assert [f.price for f in c.failed] == [D("1.2780")]
    assert any(e["kind"] == "failed breakout extreme" for e in r.events)
    step(c, View(mix), 1.2785, k)
    step(c, View(mix), 1.2790, k + 1)                                   # 2 closes beyond 1.2780: real again
    assert c.failed == []


def test_the_recorders_text_is_unchanged_by_the_hooks(S):
    rec = Classifier(S)
    rec.step(T0, D("1.272"), UP_H, "consolidation", "none", False)
    r = rec.step(T0 + FIVE, D("1.271"), UP_H, "emerging trend", "down", False)
    assert r.reason.startswith("the analyser calls emerging trend down against the up trend; price ")
    r = rec.step(T0 + 2 * FIVE, D("1.271"), UP_H, "emerging trend", "up", False)
    assert "the analyser calls up again" in r.reason


# ---- the context object, publication and records -------------------------------------------------------------------

def ctx(pair="GBPUSD", candle=T0, price=D("13000.0")):
    daily = DailyLayer(T0, "down", "why", None, None, None, None, None, D("77.4"), {"news": None, "trend_day": None,
                                                                                    "monday": None})
    h4 = H4Layer(T0, "BEARISH", ("e",), "CORRECTION_ACTIVE", ("c",), "start", D("12917.3"), D("118.3"), D("1.53"),
                 D("13038.6"), "a 4-hour close at or above 13038.6", D("13035.6"), D("12917.3"))
    hourly = HourlyLayer(RANGING, "none", None, D("13012.7"), D("12972.8"), None, T0, "a range", False, ())
    bars = (Barrier(D("13007.6"), D("13018"), "Major", ("pivot",), "daily R3 13007.6", ("daily R3 13007.6",), True),
            Barrier(D("12972.8"), D("12981.9"), "Major", ("structure",), "daily pivot", ("daily pivot",), True),
            Barrier(D("13027.1"), D("13037.3"), "Major", ("structure",), "swing", ("swing",), True))
    return MarketContext(pair, candle + FIVE, candle, price, D("1"), daily, D("13020.5"), D("12991.7"), h4, hourly,
                         M5Layer("trend", "up", "strong push", T0), bars)


def test_the_questions_later_phases_ask():
    c = ctx()
    assert c.nearest_barrier("buy").low == D("13007.6") and c.room("buy") == D("7.6")
    assert c.nearest_barrier("sell").high == D("12981.9") and c.room("sell") == D("18.1")
    assert c.h4_relation("buy") == "against" and c.h4_relation("sell") == "with"
    assert c.hourly_position() == 68                                   # (13000 - 12972.8) / 39.9
    assert c.today_adr_share() == D("0.37")
    inside = ctx(price=D("13010.0"))
    assert inside.room("buy") == D("0") and inside.room("sell") == D("0")
    json.dumps(c.as_dict())                                               # serialisable


def test_current_gives_the_latest_context_only_while_it_is_up_to_date(S):
    publish(ctx())
    assert current(S, T0 + FIVE + timedelta(minutes=1)).pair == "GBPUSD"
    limit = S.analyser.out_of_date_after_minutes
    assert current(S, T0 + FIVE + timedelta(minutes=limit)) is not None
    assert current(S, T0 + FIVE + timedelta(minutes=limit, seconds=1)) is None


def test_the_switch_is_off_if_left_out(S):
    assert switched_on(S) is False
    assert switched_on(SimpleNamespace(switches=SimpleNamespace(market_context=True)))


def test_the_recorder_appends_each_change_once_even_after_a_restart(S, tmp_path):
    from dataclasses import replace
    s = SimpleNamespace(market=S.market, market_context=SimpleNamespace(folder=tmp_path))
    clock = lambda: T0 + timedelta(minutes=6)                             # noqa: E731
    r = Recorder(s, clock)
    assert r.record(ctx(), []) == 4                    # the start-up line of daily, 4-hour, 5-minute and barriers
    assert r.record(ctx(), []) == 0
    later = replace(ctx(candle=T0 + FIVE), m5=M5Layer("consolidation", "none", None, T0 + FIVE))
    assert r.record(later, [(T0 + FIVE, {"kind": "state change", "detail": "x"})]) == 2
    again = Recorder(s, clock)                                            # a restart replaying the same candle
    assert again.record(later, [(T0 + FIVE, {"kind": "state change", "detail": "x"})]) == 0
    lines = [json.loads(x) for x in (tmp_path / "GBPUSD" / "context_changes.jsonl").read_text().splitlines()]
    assert len(lines) == 6 and {x["provenance"] for x in lines} == {"LIVE"}
    cur = json.loads((tmp_path / "GBPUSD" / "current.json").read_text())
    assert cur["m5"]["state"] == "consolidation" and cur["barriers"]["above"][0]["low"] == 13007.6


def test_the_updater_never_stops_the_price_service_and_withdraws_the_context(S):
    warned = []
    publish(ctx())
    u = ContextUpdater.__new__(ContextUpdater)
    u.s, u.states, u.warn, u.started = S, None, warned.append, False
    u.engine = SimpleNamespace(advance=lambda now, m5: (_ for _ in ()).throw(RuntimeError("boom")))
    u(T0 + FIVE)
    assert warned and "boom" in warned[0]
    assert current(S, T0 + FIVE) is None


# ---- integration points -----------------------------------------------------------------------------------------

def test_the_price_service_runs_it_after_the_market_states_and_before_the_trading_engine():
    src = (ROOT / "prices" / "service.py").read_text()
    assert "_after_candle(LevelsUpdater(ps, store), states, *context, *extra, *planner)" in src


TRADING = ("trading", "strategies", "safety", "orders", "trade_manager", "stp", "planner", "market_structure")


def test_only_strategy_admission_reads_the_context():
    """Phase 4 (owner, 8 December 2026): the strategies' runner and the engine take the context of the candles finished
    before an idea (analyser.context.ContextBefore), behind REGIME_ADMISSION; nothing else that decides a trade
    imports it (tests/technical/test_regime_admission.py checks the names)."""
    # O-1 (OPPORTUNITY_RECORDING; owner, 16 December 2026: "permit the approved recording-only dependency within the
    # boundary tests"): trading/opportunity.py copies what is published onto records; it decides nothing.
    # tests/functional/test_opportunity_recording_20261215.py enforces that nothing that decides a trade consumes it.
    # BREAKOUT_HOURLY_RANGE_SETUP: the breakout's setup is the SHARED hourly layer (market_structure/hourly.py; owner,
    # 20 December 2026: no independent copies of market structure), which steps the context's own engine (its hourly
    # layer only); the shared five-scale assessment (market_structure/htf.py) reads the higher layers as context only.
    readers = {"strategies/replay.py", "trading/engine.py", "trading/opportunity.py", "market_structure/hourly.py",
               "market_structure/htf.py"}
    for pkg in TRADING:
        for p in (ROOT / pkg).rglob("*.py"):
            tree = ast.parse(p.read_text())
            for n in ast.walk(tree):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                    [n.module or ""] if isinstance(n, ast.ImportFrom) else []
                if any(x.startswith("analyser.context") for x in names):
                    assert p.relative_to(ROOT).as_posix() in readers, p


def test_the_context_never_imports_stp_authority_or_the_broker():
    for name in ("context.py", "context_hourly.py"):
        src = (ROOT / "analyser" / name).read_text()
        for bad in ("stp.authorise", "stp.alignment", "planner.keeper", "planner.opportunities", "ig."):
            assert f"import {bad}" not in src and f"from {bad}" not in src
