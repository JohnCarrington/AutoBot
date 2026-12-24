"""R01 and F01 of the multi-currency specification (24 December 2026, section 12): the pair's assessment is the existing
rules' own answers, worked out candle by candle, and never uses a later candle."""
import random
from datetime import timedelta
from decimal import Decimal as D

import pytest

from market_structure.pair_assessment import DOWN, UP, PairAssessment
from planner.structure import swings
from prices.calendar import MarketHours
from tests.technical.portfolio_kit import MON, SETTINGS, h1, row, settings


HOURS = MarketHours(SETTINGS.market_hours)


def walk(n=900, seed=3):
    """Hourly candles of a made-up market, only while it is open."""
    rnd, p, out, t = random.Random(seed), 12700.0, [], MON
    drift = 0
    while len(out) < n:
        if not HOURS.is_open(t):
            t += timedelta(hours=1)
            continue
        if len(out) % 30 == 0:
            drift = rnd.choice((-9, 0, 9))
        o, p = p, p + rnd.gauss(drift, 12)
        t += timedelta(hours=1)
        out.append(h1(t, round(o, 1), round(max(o, p) + rnd.random() * 9, 1), round(min(o, p) - rnd.random() * 9, 1), round(p, 1)))
    return out


def run(cs, cross=None):
    a, seen = PairAssessment(settings(), MarketHours(SETTINGS.market_hours)), []
    for k, c in enumerate(cs):
        a.five(c.end, c.sell_close, row(c.end), None)
        a.hour(c, "unresolved" if cross is None else cross[k])
        seen.append((a.ch.slow, tuple(sorted((e["kind"], e["direction"], e["cross"]) for e in a.events)),
                     None if a.move is None else (a.move.id, a.move.state, a.move.extreme, a.move.origin.price), a.atr,
                     a.channel_high, tuple((x.kind, x.price, x.candle_utc, x.known_utc) for x in a.swings[-6:])))
    return a, seen


def test_the_swings_added_one_candle_at_a_time_are_the_full_rules_swings():
    cs = walk()
    a, _ = run(cs)
    full, tail = swings(settings(), cs, "1h"), len(a.swings)
    key = lambda x: (x.candle_utc, x.kind, x.price, x.known_utc)                # noqa: E731
    assert tail > 20 and sorted(map(key, a.swings)) == sorted(map(key, full))[-tail:]


def test_a_shorter_history_gives_the_same_readings_up_to_its_end():
    cs = walk()
    _, whole = run(cs)
    for cut in (120, 333, 610):
        assert run(cs[:cut])[1] == whole[:cut]


def test_the_dollar_comparison_changes_only_the_early_turns():
    cs = walk()
    rnd = random.Random(5)
    _, plain = run(cs)
    _, crossed = run(cs, [x for _ in range(len(cs) // 9 + 1) for x in [rnd.choice(("up", "down", "unresolved"))] * 9])
    pick = lambda x: (x[0], tuple(e for e in x[1] if not e[2]), x[2])           # noqa: E731
    assert [pick(x) for x in plain] == [pick(x) for x in crossed]
    assert any(e[2] for x in crossed for e in x[1]) and not any(e[2] for x in plain for e in x[1])


def test_a_movement_keeps_its_identity_until_the_direction_turns():
    _, seen = run(walk())
    turns = sum(any(e[0] == "slow_confirmed" for e in x[1]) for x in seen)
    ids = [x[2][0] for x in seen if x[2]]
    assert turns > 3 and len(dict.fromkeys(ids)) <= turns + 1


def test_a_mirrored_market_gives_the_mirrored_readings():
    cs = walk(500)
    m = [h1(c.end, *(D(25400) - x for x in (c.sell_open, c.sell_low, c.sell_high, c.sell_close))) for c in cs]
    a, b = run(cs)[1], run(m)[1]
    flip = {UP: DOWN, DOWN: UP}
    assert [-x[0] if x[0] is not None else None for x in a] == [x[0] for x in b]
    assert [tuple(sorted((k, flip[d], c) for k, d, c in x[1])) for x in a] == [x[1] for x in b]


def test_missing_hours_stop_new_trades_until_the_channel_is_whole_again():
    cs = walk(230)
    assert run(cs)[0].gap is None                           # the weekend is not a gap
    a, _ = run(cs[:150] + cs[156:170])
    assert "6 hourly" in a.gap and not a.snapshot().data_ready
    assert run(cs[:150] + cs[156:180])[0].gap and run(cs[:150] + cs[156:181])[0].gap is None


def test_a_week_that_starts_an_hour_late_is_not_a_gap():
    cs = walk(230)
    k = next(i for i in range(1, len(cs)) if cs[i].start > cs[i - 1].end)       # the first candle after a weekend
    assert run(cs[:k] + cs[k + 1:k + 5])[0].gap is None and run(cs[:k] + cs[k + 2:k + 6])[0].gap


def test_the_obstacles_are_v115s_own_intact_recent_swings():
    """Against trading/authority.py's reading itself, at several moments."""
    from types import SimpleNamespace as N

    from trading.authority import Authority
    cs, keep = walk(900), int(settings().ema_pullback.hourly_history_candles)
    assert keep < 800
    seen = 0
    for cut in (keep + 40, 700, 801, 900):
        a, _ = run(cs[:cut])
        v = N(hours=cs[max(0, cut - keep):cut], side=settings().chart.price, s=settings(), swings=[])
        Authority._read_swings(v)
        close = cs[cut - 1].sell_close
        for d, kind, pick in ((UP, "high", min), (DOWN, "low", max)):
            ahead = [p for n, p in v.swings if kind in n and (p > close if d == UP else p < close)]
            a.row = a.row | {"1h": [None, None, None, None]}
            a.h4 = N(reading=lambda: {"ready": False})
            got = a.obstacle(d, close)
            assert (None if got is None else got[1]) == (pick(ahead) if ahead else None), (cut, d)
            seen += got is not None
    assert seen


def test_an_old_or_repeated_candle_is_refused():
    cs = walk(40)
    a, _ = run(cs)
    with pytest.raises(ValueError):
        a.hour(cs[-1])
