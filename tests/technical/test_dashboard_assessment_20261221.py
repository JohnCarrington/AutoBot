"""Technical tests for the Market assessment tab (dashboard/assessment.py, dashboard/static/assessment/, the tab in
index.html; owner's brief, 21 December 2026: "Use the existing architecture and published data. Do not duplicate
analysis engines or modify trading functionality ... Preserve all existing STP dashboard functionality").

Read only and display only: no snapshot -> "not published by the engine" (nothing worked out instead); a snapshot ->
shown as published, weekly/daily labelled not validated; anticipated movements from the planner's file through
planner.prospective.live_from_state; STP's movement from its state file with opposing plans classed by STP's own rule;
news through the shared news reader, whose unmatched log can never write into the news folder; the module imports no
engine, trading, order or safety code; the route needs the session and a failure stays inside the tab; the STP tab is
unchanged. Never touches the real data folders or IG."""
import ast
import email.message
import io
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from dashboard import assessment, auth
from dashboard.server import Dashboard, handler_for
from tests.planner_helpers import Over, section
from tests.technical.test_planner import S as PS

ROOT = Path(__file__).resolve().parents[2]
UTC = timezone.utc
NOW = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
SECRETS = auth.DashboardSecrets("correct horse battery", "k" * 64)


def settings(tmp: Path, sequential: bool = True):
    return Over(PS, planner=section(PS.planner, folder=tmp / "planner"),
                records=section(PS.records, folder=tmp / "records"),
                news=section(PS.news, folder=tmp / "news"),
                trade_manager=SimpleNamespace(folder=tmp / "trade_manager"),
                market_context=SimpleNamespace(folder=tmp / "market_context"),
                market_assessment=SimpleNamespace(folder=tmp / "market_assessment"),
                dashboard=section(PS.dashboard, status_folder=tmp / "status"),
                trading=section(PS.trading, pause_file=tmp / "control" / "pause"),
                switches=SimpleNamespace(planner_observe=True, stp_sequential_movement=sequential))


def plan(pid, trade, low, high, dest, inv, created="2026-12-18T08:00:05Z", status="WAITING"):
    return {"id": pid, "trade": trade, "created_utc": created, "status": status, "opportunity": "trend continuation",
            "expected_movement": "UP" if trade == "BUY" else "DOWN",
            "entry_zone": {"low": low, "high": high, "class": "Major"},
            "destinations": {"primary": {"price": dest}, "ranked": [{"price": dest, "source": "structural", "rank": "Major"}]},
            "invalidation": {"zone_break_close": inv}, "reference_entry": {"price": low, "level": "daily pivot"},
            "reachability": "reachable", "observations": {"reward_to_invalidation": "2.1"}}


def write(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data))


def world(tmp: Path, sequential: bool = True):
    s = settings(tmp, sequential)
    write(tmp / "planner" / "GBPUSD" / "current.json", {"pair": "GBPUSD", "last_analysis_utc": "2026-12-18T09:00:00Z",
          "data_fresh": True, "opportunities": [
              plan("STP-GBPUSD-20261218-0800-1", "SELL", "13250", "13260", "13180", "13265"),
              plan("STP-GBPUSD-20261218-0900-2", "BUY", "13200", "13210", "13240", "13195", created="2026-12-18T09:00:05Z"),
              plan("STP-GBPUSD-20261218-0900-3", "BUY", "13170", "13178", "13230", "13165", created="2026-12-18T09:00:06Z")]})
    write(tmp / "trade_manager" / "GBPUSD" / "stp_zone_entry.json", {"book": {}, "movement": {
        "dir": "SELL", "origin": "STP-GBPUSD-20261218-0800-1", "zone": ["13250", "13260"], "primary": "13180",
        "intermediate": None, "extended": None, "zone_break": "13265", "initiated_utc": "2026-12-18T08:30:00Z",
        "cause": "initial selection", "state": "ADVANCING"}})
    write(tmp / "news" / "calendar.json", {"events": [], "last_fetch_utc": None})
    rec = tmp / "records" / "GBPUSD" / "decisions.jsonl"
    rec.parent.mkdir(parents=True, exist_ok=True)
    rec.write_text("\n".join(json.dumps(x) for x in [
        {"time_utc": "2026-12-18T08:30:00Z", "kind": "STP movement", "paper": False, "event": "initiated", "cause": "initial selection"},
        {"time_utc": "2026-12-18T08:31:00Z", "kind": "STP movement", "paper": True, "event": "paper only"},
        {"time_utc": "2026-12-18T08:32:00Z", "kind": "idea", "paper": False}]) + "\n")
    return s


