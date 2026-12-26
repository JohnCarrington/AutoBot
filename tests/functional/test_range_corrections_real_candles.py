"""Range trading corrections: the functional acceptance criteria (owner's approval, 8 December 2026: RT-D1 to RT-D5;
range_trading_corrections_design_20261208.md section 8), on the REAL stored GBPUSD candles of Friday 4 to Tuesday 8
December 2026, with the Market Context stepped as the live engine does and production's switch values of 8 December
(TRADING off: paper). Reads the store only; never contacts the broker. Times UTC (= UK in December). Classification
only: no results.

Prices: the chart is on the sell (bid) price. Every acceptance price below is also given as the EXECUTABLE price, the
offer for a buy and the bid for a sell, spread included (owner, 8 December 2026). The range trade's edge entry (RT-2)
is checked against the band at its executable price; every other strategy's idea is checked at its own entry price, as
Phase 4 approved, and the refusals the owner named (Tue 07:45, Tue 09:22, today's chasing buys) are shown to hold at
the executable price too.

RT-FAC-1 to RT-FAC-6 and RT-FAC-9 here; RT-FAC-7 and RT-FAC-8 are technical: tests/technical/test_range_corrections.py."""

import json
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from analyser.context import ContextBefore
from analyser.regime import EDGE
from config.settings_loader import load_settings
from prices.store import CandleStore
from strategies.common import RANGE_TRADE, REJECTION_STRATEGIES, range_admission, regime_admission, trade_premise

UTC = timezone.utc
BASE = load_settings().for_pair("GBPUSD")
pytestmark = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")
FIVE = timedelta(minutes=5)

# Production's switch values on 8 December 2026 (from the live .env, switch keys only), with TRADING off (paper)
PROD_20261208 = {
    # Required v1.15 .env values; previously held in settings.toml.
    "SIZE_GBP_PER_PIP": "10",
    "CLOSE_ALL_TRADES_AT": "20:30",
    "TAKE_PROFIT_PIPS_EMA_PULLBACK": "30",
    "STOP_LOSS_PIPS_SLOW_GRIND": "15",
    "TAKE_PROFIT_PIPS_SLOW_GRIND": "20",
    "STOP_LOSS_PIPS_BREAKOUT": "12",
    "TAKE_PROFIT_PIPS_BREAKOUT": "50",
    "STOP_LOSS_PIPS_ASIAN_RANGE_BREAKOUT": "12",
    "STOP_LOSS_PIPS_NEW_YORK_OPEN_REVERSAL": "12",
    "MIN_STOP_PIPS_SESSION_SWEEP": "12",
    "STOP_BEYOND_FURTHEST_PIPS_SESSION_SWEEP": "1",
    "STOP_BEYOND_FURTHEST_PIPS_LEVEL_REVERSAL": "6",
    "TAKE_PROFIT_PIPS_LEVEL_REVERSAL": "20",
    "STOP_LOSS_PIPS_LSR": "18",
    "INITIAL_TRAIL_PIPS_MOMENTUM": "30",

    "TRADING": "off", "PAIRS_ON": "GBPUSD", "NEW_TRADES_FROM": "06:00", "NEW_TRADES_UNTIL": "20:30",
    "STRATEGY_SLOW_GRIND": "on", "STRATEGY_BREAKOUT": "on", "STRATEGY_EMA_PULLBACK": "on",
    "STRATEGY_BOLLINGER_BOUNCE": "off", "STRATEGY_LEVEL_REVERSAL": "on", "STRATEGY_RANGE_TRADE": "on",
    "STRATEGY_ASIAN_RANGE_BREAKOUT": "off", "STRATEGY_SESSION_SWEEP": "off", "STRATEGY_NEW_YORK_OPEN_REVERSAL": "off",
    "STOP_LOSS_PIPS": "12", "STOP_LOSS_PIPS_EMA_PULLBACK": "12", "TAKE_PROFIT_PIPS": "100",
    "PLANNER_OBSERVE": "off", "STP_OPPORTUNITIES": "off", "STP_BIDIRECTIONAL": "off", "STP_AUTHORISES_ENTRIES": "off",
    "ONE_SIGNAL_ONE_TRADE": "off", "STRATEGY_BOLLINGER_BOUNCE_5M": "on", "EMA_PULLBACK_TRADING_HOURS": "off",
    "EMA_PULLBACK_ONE_AT_A_TIME": "off", "HOURLY_CONTEXT": "off", "RSI_STRETCH": "off", "TREND_DAY_RSI_OFF": "off",
    "EMERGING_LADDER": "off", "ENTRY_NEAR_EMA8": "off", "PULLBACK_ENTRY": "off", "COUNTER_TREND_TIRING": "off",
    "COUNTER_TREND_EMERGING": "off", "COUNTER_TREND_HOURLY_CONFIRMED": "off", "TREND_ENDS_IN_CONSOLIDATION": "off",
    "EMA_PULLBACK_TREND_ONLY": "off", "EMA_PULLBACK_SLOPE_DIRECTION": "off", "EMA_PULLBACK_RECHECK_AT_OPEN": "off",
    "EMA_PULLBACK_NO_R3_S3": "off", "EMA_PULLBACK_ENTRY_PULLBACK_CANDLE": "off", "EMA_PULLBACK_NO_HOURLY_GAP_MIN": "off",
    "ANALYSER_TREND_HOLDS_TO_100EMA": "off", "ANALYSER_CONSOLIDATION_FIRST": "off",
    "ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT": "off", "STP_KEEPS_CONSOLIDATION": "off", "OPPOSITE_POSITION_RULE": "off",
    "BOUNCE_ONLY_NEAR_TIMES": "off", "EMA_PULLBACK_TP100_LOCK": "on", "STRUCTURE_OBSERVE": "off",
    # STP structural trades at the planner's live zones, which a replay of the stored candles does not have: off here
    "STRATEGY_STP_STRUCTURAL": "off",
    "MARKET_CONTEXT": "on", "REGIME_ADMISSION": "on", "REGIME_MANAGEMENT": "on",
}


