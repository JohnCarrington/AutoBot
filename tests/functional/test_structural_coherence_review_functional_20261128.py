"""Independent review of 62bbe5d (28 Nov 2026), items R1 to R4, functional: through the real Trading._place in paper mode
(TRADING off; IG never contacted), with Phase 2's real catch-up reasons, the real STP gate and the real Range strategy
watcher. Evidence: docs/research/phase3_structural_coherence_20261127/implementation/review_20261128/."""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from structure import coherence as sca
from tests.structure.sca_helpers import NOW, candle, disk_store, fresh_store, idea, iso, opp, settings, state

H = NOW.replace(minute=0, second=0) - timedelta(hours=1)
REJ = NOW - timedelta(minutes=20)


def engine(tmp, st, mem, monkeypatch, gate=False, **sw):
    from tests.stp.harness import Alerts, PretendIG
    from trading import engine as eng
    monkeypatch.setattr(eng, "day_directions", lambda *a, **k: None)
    S = settings(tmp, STRUCTURAL_COHERENCE=True, STP_AUTHORISES_ENTRIES=gate, **sw)
    clock = {"t": NOW}
    e = eng.Trading(S, disk_store(tmp, mem), PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"],
                    quote=lambda: (D("13095.0"), D("13096.0")), calendar=[])
    e.sender.start()
    e.ready = True
    holder = {"st": st}
    src = SimpleNamespace(state_at=lambda t=None: holder["st"], version=lambda t=None: None)
    e.runner = SimpleNamespace(stp=src if gate else None, stp_version=lambda: None, peek=lambda p, levels=None: [],
                               step=lambda: [], done=0, week_open=None)
    e.structure_source = src
    e.tracker = SimpleNamespace(history=[], week_open=None, watcher=SimpleNamespace(events=[], setups=[]))
    return S, e, clock, holder


def offer(e, ideas, t=NOW):
    from prices.calendar import floor_5m
    from prices.model import Tick
    e.runner.peek = lambda p, levels=None: list(ideas)
    e._levels = (floor_5m(t), None, None) if e.runner.stp is not None else (floor_5m(t), None)
    e.on_price(Tick(t, D("13096.0"), D("13095.0")))


def journal(S):
    p = Path(S.records.folder) / "GBPUSD" / "paper" / "decisions.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def results(S):
    return [d["result"] for d in journal(S) if d["kind"] == "order"]


def lag_mem(close: str, missing: bool, price: str = "13095", rej_low: str = "13094"):
    from prices.calendar import floor_5m
    mem = fresh_store(price=price, extra=[candle(H, "13096", "13099", "13087", close, tf="1h"),
                                          candle(REJ, "13100", "13100", rej_low, "13100")])
    since = floor_5m(NOW) - timedelta(minutes=30) if missing else floor_5m(NOW)
    if missing:
        del mem.c["5m"][floor_5m(NOW) - timedelta(minutes=15)]
    return mem, {"validated_h1_end": iso(H), "m5_checked_until": iso(since)}


# ---- R1: an agreeing zone break that cannot be verified is a conflict, not alignment -------------------------------

@pytest.mark.parametrize("how", ["missing candle", "unrecognised reason"])
def test_R1_a_buy_at_an_agreeing_zone_with_an_unverifiable_break_against_it_waits(tmp_path, monkeypatch, how):
    mem, tr = lag_mem("13089", missing=(how == "missing candle"))
    st = state([opp("A", "BUY", "13093", "13103")], **tr)
    S, e, *_ = engine(tmp_path, st, mem, monkeypatch)
    if how == "unrecognised reason":
        from stp import authorise as au
        real = au._catch_up
        monkeypatch.setattr(au, "_catch_up", lambda *a, **k: real(*a, **k) + ["a reason Phase 2 might add one day"])
    offer(e, [idea("slow grind", "buy", "13095.0")])
    assert results(S) == [sca.RESULT] and e.sender.trades == {}
    (r,) = [d for d in journal(S) if d["kind"] == sca.REFUSED]
    assert r["unverifiable"] is True and r["findings"][0]["form"] == "d"


