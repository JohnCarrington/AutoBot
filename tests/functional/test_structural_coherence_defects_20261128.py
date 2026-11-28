"""Phase 3 failing-first regressions, one per identified defect (docs/research/phase3_structural_coherence_20261127, rev 2:
01_FORENSIC_ANALYSIS, 10_REVIEW_CLARIFICATIONS R1-R5), written against the engine's behaviour only, so they run on the
deployed baseline 695cfed unchanged (where the defect tests FAIL: the trade is admitted) and on the Phase 3 build
(where they pass). The preservation tests pass on both. Real zones and prices of the named cases; the engine is the
real Trading class in paper mode (TRADING off), with STP's file and the strategies' ideas scripted; IG is never
contacted. Evidence of the baseline run: docs/research/phase3_structural_coherence_20261127/implementation/
failing_first_695cfed.txt."""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.structure.sca_helpers import NOW, candle, disk_store, fresh_store, idea, iso, opp, settings, state

REJ = NOW.replace(minute=0, second=0) - timedelta(minutes=50)


def build(tmp, st, monkeypatch, gate=False, rej_low="13094"):
    from tests.stp.harness import Alerts, PretendIG
    from trading import engine as eng
    monkeypatch.setattr(eng, "day_directions", lambda *a, **k: None)
    S = settings(tmp, STRUCTURAL_COHERENCE=True, STP_AUTHORISES_ENTRIES=gate, STRATEGY_SESSION_SWEEP=True,
                 STRATEGY_BREAKOUT=True)
    mem = fresh_store(price="13100", extra=[candle(REJ, "13099", "13100", rej_low, "13098")])
    clock = {"t": NOW}
    e = eng.Trading(S, disk_store(tmp, mem), PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"],
                    quote=lambda: (D("13100.0"), D("13101.0")), calendar=[])
    e.sender.start()
    e.ready = True
    holder = {"st": st}
    src = SimpleNamespace(state_at=lambda t=None: holder["st"], version=lambda t=None: None)
    e.runner = SimpleNamespace(stp=src if gate else None, stp_version=lambda: None, peek=lambda p, levels=None: [],
                               step=lambda: [], done=0, week_open=None)
    e.structure_source = src
    e.tracker = SimpleNamespace(history=[], week_open=None, watcher=SimpleNamespace(events=[], setups=[]))
    # the planner's folder as the engine would read it with the gate off (STP's current.json, read only)
    d = Path(S.planner.folder) / "GBPUSD"
    d.mkdir(parents=True, exist_ok=True)
    (d / "current.json").write_text(json.dumps(st))
    return S, e, clock, holder


def offer(e, ideas, t=NOW):
    from prices.calendar import floor_5m
    from prices.model import Tick
    e.runner.peek = lambda p, levels=None: list(ideas)
    e._levels = (floor_5m(t), None, None) if e.runner.stp is not None else (floor_5m(t), None)
    e.on_price(Tick(t, D("13101.0"), D("13100.0")))


def orders(S):
    p = Path(S.records.folder) / "GBPUSD" / "paper" / "decisions.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def results(S):
    return [d["result"] for d in orders(S) if d["kind"] == "order"]


SELL_1800 = ("13115.1", "13123.9")


# ---- the defects: each must be refused (Watch & Wait); on 695cfed each is admitted ------------------------------

def test_D1_a_buy_inside_a_live_sell_zone_is_refused(tmp_path, monkeypatch):
    """25 Nov 18:02 slow grind BUY 13119.0 inside STP's SELL 1800-35 (WAITING): opened in production, lost."""
    S, e, *_ = build(tmp_path, state([opp("1800-35", "SELL", *SELL_1800, status="WAITING")]), monkeypatch)
    offer(e, [idea("slow grind", "buy", "13119.0")])
    assert results(S) == ["structure: watch and wait"] and e.sender.trades == {}