def prod_env(**rt: bool) -> str:
    """Production's switches with the three corrections set (each off if not given)."""
    sw = dict(PROD_20261208)
    for k in ("range_regime_timing", "edge_entry", "edge_reach"):
        sw[k.upper()] = "on" if rt.get(k) else "off"
    return "".join(f"{k}={v}\n" for k, v in sw.items())


_S: dict = {}


def S(timing=True, entry=True, reach=True):
    key = (timing, entry, reach)
    if key not in _S:
        p = Path(tempfile.mkdtemp()) / "switches.env"
        p.write_text(prod_env(range_regime_timing=timing, edge_entry=entry, edge_reach=reach))
        _S[key] = load_settings(switches_from=p).for_pair("GBPUSD")
    return _S[key]


def T(d, h, mi=0):
    return datetime(2026, 12, d, h, mi, tzinfo=UTC)


@pytest.fixture(scope="module")
def store():
    return CandleStore(BASE.candles.folder, BASE.candles.compress_after_days)


def candle_at(store, t):
    (c,) = [x for x in store.read_range("5m", t, t + FIVE) if x.start == t]
    return c


def executable(store, t, side, chart):
    """The executable price of an entry at chart price `chart` in the candle starting at t: the bid for a sell (the
    chart price itself), the offer for a buy (the chart price plus the candle's spread at its open)."""
    if side == "sell":
        return D(chart)
    c = candle_at(store, t)
    return D(chart) + (c.buy_open - c.sell_open)


_RUNS: dict = {}


def ideas(store, key=(True, True, True), start=T(8, 6), end=T(8, 16, 10)):
    """The strategies over the stored candles (strategies/replay.py run, the live code), with production's switches
    and the corrections as `key` (timing, entry, reach)."""
    from strategies.replay import run
    k = (key, start, end)
    if k not in _RUNS:
        _RUNS[k] = run(S(*key), store, start, end).ideas
    return _RUNS[k]


