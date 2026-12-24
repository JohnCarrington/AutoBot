"""The prospective-movement record and the PMA's reading on each strategy's records (PROSPECTIVE_RECORD_<strategy>;
owner, 20 December 2026: F-14..F-17 approved as amended, context and recording only, P6-D3 level 1).
trading/prospective_recording.py, planner/prospective.py, pma/evidence.py.

Architecture tests on the REAL engine path (trading/engine.py), for each strategy's idea site:
  (c) every switch off: every record (decisions, trades, order journal, trade manager, safety) identical with and
      without a planner record to attach to; the field absent, not null; the recorder never consulted;
  (d) a strategy's switch on: admission, stop and take profit identical, every record identical once FIELD and the
      "prospective" rows are taken out; only that strategy's records carry FIELD. On every path the idea and opened
      records are the switch-off records: FIELD is on separate "prospective" decision rows (the idea's; the trade's
      at its open, `at_open`), built and written from a per-event queue only after all of the event's orders, and the
      PMA's prices and candles are given to it from the same queue (architecture assurance, 20-21 December 2026:
      building the record must never delay an order, the next idea's on the same tick or candle included); the
      reading equals the reading at the decision, the planner's state as held in memory at the decision.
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
    """A "prospective" decision row: the record, written after the event's orders."""
    return isinstance(row, dict) and row.get("kind") == "prospective"


def at_open(decisions: list) -> list:
    """The trades' "prospective" rows as at their open."""
    return [d for d in decisions if is_after(d) and d.get("at_open")]


def bare(rows: list) -> list:
    """A switch-on run's rows as the switch-off run writes them: the "prospective" rows dropped, FIELD taken out."""
    return [strip(r) for r in rows if not is_after(r)]


def after_order(decisions: list, idea: dict) -> dict:
    """The idea's "prospective" row: after the idea and after its "order" row (when it had one) in the file."""
    i = decisions.index(idea)
    j = next(k for k in range(i + 1, len(decisions)) if is_after(decisions[k]) and not decisions[k].get("at_open")
             and (decisions[k]["strategy"], decisions[k]["direction"], decisions[k]["time_utc"])
             == (idea["strategy"], idea["direction"], idea["time_utc"]))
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
    monkeypatch.setattr(pr.ProspectiveRecorder, "validation", lambda *a, **k: pytest.fail("validation read while off"))
    runs = {}
    for with_record in (True, False):
        s, e = scenario(S, monkeypatch, tmp_path / str(with_record), planner_file=with_record)
        runs[with_record] = records(e)
        assert e.prospective.pma is None and getattr(e.runner, "pma_validation", None) is None   # LEVEL_2 unreachable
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
    assert not any(FIELD in d for d in all_ideas)                           # every idea: as with the switch off
    afters = [after_order(decisions, d) for d in all_ideas]                  # finished-candle, live, blocked
    assert all(a["orders_before"] for a in afters[:2]), "each sent idea's record is written after its order"
    assert all(decisions.index(a["row"]) > decisions.index(d) for a, d in zip(afters, all_ideas))
    ideas = [a["row"] for a in afters]
    assert all(FIELD in d for d in ideas)
    assert len([d for d in decisions if is_after(d)]) == 3 + 1               # three ideas, the trade at its open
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
    assert ideas[1][FIELD]["membership"] == "belongs"
    assert ideas[0][FIELD]["record_pma"]["scenario"] == "P:STP-GBPUSD-20261104-0900-7"
    opened = [t for t in trades if t["event"] == "opened"]
    closed = [t for t in trades if t["event"] == "closed"]
    assert opened and closed and not any(FIELD in t for t in opened)        # the opened record: as with it off
    rows = at_open(decisions)
    assert [r["reference"] for r in rows] == [t["reference"] for t in opened]
    o = rows[0][FIELD]
    assert (o["entry"], o["stop"], o["target"]) == (str(opened[0]["entry_price"]), str(opened[0]["stop_price"]),
                                                    None if opened[0]["take_profit_price"] is None
                                                    else str(opened[0]["take_profit_price"]))
    # its own scenario from the open on: a replayed candle has finished by then, so it is read at once (live, the
    # open's candle has to finish first and the reading at the open is null)
    assert o["strategy_pma"] is None or (o["strategy_pma"]["scenario"].startswith("T:breakout:")
                                         and o["strategy_pma"]["evidence_count"] >= 0)
    c = closed[0][FIELD]                                                     # the close: the open's, read at the close
    assert c["strategy_pma"]["scenario"].startswith("T:breakout:") and c["strategy_pma"]["asof"]
    assert {k: v for k, v in c.items() if k != "strategy_pma"} == {k: v for k, v in o.items() if k != "strategy_pma"}
    assert not any(FIELD in r for r in orders)


