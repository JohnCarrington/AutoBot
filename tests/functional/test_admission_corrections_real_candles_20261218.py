"""Admission corrections A, B and C (owner, 18 December 2026) on the REAL stored candles of 18 December 2026, with the
Market Intelligence and range-correction switches on and TREND_STRATEGIES_INDEPENDENT on, as in production:

  A  the 06:10 breakout buy (AT BARRIER up, the journey at Major 12810.5-12817.2) and the 08:20 slow grind sell
     (RANGING 12711.6-12803.2): admitted with the switches off ("not applied"), refused with them on, with A-3's and
     A-1's own text;
  B  the 06:10 level reversal buy (with the arrived up journey): admitted off, refused on;
  C  the level reversal's own set-ups 22 (pierce 07:25 at round number 12800, trigger 12787.8 on the 07:40 candle:
     refused as chasing in REVERSAL RISK, limit 12800.6) and 24 (pierce 07:30, trigger 12780.3 on the 08:00 candle,
     admitted in RANGING with the switch off): with the switch on, set-up 24 is refused at the kept limit.
Reads the store only; never contacts the broker. Classification only: no results."""

import tempfile
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from analyser.context import ContextBefore
from analyser.features import compute
from config.settings_loader import load_settings
from levels.current import build
from prices.indicators import Band
from rejection.watch import RejectionWatcher
from strategies.common import TREND_NOT_APPLIED, check, range_admission
from strategies.level_reversal.chase import ChaseLimits
from strategies.level_reversal.strategy import LevelReversal
from tests.functional.test_range_corrections_real_candles import PROD_20261208, store  # noqa: F401
from tests.functional.test_regime_admission_real_candles import BASE

pytestmark = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")

UTC = timezone.utc
PROGRAMME = ("MARKET_CONTEXT", "REGIME_ADMISSION", "REGIME_MANAGEMENT", "REGIME_EXHAUSTION", "RANGE_REGIME_TIMING",
             "EDGE_ENTRY", "EDGE_REACH", "TREND_STRATEGIES_INDEPENDENT")
NEW = ("BREAKOUT_AT_BARRIER_REFUSAL", "SLOW_GRIND_RANGING_REFUSAL", "REJECTION_ARRIVED_REFUSAL",
       "LEVEL_REVERSAL_CHASE_LIMIT_KEPT")


def settings(on):
    sw = dict(PROD_20261208) | {k: "on" for k in PROGRAMME} | {k: "on" if on else "off" for k in NEW}
    p = Path(tempfile.mkdtemp()) / "switches.env"
    p.write_text("".join(f"{k}={v}\n" for k, v in sw.items()))
    return load_settings(switches_from=p).for_pair("GBPUSD")


def T(h, m):
    return datetime(2026, 12, 18, h, m, tzinfo=UTC)


@pytest.fixture(scope="module")
def contexts(store):
    before = ContextBefore(settings(False), store)          # the context does not depend on the new switches
    return {t: before(t) for t in (T(6, 10), T(7, 40), T(8, 0), T(8, 20))}


A3 = "regime AT BARRIER up: continuation into the journey's destination waits until the journey continues through it"
A1 = ("regime RANGING 12711.6-12803.2: moves within the range are not a trend (continuation waits for a confirmed "
      "breakout)")


def test_the_live_regimes_are_reproduced(contexts):
    assert (contexts[T(6, 10)].regime.regime, contexts[T(6, 10)].regime.direction) == ("AT BARRIER", "up")
    assert contexts[T(7, 40)].regime.regime == "REVERSAL RISK"
    assert contexts[T(8, 0)].regime.regime == contexts[T(8, 20)].regime.regime == "RANGING"


def test_a_the_06_10_breakout_and_the_08_20_slow_grind(contexts):
    off, on = settings(False), settings(True)
    assert range_admission(off, "breakout", "buy", D("12808.1"), contexts[T(6, 10)]) == (None, TREND_NOT_APPLIED)
    assert range_admission(on, "breakout", "buy", D("12808.1"), contexts[T(6, 10)])[0] == A3
    assert range_admission(off, "slow grind", "sell", D("12782.5"), contexts[T(8, 20)]) == (None, TREND_NOT_APPLIED)
    assert range_admission(on, "slow grind", "sell", D("12782.5"), contexts[T(8, 20)])[0] == A1
    for c in contexts.values():                          # the EMA pullback: unchanged
        assert range_admission(on, "EMA pullback", "buy", D("12808.1"), c) == (None, TREND_NOT_APPLIED)


def test_b_the_06_10_level_reversal_buy(contexts):
    c = contexts[T(6, 10)]
    why, read = range_admission(settings(False), "level reversal", "buy", D("12807.5"), c)
    assert why is None and "a rejection strategy with the journey (the existing checks decide)" in read
    why, _ = range_admission(settings(True), "level reversal", "buy", D("12807.5"), c)
    assert why.startswith("regime AT BARRIER up: the journey has arrived at its destination Major 12810.5-12817.2")
    # the sell against the arrived journey keeps A-3's band (not refused by B)
    assert range_admission(settings(True), "level reversal", "sell", D("12812"), c)[0] is None


def level_reversal_candidates(s, store):
    cs = store.read_range("5m", datetime(2026, 12, 16, tzinfo=UTC), T(8, 5))
    feats = compute(cs, s)
    w, lr, out = RejectionWatcher(s, design_only=True), LevelReversal(s), []
    for c, f in zip(cs, feats):
        if c.start < T(6, 30):
            lr.candles.append(c)
            continue
        band = Band(c.start, f.middle, f.upper, f.lower) if f.upper is not None else None
        events = w.on_candle(c, band, build(s, store, c.start))
        out += [(c.start, x) for x in lr.on_candle(c, w, events) if x.direction == "sell"]
    return out


@pytest.mark.parametrize("on", [False, True])
def test_c_set_up_24_is_refused_at_the_limit_kept_from_set_up_22(store, contexts, on):
    s = settings(on)
    cands = {(t.strftime("%H:%M"), x.entry_price): x for t, x in level_reversal_candidates(s, store)}
    first, second = cands[("07:40", D("12787.8"))], cands[("08:00", D("12780.3"))]
    assert first.context["level"] == second.context["level"] == D("12800")
    assert first.context["pierce_utc"] == "2026-12-18T07:25:00Z" and second.context["pierce_utc"] == "2026-12-18T07:30:00Z"
    state = SimpleNamespace(state="emerging trend", direction="down", trend_type=None, since=None)
    chase = ChaseLimits(s)
    i1 = chase.apply(first, check(s, "GBPUSD", first, state, D("12767.6"), D("12795.9"), contexts[T(7, 40)]))
    chase.note(first, i1, contexts[T(7, 40)])
    assert not i1.allowed and "chasing after the rejection" in i1.blocked_by          # as live, both ways
    i2 = chase.apply(second, check(s, "GBPUSD", second, state, D("12767.6"), D("12795.4"), contexts[T(8, 0)]))
    if not on:
        assert i2.allowed and chase.kept == []                                         # as live: admitted
    else:
        assert [k.limit for k in chase.kept] == [D("12800.6")]
        assert not i2.allowed and "LEVEL_REVERSAL_CHASE_LIMIT_KEPT" in i2.blocked_by