def test_R1_the_same_buy_with_no_zone_break_evidence_is_still_aligned_and_opens(tmp_path, monkeypatch):
    mem, tr = lag_mem("13095", missing=True)
    S, e, *_ = engine(tmp_path, state([opp("A", "BUY", "13093", "13103")], **tr), mem, monkeypatch)
    offer(e, [idea("slow grind", "buy", "13095.0")])
    assert results(S) == ["opened"]
    (a,) = [d for d in journal(S) if d["kind"] == sca.ASSESSED]
    assert a["state"] == "S1"


# ---- R3: a broken agreeing opportunity never resolves an opposing barrier ---------------------------------------------

@pytest.mark.parametrize("gate", [False, True])
def test_R3_a_contested_reversal_paired_only_with_a_just_broken_agreeing_zone_waits(tmp_path, monkeypatch, gate):
    """Entry 13091 inside SELL O 13088-13100, 2 pips below BUY A 13093-13103 (NEAR_AHEAD of A); the bounce's rejection
    low 13089 reached both; the 13:00 hour closed at 13089, below A's break 13090 (a complete pending D-20 break)."""
    mem, tr = lag_mem("13089", missing=False, price="13091", rej_low="13089")
    st = state([opp("A", "BUY", "13093", "13103"), opp("O", "SELL", "13088", "13100")], **tr)
    S, e, *_ = engine(tmp_path, st, mem, monkeypatch, gate=gate)
    offer(e, [idea("Bollinger bounce 5m", "buy", "13091.0", rejection=REJ)])
    assert e.sender.trades == {}
    if gate:      # the Phase 2 gate itself refuses first: its catch-up sees A's break
        assert results(S) == ["STP refused"]
    else:
        assert results(S) == [sca.RESULT]
        (r,) = [d for d in journal(S) if d["kind"] == sca.REFUSED]
        assert {f["opportunity"]: f["state"] for f in r["findings"]} == {"O": "S4"}


def test_R3_with_a_healthy_overlapping_agreeing_zone_the_contested_reversal_still_opens(tmp_path, monkeypatch):
    mem, tr = lag_mem("13089", missing=False, price="13091", rej_low="13089")
    st = state([opp("A1", "BUY", "13093", "13103"), opp("A2", "BUY", "13086", "13096", zbc="13080"),
                opp("O", "SELL", "13088", "13100")], **tr)
    S, e, *_ = engine(tmp_path, st, mem, monkeypatch)
    offer(e, [idea("Bollinger bounce 5m", "buy", "13091.0", rejection=REJ)])
    assert results(S) == ["opened"]
    (a,) = [d for d in journal(S) if d["kind"] == sca.ASSESSED]
    assert a["state"] == "S5" and [f["pair"] for f in a["findings"] if f["state"] == "S5"] == ["A2"]


# ---- R2: a five-minute candle missing at the boundary -----------------------------------------------------------------

def test_R2_the_live_check_never_runs_before_the_just_finished_candle_is_stored():
    """At each candle's turn the live prices arrive before IG's finished candle; the live check waits for it
    (StrategyRunner.waiting_for_finished_candle), so no live idea reaches _place while that candle is unpublished. The
    finished-candle path runs only after the candle is stored (Trading.on_candle)."""
    from prices.calendar import MarketHours
    from strategies.replay import StrategyRunner
    from config.settings_loader import load_settings
    s = load_settings()
    r = SimpleNamespace(week=[SimpleNamespace(start=NOW.replace(minute=0, second=0) - timedelta(minutes=5))],
                        hours=MarketHours(s.market_hours))
    forming = NOW.replace(minute=5, second=0)                          # 14:05 forming; 14:00 not stored yet
    assert StrategyRunner.waiting_for_finished_candle(r, forming) is True
    r.week.append(SimpleNamespace(start=NOW.replace(minute=0, second=0)))   # the 14:00 candle stored and taken
    assert StrategyRunner.waiting_for_finished_candle(r, forming) is False


