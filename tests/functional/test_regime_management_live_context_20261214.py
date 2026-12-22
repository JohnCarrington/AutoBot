"""D-MI-1 (owner, 14 December 2026; dx10_phase5_phase6_management_investigation_20261214.md): live, the engine's
structural trade management (Phase 5 M-2..M-5, Phase 6 X-1/X-2; REGIME_MANAGEMENT, REGIME_EXHAUSTION) is called with
the moment a finished candle ARRIVED (prices/feed.py: the wall clock, a moment after the 5-minute mark), while the
published Market Context is kept by the exact candle start (analyser/context.py publish / published_before). Before the
fix the lookup never matched, so no structural action was ever taken live; nothing said so.

These tests drive trading/engine.py Trading._structure exactly as live: the LIVE context source (ContextBefore with no
store: published_before), contexts published one candle at a time, and real-world arrival times (milliseconds and
seconds after the mark). The real case: the level reversal sell opened on Monday 14 December 2026 at 08:51:11 (journey
trade, the down journey); the regime went RANGING at the 14:15 candle (stall), so M-4 closes it at that candle's close.
Reads the real candle store only; never contacts the broker."""

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

import analyser.context as context_module
from analyser.context import ContextBefore, publish, published_before
from analyser.regime import JOURNEY
from prices.store import CandleStore
from tests.functional.test_regime_admission_real_candles import BASE, ON
from trading.engine import Trading

UTC = timezone.utc
FIVE = timedelta(minutes=5)
pytestmark = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")

# real-world arrival delays after the 5-minute mark (the stream delivers the finished candle a moment later)
ARRIVALS = (timedelta(milliseconds=412), timedelta(seconds=2, milliseconds=37), timedelta(seconds=7, microseconds=900))


def T(d, h, mi=0):
    return datetime(2026, 12, d, h, mi, tzinfo=UTC)


@pytest.fixture(scope="module")
def store():
    return CandleStore(BASE.candles.folder, BASE.candles.compress_after_days)


@pytest.fixture(autouse=True)
def clean_published():
    """The published contexts are process-wide (live: the price service's): each test starts with none."""
    with context_module._LOCK:
        saved = ({k: dict(v) for k, v in context_module._RECENT.items()}, dict(context_module._LATEST))
        context_module._RECENT.clear()
        context_module._LATEST.clear()
    yield
    with context_module._LOCK:
        context_module._RECENT.clear()
        context_module._RECENT.update(saved[0])
        context_module._LATEST.clear()
        context_module._LATEST.update(saved[1])


def managed(s, store, manager, context_source):
    """The parts of the live engine Trading._structure uses, around the real TradeManager and context source."""
    candles = SimpleNamespace(store=store)
    return SimpleNamespace(s=s, manager=manager, context_source=context_source, _structure_unmatched=False,
                           _last_candle=lambda t: Trading._last_candle(candles, t),
                           _close_price=lambda mt, now: D("12889.4"))


def settings_on(tmp_path):
    from tests.technical.test_trade_manager import Over
    return Over(ON(), trade_manager={"folder": tmp_path / "tm"},
                switches={**vars(ON().switches), "regime_management": True})


def test_the_cause_a_wall_clock_moment_never_found_the_published_context(store):
    """The root cause, on the real context of Monday 14 December 2026, 14:15 candle: found by the 5-minute mark,
    not by the moment the candle arrived."""
    replay = ContextBefore(ON(), store)
    ctx = replay(T(14, 14, 20))
    assert ctx is not None and ctx.candle_utc == T(14, 14, 15)
    publish(ctx)
    assert published_before(ON(), T(14, 14, 20)) is ctx
    for late in ARRIVALS:
        assert published_before(ON(), T(14, 14, 20) + late) is None


