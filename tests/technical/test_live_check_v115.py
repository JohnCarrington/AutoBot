"""The live check asks a strategy only when it could open on the forming candle (specification v1.15 section 3.1: no strategy
object copied on every quote). It must never say no when the full check would have found something: on random walks, through
real setups, and forming candles of every shape, both ways of asking give the same."""
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from config.settings_loader import load_settings
from prices.model import Candle
from rejection.watch import RejectionWatcher
from strategies.replay import fork, reached
from strategies.slow_grind.strategy import SlowGrind

T, FIVE = datetime(2026, 12, 22, 7, tzinfo=timezone.utc), timedelta(minutes=5)


class Band:
    def __init__(self, m, w):
        self.middle, self.upper, self.lower = m, m + w, m - w


def candle(i, o, rng, wide):
    pts = [o + D(rng.randint(-60, 60)) / 10 for _ in range(4)]
    h, lo, c = max(pts + [o]), min(pts + [o]), pts[-1]
    x = D(rng.choice((1, 1, 1, wide)))
    return Candle("5m", T + i * FIVE, T + (i + 1) * FIVE, o + x, h + x, lo + x, c + x, o, h, lo, c)


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("design_only", [True, False])
def test_a_trigger_is_never_missed_and_nothing_changes(pretend_switches, seed, design_only):
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    rng, w = random.Random(seed), RejectionWatcher(s, design_only=design_only)
    g, price, triggers, entries, skipped = SlowGrind(s), D(13000), 0, 0, 0
    for i in range(200):
        band = Band(D(13000), D(8))
        for _ in range(4):                                  # the candle forming, as four different shapes
            p = candle(i, price, rng, 9)
            before = (len(w.events), {k: (v.stage, v.waited) for k, v in w._active.items()})
            found = [e for e in fork(w).on_candle(p, band) if e.kind == "trigger"]
            assert not found or reached(w, p)
            assert before == (len(w.events), {k: (v.stage, v.waited) for k, v in w._active.items()})
            ema = price + D(rng.randint(-20, 20)) / 10
            got = fork(g).on_candle(p, ema)
            assert tuple(x.direction for x in got) == g.reached(p)              # exact for the slow grind
            triggers += bool(found)
            entries += bool(got)
            skipped += not reached(w, p)
        c = candle(i, price, rng, 9)
        w.on_candle(c, band)
        g.on_candle(c, price)
        price = c.sell_close if abs(c.sell_close - 13000) < 25 else D(13000)
    assert triggers and entries and skipped                 # the walk had all three


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("design_only", [True, False])
def test_asking_only_when_the_answer_is_new_finds_the_same_at_the_same_moment(pretend_switches, seed, design_only):
    """A candle forming price by price: asked on every price, and asked only when could_open's parts change."""
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    rng, w, g, price, seen = random.Random(100 + seed), RejectionWatcher(s, design_only=design_only), SlowGrind(s), D(13000), 0
    band = Band(D(13000), D(8))
    for i in range(200):
        x, h, lo, wide = price, price, price, D(1)
        every, new, asked = {}, {}, None
        for step in range(12):
            x += D(rng.randint(-25, 25)) / 10
            h, lo, wide = max(h, x), min(lo, x), max(wide, D(rng.choice((1, 1, 1, 1, 1, 9))))
            p = Candle("5m", T + i * FIVE, T + (i + 1) * FIVE, price + 1, h + wide, lo + 1, x + 1, price, h, lo, x)
            def ideas():
                return ([(e.setup, e.price) for e in fork(w).on_candle(p, band) if e.kind == "trigger"]
                        + [(y.direction, y.entry_price) for y in fork(g).on_candle(p, x)])
            for k in ideas():
                every.setdefault(k, step)
            now = (reached(w, p), g.reached(p), w.spike(p))
            if any(now[:2]) and now != asked:
                for k in ideas():
                    new.setdefault(k, step)
            asked = now
        assert new == every
        seen += len(every)
        w.on_candle(p, band)
        g.on_candle(p, price)
        price = x if abs(x - 13000) < 25 else D(13000)
    assert seen > 5
