"""The STP tab shows each recommendation's STP structural fills and refused triggers, and the structural strategy's
trading status apart from STP_AUTHORISES_ENTRIES (owner, 11 December 2026: proposal 1 of autobot_reports 380da54).

Real records of 9-10 December 2026 (tests/functional/fixtures/stp_dashboard_executions_20261210/: the live trade
ledger's two STP structural trades, every STP structural line of the decision journal, and the planner's records
for -137 and -130). IG confirmed both trades: DIAAAAY3GRHYGBN BUY 13035.3 -> 13019.1 (-16.2) and DIAAAAY3GT6BCAE
BUY 13017.4 -> 13016.0 (-1.4)."""

import ast
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from dashboard import stp, stp_trades
from tests.planner_helpers import FakeStore, Over, section
from tests.technical.test_planner import S as PS

FIX = Path(__file__).parent / "fixtures" / "stp_dashboard_executions_20261210"
ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc)
R137, R130 = "STP-GBPUSD-20261210-0000-137", "STP-GBPUSD-20261209-0000-130"


def settings(tmp: Path, **sw) -> Over:
    (tmp / "records" / "GBPUSD").mkdir(parents=True)
    (tmp / "planner" / "GBPUSD").mkdir(parents=True)
    for f in ("trades.jsonl", "decisions.jsonl"):
        shutil.copy(FIX / f, tmp / "records" / "GBPUSD" / f)
    for f in ("recommendations.jsonl", "issued.jsonl"):
        shutil.copy(FIX / f, tmp / "planner" / "GBPUSD" / f)
    switches = {"planner_observe": True, "stp_opportunities": True, "stp_bidirectional": True,
                "stp_authorises_entries": False, "stp_structural": True, "trading": True} | sw
    return Over(PS, planner=section(PS.planner, folder=tmp / "planner"), records=section(PS.records, folder=tmp / "records"),
                trading=section(PS.trading, pause_file=tmp / "control" / "pause_new_trades"),
                switches=SimpleNamespace(**switches))


def detail(s, rid):
    code, d = stp.recommendation(s, f"id={rid}", NOW, store=FakeStore({}))
    assert code == 200, d
    return d["executions"]


def test_137_shows_its_0746_buy_at_minus_16_2_and_its_refused_triggers(tmp_path):
    x = detail(settings(tmp_path), R137)
    assert x["summary"] == {"fills": 1, "open": 0, "refused": 8, "net_pips": -16.2}
    (f,) = x["fills"]
    assert (f["opened_utc"], f["direction"], f["fill"], f["closed_utc"], f["close_price"], f["pips"], f["gbp"]) == \
        ("2026-12-10T07:46:18Z", "BUY", "1.30353", "2026-12-10T08:07:39Z", "1.30191", "-16.2", "-162.00")
    assert f["how_closed"] == "stopped by IG" and f["key"] == R137 + "#t1" and f["deal_id"] == "DIAAAAY3GRHYGBN"
    ref = {r["time_utc"]: r for r in x["refused"]}
    assert ref["2026-12-10T06:05:04Z"]["direction"] == "BUY" and ref["2026-12-10T06:05:04Z"]["trigger"] == "1.30365"
    assert ref["2026-12-10T06:05:04Z"]["reason"].startswith("at the trigger: the ask 1.30380 is outside the entry zone 1.30276-1.30373")
    assert ref["2026-12-10T06:36:18Z"]["check"] == "entry check"
    hours = [r for r in x["refused"] if r["check"] == "safety refused"]       # before 06:00 UK: the order's own check
    assert [r["time_utc"] for r in hours] == ["2026-12-10T02:31:12Z", "2026-12-10T04:45:39Z", "2026-12-10T05:06:55Z",
                                              "2026-12-10T05:10:07Z"]
    assert all(r["reason"] == "outside the trading hours 06:00 to 20:30 UK" and r["trigger"] for r in hours)


