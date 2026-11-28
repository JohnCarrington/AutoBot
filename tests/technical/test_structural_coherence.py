"""Phase 3 technical tests of the structural coherence assessment (structure/coherence.py; owner's approval of 28
November 2026; test specification docs/research/phase3_structural_coherence_20261127/07_TEST_SPECIFICATION.md, rev 2,
TS-01 to TS-33; TS-21 belongs to the room rule, which D-7 excludes). Synthetic opportunities on the real settings;
the zones and prices of the named real cases are used where the specification names them. IG is never contacted."""

from __future__ import annotations

import itertools
import json
from datetime import timedelta
from decimal import Decimal as D

import pytest

from structure import coherence as sca
from tests.structure.sca_helpers import (NOW, candle, findings, fresh_store, idea, iso, opp, settings, state)

SELL_1800 = ("13115.1", "13123.9")          # 25 Nov SELL 1800-35, zone break 13126.9


@pytest.fixture
def S(tmp_path):
    return settings(tmp_path)


def run(S, st, i, store=None, **kw):
    return sca.assess(S, store or fresh_store(), i, st, NOW, **kw)


# ---- TS-01 / TS-02: overlap and position --------------------------------------------------------------------------

def test_TS01_overlap_is_strict_and_an_edge_only_contact_is_not_an_overlap():
    a, b, c = (D("13093"), D("13103")), (D("13103"), D("13113")), (D("13093"), D("13103"))
    assert not sca.overlaps(a, b) and not sca.overlaps(b, a)
    assert sca.overlaps(a, c) and sca.overlaps((D("13093"), D("13104")), b)


def test_TS02_position_uses_each_opportunitys_own_zone_break_price_and_stps_near(S, tmp_path):
    z = (D(SELL_1800[0]), D(SELL_1800[1]))
    assert sca.position(S, True, D("13126.9"), z, D("13126.9")) == sca.PAST
    assert sca.position(S, True, D("13126.8"), z, D("13126.9")) == sca.AT
    assert sca.position(S, True, D("13123.9"), z, D("13126.9")) == sca.AT
    assert sca.position(S, True, D("13112.1"), z, D("13126.9")) == sca.NEAR_AHEAD      # 3.0 below: within NEAR
    assert sca.position(S, True, D("13112.0"), z, D("13126.9")) == sca.AHEAD
    # STP's own break price decides, never NEAR: STP publishing 13128.9 (break_beyond_pips 5) moves PAST with it
    assert sca.position(S, True, D("13126.9"), z, D("13128.9")) == sca.AT
    # without a published break price, STP's own setting (planner.break_beyond_pips) and nothing else
    S5 = settings(tmp_path / "five")
    S5.planner.break_beyond_pips = 5
    assert sca.position(S, True, D("13126.9"), z, None) == sca.PAST
    assert sca.position(S5, True, D("13126.9"), z, None) == sca.AT
    # the mirror image for a SELL against a BUY zone
    assert sca.position(S, False, D("13090.0"), (D("13093"), D("13103")), D("13090.0")) == sca.PAST
    assert sca.position(S, False, D("13090.1"), (D("13093"), D("13103")), D("13090.0")) == sca.AT


# ---- TS-03 to TS-10: the seven states ------------------------------------------------------------------------------

def test_TS03_S4a_at_an_unbroken_opposing_opportunity(S):
    """25 Nov 18:02 slow grind BUY 13119.0 inside SELL 1800-35 (WAITING)."""
    a = run(S, state([opp("1800-35", "SELL", *SELL_1800, status="WAITING")]), idea("slow grind", "buy", "13119.0"))
    assert (a.state, a.verdict) == (sca.S4, sca.WATCH_AND_WAIT) and findings(a) == {"1800-35": ("S4", "a")}


def test_TS04_S4b_past_an_active_opposing_opportunity_without_a_break_and_S6_once_stp_broke_it(S):
    """25 Nov 18:45 slow grind BUY 13127.1, past SELL 1800-35's break price 13126.9."""
    i = idea("slow grind", "buy", "13127.1")
    a = run(S, state([opp("1800-35", "SELL", *SELL_1800, status="ACTIVE")]), i)
    assert a.refused and findings(a) == {"1800-35": ("S4", "b")}
    b = run(S, state([opp("1800-35", "SELL", *SELL_1800, status="BROKEN")]), i)
    assert (b.state, b.verdict) == (sca.S6, sca.PERMIT)
    # B-2: an untouched WAITING opportunity the entry is past is no barrier
    c = run(S, state([opp("1800-35", "SELL", *SELL_1800, status="WAITING")]), i)
    assert (c.state, c.verdict) == (sca.S2, sca.PERMIT)


