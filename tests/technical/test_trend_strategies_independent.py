"""The trend strategies independent of the market regime (owner, 9 December 2026: P-TREND-IND, C-1, behind
TREND_STRATEGIES_INDEPENDENT; S-0: the 5-minute state table unchanged). Checks:

  1. the switch: off if left out of .env; read as on/off;
  2. on: slow grind, EMA pullback, breakout and Asian range breakout get no reason from the regime's admission (Phase 4
     A-1 and A-3, Phase 6 X-1) and no premise (Phases 5 and 6), with every programme and range-correction switch on;
  3. on: their own checks still apply (the 5-minute state table, the direction rule, the strategy switch);
  4. on: the range and rejection strategies and STP structural give exactly the answers they give with it off;
  5. off: exactly as before (the continuation refusals and the journey premise are still given)."""

from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from analyser.journey import ARRIVED, ZoneRef
from analyser.regime import JOURNEY
from config.settings_loader import load_settings
from strategies.common import (ASIAN_RANGE_BREAKOUT, BREAKOUT, CONTINUATION_STRATEGIES, EMA_PULLBACK, NOT_APPLIED,
                               REJECTION_STRATEGIES, SLOW_GRIND, STP_STRUCTURAL, SWITCH, TREND_NOT_APPLIED, allowed,
                               range_admission, regime_admission, trade_premise, trend_independent)
from tests.technical.test_consolidated_phase6_rt import ALL, contexts, emerging_at_h4_destination
from tests.technical.test_range_corrections import EMERGING_DOWN, S, ctx  # noqa: F401
from tests.technical.test_regime_management import T0, journey, regime
from tests.technical.test_regime_management import ctx as mctx
from tests.technical.test_trade_manager import Over

TREND = (SLOW_GRIND, EMA_PULLBACK, BREAKOUT, ASIAN_RANGE_BREAKOUT)
SIDES = [("sell", "12996.8"), ("sell", "12990.8"), ("buy", "12990.8"), ("sell", "12945"), ("buy", "12945"),
         ("buy", "13016.1")]


def every_switch(S, independent=True):
    return Over(S, switches={**{k: True for k in SWITCH.values()}, **{k: True for k in ALL},
                             "trend_strategies_independent": independent})


def with_journeys():
    """Contexts in which Phases 4 to 6 act on a trend strategy: a range, the range's edge, a journey at its destination
    (AT BARRIER up), the 4-hour destination (EMERGING down at the 4-hour journey's destination), a trend with a journey
    destination (the premise), and no context."""
    dest = ZoneRef(D("13027.6"), D("13037.3"), "Major", "daily R1 13030.0")
    trend_up = mctx(regime("TREND", "up"), journey(dest=dest), candle=T0)
    barrier = mctx(regime("AT BARRIER", "up"), journey(status=ARRIVED, dest=ZoneRef(D("13010.5"), D("13020.5"),
                                                                                   "Major", "R1"), at=True))
    barrier.points_per_pip, barrier.h4_journey = D("1"), None
    trend_up.h4_journey = None
    out = contexts() + [barrier, trend_up]
    for c in out:
        if c is not None and not hasattr(c, "candle_utc"):
            c.candle_utc = T0                           # the premise reads the context's last candle
    return out


# ---- 1. the switch ---------------------------------------------------------------------------------------------------

def test_the_switch_is_off_if_left_out_and_reads_on(pretend_switches, tmp_path):
    base = load_settings(switches_from=pretend_switches)
    assert base.switches.trend_strategies_independent is False
    p = tmp_path / "s.env"
    p.write_text(pretend_switches.read_text() + "TREND_STRATEGIES_INDEPENDENT=on\n")
    assert load_settings(switches_from=p).switches.trend_strategies_independent is True


def test_the_trend_group_is_the_continuation_group_and_excludes_every_rejection_strategy_and_stp(S):
    assert set(CONTINUATION_STRATEGIES) == set(TREND)
    s = every_switch(S)
    assert all(trend_independent(s, x) for x in TREND)
    assert not any(trend_independent(s, x) for x in REJECTION_STRATEGIES + (STP_STRUCTURAL,))
    assert not any(trend_independent(every_switch(S, False), x) for x in TREND)


# ---- 2. on: no regime reason, no premise -----------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", TREND)
@pytest.mark.parametrize("side, price", SIDES)
def test_on_a_trend_strategy_gets_no_regime_reason_and_no_premise_in_any_context(S, strategy, side, price):
    s = every_switch(S)
    for c in with_journeys():
        assert regime_admission(s, strategy, side, D(price), c) == (None, TREND_NOT_APPLIED)
        assert range_admission(s, strategy, side, D(price), c) == (None, TREND_NOT_APPLIED)
        state = SimpleNamespace(state="trend", direction="down" if side == "sell" else "up", trend_type=None)
        reasons, _ = allowed(s, strategy, side, D(price), state, None, None, None, c)
        assert not any(w in r for r in reasons for w in ("regime", "journey", "RT-", "range")), (c, reasons)
        # decision C (owner, 22 December 2026): the independence is admission only; management as every trade
        assert trade_premise(s, strategy, side, c) == trade_premise(every_switch(S, False), strategy, side, c) \
            or strategy in (SLOW_GRIND, EMA_PULLBACK)     # these two also trade the rotation inside a range