def at(xs, t, strategy=None, side=None, edge=None):
    return [i for i in xs if i.time == t and (strategy is None or i.strategy == strategy)
            and (side is None or i.direction == side)
            and (edge is None or bool(i.context.get("edge_entry")) == edge)]


# ---- RT-FAC-1: today 15:10, the principal acceptance example --------------------------------------------------------

def test_rt_fac1_the_15_15_edge_entry_buy_is_admitted_at_its_executable_price(store):
    (i,) = at(ideas(store), T(8, 15, 15), RANGE_TRADE, "buy", edge=True)
    assert i.allowed, i.blocked_by
    assert i.entry_price == D("12985.8") and i.context["executable_price"] == D("12986.7")       # the offer
    assert executable(store, T(8, 15, 15), "buy", "12985.8") == D("12986.7")
    assert any("rejection at the range bottom Major 12972.8-12981.6" in s and "(test 3)" in s for s in i.steps)
    assert any("an entry below 12987.9" in s for s in i.steps)                                   # 12986.7 < 12987.9
    assert any("timing only" in s and "RT-1" in s for s in i.steps)                              # 5m: emerging down


def test_rt_fac1_its_premise_is_an_edge_trade_to_the_top_zone(store):
    p = trade_premise(S(), RANGE_TRADE, "buy", ContextBefore(S(), store)(T(8, 15, 15)))
    assert p["kind"] == EDGE and p["edge"] == "bottom"
    assert (p["destination"]["low"], p["destination"]["high"]) == ("13010.5", "13020.5")


def test_rt_fac1_through_the_engine_the_buy_fills_at_the_offer_with_an_edge_trade_premise(tmp_path):
    """Tuesday 8 December to 16:10 through the real engine (paper mode), production's switches with the three
    corrections on: the range trade buy at the 15:15 open fills at 12986.7 (the offer), with the edge-trade premise."""
    from tests.stp.harness import Over as HOver
    from tests.stp.harness import live_store, replay_day
    p = tmp_path / "switches.env"
    p.write_text(prod_env(range_regime_timing=True, edge_entry=True, edge_reach=True))
    s = HOver(load_settings(switches_from=p).for_pair("GBPUSD"), tmp_path / "run")
    r = replay_day(s, live_store(s), T(8, 16, 10))
    got = [(i, t) for i, t in r["engine"].opened if i.strategy == RANGE_TRADE and i.time == T(8, 15, 15)]
    assert len(got) == 1, [(i.strategy, i.direction, i.time) for i, _ in r["engine"].opened]
    i, t = got[0]
    assert i.direction == "buy" and i.context.get("edge_entry")
    assert t.entry_price == D("12985.8") and t.fill == D("12986.7"), (t.entry_price, t.fill)   # chart; the offer
    assert t.stop_pips == D("12")                                       # the range trade's own stop, unchanged
    assert t.premise and t.premise["kind"] == EDGE and t.premise["destination"]["low"] == "13010.5"


# ---- RT-FAC-2: today's six confirmed edge rejections ----------------------------------------------------------------

SIX = [  # the candle after the rejection, side, chart open, executable, admitted
    (T(8, 11, 50), "sell", "12987.8", "12987.8", False),
    (T(8, 12, 0), "buy", "12988.1", "12989.6", False),
    (T(8, 12, 15), "buy", "12985", "12986.5", True),
    (T(8, 14, 0), "sell", "12990.1", "12990.1", False),
    (T(8, 14, 25), "sell", "12995.6", "12995.6", False),
    (T(8, 15, 15), "buy", "12985.8", "12986.7", True),
]