def test_d_only_the_strategy_whose_switch_is_on_carries_the_field(S, monkeypatch, tmp_path):
    s, e = scenario(S, monkeypatch, tmp_path, switches=("EMA_PULLBACK", "SLOW_GRIND"))
    decisions, trades, orders = records(e)
    assert e.prospective.on and e.prospective.pma is not None
    assert not any(FIELD in r for r in decisions + trades + orders)          # the ideas are breakouts


def test_no_anticipated_movement_when_the_planner_has_none_in_the_idea_direction(S, monkeypatch, tmp_path):
    s, e = scenario(S, monkeypatch, tmp_path, switches=("BREAKOUT",), planner_file=False)
    ideas = [d for d in records(e)[0] if is_after(d) and not d.get("at_open")]
    assert len(ideas) == 3 and all(d[FIELD]["record"] == "no anticipated movement" and d[FIELD]["record_pma"] is None
                                   for d in ideas)


def test_a_failing_recorder_is_null_and_the_trades_still_open(S, monkeypatch, tmp_path):
    monkeypatch.setattr(pr.ProspectiveRecorder, "current", lambda self, *a, **k: 1 / 0)
    s, e = scenario(S, monkeypatch, tmp_path / "on", switches=("BREAKOUT",))
    s, off = scenario(S, monkeypatch, tmp_path / "off")
    on_rows, off_rows = sum(records(e), []), sum(records(off), [])
    assert same_run(bare(on_rows)) == same_run(off_rows)
    nulls = [d for d in on_rows if is_after(d)]
    assert len(nulls) == 3 + 1 and all(d[FIELD] is None for d in nulls)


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
    [o] = at_open(runs[True][0])
    assert o[FIELD]["direction"] == "up" and o["reference"] == [t for t in runs[True][1] if t["event"] == "opened"][0][
        "reference"]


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
    [o] = at_open(runs[True]["decisions"])
    assert FIELD not in t and o["reference"] == t["reference"] and o[FIELD]["entry"] == str(t["entry_price"])


# ---- every order of the event before any of the record's work (architecture assurance, 20-21 December 2026) ----------

def call_log(monkeypatch):
    """Each engine event (on_candle, on_price, on_tick), each order placed and each piece of the recorder's work, in
    the order they happen. Times nothing."""
    from orders.sender import OrderSender
    from trading.engine import Trading
    log: list = []
    for cls, name, what in ((OrderSender, "place", "place"), (pr.ProspectiveRecorder, "fields", "fields"),
                            (pr.ProspectiveRecorder, "on_price", "price"),
                            (pr.ProspectiveRecorder, "on_candle", "candle"),
                            (pr.ProspectiveRecorder, "refresh", "refresh"), (pr.ProspectiveRecorder, "news_at", "news"),
                            (Trading, "on_candle", "event"), (Trading, "on_price", "event"),
                            (Trading, "on_tick", "event")):
        real = getattr(cls, name)

        def logged(self, *a, _real=real, _what=what, _name=name, **k):
            if _what == "place":
                log.append(("place", a[0].strategy, a[0].time))
            elif _what == "fields":
                ref = k.get("reference", a[6] if len(a) > 6 else None)
                log.append(("fields" if ref is None else "fields at open", a[0], a[1]))
            else:
                log.append((_what, _name))
            return _real(self, *a, **k)
        monkeypatch.setattr(cls, name, logged)
    return log


