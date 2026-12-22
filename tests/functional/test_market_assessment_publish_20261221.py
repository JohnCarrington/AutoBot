"""MARKET_ASSESSMENT_PUBLISH: the dashboard's Market assessment files, display only (owner, 21 December 2026:
"Integrate the new AutoBot market assessment into the existing dashboard"; "Publish PMA's latest tick-level assessment
at the existing dashboard refresh cadence, independently of candle completion ... Do not write a file on every tick or
delay order execution. Publish from existing in-memory information"). trading/prospective_recording.py.

  * off if left out and documented; off: nothing queued, built or written, and every record identical;
  * on: every record (decisions, trades, order journal) byte-identical with the switch off: display only;
  * pma.json after the price event's orders, at most once every dashboard.status_every_seconds, not per tick, not
    waiting for a candle; the PMA's reading of the live records and the open trades' scenarios;
  * reading never adds a scenario or moves the PMA's clock; the shared structure is read, never built or stepped;
  * current.json at each finished candle (structure_unavailable while the recorder holds no shared structure);
  * never in a replay; the folder is the one the dashboard reads.
Nothing contacts the broker; every file goes to a temporary folder."""

from __future__ import annotations

import json
import re
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.functional.test_prospective_recording_20261220 import NAMES, U, call_log, events, recommendation
from tests.technical.test_trading import S, fresh_transports  # noqa: F401  (fixtures)
from trading import prospective_recording as pr

ROOT = Path(__file__).resolve().parents[2]
RID = "P:" + recommendation()["id"]
REF = re.compile(rb"[A-Z]{2}\d{12}-[0-9a-f]{8}")


def engine_with(S, monkeypatch, tmp_path, record=("BREAKOUT",), publish=False, **kw):
    from tests.technical.test_orders import Over
    from tests.technical.test_trading import make
    sw = {f"prospective_record_{n.lower()}": (n in record) for n in NAMES} | {"market_assessment_publish": publish}
    s = Over(S, switches={**vars(S.switches), **sw},
             planner={**vars(S.planner), "folder": tmp_path / "planner"},
             orders={"folder": tmp_path / "orders"}, trade_manager={"folder": tmp_path / "tm"},
             safety={"folder": tmp_path / "safety"}, records={"folder": tmp_path / "records"},
             trading={"pause_file": tmp_path / "control" / "pause_new_trades"},
             dashboard={**vars(S.dashboard), "status_folder": tmp_path / "status"})
    p = Path(s.planner.folder) / s.market.pair / "current.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"opportunities": [recommendation()], "written_utc": "2026-11-04T09:00:06Z", "current": True}))
    return s, make(s, monkeypatch, **kw)


def scenario(S, monkeypatch, tmp_path, record=("BREAKOUT",), publish=False, prices=()):
    """As the recorder's own scenario (a finished-candle breakout sell, a live one on a price, the trades closed by a
    price far above), with extra prices in the forming candle (seconds after its start)."""
    from strategies.common import BREAKOUT, SELL
    from tests.technical.test_trading import C, WED, feed, idea, tick
    forming = C[2].start
    ideas = {C[1].start: [idea(BREAKOUT, C[1].start)], C[3].start: [idea(BREAKOUT, C[3].start, allowed=False)]}
    s, (e, ig, tracker, clock, quote) = engine_with(S, monkeypatch, tmp_path, record, publish, candles=C, ideas=ideas,
                                                    live={forming: [(BREAKOUT, SELL, D("99.0"))]})
    e.start(WED)
    feed(e, clock, C[:2])
    clock["t"] = forming + timedelta(seconds=40)
    e.on_price(tick(clock["t"], 98.9))
    for sec in prices:
        clock["t"] = forming + timedelta(seconds=sec)
        e.on_price(tick(clock["t"], 98.8))
    feed(e, clock, C[2:5])
    clock["t"] = C[5].start + timedelta(seconds=20)
    e.on_price(tick(clock["t"], 120))
    return s, e


def folder(s) -> Path:
    return Path(s.dashboard.status_folder).parent / "market_assessment" / s.market.pair


# ---- the switch ---------------------------------------------------------------------------------------------------

def test_off_if_left_out_and_documented(pretend_switches):
    from config.settings_loader import load_settings
    from config.switches import OPTIONAL, SWITCHES
    assert OPTIONAL["MARKET_ASSESSMENT_PUBLISH"] == "off"
    assert SWITCHES["MARKET_ASSESSMENT_PUBLISH"][0] == pr.MARKET_ASSESSMENT_SWITCH
    assert "MARKET_ASSESSMENT_PUBLISH=off" in (ROOT / ".env.example").read_text().splitlines()
    assert "| `MARKET_ASSESSMENT_PUBLISH` |" in (ROOT / "docs" / "SETTINGS.md").read_text()
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    assert pr.publishing(s) is False


