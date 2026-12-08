"""The structural classification recorder (structure_watch/; owner's approval, 6 December 2026): OBSERVE ONLY."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from structure_watch.classify import (CORRECTION, EMERGING, EST_DOWN, EST_UP, NOT_YET, RANGING, REVERSAL,
                                      Classifier, Hourly, Swing)
from structure_watch.keeper import StructureUpdater

U = timezone.utc
T0 = datetime(2026, 12, 7, 8, 0, tzinfo=U)


@pytest.fixture
def S(pretend_switches):
    return load_settings(switches_from=pretend_switches).for_pair("GBPUSD")


def sw(kind, price, hours_ago):
    t = T0 - timedelta(hours=hours_ago)
    return Swing(kind, D(str(price)), t, t + timedelta(hours=3))


def hourly(seq, highs, lows):
    return Hourly(seq, tuple(sw("high", p, h) for p, h in highs), tuple(sw("low", p, h) for p, h in lows), seq)


UP_H = hourly("up", [(1.2700, 20), (1.2750, 10)], [(1.2650, 25), (1.2690, 15)])        # protected by 1.2690
MIX_H = hourly("mixed", [(1.2760, 20), (1.2740, 10)], [(1.2680, 25), (1.2700, 15)])    # range 1.2680 - 1.2760


def feed(c, h, closes, an=("consolidation", "none"), cons=False, start=0):
    out = []
    for k, x in enumerate(closes):
        out.append(c.step(T0 + timedelta(minutes=5 * (start + k)), D(str(x)), h, an[0], an[1], cons))
    return out


def test_not_enough_structure_then_the_sequence(S):
    c = Classifier(S)
    (r,) = feed(c, hourly("up", [(1.27, 5)], [(1.26, 6)]), [1.265])
    assert r.state == NOT_YET
    (r,) = feed(c, UP_H, [1.272])
    assert (r.state, r.direction, r.boundary) == (EST_UP, "up", D("1.2690"))


def test_a_correction_against_the_hourly_trend_then_resumed(S):
    c = Classifier(S)
    feed(c, UP_H, [1.272])
    (r,) = feed(c, UP_H, [1.271], an=("emerging trend", "down"))
    assert (r.state, r.direction, r.trend) == (CORRECTION, "down", "up")
    (r,) = feed(c, UP_H, [1.2755])                                      # beyond the last swing high 1.2750
    assert r.state == EST_UP and "resumed" in r.reason


def test_one_close_beyond_the_protecting_swing_is_not_a_reversal_two_are(S):
    c = Classifier(S)
    feed(c, UP_H, [1.272])
    (r,) = feed(c, UP_H, [1.2685])
    assert r.state == EST_UP and "(1 of 2)" in r.reason
    (r,) = feed(c, UP_H, [1.2695])                                      # back above: a failed attempt
    assert r.state == EST_UP and any(e["kind"] == "breakout attempt failed" for e in r.events)
    r = feed(c, UP_H, [1.2685, 1.2680])[-1]
    assert (r.state, r.direction, r.trend, r.boundary) == (REVERSAL, "down", "up", D("1.2690"))


def test_a_reversal_fails_with_two_closes_back_and_a_stale_sequence_does_not_end_it(S):
    c = Classifier(S)
    feed(c, UP_H, [1.272]); feed(c, UP_H, [1.2685, 1.2680])
    (r,) = feed(c, UP_H, [1.2670])                                      # the old "up" sequence, no news: stays
    assert r.state == REVERSAL
    r = feed(c, UP_H, [1.2695, 1.2700])[-1]
    assert r.state == EST_UP and "the reversal failed" in r.reason


def test_ranging_movement_between_boundaries_and_a_confirmed_breakout(S):
    c = Classifier(S)
    (r,) = feed(c, MIX_H, [1.2720])
    assert (r.state, r.upper, r.lower) == (RANGING, D("1.2760"), D("1.2680"))
    (r,) = feed(c, MIX_H, [1.2750], an=("emerging trend", "up"))
    assert r.state == RANGING and "movement between the boundaries" in r.reason
    (r,) = feed(c, MIX_H, [1.2765])
    assert r.state == RANGING and "breakout attempt" in r.reason
    (r,) = feed(c, MIX_H, [1.2770])
    assert (r.state, r.direction, r.boundary) == (EMERGING, "up", D("1.2760"))


def test_a_false_breakout_goes_back_to_the_range_it_broke_out_of(S):
    c = Classifier(S)
    feed(c, MIX_H, [1.2720, 1.2765, 1.2770])
    r = feed(c, MIX_H, [1.2750, 1.2745])[-1]
    assert r.state == RANGING and "FALSE BREAKOUT" in r.reason and (r.upper, r.lower) == (D("1.2760"), D("1.2680"))


def test_a_stalled_breakout_becomes_a_range_between_its_extreme_and_the_broken_level(S):
    c = Classifier(S)
    feed(c, MIX_H, [1.2720, 1.2765, 1.2770])
    r = feed(c, MIX_H, [1.2768] * S.market_states.evidence_fades_after_candles, start=3)[-1]
    assert r.state == RANGING and "stalled" in r.reason and (r.upper, r.lower) == (D("1.2770"), D("1.2760"))


def test_consolidation_is_a_condition_not_a_state(S):
    c = Classifier(S)
    feed(c, UP_H, [1.272])
    rs = feed(c, UP_H, [1.272, 1.272, 1.272], cons=True)
    assert [r.consolidation for r in rs] == [False, True, True]       # after 2 candles in a row, as the analyser
    assert all(r.state == EST_UP for r in rs)


def test_a_new_hourly_sequence_down_establishes_a_down_trend(S):
    c = Classifier(S)
    feed(c, MIX_H, [1.2720])
    down = Hourly("down", (sw("high", 1.2760, 20), sw("high", 1.2730, 1)), (sw("low", 1.2690, 25), sw("low", 1.2670, 2)), "down")
    (r,) = feed(c, down, [1.2700])
    assert (r.state, r.boundary) == (EST_DOWN, D("1.2730"))


def test_the_switch_is_off_if_left_out(pretend_switches):
    assert load_settings(switches_from=pretend_switches).switches.structure_observe is False


def test_the_updater_starts_its_own_process_and_never_raises(S):
    calls = []

    class P:
        def __init__(self, *a, **k): calls.append(a[0])
        def poll(self): return None
    u = StructureUpdater(S, popen=P)
    u(T0); u(T0)                                                        # the second waits for the first
    assert len(calls) == 1 and calls[0][-4:] == ["structure_watch", "run", "--pair", "GBPUSD"]

    def boom(*a, **k): raise OSError("no")
    msgs = []
    StructureUpdater(S, warn=msgs.append, popen=boom)(T0)
    assert msgs and "trading is not affected" in msgs[0]


def test_nothing_in_trading_imports_it():
    """Nothing in trading reads the recorder. The Market Context's hourly layer (analyser/context_hourly.py; owner,
    8 December 2026, Phase 1, P1-D4/P1-D5) reuses the recorder's classification RULES (structure_watch/classify.py),
    never its records, its runs or its keeper."""
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2]
    for folder in ("trading", "strategies", "safety", "trade_manager", "analyser", "orders"):
        for f in (root / folder).rglob("*.py") if (root / folder).exists() else []:
            text = f.read_text()
            if f.relative_to(root).as_posix() == "analyser/context_hourly.py":
                text = text.replace("from structure_watch.classify import", "")
            assert "structure_watch" not in text, f


def test_a_recorder_run_appends_and_writes_the_daily_review(S, tmp_path):
    from analyser.states import StateMachine  # noqa: F401  (the recorder uses its consolidation reading)
    from structure_watch import recorder

    class O:
        def __init__(s, b):
            s._b = b
            s.structure_watch = SimpleNamespace(folder=str(tmp_path / "sw"))
            s.market_states = SimpleNamespace(**{k: v for k, v in vars(b.market_states).items()
                                                 if not k.startswith("_")} | {"folder": str(tmp_path / "an")})

        def __getattr__(s, n):
            return getattr(s._b, n)
    o = O(S)
    from prices.store import CandleStore
    store = CandleStore(S.candles.folder, S.candles.compress_after_days)
    if not store.days("5m"):
        pytest.skip("no stored candles on this machine")
    last = store.days("5m")[-1]
    now = datetime(last.year, last.month, last.day, 12, 0, tzinfo=U)
    a = recorder.run(o, now, store)
    b = recorder.run(o, now + timedelta(minutes=5), store)
    folder = tmp_path / "sw" / "GBPUSD"
    assert (folder / "current.json").exists() and list((folder / "daily").glob("*.md"))
    if a.get("candles_written"):
        assert b["candles_written"] <= 1                                 # only new candles are appended
