"""Phase 3 WP-4: reporting of the structural coherence assessment. The structural state is shown apart from the
trade's admission; "structure unknown" is never shown or counted as neutral; refusals on a data gap are marked
unverifiable; the daily summary counts the Watch & Wait refusals by strategy. No trading behaviour."""

from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

from structure import coherence as sca
from tests.structure.sca_helpers import NOW, idea, opp, settings, state
from tests.technical.test_structural_coherence_paths import S_, decisions, engine, live, the_idea, BARRIER


def test_the_daily_summary_counts_watch_and_wait_by_strategy_with_unknown_and_unverifiable_apart(tmp_path, monkeypatch):
    from records.book import daily_text
    S = S_(tmp_path, True, False)
    gap = [opp("1300-60", "SELL", "13093", "13103", gaps=[{"from_utc": "2026-11-27T12:00:00Z",
                                                            "to_utc": "2026-11-27T12:10:00Z", "status": "open"}])]
    st = {"now": state(BARRIER)}
    e = engine(S, st["now"], monkeypatch)
    from types import SimpleNamespace
    e.structure_source = SimpleNamespace(state_at=lambda t=None: st["now"])
    live(e, [the_idea("slow grind"), the_idea("EMA pullback")])
    st["now"] = state(gap)
    t2 = NOW + timedelta(minutes=5)
    live(e, [the_idea("breakout", t=t2)], t=t2)
    st["now"] = None
    t3 = NOW + timedelta(minutes=10)
    live(e, [the_idea("range trade", t=t3)], t=t3)
    c = e.book.structure_counts(date(2026, 11, 27), date(2026, 11, 27))
    assert c["watch_and_wait"] == {"slow grind": 1, "EMA pullback": 1, "breakout": 1}
    assert c["unverifiable"] == 1 and c["unknown"] == 1 and "S2" not in c["permitted"]
    e.book.write_daily(date(2026, 11, 27))
    daily = json.loads((e.book.folder / "summaries" / "daily" / "2026-11-27.json").read_text())
    assert daily["structure"] == c
    s = e.book.summary(date(2026, 11, 27), date(2026, 11, 27))
    text = daily_text("GBPUSD", date(2026, 11, 27), s, s, True, c)
    assert "<b>Structure: watch and wait:</b> 3 ideas (EMA pullback 1, breakout 1, slow grind 1); 1 unverifiable (data gap)" in text
    assert "<b>Structure unknown (STP unavailable, permitted):</b> 1" in text
    # without the assessment the summary is as before
    assert "Structure" not in daily_text("GBPUSD", date(2026, 11, 27), s, s, True)
    # the dashboard's status: the switch and today's decisions; each open trade's structural state
    status = e.status(t3)
    assert status["structure"] == {"switched_on": True, "today": c}
    assert [x["structure"] for x in status["open_trades"]] == [{"state": "UNKNOWN", "verdict": "permit",
                                                               "unverifiable": False}]


def test_switch_off_the_status_says_so_and_nothing_is_counted(tmp_path, monkeypatch):
    S = S_(tmp_path, False, False)
    e = engine(S, state(BARRIER), monkeypatch)
    live(e, [the_idea("slow grind")])
    assert e.status(NOW)["structure"] == {"switched_on": False}
    assert e.book.structure_counts(date(2026, 11, 27), date(2026, 11, 27)) is None


def test_the_history_carries_the_structural_state_and_the_page_never_shows_unknown_as_neutral():
    from dashboard.server import Dashboard
    assert "structure" in Dashboard.HISTORY_FIELDS
    page = (Path(__file__).resolve().parents[2] / "dashboard" / "static" / "index.html").read_text()
    assert 'if (x.state === "UNKNOWN") return "structure unknown";' in page
    assert '" · unverifiable"' in page and "renderStructure(s.structure);" in page and 'id="structure"' in page


def test_the_dashboard_script_still_parses(tmp_path):
    import re
    import shutil
    import subprocess
    import pytest
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    page = (Path(__file__).resolve().parents[2] / "dashboard" / "static" / "index.html").read_text()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    f = tmp_path / "page.js"
    f.write_text("\n".join(scripts))
    r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
