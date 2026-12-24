"""The shared market structure (owner, 20 December 2026: "Do not create additional independent copies of market
structure or directional assessment"; consumers moved onto it on the release candidate branch).

  * market_structure is native and PRODUCER ONLY: it imports native AutoBot modules and its own package only; it never
    reads the prospective-movement record, news, planner/projection, STP authority or the broker; weekly and daily are
    carried and labelled NOT VALIDATED (context only);
  * Breakout: its own hourly engine (HourlyRangeSource, dade8a8) is retired onto the shared hourly layer. Parity:
      - the strategies' runner holds the shared layer (one engine) while BREAKOUT_HOURLY_RANGE_SETUP is on, none off;
      - on the real stored candles the shared layer's setups and boxes equal the agreement check's confirmation chain
        (Breakout's own engine, 105 setups, 25 Oct - 18 Dec; fixture frozen by sha256), and equal the retired engine's
        (frozen copy, sha256) candle by candle;
      - the live path (strategies/replay.run, the runner's step) gives identical Breakout ideas - entries, admissions
        and their reasons - with the shared layer and with the retired engine; persistence stays 2 (the approved
        setting, unchanged);
  * Level Reversal: rule 3's hourly mapping (L2(a), LEVEL_REVERSAL_HOURLY_STRUCTURE) is read from the shared module;
    its results are identical to the retired copy's with the switch on and off;
  * Slow Grind: SLOW_GRIND_HOURLY_STRUCTURE (superseded) was removed on the release candidate; not moved here.
Reads the store only; never contacts the broker."""

import ast
import hashlib
import importlib.util
import itertools
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

import strategies.common as common
from analyser.states import DOWN, UP
from market_structure import hourly as shared
from strategies import replay as replay_mod
from strategies.breakout import hourly_range as hr_mod
from strategies.common import BREAKOUT, BUY, SELL

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).resolve().parent / "fixtures_market_structure_20261220"
CHAIN = FIX / "breakout_chain_20261220.jsonl"
CHAIN_SHA = "e9f24195c126b12c7bc2ad82da3fff7b192073688ca9a7c1e06ccc2e8e7cecb2"
RETIRED = FIX / "retired_breakout_hourly_range_dade8a8.py.txt"
RETIRED_SHA = "c79a0ea937e12055d74403603e2dd73d6a5d5856db6a253134db731a3ad9e8f0"
UTC = timezone.utc


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def retired_module():
    """The Breakout's own engine as it was (strategies/breakout/hourly_range.py at dade8a8 / 2046a5d), frozen."""
    assert sha(RETIRED) == RETIRED_SHA
    spec = importlib.util.spec_from_loader("retired_breakout_hourly_range", loader=None)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    exec(compile(RETIRED.read_text(), str(RETIRED), "exec"), mod.__dict__)
    return mod


# ---- the package: native, producer only ------------------------------------------------------------------------------

PKG = ROOT / "market_structure"
NATIVE = {"analyser", "planner", "prices", "structure_watch"}
STDLIB = {"__future__", "bisect", "collections", "csv", "dataclasses", "datetime", "decimal", "json", "logging", "types", "typing"}


def _imports(p):
    out = set()
    for n in ast.walk(ast.parse(p.read_text())):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            out.add(n.module)
    return out


def test_the_package_imports_native_modules_and_itself_only():
    for p in PKG.glob("*.py"):
        tops = {x.split(".")[0] for x in _imports(p)}
        assert tops <= NATIVE | STDLIB, (p.name, tops - NATIVE - STDLIB)


def test_the_package_is_a_producer_only():
    for p in PKG.glob("*.py"):
        names = _imports(p)
        for bad in ("planner.projection", "news", "stp", "ig", "trading", "orders", "strategies", "records",
                    "research"):
            assert not any(x == bad or x.startswith(bad + ".") for x in names), (p.name, bad)
        src = p.read_text()
        assert "/opt/autobot" not in src and ".env" not in src.replace("analyser", "")


def test_weekly_and_daily_are_labelled_not_validated():
    from market_structure.htf import SOURCES
    for tf in ("1w", "1d"):
        assert "NOT VALIDATED" in SOURCES[tf]["status"] and "context only" in SOURCES[tf]["status"]


