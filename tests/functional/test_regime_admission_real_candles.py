"""Strategy admission by the market regime: the functional acceptance criteria of Phase 4 (owner's approval,
8 December 2026: P4-D1 to P4-D7; phase4_strategy_admission_design_20261208.md section 7), on the REAL stored GBPUSD
candles of Friday 4 to Tuesday 8 December 2026, with the Market Context stepped as the live engine does. Reads the
store only; never contacts the broker. Sell price; times UTC (= UK in December). Classification only: no results.

P4-FAC-2 to P4-FAC-5 here, and P4-FAC-1 on a replay of Monday's strategies. P4-FAC-6 to P4-FAC-9 are technical:
tests/technical/test_regime_admission.py."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from analyser.context import ContextBefore
from config.settings_loader import load_settings
from prices.store import CandleStore
from strategies.common import CONTINUATION_STRATEGIES, SWITCH, regime_admission
from tests.technical.test_trade_manager import Over

BASE = load_settings().for_pair("GBPUSD")
UTC = timezone.utc

pytestmark = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")


def T(d, h, mi=0):
    return datetime(2026, 12, d, h, mi, tzinfo=UTC)


def _with_switches():
    import tempfile
    from pathlib import Path
    from tests.conftest import PRETEND_SWITCHES
    path = Path(tempfile.mkdtemp()) / "pretend_switches.env"
    path.write_text(PRETEND_SWITCHES)
    return load_settings(switches_from=path).for_pair("GBPUSD")


_S = {}


def ON(value=True):
    if value not in _S:
        base = _S.setdefault("base", _with_switches())
        _S[value] = Over(base, switches={**{k: True for k in SWITCH.values()}, "regime_admission": value})
    return _S[value]


@pytest.fixture(scope="module")
def store():
    return CandleStore(BASE.candles.folder, BASE.candles.compress_after_days)


@pytest.fixture(scope="module")
def before(store):
    return ContextBefore(ON(), store)


ADMIT = None
# every entry of 4-8 December (the idea's entry price; the context of the candles finished before the candle it
# opened in) and what the design's section 5 gives
ENTRIES = [
    (T(4, 1, 8), "slow grind", "sell", "12956", "moves within the range are not a trend"),
    (T(4, 7, 10), "Asian range breakout", "sell", "12944.9", ADMIT),
    (T(4, 7, 40), "EMA pullback", "sell", "12936.9", ADMIT),
    (T(4, 7, 45), "slow grind", "sell", "12936.3", ADMIT),
    (T(4, 8, 50), "EMA pullback", "sell", "12940.8", "continuation into the journey's destination"),
    (T(4, 9, 29), "slow grind", "sell", "12925.3", ADMIT),
    (T(4, 14, 17), "Bollinger bounce 5m", "sell", "12983.7", "chasing after the rejection"),
    (T(4, 17, 11), "Bollinger bounce 5m", "buy", "13008.4", "latest edge event at the bottom"),
    (T(7, 6, 20), "EMA pullback", "buy", "12991.3", "moves within the range are not a trend"),
    (T(7, 8, 2), "EMA pullback", "buy", "12998.2", "moves within the range are not a trend"),
    (T(7, 8, 22), "level reversal", "buy", "13009", "latest edge event at the bottom"),
    (T(7, 9, 40), "Bollinger bounce 5m", "sell", "13003.3", ADMIT),
    (T(7, 10, 46), "level reversal", "sell", "12992.8", "chasing after the rejection"),
    (T(7, 11, 24), "breakout", "buy", "13006.4", "moves within the range are not a trend"),
    (T(7, 11, 24), "level reversal", "buy", "13006.4", "latest edge event at the bottom"),
    (T(7, 11, 35), "range trade", "sell", "13001.1", ADMIT),
    (T(7, 12, 50), "level reversal", "sell", "12986.6", "chasing after the rejection"),
    (T(7, 13, 15), "Bollinger bounce 5m", "buy", "12987.1", ADMIT),
    (T(7, 15, 58), "level reversal", "sell", "12991", "latest edge event at the top"),
    (T(7, 17, 10), "breakout", "buy", "13002", "moves within the range are not a trend"),
    (T(8, 7, 45), "level reversal", "sell", "12991", "chasing after the rejection"),
    (T(8, 7, 45), "STP structural", "sell", "12991", ADMIT),     # independent (P4-Q1 superseded, 8 Dec 2026)
    (T(8, 9, 22), "STP structural", "buy", "12989.2", ADMIT),
]


def floor5(t):
    return t - timedelta(minutes=t.minute % 5, seconds=t.second, microseconds=t.microsecond)


@pytest.fixture(scope="module")
def verdicts(before):
    out = []
    for t, strategy, side, price, _ in ENTRIES:                    # in time order: the engine steps forward
        out.append(regime_admission(ON(), strategy, side, D(price), before(floor5(t))))
    return out


@pytest.mark.parametrize("k", range(len(ENTRIES)))
def test_p4_fac2_every_entry_of_4_to_8_december_gets_the_designs_result(verdicts, k):
    t, strategy, side, price, expect = ENTRIES[k]
    why, read = verdicts[k]
    if expect is ADMIT:
        assert why is None, (t, strategy, why)
    else:
        assert why is not None and expect in why, (t, strategy, why)
    assert read                                                     # what the regime read is always recorded


def test_p4_fac3_tuesday_07_45_the_level_reversal_refused_stp_structural_independent(verdicts):
    """P4-FAC-3 as amended (owner, 8 December 2026, P4-Q1 superseded): the level reversal is refused; STP structural,
    in the same context, is not subject to the regime."""
    tue = {ENTRIES[k][1]: verdicts[k] for k, e in enumerate(ENTRIES) if e[0] == T(8, 7, 45)}
    why = tue["level reversal"][0]
    assert "regime RANGING 12975.3-13007" in why and "inner zone Major 12987.9-12997.9" in why
    assert "rejected at the top Major 12999.1-13010.1" in why
    assert tue["STP structural"][0] is None and "not applied" in tue["STP structural"][1]


def test_p4_fac4_monday_continuation_refused_the_edge_entries_admitted_the_mid_range_refused(verdicts):
    mon = [(e, verdicts[k][0]) for k, e in enumerate(ENTRIES) if e[0].day == 7]
    for (t, strategy, side, price, expect), why in mon:
        if strategy in CONTINUATION_STRATEGIES:
            assert why is not None
    admitted = [(e[0], e[1]) for e, why in mon if why is None]
    assert admitted == [(T(7, 9, 40), "Bollinger bounce 5m"), (T(7, 11, 35), "range trade"),
                        (T(7, 13, 15), "Bollinger bounce 5m")]


def test_p4_fac5_continuation_follows_the_confirmed_breakouts_and_waits_after_false_ones(store):
    b = ContextBefore(ON(), store)
    cases = [(T(4, 5, 40), "sell", ADMIT), (T(4, 6, 10), "sell", "not a trend"), (T(4, 6, 25), "sell", ADMIT),
             (T(4, 12, 55), "buy", ADMIT), (T(4, 13, 10), "buy", "not a trend"),
             (T(7, 8, 45), "buy", "continuation into the journey's destination"), (T(7, 9, 25), "buy", "not a trend")]
    for t, side, expect in cases:
        why, _ = regime_admission(ON(), "EMA pullback", side, D("12950"), b(t))
        assert (why is None) if expect is ADMIT else (expect in why), (t, why)


def test_p4_fac1_the_switch_only_adds_refusals_and_off_changes_nothing(store):
    """Monday's strategies replayed with the switch off and on: the same ideas; on adds only the regime's refusals."""
    from strategies.replay import run
    start, end = T(7, 6), T(7, 18)
    off = run(ON(False), store, start, end).ideas
    on = run(ON(True), store, start, end).ideas
    assert [(i.strategy, i.direction, i.time, i.entry_price) for i in off] == \
        [(i.strategy, i.direction, i.time, i.entry_price) for i in on]
    assert not any("market regime" in st for i in off for st in i.steps)
    added = 0
    for a, b in zip(off, on):
        ra = set(filter(None, (a.blocked_by or "").split("; ")))
        rb = set(filter(None, (b.blocked_by or "").split("; ")))
        assert ra <= rb and all(x.startswith("regime ") for x in rb - ra)
        added += bool(rb - ra)
        if b.strategy in CONTINUATION_STRATEGIES:
            assert any("moves within the range are not a trend" in x for x in rb) or not any(
                "RANGING" in st for st in b.steps if st.startswith("market regime"))
    assert added > 0
