"""The prospective-movement record and the PMA's reading on each strategy's records (PROSPECTIVE_RECORD_<strategy>;
owner, 20 December 2026: F-14..F-17 approved as amended, context and recording only, P6-D3 level 1).
trading/prospective_recording.py, planner/prospective.py, pma/evidence.py.

Architecture tests on the REAL engine path (trading/engine.py), for each strategy's idea site:
  (c) every switch off: every record (decisions, trades, order journal, trade manager, safety) identical with and
      without a planner record to attach to; the field absent, not null; the recorder never consulted;
  (d) a strategy's switch on: admission, stop and take profit identical, every record identical once FIELD and the
      "prospective" rows are taken out; only that strategy's records carry FIELD. On the tick and live entry paths
      the idea record is the switch-off record and FIELD is on a separate "prospective" decision row written after
      the order (architecture assurance, 20 December 2026: building the record must never delay the order).
Sites: the finished-candle idea, the live (forming-candle) idea, the EMA pullback's tick entry, the tick strategies
(Momentum, LSR), the trade at open and at close; and the real engine on real candles (Sunday 13 December 22:00 to
Monday 14 December 2026 15:00, the planner's file replayed from the approved sequential STP replay, tests/
functional/fixtures/prospective_recording_20261214, cut to the fields the record copies). Nothing contacts the broker;
every file goes to a temporary folder."""

from __future__ import annotations

import ast
import json
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from strategies.common import BREAKOUT, SELL
from tests.technical.test_trading import S, fresh_transports  # noqa: F401  (fixtures)
from trading import prospective_recording as pr

UTC = timezone.utc
FIELD = pr.FIELD
ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/functional/fixtures/prospective_recording_20261214/snapshots.json"
NAMES = ("EMA_PULLBACK", "BREAKOUT", "SLOW_GRIND", "LEVEL_REVERSAL", "RANGE_TRADE", "MOMENTUM", "LSR", "STP_STRUCTURAL")


def U(*a):
    return datetime(*a, tzinfo=UTC)


def strip(row):
    return {k: v for k, v in row.items() if k != FIELD} if isinstance(row, dict) else row


def is_after(row) -> bool:
    """A "prospective" decision row: the tick and live entry paths' record, written after the order."""
    return isinstance(row, dict) and row.get("kind") == "prospective"


def bare(rows: list) -> list:
    """A switch-on run's rows as the switch-off run writes them: the "prospective" rows dropped, FIELD taken out."""
    return [strip(r) for r in rows if not is_after(r)]


def after_order(decisions: list, idea: dict) -> dict:
    """The idea's "prospective" row: after the idea and after its "order" row (when it had one) in the file."""
    i = decisions.index(idea)
    j = next(k for k in range(i + 1, len(decisions)) if is_after(decisions[k])
             and (decisions[k]["strategy"], decisions[k]["direction"]) == (idea["strategy"], idea["direction"]))
    orders = [k for k in range(i + 1, j) if decisions[k]["kind"] == "order"]
    assert decisions[j]["time_utc"] == idea["time_utc"]                     # as at the idea's tick
    return {"row": decisions[j], "orders_before": orders}


REF = re.compile(r"[A-Z]{2}\d{12}-[0-9a-f]{8}")


def same_run(rows: list) -> list:
    """Each order reference (its tail is random: orders/sender.py) replaced by its order of appearance."""
    seen: dict = {}
    return json.loads(REF.sub(lambda m: f"REF{seen.setdefault(m.group(0), len(seen))}", json.dumps(rows)))


# ---- the news calendar: a copy in a temporary folder (news.table.UnmatchedLog writes beside it) ------------------------

def ev(time, country, event, estimate=None, prev=None, actual=None, impact="high"):
    return {"time_utc": time, "country": country, "event": event, "estimate": estimate, "prev": prev,
            "actual": actual, "impact": impact, "unit": "%"}