def test_TS05_S4c_against_a_live_break_of_an_agreeing_opportunity(S):
    """26 Nov 11:55 slow grind SELL in 13093-103 while SELL 0400-38 is BROKEN up."""
    a = run(S, state([opp("0400-38", "SELL", "13093", "13103", status="BROKEN")]), idea("slow grind", "sell", "13098.0"))
    assert a.refused and findings(a) == {"0400-38": ("S4", "c")}


def test_TS06_S5_the_contested_pair_for_the_reversal_family_only(S):
    """26 Nov 06:01 bounce 5m BUY: BUY 0000-37 and SELL 0400-38 on the same zone, both ACTIVE; the rejection candle
    reached both."""
    rej = NOW - timedelta(minutes=20)
    store = fresh_store(extra=[candle(rej, "13099", "13100", "13094", "13098")])
    st = state([opp("0000-37", "BUY", "13093", "13103"), opp("0400-38", "SELL", "13093", "13103")])
    a = run(S, st, idea("Bollinger bounce 5m", "buy", "13099.0", rejection=rej), store)
    assert (a.state, a.verdict) == (sca.S5, sca.PERMIT)
    assert findings(a) == {"0400-38": ("S5", None), "0000-37": ("S1", None)}
    assert [f.pair for f in a.findings if f.state == sca.S5] == ["0000-37"]
    # the same idea from a continuation strategy: no S5
    b = run(S, st, idea("slow grind", "buy", "13099.0", rejection=rej), store)
    assert b.refused and findings(b)["0400-38"] == ("S4", "a")
    # a rejection candle that did not reach the zone
    far = NOW - timedelta(minutes=40)
    store.add(candle(far, "13120", "13125", "13115", "13118"))
    c = run(S, st, idea("Bollinger bounce 5m", "buy", "13099.0", rejection=far), store)
    assert c.refused and findings(c)["0400-38"] == ("S4", "a")
    # no rejection candle at all
    d = run(S, st, idea("Bollinger bounce 5m", "buy", "13099.0"), store)
    assert d.refused


def test_TS07_S6_the_opposing_opportunitys_own_break(S):
    """26 Nov 11:40 bounce 5m BUY (+14.0): SELL 0400-38 BROKEN up; BUY 0000-37 live."""
    st = state([opp("0000-37", "BUY", "13093", "13103"), opp("0400-38", "SELL", "13093", "13103", status="BROKEN")])
    a = run(S, st, idea("Bollinger bounce 5m", "buy", "13100.6"))
    assert (a.state, a.verdict) == (sca.S6, sca.PERMIT)
    assert findings(a) == {"0400-38": ("S6", None), "0000-37": ("S1", None)}


def test_TS08_S7_is_naming_only(S):
    """27 Nov 10:00 breakout BUY past the ended SELL 13093-103 whose break was held; a live agreeing BUY at the entry."""
    held = [{"id": "0400-38", "trade": "SELL", "zone": (D("13093"), D("13103")), "ended_utc": "2026-11-26T16:00:00Z"}]
    st = state([opp("0300-56", "BUY", "13105", "13112", created="2026-11-27T03:00:03Z")])
    a = run(S, st, idea("breakout", "buy", "13108.0"), held=held)
    assert (a.state, a.verdict) == (sca.S7, sca.PERMIT)
    b = run(S, st, idea("breakout", "buy", "13108.0"), held=[])
    assert (b.state, b.verdict) == (sca.S1, sca.PERMIT)
    # a newer live opportunity on an overlapping zone: the held break no longer names the place
    st2 = state([opp("0100-51", "SELL", "13093", "13103", status="WAITING", created="2026-11-27T01:00:03Z")])
    c = run(S, st2, idea("breakout", "buy", "13108.0"), held=held)
    assert sca.S7 not in {f.state for f in c.findings}


