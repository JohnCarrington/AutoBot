"""The consolidated release on the REAL stored candles (owner, 8 December 2026: P-STP-IND confirmed for both sessions
and the consolidated release): Tuesday 8 December 07:45 and 09:22 with production's switches plus every Market
Intelligence and range-correction switch on (REGIME_EXHAUSTION, RANGE_REGIME_TIMING, EDGE_ENTRY, EDGE_REACH):

  - the 07:45 level reversal sell stays refused (chasing after the rejection), at the chart and executable prices;
  - the 07:45 STP structural sell and the 09:22 STP structural buy are permitted (no regime reason; "not applied").
Reads the store only; never contacts the broker. Classification only: no results."""

import tempfile
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest

from analyser.context import ContextBefore
from config.settings_loader import load_settings
from strategies.common import NOT_APPLIED, allowed, range_admission
from tests.functional.test_range_corrections_real_candles import PROD_20261208, TUESDAY, _tuesday_prices, store  # noqa: F401
from tests.functional.test_regime_admission_real_candles import BASE

pytestmark = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")


@pytest.fixture(scope="module")
def S():
    sw = dict(PROD_20261208) | {k: "on" for k in ("MARKET_CONTEXT", "REGIME_ADMISSION", "REGIME_MANAGEMENT",
                                                  "REGIME_EXHAUSTION", "RANGE_REGIME_TIMING", "EDGE_ENTRY",
                                                  "EDGE_REACH")}
    p = Path(tempfile.mkdtemp()) / "switches.env"
    p.write_text("".join(f"{k}={v}\n" for k, v in sw.items()))
    return load_settings(switches_from=p).for_pair("GBPUSD")


@pytest.fixture(scope="module")
def before_at(S, store):
    from functools import cache

    @cache
    def get(t):
        return ContextBefore(S, store)(t)
    return get


def test_tuesday_07_45_level_reversal_refused_with_every_switch_on(S, store, before_at):
    t0, strategy, side, prices = _tuesday_prices(store, 0)
    assert strategy == "level reversal"
    ctx = before_at(t0)
    for price in prices:
        why, _ = range_admission(S, strategy, side, price, ctx)
        assert why and "chasing after the rejection" in why, (price, why)


@pytest.mark.parametrize("k", [1, 2])
def test_tuesday_07_45_and_09_22_stp_structural_permitted_with_every_switch_on(S, store, before_at, k):
    t0, strategy, side, prices = _tuesday_prices(store, k)
    assert strategy == "STP structural"
    ctx = before_at(t0)
    assert ctx is not None and ctx.regime.regime == "RANGING"
    for price in prices:
        assert range_admission(S, strategy, side, price, ctx) == (None, NOT_APPLIED)
        state = type("St", (), {"state": "emerging trend", "direction": "down", "trend_type": None, "since": None})
        reasons, _ = allowed(S, strategy, side, price, state, None, None, t0 + timedelta(minutes=5), ctx)
        assert not any(w in r for r in reasons for w in ("regime", "journey", "RT-")), (price, reasons)