# Wednesday 4 November 2026 (the pretend engine's day): UK CPI at 07:00 (released before the 10:05 idea) and UK
# unemployment at 12:00 (after it: forecast only, its actual absent at 10:05).
CALENDAR = {"events": [ev("2026-11-04T07:00:00Z", "GB", "Inflation Rate YoY", 3.7, 3.6, 3.5),
                       ev("2026-11-04T12:00:00Z", "GB", "Unemployment Rate", 4.6, 4.7, 4.8)],
            "covers": ["2026-10-28/2026-11-18"], "last_fetch_utc": None}


@pytest.fixture(autouse=True)
def news_copy(tmp_path, monkeypatch):
    folder = tmp_path / "news_copy"
    folder.mkdir()
    (folder / "calendar.json").write_text(json.dumps(CALENDAR))

    def settings(s):
        class P:
            news = SimpleNamespace(**(vars(s.news) | {"folder": folder}))

            def __getattr__(self, k):
                return getattr(s, k)
        return P()
    monkeypatch.setattr(pr, "news_settings", settings)
    return folder


# ---- the switches --------------------------------------------------------------------------------------------------

def test_one_switch_per_strategy_off_if_left_out_and_documented(pretend_switches):
    from config.settings_loader import load_settings
    from config.switches import OPTIONAL, SWITCHES
    env = (ROOT / ".env.example").read_text().splitlines()
    doc = (ROOT / "docs" / "SETTINGS.md").read_text()
    for n in NAMES:
        name = f"PROSPECTIVE_RECORD_{n}"
        assert OPTIONAL[name] == "off" and SWITCHES[name][0] == name.lower()
        assert f"{name}=off" in env and f"| `{name}` |" in doc
    assert sorted(pr.switch_name(x) for x in pr.RECORDED) == sorted(f"prospective_record_{n.lower()}" for n in NAMES)
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    assert not pr.switched_on(s)
    rec = pr.ProspectiveRecorder(SimpleNamespace(s=s, replay=False))
    assert rec.on is False and rec.pma is None
    assert pr.fields(SimpleNamespace(prospective=rec), BREAKOUT, U(2026, 11, 4, 10), SELL, D("100")) == {}


# ---- the candle engine with pretend strategies (tests/technical/test_trading.py) ------------------------------------

def recommendation(oid="STP-GBPUSD-20261104-0900-7", trade="SELL", low="99.6", high="99.9"):
    return {"id": oid, "lineage": oid, "trade": trade, "status": "ACTIVE", "created_utc": "2026-11-04T09:00:06Z",
            "entry_zone": {"low": low, "high": high, "class": "Major", "levels": []},
            "destinations": {"intermediate": None, "extended": None,
                             "primary": {"price": "97.0", "zone": {"low": "96.8", "high": "97.0", "class": "Major"}},
                             "ranked": [{"price": "97.0", "source": "previous day low", "rank": 1}]},
            "invalidation": {"zone_break_close": "100.6", "structure_break_close": "101.5"},
            "observations": {"reward_to_invalidation": "3.6"}}


def engine_with(S, monkeypatch, tmp_path, switches=(), planner_file=True, **kw):
    from tests.technical.test_orders import Over
    from tests.technical.test_trading import make
    sw = {f"prospective_record_{n.lower()}": (n in switches) for n in NAMES}
    s = Over(S, switches={**vars(S.switches), **sw},
             planner={**vars(S.planner), "folder": tmp_path / "planner"},
             orders={"folder": tmp_path / "orders"}, trade_manager={"folder": tmp_path / "tm"},
             safety={"folder": tmp_path / "safety"}, records={"folder": tmp_path / "records"},
             trading={"pause_file": tmp_path / "control" / "pause_new_trades"},
             dashboard={"status_folder": tmp_path / "status"})
    if planner_file:
        p = Path(s.planner.folder) / s.market.pair / "current.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"opportunities": [recommendation()], "written_utc": "2026-11-04T09:00:06Z",
                                 "current": True}))
    return s, make(s, monkeypatch, **kw)


def records(e):
    def rows(p):
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
    return rows(e.book.decisions_file), rows(e.book.trades_file), rows(e.sender.journal)