def test_TS09_S3_approaching_is_recorded_and_permitted(S):
    """26 Nov 12:51 bounce 5m SELL 13104.6 with a live BUY zone 2.6 pips below (D-8: record only)."""
    a = run(S, state([opp("1100-41", "BUY", "13095", "13102")]), idea("Bollinger bounce 5m", "sell", "13104.6"))
    assert (a.state, a.verdict) == (sca.S3, sca.PERMIT)


def test_TS10_S2_neutral_and_the_61_4_pip_sweep(S):
    """25 Nov 15:05:01 session sweep BUY 13061.8 (+61.4): no live STP opportunity in a conflicting position."""
    a = run(S, state([]), idea("session sweep", "buy", "13061.8"))
    assert (a.state, a.verdict) == (sca.S2, sca.PERMIT) and a.unknown is None
    # an opposing zone well ahead does not matter (room is not this rule's question: D-7)
    b = run(S, state([opp("1200-29", "SELL", "13075", "13085", status="WAITING")]), idea("session sweep", "buy", "13061.8"))
    assert (b.state, b.verdict) == (sca.S2, sca.PERMIT)


# ---- TS-11 / TS-12: the tracker's lag and the publication race ------------------------------------------------------

def _lag_store(close: str):
    h = NOW.replace(minute=0, second=0) - timedelta(hours=1)          # the 13:00 hour, finished at 14:00
    return fresh_store(price="13127", extra=[candle(h, "13120", "13129", "13118", close, tf="1h")]), h


def test_TS11_a_pending_D20_break_on_complete_data_is_S6_through_stps_own_catch_up(S):
    from prices.calendar import floor_5m
    store, h = _lag_store("13127.5")
    st = state([opp("1800-35", "SELL", *SELL_1800)], validated_h1_end=iso(h), m5_checked_until=iso(floor_5m(NOW)))
    a = run(S, st, idea("slow grind", "buy", "13127.1"), store)
    assert (a.state, a.verdict) == (sca.S6, sca.PERMIT)
    store2, _ = _lag_store("13125.0")                               # the close came back inside: no break
    b = run(S, st, idea("slow grind", "buy", "13127.1"), store2)
    assert b.refused and findings(b) == {"1800-35": ("S4", "b")}


def test_TS12_the_state_is_stps_file_as_it_stood_at_the_order_time_both_orderings(tmp_path):
    from stp.source import ReplaySource
    from tests.structure.sca_helpers import Store
    S = settings(tmp_path)
    base = state([], now=NOW.replace(minute=0, second=3) + timedelta(minutes=1))
    base["written_utc"] = "2026-11-27T13:55:03Z"
    new = state([opp("1300-58", "BUY", "13121.3", "13130.3", created="2026-11-27T14:00:03Z")])
    new["written_utc"] = "2026-11-27T14:00:05Z"
    src = ReplaySource([base, new])
    i = idea("slow grind", "sell", "13125.0")
    early = NOW.replace(minute=0, second=4)
    late = NOW.replace(minute=0, second=12)
    store = fresh_store(now=late)
    a = sca.assess(S, store, i, src.state_at(early), early)
    b = sca.assess(S, store, i, src.state_at(late), late)
    assert (a.state, a.written_utc) == (sca.S2, "2026-11-27T13:55:03Z")
    assert (b.state, b.written_utc) == (sca.S4, "2026-11-27T14:00:05Z")


# ---- TS-13 / TS-14: unavailable is not neutral; Phase 2 membership --------------------------------------------------

@pytest.mark.parametrize("case", ["missing", "unreadable", "old", "not current", "stale tick", "stale candles"])
def test_TS13_unknown_is_never_S2_and_is_permitted(S, case):
    from types import SimpleNamespace
    st, tick, store = state([opp("1800-35", "SELL", *SELL_1800)]), None, fresh_store()
    if case == "missing":
        st = None
    elif case == "unreadable":
        st = {"written_utc": iso(NOW)}
    elif case == "old":
        st["written_utc"] = iso(NOW - timedelta(minutes=11))
    elif case == "not current":
        st["current"] = False
    elif case == "stale tick":
        tick = SimpleNamespace(time=NOW - timedelta(minutes=11), buy=D("13120"), sell=D("13119"))
    elif case == "stale candles":
        store = fresh_store(now=NOW - timedelta(minutes=30))
    a = sca.assess(S, store, idea("slow grind", "buy", "13119.0"), st, NOW, tick=tick)
    assert (a.state, a.verdict) == (sca.UNKNOWN, sca.PERMIT) and a.unknown
    assert a.record()["state"] == "UNKNOWN" and a.record()["state_name"] == "structure unknown"
    assert a.step().startswith("structure: unknown (STP unavailable: ") and a.step().endswith(", permitted")