def test_130_shows_its_0830_buy_at_minus_1_4_and_its_refused_triggers(tmp_path):
    x = detail(settings(tmp_path), R130)
    (f,) = x["fills"]
    assert (f["opened_utc"], f["direction"], f["fill"], f["close_price"], f["pips"]) == \
        ("2026-12-10T08:30:29Z", "BUY", "1.30174", "1.30160", "-1.4")
    assert f["key"] == R130 + "#t3" and "trailed to 1.30160" in f["close_reason"]
    times = [r["time_utc"] for r in x["refused"] if r["time_utc"] >= "2026-12-10"]
    assert times == ["2026-12-10T08:51:15Z", "2026-12-10T08:55:13Z", "2026-12-10T09:00:06Z", "2026-12-10T09:11:55Z",
                     "2026-12-10T09:16:13Z", "2026-12-10T09:25:10Z", "2026-12-10T12:15:06Z", "2026-12-10T12:21:46Z",
                     "2026-12-10T12:25:17Z", "2026-12-10T13:20:14Z", "2026-12-10T13:26:09Z"]
    assert all("is outside the entry zone 1.30070-1.30180" in r["reason"] for r in x["refused"] if r["check"] == "entry check")


def test_history_rows_and_counts_carry_the_executions(tmp_path):
    code, h = stp.history(settings(tmp_path), "size=50")
    rows = {r["id"]: r for r in h["rows"]}
    assert rows[R137]["executions"]["fills"] == 1 and rows[R137]["executions"]["net_pips"] == -16.2
    assert rows[R130]["executions"]["fills"] == 1 and rows[R130]["executions"]["net_pips"] == -1.4


def test_paper_lines_are_never_shown(tmp_path):
    s = settings(tmp_path)
    d = tmp_path / "records" / "GBPUSD" / "decisions.jsonl"
    with d.open("a") as f:
        f.write(json.dumps({"time_utc": "2026-12-10T10:00:00Z", "kind": "STP structural refused", "paper": True,
                            "strategy": "STP structural", "direction": "buy", "entry_price": "13030",
                            "why": "a replay line", "opportunity": R137}) + "\n")
    assert all(r["reason"] != "a replay line" for r in detail(s, R137)["refused"])


def test_a_recommendation_without_triggers_says_so(tmp_path):
    s = settings(tmp_path)
    assert stp.execution_rows(None, stp.Prices(s))["fills"] == []
    assert stp_trades.summary(None) == {"fills": 0, "open": 0, "refused": 0, "net_pips": None}


def test_structural_status_is_shown_apart_from_the_authorisation_stage(tmp_path):
    m = stp.mode(settings(tmp_path))
    assert m["stage"] == "A" and m["authorises_entries"] is False
    assert "AUTHORISE OTHER STRATEGIES" in m["label"] and "DOES NOT CONTROL TRADING" not in m["label"]
    assert m["structural"]["state"] == "TRADING" and m["structural"]["label"] == "STP STRUCTURAL STRATEGY: TRADING ON IG DEMO"
    assert stp.mode(settings(tmp_path / "a", stp_structural=False))["structural"]["state"] == "OFF"
    assert stp.mode(settings(tmp_path / "b", trading=False))["structural"]["state"] == "PAPER"
    s = settings(tmp_path / "c")
    (tmp_path / "c" / "control").mkdir()
    (tmp_path / "c" / "control" / "pause_new_trades").write_text("")
    assert stp.mode(s)["structural"]["state"] == "PAUSED"
    # Stage B is unchanged, and the structural status stays separate from it
    b = stp.mode(settings(tmp_path / "d", stp_authorises_entries=True))
    assert b["authorises_entries"] is True and b["structural"]["state"] == "TRADING"


def test_the_executions_reader_imports_no_broker_or_trading_code():
    tree = ast.parse((ROOT / "dashboard/stp_trades.py").read_text())
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module} | \
           {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not [m for m in mods if m.split(".")[0] in ("ig", "orders", "trading", "trade_manager", "strategies", "safety")], mods


def test_a_price_before_a_colon_is_converted_whole_and_times_are_left_alone(tmp_path):
    p = stp.Prices(settings(tmp_path))
    assert p.text("outside the entry zone 13027.6-13037.3: not opened") == "outside the entry zone 1.30276-1.30373: not opened"
    assert p.text("outside the trading hours 06:00 to 20:30 UK") == "outside the trading hours 06:00 to 20:30 UK"
    assert p.text("Thu 10 Dec 13:30 GMT 13036.6") == "Thu 10 Dec 13:30 GMT 1.30366"