def scenario(S, monkeypatch, tmp_path, switches=(), planner_file=True):
    """A finished-candle breakout sell at 10:05, a live breakout sell at 10:10 (99.0 reached on the live price), a
    blocked idea at 10:15; at 10:25:20 a price far above closes the trades at their stops."""
    from tests.technical.test_trading import C, WED, feed, idea, tick
    forming = C[2].start
    ideas = {C[1].start: [idea(BREAKOUT, C[1].start)], C[3].start: [idea(BREAKOUT, C[3].start, allowed=False)]}
    s, (e, ig, tracker, clock, quote) = engine_with(S, monkeypatch, tmp_path, switches, planner_file, candles=C,
                                                    ideas=ideas, live={forming: [(BREAKOUT, SELL, D("99.0"))]})
    e.start(WED)
    feed(e, clock, C[:2])
    clock["t"] = forming + timedelta(seconds=40)
    e.on_price(tick(clock["t"], 98.9))
    feed(e, clock, C[2:5])
    clock["t"] = C[5].start + timedelta(seconds=20)
    e.on_price(tick(clock["t"], 120))                       # far beyond every sell's stop: the trades close
    return s, e


def test_c_off_records_identical_with_and_without_a_record_and_never_consulted(S, monkeypatch, tmp_path):
    monkeypatch.setattr(pr.ProspectiveRecorder, "fields", lambda *a, **k: pytest.fail("consulted while off"))
    monkeypatch.setattr(pr.ProspectiveRecorder, "on_candle", lambda *a, **k: pytest.fail("fed while off"))
    runs = {}
    for with_record in (True, False):
        s, e = scenario(S, monkeypatch, tmp_path / str(with_record), planner_file=with_record)
        runs[with_record] = records(e)
        assert e.prospective.pma is None
    assert same_run(sum(runs[True], [])) == same_run(sum(runs[False], []))
    decisions, trades, _ = runs[True]
    assert [d for d in decisions if d["kind"] == "idea"] and [t for t in trades if t["event"] == "closed"]
    assert not any(FIELD in r for r in sum(runs[True], []))


def test_d_on_only_the_field_is_added_and_it_holds_the_record_and_the_pma_reading(S, monkeypatch, tmp_path):
    runs = {}
    for on in (False, True):
        s, e = scenario(S, monkeypatch, tmp_path / str(on), switches=("BREAKOUT",) if on else ())
        runs[on] = records(e)
    for off_rows, on_rows in zip(runs[False], runs[True]):
        assert same_run(bare(on_rows)) == same_run(off_rows)                 # admission, stop, TP: identical
    decisions, trades, orders = runs[True]
    all_ideas = [d for d in decisions if d["kind"] == "idea"]
    assert len(all_ideas) == 3 and {d.get("live", False) for d in all_ideas} == {True, False}
    [live] = [d for d in all_ideas if d.get("live")]
    assert FIELD not in live                                                 # the live idea: as with the switch off
    after = after_order(decisions, live)
    assert after["orders_before"], "the live idea's record is written after its order"
    ideas = [d for d in all_ideas if not d.get("live")] + [after["row"]]      # finished-candle, blocked; live's row
    assert all(FIELD in d for d in ideas) and len([d for d in decisions if is_after(d)]) == 1
    for d in ideas:
        p = d[FIELD]
        assert p["record"] == "STP-GBPUSD-20261104-0900-7" and p["direction"] == "down"
        assert (p["record_destination"], p["record_invalidation"]) == ("97.0", "100.6")
        assert p["stop"] is None and p["target"] is None and p["reward_to_risk"] is None   # an idea: not known yet
        kinds = [(n["kind"], n["release_utc"][:16]) for n in p["news"]]      # forecasts, then the news build's
        assert kinds == [("forecast", "2026-11-04T07:00"), ("forecast", "2026-11-04T12:00"),
                         ("actual", "2026-11-04T07:00"), ("actual", "2026-11-04T12:00")], kinds
        cpi, jobs = p["news"][2], p["news"][3]
        assert (cpi["actual"], cpi["forecast"], cpi["absent"]) == ("3.5", "3.7", None)
        assert jobs["actual"] is None and jobs["absent"]                    # not yet released at the idea
    assert ideas[0][FIELD]["rr_available"] == "5.0"                           # (100-97)/(100.6-100), existing formula
    assert ideas[0][FIELD]["rr_state"] == "available" and ideas[0][FIELD]["rr_planned"] == "3.6"
    # 100.0 lies above the SELL zone (99.6-99.9): the approach side, not yet on the path; the live idea at 99.0 is on it
    assert ideas[0][FIELD]["membership"] == "direction only"
    assert after["row"][FIELD]["membership"] == "belongs"
    assert ideas[0][FIELD]["record_pma"]["scenario"] == "P:STP-GBPUSD-20261104-0900-7"
    opened = [t for t in trades if t["event"] == "opened"]
    closed = [t for t in trades if t["event"] == "closed"]
    assert opened and closed
    o = opened[0][FIELD]
    assert (o["entry"], o["stop"], o["target"]) == (str(opened[0]["entry_price"]), str(opened[0]["stop_price"]),
                                                    None if opened[0]["take_profit_price"] is None
                                                    else str(opened[0]["take_profit_price"]))
    # its own scenario from the open on: a replayed candle has finished by then, so it is read at once (live, the
    # open's candle has to finish first and the reading at the open is null)
    assert o["strategy_pma"] is None or (o["strategy_pma"]["scenario"].startswith("T:breakout:")
                                         and o["strategy_pma"]["evidence_count"] >= 0)
    c = closed[0][FIELD]
    assert c["strategy_pma"]["scenario"].startswith("T:breakout:") and c["strategy_pma"]["asof"]
    assert not any(FIELD in r for r in orders)