def events(log: list) -> list:
    """The log cut into engine events (each from its on_candle, on_price or on_tick to the next)."""
    out, cur = [], None
    for x in log:
        if x[0] == "event":
            cur = []
            out.append(cur)
        elif cur is not None:
            cur.append(x)
    return out


def sends_first(log: list) -> int:
    """Every event: all of its orders before any of the recorder's work. The number of events with an order."""
    n = 0
    for ev_ in events(log):
        places = [i for i, x in enumerate(ev_) if x[0] == "place"]
        work = [i for i, x in enumerate(ev_) if x[0] != "place"]
        if places:
            n += 1
            assert not work or max(places) < min(work), ev_
    return n


@pytest.mark.parametrize("path", ["ema pullback tick", "momentum", "lsr", "live breakout"])
def test_on_the_sending_paths_the_order_goes_before_the_record_is_built(S, pretend_switches, tmp_path, monkeypatch,
                                                                         path):
    """With the switch on, on every path the order sender's place is called before any of the recorder's work in the
    same event (its fields, the PMA's price and candle, the planner's file, the news), and the idea's record is built
    (once) for the idea that was sent, as at its time."""
    log = call_log(monkeypatch)
    if path == "ema pullback tick":
        decisions = ema_pullback_tick(pretend_switches, tmp_path, monkeypatch, True)[0]
    elif path == "live breakout":
        decisions = records(scenario(S, monkeypatch, tmp_path, switches=("BREAKOUT",))[1])[0]
    else:
        decisions = tick_strategy(tmp_path, monkeypatch, path, True)["decisions"]
    assert sends_first(log) >= 1, log
    sent = [d for d in decisions if d["kind"] == "idea" and (d.get("live") or d.get("tick"))]
    assert sent
    for d in sent:
        t = datetime.fromisoformat(d["time_utc"].replace("Z", "+00:00"))
        sends = [i for i, x in enumerate(log) if x[0] == "place" and x[2] == t]
        built = [i for i, x in enumerate(log) if x[0] == "fields" and x[2] == t]
        assert len(sends) == 1 and len(built) == 1 and sends[0] < built[0], log


def test_the_finished_candle_path_the_pma_candle_and_the_records_after_the_orders(S, monkeypatch, tmp_path):
    """The finished candle (10:05) with an idea sent: the PMA's candle and the planner's file are read only after the
    order; the PMA has the candle before the idea's record is built."""
    log = call_log(monkeypatch)
    scenario(S, monkeypatch, tmp_path, switches=("BREAKOUT",))
    [ev_] = [ev_ for ev_ in events(log) if ev_ and any(x[0] == "place" for x in ev_) and any(x[0] == "candle"
                                                                                             for x in ev_)]
    kinds = [x[0] for x in ev_]
    assert kinds.index("candle") > kinds.index("place") and kinds.index("candle") < kinds.index("fields"), kinds
    assert sends_first(log) == 2                        # the 10:05 candle and the 10:10:40 price


def two_ideas(S, monkeypatch, tmp, on=True):
    """Two finished-candle ideas on one candle (10:05: breakout and slow grind) and two live ideas reached on one
    price (10:10:40), every one of them sent."""
    from strategies.common import SLOW_GRIND
    from tests.technical.test_trading import C, WED, feed, idea, tick
    forming = C[2].start
    s, (e, ig, tracker, clock, quote) = engine_with(
        S, monkeypatch, tmp, ("BREAKOUT", "SLOW_GRIND") if on else (), True, candles=C,
        ideas={C[1].start: [idea(BREAKOUT, C[1].start), idea(SLOW_GRIND, C[1].start)]},
        live={forming: [(BREAKOUT, SELL, D("99.0")), (SLOW_GRIND, SELL, D("99.0"))]})
    e.start(WED)
    feed(e, clock, C[:2])
    clock["t"] = forming + timedelta(seconds=40)
    e.on_price(tick(clock["t"], 98.9))
    feed(e, clock, C[2:5])
    clock["t"] = C[5].start + timedelta(seconds=20)
    e.on_price(tick(clock["t"], 120))
    return e


