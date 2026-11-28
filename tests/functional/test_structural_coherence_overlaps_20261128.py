"""Phase 3 functional tests FS-15 to FS-21 (07_TEST_SPECIFICATION rev 2, R2 and R3): overlapping and contested zones,
synthetic, because the window had no chained overlap (10_REVIEW_CLARIFICATIONS R2). The settings and the assessment
are real; prices are in pips (GBPUSD here: 1 point per pip), on a round 13100 base so the specification's 99-112 read
as 13099-13112. Every case asserts each opportunity's own finding, the verdict, and that the result does not depend on
the order of the opportunities."""

from __future__ import annotations

import itertools
from datetime import timedelta

import pytest

from structure import coherence as sca
from tests.structure.sca_helpers import NOW, candle, findings, fresh_store, idea, opp, settings, state

REJ = NOW - timedelta(minutes=20)


def P(x: float) -> str:
    return format(13000 + x, ".1f")


@pytest.fixture
def S(tmp_path):
    return settings(tmp_path)


def check(S, opps, i, store, want_state, want_findings):
    seen = set()
    for perm in itertools.permutations(opps):
        a = sca.assess(S, store, i, state(list(perm)), NOW)
        seen.add((a.state, a.verdict, tuple(sorted(findings(a).items()))))
    assert len(seen) == 1, seen
    (got,) = seen
    assert got[0] == want_state and dict(got[2]) == want_findings, got
    return got[1]


def rej_store(low: float, high: float):
    return fresh_store(extra=[candle(REJ, P(high - 1), P(high), P(low), P(high - 1))])


def test_FS15_indirect_overlap_gives_no_pair():
    """BUY reversal at 105, rejection low 99: agreeing A 98-103, opposing O1 100-108, opposing O2 104-112. A overlaps O1,
    O1 overlaps O2, A does not overlap O2: O1 is resolved by its pair with A; O2 is not."""
    import tempfile
    from pathlib import Path
    S = settings(Path(tempfile.mkdtemp()))
    opps = [opp("A", "BUY", P(98), P(103)), opp("O1", "SELL", P(100), P(108)), opp("O2", "SELL", P(104), P(112))]
    v = check(S, opps, idea("Bollinger bounce 5m", "buy", P(105), rejection=REJ), rej_store(99, 106), "S4",
              {"A": ("S1", None), "O1": ("S5", None), "O2": ("S4", "a")})
    assert v == sca.WATCH_AND_WAIT


def test_FS16_a_contested_pair_does_not_clear_an_independent_barrier(S):
    """As FS-15 without O2, plus SELL O3 90-95 ACTIVE with the entry beyond its break price 98."""
    opps = [opp("A", "BUY", P(98), P(103)), opp("O1", "SELL", P(100), P(108)), opp("O3", "SELL", P(90), P(95))]
    v = check(S, opps, idea("Bollinger bounce 5m", "buy", P(105), rejection=REJ), rej_store(99, 106), "S4",
              {"A": ("S1", None), "O1": ("S5", None), "O3": ("S4", "b")})
    assert v == sca.WATCH_AND_WAIT


def test_FS17_edge_only_contact_is_no_pair(S):
    """Agreeing BUY 108-115 and opposing SELL 100-108 share only the edge 108; the rejection reaches both."""
    opps = [opp("A", "BUY", P(108), P(115)), opp("O", "SELL", P(100), P(108))]
    v = check(S, opps, idea("Bollinger bounce 5m", "buy", P(107), rejection=REJ), rej_store(106, 109), "S4",
              {"O": ("S4", "a")})
    assert v == sca.WATCH_AND_WAIT


def test_FS18_S5_never_clears_S4c(S):
    """A BUY reversal AT an agreeing BUY zone STP holds BROKEN down, with another live BUY overlapping it and a live SELL
    on it: the live break against the trade stands."""
    opps = [opp("B", "BUY", P(100), P(108), status="BROKEN"), opp("A", "BUY", P(101), P(107)),
            opp("O", "SELL", P(100), P(108))]
    v = check(S, opps, idea("Bollinger bounce 5m", "buy", P(104), rejection=REJ), rej_store(102, 105), "S4",
              {"B": ("S4", "c"), "A": ("S1", None), "O": ("S5", None)})
    assert v == sca.WATCH_AND_WAIT


def test_FS19_two_opposing_opportunities_on_one_zone_one_broken(S):
    """SELL O1 BROKEN up and a newer SELL O4 ACTIVE on an overlapping zone; a BUY continuation past both."""
    opps = [opp("O1", "SELL", P(100), P(108), status="BROKEN"), opp("O4", "SELL", P(101), P(108))]
    v = check(S, opps, idea("slow grind", "buy", P(112)), fresh_store(), "S4", {"O1": ("S6", None), "O4": ("S4", "b")})
    assert v == sca.WATCH_AND_WAIT


def test_FS20_a_rejection_that_reached_only_the_agreeing_part_is_no_resolution(S):
    """Agreeing A 95-104 and opposing O 101-110 overlap; the rejection candle (low 96, high 97.9) reaches A but stays
    more than NEAR below O's bottom (101 - 3 = 98), so it never reached O."""
    opps = [opp("A", "BUY", P(95), P(104)), opp("O", "SELL", P(101), P(110))]
    store = fresh_store(extra=[candle(REJ, P(97), P(97.9), P(96), P(97.5))])
    i = idea("Bollinger bounce 5m", "buy", P(102), rejection=REJ)
    a = sca.assess(S, store, i, state(opps), NOW)
    assert a.refused and findings(a) == {"A": ("S1", None), "O": ("S4", "a")}


def test_FS21_three_overlapping_the_pair_only_through_the_reconciled_member():
    """Opposing O; agreeing A1 (an open data gap) and A2 (reconciled), both directly overlapping O and reached: S5 via
    A2 only; with A2 removed, S4 (unverifiable)."""
    import tempfile
    from pathlib import Path
    S = settings(Path(tempfile.mkdtemp()))
    gap = [{"from_utc": "2026-11-27T12:00:00Z", "to_utc": "2026-11-27T12:10:00Z", "status": "open"}]
    a1 = opp("A1", "BUY", P(99), P(106), gaps=gap)
    a2 = opp("A2", "BUY", P(100), P(105), gaps=[dict(gap[0], status="reconciled")])
    o = opp("O", "SELL", P(100), P(108))
    store = rej_store(101, 104)
    i = idea("Bollinger bounce 5m", "buy", P(103), rejection=REJ)
    a = sca.assess(S, store, i, state([a1, a2, o]), NOW)
    assert (a.state, a.verdict) == (sca.S5, sca.PERMIT)
    assert [f.pair for f in a.findings if f.state == sca.S5] == ["A2"]
    b = sca.assess(S, store, i, state([a1, o]), NOW)
    assert b.refused and findings(b)["O"] == ("S4", "d") and b.unverifiable