def test_d_only_the_strategy_whose_switch_is_on_carries_the_field(S, monkeypatch, tmp_path):
    s, e = scenario(S, monkeypatch, tmp_path, switches=("EMA_PULLBACK", "SLOW_GRIND"))
    decisions, trades, orders = records(e)
    assert e.prospective.on and e.prospective.pma is not None
    assert not any(FIELD in r for r in decisions + trades + orders)          # the ideas are breakouts


def test_no_anticipated_movement_when_the_planner_has_none_in_the_idea_direction(S, monkeypatch, tmp_path):
    s, e = scenario(S, monkeypatch, tmp_path, switches=("BREAKOUT",), planner_file=False)
    ideas = [d for d in records(e)[0] if (d["kind"] == "idea" and not d.get("live")) or is_after(d)]
    assert len(ideas) == 3 and all(d[FIELD]["record"] == "no anticipated movement" and d[FIELD]["record_pma"] is None
                                   for d in ideas)


def test_a_failing_recorder_is_null_and_the_trades_still_open(S, monkeypatch, tmp_path):
    monkeypatch.setattr(pr.ProspectiveRecorder, "current", lambda self, t: 1 / 0)
    s, e = scenario(S, monkeypatch, tmp_path / "on", switches=("BREAKOUT",))
    s, off = scenario(S, monkeypatch, tmp_path / "off")
    on_rows, off_rows = sum(records(e), []), sum(records(off), [])
    assert same_run(bare(on_rows)) == same_run(off_rows)
    nulls = [d for d in on_rows if (d.get("kind") == "idea" and not d.get("live")) or is_after(d)]
    assert len(nulls) == 3 and all(d[FIELD] is None for d in nulls)


# ---- the EMA pullback's tick entry (EMA_PULLBACK_INTRABAR) -----------------------------------------------------------

def ema_pullback_tick(pretend_switches, tmp, monkeypatch, on):
    """An EMA pullback idea reached on a tick (EMA_PULLBACK_INTRABAR) and sent at once; its records."""
    from strategies.common import BUY, EMA_PULLBACK, Idea
    from tests.technical import test_trading as tt
    s = tt.S.__wrapped__(pretend_switches, tmp)
    s.switches = SimpleNamespace(**(vars(s.switches) | {"ema_pullback_intrabar": True}))
    s, (e, ig, tracker, clock, quote) = engine_with(s, monkeypatch, tmp, ("EMA_PULLBACK",) if on else (), True,
                                                    candles=tt.C, ideas={}, trading_on=True)
    e.start(tt.WED)
    tt.feed(e, clock, tt.C[:2])
    t = tt.C[2].start + timedelta(seconds=30)
    clock["t"] = t + timedelta(seconds=0.2)
    idea = Idea("GBPUSD", EMA_PULLBACK, BUY, t, D("100.0"), "trend", "up", None, "buy side", ["made up"], True, "", {})
    e.runner.pullback_tick = lambda tick, _i=idea: [(_i, tick)]
    e.on_tick(tt.tick(t, "100.4"))
    return records(e)