def test_two_ideas_on_one_candle_and_on_one_price_both_sent_before_any_record(S, monkeypatch, tmp_path):
    log = call_log(monkeypatch)
    e = two_ideas(S, monkeypatch, tmp_path / "on")
    decisions = records(e)[0]
    assert len([d for d in decisions if d["kind"] == "order"]) == 4
    both = [ev_ for ev_ in events(log) if len([x for x in ev_ if x[0] == "place"]) == 2]
    assert len(both) == 2, log                          # the 10:05 candle and the 10:10:40 price: two orders each
    assert sends_first(log) == 2
    for ev_ in both:                                    # each idea's record, after both orders
        assert [x[0] for x in ev_].count("fields") == 2, ev_
    opened = [t for t in records(e)[1] if t["event"] == "opened"]
    assert len(opened) >= 2 and sum(x[0] == "fields at open" for x in log) == len(opened)
    off = two_ideas(S, monkeypatch, tmp_path / "off", on=False)
    for a, b in zip(records(off), records(e)):
        assert same_run(bare(b)) == same_run(a)


def test_two_tick_strategies_on_one_tick_both_sent_before_any_record(tmp_path, monkeypatch):
    """Momentum and LSR both sending on one tick (the engine's tick path: self.ticks.on_tick, then _tick_trade)."""
    import tests.functional.test_tick_strategies_live as tl
    from strategies.common import LSR, MOMENTUM
    base = getattr(tl.settings, "base", tl.settings)

    def run(tmp, on):
        def settings(t, **kw):
            s = base(t, **kw)
            s.switches.prospective_record_momentum = on
            s.switches.prospective_record_lsr = on
            from datetime import time as clock_time
            s.switches.new_trades_from = clock_time(0)       # the stored ticks are at 04:40; the hours are not tested here
            return s
        settings.base = base
        monkeypatch.setattr(tl, "settings", settings)
        b = tl.Bot(tmp, tl.WED)
        b.flat(tl.WED, tl.WED + timedelta(minutes=10), "13000.0")
        sig = SimpleNamespace(why="two on one tick (test)", ambiguous=False)
        real = b.e.ticks.on_tick

        def both(tick):
            real(tick)
            b.e._tick_trade(MOMENTUM, "buy", sig, tick)
            b.e._tick_trade(LSR, "sell", sig, tick)
        b.e.ticks.on_tick = both
        b.tick(tl.WED + timedelta(minutes=10), "13000.0")
        return {n: b.rows(n) for n in ("decisions", "trades", "orders")}
    off = run(tmp_path / "off", False)
    log = call_log(monkeypatch)
    on = run(tmp_path / "on", True)
    for n in off:
        assert same_run(bare(on[n])) == same_run(off[n]), n
    assert len([d for d in on["decisions"] if d["kind"] == "order"]) == 2
    [ev_] = [ev_ for ev_ in events(log) if [x for x in ev_ if x[0] == "place"]]
    assert [x[0] for x in ev_][:2] == ["place", "place"] and sends_first(log) == 1, ev_
    assert len([d for d in on["decisions"] if is_after(d)]) == 4             # two ideas, two opens


