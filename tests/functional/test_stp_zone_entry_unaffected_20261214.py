"""STP_STRUCTURAL_ZONE_ENTRY (owner, 14 December 2026): every other strategy behaves identically. Through the real
engine on the recorded candles of 7 December 06:00-12:00 (tests/functional/test_stp_structural_live_20261207.py's
harness, STP's published opportunities served as they were live): with the zone entry on, the rejection watcher is not
built and the candle path makes no STP structural idea; every other strategy's ideas, decisions, orders and trade
management records are identical to STP structural off and to STP structural on with the zone entry off (all
references aside)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from strategies.common import STP_STRUCTURAL
from tests.functional import test_stp_structural_live_20261207 as live
from tests.stp.harness import Over, live_settings

UTC = timezone.utc
END = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
IDS = ["STP-GBPUSD-20261207-0900-108", "STP-GBPUSD-20261207-1000-110"]


def run(tmp, structural, zone_entry):
    real = live.settings
    live.settings = lambda tmp_path, on=True: Over(
        live_settings(tmp_path / "env", stp_opportunities=True, stp_bidirectional=True,
                      strategy_stp_structural=structural, stp_structural_zone_entry=zone_entry), tmp_path / "run")
    try:
        return live.run(tmp, IDS, END, on=structural)
    finally:
        live.settings = real


def others(s):
    mine = {r["reference"] for r in live.rows(s, "orders") if r.get("strategy") == STP_STRUCTURAL}
    o = [{k: v for k, v in r.items() if k not in ("reference", "deal_id", "dealReference", "body")}
         for r in live.rows(s, "orders") if r.get("strategy") != STP_STRUCTURAL and "stp_key" not in r
         and r.get("reference") not in mine]
    d = [{k: v for k, v in r.items() if k != "reference"} for r in live.rows(s, "records")
         if r.get("strategy") != STP_STRUCTURAL and r.get("reference") not in mine and r.get("kind") != "STP zone entry"]
    t = [{k: v for k, v in r.items() if k != "reference"} for r in live.rows(s, "trade_manager")
         if r.get("reference") not in mine]
    return o, d, t


def test_every_other_strategy_is_identical_with_the_zone_entry_on(tmp_path):
    s_ze, out_ze = run(tmp_path / "ze", True, True)
    s_off, _ = run(tmp_path / "off", False, False)
    s_old, _ = run(tmp_path / "old", True, False)
    assert out_ze["engine"].runner.stp_structural is None and out_ze["engine"].zone_entry is None   # candle replay
    assert not [r for r in live.rows(s_ze, "orders") if r.get("strategy") == STP_STRUCTURAL]
    assert [r for r in live.rows(s_old, "orders") if r.get("strategy") == STP_STRUCTURAL]          # the old path acted
    assert others(s_ze) == others(s_off)
    assert others(s_ze) == others(s_old)
    assert others(s_ze)[0] or others(s_ze)[1]                                                      # others did act
