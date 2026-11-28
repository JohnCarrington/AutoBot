"""Independent review of 62bbe5d, items R1 and R3 (technical; the reasons come from Phase 2's real stp.authorise._catch_up
on constructed candles, except where an unrecognised reason is needed). R1: an agreeing opportunity whose catch-up
reports a zone break against the trade on incomplete evidence must not be read as alignment (D-14). R3: an agreeing
opportunity that STP's own rule has broken against the trade (status BROKEN, or a complete pending D-20 break) must
never resolve an opposing barrier (S5), whatever the entry's position against it."""

from __future__ import annotations

from datetime import timedelta

import pytest

from structure import coherence as sca
from tests.structure.sca_helpers import NOW, candle, findings, fresh_store, idea, iso, opp, settings, state

H = NOW.replace(minute=0, second=0) - timedelta(hours=1)        # the 13:00 hour, finished at 14:00, after the re-plan
REJ = NOW - timedelta(minutes=20)


@pytest.fixture
def S(tmp_path):
    return settings(tmp_path)


def lag(close: str, missing: bool = False, price: str = "13095", rej_low: str = "13094", rej_high: str = "13100"):
    """A store with the 13:00 hourly candle closing at `close` after the tracker's last re-plan; `missing`: one finished
    5-minute candle after the tracker's last step not stored (PD-5). Returns (store, the state's tracker fields)."""
    from prices.calendar import floor_5m
    store = fresh_store(price=price, extra=[candle(H, "13096", "13099", "13087", close, tf="1h"),
                                            candle(REJ, rej_high, rej_high, rej_low, rej_high)])
    since = floor_5m(NOW) - timedelta(minutes=30) if missing else floor_5m(NOW)
    if missing:
        del store.c["5m"][floor_5m(NOW) - timedelta(minutes=15)]
    return store, {"validated_h1_end": iso(H), "m5_checked_until": iso(since)}


def reasons(S, store, st, o):
    from stp.authorise import _catch_up
    return sca.catch_up_reasons(_catch_up(S, store, st, o, NOW, None, None))


# ---- R1 ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("entry,pos", [("13095.0", "AT"), ("13104.0", "AT"), ("13107.0", "PAST")])
def test_R1_an_agreeing_zone_break_on_a_missing_candle_is_an_unverifiable_conflict_not_alignment(S, entry, pos):
    """BUY 13093-103 ACTIVE (zone break 13090); the 13:00 hour closed at 13089 (a D-20 break against a BUY) after the
    tracker's last re-plan, and a finished 5-minute candle is not stored: S4(d), never S1."""
    store, tr = lag("13089", missing=True, price=entry)
    o = opp("A", "BUY", "13093", "13103")
    st = state([o], **tr)
    cu = reasons(S, store, st, o)
    assert cu.zone_break and cu.missing and not cu.complete_break           # the real Phase 2 reasons
    a = sca.assess(S, store, idea("slow grind", "buy", entry), st, NOW)
    assert sca.position(S, True, sca._d(entry), (sca._d("13093"), sca._d("13103")), None) == pos
    assert a.refused and a.unverifiable and findings(a) == {"A": ("S4", "d")}
    assert any("(PD-5)" in w for w in a.findings[0].unverifiable)


def test_R1_an_agreeing_zone_break_with_an_unrecognised_reason_is_an_unverifiable_conflict(S, monkeypatch):
    from stp import authorise as au
    store, tr = lag("13089", missing=False)
    o = opp("A", "BUY", "13093", "13103")
    st = state([o], **tr)
    real = au._catch_up(S, store, st, o, NOW, None, None)
    assert sca.catch_up_reasons(real).complete_break
    monkeypatch.setattr(au, "_catch_up", lambda *a, **k: real + ["a reason Phase 2 might add one day"])
    a = sca.assess(S, store, idea("slow grind", "buy", "13095.0"), st, NOW)
    assert a.refused and findings(a) == {"A": ("S4", "d")}