def test_D2_a_continuation_past_an_active_opposing_zone_without_a_D20_break_is_refused(tmp_path, monkeypatch):
    """25 Nov 18:45 slow grind BUY 13127.1 and 19:10 EMA pullback BUY past SELL 1800-35 (ACTIVE; STP's wick sweeps at
    19:00 and 20:00): both opened in production, both lost."""
    S, e, *_ = build(tmp_path, state([opp("1800-35", "SELL", *SELL_1800, status="ACTIVE")]), monkeypatch)
    offer(e, [idea("slow grind", "buy", "13127.1"), idea("EMA pullback", "buy", "13127.4")])
    assert results(S) == ["structure: watch and wait"] * 2 and e.sender.trades == {}


def test_D3_a_trade_against_a_live_break_of_its_own_zone_is_refused(tmp_path, monkeypatch):
    """26 Nov 11:55 slow grind SELL inside 13093-103 while STP's SELL 0400-38 is BROKEN up (and three BUYs live)."""
    st = state([opp("0400-38", "SELL", "13093", "13103", status="BROKEN"), opp("0000-37", "BUY", "13093", "13103")])
    S, e, *_ = build(tmp_path, st, monkeypatch)
    offer(e, [idea("slow grind", "sell", "13098.0")])
    assert results(S) == ["structure: watch and wait"]


def test_D4_R2_a_resolution_of_one_opportunity_never_clears_another(tmp_path, monkeypatch):
    """27 Nov 01:35-01:50 BUYs past the NEW SELL 0100-51 (ACTIVE, no D-20 break yet) while older SELLs on the same zone
    had ended with their breaks held, and 27 Nov 15:47 slow grind SELL past BUY 1500-60 although BUY 1305-58 was broken:
    one opportunity's resolution must not clear another's conflict."""
    st = state([opp("0100-51", "SELL", "13093", "13103", status="ACTIVE", created="2026-11-27T01:00:03Z")])
    S, e, *_ = build(tmp_path, st, monkeypatch)
    offer(e, [idea("Bollinger bounce 5m", "buy", "13106.5", rejection=REJ)])
    st2 = state([opp("1305-58", "BUY", "13121.3", "13130.3", status="BROKEN"), opp("1500-60", "BUY", "13108.5", "13119.1")])
    S2, e2, *_ = build(tmp_path / "b", st2, monkeypatch)
    offer(e2, [idea("slow grind", "sell", "13105.4")])
    assert results(S) == ["structure: watch and wait"] and results(S2) == ["structure: watch and wait"]


def test_D5_R3_no_resolution_from_unreconciled_evidence(tmp_path, monkeypatch):
    """An opposing zone STP broke, but its evidence runs through an unreconciled data gap: not resolved."""
    gap = [{"from_utc": "2026-11-27T12:00:00Z", "to_utc": "2026-11-27T12:10:00Z", "status": "open"}]
    S, e, *_ = build(tmp_path, state([opp("0400-38", "SELL", "13093", "13103", status="BROKEN", gaps=gap)]), monkeypatch)
    offer(e, [idea("slow grind", "buy", "13100.6")])
    assert results(S) == ["structure: watch and wait"]
    (r,) = [d for d in orders(S) if d["kind"] == "structure refused"]
    assert r["unverifiable"] is True


def test_D6_R5_unavailable_structure_is_recorded_as_unknown_never_as_neutral(tmp_path, monkeypatch):
    stale = state([])
    stale["written_utc"] = iso(NOW - timedelta(minutes=30))
    S, e, *_ = build(tmp_path, stale, monkeypatch)
    offer(e, [idea("slow grind", "buy", "13100.0")])
    assert results(S) == ["opened"]
    (u,) = [d for d in orders(S) if d["kind"] == "structure unknown"]
    assert u["state"] == "UNKNOWN" and u["unknown"].startswith("STP not current")