def test_rt_fac2_one_edge_entry_per_rejection_and_the_designs_result(store):
    edge = [i for i in ideas(store) if i.context.get("edge_entry") and i.time >= T(8, 11, 30)]   # the afternoon
    assert [(i.time, i.direction) for i in edge] == [(t, side) for t, side, *_ in SIX]
    for i, (t, side, chart, exe, admit) in zip(edge, SIX):
        assert i.entry_price == D(chart) and i.context["executable_price"] == D(exe), (t, i.entry_price)
        assert i.allowed == admit, (t, i.blocked_by)
        if not admit:
            assert "past the band" in i.blocked_by and "chasing after the rejection" in i.blocked_by, (t, i.blocked_by)


def test_rt_fac2_every_edge_entry_of_4_to_8_december_is_at_the_open_and_refused_only_past_the_band(store):
    """Fri 4, Mon 7 and Tue 8 December: every edge entry is at its candle's open (the bid for a sell, the offer for a
    buy) straight after a confirmed rejection, and every one refused is past the band at its executable price.

    Why there are more than the design's six (verified independently, 8 December 2026, before this test was widened):
    the design listed only Tuesday afternoon's rejections. Over 4-8 December there are 19 edge entries, 10 admitted
    beyond the design's two (Fri 01:40, 02:20, 12:25; Mon 09:45, 11:35, 14:15; Tue 02:30, 03:55, 05:35, 08:20). For
    every one, checked from the raw candles and the context, not through the admission code: regime RANGING; the edge
    zone is the range's own boundary zone; a touch of it, then both confirming closes beyond the rejection line;
    the executable price inside the band recomputed from the first inner Major/Moderate zone (or the rejection line
    under RT-3); one entry per edge test (each has its own rejection candle; the test number restarts when the range
    is redefined). Through the engine (paper, production's switches): Fri 01:40, 02:20, Tue 02:30, 03:55, 05:35
    refused by the order sender's trading hours (06:00 to 20:30); Mon 11:35 not opened (the trade manager's existing
    rejection-setup check); Fri 12:25, Mon 09:45, Mon 14:15, Tue 08:20, 12:15, 15:15 opened."""
    for a, b in ((T(4, 0), T(4, 20, 30)), (T(7, 0), T(8, 16, 10))):
        edge = [i for i in ideas(store, (True, True, True), a, b) if i.context.get("edge_entry")]
        assert edge
        for i in edge:
            c = candle_at(store, i.time)
            assert i.entry_price == c.sell_open
            assert i.context["executable_price"] == (c.buy_open if i.direction == "buy" else c.sell_open)
            assert i.context["rejection_candle"] == (i.time - FIVE).strftime("%Y-%m-%dT%H:%M:%SZ")
            if not i.allowed:
                assert f"the entry {i.context['executable_price']} is past the band" in i.blocked_by, i.line()
                assert "chasing after the rejection" in i.blocked_by, i.line()


# ---- RT-FAC-3: today's other ideas ----------------------------------------------------------------------------------

def test_rt_fac3_the_14_40_range_trade_sell_is_admitted_within_the_tops_reach(store):
    (i,) = at(ideas(store), T(8, 14, 40), RANGE_TRADE, "sell", edge=False)
    assert i.allowed and i.entry_price == D("12996.8"), i.blocked_by                  # sell: executable = chart
    assert any("the band ends at the rejection line 12996.1 (RT-3)" in s for s in i.steps)


def test_rt_fac3_the_14_45_to_15_00_sells_stay_refused(store):
    sells = [i for i in ideas(store) if T(8, 14, 45) <= i.time <= T(8, 15) and i.direction == "sell"
             and i.strategy in REJECTION_STRATEGIES]
    assert sells and all(not i.allowed and "chasing after the rejection" in i.blocked_by for i in sells)


def test_rt_fac3_the_15_40_to_15_55_bounce_buys_stay_refused_at_chart_and_executable_prices(store):
    buys = [i for i in ideas(store) if T(8, 15, 40) <= i.time <= T(8, 15, 55) and i.direction == "buy"]
    assert len(buys) == 7 and all(not i.allowed and "chasing after the rejection" in i.blocked_by for i in buys)
    b = ContextBefore(S(), store)
    for i in buys:
        exe = executable(store, i.time, "buy", i.entry_price)
        why, _ = range_admission(S(), i.strategy, "buy", exe, b(i.time))
        assert why and "chasing after the rejection" in why, (i.time, exe)