def test_no_strategy_steps_its_own_hourly_engine():
    """ContextEngine is stepped for the strategies in one place: the shared hourly layer."""
    for p in (ROOT / "strategies").rglob("*.py"):
        code = {n.id for n in ast.walk(ast.parse(p.read_text())) if isinstance(n, ast.Name)} | {
            a.name for n in ast.walk(ast.parse(p.read_text())) if isinstance(n, ast.ImportFrom) for a in n.names}
        assert "ContextEngine" not in code, p
    assert hr_mod.HourlyRangeSource is shared.HourlyLayer
    assert hr_mod.HourlyBreak is shared.HourlyBreak and hr_mod.BREAK_DETAIL == shared.BREAK_DETAIL == "breakout confirmed"


# ---- Level Reversal: the shared mapping ------------------------------------------------------------------------------

def retired_lr_mapping(hourly):
    """strategies/common.py level_reversal_hourly_movement at 2046a5d (the LR's own copy), verbatim."""
    st = getattr(hourly, "state", None)
    if st == "established up trend":
        return UP
    if st == "established down trend":
        return DOWN
    d = getattr(hourly, "trend", None) if st == "temporary correction" else \
        getattr(hourly, "direction", None) if st in ("emerging trend", "developing reversal") else None
    return d if d in (UP, DOWN) else None


STATES = ("established up trend", "established down trend", "temporary correction", "emerging trend",
          "developing reversal", "ranging", "not enough structure", None)
DIRS = (UP, DOWN, "none", None)
HOURLIES = [None, object()] + [SimpleNamespace(state=s, direction=d, trend=t, since_utc=None)
                               for s, d, t in itertools.product(STATES, DIRS, DIRS)]


def test_lr_mapping_is_the_shared_one_and_identical_to_its_retired_copy():
    assert (common.LR_HOURLY_EST_UP, common.LR_HOURLY_EST_DOWN, common.LR_HOURLY_CORRECTION,
            common.LR_HOURLY_EMERGING, common.LR_HOURLY_REVERSAL) == (
        shared.HOURLY_EST_UP, shared.HOURLY_EST_DOWN, shared.HOURLY_CORRECTION, shared.HOURLY_EMERGING,
        shared.HOURLY_REVERSAL)
    for h in HOURLIES:
        assert common.level_reversal_hourly_movement(h) == retired_lr_mapping(h) == shared.movement_of(h), h


def test_the_level_reversal_mapping_is_the_only_hourly_mapping_in_the_strategies():
    """SLOW_GRIND_HOURLY_STRUCTURE was removed on the release candidate (superseded; not reinstated, not moved here):
    the strategies hold no hourly movement mapping of their own."""
    src = (ROOT / "strategies" / "common.py").read_text()
    assert "slow_grind_hourly" not in src and "def hourly_movement(" not in src
    assert '"established up trend"' not in src and "market_structure.hourly" in src


from tests.functional.test_level_reversal_recovery_20261220 import (  # noqa: E402
    S, idea_of, lr, state, sw, trend_up)  # noqa: F401


@pytest.mark.parametrize("on", [True, False])
def test_lr_results_identical_to_the_retired_copy_with_the_switch_on_and_off(S, monkeypatch, on):  # noqa: F811
    s = sw(S, level_reversal_hourly_structure=on)
    rows = []
    for h in [x for x in HOURLIES if x is None or hasattr(x, "state")]:   # what the context's hourly can be
        for direction, st in ((BUY, state()), (SELL, state("trend", "up")), (BUY, state("consolidation", "none"))):
            c = trend_up()
            c.hourly = h
            rows.append((c, direction, st))

    def run():
        out = []
        for c, direction, st in rows:
            i = idea_of(s, lr("12990", direction), c, st)
            out.append((i.allowed, i.blocked_by, list(i.steps), dict(i.context)))
        return out
    now = run()
    monkeypatch.setattr(common, "level_reversal_hourly_movement", retired_lr_mapping)
    assert run() == now


# ---- Breakout: setups, boxes and entries -----------------------------------------------------------------------------

