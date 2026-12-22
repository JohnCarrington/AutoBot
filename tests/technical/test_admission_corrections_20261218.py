"""Admission corrections A, B and C (owner, 18 December 2026; specification admission_corrections_spec_20261218.md;
each behind its own switch, off if left out):

  A  BREAKOUT_AT_BARRIER_REFUSAL / SLOW_GRIND_RANGING_REFUSAL: under TREND_STRATEGIES_INDEPENDENT the breakout gets A-3's
     continuation refusal again (AT BARRIER and REVERSAL RISK, in the journey's direction) and the slow grind A-1's
     refusal in RANGING; nothing else of the regime (no other regime answer, no X-1, no premise); EMA pullback and the
     Asian range breakout unchanged;
  B  REJECTION_ARRIVED_REFUSAL: in AT BARRIER a rejection strategy with the journey is refused; against the journey,
     REVERSAL RISK, other regimes, STP structural and the tick strategies unchanged;
  C  LEVEL_REVERSAL_CHASE_LIMIT_KEPT: a chase refusal's limit is kept for the same rejection (same direction and level,
     pierced at or before the refusal); a later set-up is new; an entry short of the limit is the regime's to decide;
     kept limits end with the UK day.
Every switch off: exactly as before."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from analyser.journey import ARRIVED, REJECTED, ZoneRef
from analyser.regime import CONTINUATION, Refusal, admission
from config.settings_loader import load_settings
from strategies.common import (ASIAN_RANGE_BREAKOUT, BREAKOUT, EMA_PULLBACK, LEVEL_REVERSAL, RANGE_TRADE,
                               REJECTION_STRATEGIES, SLOW_GRIND, STP_STRUCTURAL, TREND_NOT_APPLIED, Candidate, Idea,
                               range_admission, regime_admission, trade_premise)
from strategies.level_reversal.chase import ChaseLimits
from strategies.tick import TICK_STRATEGIES
from tests.technical.test_regime_management import B, Z, ctx, journey, ranging, regime
from tests.technical.test_range_corrections import S  # noqa: F401
from tests.technical.test_trade_manager import Over

UTC = timezone.utc
NEW = ("breakout_at_barrier_refusal", "slow_grind_ranging_refusal", "rejection_arrived_refusal",
       "level_reversal_chase_limit_kept")
A1 = "moves within the range are not a trend (continuation waits for a confirmed breakout)"
A3 = "continuation into the journey's destination waits until the journey continues through it"


def sw(S, independent=True, **on):
    base = {"regime_admission": True, "regime_exhaustion": True, "regime_management": True, "edge_reach": True,
            "range_regime_timing": True, "trend_strategies_independent": independent}
    return Over(S, switches=base | {k: on.get(k, False) for k in NEW})


DEST = ZoneRef(D("13010"), D("13020"), "Major", "historical daily swing high 13010")


def at_barrier(direction="up"):
    c = ctx(regime("AT BARRIER", direction), journey(direction=direction, status=ARRIVED, dest=DEST, at=True),
            barriers=[B("12985", "12992")])
    c.h4_journey = None
    return c


def reversal_risk():
    ra = {"time_utc": "2026-12-08T08:00:00Z", "low": "13010", "high": "13020", "class": "Major", "test": 1}
    c = ctx(regime("REVERSAL RISK", "up"), journey(status=REJECTED, dest=DEST, rejected=ra),
            barriers=[B("12985", "12992")])
    c.h4_journey = None
    return c


def in_range():
    c = ctx(ranging())
    c.h4_journey = None
    return c


def trend_up():
    c = ctx(regime("TREND", "up"), journey(dest=DEST))
    c.h4_journey = None
    return c


# ---- the switches ----------------------------------------------------------------------------------------------------

def test_every_new_switch_is_off_if_left_out_and_reads_on(pretend_switches, tmp_path):
    base = load_settings(switches_from=pretend_switches)
    assert not any(getattr(base.switches, k) for k in NEW)
    p = tmp_path / "s.env"
    p.write_text(pretend_switches.read_text() + "".join(f"{k.upper()}=on\n" for k in NEW))
    on = load_settings(switches_from=p)
    assert all(getattr(on.switches, k) is True for k in NEW)


# ---- A ---------------------------------------------------------------------------------------------------------------

def test_a_off_the_exempt_trend_strategies_are_exactly_as_before(S):
    for c in (at_barrier(), reversal_risk(), in_range(), trend_up(), None):
        for strategy in (BREAKOUT, SLOW_GRIND, EMA_PULLBACK, ASIAN_RANGE_BREAKOUT):
            assert regime_admission(sw(S), strategy, "buy", D("13008"), c) == (None, TREND_NOT_APPLIED)


@pytest.mark.parametrize("c", [at_barrier(), reversal_risk()])
def test_a_the_breakout_into_the_destination_is_refused_in_both_regimes_with_a3s_own_text(S, c):
    s = sw(S, breakout_at_barrier_refusal=True)
    why, read = regime_admission(s, BREAKOUT, "buy", D("13008"), c)
    assert why == f"regime {c.regime.regime} up: {A3}"
    assert why == admission(c, CONTINUATION, "buy", D("13008"), S.rejection.near_level_within_pips)[0]
    assert "BREAKOUT_AT_BARRIER_REFUSAL" in read and TREND_NOT_APPLIED in read


def test_a_the_breakout_keeps_every_other_exemption(S):
    s = sw(S, breakout_at_barrier_refusal=True)
    assert regime_admission(s, BREAKOUT, "sell", D("13008"), at_barrier())[0] is None    # against the journey
    assert regime_admission(s, BREAKOUT, "buy", D("12990"), in_range())[0] is None       # no A-1 for the breakout
    assert regime_admission(s, BREAKOUT, "buy", D("13008"), trend_up())[0] is None
    assert regime_admission(s, BREAKOUT, "buy", D("13008"), None)[0] is None
    # decision C (owner, 22 December 2026): the exemption is admission only; its trade is managed by the journey
    assert trade_premise(s, BREAKOUT, "buy", trend_up())["kind"] == "journey trade"


def test_a_the_slow_grind_in_ranging_gets_a1_and_nothing_else(S):
    s = sw(S, slow_grind_ranging_refusal=True)
    for side in ("buy", "sell"):
        why, _ = regime_admission(s, SLOW_GRIND, side, D("12990"), in_range())
        assert why.endswith(A1)
    assert regime_admission(s, SLOW_GRIND, "buy", D("13008"), at_barrier())[0] is None   # no A-3 for the slow grind
    assert regime_admission(s, SLOW_GRIND, "buy", D("13008"), reversal_risk())[0] is None
    assert trade_premise(s, SLOW_GRIND, "sell", in_range())["kind"] == "edge trade"   # decision C: the rotation


def test_a_ema_pullback_and_asian_range_breakout_are_unchanged_with_both_switches_on(S):
    s = sw(S, breakout_at_barrier_refusal=True, slow_grind_ranging_refusal=True)
    for c in (at_barrier(), reversal_risk(), in_range()):
        for strategy in (EMA_PULLBACK, ASIAN_RANGE_BREAKOUT):
            assert regime_admission(s, strategy, "buy", D("13008"), c) == (None, TREND_NOT_APPLIED)


def test_a_without_the_exemption_the_switches_change_nothing(S):
    off = sw(S, independent=False)
    on = sw(S, independent=False, breakout_at_barrier_refusal=True, slow_grind_ranging_refusal=True)
    for c in (at_barrier(), reversal_risk(), in_range(), trend_up()):
        for strategy in (BREAKOUT, SLOW_GRIND):
            assert regime_admission(on, strategy, "buy", D("13008"), c) == regime_admission(off, strategy, "buy",
                                                                                            D("13008"), c)


# ---- B ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", REJECTION_STRATEGIES)
def test_b_off_a_rejection_trade_with_an_arrived_journey_is_passed_to_the_existing_checks(S, strategy):
    why, read = regime_admission(sw(S), strategy, "buy", D("13008"), at_barrier())
    assert why is None and "the existing checks decide" in read


@pytest.mark.parametrize("strategy", REJECTION_STRATEGIES)
def test_b_on_it_is_refused_in_at_barrier_both_ways(S, strategy):
    s = sw(S, rejection_arrived_refusal=True)
    why, _ = regime_admission(s, strategy, "buy", D("13008"), at_barrier("up"))
    assert why.startswith("regime AT BARRIER up: the journey has arrived at its destination Major 13010-13020")
    assert "REJECTION_ARRIVED_REFUSAL" in why
    why, _ = regime_admission(s, strategy, "sell", D("13022"), at_barrier("down"))
    assert why and why.startswith("regime AT BARRIER down")


def test_b_on_against_the_journey_reversal_risk_and_other_regimes_are_unchanged(S):
    off, on = sw(S), sw(S, rejection_arrived_refusal=True)
    cases = [(at_barrier(), "sell", "13012"), (at_barrier(), "sell", "12990"), (reversal_risk(), "buy", "13008"),
             (reversal_risk(), "sell", "13012"), (in_range(), "sell", "13004"), (trend_up(), "buy", "13008"),
             (None, "buy", "13008")]
    for strategy in REJECTION_STRATEGIES:
        for c, side, price in cases:
            assert regime_admission(on, strategy, side, D(price), c) == regime_admission(off, strategy, side,
                                                                                         D(price), c)


def test_b_never_touches_stp_structural_or_the_tick_strategies(S):
    on = sw(S, rejection_arrived_refusal=True)
    for strategy in (STP_STRUCTURAL,) + TICK_STRATEGIES:
        assert regime_admission(on, strategy, "buy", D("13008"), at_barrier())[0] is None


# ---- the chase limit carried on a refusal ----------------------------------------------------------------------------

def test_a_chase_refusal_carries_its_limit_and_its_text_is_unchanged(S):
    c = at_barrier()                                    # a sell against the arrived journey: A-2's band to 12992
    why, read = range_admission(sw(S), LEVEL_REVERSAL, "sell", D("12990"), c)
    assert isinstance(why, Refusal) and why.limit == D("12992") and "chasing after the rejection" in why
    assert str(why) == why and why == str(why)
    ok, _ = range_admission(sw(S), LEVEL_REVERSAL, "sell", D("13004"), c)
    assert ok is None


# ---- C ---------------------------------------------------------------------------------------------------------------

T = datetime(2026, 12, 18, 7, 40, tzinfo=UTC)


def cand(t, price, pierce, level="12800", direction="sell", strategy=LEVEL_REVERSAL):
    return Candidate(strategy, direction, t, D(price), [],
                     context={"level": D(level), "pierce_utc": pierce.strftime("%Y-%m-%dT%H:%M:%SZ")})


def idea_of(c, allowed=True, why=""):
    return Idea("GBPUSD", c.strategy, c.direction, c.time, c.entry_price, "emerging trend", "down", None,
                "no clear direction", [], allowed, why, context=dict(c.context))


class Limits(ChaseLimits):
    """The kept limit as the regime gives it: a refusal at `limit` for the first idea."""
    def __init__(self, settings, limit):
        super().__init__(settings)
        self.limit = limit

    def note_refused(self, c):
        from analyser.regime import _chase
        import strategies.level_reversal.chase as mod
        real = mod.range_admission
        mod.range_admission = lambda *a, **k: (_chase("… chasing after the rejection", self.limit), "")
        try:
            self.note(c, idea_of(c, False, "refused"), None)
        finally:
            mod.range_admission = real


def test_c_off_nothing_is_kept_or_refused(S):
    lim = Limits(sw(S), D("12800.6"))
    first = cand(T, "12787.8", T - timedelta(minutes=15))
    lim.note_refused(first)
    assert lim.kept == []
    later = cand(T + timedelta(minutes=20), "12780.3", T - timedelta(minutes=10))
    assert lim.apply(later, idea_of(later)).allowed


def test_c_on_the_same_rejection_is_refused_at_or_past_the_kept_limit(S):
    lim = Limits(sw(S, level_reversal_chase_limit_kept=True), D("12800.6"))
    lim.note_refused(cand(T, "12787.8", T - timedelta(minutes=15)))           # setup 22: pierce 07:25
    same = cand(T + timedelta(minutes=20), "12780.3", T - timedelta(minutes=10))   # setup 24: pierce 07:30
    i = lim.apply(same, idea_of(same))
    assert not i.allowed and "LEVEL_REVERSAL_CHASE_LIMIT_KEPT" in i.blocked_by and "12800.6" in i.blocked_by
    at_pierce_time = cand(T + timedelta(minutes=20), "12780.3", T)            # pierced on the refused idea's candle
    assert not lim.apply(at_pierce_time, idea_of(at_pierce_time)).allowed


def test_c_on_a_new_setup_another_level_the_other_side_or_a_better_entry_is_not_affected(S):
    lim = Limits(sw(S, level_reversal_chase_limit_kept=True), D("12800.6"))
    lim.note_refused(cand(T, "12787.8", T - timedelta(minutes=15)))
    later = T + timedelta(minutes=30)
    for c in (cand(later, "12780.3", T + timedelta(minutes=5)),              # pierced after the refusal: new
              cand(later, "12780.3", T - timedelta(minutes=10), level="12750"),
              cand(later, "12780.3", T - timedelta(minutes=10), direction="buy"),
              cand(later, "12801.0", T - timedelta(minutes=10)),             # short of the limit: the regime decides
              cand(later, "12780.3", T - timedelta(minutes=10), strategy=RANGE_TRADE)):
        assert lim.apply(c, idea_of(c)).allowed, c


def test_c_a_buy_mirror_and_the_uk_day_ends_the_kept_limits(S):
    lim = Limits(sw(S, level_reversal_chase_limit_kept=True), D("12750.0"))
    lim.note_refused(cand(T, "12760", T - timedelta(minutes=15), level="12750", direction="buy"))
    same = cand(T + timedelta(minutes=5), "12765", T - timedelta(minutes=10), level="12750", direction="buy")
    assert not lim.apply(same, idea_of(same)).allowed
    tomorrow = cand(T + timedelta(days=1), "12765", T - timedelta(minutes=10), level="12750", direction="buy")
    assert lim.apply(tomorrow, idea_of(tomorrow)).allowed and lim.kept == []


def test_c_an_admitted_idea_or_a_refusal_without_a_limit_keeps_nothing(S):
    lim = ChaseLimits(sw(S, level_reversal_chase_limit_kept=True))
    c = cand(T, "12787.8", T - timedelta(minutes=15))
    lim.note(c, idea_of(c), None)                                              # admitted
    lim.note(c, idea_of(c, False, "the analyser's state is consolidation"), None)   # no context: no regime refusal
    assert lim.kept == []