@pytest.mark.parametrize("late", ARRIVALS)
def test_14_december_level_reversal_sell_protected_at_the_14_15_candle_and_managed_on_the_range(store, tmp_path, late):
    """The real trade: the 08:51:11 level reversal sell's journey premise is invalidated when the regime goes RANGING
    at the 14:15 candle. Driven live: each finished candle's context published, then Trading._structure called with
    the candle's arrival time. Before the fix nothing happened all day; now M-4 closes it at the 14:15 candle."""
    from tests.technical.test_trade_manager import PretendSender, trade
    from strategies.common import LEVEL_REVERSAL, trade_premise
    from analyser.regime import EDGE
    from trade_manager.manager import CLOSE, TradeManager
    s = settings_on(tmp_path)
    replay = ContextBefore(s, store)                       # steps the Market Context on the real candles, as live
    clock = {"now": T(14, 8, 55)}
    sender = PretendSender()
    m = TradeManager(s, sender, now=lambda: clock["now"])
    t = trade(s, LEVEL_REVERSAL, "sell", t=datetime(2026, 12, 14, 8, 51, 11, tzinfo=UTC), entry="12886.4", stop="20")
    t.premise = trade_premise(s, LEVEL_REVERSAL, "sell", replay(T(14, 8, 50)))
    assert t.premise and t.premise["kind"] == JOURNEY and t.premise["journey"] == "down"
    m.add(t)
    engine = managed(s, store, m, ContextBefore(s))         # the LIVE source: published_before, no store
    end = T(14, 8, 55)
    while end <= T(14, 14, 40) and t.open:
        publish(replay(end))                               # the price service publishes before the engine runs
        clock["now"] = end + late
        Trading._structure(engine, end + late)
        end += FIVE
    # decision E (owner, 22 December 2026): consolidation during the journey protects the trade and hands it to the
    # range's edges (before: closed at this candle as invalidated)
    assert t.open and t.premise["kind"] == EDGE and t.premise["from_journey"] == "down"
    assert t.premise["read_candle_utc"] == "2026-12-14T14:15:00Z"       # handed to the range at the 14:15 candle
    assert t.premise["far_edge"] == "bottom" and t.premise["arrived"]    # then managed on its edges: arrival (M-2)
    assert t.decisions[-1].kind == "half close" and "arrived at the destination" in t.decisions[-1].why
    assert engine._structure_unmatched is False


def test_a_replay_with_exact_candle_ends_is_unchanged(store, tmp_path):
    """In a replay `now` is the candle's end exactly: flooring it changes nothing (the context source is asked for
    the same moment as before the fix)."""
    asked = []
    s = settings_on(tmp_path)
    manager = SimpleNamespace(trades={"X": SimpleNamespace(open=True, premise={"kind": JOURNEY}, reference="X")},
                              on_structure=lambda *a: asked.append(("managed", a[-1])))
    engine = managed(s, store, manager, lambda t: asked.append(("context", t)) or object())
    Trading._structure(engine, T(14, 14, 20))
    assert asked[0] == ("context", T(14, 14, 20)) and asked[1] == ("managed", T(14, 14, 20))


def test_no_matching_context_warns_once_until_it_is_found_again(store, tmp_path, caplog):
    """The second fix: an open trade with a premise and no context for the finished candle is logged as a warning,
    once until a context is found again; nothing is done to the trade."""
    s = settings_on(tmp_path)
    found = {"ctx": None}
    calls = []
    manager = SimpleNamespace(trades={"AB1": SimpleNamespace(open=True, premise={"kind": JOURNEY}, reference="AB1")},
                              on_structure=lambda *a: calls.append(a))
    engine = managed(s, store, manager, lambda t: found["ctx"])
    caplog.set_level(logging.INFO, logger="autobot.trading")
    warned = lambda: [r for r in caplog.records if r.levelno == logging.WARNING and "no Market Context" in r.message]
    Trading._structure(engine, T(14, 14, 20) + ARRIVALS[0])
    Trading._structure(engine, T(14, 14, 25) + ARRIVALS[1])
    assert len(warned()) == 1 and "AB1" in warned()[0].message and "2026-12-14 14:20 UTC" in warned()[0].message
    assert calls == []
    found["ctx"] = object()
    Trading._structure(engine, T(14, 14, 30) + ARRIVALS[0])
    assert len(calls) == 1 and engine._structure_unmatched is False
    assert any("found again" in r.message for r in caplog.records)
    found["ctx"] = None
    Trading._structure(engine, T(14, 14, 35) + ARRIVALS[2])
    assert len(warned()) == 2


def test_no_warning_without_an_open_premise_trade_or_with_the_switch_off(store, tmp_path, caplog):
    """Trades without a premise (the continuation group under TREND_STRATEGIES_INDEPENDENT, STP structural, the tick
    strategies) and REGIME_MANAGEMENT off: nothing is read and nothing is logged, as before."""
    from tests.technical.test_trade_manager import Over
    caplog.set_level(logging.INFO, logger="autobot.trading")
    asked = []
    none_with_premise = SimpleNamespace(trades={"A": SimpleNamespace(open=True, premise=None, reference="A")},
                                        on_structure=lambda *a: asked.append(a))
    Trading._structure(managed(settings_on(tmp_path), store, none_with_premise, lambda t: asked.append(t)),
                       T(14, 14, 20) + ARRIVALS[0])
    off = Over(ON(), switches={**vars(ON().switches), "regime_management": False})
    with_premise = SimpleNamespace(trades={"B": SimpleNamespace(open=True, premise={"kind": JOURNEY}, reference="B")},
                                   on_structure=lambda *a: asked.append(a))
    Trading._structure(managed(off, store, with_premise, lambda t: asked.append(t)), T(14, 14, 20) + ARRIVALS[0])
    # decision C (owner, 22 December 2026): the trade without a premise has its context read once for one (here none
    # is published, so none); nothing is managed and nothing logged
    assert asked == [T(14, 14, 20)] and not [r for r in caplog.records if r.name == "autobot.trading"]
