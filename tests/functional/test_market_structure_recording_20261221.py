"""The prospective record's PMA reads its structure events from the SHARED market structure (owner, 21 December 2026:
"Complete the integration with the shared market-structure module"; 20 December 2026: "Do not create additional
independent copies of market structure or directional assessment"). Recording only.

  * the M5 / hourly structure events the shared observer publishes at each M5 close (market_structure.htf
    Live.close, PUBLISHED_AT_M5_CLOSE) reach the PMA at that close (trading/prospective_recording.py on_candle);
  * no event is dated after the close it is given at;
  * the hourly range reading (market_structure.hourly, via "1h provider") is context only: it never sets or changes
    the PMA's movement status or verdict (owner correction 7.8);
  * every switch off: the shared structure is never built and every record is as before;
  * the recorder's instance never steps the strategies' hourly layer (no trading path is touched);
  * no recording-side module computes structure of its own (they import none of the structure engines)."""

from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from market_structure import htf as H
from pma.evidence import CONTEXT, PMA, Level, Scenario
from tests.functional.test_prospective_recording_20261220 import NAMES, records, same_run, scenario
from tests.technical.test_trading import S  # noqa: F401  (fixture)
from trading import prospective_recording as pr

UTC = timezone.utc
ROOT = Path(__file__).resolve().parents[2]
T0 = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)


def bar(k, o=D("1.2700")):
    start = T0 + timedelta(minutes=5 * k)
    return SimpleNamespace(start=start, end=start + timedelta(minutes=5), sell_high=o + D("0.0005"),
                           sell_low=o - D("0.0005"), sell_close=o, high=o + D("0.0005"), low=o - D("0.0005"), close=o)


class FakeLive:
    """Stands in for market_structure.htf.Live: records what it is stepped with, publishes the given events."""

    def __init__(self, by_end):
        self.by_end, self.clock, self.stepped = by_end, T0 - timedelta(days=1), []

    def close(self, c, ticks=()):
        self.stepped.append(c.end)
        self.clock = c.end
        return list(self.by_end.get(c.end, ()))


def recorder(monkeypatch, live):
    s = SimpleNamespace(market=SimpleNamespace(points_per_pip="0.0001"), chart=SimpleNamespace(price="sell"),
                        switches=SimpleNamespace(prospective_record_breakout=True))
    monkeypatch.setattr(pr, "switched_on", lambda *a, **k: True)
    rec = pr.ProspectiveRecorder(SimpleNamespace(s=s, replay=True, store=None))
    rec._ms = live
    monkeypatch.setattr(rec, "current", lambda *a, **k: {})
    return rec


def up_scenario(t):
    return Scenario("breakout", "T:x", "up", t, Level(D("1.2690"), t, "entry"),
                    destination=Level(D("1.2800"), t, "tp"), stop=Level(D("1.2650"), t, "stop"))


def test_events_published_at_the_close_reach_the_pma_at_that_close(monkeypatch):
    c0, c1 = bar(0), bar(1)
    ev = dict(tf="5m", kind="higher_high", t=c1.end.isoformat(), price="1.2705", ref=dict(price="1.2702"),
              detail="confirmed swing comparison", via="5m close")
    live = FakeLive({c1.end: [ev]})
    rec = recorder(monkeypatch, live)
    rec.on_candle(c0)
    rec.pma.add(up_scenario(c0.end))
    rec.on_candle(c1)
    assert live.stepped == [c0.end, c1.end]                              # once per finished candle, in order
    [e] = [e for e in rec.pma.evidence("T:x") if e.basis == "m5_structure"]
    assert (e.kind, e.t, e.relation) == ("progress_swing", c1.end, "supporting")
    a = rec.pma.assess("T:x")
    assert a["movement_status"] == "continuing" and a["defining_evidence"]["kind"] == "progress_swing"


def test_a_candle_already_seen_does_not_step_the_shared_structure_again(monkeypatch):
    live = FakeLive({})
    rec = recorder(monkeypatch, live)
    rec.on_candle(bar(0))
    rec.on_candle(bar(0))
    assert live.stepped == [bar(0).end]


def test_a_failing_shared_structure_gives_no_events_and_the_pma_still_reads_prices(monkeypatch):
    class Broken(FakeLive):
        def close(self, c, ticks=()):
            raise RuntimeError("store unreadable")
    rec = recorder(monkeypatch, Broken({}))
    rec.on_candle(bar(0))
    rec.on_candle(bar(1))
    assert rec._ms is None and rec._ms_off and rec.pma.clock == bar(1).end
    assert rec.structure_events(bar(2)) == ()


def test_the_hourly_range_reading_is_context_only_and_never_changes_movement_status():
    c = [bar(k) for k in range(4)]
    rng = dict(tf="1h", kind="structure_range", t=None, detail="MarketContext hourly range", via="1h provider")
    for first in ("progress", None):
        runs = {}
        for with_range in (False, True):
            p = PMA(D("0.0001"))
            p.on_m5_close(c[0].start, c[0].end, c[0].sell_high, c[0].sell_low, c[0].sell_close)
            p.add(up_scenario(c[0].end))
            for b in c[1:]:
                hi = b.sell_high + (D("0.0020") if first else 0)
                evs = [dict(rng, t=b.end.isoformat())] if with_range else []
                p.on_m5_close(b.start, b.end, hi, b.sell_low, b.sell_close, evs, has_ticks=False)
            runs[with_range] = p
        a, b_ = runs[False].assess("T:x"), runs[True].assess("T:x")
        for k in ("verdict", "movement_status", "defining_evidence", "state"):
            assert a[k] == b_[k], k
        ctx = [e for e in runs[True].evidence("T:x") if e.kind == "consolidation"]
        assert ctx and all(e.relation == CONTEXT and not e.defining for e in ctx)


