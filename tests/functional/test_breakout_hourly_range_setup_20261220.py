"""BREAKOUT_HOURLY_RANGE_SETUP (off if left out; owner's programme: Market Intelligence structure replaces the Market
Analyser as the breakout's trigger: "it is a breakout of a range strategy", "breakout should watch both").

  * switch off: the breakout exactly as before (the analyser's change makes the setup; an hourly break is ignored; the
    state table applies);
  * switch on: the setup comes only from the hourly layer's confirmed breakout from its range (strategies/breakout/
    hourly_range.py), with the hourly range box; the analyser's change alone makes none; everything after the setup
    (entry, expiry, day's open, PULLBACK_ENTRY) unchanged; the forming candle (peek) never makes one;
  * admission: the analyser's state table (with its "in the trend's direction") is not applied to the breakout; every
    other strategy still gets it; A (BREAKOUT_AT_BARRIER_REFUSAL) still refuses with A-3's text;
  * on the REAL stored candles: the source finds exactly the hourly layer's own ranging -> emerging "breakout
    confirmed" changes of the full Market Context engine (context_before(c.start) vs context_before(c.end)).
Ideas only; reads the store only; never contacts the broker."""

import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from analyser.states import CONSOLIDATION, DOWN, EMERGING, NONE, POSSIBLE_REVERSAL, RANGING, TREND, UP
from config.settings_loader import load_settings
from strategies import replay as replay_mod
from strategies.breakout import hourly_range as hr_mod
from strategies.breakout.hourly_range import HourlyBreak
from strategies.breakout.strategy import BREAKOUT_REASONS, Breakout
from strategies.common import BREAKOUT, BUY, EMA_PULLBACK, SELL, SLOW_GRIND, Candidate, allowed, check
from tests.conftest import PRETEND_SWITCHES
from tests.technical.test_strategies import B, CONS, DOWNC, MIDNIGHT, UPC, bchange, run_breakout

UTC = timezone.utc
PIVOT, EMA100 = D(110), D(110)


def switches(**extra):
    lines = [x for x in PRETEND_SWITCHES.splitlines() if x.split("=", 1)[0] not in extra]
    p = Path(tempfile.mkdtemp()) / "switches.env"
    p.write_text("\n".join(lines + [f"{k}={v}" for k, v in extra.items()]) + "\n")
    return load_settings(switches_from=p).for_pair("GBPUSD")


@pytest.fixture(scope="module")
def OFF():
    return switches(STRATEGY_BREAKOUT="on")


@pytest.fixture(scope="module")
def ON():
    return switches(STRATEGY_BREAKOUT="on", BREAKOUT_HOURLY_RANGE_SETUP="on")


BOX = HourlyBreak(UP, D("103"), D("97"), MIDNIGHT, "breakout confirmed: 2 closes above the range top 103.0 (last 105.5)")
BOX_DOWN = HourlyBreak(DOWN, D("103"), D("97"), MIDNIGHT, "breakout confirmed: 2 closes below the range bottom 97.0 "
                                                          "(last 96.5)")


def run(s, candles, at=5, change=None, hourly=None):
    b, out = Breakout(s), []
    for k, c in enumerate(candles):
        out += b.on_candle(c, change if k == at else None, MIDNIGHT if k == at else None, None, None,
                           hourly if k == at else None)
    return out, b


def state(name, direction=NONE):
    return SimpleNamespace(state=name, direction=direction, trend_type=None, since=None)


def cand(strategy, direction, price=100):
    return Candidate(strategy, direction, MIDNIGHT, D(price), ["made up"])


# ---- the switch ------------------------------------------------------------------------------------------------------

def test_the_switch_is_off_if_left_out(OFF, ON):
    assert OFF.switches.breakout_hourly_range_setup is False and ON.switches.breakout_hourly_range_setup is True


# ---- switch off: identical -------------------------------------------------------------------------------------------

def test_off_the_analysers_change_makes_the_setup_and_an_hourly_break_is_ignored(OFF):
    nxt = B(6, 105.5, 107, 105, 106.5)
    (x,), _ = run(OFF, CONS + [UPC, nxt], change=bchange())
    (y,), _ = run_breakout(OFF, CONS + [UPC, nxt])                       # the existing test's path, unchanged
    assert (x.direction, x.entry_price, x.time, x.context) == (y.direction, y.entry_price, y.time, y.context)
    assert x.context["broke_out_of"] == "consolidation" and "the analyser moved" in x.steps[0]
    out, b = run(OFF, CONS + [UPC, nxt], hourly=BOX)                    # an hourly break alone: nothing
    assert out == [] and b.notes == []