def test_on_the_refusals_the_programme_gave_before_are_gone(S):
    """The same contexts refuse slow grind, EMA pullback and breakout with the switch off (A-1 in RANGING, A-3 at the
    journey's destination, X-1 at the 4-hour destination); with it on, none of them."""
    off, on = every_switch(S, False), every_switch(S)
    cases = [(ctx(), "buy", "12990.8"), (with_journeys()[-2], "buy", "13016.1"),
             (emerging_at_h4_destination(), "sell", "12945")]
    for strategy in (SLOW_GRIND, EMA_PULLBACK, BREAKOUT):
        for c, side, price in cases:
            assert regime_admission(off, strategy, side, D(price), c)[0], (strategy, c)
            assert regime_admission(on, strategy, side, D(price), c)[0] is None


# ---- 3. on: their own checks still apply -----------------------------------------------------------------------------

def test_on_the_5_minute_state_table_still_refuses_slow_grind_outside_trend(S):
    """S-0: slow grind still needs the 5-minute state "trend" in its direction; the strategy's own switch still counts."""
    s = every_switch(S)
    emerging_up = SimpleNamespace(state="emerging trend", direction="up", trend_type=None)
    reasons, _ = allowed(s, SLOW_GRIND, "buy", D("13008.4"), emerging_up, None, None, None, ctx())
    assert reasons == ["the analyser's state is emerging trend, which does not allow slow grind"]
    trend_down = SimpleNamespace(state="trend", direction="down", trend_type=None)
    reasons, _ = allowed(s, SLOW_GRIND, "buy", D("13008.4"), trend_down, None, None, None, ctx())
    assert reasons == ["the trend is down: slow grind only in the trend's direction"]
    off = Over(s, switches={**vars(s.switches), "slow_grind": False})
    reasons, _ = allowed(off, SLOW_GRIND, "sell", D("12990"), trend_down, None, None, None, ctx())
    assert "its switch STRATEGY_SLOW_GRIND is off" in reasons


def test_on_the_direction_rule_still_applies_to_the_ema_pullback(S):
    s = every_switch(S)
    up = SimpleNamespace(state="trend", direction="up", trend_type=None)
    reasons, _ = allowed(s, EMA_PULLBACK, "buy", D("12990"), up, D("13000"), D("13005"), None, ctx())
    assert reasons and all(r.startswith("the direction rule says") for r in reasons)


# ---- 4. on: every other strategy unchanged ---------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", REJECTION_STRATEGIES + (STP_STRUCTURAL,))
@pytest.mark.parametrize("side, price", SIDES)
def test_on_rejection_strategies_and_stp_structural_are_exactly_as_with_it_off(S, strategy, side, price):
    on, off = every_switch(S), every_switch(S, False)
    for c in with_journeys():
        assert range_admission(on, strategy, side, D(price), c) == range_admission(off, strategy, side, D(price), c)
        assert trade_premise(on, strategy, side, c) == trade_premise(off, strategy, side, c)
        state = SimpleNamespace(state="ranging", direction="none", trend_type=None)
        assert allowed(on, strategy, side, D(price), state, None, None, None, c)[0] == \
            allowed(off, strategy, side, D(price), state, None, None, None, c)[0]
    if strategy == STP_STRUCTURAL:
        assert range_admission(on, strategy, side, D(price), ctx()) == (None, NOT_APPLIED)


# ---- 5. off: as before -----------------------------------------------------------------------------------------------

def test_off_a_trend_trade_still_gets_its_journey_premise_and_on_none(S):
    c = with_journeys()[-1]                                         # TREND up with a journey destination
    p = trade_premise(every_switch(S, False), EMA_PULLBACK, "buy", c)
    assert p["kind"] == JOURNEY and p["destination"]["low"] == "13027.6"
    assert trade_premise(every_switch(S), EMA_PULLBACK, "buy", c) == p                  # decision C: on, the same


def test_off_by_default_the_programme_answers_are_unchanged(S):
    """S as loaded (the switch left out): the A-1 refusal for slow grind in a range, as before this change."""
    s = Over(S, switches={**{k: True for k in ALL}})
    why, _ = regime_admission(s, SLOW_GRIND, "buy", D("12990.8"), ctx())
    assert why and "moves within the range are not a trend" in why