def test_off_nothing_is_queued_built_or_written(S, monkeypatch, tmp_path):
    for name in ("publish_pma", "publish_structure", "structure_assessment", "_reading"):
        real = getattr(pr.ProspectiveRecorder, name)
        monkeypatch.setattr(pr.ProspectiveRecorder, name,
                            lambda self, *a, _r=real, _n=name, **k: pytest.fail(f"{_n} while off")
                            if _n != "publish_structure" else _r(self, *a, **k))
    queued = []
    from trading.engine import Trading
    real_later = Trading._prospective_later
    monkeypatch.setattr(Trading, "_prospective_later", lambda self, kind, *a: (queued.append(kind),
                                                                                real_later(self, kind, *a)))
    s, e = scenario(S, monkeypatch, tmp_path, publish=False, prices=(45, 50, 55))
    assert "publish" not in queued and not folder(s).exists()


def test_publisher_can_publish_operational_pma_with_all_recording_off(S, monkeypatch, tmp_path):
    s, e = scenario(S, monkeypatch, tmp_path, record=(), publish=True)
    assert e.prospective.pma is not None and (folder(s) / pr.PMA_FILE).exists()


# ---- display only: the records are byte-identical ------------------------------------------------------------------

def test_every_record_is_byte_identical_with_the_switch_on_and_off(S, monkeypatch, tmp_path):
    runs = {}
    for on in (False, True):
        s, e = scenario(S, monkeypatch, tmp_path / str(on), publish=on, prices=(45, 52))
        runs[on] = [p.read_bytes() for p in (e.book.decisions_file, e.book.trades_file, e.sender.journal)]
        assert folder(s).exists() is on
    def norm(b, on):
        """The temporary folder and the trade references' random suffix (fresh in every run) made the same; nothing
        else is changed."""
        b = b.replace(str(tmp_path / str(on)).encode(), b"<tmp>")
        refs: dict = {}
        return REF.sub(lambda m: refs.setdefault(m.group(0), f"REF{len(refs)}".encode()), b)
    assert [norm(b, False) for b in runs[False]] == [norm(b, True) for b in runs[True]]


# ---- pma.json: after the orders, at the status cadence, independent of candles ------------------------------------

def test_pma_file_is_written_after_the_events_orders(S, monkeypatch, tmp_path):
    log = call_log(monkeypatch)
    real = pr.ProspectiveRecorder.publish_pma
    monkeypatch.setattr(pr.ProspectiveRecorder, "publish_pma",
                        lambda self, t: (log.append(("publish", t)), real(self, t)))
    s, e = scenario(S, monkeypatch, tmp_path, publish=True)
    evs = [ev for ev in events(log) if any(x[0] == "publish" for x in ev)]
    assert evs, log
    sent = [ev for ev in evs if any(x[0] == "place" for x in ev)]
    assert sent, "an event with both an order and a publish"
    for ev in sent:
        assert max(i for i, x in enumerate(ev) if x[0] == "place") < min(i for i, x in enumerate(ev) if x[0] == "publish")


def test_pma_file_at_the_status_cadence_not_on_every_tick_and_not_waiting_for_a_candle(S, monkeypatch, tmp_path):
    writes = []
    real = pr._write
    monkeypatch.setattr(pr, "_write", lambda path, body: (writes.append((path.name, body)), real(path, body)))
    every = S.dashboard.status_every_seconds
    secs = [41 + i for i in range(3 * every)]                # one price a second inside one forming candle
    s, e = scenario(S, monkeypatch, tmp_path, publish=True, prices=secs)
    from tests.technical.test_trading import C
    forming = C[2].start
    inside = [b for n, b in writes if n == pr.PMA_FILE
              and forming < pr_time(b["as_of_utc"]) < forming + timedelta(minutes=5)]
    # 1 + 3*every prices at 1 s apart (40 s, then 41 .. 40 + 3*every): a write every `every` seconds, none per tick
    assert len(inside) == 4 and len(inside) < 1 + len(secs)
    gaps = [(pr_time(b["as_of_utc"]) - pr_time(a["as_of_utc"])).total_seconds() for a, b in zip(inside, inside[1:])]
    assert all(g >= every for g in gaps)
    body = inside[-1]
    assert body["schema"] == pr.PMA_SCHEMA and body["pair"] == s.market.pair
    assert RID in body["records"] and body["last_price_utc"] == body["as_of_utc"]          # the latest tick, in-candle
    assert (folder(s) / pr.PMA_FILE).exists()


def pr_time(x):
    from datetime import datetime
    return datetime.fromisoformat(x.replace("Z", "+00:00"))