def test_the_ema_pullback_tick_entry_site(pretend_switches, tmp_path, monkeypatch):
    from strategies.common import BUY, EMA_PULLBACK
    runs = {on: ema_pullback_tick(pretend_switches, tmp_path / str(on), monkeypatch, on) for on in (False, True)}
    for a, b in zip(runs[False], runs[True]):
        assert same_run(bare(b)) == same_run(a)
    [i] = [d for d in runs[True][0] if d["kind"] == "idea"]
    assert i["tick"] is True and FIELD not in i                               # the idea: as with the switch off
    after = after_order(runs[True][0], i)
    assert after["orders_before"], "written after the order"
    a = after["row"]
    assert (a["time_utc"], a["strategy"], a["direction"], a["entry_price"]) == (i["time_utc"], EMA_PULLBACK, BUY,
                                                                            i["entry_price"])
    assert a[FIELD]["strategy"] == EMA_PULLBACK
    assert a[FIELD]["record"] == "no anticipated movement"                    # the planner's only record is a SELL
    assert [t for t in runs[True][1] if t["event"] == "opened"][0][FIELD]["direction"] == "up"


# ---- the tick strategies ------------------------------------------------------------------------------------------

def tick_strategy(tmp, monkeypatch, which, on):
    """A Momentum buy or an LSR sell on the tick (tests/functional/test_tick_strategies_live.py); its records."""
    import tests.functional.test_tick_strategies_live as tl
    base_settings = getattr(tl.settings, "base", tl.settings)

    def settings(t, **kw):
        s = base_settings(t, **kw)
        s.switches.prospective_record_momentum = on
        s.switches.prospective_record_lsr = on
        return s
    settings.base = base_settings
    monkeypatch.setattr(tl, "settings", settings)
    b = tl.momentum_buy(tmp, lsr=False) if which == "momentum" else tl.lsr_sell(tmp, momentum=False)
    return {n: b.rows(n) for n in ("decisions", "trades", "orders")}


@pytest.mark.parametrize("which", ["momentum", "lsr"])
def test_the_tick_strategy_site(tmp_path, monkeypatch, which):
    runs = {on: tick_strategy(tmp_path / str(on), monkeypatch, which, on) for on in (False, True)}
    for n in ("decisions", "trades", "orders"):
        assert same_run(bare(runs[True][n])) == same_run(runs[False][n]), n
        assert not any(FIELD in r or is_after(r) for r in runs[False][n])
    [i] = [d for d in runs[True]["decisions"] if d["kind"] == "idea"]
    assert i["tick"] is True and FIELD not in i                               # the idea: as with the switch off
    after = after_order(runs[True]["decisions"], i)
    assert after["orders_before"], "written after the order"
    a = after["row"]
    assert (a["time_utc"], a["strategy"], a["direction"], a["entry_price"]) == (i["time_utc"], i["strategy"], i["direction"],
                                                                            i["entry_price"])
    assert a[FIELD]["strategy"] == i["strategy"]
    assert a[FIELD]["record"] == "no anticipated movement"                    # no planner file in this run
    [t] = [t for t in runs[True]["trades"] if t["event"] == "opened"]
    assert t[FIELD]["entry"] == str(t["entry_price"])


# ---- the order is sent before the record is built (architecture assurance, 20 December 2026) ------------------------

