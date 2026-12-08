"""The consolidated release (owner, 8 December 2026): Phase 6 (REGIME_EXHAUSTION) merged with the range trading
corrections RT-1 to RT-3 (RANGE_REGIME_TIMING, EDGE_ENTRY, EDGE_REACH), with STP structural independent of both
(P-STP-IND). Checks of the merged code only:

  1. RT-3 replaces only A-2's band reason: what it admits still goes through Phase 6's 4-hour destination check
     (X-1) when REGIME_EXHAUSTION is on; outside RANGING RT-3 never acts, so X-1's own refusal stands. In RANGING X-1
     is not applicable by its approved design (P6: not in RANGING or UNKNOWN), so RT-3's answer there is RT-3's.
  2. STP structural: no regime, range or 4-hour reason from any programme switch in any regime; RT-1 never applies.
The Tuesday 07:45 / 09:22 real-candle check is in tests/functional/test_regime_admission_real_candles.py (P4-FAC-3
as amended) and tests/functional/test_consolidated_phase6_rt_real_candles.py."""

from decimal import Decimal as D
from types import SimpleNamespace

import pytest

import analyser.regime as regime
from analyser.regime import CONTINUATION, REJECTION, exhaustion_admission
from strategies.common import (LEVEL_REVERSAL, NOT_APPLIED, SLOW_GRIND, STP_STRUCTURAL, SWITCH, allowed,
                               range_admission, range_regime_decides, regime_admission, trade_premise)
from tests.technical.test_range_corrections import (EMERGING_DOWN, NEAR, S, barrier, ctx, top_rejected,  # noqa: F401
                                                     z)
from tests.technical.test_trade_manager import Over

ALL = ("market_context", "regime_admission", "regime_management", "regime_exhaustion", "range_regime_timing",
       "edge_entry", "edge_reach")


def every_switch(S, **off):
    return Over(S, switches={**{k: True for k in SWITCH.values()}, **{k: True for k in ALL},
                             **{k: False for k in off}})


def h4(direction="down", status="ARRIVED", dest=("12938.7", "12950")):
    return SimpleNamespace(direction=direction, status=status, destination=z(*dest), rejected_at=None,
                           destination_tests=1)


def emerging_at_h4_destination():
    reg = SimpleNamespace(regime="EMERGING", direction="down", range_low=None, range_high=None, top_zone=None,
                          bottom_zone=None, last_edge=None)
    return SimpleNamespace(regime=reg, journey=None, h4_journey=h4(), barriers=[barrier("12960", "12965", "Moderate")],
                           points_per_pip=D("1"), price=None)


# ---- 1. RT-3 does not bypass Phase 6's applicable 4-hour destination check ------------------------------------------

def test_after_an_rt3_admission_the_4_hour_check_is_applied_and_its_refusal_stands(S, monkeypatch):
    """The RT-3 admission of 12996.8 (A-2 alone refuses it) with REGIME_EXHAUSTION on: range_admission asks X-1, and
    when X-1 refuses, its refusal is the answer; with the switch off, RT-3's admission stands."""
    c = ctx(edge=top_rejected())
    asked = []

    def refusing(*a):
        asked.append(a)
        return "4-hour journey: refused (test double)", "4-hour journey read"
    monkeypatch.setattr(regime, "exhaustion_admission", refusing)
    assert range_admission(every_switch(S), LEVEL_REVERSAL, "sell", D("12996.8"), c)[0] == \
        "4-hour journey: refused (test double)"
    assert asked and asked[0][1] == REJECTION
    asked.clear()
    why, read = range_admission(every_switch(S, regime_exhaustion=1), LEVEL_REVERSAL, "sell", D("12996.8"), c)
    assert why is None and "(RT-3)" in read and not asked


def test_in_ranging_x1_is_not_applicable_so_the_real_rt3_admission_stands(S):
    c = ctx(edge=top_rejected())
    c.h4_journey = h4(direction="up", dest=("12999.1", "13010.1"))         # the 4-hour journey arrived at the top
    assert exhaustion_admission(c, REJECTION, "sell", D("12996.8"), NEAR)[0] is None
    why, read = range_admission(every_switch(S), LEVEL_REVERSAL, "sell", D("12996.8"), c)
    assert why is None and "(RT-3)" in read


@pytest.mark.parametrize("strategy, side, price", [(SLOW_GRIND, "sell", "12945"), (LEVEL_REVERSAL, "buy", "12961")])
def test_outside_ranging_rt3_never_acts_and_the_4_hour_refusal_stands(S, strategy, side, price):
    c = emerging_at_h4_destination()
    alone = regime_admission(every_switch(S), strategy, side, D(price), c)
    assert alone[0] and alone[0].startswith("4-hour journey:"), alone
    assert range_admission(every_switch(S), strategy, side, D(price), c) == alone
    reasons, _ = allowed(every_switch(S), strategy, side, D(price), EMERGING_DOWN, None, None, None, c)
    assert alone[0] in reasons


# ---- 2. STP structural unaffected by every programme and range-correction switch ------------------------------------

def contexts():
    at_top = ctx(edge=top_rejected())
    at_top.h4_journey = h4(direction="up", dest=("12999.1", "13010.1"))
    return [ctx(edge=top_rejected()), at_top, ctx(), emerging_at_h4_destination(), None]


@pytest.mark.parametrize("side, price", [("sell", "12996.8"), ("sell", "12990.8"), ("buy", "12990.8"),
                                         ("sell", "12945"), ("buy", "12945")])
def test_stp_structural_gets_no_programme_reason_with_every_switch_on(S, side, price):
    s = every_switch(S)
    for c in contexts():
        assert range_admission(s, STP_STRUCTURAL, side, D(price), c) == (None, NOT_APPLIED)
        assert not range_regime_decides(s, STP_STRUCTURAL, c)
        reasons, _ = allowed(s, STP_STRUCTURAL, side, D(price), EMERGING_DOWN, None, None, None, c)
        assert not any(w in r for r in reasons for w in ("regime", "journey", "RT-", "range")), (c, reasons)
        assert trade_premise(s, STP_STRUCTURAL, side, c) is None


def test_the_same_contexts_do_refuse_a_subject_strategy(S):
    s = every_switch(S)
    refused = [range_admission(s, g, side, D(p), c)[0] for c in contexts() for g in (LEVEL_REVERSAL, SLOW_GRIND)
               for side, p in (("sell", "12990.8"), ("sell", "12945"), ("buy", "12945"))]
    assert any(refused)
    assert CONTINUATION                                                     # imported group, used by the module