def test_off_the_state_table_still_applies_to_the_breakout(OFF):
    assert "does not allow breakout" in check(OFF, "GBPUSD", cand(BREAKOUT, BUY, 120), state(CONSOLIDATION), PIVOT,
                                              EMA100).blocked_by
    assert "only in the trend's direction" in check(OFF, "GBPUSD", cand(BREAKOUT, SELL), state(EMERGING, UP), PIVOT,
                                                    EMA100).blocked_by


def test_off_the_runner_builds_no_hourly_source(OFF, ON, monkeypatch):
    monkeypatch.setattr(replay_mod, "MemoStore", lambda store: store)
    assert replay_mod.StrategyRunner(OFF, None, SimpleNamespace(week_open=None)).hourly_range is None
    assert replay_mod.StrategyRunner(ON, None, SimpleNamespace(week_open=None)).hourly_range is not None


# ---- switch on: the hourly layer's breakout is the only setup ---------------------------------------------------------

def test_on_an_hourly_breakout_confirmation_makes_the_setup(ON):
    (x,), b = run(ON, CONS + [UPC, B(6, 105.5, 107, 105, 106.5)], hourly=BOX)
    assert (x.strategy, x.direction, x.entry_price, x.time) == (BREAKOUT, BUY, D(106), B(6, 0, 0, 0, 0).start)
    assert (x.context["broke_out_of"], x.context["base_low"], x.context["base_high"], x.context["base_since"],
            x.context["breakout_candle"]) == ("hourly range", D(97), D(103), MIDNIGHT, UPC.start)
    assert x.steps[0].endswith("the hourly layer moved from ranging to an emerging trend up: " + BOX.reason)
    assert "above the day's 00:00 UK open 100" in x.steps[-1]
    assert any("setup at 106 (hourly range)" in t for _, _, t in b.notes)
    (y,), _ = run(ON, CONS + [DOWNC, B(6, 96.5, 97, 95, 95.5)], hourly=BOX_DOWN)
    assert (y.direction, y.entry_price) == (SELL, D(96))                 # below the breakout candle's low


@pytest.mark.parametrize("change", [bchange(), bchange(DOWN), bchange(prev=RANGING)])
def test_on_the_analysers_change_alone_makes_no_setup(ON, change):
    out, b = run(ON, CONS + [UPC, B(6, 105.5, 107, 105, 106.5)], change=change)
    assert out == [] and b.notes == [] and b.setups == []


def test_on_everything_after_the_setup_is_unchanged(ON):
    # a candle opening past the price enters at its open
    (x,), _ = run(ON, CONS + [UPC, B(6, 107, 108, 106.5, 107.5)], hourly=BOX)
    assert x.entry_price == D(107)
    # expiry after breakout.trigger_within_candles (3)
    wait = [B(6 + k, 105, 105.8, 104, 105) for k in range(3)]
    assert run(ON, CONS + [UPC] + wait[:2] + [B(8, 105, 107, 104, 106)], hourly=BOX)[0] != []
    out, b = run(ON, CONS + [UPC] + wait + [B(9, 105, 107, 104, 106)], hourly=BOX)
    assert out == [] and any("expired" in t for _, _, t in b.notes)
    # the day's 00:00 UK open
    high_open = [B(0, 110, 110.5, 109.5, 110)] + CONS[1:]
    out, b = run(ON, high_open + [UPC, B(6, 105.5, 107, 105, 106.5)], hourly=BOX)
    assert out == [] and any("not above the day's open 110" in t for _, _, t in b.notes)


def test_on_the_pullback_entry_starts_from_the_hourly_breakout():
    s = switches(STRATEGY_BREAKOUT="on", BREAKOUT_HOURLY_RANGE_SETUP="on", PULLBACK_ENTRY="on")
    b = Breakout(s)
    for k, c in enumerate(CONS + [UPC]):
        b.on_candle(c, bchange() if k == 5 else None, None, D(104), D(103), BOX if k == 5 else None)
    (w,) = b.waits
    assert w.direction == BUY and w.context["broke_out_of"] == "hourly range" and b.setups == []
    assert "the hourly layer moved from ranging" in w.steps[0]
    b2 = Breakout(s)                                                     # the analyser's change alone: no wait
    for k, c in enumerate(CONS + [UPC]):
        b2.on_candle(c, bchange() if k == 5 else None, None, D(104), D(103), None)
    assert b2.waits == [] and b2.setups == []


def test_on_the_forming_candle_never_makes_a_setup_but_an_existing_one_triggers(ON):
    b = Breakout(ON)
    for c in CONS:
        b.on_candle(c)
    partial = UPC                                                        # as peek() gives it: no change, no break
    assert replay_mod.fork(b).on_candle(partial, None, None, None, None, None) == []
    b.on_candle(UPC, None, None, None, None, BOX)                        # the finished candle: the setup
    (x,) = replay_mod.fork(b).on_candle(B(6, 105.5, 107, 105, 106.5), None, None, None, None, None)
    assert x.entry_price == D(106) and len(b.setups) == 1                # peek's copy only: the strategy unchanged