def test_the_shared_module_publishes_only_the_pmas_kinds_dated_at_or_before_the_close():
    trace = [dict(tf="5m", kind="higher_low", via="5m close"), dict(tf="1h", kind="structure_range", via="1h provider"),
             dict(tf="4h", kind="structure_read", via="4h close"), dict(tf="5m", kind="x", via="episode"),
             dict(tf="1h", kind="lower_high", via="1h evidence")]
    assert H.published_at_m5_close(trace) == trace[:2]
    assert H.PUBLISHED_AT_M5_CLOSE == (("5m", "5m close"), ("1h", "1h provider"))
    from pma import evidence as E                       # the PMA's own reader takes exactly these (attach)
    assert '("5m", "5m close"),' in Path(E.__file__).read_text() and '("1h", "1h provider")' in \
        Path(E.__file__).read_text()


def test_on_stored_candles_the_events_are_point_in_time():
    """A short stored window (Monday 14 December 2026, 07:00-08:00): every event Live.close returns is dated at or
    before the close it was returned at, and comes from the 5m / hourly scales only."""
    from tests.stp.harness import live_settings, live_store
    s = live_settings()
    st = live_store(s)
    a, b = datetime(2026, 12, 14, 7, 0, tzinfo=UTC), datetime(2026, 12, 14, 8, 0, tzinfo=UTC)
    cs = [c for c in st.read_range("5m", a, b) if c.end <= b]
    if len(cs) < 10:
        pytest.skip("the recorded candles are not in this candle store")
    lv = H.Live(cs[0].start, settings=s, store=st, evidence=False)
    seen = 0
    for c in cs:
        for e in lv.close(c):
            assert datetime.fromisoformat(e["t"]) <= c.end, (c.end, e)
            assert (e["tf"], e["via"]) in H.PUBLISHED_AT_M5_CLOSE
            seen += 1
    assert seen > 0
    assert "NOT VALIDATED" in H.SOURCES["1w"]["status"] and "NOT VALIDATED" in H.SOURCES["1d"]["status"]


def test_switch_off_the_shared_structure_is_never_built_and_records_are_identical(S, monkeypatch, tmp_path):
    class Never:
        def __init__(self, *a, **k):
            pytest.fail("the shared structure was built with every switch off")
    runs = []
    for patched in (False, True):
        if patched:
            monkeypatch.setattr(H, "Live", Never)
        s, e = scenario(S, monkeypatch, tmp_path / str(patched))
        assert e.prospective.pma is None and getattr(e.prospective, "_ms", None) is None
        runs.append(records(e))
    assert same_run(sum(runs[0], [])) == same_run(sum(runs[1], []))
    assert not any(pr.FIELD in r for r in sum(runs[1], []))


def test_switch_on_the_engine_builds_one_shared_structure_and_steps_it_at_each_close(S, monkeypatch, tmp_path):
    """Through the engine (the pretend runner, no candle store): one instance of the shared module, built with the
    engine's own settings and store, research evidence off, stepped once per finished candle in time order, the same
    candles the PMA sees; it is the recorder's own (the strategies' hourly layer is never stepped by it). The real
    Live on stored candles through the real engine: tests/functional/test_prospective_recording_20261220.py
    test_c_and_d_through_the_real_engine_on_real_candles."""
    built = []

    class Spy(FakeLive):
        def __init__(self, start, *, settings, store, evidence=True):
            super().__init__({})
            self.args, self.clock = (start, settings, store, evidence), start     # as Live: its clock starts at start
            built.append(self)
    monkeypatch.setattr(H, "Live", Spy)
    s, e = scenario(S, monkeypatch, tmp_path, switches=("BREAKOUT",))
    assert len(built) == 1 and e.prospective._ms is built[0] and not getattr(e.prospective, "_ms_off", False)
    start, settings, store, evidence = built[0].args
    assert settings is e.s and store is e.store and evidence is False
    st = built[0].stepped
    assert st == sorted(set(st)) and st[-1] <= e.prospective.pma.clock and start < st[0]   # the queue: prices at once
    assert all(not isinstance(x, H.Live) for x in vars(e.runner).values())


# ---- one copy of structure: the recording side computes none of its own --------------------------------------------

RECORDING = ("pma/evidence.py", "pma/watcher.py", "planner/prospective.py", "trading/prospective_recording.py",
             "news/context.py")
ENGINES = ("analyser.context", "analyser.context_hourly", "planner.structure", "planner.assess", "structure_watch",
           "market_structure.hourly", "market_structure.movement")


def test_the_recording_side_reads_structure_only_through_the_shared_module():
    for rel in RECORDING:
        for n in ast.walk(ast.parse((ROOT / rel).read_text())):
            mods = [n.module or ""] if isinstance(n, ast.ImportFrom) else \
                [a.name for a in n.names] if isinstance(n, ast.Import) else []
            for m in mods:
                assert not any(m == x or m.startswith(x + ".") for x in ENGINES), (rel, m)
    src = (ROOT / "trading/prospective_recording.py").read_text()
    assert "from market_structure.htf import Live" in src
    assert "self.structure_events(c)" in src and "cl, (), has_ticks" not in src


def test_every_switch_name_is_still_covered():
    assert len(NAMES) == len(pr.RECORDED)