def test_R2_a_genuine_gap_only_the_seconds_before_stps_next_run_differ_from_the_approved_design(tmp_path, monkeypatch):
    """A 5-minute candle IG never sends (the 13:50 candle), the opposing SELL zone BROKEN by STP:
    (1) before STP's next run, the catch-up reports PD-5 for it: S4(d) (deviation V-1);
    (2) after STP's next run (it records the gap on the opportunity): S4(d) through unreconciled(), as the approved
        design requires anyway;
    (3) once Phase 2 reconciles the gap on IG's recovered candle: S6, and a FRESH confirmation trades.
    The refused idea is consumed like any refusal: no queue, retry or reset; the strategies are not touched."""
    from prices.calendar import floor_5m
    gone = floor_5m(NOW) - timedelta(minutes=15)
    mem = fresh_store(price="13108")
    del mem.c["5m"][gone]
    o = opp("O", "SELL", "13093", "13103", status="BROKEN")
    before = state([o], m5_checked_until=iso(gone))
    S, e, clock, holder = engine(tmp_path, before, mem, monkeypatch)
    offer(e, [idea("slow grind", "buy", "13108.0")])
    (r1,) = [d for d in journal(S) if d["kind"] == sca.REFUSED]
    assert any("(PD-5)" in w for w in r1["findings"][0]["unverifiable"])
    gap = [{"from_utc": iso(gone), "to_utc": iso(gone + timedelta(minutes=5)), "status": "open"}]
    holder["st"] = state([opp("O", "SELL", "13093", "13103", status="BROKEN", gaps=gap)], m5_checked_until=iso(floor_5m(NOW)))
    t2 = NOW + timedelta(seconds=5)
    clock["t"] = t2
    offer(e, [idea("EMA pullback", "buy", "13108.0", t=t2)], t=t2)
    r2 = [d for d in journal(S) if d["kind"] == sca.REFUSED][-1]
    assert any("not reconciled" in w for w in r2["findings"][0]["unverifiable"])
    holder["st"] = state([opp("O", "SELL", "13093", "13103", status="BROKEN", gaps=[dict(gap[0], status="reconciled")])],
                         m5_checked_until=iso(floor_5m(NOW)))
    t3 = NOW + timedelta(minutes=5)
    e.store.add(candle(floor_5m(NOW), "13108", "13108", "13108", "13108"))   # the next candle, stored as usual
    clock["t"] = t3
    offer(e, [idea("slow grind", "buy", "13108.0", t=t3)], t=t3)
    assert results(S) == [sca.RESULT, sca.RESULT, "opened"]
    assert [d["state"] for d in journal(S) if d["kind"] == sca.ASSESSED] == ["S6"]


# ---- R4: the Range strategy's rejection evidence ------------------------------------------------------------------------

def range_candidates(candles, band=("13105", "13115", "13095")):
    from prices.indicators import Band
    from rejection.watch import RejectionWatcher
    from strategies.range_trade.strategy import candidates
    import tempfile
    S = settings(Path(tempfile.mkdtemp()))
    w = RejectionWatcher(S, design_only=True)
    out = []
    for c in candles:
        out += candidates(w, w.on_candle(c, Band(c.start, D(band[0]), D(band[1]), D(band[2])), None))
    return out


T0 = NOW.replace(minute=0, second=0) - timedelta(minutes=40)        # 13:20
PIERCE = candle(T0 + timedelta(minutes=5), "13110", "13120", "13109", "13118")       # 13:25: above the upper band 13115
REJECTION = candle(T0 + timedelta(minutes=10), "13118", "13119", "13112", "13113")   # 13:30: red
TRIGGER = candle(T0 + timedelta(minutes=15), "13113", "13114", "13108", "13109")     # 13:35: below the rejection low
CALM = candle(T0, "13110", "13111", "13109", "13110")