def test_R1_missing_data_alone_is_no_restriction_on_an_agreeing_opportunity(S):
    """D-14 is not a blanket rule: with a candle missing but no zone-break evidence, an agreeing zone the entry is at
    stays S1 (permit); with a complete break it is S4(c), as before."""
    store, tr = lag("13095", missing=True)
    a = sca.assess(S, store, idea("slow grind", "buy", "13095.0"), state([opp("A", "BUY", "13093", "13103")], **tr), NOW)
    assert (a.state, a.verdict) == (sca.S1, sca.PERMIT)
    store2, tr2 = lag("13089", missing=False)
    b = sca.assess(S, store2, idea("slow grind", "buy", "13095.0"), state([opp("A", "BUY", "13093", "13103")], **tr2), NOW)
    assert b.refused and findings(b) == {"A": ("S4", "c")}


def test_R1_an_agreeing_zone_ahead_of_the_entry_is_never_a_conflict_whatever_its_evidence(S):
    store, tr = lag("13089", missing=True, price="13085")
    a = sca.assess(S, store, idea("slow grind", "buy", "13085.0"), state([opp("A", "BUY", "13093", "13103")], **tr), NOW)
    assert (a.state, a.verdict) == (sca.S2, sca.PERMIT)


# ---- R3 ---------------------------------------------------------------------------------------------------------------

def _contested(entry: str, a_zone=("13093", "13103"), o_zone=("13088", "13100"), extra=()):
    return [opp("A", "BUY", *a_zone), opp("O", "SELL", *o_zone)] + list(extra)


@pytest.mark.parametrize("entry,a_pos", [("13095.0", "AT"), ("13107.0", "PAST"), ("13091.0", "NEAR_AHEAD")])
def test_R3_an_agreeing_opportunity_broken_by_a_complete_pending_break_never_resolves_an_opposing_barrier(S, entry, a_pos):
    """Opposing SELL O and agreeing BUY A overlap directly; the bounce's rejection candle (low 13094 / 13089) reached
    both; the 13:00 hour closed at 13089, below A's zone break 13090: STP's own D-20 has broken A against the BUY (the
    tracker has not yet run). Whatever the entry's position against A, O must stay unresolved."""
    rej_low = "13089" if a_pos == "NEAR_AHEAD" else "13094"
    store, tr = lag("13089", price=entry, rej_low=rej_low)
    o_zone = ("13088", "13100") if a_pos != "PAST" else ("13093", "13103")
    st = state(_contested(entry, o_zone=o_zone), **tr)
    assert sca.position(S, True, sca._d(entry), (sca._d("13093"), sca._d("13103")), None) == a_pos
    a = sca.assess(S, store, idea("Bollinger bounce 5m", "buy", entry, rejection=REJ), st, NOW)
    assert a.refused, (entry, a.why)
    f = findings(a)
    assert f["O"][0] == sca.S4 and not [x for x in a.findings if x.state == sca.S5]


def test_R3_a_broken_status_agreeing_opportunity_never_pairs(S):
    store, tr = lag("13095", rej_low="13089", price="13091.0")
    st = state([opp("A", "BUY", "13093", "13103", status="BROKEN"), opp("O", "SELL", "13088", "13100")], **tr)
    a = sca.assess(S, store, idea("Bollinger bounce 5m", "buy", "13091.0", rejection=REJ), st, NOW)
    assert a.refused and findings(a)["O"] == ("S4", "a")


def test_R3_with_several_opportunities_only_an_unbroken_directly_overlapping_agreeing_one_resolves(S):
    """A1 broken by a pending D-20 close, A2 healthy, both directly overlapping O and reached: S5 through A2 only;
    without A2, S4."""
    store, tr = lag("13089", rej_low="13089", price="13091.0")
    a1 = opp("A1", "BUY", "13093", "13103")
    a2 = opp("A2", "BUY", "13086", "13096", zbc="13080")
    o = opp("O", "SELL", "13088", "13100")
    i = idea("Bollinger bounce 5m", "buy", "13091.0", rejection=REJ)
    a = sca.assess(S, store, i, state([a1, a2, o], **tr), NOW)
    assert (a.state, a.verdict) == (sca.S5, sca.PERMIT) and [x.pair for x in a.findings if x.state == sca.S5] == ["A2"]
    b = sca.assess(S, store, i, state([a1, o], **tr), NOW)
    assert b.refused and findings(b)["O"][0] == sca.S4
