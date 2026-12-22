"""The trend strategies independent of the market regime (owner, 9 December 2026: P-TREND-IND, C-1) on the REAL stored
candles of 8 and 9 December, with production's switches of the consolidated release (every Market Intelligence and
range-correction switch on):

  - off (as deployed): the regime refuses the 12:30 slow grind sell, the 14:30 breakout buy, and the 19:20 breakout
    and EMA pullback buys exactly as the live decisions recorded; the 03:05 EMA pullback buy gets its journey premise
    (destination Major 13027.6-13037.3), as live;
  - on: none of them gets a regime reason ("not applied") or a premise;
  - on: the 14:45 level reversal sell keeps its refusal, and STP structural is unchanged.
Reads the store only; never contacts the broker. Classification only: no results."""

import tempfile
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from analyser.context import ContextBefore
from config.settings_loader import load_settings
from strategies.common import (NOT_APPLIED, TREND_NOT_APPLIED, range_admission, regime_admission, trade_premise)
from tests.functional.test_range_corrections_real_candles import PROD_20261208, store  # noqa: F401
from tests.functional.test_regime_admission_real_candles import BASE

pytestmark = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")

PROGRAMME = ("MARKET_CONTEXT", "REGIME_ADMISSION", "REGIME_MANAGEMENT", "REGIME_EXHAUSTION", "RANGE_REGIME_TIMING",
             "EDGE_ENTRY", "EDGE_REACH")


def settings(independent):
    sw = dict(PROD_20261208) | {k: "on" for k in PROGRAMME} | \
        {"TREND_STRATEGIES_INDEPENDENT": "on" if independent else "off"}
    p = Path(tempfile.mkdtemp()) / "switches.env"
    p.write_text("".join(f"{k}={v}\n" for k, v in sw.items()))
    return load_settings(switches_from=p).for_pair("GBPUSD")


def T(d, h, m):
    return datetime(2026, 12, d, h, m, tzinfo=timezone.utc)


A1 = "regime RANGING 12977.1-13007: moves within the range are not a trend (continuation waits for a confirmed breakout)"
A3 = "regime AT BARRIER up: continuation into the journey's destination waits until the journey continues through it"
REFUSED_LIVE = [(T(8, 12, 30), "slow grind", "sell", "12979.1", A1),
                (T(8, 14, 30), "breakout", "buy", "13000.3", A1),
                (T(8, 19, 20), "breakout", "buy", "13014.4", A3),
                (T(8, 19, 20), "EMA pullback", "buy", "13016.1", A3)]


@pytest.fixture(scope="module")
def contexts(store):
    before = ContextBefore(settings(False), store)          # the context does not depend on the new switch
    times = sorted({t for t, *_ in REFUSED_LIVE} | {T(8, 14, 45), T(9, 3, 5)})
    return {t: before(t) for t in times}


@pytest.mark.parametrize("t, strategy, side, price, live", REFUSED_LIVE)
def test_the_live_refusals_are_reproduced_off_and_gone_on(contexts, t, strategy, side, price, live):
    c = contexts[t]
    assert c is not None
    assert regime_admission(settings(False), strategy, side, D(price), c)[0] == live
    assert range_admission(settings(True), strategy, side, D(price), c) == (None, TREND_NOT_APPLIED)


def test_the_03_05_ema_pullback_premise_the_same_off_and_on(contexts):
    """Decision C (owner, 22 December 2026): the independence is admission only (before: no premise with it on)."""
    c = contexts[T(9, 3, 5)]
    p = trade_premise(settings(False), "EMA pullback", "buy", c)
    assert p["kind"] == "journey trade" and p["destination"]["low"] == "13027.6"
    assert trade_premise(settings(True), "EMA pullback", "buy", c) == p


def test_the_14_45_level_reversal_refusal_and_stp_structural_are_unchanged_on(contexts):
    c = contexts[T(8, 14, 45)]
    off = range_admission(settings(False), "level reversal", "sell", D("12992.5"), c)
    assert off[0] and "past the band at the top" in off[0]
    assert range_admission(settings(True), "level reversal", "sell", D("12992.5"), c) == off
    for t, c in contexts.items():
        assert range_admission(settings(True), "STP structural", "sell", D("12992.5"), c) == (None, NOT_APPLIED)
        assert trade_premise(settings(True), "STP structural", "sell", c) is None