def test_the_runner_holds_the_shared_layer_only_while_the_switch_is_on(monkeypatch):
    monkeypatch.setattr(replay_mod, "MemoStore", lambda store: store)
    from tests.functional.test_breakout_hourly_range_setup_20261220 import switches
    on = switches(STRATEGY_BREAKOUT="on", BREAKOUT_HOURLY_RANGE_SETUP="on")
    off = switches(STRATEGY_BREAKOUT="on")
    assert isinstance(replay_mod.StrategyRunner(on, None, SimpleNamespace(week_open=None)).hourly_range,
                      shared.HourlyLayer)
    assert replay_mod.StrategyRunner(off, None, SimpleNamespace(week_open=None)).hourly_range is None


def test_persistence_stays_two():
    """The hourly classifier's breakout persistence: the approved two closes, read by the shared layer unchanged."""
    from tests.functional.test_breakout_hourly_range_setup_20261220 import switches
    s = switches(STRATEGY_BREAKOUT="on", BREAKOUT_HOURLY_RANGE_SETUP="on")
    assert s.market_states.persistence_candles == 2


from tests.functional.test_breakout_hourly_range_setup_20261220 import prod, real  # noqa: E402
from tests.functional.test_range_corrections_real_candles import store  # noqa: E402,F401


def chain(a, b):
    assert sha(CHAIN) == CHAIN_SHA
    out = []
    for line in CHAIN.read_text().splitlines():
        r = json.loads(line)
        t = datetime.strptime(r["setup"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
        if a <= t < b:
            out.append((t, {"buy": UP, "sell": DOWN}[r["dir"]], Decimal(r["box"][1]), Decimal(r["box"][0])))
    return out


A, B = datetime(2026, 12, 14, tzinfo=UTC), datetime(2026, 12, 18, 22, tzinfo=UTC)


@real
def test_setups_and_boxes_equal_the_chain_and_the_retired_engine(store):  # noqa: F811
    s = prod(True)
    new, old = shared.HourlyLayer(s, store), retired_module().HourlyRangeSource(s, store)
    got, n = [], 0
    for c in store.read_range("5m", A, B):
        if c.end > B:
            continue
        x, y = new.at(c), old.at(c)
        # candle by candle, the same HourlyBreak fields (or None)
        assert (x and (x.direction, x.top, x.bottom, x.since, x.reason)) == (
            y and (y.direction, y.top, y.bottom, y.since, y.reason)), c.start
        n += 1
        if x is not None:
            got.append((c.start, x.direction, x.top, x.bottom))
    want = chain(A, B)
    assert n > 1300 and len(want) == 16 and got == want


def fields(x):
    return x and (x.direction, x.top, x.bottom, x.since, x.reason)


@real
def test_the_live_path_gives_identical_breakout_setups_and_entries(store, monkeypatch):  # noqa: F811
    """strategies/replay.run (the runner's step, as live and a restart run it), Monday 14 December 00:00-12:00: the
    runner's hourly source steps the shared layer and the retired engine side by side on every finished candle; the
    Breakout is given the shared layer's answer, which equals the retired engine's on every candle, so its setups,
    entries and admissions are those the retired engine gave. The setup is the chain's (07:50 sell)."""
    s, retired = prod(True), retired_module()
    seen, steps = [], []

    class SideBySide:
        def __init__(self, settings, st):
            self.new, self.old = shared.HourlyLayer(settings, st), retired.HourlyRangeSource(settings, st)

        def at(self, c):
            x, y = self.new.at(c), self.old.at(c)
            assert fields(x) == fields(y), c.start
            steps.append(c.start)
            if x is not None:
                seen.append((c.start, x.direction, x.top, x.bottom))
            return x
    monkeypatch.setattr(hr_mod, "HourlyRangeSource", SideBySide)
    a, b = datetime(2026, 12, 14, tzinfo=UTC), datetime(2026, 12, 14, 12, tzinfo=UTC)
    r = replay_mod.run(s, store, a, b)
    ideas = [i for i in r.ideas if i.strategy == BREAKOUT]
    assert len(steps) > 100 and seen == chain(a, b) and len(seen) == 1
    assert ideas and all(i.time > seen[0][0] for i in ideas)
    assert any("hourly" in " ".join(i.steps) for i in ideas)