@pytest.mark.parametrize("path", ["ema pullback tick", "momentum", "lsr", "live breakout"])
def test_on_the_sending_paths_the_order_goes_before_the_record_is_built(S, pretend_switches, tmp_path, monkeypatch,
                                                                         path):
    """Times nothing: with the switch on, the order sender's place is called before the recorder's fields on each
    tick and live entry path (only the trade record at open, written after the order, may follow it)."""
    from orders.sender import OrderSender
    log: list = []
    place, fields = OrderSender.place, pr.ProspectiveRecorder.fields

    def logged_place(self, idea, *a, **k):
        log.append(("place", idea.strategy, idea.time))
        return place(self, idea, *a, **k)

    def logged_fields(self, strategy, t, direction, entry, stop=None, target=None, reference=None):
        log.append(("fields" if reference is None else "fields at open", strategy, t))
        return fields(self, strategy, t, direction, entry, stop, target, reference)
    monkeypatch.setattr(OrderSender, "place", logged_place)
    monkeypatch.setattr(pr.ProspectiveRecorder, "fields", logged_fields)
    if path == "ema pullback tick":
        decisions = ema_pullback_tick(pretend_switches, tmp_path, monkeypatch, True)[0]
    elif path == "live breakout":
        decisions = records(scenario(S, monkeypatch, tmp_path, switches=("BREAKOUT",))[1])[0]
    else:
        decisions = tick_strategy(tmp_path, monkeypatch, path, True)["decisions"]
    # the idea on the sending path: its record's time is its tick's, the time of the idea it sent
    rows = [d for d in decisions if is_after(d)]
    assert len(rows) == 1, rows
    t = datetime.fromisoformat(rows[0]["time_utc"].replace("Z", "+00:00"))
    sends = [i for i, x in enumerate(log) if x[0] == "place" and x[2] == t]
    built = [i for i, x in enumerate(log) if x[0] == "fields" and x[2] == t]
    assert len(sends) == 1 and len(built) == 1, log
    assert sends[0] < built[0], log                     # the idea's record built after its order was sent


# ---- the real engine on real candles, the planner's file replayed ---------------------------------------------------

def replay(tmp, end, snaps, on):
    from prices.calendar import MarketHours
    from stp.source import ReplaySource
    from tests.stp.harness import Alerts, Over, PretendIG, live_settings, live_store, read_records
    from trading.engine import Trading
    s = Over(live_settings(tmp / "env", **{pr.switch_name(x): on for x in pr.RECORDED}), tmp / "run")
    store = live_store(s)
    if not store.read_range("5m", end - timedelta(hours=1), end):
        pytest.skip("the recorded candles are not in this candle store")
    week_open, week_close = MarketHours(s.market_hours).session(end - timedelta(minutes=1))
    clock = {"t": week_open}
    e = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"], replay_end=week_close)
    if snaps is not None:
        e.prospective.source = ReplaySource(snaps)
    e.start(week_open)
    for c in store.read_range("5m", week_open, end):
        if c.end > end:
            break
        clock["t"] = c.start
        e.on_candle(c.end)
    return e, read_records(s)


def load(x):
    try:
        return json.loads(x)
    except ValueError:
        return x


def rows_of(recs):
    return {n: [load(x) for x in v] for n, v in recs.items()}


def test_c_and_d_through_the_real_engine_on_real_candles(tmp_path):
    """Monday 14 December 2026 to 15:00 (the week from its open): (c) every switch off, the records identical with and
    without the planner's replayed file; (d) every switch on, the same trades at the same entries, stops and take
    profits, every record identical once FIELD is taken out, and every idea of a recorded strategy carrying FIELD."""
    snaps = json.loads(FIXTURE.read_text())
    end = U(2026, 12, 14, 15, 0)
    e_none, off_none = replay(tmp_path / "off_none", end, None, False)
    e_off, off = replay(tmp_path / "off", end, snaps, False)
    e_on, on = replay(tmp_path / "on", end, snaps, True)
    assert set(off_none) == set(off) == set(on)
    off_none, off, on = rows_of(off_none), rows_of(off), rows_of(on)
    ideas = with_record = 0
    strategies = set()
    for name in off:
        assert same_run(off_none[name]) == same_run(off[name]), name                       # (c)
        assert not any(isinstance(x, dict) and FIELD in x for x in off[name]), name
        assert same_run(bare(on[name])) == same_run(off[name]), name                       # (d)
        for x in on[name]:
            if isinstance(x, dict) and x.get("kind") == "idea" and (x.get("live") or x.get("tick")):
                assert FIELD not in x, x                         # on a sending path: its "prospective" row instead
                continue
            if isinstance(x, dict) and x.get("kind") in ("idea", "prospective") and name.startswith("records"):
                if x["strategy"] in pr.RECORDED:
                    ideas += 1
                    strategies.add(x["strategy"])
                    assert FIELD in x and x[FIELD] is not None
                    if x[FIELD]["record"] != "no anticipated movement":
                        with_record += 1
                        assert x[FIELD]["record"].startswith("STP-GBPUSD-202612")
                        assert x[FIELD]["record_pma"] is not None
                else:
                    assert FIELD not in x
    assert ideas > 0 and with_record > 0, (ideas, with_record)
    key = lambda e: [(i.strategy, i.direction, mt.opened_at, mt.fill, mt.stop_pips, mt.take_profit_pips)  # noqa: E731
                     for i, mt in e.opened]
    assert key(e_none) == key(e_off) == key(e_on)