def _runner_ideas(monkeypatch, s, hourly_at):
    candles = CONS + [UPC, B(6, 105.5, 107, 105, 106.5)]
    hist = [(SimpleNamespace(candle=c, upper=None, middle=None, lower=None), None, None, [], None, None) for c in candles]
    changes = [SimpleNamespace(time=candles[0].start, state=CONSOLIDATION, direction=NONE, trend_type=None,
                               previous_state=TREND, reason="ran out of steam"),
               SimpleNamespace(time=candles[5].start, state=EMERGING, direction=UP, trend_type=None,
                               previous_state=CONSOLIDATION, reason=BREAKOUT_REASONS[CONSOLIDATION] + ": close above")]
    tracker = SimpleNamespace(history=hist, week_open=MIDNIGHT, watcher=None, replay=lambda end: None, changes=changes)
    level = SimpleNamespace(type="pivot", price=D(90))
    seen = []

    class Source:
        def __init__(self, settings, store):
            pass

        def at(self, c):
            seen.append(c.start)
            return BOX if c.start == hourly_at else None
    monkeypatch.setattr(hr_mod, "HourlyRangeSource", Source)
    monkeypatch.setattr(replay_mod, "StateTracker", lambda s, store: tracker)
    monkeypatch.setattr(replay_mod, "MemoStore", lambda store: store)
    monkeypatch.setattr(replay_mod, "check_same_pair", lambda s, store: None)
    monkeypatch.setattr(replay_mod, "last_candles", lambda *a: [])
    monkeypatch.setattr(replay_mod, "ema", lambda candles, side, periods: {c.start: D(80) for c in candles})
    monkeypatch.setattr(replay_mod, "build", lambda s, store, t: SimpleNamespace(levels=[level]))
    ideas = [x for x in replay_mod.run(s, None, MIDNIGHT, MIDNIGHT + timedelta(hours=1)).ideas if x.strategy == BREAKOUT]
    return ideas, seen, candles


def test_on_the_runner_gives_every_finished_candle_to_the_hourly_source(monkeypatch, ON):
    ideas, seen, candles = _runner_ideas(monkeypatch, ON, UPC.start)
    assert seen == [c.start for c in candles]                           # each finished candle once, in order
    (i,) = ideas
    assert (i.direction, i.entry_price, i.context["broke_out_of"], i.context["base_low"]) == (BUY, D(106),
                                                                                               "hourly range", D(97))
    assert i.allowed, i.blocked_by
    # the analyser's change on the same candle, with no hourly break: no breakout idea at all
    assert _runner_ideas(monkeypatch, ON, None)[0] == []


# ---- admission: the state table is not applied to the breakout --------------------------------------------------------

def test_on_the_state_table_is_not_applied_to_the_breakout(ON):
    for st in (state(CONSOLIDATION), state(RANGING), state(POSSIBLE_REVERSAL, UP), state(EMERGING, DOWN),
               state(TREND, DOWN)):
        i = check(ON, "GBPUSD", cand(BREAKOUT, BUY, 120), st, PIVOT, EMA100)
        assert i.allowed, (st, i.blocked_by)
        assert any("state table is not applied to the breakout" in x for x in i.steps)
    # the direction rule's exemption is unchanged (a buy on the sell side is still allowed, as before)
    assert check(ON, "GBPUSD", cand(BREAKOUT, BUY, 100), state(CONSOLIDATION), PIVOT, EMA100).allowed


def test_on_other_strategies_keep_their_own_pma_validation_and_strategy_switch(ON):
    for strategy, direction, price, st in ((EMA_PULLBACK, BUY, 120, state(CONSOLIDATION)),
                                            (EMA_PULLBACK, SELL, 100, state(EMERGING, UP)),
                                            (SLOW_GRIND, SELL, 100, state(EMERGING, DOWN))):
        candidate = cand(strategy, direction, price)
        assert check(ON, "GBPUSD", candidate, st, PIVOT, EMA100).allowed
        i = check(ON, "GBPUSD", candidate, st, PIVOT, EMA100,
                  validate=lambda *args: {"outcome": "contradicted", "basis": "strategy's own movement",
                                          "why": "test price evidence"})
        assert not i.allowed and "contradicted by price" in i.blocked_by
    sw = switches(BREAKOUT_HOURLY_RANGE_SETUP="on")                     # STRATEGY_BREAKOUT off: still refused
    assert "STRATEGY_BREAKOUT is off" in check(sw, "GBPUSD", cand(BREAKOUT, BUY, 120), state(EMERGING, UP), PIVOT,
                                               EMA100).blocked_by