def test_the_queued_reading_equals_the_reading_at_the_decision(S, monkeypatch, tmp_path):
    """At each queued idea and open, a copy of the recorder (given the items queued before it, in order) builds the
    record at once, as in line at the decision; the row written after the orders holds exactly that."""
    import copy
    from trading.engine import Trading
    expected: list = []
    later = Trading._prospective_later

    def check(self, kind, *args):
        if kind in ("idea", "open") and pr.on(self):
            twin = copy.deepcopy(self.prospective, {id(self): self, id(self.s): self.s})
            for k, a, planner in self._prospective_queue:
                if k == "price":
                    twin.on_price(*a)
                elif k == "candle":
                    twin.on_candle(*a, planner=planner)
                elif k == "idea":
                    twin.fields(a[1], a[0], *a[2:], planner=planner)
                else:
                    twin.fields(a[1], a[0], *a[2:6], reference=a[6], planner=planner)
            # in line, at the decision: the planner's file as it is now (no snapshot)
            if kind == "idea":
                expected.append(("idea", args, twin.fields(args[1], args[0], *args[2:])))
            else:
                expected.append(("open", args[6], twin.fields(args[1], args[0], *args[2:6], reference=args[6])))
        return later(self, kind, *args)
    monkeypatch.setattr(Trading, "_prospective_later", check)
    e = two_ideas(S, monkeypatch, tmp_path)
    rows = [d for d in records(e)[0] if is_after(d)]
    assert len(expected) == len(rows) == 4 + len([t for t in records(e)[1] if t["event"] == "opened"])   # ideas, opens
    got = {("open", r["reference"]) if r.get("at_open") else ("idea", r["time_utc"], r["strategy"]): r[FIELD]
           for r in rows}
    for x in expected:
        key = ("open", x[1]) if x[0] == "open" else ("idea", x[1][0].strftime("%Y-%m-%dT%H:%M:%SZ"), x[1][1])
        assert json.loads(json.dumps(x[2][FIELD], default=str)) == got[key], key
    closed = [t for t in records(e)[1] if t["event"] == "closed"]
    assert closed and all(t[FIELD]["strategy_pma"]["scenario"].startswith("T:") for t in closed)


def test_a_planner_publish_between_the_decision_and_the_write_does_not_change_the_row(S, monkeypatch, tmp_path):
    """The planner's state is taken at the decision (in memory: no file read, parse or stat before the order): a new
    file written while the order is being sent is not in that idea's row; the next event reads it."""
    from orders.sender import OrderSender
    place = OrderSender.place

    def run(tmp, publish):
        def publishing(self, idea, *a, **k):
            r = place(self, idea, *a, **k)
            if publish and idea.time.second == 40:      # the live idea at 10:10:40
                f = tmp / "planner" / self.s.market.pair / "current.json"
                f.write_text(json.dumps({"opportunities": [recommendation("STP-GBPUSD-20261104-1010-77", "BUY",
                                                                          "98.0", "98.5")],
                                         "written_utc": "2026-11-04T10:10:41Z", "current": True}))
            return r
        monkeypatch.setattr(OrderSender, "place", publishing)
        s, e = scenario(S, monkeypatch, tmp, switches=("BREAKOUT",))
        return records(e)[0]
    plain, published = run(tmp_path / "a", False), run(tmp_path / "b", True)
    live = [d for d in plain if d["kind"] == "idea" and d.get("live")][0]
    a, b = after_order(plain, live)["row"], after_order(published, live)["row"]
    assert a[FIELD]["record"] == b[FIELD]["record"] == "STP-GBPUSD-20261104-0900-7"
    assert same_run(a) == same_run(b)
    blocked = [d for d in published if d["kind"] == "idea" and not d["allowed"]][0]
    assert after_order(published, blocked)["row"][FIELD]["record"] == "no anticipated movement"   # the next event