def test_TS14_an_ended_lineage_member_is_not_a_barrier(S):
    st = state([opp("1800-35", "SELL", *SELL_1800, status="COMPLETED")],
               lineages={"1800-35": {"members": [], "destination_case": "after_trade"}})
    a = run(S, st, idea("slow grind", "buy", "13119.0"))
    assert (a.state, a.verdict) == (sca.S2, sca.PERMIT)


# ---- TS-19 / TS-20: the rejection candle always; read only ----------------------------------------------------------

def test_TS19_reversal_strategies_carry_their_rejection_candle_with_stp_authorisation_off(tmp_path):
    import inspect
    from strategies import replay
    from strategies.range_trade import strategy as rt
    src = inspect.getsource(replay.StrategyRunner)
    assert src.count("bounce_5m_candidates(watcher, events, True)") == 1
    assert src.count("bounce_5m_candidates(self.watcher, events, True)") == 1
    lr = inspect.getsource(__import__("strategies.level_reversal.strategy", fromlist=["x"]).LevelReversal)
    assert '| {"rejection_candle": st.pierce.start.strftime("%Y-%m-%dT%H:%M:%SZ")})' in lr
    assert '"rejection_candle": st.pierce.start' in inspect.getsource(rt.from_rejection)
    # the other reversal strategies already carry it (strategies/common.py signal_context)
    for m in ("bollinger_bounce", "session_sweep", "new_york_open_reversal"):
        assert "signal_context(" in inspect.getsource(__import__(f"strategies.{m}.strategy", fromlist=["x"]))


def test_TS20_the_sca_is_read_only_and_the_planner_never_imports_it(S, tmp_path):
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2]
    for p in list((root / "planner").rglob("*.py")) + list((root / "stp").rglob("*.py")):
        assert "structure" not in [l.split()[1].split(".")[0] for l in p.read_text().splitlines()
                                   if l.startswith(("import ", "from "))], p
    text = (root / "structure" / "coherence.py").read_text()
    for w in ("write_text", "write_bytes", ".open(\"w", ".open(\"a", "mkdir", "unlink", "replace("):
        assert w not in text, w
    before = sorted(str(p) for p in tmp_path.rglob("*"))
    run(S, state([opp("1800-35", "SELL", *SELL_1800)]), idea("slow grind", "buy", "13119.0"))
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before


# ---- TS-22 to TS-27: R3, no resolution from unreconciled or incomplete evidence -------------------------------------

GAP_OPEN = [{"from_utc": "2026-11-27T12:00:00Z", "to_utc": "2026-11-27T12:10:00Z", "status": "open"}]
GAP_DONE = [{"from_utc": "2026-11-27T12:00:00Z", "to_utc": "2026-11-27T12:10:00Z", "status": "reconciled"}]
GAP_REVIEW = [{"from_utc": "2026-11-27T12:00:00Z", "to_utc": "2026-11-27T12:10:00Z", "status": "review"}]


def test_TS22_no_S6_from_a_broken_opportunity_with_an_open_gap(S):
    i = idea("Bollinger bounce 5m", "buy", "13100.6")
    a = run(S, state([opp("0400-38", "SELL", "13093", "13103", status="BROKEN", gaps=GAP_OPEN)]), i)
    assert a.refused and a.unverifiable and findings(a) == {"0400-38": ("S4", "d")}
    assert "STP data gap 2026-11-27T12:00:00Z to 2026-11-27T12:10:00Z not reconciled" in a.findings[0].unverifiable
    b = run(S, state([opp("0400-38", "SELL", "13093", "13103", status="BROKEN", gaps=GAP_DONE)]), i)
    assert (b.state, b.verdict) == (sca.S6, sca.PERMIT)