# ---- written, never read ------------------------------------------------------------------------------------------

def test_only_the_engine_writes_it_and_nothing_deciding_imports_it():
    users = {}
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT)
        if rel.parts[0] in (".venv", "tests", "research") or "worktrees" in rel.parts \
                or rel == Path("trading/prospective_recording.py"):
            continue
        tree = ast.parse(p.read_text(errors="ignore"))
        for n in ast.walk(tree):
            mods = [n.module] if isinstance(n, ast.ImportFrom) and n.module else \
                [a.name for a in n.names] if isinstance(n, ast.Import) else []
            names = [a.name for a in n.names] if isinstance(n, ast.ImportFrom) else []
            if "trading.prospective_recording" in mods or (mods == ["trading"] and "prospective_recording" in names):
                users.setdefault(rel.as_posix(), True)
            if rel.parts[0] != "pma" and any(m == "pma" or m.startswith("pma.") for m in mods):
                users.setdefault("pma user: " + rel.as_posix(), True)
    assert set(users) == {"trading/engine.py"}, users          # pma is imported by the recorder only
    src = (ROOT / "trading/engine.py").read_text()
    uses = re.findall(r"[^\n]*\bprospective\.[a-z_]+\(?[^\n]*", src)
    allowed = ("**prospective.fields(self, idea.strategy, idea.time, ",       # the finished-candle idea (no send)
               "extra = prospective.fields(self, strategy, t, direction, entry)",   # _prospective_after
               "rec |= prospective.fields(", "row |= prospective.closed(",
               "| prospective.closed(", "prospective.candle(self, c)", "prospective.price(self, tick)",
               "prospective.ProspectiveRecorder(self)")
    for u in uses:
        assert any(a in u for a in allowed), u
    assert src.count("**prospective.fields(") == 1 and src.count("extra = prospective.fields(") == 1
    assert re.findall(r"self\.prospective\b(?!\s*=)", src) == [], "the engine reads its recorder"


def test_on_the_sending_paths_no_record_is_built_before_the_order():
    """trading/engine.py: in _tick_trade, _pullback_entry and the live loop (_live_entries) nothing of the recorder is
    called before the order is placed; the record (_prospective_after) is called in a finally, after the place."""
    tree = ast.parse((ROOT / "trading/engine.py").read_text())
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}

    def calls(node):
        for n in ast.walk(node):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                yield n

    for name in ("_tick_trade", "_pullback_entry", "_live_entries"):
        f = funcs[name]
        places = [c.lineno for c in calls(f) if c.func.attr in ("place", "_place")]
        recorder = [c.lineno for c in calls(f) if (isinstance(c.func.value, ast.Name)
                                                   and c.func.value.id == "prospective")
                    or c.func.attr == "_prospective_after"]
        assert places and recorder, name
        assert min(recorder) > max(places), (name, places, recorder)
        finals = [c for t in ast.walk(f) if isinstance(t, ast.Try) for b in t.finalbody for c in calls(b)]
        assert {c.lineno for c in finals if c.func.attr == "_prospective_after"} == set(recorder), name
    helper = funcs["_prospective_after"]
    assert [c.func.attr for c in calls(helper)] == ["fields", "decision"]
