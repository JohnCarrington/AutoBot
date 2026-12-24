"""O-1, the opportunity recorded on ideas and trades (OPPORTUNITY_RECORDING; owner, 15 December 2026: "O-1 approved as
recording only"; master roadmap section 10.1). trading/opportunity.py.

  1. The switch: off if left out; off, every record exactly as before (no field, not even null);
  2. on: the field on every `idea` decision record (finished-candle, live, tick strategy, STP zone entry) and on the
     trade record at open, with the regime and journey of the Market Context published for the candles finished at
     the 5-minute mark (the D-MI-1 lookup) and every recommendation in STP's published file;
  3. a failing read gives null, one warning, and never stops an idea or an order;
  4. no trading effect: decisions and orders identical with it on and off, through the real engine on real candles
     (Tuesday 8 December to 12:00 and Monday 14 December to 15:00, with the Market Context, regime admission and
     management on), on a tick strategy (Momentum) and on STP zone entry.
Nothing contacts the broker; every file goes to a temporary folder."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

import analyser.context as context_module
from strategies.common import BREAKOUT, SELL
from tests.technical.test_trading import S, fresh_transports  # noqa: F401  (fixtures)
from trading import opportunity as op

UTC = timezone.utc
FIELD = op.FIELD


def U(*a):
    return datetime(*a, tzinfo=UTC)


@pytest.fixture(autouse=True)
def clean_published():
    """The published contexts are process-wide (live: the price service's): each test starts with none."""
    with context_module._LOCK:
        saved = ({k: dict(v) for k, v in context_module._RECENT.items()}, dict(context_module._LATEST))
        context_module._RECENT.clear()
        context_module._LATEST.clear()
    yield
    with context_module._LOCK:
        context_module._RECENT.clear()
        context_module._RECENT.update(saved[0])
        context_module._LATEST.clear()
        context_module._LATEST.update(saved[1])


def strip(row: dict) -> dict:
    return {k: v for k, v in row.items() if k != FIELD}


REF = re.compile(r"[A-Z]{2}\d{12}-[0-9a-f]{8}")


def same_run(rows: list) -> list:
    """The rows with each order reference (its tail is random: orders/sender.py) replaced by its order of appearance,
    so two runs can be compared."""
    seen: dict = {}
    text = json.dumps(rows)
    return json.loads(REF.sub(lambda m: f"REF{seen.setdefault(m.group(0), len(seen))}", text))


# ---- made-up published values ------------------------------------------------------------------------------------

def zone(low, high, klass="Major", ref="previous day low"):
    from analyser.journey import ZoneRef
    return ZoneRef(D(low), D(high), klass, ref)


def fake_context(candle_utc):
    regime = SimpleNamespace(regime="RANGING", direction="none", since_utc=U(2026, 11, 4, 8, 0), range_low=D("12990"),
                             range_high=D("13060"), relation_to_h4="none", h4_condition="CORRECTION_ACTIVE")
    journey = SimpleNamespace(direction="down", status="UNDER WAY", live=True, origin=D("13080.5"),
                              origin_utc=U(2026, 11, 4, 7, 0), extreme=D("13001.2"), travelled_pips=D("79.3"),
                              destination=zone("12980", "12990"), intermediate=None, extended=zone("12940", "12950"),
                              remaining_near_pips=D("11.2"), remaining_far_pips=D("21.2"), remaining_limit_pips=None,
                              structural_limit=None, at_destination=False, destination_tests=0, rejected_at=None,
                              relation_to_h4="with")
    return SimpleNamespace(candle_utc=candle_utc, regime=regime, journey=journey)


def stp_file(s, opps, written="2026-11-04T10:00:03Z"):
    p = Path(s.planner.folder) / s.market.pair / "current.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"opportunities": opps, "recent": [], "written_utc": written, "current": True}))
    return p


def recommendation(oid="STP-GBPUSD-20261104-0900-7", trade="SELL", low="13040", high="13050"):
    return {"id": oid, "lineage": oid, "trade": trade, "status": "ACTIVE", "created_utc": "2026-11-04T09:00:06Z",
            "entry_zone": {"low": low, "high": high, "class": "Major", "levels": []},
            "destinations": {"intermediate": None, "extended": None,
                             "primary": {"price": "13017.6", "zone": {"low": "13012", "high": "13017.6",
                                                                      "class": "Major"}}},
            "invalidation": {"zone_break_close": "13053", "structure_break_close": "13125.9",
                             "destination_first": "13017.6", "destination_first_applies": True}}


# ---- 1. the switch -------------------------------------------------------------------------------------------------

def test_the_switch_is_off_if_left_out_and_documented():
    from config.switches import OPTIONAL, SWITCHES
    assert OPTIONAL["OPPORTUNITY_RECORDING"] == "off"
    assert SWITCHES["OPPORTUNITY_RECORDING"][0] == "opportunity_recording"
    root = Path(__file__).resolve().parents[2]
    assert "OPPORTUNITY_RECORDING=off" in (root / ".env.example").read_text().splitlines()
    assert "| `OPPORTUNITY_RECORDING` |" in (root / "docs" / "SETTINGS.md").read_text()


def test_left_out_of_env_the_loaded_switch_is_off(pretend_switches):
    from config.settings_loader import load_settings
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    assert s.switches.opportunity_recording is False
    assert op.fields(SimpleNamespace(opportunity=op.OpportunityRecorder(SimpleNamespace(s=s, replay=False))),
                     U(2026, 11, 4, 10, 0)) == {}


# ---- the candle engine with pretend strategies (tests/technical/test_trading.py) ------------------------------------

def engine_with(S, monkeypatch, on, tmp_path, **kw):
    from tests.technical.test_orders import Over
    from tests.technical.test_trading import make
    s = Over(S, switches={**vars(S.switches), "opportunity_recording": on},
             planner={**vars(S.planner), "folder": tmp_path / "planner"},
             orders={"folder": tmp_path / "orders"}, trade_manager={"folder": tmp_path / "tm"},
             safety={"folder": tmp_path / "safety"}, records={"folder": tmp_path / "records"},
             trading={"pause_file": tmp_path / "control" / "pause_new_trades"},
             dashboard={"status_folder": tmp_path / "status"})
    return s, make(s, monkeypatch, **kw)


def records(e):
    def rows(p):
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
    return rows(e.book.decisions_file), rows(e.book.trades_file), rows(e.sender.journal)


def scenario(S, monkeypatch, on, tmp_path):
    """A finished-candle breakout sell at 10:05, a live breakout sell at 10:10 (99.0 reached on the live price), a
    blocked idea at 10:15; the 10:05 trade closes at 10:20 when the pretend price runs into its stop."""
    from tests.technical.test_trading import C, WED, feed, idea, tick
    forming = C[2].start
    ideas = {C[1].start: [idea(BREAKOUT, C[1].start)],
             C[3].start: [idea(BREAKOUT, C[3].start, allowed=False)]}
    s, (e, ig, tracker, clock, quote) = engine_with(S, monkeypatch, on, tmp_path, candles=C, ideas=ideas,
                                                    live={forming: [(BREAKOUT, SELL, D("99.0"))]})
    e.start(WED)
    feed(e, clock, C[:2])
    clock["t"] = forming + timedelta(seconds=40)
    e.on_price(tick(clock["t"], 98.9))
    feed(e, clock, C[2:5])
    return s, e


def test_off_every_record_is_exactly_as_before(S, monkeypatch, tmp_path):
    """Off: no idea record and no trade record has the field, not even null; and nothing is read for it."""
    monkeypatch.setattr(op.OpportunityRecorder, "build", lambda self, t: pytest.fail("read while off"))
    s, e = scenario(S, monkeypatch, False, tmp_path)
    decisions, trades, orders = records(e)
    assert [d for d in decisions if d["kind"] == "idea"]
    assert [t for t in trades if t["event"] == "opened"]
    assert not any(FIELD in r for r in decisions + trades + orders)


def test_on_the_field_is_on_every_idea_and_the_trade_at_open(S, monkeypatch, tmp_path):
    """On: the finished-candle, live and blocked ideas and the trade records carry the regime, the journey and STP's
    published recommendations, read at the finished candle's end (the D-MI-1 lookup: the context published for the
    candles finished by the 5-minute mark)."""
    asked = []

    def published(settings, t):
        asked.append(t)
        return fake_context(t - timedelta(minutes=5))
    monkeypatch.setattr(context_module, "published_before", published)
    from tests.technical.test_orders import Over
    planner = tmp_path / "planner"
    stp_file(Over(S, planner={**vars(S.planner), "folder": planner}), [recommendation()])
    s, e = scenario(S, monkeypatch, True, tmp_path)
    decisions, trades, orders = records(e)
    ideas = [d for d in decisions if d["kind"] == "idea"]
    assert len(ideas) == 3 and all(FIELD in d for d in ideas)
    assert {d.get("live", False) for d in ideas} == {True, False}
    assert any(d["allowed"] is False for d in ideas)
    assert all(t.second == 0 and t.minute % 5 == 0 for t in asked)  # always a 5-minute mark, never the wall clock
    live = next(d for d in ideas if d.get("live"))
    assert live[FIELD]["context_candle_end_utc"] == "2026-11-04T10:10:00Z"   # the 10:10:40 tick: candles to 10:10
    o = ideas[0][FIELD]
    assert set(o) == {"context_candle_end_utc", "regime", "journey", "stp"}
    assert o["regime"] == {"regime": "RANGING", "direction": "none", "since_utc": "2026-11-04T08:00:00Z",
                           "range_low": "12990", "range_high": "13060", "relation_to_h4_journey": "none",
                           "h4_condition": "CORRECTION_ACTIVE"}
    j = o["journey"]
    assert (j["direction"], j["status"], j["origin"], j["remaining_near_pips"], j["at_destination"], j["rejected"]) == \
        ("down", "UNDER WAY", "13080.5", "11.2", False, False)
    assert j["destination"] == {"low": "12980", "high": "12990", "class": "Major", "reference": "previous day low"}
    [r] = o["stp"]["recommendations"]
    assert r == {"id": "STP-GBPUSD-20261104-0900-7", "lineage": "STP-GBPUSD-20261104-0900-7", "direction": "SELL",
                 "status": "ACTIVE", "created_utc": "2026-11-04T09:00:06Z",
                 "entry_zone": {"low": "13040", "high": "13050", "class": "Major"},
                 "destinations": {"intermediate": None, "extended": None,
                                  "primary": {"price": "13017.6", "zone_low": "13012", "zone_high": "13017.6",
                                              "zone_class": "Major"}},
                 "invalidation": {"zone_break_close": "13053", "structure_break_close": "13125.9",
                                  "destination_first": "13017.6", "destination_first_applies": True}}
    assert o["stp"]["written_utc"] == "2026-11-04T10:00:03Z" and o["stp"]["current"] is True
    opened = [t for t in trades if t["event"] == "opened"]
    assert opened and all(t[FIELD]["regime"]["regime"] == "RANGING" for t in opened)
    assert not any(FIELD in r for r in orders)               # the order journal is not a record of this field


def test_a_failing_read_is_null_warned_once_and_the_trades_still_open(S, monkeypatch, tmp_path, caplog):
    def boom(settings, t):
        raise RuntimeError("context store gone")
    monkeypatch.setattr(context_module, "published_before", boom)
    from stp.source import FileSource
    monkeypatch.setattr(FileSource, "current", lambda self: (_ for _ in ()).throw(OSError("planner folder gone")))
    with caplog.at_level(logging.WARNING, logger="autobot.trading.opportunity"):
        s, e = scenario(S, monkeypatch, True, tmp_path / "on")
    s, off = scenario(S, monkeypatch, False, tmp_path / "off")
    decisions, trades, orders = records(e)
    ideas = [d for d in decisions if d["kind"] == "idea"]
    assert len(ideas) == 3
    for d in ideas:
        assert d[FIELD]["regime"] is None and d[FIELD]["journey"] is None and d[FIELD]["stp"] is None
    assert same_run([strip(r) for r in decisions + trades + orders]) == same_run(sum(records(off), []))
    assert [t for t in trades if t["event"] == "opened"]
    assert len([r for r in caplog.records if r.name == "autobot.trading.opportunity"]) == 1


def test_a_failure_building_the_whole_field_is_null(S, monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(op.OpportunityRecorder, "build", lambda self, t: 1 / 0)
    with caplog.at_level(logging.WARNING, logger="autobot.trading.opportunity"):
        s, e = scenario(S, monkeypatch, True, tmp_path)
    decisions, trades, orders = records(e)
    ideas = [d for d in decisions if d["kind"] == "idea"]
    assert len(ideas) == 3 and all(d[FIELD] is None for d in ideas)
    assert all(t[FIELD] is None for t in trades if t["event"] == "opened")
    assert len([r for r in caplog.records if r.name == "autobot.trading.opportunity"]) == 1


def test_no_context_published_and_no_planner_file_give_null_without_a_warning(S, monkeypatch, tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="autobot.trading.opportunity"):
        s, e = scenario(S, monkeypatch, True, tmp_path)
    ideas = [d for d in records(e)[0] if d["kind"] == "idea"]
    assert ideas and all(d[FIELD]["regime"] is None and d[FIELD]["stp"] is None for d in ideas)
    assert not [r for r in caplog.records if r.name == "autobot.trading.opportunity"]


def test_no_trading_effect_with_pretend_strategies(S, monkeypatch, tmp_path):
    """The same decisions, trades and orders with it on and off: only the field differs."""
    monkeypatch.setattr(context_module, "published_before", lambda s, t: fake_context(t - timedelta(minutes=5)))
    runs = {}
    for on in (False, True):
        s, e = scenario(S, monkeypatch, on, tmp_path / str(on))
        runs[on] = records(e)
    for off_rows, on_rows in zip(runs[False], runs[True]):
        assert same_run([strip(r) for r in on_rows]) == same_run(off_rows)
    assert any(FIELD in r for r in runs[True][0])


# ---- the real Market Context, published as live ---------------------------------------------------------------------

def test_a_real_published_context_is_copied_as_published(tmp_path):
    """Monday 14 December 2026, the 14:15 candle (RANGING): the field copies the regime and journey of the context the
    price service would have published for it, found from a tick at 14:20:02.037 (the D-MI-1 lookup)."""
    from analyser.context import ContextBefore, publish
    from tests.stp.harness import Over, live_settings, live_store
    s = Over(live_settings(tmp_path / "env", market_context=True, opportunity_recording=True), tmp_path / "run")
    store = live_store(s)
    if not store.read_range("5m", U(2026, 12, 14, 14, 0), U(2026, 12, 14, 14, 20)):
        pytest.skip("the recorded candles are not in this candle store")
    ctx = ContextBefore(s, store)(U(2026, 12, 14, 14, 20))
    publish(ctx)
    rec = op.OpportunityRecorder(SimpleNamespace(s=s, replay=False))
    o = rec.fields(datetime(2026, 12, 14, 14, 20, 2, 37000, tzinfo=UTC))[FIELD]
    assert o["context_candle_end_utc"] == "2026-12-14T14:20:00Z"
    assert o["regime"]["regime"] == ctx.regime.regime
    if ctx.regime.regime == "RANGING":
        assert (o["regime"]["range_low"], o["regime"]["range_high"]) == (str(ctx.regime.range_low),
                                                                         str(ctx.regime.range_high))
    assert o["regime"]["relation_to_h4_journey"] == ctx.regime.relation_to_h4
    if ctx.journey is not None:
        assert (o["journey"]["direction"], o["journey"]["origin"]) == (ctx.journey.direction, str(ctx.journey.origin))
    assert o["stp"] is None                                   # no planner file in the run's folder


# ---- no trading effect through the real engine on real candles -----------------------------------------------------

@pytest.mark.parametrize("end", [U(2026, 12, 8, 12, 0), U(2026, 12, 14, 15, 0)], ids=["8dec-12h", "14dec-15h"])
def test_no_trading_effect_through_the_real_engine_on_real_candles(tmp_path, end):
    """Through the real engine (paper mode) with the Market Context, regime admission and regime management on: every
    record of the run (decisions, trades, the order journal, the trade manager, safety) identical with the recording
    on and off, once the field is taken out; on, every idea and every opened trade has it."""
    from tests.stp.harness import Over, live_settings, live_store, read_records, replay_day
    runs = {}
    for on in (False, True):
        s = Over(live_settings(tmp_path / f"env{on}", market_context=True, regime_admission=True,
                               regime_management=True, opportunity_recording=on), tmp_path / f"run{on}")
        store = live_store(s)
        if not store.read_range("5m", end - timedelta(hours=1), end):
            pytest.skip("the recorded candles are not in this candle store")
        r = replay_day(s, store, end)
        runs[on] = (r["engine"], read_records(s))
    off, on = runs[False][1], runs[True][1]
    assert set(off) == set(on)
    ideas = opened = 0
    for name in off:
        a = [json.loads(x) if x.startswith("{") else x for x in off[name]]
        b = [json.loads(x) if x.startswith("{") else x for x in on[name]]
        assert not any(isinstance(x, dict) and FIELD in x for x in a), name
        assert same_run([strip(x) if isinstance(x, dict) else x for x in b]) == same_run(a), name
        for x in b:
            if isinstance(x, dict) and x.get("kind") == "idea":
                ideas += 1
                assert FIELD in x
            if isinstance(x, dict) and x.get("event") == "opened" and "reference" in x and "strategy" in x \
                    and name.startswith("records"):
                opened += 1
                assert FIELD in x
    assert ideas > 0
    eng_off, eng_on = runs[False][0], runs[True][0]
    assert [(i.strategy, i.direction, mt.opened_at, mt.fill) for i, mt in eng_off.opened] == \
        [(i.strategy, i.direction, mt.opened_at, mt.fill) for i, mt in eng_on.opened]


# ---- the tick strategies (Momentum) -------------------------------------------------------------------------------

def test_a_tick_strategy_idea_and_trade_carry_it_and_nothing_else_changes(tmp_path, monkeypatch):
    """Momentum's first buy on Wednesday 9 December (tests/functional/test_tick_strategies_live.py) with it off and on:
    the same orders and trades; on, its idea record and its trade record have the field."""
    import tests.functional.test_tick_strategies_live as tl
    monkeypatch.setattr(context_module, "published_before", lambda s, t: fake_context(t - timedelta(minutes=5)))
    base_settings = tl.settings
    runs = {}
    for on in (False, True):
        def settings(tmp, _on=on, **kw):
            s = base_settings(tmp, **kw)
            s.switches.opportunity_recording = _on
            return s
        monkeypatch.setattr(tl, "settings", settings)
        b = tl.momentum_buy(tmp_path / str(on))
        runs[on] = {n: b.rows(n) for n in ("decisions", "trades", "orders")}
    for n in ("decisions", "trades", "orders"):
        assert same_run([strip(r) for r in runs[True][n]]) == same_run(runs[False][n]), n
        assert not any(FIELD in r for r in runs[False][n])
    [i] = [d for d in runs[True]["decisions"] if d["kind"] == "idea"]
    assert i["tick"] is True and i["strategy"] == "Momentum" and i[FIELD]["regime"]["regime"] == "RANGING"
    assert i[FIELD]["context_candle_end_utc"] == "2026-12-09T06:00:00Z"        # the example since every strategy keeps the entry hours (23 December 2026)
    [t] = [t for t in runs[True]["trades"] if t["event"] == "opened"]
    assert t[FIELD]["journey"]["direction"] == "down"


# ---- STP zone entry --------------------------------------------------------------------------------------------------

def test_stp_zone_entry_idea_and_trade_carry_it_and_nothing_else_changes(tmp_path, monkeypatch):
    """STP zone entry's sell (tests/functional/test_stp_zone_entry_20261214.py) with it off and on: the same orders
    and records; on, the idea (which keeps `opportunity`, the recommendation's ID) and the trade carry the field, with
    the recommendation as published."""
    import tests.functional.test_stp_zone_entry_20261214 as tz
    monkeypatch.setattr(context_module, "published_before", lambda s, t: fake_context(t - timedelta(minutes=5)))
    runs = {}
    for on in (False, True):
        clock = tz.Clock(tz.U(10))
        s = tz.make_settings(tmp_path / str(on))
        s.switches.opportunity_recording = on
        store = tz.Store(tz.U(10))
        src = tz.File(clock)
        src.opps = [tz.opp("STP-S1", "SELL", 13040, 13050, tz.U(9))]
        p = Path(s.planner.folder) / s.market.pair / "current.json"   # the published file, as the planner writes it
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(src.current()))
        e = tz.Engine(s, store, clock, src)
        e.opportunity = op.OpportunityRecorder(e)
        e.tick(tz.U(10, 0, 1), "13051.0")
        e.tick(tz.U(10, 0, 2), "13050.0")
        assert len(tz.trades(e)) == 1
        trades_file = e.book.trades_file
        runs[on] = {"decisions": tz.decisions(s), "orders": tz.orders(s),
                    "trades": [json.loads(x) for x in trades_file.read_text().splitlines()]}
    for n in runs[False]:
        assert same_run([strip(r) for r in runs[True][n]]) == same_run(runs[False][n]), n
        assert not any(FIELD in r for r in runs[False][n])
    [i] = [d for d in runs[True]["decisions"] if d["kind"] == "idea"]
    assert i["opportunity"] == "STP-S1" and i["zone_entry"] is True
    [r] = i[FIELD]["stp"]["recommendations"]
    assert (r["id"], r["direction"], r["entry_zone"]["low"], r["entry_zone"]["high"], r["invalidation"]["zone_break_close"]) \
        == ("STP-S1", "SELL", "13040", "13050", "13053")
    [t] = [t for t in runs[True]["trades"] if t["event"] == "opened"]
    assert t["strategy"] == "STP structural" and t[FIELD]["stp"]["recommendations"][0]["id"] == "STP-S1"


# ---- written, never read --------------------------------------------------------------------------------------------

def test_nothing_outside_the_recorder_reads_the_field():
    """Rule 1: the field's name appears only where it is written (the recorder) in the bot's code."""
    root = Path(__file__).resolve().parents[2]
    hits = []
    for p in root.rglob("*.py"):
        rel = p.relative_to(root)
        if rel.parts[0] in (".venv", "tests", "acceptance", "research") or "worktrees" in rel.parts:
            continue
        if FIELD in p.read_text(errors="ignore") and rel != Path("config/switches.py"):
            hits.append(str(rel))
    assert hits == ["trading/opportunity.py"]          # and the switch's own description (config/switches.py)


def test_admission_execution_safety_and_management_never_consume_the_recording():
    """Owner, 16 December 2026: the recording-only dependency is permitted in the boundary tests, "while explicitly
    retaining enforcement that admission, execution, safety and trade management cannot consume the recorded
    information". Only the engine and STP zone entry import the recorder, only its writer names, and only to add the
    field to a record being written; no deciding package imports it at all."""
    import ast
    root = Path(__file__).resolve().parents[2]
    deciding = ("strategies", "orders", "safety", "trade_manager", "rejection", "analyser", "levels", "stp", "planner",
                "records")
    users = {}
    for p in root.rglob("*.py"):
        rel = p.relative_to(root)
        if rel.parts[0] in (".venv", "tests", "acceptance", "research") or "worktrees" in rel.parts or rel == Path("trading/opportunity.py"):
            continue
        for n in ast.walk(ast.parse(p.read_text(errors="ignore"))):
            if isinstance(n, ast.ImportFrom) and n.module == "trading.opportunity":
                users.setdefault(rel.as_posix(), set()).update(a.name for a in n.names)
            elif isinstance(n, ast.Import) and any(a.name == "trading.opportunity" for a in n.names):
                users.setdefault(rel.as_posix(), set()).add("*module*")
    assert not [u for u in users if u.split("/")[0] in deciding], users
    assert users == {"trading/engine.py": {"OpportunityRecorder", "fields"}, "trading/stp_zone_entry.py": {"fields"}}
    # every use of the writer adds the field to a record being written; its value is never tested or passed on
    import re
    for rel in users:
        src = (root / rel).read_text()
        uses = re.findall(r"[^\n]*opportunity_fields\([^\n]*", src)
        assert uses, rel
        for u in uses:
            if "import" in u:
                continue
            assert "**opportunity_fields(" in u or "rec |= opportunity_fields(" in u, (rel, u)
    eng = (root / "trading/engine.py").read_text()
    assert re.findall(r"self\.opportunity\b(?!\s*=)", eng) == [], "the engine reads its recorder outside fields()"