def test_the_news_store_is_read_again_when_it_changes_and_the_reload_writes_nothing(S, monkeypatch, tmp_path,
                                                                                      news_copy):
    """An actual fetched during the day is in later records (the calendar store read again on its modification time
    and size, as stp.source.FileSource reads the planner's file); the cut-off stays the record's moment (as_of)."""
    s, (e, *_rest) = engine_with(S, monkeypatch, tmp_path, ("BREAKOUT",), True, candles=[], ideas={})
    rec = e.prospective
    cal = news_copy / "calendar.json"
    late = U(2026, 11, 4, 12, 30)

    def actuals(t):
        return {n.release_utc[:16]: vars(n) for n in rec.news_at(t) if n.kind == "actual"}
    assert actuals(late)["2026-11-04T12:00"]["actual"] == "4.8"
    changed = json.loads(cal.read_text())
    changed["events"][1]["actual"] = 4.75               # revised by a later fetch (the size changes too)
    cal.write_text(json.dumps(changed))
    written = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in news_copy.iterdir()}
    assert actuals(late)["2026-11-04T12:00"]["actual"] == "4.75"
    assert actuals(U(2026, 11, 4, 10, 5))["2026-11-04T12:00"]["actual"] is None    # not yet released at 10:05
    assert {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in news_copy.iterdir()} == written


def test_live_prices_reach_the_pma_as_they_come_never_out_of_order_or_twice(S, tmp_path):
    """The PMA's contract (pma/evidence.py: time order; a candle's own prices before it; the bar is the price only
    without ticks): a price in the candle after the PMA's last finished candle is given at once; one after it waits
    for its candle; the candle after its prices, flagged with ticks; nothing is given twice."""
    from prices.model import Candle
    from tests.technical.test_orders import Over
    sw = {f"prospective_record_{n.lower()}": n == "BREAKOUT" for n in NAMES}
    s = Over(S, switches={**vars(S.switches), **sw}, planner={**vars(S.planner), "folder": tmp_path / "planner"})
    rec = pr.ProspectiveRecorder(SimpleNamespace(s=s, replay=False))
    fed, closes = [], []
    tick_, close_ = rec.pma.on_tick, rec.pma.on_m5_close
    rec.pma.on_tick = lambda t, p: (fed.append(t), tick_(t, p))
    rec.pma.on_m5_close = lambda *a, **k: (closes.append((a[1], k.get("has_ticks"))), close_(*a, **k))

    def candle(start):
        return Candle("5m", start, start + timedelta(minutes=5), D("100"), D("100.5"), D("99.5"), D("100"),
                      D("100"), D("100.5"), D("99.5"), D("100"))
    t0 = U(2026, 11, 4, 10, 0)
    rec.on_price(t0 + timedelta(seconds=10), "100.1")               # no candle yet: kept
    assert fed == []
    rec.on_candle(candle(t0))
    assert fed == [t0 + timedelta(seconds=10)] and closes == [(t0 + timedelta(minutes=5), True)]
    rec.on_price(t0 + timedelta(minutes=6), "100.2")                # in the forming candle: given at once
    assert fed[-1] == t0 + timedelta(minutes=6) and rec.pma.clock == fed[-1]
    rec.on_price(t0 + timedelta(minutes=10, seconds=2), "100.3")    # after the forming candle's end: kept
    assert len(fed) == 2
    rec.on_candle(candle(t0 + timedelta(minutes=5)))
    assert closes[-1] == (t0 + timedelta(minutes=10), True)
    assert fed[-1] == t0 + timedelta(minutes=10, seconds=2) and len(fed) == 3   # given once, after its candle
    rec.on_candle(candle(t0 + timedelta(minutes=5)))                # the same candle again (a restart): nothing
    assert len(closes) == 2 and len(fed) == len(set(fed)) == 3 and not rec.warned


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
            if isinstance(x, dict) and (x.get("kind") == "idea" or x.get("event") == "opened"):
                assert FIELD not in x, x                         # its "prospective" row instead
                continue
            if isinstance(x, dict) and x.get("kind") == "prospective" and name.startswith("records"):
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
    assert e_on.prospective._last_fed is None              # a replay of candles: bar-only, no price given