def test_D7_R4_a_refusal_consumes_no_duplicate_key_and_a_fresh_confirmation_is_eligible(tmp_path, monkeypatch):
    """Gate on: the bounce is authorised at a live BUY zone, but its entry is inside a different, unresolved SELL zone
    (Phase 1 C-b): refused; its STP key stays unused, and a later fresh confirmation trades once the SELL zone ends."""
    agree = opp("1200-57", "BUY", "13084", "13092", created="2026-11-27T12:00:03Z")
    st = state([agree, opp("1300-60", "SELL", "13093", "13103", created="2026-11-27T13:00:03Z")])
    S, e, clock, holder = build(tmp_path, st, monkeypatch, gate=True, rej_low="13088")
    offer(e, [idea("Bollinger bounce 5m", "buy", "13098.0", rejection=REJ)])
    assert results(S) == ["structure: watch and wait"] and e.sender.used_signals() == {}
    holder["st"] = state([agree])
    t2 = NOW + timedelta(minutes=5)
    clock["t"] = t2
    offer(e, [idea("Bollinger bounce 5m", "buy", "13098.0", t=t2, rejection=REJ)], t=t2)
    assert results(S)[-1] == "opened"


# ---- what must be preserved: these pass on 695cfed and on the Phase 3 build ----------------------------------------

def test_P1_the_61_4_pip_session_sweep_still_opens(tmp_path, monkeypatch):
    """25 Nov 15:05:01 session sweep BUY 13061.8 (+61.4): no STP opportunity in a conflicting position."""
    S, e, *_ = build(tmp_path, state([opp("1200-29", "SELL", "13075", "13085", status="WAITING")]), monkeypatch)
    i = idea("session sweep", "buy", "13061.8", context={"stop_price": D("13049.0"), "signal": f"buy {iso(REJ)}",
                                                        "once_a_day": "session sweep London low buy 2026-11-25"})
    offer(e, [i])
    assert results(S) == ["opened"]


def test_P2_a_continuation_after_stps_own_break_still_opens(tmp_path, monkeypatch):
    """26 Nov 11:40 bounce 5m BUY (+14.0): SELL 0400-38 BROKEN up; and 27 Nov 16:05 slow grind SELL after BUY 1500-60's
    D-20 break."""
    st = state([opp("0400-38", "SELL", "13093", "13103", status="BROKEN"), opp("0000-37", "BUY", "13093", "13103")])
    S, e, *_ = build(tmp_path, st, monkeypatch)
    offer(e, [idea("Bollinger bounce 5m", "buy", "13100.6", rejection=REJ)])
    assert results(S) == ["opened"]


def test_P3_a_genuine_reversal_at_a_contested_zone_still_opens(tmp_path, monkeypatch):
    """26 Nov 06:01 bounce 5m BUY: BUY 0000-37 and SELL 0400-38 both live on 13093-103; its own rejection reached both."""
    st = state([opp("0000-37", "BUY", "13093", "13103"), opp("0400-38", "SELL", "13093", "13103")])
    S, e, *_ = build(tmp_path, st, monkeypatch)
    offer(e, [idea("Bollinger bounce 5m", "buy", "13099.0", rejection=REJ)])
    assert results(S) == ["opened"]


def test_P4_healthy_pullbacks_and_breakouts_away_from_opposing_structure_still_open(tmp_path, monkeypatch):
    """23 Nov 14:39 EMA pullback SELL (+30.0), 24 Nov 08:55 breakout BUY (+50.0), slow grind +20s: no opposing STP zone at
    or through the entry."""
    st = state([opp("0900-22", "SELL", "13125", "13132", status="WAITING")])
    S, e, *_ = build(tmp_path, st, monkeypatch)
    offer(e, [idea("EMA pullback", "sell", "13100.0"), idea("breakout", "buy", "13100.0"), idea("slow grind", "buy", "13100.0")])
    assert results(S) == ["opened", "opened", "opened"]