SNAP = {"schema": assessment.SNAPSHOT_SCHEMA, "pair": "GBPUSD", "as_of_utc": "2026-12-18T09:55:00Z",
        "written_utc": "2026-12-18T09:55:01Z", "producer": "trading.prospective_recording",
        "structure": {tf: {"timeframe": tf, "direction": "down", "status": "continuation", "status_rule": "rule " + tf,
                           "selected_source": "src " + tf, "origin": {"price": "13300", "known": "x", "pivot": None, "source": "s"},
                           "relative_to_parents": {}} for tf in ("1w", "1d", "4h", "1h", "5m")}}
PMA = {"schema": assessment.PMA_SCHEMA, "pair": "GBPUSD", "written_utc": "2026-12-18T09:59:57Z",
       "clock_utc": "2026-12-18T09:59:56Z", "last_price_utc": "2026-12-18T09:59:56Z",
       "records": {"P:STP-GBPUSD-20261218-0900-2": {"verdict": "materialising", "movement_status": "progressing",
                                                    "price": "13205.1", "price_known_at": "2026-12-18T09:59:56Z"}},
       "trades": {}}


class App:
    def __init__(self, s, now=NOW):
        self.app = Dashboard(s, SECRETS, SimpleNamespace(info=lambda *a, **k: None), now=lambda: now)
        self.handler = handler_for(self.app)
        value, _ = auth.make_cookie(SECRETS, 30, now.timestamp())
        self.cookie = f"{auth.COOKIE}={value}"

    def get(self, path, cookie=True):
        h = email.message.Message()
        h["Host"] = "100.64.0.7:3000"
        if cookie:
            h["Cookie"] = self.cookie
        req = self.handler.__new__(self.handler)
        req.rfile, req.wfile, req.headers = io.BytesIO(b""), io.BytesIO(), h
        req.path, req.command, req.request_version, req.requestline = path, "GET", "HTTP/1.1", "GET " + path
        req.client_address = ("127.0.0.1", 1)
        req.close_connection = True
        req.do_GET()
        raw = req.wfile.getvalue()
        head, _, body = raw.partition(b"\r\n\r\n")
        code = int(head.split(b" ")[1])
        ctype = re.search(rb"Content-Type: ([^\r]+)", head).group(1).decode()
        return code, (json.loads(body) if ctype.startswith("application/json") and body else body), ctype


def files(tmp: Path) -> dict:
    return {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in tmp.rglob("*") if p.is_file()}


# ---- no snapshot: nothing is worked out instead ------------------------------------------------------------------

def test_without_a_snapshot_structure_and_pma_say_not_published(tmp_path):
    d = assessment.overview(world(tmp_path), NOW, store=None)
    assert d["snapshot"]["published"] is False
    for sec in (d["structure"]["shared"], d["structure"]["context"], d["pma"]):
        assert sec["available"] is False and assessment.NOT_PUBLISHED in sec["why"]
    assert d["news"]["data"]["pma_reactions_published"] is False


def test_a_snapshot_of_another_pair_or_schema_is_not_used(tmp_path):
    s = world(tmp_path)
    write(tmp_path / "market_assessment" / "GBPUSD" / "current.json", SNAP | {"pair": "EURUSD"})
    assert assessment.overview(s, NOW)["snapshot"]["published"] is False
    write(tmp_path / "market_assessment" / "GBPUSD" / "current.json", SNAP | {"schema": "other/9"})
    assert assessment.overview(s, NOW)["snapshot"]["published"] is False


# ---- a snapshot: shown as published, weekly/daily labelled not validated -----------------------------------------

def test_snapshot_structure_is_shown_as_published_and_context_is_labelled_unvalidated(tmp_path):
    s = world(tmp_path)
    write(tmp_path / "market_assessment" / "GBPUSD" / "current.json", SNAP)
    d = assessment.overview(s, NOW)
    assert d["snapshot"]["published"] and d["snapshot"]["age_minutes"] == 5
    shared = d["structure"]["shared"]["data"]
    assert set(shared) == {"4h", "1h", "5m"}
    assert shared["4h"]["status_rule"] == "rule 4h" and shared["1h"]["direction"] == "down"
    ctx = d["structure"]["context"]["data"]
    assert set(ctx) == {"1w", "1d"}
    assert all(v["validated"] is False and v["label"] == assessment.UNVALIDATED for v in ctx.values())
    assert d["pma"]["available"] is False                                    # the PMA has its own file