def test_TS23_no_pending_break_while_a_five_minute_candle_is_missing(S):
    from prices.calendar import floor_5m
    store, h = _lag_store("13127.5")
    st = state([opp("1800-35", "SELL", *SELL_1800)], validated_h1_end=iso(h),
               m5_checked_until=iso(floor_5m(NOW) - timedelta(minutes=30)))
    gone = floor_5m(NOW) - timedelta(minutes=15)
    del store.c["5m"][gone]
    a = run(S, st, idea("slow grind", "buy", "13127.1"), store)
    assert a.refused and findings(a) == {"1800-35": ("S4", "d")}
    assert any("is not stored yet" in w and "(PD-5)" in w for w in a.findings[0].unverifiable)
    store.add(candle(gone, "13127", "13127", "13127", "13127"))
    b = run(S, st, idea("slow grind", "buy", "13127.1"), store)
    assert (b.state, b.verdict) == (sca.S6, sca.PERMIT)


@pytest.mark.parametrize("field", ["uncertain", "review_hours"])
def test_TS24_lineage_uncertainty_blocks_every_resolution(S, field):
    lin = {"L": {"tests": {field: ["2026-11-27T12:00:00Z"]}}}
    rej = NOW - timedelta(minutes=20)
    store = fresh_store(extra=[candle(rej, "13099", "13100", "13094", "13098")])
    broken = state([opp("0400-38", "SELL", "13093", "13103", status="BROKEN", lineage="L")], lineages=lin)
    assert findings(run(S, broken, idea("Bollinger bounce 5m", "buy", "13100.6"), store)) == {"0400-38": ("S4", "d")}
    pair = state([opp("0000-37", "BUY", "13093", "13103"), opp("0400-38", "SELL", "13093", "13103", lineage="L")],
                 lineages=lin)
    a = run(S, pair, idea("Bollinger bounce 5m", "buy", "13099.0", rejection=rej), store)
    assert a.refused and findings(a)["0400-38"] == ("S4", "d")


def test_TS25_no_S5_with_an_unreconciled_agreeing_member(S):
    rej = NOW - timedelta(minutes=20)
    store = fresh_store(extra=[candle(rej, "13099", "13100", "13094", "13098")])
    i = idea("Bollinger bounce 5m", "buy", "13099.0", rejection=rej)
    a = run(S, state([opp("0000-37", "BUY", "13093", "13103", gaps=GAP_OPEN), opp("0400-38", "SELL", "13093", "13103")]),
            i, store)
    assert a.refused and findings(a)["0400-38"] == ("S4", "d")
    b = run(S, state([opp("0000-37", "BUY", "13093", "13103", gaps=GAP_DONE), opp("0400-38", "SELL", "13093", "13103")]),
            i, store)
    assert (b.state, b.verdict) == (sca.S5, sca.PERMIT)


def test_TS26_reconciled_resumes_review_holds_and_an_ended_opportunity_stays_ended(S):
    i = idea("Bollinger bounce 5m", "buy", "13100.6")
    for gaps, want in ((GAP_DONE, sca.S6), (GAP_REVIEW, sca.S4)):
        assert run(S, state([opp("0400-38", "SELL", "13093", "13103", status="BROKEN", gaps=gaps)]), i).state == want
    ended = run(S, state([opp("0400-38", "SELL", "13093", "13103", status="INVALIDATED", gaps=GAP_OPEN)]), i)
    assert (ended.state, ended.verdict) == (sca.S2, sca.PERMIT)        # never reopened, never a barrier


