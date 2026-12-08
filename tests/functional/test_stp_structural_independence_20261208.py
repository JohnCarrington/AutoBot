"""Functional: STP structural trades independently of the Market Intelligence programme (owner, 8 December 2026,
superseding P4-Q1). Its Monday 7 December BUY (STP-GBPUSD-20261207-1000-110, zone 12989.3-13000.5, triggered at 11:00)
goes through the real engine, strategies, order sender (paper mode, IG never contacted) and trade manager, one
recorded 5-minute candle at a time (the harness of tests/functional/test_stp_structural_live_20261207.py), with every
programme switch on (MARKET_CONTEXT, REGIME_ADMISSION, REGIME_MANAGEMENT, REGIME_EXHAUSTION) and with all of them off.

  1. The Market Analyser's regime at the trigger is RANGING, and the regime refuses the same buy for a rejection
     strategy that is subject to it. STP structural's order is still sent, identical with the programme on and off:
     same time, quote, stop, take profit and half close.
  2. The other strategies are subject to the regime in the same run (refusals starting "regime ...").
  3. STP structural's idea records "not applied"; its trade gets no premise and no structural decision (Phases 5-6).
Code checks on a named case only: no totals, no backtest."""

from datetime import datetime, timezone
from decimal import Decimal as D

import pytest

import tests.functional.test_stp_structural_live_20261207 as live
from analyser.context import ContextBefore
from analyser.regime import REJECTION, admission
from strategies.common import STP_STRUCTURAL
from tests.stp.harness import Over, live_settings, live_store

UTC = timezone.utc
OPP = "STP-GBPUSD-20261207-1000-110"
END = datetime(2026, 12, 7, 11, 5, tzinfo=UTC)
PROGRAMME = ("market_context", "regime_admission", "regime_management", "regime_exhaustion")


def run(tmp_path, programme, monkeypatch):
    def settings(path, on=True):
        base = live_settings(path / "env", stp_opportunities=True, stp_bidirectional=True, strategy_stp_structural=on,
                             **{k: programme for k in PROGRAMME})
        return Over(base, path / "run")
    monkeypatch.setattr(live, "settings", settings)
    return live.run(tmp_path, [OPP], END, quote=(D("12999.1"), D("13000.5")))


def sent(s):
    return [r for r in live.rows(s, "orders") if r["event"] == "sending" and r["strategy"] == STP_STRUCTURAL]


@pytest.fixture(scope="module")
def both(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    try:
        on = run(tmp_path_factory.mktemp("on"), True, mp)
        off = run(tmp_path_factory.mktemp("off"), False, mp)
    finally:
        mp.undo()
    return on, off


def test_1_the_regime_would_refuse_this_buy_for_a_subject_strategy_but_stp_structural_sends_it(both):
    (s_on, out_on), (s_off, _) = both
    a, b = sent(s_on), sent(s_off)
    assert len(a) == 1 and len(b) == 1
    for k in ("time_utc", "checked_quote", "stop_distance", "take_profit_pips"):
        assert a[0].get(k) == b[0].get(k), k
    assert a[0]["recovery"]["stp_plan"] == b[0]["recovery"]["stp_plan"]
    c = ContextBefore(s_on, live_store(s_on))(datetime(2026, 12, 7, 11, 0, tzinfo=UTC))
    assert c is not None and c.regime.regime == "RANGING"
    why, _ = admission(c, REJECTION, "buy", D("13000.5"), s_on.rejection.near_level_within_pips, exhaustion=True)
    assert why is not None and why.startswith("regime RANGING"), why


def test_2_the_other_strategies_are_subject_to_the_regime_in_the_same_run(both):
    (s_on, _), (s_off, _) = both
    on = [r for r in live.rows(s_on, "records") if r.get("kind") == "idea" and r.get("strategy") != STP_STRUCTURAL]
    off = [r for r in live.rows(s_off, "records") if r.get("kind") == "idea" and r.get("strategy") != STP_STRUCTURAL]
    assert any("regime " in (r.get("blocked_by") or "") for r in on)
    assert not any("regime " in (r.get("blocked_by") or "") for r in off)


def test_3_stp_structural_has_no_regime_reason_no_premise_and_no_structural_decision(both):
    (s_on, out_on), _ = both
    ideas = [r for r in live.rows(s_on, "records") if r.get("kind") == "idea" and r.get("strategy") == STP_STRUCTURAL]
    assert ideas and not any("regime" in (r.get("blocked_by") or "") for r in ideas)
    trades = [t for t in out_on["engine"].manager.trades.values() if t.strategy == STP_STRUCTURAL]
    assert trades and all(t.premise is None for t in trades)
    assert not any(d.why.startswith("structure:") for t in trades for d in t.decisions)
    rec = [r for r in live.rows(s_on, "orders") if r["event"] == "sending" and r["strategy"] == STP_STRUCTURAL][0]
    steps = " ".join(rec.get("steps") or [])
    assert "regime RANGING" not in steps