def test_pma_comes_from_its_own_file_at_the_status_cadence_independently_of_the_candle_snapshot(tmp_path):
    s = world(tmp_path)
    write(tmp_path / "market_assessment" / "GBPUSD" / "pma.json", PMA)        # no current.json at all
    d = assessment.overview(s, NOW)
    assert d["snapshot"]["published"] is False and d["structure"]["shared"]["available"] is False
    p = d["pma"]["data"]
    assert d["pma"]["available"] and p["last_price_utc"] == "2026-12-18T09:59:56Z"
    assert p["freshness"]["age_seconds"] == 3 and p["freshness"]["stale"] is False
    assert d["pma_refresh_seconds"] == PS.dashboard.status_every_seconds


def test_pma_file_goes_stale_after_the_status_stale_seconds(tmp_path):
    s = world(tmp_path)
    write(tmp_path / "market_assessment" / "GBPUSD" / "pma.json", PMA)
    late = datetime(2026, 12, 18, 9, 59, 57, tzinfo=UTC) + timedelta(seconds=PS.dashboard.status_stale_seconds + 1)
    f = assessment.overview(s, late)["pma"]["data"]["freshness"]
    assert f["stale"] is True and f["stale_after_seconds"] == PS.dashboard.status_stale_seconds


def test_pma_endpoint_reads_only_the_pma_file(tmp_path, monkeypatch):
    s = world(tmp_path)
    write(tmp_path / "market_assessment" / "GBPUSD" / "pma.json", PMA)
    for name in ("planner_state", "read_snapshot", "news", "zone_entry_state", "market_intelligence"):
        monkeypatch.setattr(assessment, name, lambda *a, **k: 1 / 0)
    code, data, _ = App(s).get("/api/assessment/pma")
    assert code == 200 and data["pma"]["available"]
    assert data["pma"]["data"]["records"]["P:STP-GBPUSD-20261218-0900-2"]["verdict"] == "materialising"


def test_pma_reading_is_attached_to_its_anticipated_movement_by_identity(tmp_path):
    s = world(tmp_path)
    write(tmp_path / "market_assessment" / "GBPUSD" / "pma.json", PMA)
    a = assessment.overview(s, NOW)["anticipated"]["data"]
    by = {r["identity"]: r for r in a["up"] + a["down"]}
    assert by["STP-GBPUSD-20261218-0900-2"]["pma"]["verdict"] == "materialising"
    assert by["STP-GBPUSD-20261218-0800-1"]["pma"] is None


# ---- anticipated movements: the planner's producer function ------------------------------------------------------

def test_anticipated_movements_are_the_planners_records_unchanged(tmp_path):
    from planner.prospective import live_from_state
    s = world(tmp_path)
    st = json.loads((tmp_path / "planner" / "GBPUSD" / "current.json").read_text())
    a = assessment.overview(s, NOW)["anticipated"]["data"]
    want = live_from_state(st)
    assert [r["identity"] for r in a["up"]] == [r.identity for r in want["up"]]
    assert [r["identity"] for r in a["down"]] == [r.identity for r in want["down"]]
    r = a["down"][0]
    assert r["destination"] == "13180" and r["invalidation_close"] == "13265" and r["entry_zone"][:2] == ["13250", "13260"]


# ---- STP: movement and opposing plans by STP's own rule ----------------------------------------------------------

def test_stp_movement_and_opposing_plans_classed_by_stps_own_rule(tmp_path):
    from stp.movement import classify
    s = world(tmp_path)
    d = assessment.overview(s, NOW)["stp"]
    assert d["available"] and d["data"]["movement"]["dir"] == "SELL"
    m = json.loads((tmp_path / "trade_manager" / "GBPUSD" / "stp_zone_entry.json").read_text())["movement"]
    opp = {o["id"]: o["class"] for o in d["data"]["opposing"]}
    assert set(opp) == {"STP-GBPUSD-20261218-0900-2", "STP-GBPUSD-20261218-0900-3"}      # the SELL is aligned, not shown
    assert opp["STP-GBPUSD-20261218-0900-2"] == classify(m, "BUY", "13200", "13210") == "obstacle"
    assert opp["STP-GBPUSD-20261218-0900-3"] == classify(m, "BUY", "13170", "13178") == "terminal"
    ev = d["data"]["events"]
    assert [e["event"] for e in ev] == ["initiated"]                                     # live only, STP movement only


def test_stp_section_says_why_when_no_movement_exists(tmp_path):
    s = world(tmp_path)
    path = tmp_path / "trade_manager" / "GBPUSD" / "stp_zone_entry.json"
    old = json.loads(path.read_text())
    old["movement"] = None
    write(path, old)
    d = assessment.overview(s, NOW)["stp"]
    assert d["available"] is False and "no active movement" in d["why"]