# ---- RT-FAC-4: Tuesday 07:45 and 09:22 (owner, 8 December 2026: P-STP-IND supersedes P4-Q1) -------------------
# Consolidated release: the 07:45 level reversal sell refused; the 07:45 STP structural sell and the 09:22 STP
# structural buy permitted under STP's own rules. On this branch RT-1 to RT-3 never intervene on STP structural (its
# verdict is whatever the rest of the code gives, with or without the corrections); STP's independence of Phase 4
# itself comes from the P-STP-IND code merged from the Phase 6 branch, and the combined tests assert the admission.

TUESDAY = [  # time, strategy, side, chart price (Phase 4's), executable (the trades' own fills)
    (T(8, 7, 45), "level reversal", "sell", "12991", "12990.8"),
    (T(8, 7, 45), "STP structural", "sell", "12991", "12990.1"),
    (T(8, 9, 22), "STP structural", "buy", "12989.2", None),
]


def _tuesday_prices(store, k):
    t, strategy, side, chart, exe = TUESDAY[k]
    t0 = t - timedelta(minutes=t.minute % 5)
    return t0, strategy, side, {D(chart), D(exe) if exe else executable(store, t0, side, chart)}


def test_rt_fac4_tuesday_07_45_level_reversal_sell_stays_refused_at_chart_and_executable_prices(store):
    t0, strategy, side, prices = _tuesday_prices(store, 0)
    ctx = ContextBefore(S(), store)(t0)
    for price in prices:
        why, _ = range_admission(S(), strategy, side, price, ctx)
        assert why and "chasing after the rejection" in why, (strategy, price, why)


@pytest.mark.parametrize("k", [1, 2])
def test_rt_fac4_rt_never_intervenes_on_tuesdays_stp_structural_entries(store, k):
    t0, strategy, side, prices = _tuesday_prices(store, k)
    ctx = ContextBefore(S(), store)(t0)
    for price in prices:
        assert range_admission(S(), strategy, side, price, ctx) == regime_admission(S(), strategy, side, price, ctx)
        assert range_admission(S(), strategy, side, price, ctx) == \
            range_admission(S(False, False, False), strategy, side, price, ctx)


# ---- RT-FAC-5 and RT-FAC-6: Monday 7 December, and Friday 4 December's trend trades -------------------------------

def _phase4_entries():
    from tests.functional.test_regime_admission_real_candles import ENTRIES
    return ENTRIES


@pytest.mark.parametrize("k", range(23))
def test_rt_fac5_fac6_every_phase4_entry_of_4_to_8_december_keeps_its_approved_result(store, k):
    t, strategy, side, price, expect = _phase4_entries()[k]
    t0 = t - timedelta(minutes=t.minute % 5, seconds=t.second)
    ctx = ContextBefore(S(), store)(t0)
    why, _ = range_admission(S(), strategy, side, D(price), ctx)
    if expect is None:
        assert why is None, (t, strategy, why)
    else:
        assert why is not None and expect in why, (t, strategy, why)


def _compare(on, off, store):
    """Every idea present in both runs (by time, strategy, direction, entry price) whose regime is not RANGING, or
    which is a continuation strategy, has the same verdict and reasons with the corrections on and off."""
    b = ContextBefore(S(), store)
    key = lambda i: (i.time, i.strategy, i.direction, i.entry_price, bool(i.context.get("edge_entry")))  # noqa: E731
    off_by = {}
    for i in off:
        off_by.setdefault(key(i), []).append(i)
    checked = 0
    for i in on:
        if i.context.get("edge_entry"):
            continue
        twins = off_by.get(key(i))
        assert twins, ("an idea only with the corrections on", i.line())
        ctx = b(i.time)
        regime = getattr(getattr(ctx, "regime", None), "regime", None)
        if regime != "RANGING" or i.strategy not in REJECTION_STRATEGIES:
            assert (i.allowed, i.blocked_by) == (twins[0].allowed, twins[0].blocked_by), (i.line(), twins[0].line())
            checked += 1
    return checked


