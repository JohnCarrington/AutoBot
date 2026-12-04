"""Architecture coherence through the whole bot (owner, 4 December 2026; IMPLEMENTATION_PLAN.md FA-08, FA-09, FA-11,
FA-19): the week of 30 November to Friday 4 December 2026 15:00 UTC replayed one stored 5-minute candle at a time
(tests/stp/harness.py replay_day: the engine in paper mode, the STP tracker 3 seconds after each candle, its file read
by the next checks as it stood then), with the production switch values of .env (switch lines only; TRADING off) and
the four architecture switches on. Decision records only, no profitability. IG is never contacted.

Heavy (an engine replay, about 10 minutes): runs only with ARCH_FULL_REPLAY=1, and only while the market is closed
(memory and CPU on the shared production host). The switches-off identity (FA-26) is the comparison of two such
replays, 6e50e66 and this branch with the switches off (docs/design/architecture_coherence_20261204/
IMPLEMENTATION_REPORT.md)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

UTC = timezone.utc
ENV = Path("/opt/autobot/.env")
pytestmark = pytest.mark.skipif(os.environ.get("ARCH_FULL_REPLAY") != "1" or not ENV.exists(),
                                reason="the full replay runs only with ARCH_FULL_REPLAY=1, on the server, market closed")
ON = {"STP_TREND_PHASE": "on", "STP_TURNING_AREAS": "on", "STP_PHASE_ADMISSION": "on", "TREND_DAY_FOLLOWS_PHASE": "on"}


def T(d, h, m=0):
    return datetime(2026, 12, d, h, m, tzinfo=UTC)


def production_switches(folder: Path, extra: dict) -> Path:
    from config.switches import SWITCHES
    vals = {}
    for line in ENV.read_text().splitlines():          # switch lines only: nothing else of .env is kept
        k, _, v = line.partition("=")
        if k.strip() in SWITCHES:
            vals[k.strip()] = v.strip()
    vals |= extra | {"TRADING": "off"}
    p = folder / "switches.env"
    p.write_text("".join(f"{k}={v}\n" for k, v in vals.items()))
    return p


@pytest.fixture(scope="module")
def week(tmp_path_factory):
    from config.settings_loader import load_settings
    from tests.stp.harness import Over, live_store, replay_day
    tmp = tmp_path_factory.mktemp("arch_replay")
    s = Over(load_settings(switches_from=production_switches(tmp, ON)).for_pair("GBPUSD"), tmp / "root")
    out = replay_day(s, live_store(s), T(4, 15), stp=True)
    rows = []
    for p in Path(s.records.folder).rglob("decisions.jsonl"):
        rows += [json.loads(x) for x in p.read_text().splitlines()]
    return {"rows": rows, "snaps": out["snapshots"]}


def _t(r):
    return r.get("time_utc") or r.get("t") or ""


def on_day(rows, kind, day="2026-12-04"):
    return [r for r in rows if r.get("kind") == kind and _t(r).startswith(day)]


def test_FA08_the_10_30_bounce_buys_are_authorised_and_the_09_15_one_is_not(week):
    auth = [r for r in on_day(week["rows"], "STP authorised") if r.get("direction") == "buy"]
    times = {_t(r)[11:16] for r in auth}
    assert any("10:2" <= t <= "10:35" for t in times), sorted(times)
    refused = [r for r in on_day(week["rows"], "STP refused") if r.get("direction") == "buy"
               and r.get("strategy") == "Bollinger bounce" and "09:1" <= _t(r)[11:16] <= "09:20"]
    assert refused


def test_FA09_trend_day_exemption_lapses_when_the_analyser_ends_the_trend(week):
    lapsed = on_day(week["rows"], "trend-day exemption lapsed")
    assert lapsed and any("11:35" <= _t(r)[11:16] <= "12:00" for r in lapsed), [_t(r) for r in lapsed]
    assert all(r["phase"] != "HEALTHY" for r in lapsed)


def test_FA11_the_14_17_stp_authorised_bounce_5m_sell_is_unchanged(week):
    auth = [r for r in on_day(week["rows"], "STP authorised") if r.get("strategy") == "Bollinger bounce 5m"
            and r.get("direction") == "sell" and "14:1" <= _t(r)[11:16] <= "14:20"]
    assert auth
    orders = [r for r in on_day(week["rows"], "order") if r.get("strategy") == "Bollinger bounce 5m"
              and r.get("direction") == "sell" and "14:1" <= _t(r)[11:16] <= "14:20"]
    assert orders and orders[-1].get("result") not in ("STP alignment refused",)


def test_FA03_FA05_the_01_08_and_09_29_slow_grind_sells_are_refused_per_trade(week):
    ref = [r for r in on_day(week["rows"], "STP alignment refused") if r.get("strategy") == "slow grind"]
    whys = {_t(r)[11:16]: r["why"] for r in ref}
    assert any("01:0" <= t <= "01:10" and "5.8 pips" in w for t, w in whys.items()), whys
    assert any("09:2" <= t <= "09:30" and "12.8 pips" in w for t, w in whys.items()), whys


def test_FA19_every_decision_between_two_tracker_runs_cites_the_same_assessment(week):
    runs = sorted({s["market_assessment"]["assessment_utc"] for s in week["snaps"] if s.get("market_assessment")})
    cited = [r for r in week["rows"] if r.get("stp_assessment")]
    assert cited
    for r in cited:
        a = r["stp_assessment"]["assessment_utc"]
        assert a in runs
        later = [x for x in runs if a < x <= _t(r)]
        assert not later, (r.get("kind"), _t(r), a, later[:1])         # the newest assessment at its time