def test_R4_a_legitimate_contested_zone_range_reversal_is_S5_and_opens(tmp_path, monkeypatch):
    (c,) = range_candidates([CALM, PIERCE, REJECTION, TRIGGER])
    assert (c.direction, c.entry_price, c.context) == ("sell", D("13112"), {"rejection_candle": "2026-11-27T13:25:00Z"})
    mem = fresh_store(price="13112", extra=[CALM, PIERCE, REJECTION, TRIGGER])
    st = state([opp("A", "SELL", "13114", "13122"), opp("O", "BUY", "13108", "13116")])
    S, e, *_ = engine(tmp_path, st, mem, monkeypatch)
    offer(e, [idea("range trade", "sell", str(c.entry_price), context=c.context)])
    assert results(S) == ["opened"]
    (a,) = [d for d in journal(S) if d["kind"] == sca.ASSESSED]
    assert a["state"] == "S5"


@pytest.mark.parametrize("after", ["no red candle", "cancelled above the rejection high"])
def test_R4_a_pierce_reaching_both_zones_without_the_strategys_rejection_gives_nothing_to_assess(after):
    green = candle(T0 + timedelta(minutes=10), "13118", "13121", "13116", "13120")
    above = candle(T0 + timedelta(minutes=15), "13113", "13121", "13112", "13120")
    seq = [CALM, PIERCE, green, TRIGGER] if after == "no red candle" else [CALM, PIERCE, REJECTION, above]
    assert range_candidates(seq) == []          # the Range strategy never confirms: no idea reaches _place or the SCA


def test_R4_a_valid_range_reversal_whose_rejection_did_not_reach_the_opposing_zone_waits(tmp_path, monkeypatch):
    """Agreeing SELL A 13118-13126 and opposing BUY O 13124-13130 overlap directly; the entry 13112 is beyond O's
    break price 13121 (O ACTIVE); the pierce (high 13120) reached A but not O (13124 - 3 = 13121 > 13120)."""
    (c,) = range_candidates([CALM, PIERCE, REJECTION, TRIGGER])
    mem = fresh_store(price="13112", extra=[CALM, PIERCE, REJECTION, TRIGGER])
    st = state([opp("A", "SELL", "13118", "13126"), opp("O", "BUY", "13124", "13130")])
    S, e, *_ = engine(tmp_path, st, mem, monkeypatch)
    offer(e, [idea("range trade", "sell", str(c.entry_price), context=c.context)])
    assert results(S) == [sca.RESULT]
    (r,) = [d for d in journal(S) if d["kind"] == sca.REFUSED]
    assert {f["opportunity"]: (f["state"], f["form"]) for f in r["findings"]} == {"O": ("S4", "b")}


def test_R4_the_range_rejection_candle_and_the_pierce_can_differ_which_is_the_open_design_question(tmp_path):
    """Recorded for the owner's decision (review_20261128/REVIEW_FINDINGS.md R4): here the pierce (13:25, high 13120)
    reached the opposing BUY zone 13122.5-13127 within NEAR, while the strategy's red rejection candle (13:30, high
    13119) did not. Under the approved convention (the setup's pierce candle, as for the 5-minute bounce and level
    reversal and as STP's gate reads it) the pair resolves: S5."""
    from structure.coherence import rejection_candle
    from planner.zones import interacts
    S = settings(tmp_path)
    mem = fresh_store(price="13112", extra=[CALM, PIERCE, REJECTION, TRIGGER])
    lo, hi = D("13122.5"), D("13127")
    assert interacts(S, PIERCE, lo, hi, from_below=True) and not interacts(S, REJECTION, lo, hi, from_below=True)
    (c,) = range_candidates([CALM, PIERCE, REJECTION, TRIGGER])
    assert rejection_candle(mem, SimpleNamespace(context=c.context)).start == PIERCE.start