def test_rt_fac6_friday_4_december_unchanged_outside_ranging(store):
    on = ideas(store, (True, True, True), T(4, 0), T(4, 20, 30))
    off = ideas(store, (False, False, False), T(4, 0), T(4, 20, 30))
    assert _compare(on, off, store) > 0


def test_rt_fac6_monday_and_tuesday_unchanged_outside_ranging_and_for_continuation(store):
    on = ideas(store, (True, True, True), T(7, 0), T(8, 16, 10))
    off = ideas(store, (False, False, False), T(7, 0), T(8, 16, 10))
    assert _compare(on, off, store) > 0


# ---- RT-FAC-9: each switch off gives today's behaviour exactly -----------------------------------------------------

LIVE = Path("/opt/autobot/data/records/GBPUSD/decisions.jsonl")


@pytest.mark.skipif(not LIVE.exists(), reason="production's decision record is only on the server")
def test_rt_fac9_all_three_off_gives_productions_own_decisions_of_this_afternoon(store):
    """Production (7a19335, the corrections not built) recorded every idea after the 14:36:41 restart; the code with
    all three switches off gives the same ideas, verdicts and reasons for the same candles."""
    live = []
    for line in LIVE.read_text().splitlines():
        d = json.loads(line)
        if d.get("kind") == "idea" and not d.get("live") and "2026-12-08T14:40:00Z" <= d["time_utc"] <= "2026-12-08T16:00:00Z":
            live.append((d["time_utc"], d["strategy"], d["direction"], d["entry_price"], d["allowed"], d["blocked_by"]))
    ours = [(i.time.strftime("%Y-%m-%dT%H:%M:%SZ"), i.strategy, i.direction, str(i.entry_price), i.allowed, i.blocked_by)
            for i in ideas(store, (False, False, False)) if T(8, 14, 40) <= i.time <= T(8, 16)
            and i.strategy != "STP structural"]                       # STP structural reads the live planner zones
    live = [x for x in live if x[1] != "STP structural"]
    assert sorted(ours) == sorted(live)


def test_rt_fac9_edge_entry_off_no_edge_entries(store):
    assert not [i for i in ideas(store, (True, False, True)) if i.context.get("edge_entry")]


def test_rt_fac9_edge_reach_off_the_14_40_sell_is_refused_at_the_inner_zone(store):
    (i,) = at(ideas(store, (True, True, False)), T(8, 14, 40), RANGE_TRADE, "sell", edge=False)
    assert not i.allowed and "at or below the inner zone Major 12987.9-12997.9" in i.blocked_by


def test_rt_fac9_regime_timing_off_the_state_table_decides_the_edge_entries_again(store):
    """RANGE_REGIME_TIMING off: the same edge entries, each refused by the 5-minute state table unless that state
    allows the range trade (Mon 11:35, the 5-minute state ranging); none admitted that the corrections refuse."""
    on = [i for i in ideas(store, (True, True, True), T(7, 0), T(8, 16, 10)) if i.context.get("edge_entry")]
    off = [i for i in ideas(store, (False, True, True), T(7, 0), T(8, 16, 10)) if i.context.get("edge_entry")]
    assert [(i.time, i.direction) for i in off] == [(i.time, i.direction) for i in on]
    for a, b in zip(on, off):
        assert b.allowed <= a.allowed, (b.time, b.blocked_by)
        if a.allowed and not b.allowed:
            assert b.blocked_by.endswith("which does not allow range trade"), (b.time, b.blocked_by)
    assert [i.time for i in off if i.allowed] == [T(7, 11, 35)]