# ---- written, never read ------------------------------------------------------------------------------------------

def test_only_the_engine_writes_it_and_nothing_deciding_imports_it():
    users = {}
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT)
        # acceptance/ is the replay harness; trading/authority.py is the one decision at the order (specification v1.15)
        if rel.parts[0] in (".venv", "tests", "research", "acceptance") or "worktrees" in rel.parts \
                or rel in (Path("trading/prospective_recording.py"), Path("trading/authority.py")):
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
    from tests.technical.test_prospective_record import LEVEL_2_DECISION_USE, P6_DECISION_USE
    src = (ROOT / "trading/engine.py").read_text()
    for named in LEVEL_2_DECISION_USE["trading/engine.py"] + P6_DECISION_USE["trading/engine.py"]:   # the two named
        src = src.replace(named, "")                                                                  # decision reads
    # A-G approved on 22 December: operational evidence must advance before its dependent
    # decision. The decision-only reads below are distinct from building/writing records.
    for named in (
        "self.prospective._decision_context = self.context_source(floor_5m(now))",
        "self.prospective.drain_pending()",
        "self.prospective._context()", "pr = self.prospective",
        "self.prospective.on_price(", "self.prospective.direction_now()",
        "self.prospective.record_candle(",
    ):
        src = src.replace(named, "")
    assert re.findall(r"self\.prospective\b(?!\s*=)", src) == [], "unapproved recorder read"


def test_no_record_is_built_before_any_order_of_the_event():
    """trading/engine.py: the recorder's work (fields, the PMA's price and candle, the planner's file) is called only
    in _prospective_flush; elsewhere the engine calls only prospective.on and .snapshot (to queue: references, no
    file read) and .closed (a trade's close, after its order). on_candle, on_price and on_tick each run in
    _recording_after, which flushes in its finally at the end of the outermost event; the idea sites, the finished
    candle, the trade's open and the live price only queue (_prospective_later)."""
    tree = ast.parse((ROOT / "trading/engine.py").read_text())
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}

    def calls(node):
        for n in ast.walk(node):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                yield n

    work = {"fields", "price", "candle", "refresh", "warn", "publish"}  # publish: MARKET_ASSESSMENT_PUBLISH (21 Dec)
    for name, f in funcs.items():
        used = {c.func.attr for c in calls(f) if isinstance(c.func.value, ast.Name) and c.func.value.id == "prospective"}
        if name == "_prospective_flush":
            assert {"fields", "price", "candle", "refresh"} <= used <= work, used
        elif name == "_prospective_later":
            assert used == {"on", "snapshot", "DecisionSnapshot"}, used
        elif name == "__init__":
            assert used <= {"ProspectiveRecorder", "validation_on", "directional_on"}, used   # LEVEL_2_DECISION_USE
            # (PMA_VALIDATION) and P6_DECISION_USE (OPPOSITE_POSITION_RULE=pma)
        else:
            assert used <= {"closed"}, (name, used)
    for name in ("on_candle", "on_price", "on_tick"):
        items = [i for w in ast.walk(funcs[name]) if isinstance(w, ast.With) for i in w.items]
        assert any(isinstance(i.context_expr, ast.Call) and getattr(i.context_expr.func, "attr", "") ==
                   "_recording_after" for i in items), name
    for name in ("_take_new_candles", "_opened", "_live_entries", "_tick_trade", "_pullback_entry", "on_price"):
        assert "_prospective_later" in [c.func.attr for c in calls(funcs[name])], name
    assert sorted(c.func.attr for c in calls(funcs["_prospective_later"])) == ["DecisionSnapshot", "_context", "_operational_pma", "_prospective_flush", "append",
                                                                                "direction_now", "on", "snapshot"]
    fin = [c.func.attr for t in ast.walk(funcs["_recording_after"]) if isinstance(t, ast.Try)
           for b in t.finalbody for c in calls(b)]
    assert fin == ["_prospective_flush"]