def test_on_the_regime_admission_below_the_table_still_runs(ON, monkeypatch):
    import strategies.common as common
    called = []
    monkeypatch.setattr(common, "range_admission",
                        lambda s, strategy, d, p, ctx, level=None: (called.append(strategy) or ("refused by the regime", "read")))
    reasons, _ = allowed(ON, BREAKOUT, BUY, D(120), state(CONSOLIDATION), PIVOT, EMA100, MIDNIGHT, object())
    assert called == [BREAKOUT] and reasons == ["refused by the regime"]


# ---- on the real stored candles (18 December 2026) ---------------------------------------------------------------------

from tests.functional.test_admission_corrections_real_candles_20261218 import (  # noqa: E402
    A3, PROGRAMME, T, settings as ac_settings)
from tests.functional.test_range_corrections_real_candles import PROD_20261208, store  # noqa: E402,F401
from tests.functional.test_regime_admission_real_candles import BASE  # noqa: E402

real = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(), reason="the real candle store is only on the server")


def prod(on_hourly, a_on=True):
    sw = (dict(PROD_20261208) | {k: "on" for k in PROGRAMME}
          | {"BREAKOUT_AT_BARRIER_REFUSAL": "on" if a_on else "off",
             "BREAKOUT_HOURLY_RANGE_SETUP": "on" if on_hourly else "off"})
    p = Path(tempfile.mkdtemp()) / "switches.env"
    p.write_text("".join(f"{k}={v}\n" for k, v in sw.items()))
    return load_settings(switches_from=p).for_pair("GBPUSD")


@pytest.fixture(scope="module")
def ctx_0610(store):
    from analyser.context import ContextBefore
    return ContextBefore(ac_settings(False), store)(T(6, 10))


@real
def test_a_still_refuses_the_breakout_at_barrier_with_the_switch_on(ctx_0610):
    assert (ctx_0610.regime.regime, ctx_0610.regime.direction) == ("AT BARRIER", "up")
    c = Candidate(BREAKOUT, BUY, T(6, 10), D("12808.1"), ["made up"])
    st = state(CONSOLIDATION)                                           # the table would refuse; not applied
    for on_hourly in (False, True):
        i = check(prod(on_hourly), "GBPUSD", c, state(EMERGING, UP) if not on_hourly else st, D("12767.6"),
                  D("12795.9"), ctx_0610)
        assert not i.allowed and A3 in i.blocked_by, i.blocked_by
    i = check(prod(True, a_on=False), "GBPUSD", c, st, D("12767.6"), D("12795.9"), ctx_0610)
    assert i.allowed, i.blocked_by                                       # A off: the regime is not applied (C-1)


@real
def test_the_source_matches_the_full_market_context_engine_on_real_candles(store):
    """Every 5-minute candle of 17 December 06:00 to 18 December 08:00 UTC: the source's breaks are exactly the full
    engine's ranging -> emerging trend "breakout confirmed" changes (before: context_before(c.start); after:
    context_before(c.end)), with the same box and direction. 17 December has four (08:40 up, 13:20 up, 14:25 down,
    20:05 up); 18 December 00:00-08:00 has none, so the live 06:05/06:10 breakout buy does not arise as a setup with the
    switch on (the hourly layer was not ranging then: the 17 December 20:05 break up had already been made)."""
    from analyser.context import ContextBefore
    s = prod(True)
    src, full = hr_mod.HourlyRangeSource(s, store), ContextBefore(s, store)
    a, b = datetime(2026, 12, 17, 6, 0, tzinfo=UTC), datetime(2026, 12, 18, 8, 0, tzinfo=UTC)
    got, want = [], []
    prev = full(a).hourly
    for c in store.read_range("5m", a, b):
        h = src.at(c)
        if h is not None:
            got.append((c.start, h.direction, h.top, h.bottom))
        now = full(c.end).hourly
        if prev.state == "ranging" and now.state == "emerging trend" and now.reason.startswith("breakout confirmed"):
            want.append((c.start, now.direction, prev.upper, prev.lower))
        if c.start == datetime(2026, 12, 18, 6, 5, tzinfo=UTC):
            at_0605 = now.state
        prev = now
    assert got == want
    assert [t.strftime("%d %H:%M") for t, *_ in got] == ["17 08:40", "17 13:20", "17 14:25", "17 20:05"]
    assert at_0605 != "ranging"


def test_a_failure_gives_no_setup_and_a_fresh_engine(ON, caplog):
    src = hr_mod.HourlyRangeSource(ON, object())                       # a store that cannot be read
    first = src.eng
    assert src.at(UPC) is None and src.eng is not first and src.anchor is None
    assert "could not be read" in caplog.text