# ---- read only ---------------------------------------------------------------------------------------------------

def test_overview_writes_nothing_and_the_news_reader_cannot_write_into_the_news_folder(tmp_path):
    s = world(tmp_path)
    write(tmp_path / "market_assessment" / "GBPUSD" / "current.json", SNAP)
    before = files(tmp_path)
    assessment.overview(s, NOW)
    assert files(tmp_path) == before
    v = assessment.news_view(s)
    assert Path(v.news.folder) != Path(s.news.folder) and v.market.pair == s.market.pair
    assert tmp_path not in Path(v.news.folder).resolve().parents and Path(v.news.folder).name.startswith("autobot-dashboard-news-")


def test_one_failing_section_never_breaks_the_others(tmp_path, monkeypatch):
    s = world(tmp_path)
    monkeypatch.setattr(assessment, "news", lambda *a, **k: 1 / 0)
    d = assessment.overview(s, NOW)
    assert d["news"]["available"] is False and "ZeroDivisionError" in d["news"]["why"]
    assert d["anticipated"]["available"] and d["stp"]["available"]


# ---- boundaries: no engine, trading, order or safety code --------------------------------------------------------

def test_the_module_imports_no_engine_or_trading_code():
    tree = ast.parse((ROOT / "dashboard" / "assessment.py").read_text())
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            mods.add(n.module or "")
    forbidden = ("trading", "trade_manager", "safety", "orders", "broker", "ig", "strategies", "market_structure",
                 "pma", "analyser", "planner.assess", "planner.projection", "planner.keeper", "records.book")
    bad = [m for m in mods if any(m == f or m.startswith(f + ".") for f in forbidden)]
    assert bad == []
    allowed_producer_readers = {"planner.prospective", "stp.movement", "news.context", "news.finnhub",
                                "dashboard.stp_trades", "dashboard.stp"}
    assert {m for m in mods if "." in m and not m.startswith(("dataclasses", "datetime", "pathlib"))} <= allowed_producer_readers


def test_nothing_in_trading_imports_the_dashboard_module():
    for p in list((ROOT / "trading").rglob("*.py")) + list((ROOT / "strategies").rglob("*.py")):
        for n in ast.walk(ast.parse(p.read_text())):
            names = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            assert not any(m == "dashboard" or m.startswith("dashboard.") for m in names), p


# ---- the route ---------------------------------------------------------------------------------------------------

def test_route_needs_the_session_serves_only_its_files_and_contains_failures(tmp_path, monkeypatch):
    a = App(world(tmp_path))
    assert a.get("/api/assessment/overview", cookie=False)[0] == 401
    code, data, _ = a.get("/api/assessment/overview")
    assert code == 200 and data["ok"] and data["label"] == assessment.LABEL
    assert a.get("/api/assessment/lib/assessment.js")[0] == 200
    assert a.get("/api/assessment/lib/assessment.css")[2].startswith("text/css")
    assert a.get("/api/assessment/lib/../server.py")[0] == 404
    assert a.get("/api/assessment/nothing")[0] == 404
    monkeypatch.setattr(assessment, "overview", lambda *a, **k: 1 / 0)
    code, data, _ = a.get("/api/assessment/overview")
    assert code == 500 and data["ok"] is False
    assert a.get("/api/history")[0] == 200                                               # the rest is unaffected


# ---- the page: STP tab unchanged, the new tab is separate ---------------------------------------------------------

def test_page_has_the_tab_and_keeps_the_stp_tab():
    html = (ROOT / "dashboard" / "static" / "index.html").read_text()
    assert 'id="tab-stp" href="#stp" hidden>Structural Trade Planner' in html
    assert 'id="tab-ma" href="#assessment">Market assessment' in html
    assert '<div id="view-stp" hidden></div>' in html and '<div id="view-ma" hidden></div>' in html
    assert "/api/stp/lib/stp.js" in html and "/api/assessment/lib/assessment.js" in html
    js = (ROOT / "dashboard" / "static" / "assessment" / "assessment.js").read_text()
    assert "innerHTML" not in js and "method: \"POST\"" not in js and "/api/pause" not in js


def test_the_folder_is_the_one_the_engine_writes(tmp_path):
    s = Over(PS, dashboard=section(PS.dashboard, status_folder=tmp_path / "data" / "trading"))
    assert assessment.snapshot_path(s) == tmp_path / "data" / "market_assessment" / "GBPUSD" / "current.json"