def test_TS27_the_adapter_is_pinned_to_phase_2s_exact_reasons_and_nothing_else_resolves(S, monkeypatch):
    """The reason lines come from the real stp.authorise._catch_up (695cfed), not from copies."""
    from types import SimpleNamespace
    from prices.calendar import floor_5m
    from stp import authorise as au
    store, h = _lag_store("13127.5")
    h4 = NOW.replace(hour=8, minute=0, second=0)
    store.add(candle(h4, "13100", "13135", "13099", "13134", tf="4h"))
    o = opp("1800-35", "SELL", *SELL_1800)
    o["invalidation"]["structure_break_close"] = "13130.0"
    o["destinations"]["primary"]["zone"] = {"low": "13126", "high": "13128"}     # reached by the stored candles
    o["destinations"]["primary"]["price"] = "13127"
    o["created_utc"] = "2026-11-27T09:00:03Z"
    gone = floor_5m(NOW) - timedelta(minutes=15)
    del store.c["5m"][gone]
    st = state([o], validated_h1_end=iso(h), m5_checked_until=iso(floor_5m(NOW) - timedelta(minutes=30)),
               h4_checked_until=iso(h4))
    lines = au._catch_up(S, store, st, o, NOW, None, None)
    cu = sca.catch_up_reasons(lines)
    assert len(cu.zone_break) == 1 and len(cu.missing) == 1 and len(cu.known) == 2 and cu.unrecognised == [], lines
    assert not cu.complete_break                        # a zone break with a PD-5 line is no resolution
    # any change of Phase 2's wording is unrecognised and never resolves
    for w in cu.zone_break + cu.missing:
        bent = sca.catch_up_reasons([w.replace("after the tracker's", "after its")])
        assert bent.unrecognised and not bent.complete_break
    odd = sca.catch_up_reasons(cu.zone_break + ["the zone is fine now, trust me"])
    assert not odd.complete_break and odd.incomplete
    # with an unrecognised line the pending break is no resolution: S4(d)
    monkeypatch.setattr(au, "_catch_up", lambda *a, **k: cu.zone_break + ["something new from Phase 2"])
    st2 = state([opp("1800-35", "SELL", *SELL_1800)])
    a = sca.assess(S, fresh_store(), idea("slow grind", "buy", "13127.1"), st2, NOW)
    assert a.refused and findings(a) == {"1800-35": ("S4", "d")}
    # the module calls Phase 2's own functions: patched to say nothing, there is no pending break
    monkeypatch.setattr(au, "_catch_up", lambda *a, **k: [])
    store3, h3 = _lag_store("13127.5")
    st3 = state([opp("1800-35", "SELL", *SELL_1800)], validated_h1_end=iso(h3), m5_checked_until=iso(floor_5m(NOW)))
    assert sca.assess(S, store3, idea("slow grind", "buy", "13127.1"), st3, NOW).refused
    # it reads no hourly or 4-hour candle itself
    seen = []

    class Spy:
        def __init__(self, base):
            self.base = base

        def read_range(self, tf, a, b):
            seen.append(tf)
            return self.base.read_range(tf, a, b)

        def __getattr__(self, n):
            return getattr(self.base, n)
    sca.assess(S, Spy(store3), idea("slow grind", "buy", "13127.1"), st3, NOW)
    assert set(seen) <= {"5m"}
    text = (__import__("pathlib").Path(sca.__file__)).read_text()
    assert '"1h"' not in text and '"4h"' not in text


# ---- TS-30 to TS-33: one availability test; order independence; ended opportunities; break price at decision time --

@pytest.mark.parametrize("case", ["missing", "unreadable", "old", "not current", "not fresh", "stale tick", "fine"])
def test_TS30_unavailable_for_the_sca_exactly_when_the_gate_refuses_at_steps_1_and_2(S, case):
    from types import SimpleNamespace
    from stp.authorise import authorise
    st, tick = state([]), None
    if case == "missing":
        st = None
    elif case == "unreadable":
        st = {"opportunities": "x", "written_utc": iso(NOW)}
    elif case == "old":
        st["written_utc"] = iso(NOW - timedelta(minutes=12))
    elif case == "not current":
        st["current"], st["not_current_reasons"] = False, ["no re-plan at the latest hourly candle"]
    elif case == "not fresh":
        st["current"], st["data_fresh"] = None, False
    elif case == "stale tick":
        tick = SimpleNamespace(time=NOW - timedelta(minutes=11), buy=D("13101"), sell=D("13100"))
    store = fresh_store()
    i = idea("Bollinger bounce 5m", "buy", "13100")                          # no rejection candle: refused at step 3
    v = authorise(S, store, i, NOW, SimpleNamespace(state_at=lambda t=None: st), None, tick)
    gate_steps_1_2 = v.reasons[0] if v.reasons and not v.reasons[0].startswith("no rejection candle") else None
    assert sca.unavailable(S, store, st, NOW, tick) == gate_steps_1_2