def test_reading_never_adds_a_scenario_or_moves_the_pma_clock(S, tmp_path):
    from prices.model import Candle
    from tests.technical.test_orders import Over
    sw = {f"prospective_record_{n.lower()}": n == "BREAKOUT" for n in NAMES} | {"market_assessment_publish": True}
    s = Over(S, switches={**vars(S.switches), **sw}, planner={**vars(S.planner), "folder": tmp_path / "planner"},
             dashboard={**vars(S.dashboard), "status_folder": tmp_path / "status"})
    p = Path(s.planner.folder) / s.market.pair / "current.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"opportunities": [recommendation()], "written_utc": "2026-11-04T09:00:06Z", "current": True}))
    rec = pr.ProspectiveRecorder(SimpleNamespace(s=s, replay=False))
    t0 = U(2026, 11, 4, 10, 0)
    rec.on_candle(Candle("5m", t0, t0 + timedelta(minutes=5), D("100"), D("100.5"), D("99.5"), D("100"),
                         D("100"), D("100.5"), D("99.5"), D("100")))
    rec.on_price(t0 + timedelta(minutes=6), "99.95")
    before = (rec.pma.clock, set(rec.pma.states), set(rec._added), dict(rec._by_ref), list(rec._waiting))
    rec.publish_pma(t0 + timedelta(minutes=6))
    assert (rec.pma.clock, set(rec.pma.states), set(rec._added), dict(rec._by_ref), list(rec._waiting)) == before
    body = json.loads((folder(s) / pr.PMA_FILE).read_text())
    assert body["records"][RID]["scenario"] == RID and body["clock_utc"].startswith("2026-11-04T10:06:00")
    assert rec.live == {RID}
    cur = json.loads((folder(s) / pr.SNAPSHOT_FILE).read_text())
    assert cur["schema"] == pr.SNAPSHOT_SCHEMA and "structure_unavailable" in cur and "structure" not in cur


def test_open_trades_come_from_the_recorders_own_scenarios(S, monkeypatch, tmp_path):
    rec = pr.ProspectiveRecorder.__new__(pr.ProspectiveRecorder)
    rec.e = SimpleNamespace(sender=None)
    seen = []
    rec.pma = SimpleNamespace(clock=U(2026, 11, 4, 10, 6), states={"T:breakout:R1": 1})
    rec._unrepresentable, rec._by_ref, rec.live, rec._last_fed = {}, {"R1": "T:breakout:R1"}, frozenset(), None
    rec._published_at, rec.replay, rec.warned = None, False, False
    rec.s = SimpleNamespace(switches=SimpleNamespace(market_assessment_publish=True), market=S.market,
                            dashboard=SimpleNamespace(status_every_seconds=5, status_folder=tmp_path / "status"))
    rec._reading = lambda sid: seen.append(sid) or {"scenario": sid}
    rec.publish_pma(U(2026, 11, 4, 10, 6))
    assert seen == ["T:breakout:R1"]
    assert json.loads((folder(rec.s) / pr.PMA_FILE).read_text())["trades"] == {"R1": {"scenario": "T:breakout:R1"}}


# ---- the shared structure: read, never built or stepped -------------------------------------------------------------

def test_structure_is_read_from_the_recorders_shared_observer_never_stepped(S, tmp_path):
    from tests.technical.test_orders import Over
    s = Over(S, switches={**vars(S.switches), "prospective_record_breakout": True, "market_assessment_publish": True},
             dashboard={**vars(S.dashboard), "status_folder": tmp_path / "status"})
    rec = pr.ProspectiveRecorder(SimpleNamespace(s=s, replay=False))
    assert rec.structure_assessment() is None and getattr(rec, "_ms", None) is None      # never built here
    calls = []
    rec._ms = SimpleNamespace(assessment=lambda higher=False: calls.append(higher) or {"4h": {"direction": "down"}},
                              step=lambda *a: pytest.fail("stepped"), close=lambda *a: pytest.fail("stepped"))
    rec.publish_structure(U(2026, 11, 4, 10, 5))
    cur = json.loads((folder(s) / pr.SNAPSHOT_FILE).read_text())
    assert cur["structure"] == {"4h": {"direction": "down"}} and calls == [False]


# ---- never in a replay; the dashboard's folder ----------------------------------------------------------------------

def test_never_in_a_replay(S, tmp_path):
    from tests.technical.test_orders import Over
    s = Over(S, switches={**vars(S.switches), "prospective_record_breakout": True, "market_assessment_publish": True},
             dashboard={**vars(S.dashboard), "status_folder": tmp_path / "status"})
    rec = pr.ProspectiveRecorder(SimpleNamespace(s=s, replay=True))
    assert rec.publish_due(U(2026, 11, 4, 10)) is False
    rec.publish_pma(U(2026, 11, 4, 10))
    rec.publish_structure(U(2026, 11, 4, 10))
    assert not folder(s).exists()


def test_the_folder_is_beside_the_status_folder():
    s = SimpleNamespace(dashboard=SimpleNamespace(status_folder="/opt/autobot/data/trading"),
                        market=SimpleNamespace(pair="GBPUSD"))
    assert pr.assessment_folder(s) == Path("/opt/autobot/data/market_assessment/GBPUSD")
