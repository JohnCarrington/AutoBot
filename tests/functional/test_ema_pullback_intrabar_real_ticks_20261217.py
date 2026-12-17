"""EMA_PULLBACK_INTRABAR on the REAL candles and the REAL broker tick log (design 02f8fc9, section 4: "tick replay =
live"): the live path (every logged tick to StrategyRunner.pullback_tick, each candle taken after its ticks) gives
exactly the EMA pullback ideas of the replay of the same candles from the same logged ticks. Reads the candle store and
the tick log only; skipped where they are not on this machine or do not cover the window."""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from analyser.market_state import MemoStore, StateTracker
from prices.model import Tick
from prices.store import CandleStore
from strategies.common import EMA_PULLBACK
from strategies.ema_pullback.ticks import TickLogSource
from strategies.replay import StrategyRunner
from tests.functional.test_ema_pullback_trend_rules import settings as ema_settings

UTC = timezone.utc
START, END = datetime(2026, 12, 16, 2, 0, tzinfo=UTC), datetime(2026, 12, 16, 12, 0, tzinfo=UTC)   # entries 03:31, 09:30, 11:51


def key(i):
    return (i.direction, i.entry_price, i.time, i.allowed)


def test_live_ticks_give_exactly_the_tick_replays_ideas(tmp_path, pretend_switches):
    s = ema_settings(tmp_path, pretend_switches, EMA_PULLBACK_INTRABAR="on", EMA_PULLBACK_CANCEL_ON_EMA21_CROSS="on",
                     STRATEGY_EMA_PULLBACK="on")
    if not (s.candles.folder / "5m").is_dir():
        pytest.skip("the real candle store is only on the server")
    src = TickLogSource.for_settings(s)
    store = CandleStore(s.candles.folder, s.candles.compress_after_days)
    candles = list(store.read_range("5m", START, END))
    if not candles or any(src(c) is None for c in candles):
        pytest.skip("the tick log does not cover the window on this machine")

    def runner():
        memo = MemoStore(store)
        tr = StateTracker(s, memo)
        tr.replay(START)
        r = StrategyRunner(s, memo, tr)
        r.tick_source = src                          # the week so far from the logged ticks where they cover it
        r.step()
        r.pullback.drop_candle_path_setups(START)    # as at start-up: both paths begin alike
        return tr, r

    # the replay: the candles, each from its logged ticks
    tr, r = runner()
    replay = []
    for c in candles:
        tr.advance(c.end)
        replay += [i for cc, i in r.step() if i.strategy == EMA_PULLBACK]
    # live: the same ticks one by one, each candle taken after its ticks
    tr, r = runner()
    r.pullback_go_live(START)
    live = []
    for c in candles:
        for t, price in src(c):
            live += [i for i, _ in r.pullback_tick(Tick(t, buy=price, sell=price))]
        tr.advance(c.end)
        assert [i for cc, i in r.step() if i.strategy == EMA_PULLBACK] == []     # live: nothing from the candle
        live += [i for i, _ in r.pullback_flush()]
    assert sorted(map(key, live)) == sorted(map(key, replay))
    armed = [n for n in r.pullback.notes if n[2].startswith("setup:")]
    print(f"ideas live {len(live)} replay {len(replay)}; setups armed {len(armed)}")
    assert armed and live                                                     # setups and entries to compare