def test_TS31_the_verdict_does_not_depend_on_the_order_of_the_opportunities(S):
    rej = NOW - timedelta(minutes=20)
    store = fresh_store(extra=[candle(rej, "13113", "13119", "13112", "13113")])
    cases = [
        ([opp("0000-37", "BUY", "13093", "13103"), opp("1000-39", "BUY", "13093", "13103"),
          opp("1100-41", "BUY", "13095", "13102"), opp("0400-38", "SELL", "13093", "13103", status="BROKEN")],
         idea("breakout", "sell", "13098.0")),
        ([opp("1305-58", "BUY", "13121.3", "13130.3", status="BROKEN"), opp("1500-59", "SELL", "13108.5", "13119.1"),
          opp("1500-60", "BUY", "13108.5", "13119.1")], idea("Bollinger bounce 5m", "sell", "13112.0", rejection=rej)),
    ]
    for opps, i in cases:
        seen = set()
        for perm in itertools.permutations(opps):
            a = run(S, state(list(perm)), i, store)
            seen.add((a.state, a.verdict, json.dumps(sorted(findings(a).items()))))
        assert len(seen) == 1, seen


@pytest.mark.parametrize("ago", [timedelta(minutes=1), timedelta(days=3)])
def test_TS32_an_ended_opportunity_is_never_a_barrier_whatever_its_age(S, ago):
    held = [{"id": "0400-38", "trade": "SELL", "zone": (D("13093"), D("13103")), "ended_utc": iso(NOW - ago)}]
    st = state([opp("0400-38", "SELL", "13093", "13103", status="INVALIDATED")])
    for entry in ("13098.0", "13110.0"):
        a = run(S, st, idea("slow grind", "buy", entry), held=held)
        assert a.verdict == sca.PERMIT and sca.S4 not in {f.state for f in a.findings}
        assert a.state == sca.S7


def test_TS33_the_break_price_is_read_at_decision_time(S):
    i = idea("slow grind", "buy", "13127.1")
    o = opp("1800-35", "SELL", *SELL_1800)
    assert findings(run(S, state([o]), i)) == {"1800-35": ("S4", "b")}
    o2 = opp("1800-35", "SELL", "13118.0", "13126.0")           # a "changed" re-plan moved the zone and its break
    assert o2["invalidation"]["zone_break_close"] == "13129.0"
    assert findings(run(S, state([o2]), i)) == {"1800-35": ("S4", "a")}


# ---- the held-break reader (S7's source): STP's journal, read only and incrementally --------------------------------

def test_held_breaks_reads_stps_journal_incrementally_and_only_up_to_now(tmp_path):
    S = settings(tmp_path)
    p = tmp_path / "planner" / "GBPUSD" / "recommendations.jsonl"
    p.parent.mkdir(parents=True)
    rows = [{"time_utc": "2026-11-26T04:00:03Z", "event": "created", "id": "0400-38",
             "plan": {"trade": "SELL", "zone": {"low": "13093", "high": "13103"}}},
            {"time_utc": "2026-11-26T16:00:00Z", "event": "invalidated", "id": "0400-38",
             "why": "confirmed break held: no hourly close back below 13103 within 3 candles of the break"}]
    p.write_text("".join(json.dumps(r) + "\n" for r in rows[:1]))
    h = sca.HeldBreaks(S)
    assert h.at(NOW) == []
    with p.open("a") as f:
        f.write(json.dumps(rows[1]) + "\n" + '{"time_utc": "2026-11-27T')         # a torn last line is not read
    got = h.at(NOW)
    assert got == [{"id": "0400-38", "trade": "SELL", "zone": (D("13093"), D("13103")), "ended_utc": "2026-11-26T16:00:00Z"}]
    assert h.at(NOW.replace(day=26, hour=15)) == []


def test_a_failed_break_puts_the_zone_back_under_watch_and_wait(S):
    """STP's failed-breakout rule (a close back inside within 3 hourly candles) returns the opportunity from BROKEN to
    ACTIVE: the continuation through it is unresolved again (03_ARCHITECTURE 3.3, "failed breakout")."""
    i = idea("slow grind", "buy", "13127.1")
    o = opp("0200-53", "SELL", "13108.5", "13119.1", status="BROKEN")
    assert run(S, state([o]), idea("slow grind", "buy", "13125.0")).state == sca.S6
    o["status"] = "ACTIVE"                       # 27 Nov 04:00: failed breakout, back in Watch & Wait
    a = run(S, state([o]), idea("slow grind", "buy", "13125.0"))
    assert a.refused and findings(a) == {"0200-53": ("S4", "b")}
    assert run(S, state([o]), i).refused
