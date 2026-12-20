"""What every strategy shares: a candidate (a strategy's entry price was
reached), the idea it becomes, and the checks that must all allow it.

A strategy's setup becomes an IDEA only if, at the moment its entry price is
reached, all of these allow it (design sections 2.2 and 2.3; checked at entry
only, owner 7 November 2026):
  1. its switch in .env is on (STRATEGY_SLOW_GRIND, ...);
  2. the analyser's current state allows the strategy (section 2.2): ranging ->
     range trade; emerging trend and trend -> EMA pullback and breakout IN THE
     TREND'S DIRECTION ONLY; trend only -> slow grind, IN THE TREND'S DIRECTION
     ONLY (owner, 8 November 2026); consolidation -> none. The Bollinger
     bounce is not checked against the state: it opens in every state, either
     way (owner, 15 November 2026: "it opens without hindrance"); nor are the three session strategies, the Asian
     range breakout, the session sweep and the New York open reversal (owner, 16 November 2026: "like the bounce");
  3. the direction rule allows that direction (section 2.3): a buy needs buy
     side (price above the daily pivot and the 5-minute 100 EMA), a sell needs
     sell side. It does not apply to the session strategies (owner, 16 November 2026), the range trade, the Bollinger bounce, the
     breakout (owner, 7 November 2026), the slow grind or the level reversal
     (owner, 8 November 2026), in any state; the rule's answer is still recorded.
     The level reversal is allowed in every state except consolidation, either way.
"The current state" is the analyser's state after the last finished 5-minute
candle, and the direction rule uses the entry price. A candidate that fails a
check is kept as BLOCKED with the reason, never as an idea.

Ideas only: nothing here places, changes or closes a trade, or contacts IG.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from analyser.direction import BUY_SIDE, SELL_SIDE, decide
from analyser.states import CONSOLIDATION, DOWN, EMERGING, POSSIBLE_REVERSAL, RANGING, TREND, UP, switch_on

SLOW_GRIND, EMA_PULLBACK, BOLLINGER_BOUNCE, RANGE_TRADE, BREAKOUT, LEVEL_REVERSAL = (
    "slow grind", "EMA pullback", "Bollinger bounce", "range trade", "breakout", "level reversal")
# The first build's Bollinger band bounce (strategies/bollinger_bounce_5m; owner, 19 November 2026: kept, renamed,
# alongside the hourly-pierce bounce of 15 November, so records and the dashboard tell them apart).
BOLLINGER_BOUNCE_5M = "Bollinger bounce 5m"
# The session strategies (design 3.7 to 3.9; owner, 16 November 2026).
ASIAN_RANGE_BREAKOUT, SESSION_SWEEP, NEW_YORK_OPEN_REVERSAL = (
    "Asian range breakout", "session sweep", "New York open reversal")
SESSION_STRATEGIES = (ASIAN_RANGE_BREAKOUT, SESSION_SWEEP, NEW_YORK_OPEN_REVERSAL)
# The Structural Trade Planner as an independent strategy (owner, 7 December 2026; design stp_strategy_design_20261207,
# revision 3; strategies/stp_structural): its own trades at STP's own zones, with no authority over any other strategy.
STP_STRUCTURAL = "STP structural"
# The tick strategies (owner, 11 December 2026; strategies/tick): recognised on every received tick, never on candles,
# each with its own trading hours, and managed on every tick by their own researched exits, with no take profit. Not
# governed by the analyser's state, the direction rule, the market regime, the level-rejection close or another
# strategy's close-against, nor by the big-news window and close (NEWS_ALLOWED, as researched); they keep the account-
# wide safety rules (the pause switch, the switch, the market's hours, the per-strategy and most-at-once limits, size,
# risk and funds).
from strategies.tick import LSR, MOMENTUM, TICK_STRATEGIES   # noqa: E402
SWITCH = {SLOW_GRIND: "slow_grind", EMA_PULLBACK: "ema_pullback", BOLLINGER_BOUNCE: "bollinger_bounce",
          RANGE_TRADE: "range_trade", BREAKOUT: "breakout", LEVEL_REVERSAL: "level_reversal",
          BOLLINGER_BOUNCE_5M: "bollinger_bounce_5m",
          ASIAN_RANGE_BREAKOUT: "asian_range_breakout", SESSION_SWEEP: "session_sweep",
          NEW_YORK_OPEN_REVERSAL: "new_york_open_reversal", STP_STRUCTURAL: "stp_structural",
          LSR: "lsr", MOMENTUM: "momentum"}
# Open without hindrance (owner, 15 and 16 November 2026): not checked against the analyser's state or the direction
# rule; in the safety rules one at a time in each direction, not held back by the most at once.
WITHOUT_HINDRANCE = (BOLLINGER_BOUNCE,) + SESSION_STRATEGIES
# Open at the open of the candle after their confirmation candle: live, on that candle's first price; never sent
# late (trading/engine.py).
OPEN_AT_NEXT_CANDLE = (BOLLINGER_BOUNCE,) + SESSION_STRATEGIES


def opens_at_next_candle(settings: Any, strategy: str) -> bool:
    """Whether this strategy opens at the next candle's open (never sent late). While PULLBACK_ENTRY is on (owner, 19
    November 2026) the breakout does too, as the Asian range breakout does (strategies/pullback.py)."""
    if strategy in OPEN_AT_NEXT_CANDLE:
        return True
    return strategy == BREAKOUT and bool(getattr(getattr(settings, "switches", None), "pullback_entry", False))
# Held overnight and closed at 20:30 UK on Friday only (owner, 7 November 2026); every other
# strategy is closed at 20:30 UK every day.
OWN_HOURS = (EMA_PULLBACK, BREAKOUT)
# May open in a big-news window and not closed before big news (owner, 7 and 8 November 2026).
# LSR and Momentum too (owner, 11 December 2026: D-18 (a), "to match the research", which had no news rule).
NEWS_ALLOWED = (EMA_PULLBACK, BREAKOUT, SLOW_GRIND) + TICK_STRATEGIES
# Not closed on a rejection at a level (owner, 7 and 8 November 2026).
NO_LEVEL_CLOSE = (EMA_PULLBACK, BREAKOUT, SLOW_GRIND, LEVEL_REVERSAL, BOLLINGER_BOUNCE, STP_STRUCTURAL) + SESSION_STRATEGIES \
    + TICK_STRATEGIES
# The direction rule (section 2.3) does not apply to these (owner, 7 and 8 November 2026).
NO_DIRECTION_RULE = (RANGE_TRADE, BOLLINGER_BOUNCE, BREAKOUT, SLOW_GRIND, LEVEL_REVERSAL, BOLLINGER_BOUNCE_5M,
                     STP_STRUCTURAL) + SESSION_STRATEGIES + TICK_STRATEGIES
BUY, SELL = "buy", "sell"
# Section 2.2: which states allow which strategy: "any" direction, only in the trend's direction
# ("trend"), or only against it ("against").
ALLOWED_IN = {
    SLOW_GRIND: {TREND: "trend"},                      # trend only (owner, 8 November 2026)
    EMA_PULLBACK: {EMERGING: "trend", TREND: "trend"},
    # the Bollinger bounce: every state, either way (owner, 15 November 2026); not checked
    BOLLINGER_BOUNCE: {RANGING: "any", EMERGING: "any", TREND: "any", POSSIBLE_REVERSAL: "any", CONSOLIDATION: "any"},
    RANGE_TRADE: {RANGING: "any"},
    BREAKOUT: {EMERGING: "trend", TREND: "trend"},
    # every state except consolidation, either way (owner, 8 November 2026)
    LEVEL_REVERSAL: {RANGING: "any", EMERGING: "any", TREND: "any", POSSIBLE_REVERSAL: "any"},
    # the first build's bounce, as on 9 November 2026: trend -> against the trend's direction only (owner,
    # 7 November 2026); possible reversal -> either way
    BOLLINGER_BOUNCE_5M: {TREND: "against", POSSIBLE_REVERSAL: "any"},
}
# EMA_PULLBACK_TREND_ONLY (owner, 25 November 2026; off if left out): while on, the EMA pullback opens only when the
# analyser says "trend" in the trade's direction; "emerging trend" no longer allows it.
EMA_PULLBACK_TREND_ONLY_IN = {TREND: "trend"}
# the session strategies: every state, either way, not checked (owner, 16 November 2026: "like the bounce")
for _name in SESSION_STRATEGIES:
    ALLOWED_IN[_name] = dict(ALLOWED_IN[BOLLINGER_BOUNCE])
# STP structural: not governed by the analyser's state (D-10: STP has its own direction model): every state, either way
ALLOWED_IN[STP_STRUCTURAL] = dict(ALLOWED_IN[BOLLINGER_BOUNCE])
# the tick strategies: every state, either way (owner, 11 December 2026: no candle-based recognition or direction logic)
for _name in TICK_STRATEGIES:
    ALLOWED_IN[_name] = dict(ALLOWED_IN[BOLLINGER_BOUNCE])
# Strategy admission by the market regime (owner, 8 December 2026: market intelligence Phase 4, P4-D1): what each
# strategy trades. Continuation: a move continuing in its direction. Rejection: a turn at a level or zone. The
# ranging-market requirements (PD-09) apply to every strategy except STP structural.
CONTINUATION_STRATEGIES = (SLOW_GRIND, EMA_PULLBACK, BREAKOUT, ASIAN_RANGE_BREAKOUT)
REJECTION_STRATEGIES = (RANGE_TRADE, LEVEL_REVERSAL, BOLLINGER_BOUNCE, BOLLINGER_BOUNCE_5M, SESSION_SWEEP,
                        NEW_YORK_OPEN_REVERSAL)
# STP structural is independent of the Market Intelligence programme (owner, 8 December 2026, superseding P4-Q1): no
# regime admission (Phase 4), no structural trade management (Phase 5), no exhaustion rule (Phase 6) and no range
# trading correction. It keeps its own recommendation, rejection confirmation, entry zone, invalidation, stop, target
# and trade management, and the account-wide risk, news and trading-hours controls; it has no authority over others.
INDEPENDENT_OF_MARKET_INTELLIGENCE = (STP_STRUCTURAL,) + TICK_STRATEGIES    # the tick strategies: owner, 11 Dec 2026
NOT_APPLIED = ("not applied: STP structural is independent of the Market Intelligence programme (owner, 8 December "
               "2026; P4-Q1 superseded)")
# TREND_STRATEGIES_INDEPENDENT (owner, 9 December 2026: P-TREND-IND, C-1; off if left out): the trend-continuation
# strategies are exempt from the regime's admission (Phase 4, and Phase 6's 4-hour destination) and get no premise, so
# no structural trade management (Phases 5 and 6). They keep their own entry rules, the 5-minute state table, the
# direction rule, their own exits and the account-wide risk, news and trading-hours controls. Off: as before.
TREND_NOT_APPLIED = ("not applied: trend continuation strategies are exempt from the market regime's admission and "
                     "management (owner, 9 December 2026; TREND_STRATEGIES_INDEPENDENT)")


def trend_independent(settings: Any, strategy: str) -> bool:
    """TREND_STRATEGIES_INDEPENDENT on and `strategy` a trend-continuation strategy (CONTINUATION_STRATEGIES)."""
    return strategy in CONTINUATION_STRATEGIES and switch_on(settings, "trend_strategies_independent")


# The refusals kept for an exempt trend strategy (owner, 18 December 2026: admission corrections A, specification
# admission_corrections_spec_20261218.md; each off if left out). TREND_STRATEGIES_INDEPENDENT stays: only the named
# existing refusal applies again, word for word as Phase 4 gives it; nothing else of the regime's admission, no
# Phase 6 4-hour check (X-1), no premise (no structural management), and the EMA pullback and the Asian range
# breakout are unchanged.
#   BREAKOUT_AT_BARRIER_REFUSAL: the breakout gets A-3's continuation refusal, in AT BARRIER and REVERSAL RISK, for a
#     breakout in the journey's direction ("continuation into the journey's destination waits until the journey
#     continues through it"; owner: "both regimes for breakout");
#   SLOW_GRIND_RANGING_REFUSAL: the slow grind gets A-1's refusal in RANGING ("moves within the range are not a
#     trend (continuation waits for a confirmed breakout)").
KEPT_REFUSALS = {BREAKOUT: ("breakout_at_barrier_refusal", ("AT BARRIER", "REVERSAL RISK"), "BREAKOUT_AT_BARRIER_REFUSAL"),
                 SLOW_GRIND: ("slow_grind_ranging_refusal", ("RANGING",), "SLOW_GRIND_RANGING_REFUSAL")}


def kept_regime_refusal(settings: Any, strategy: str, direction: str, price: Decimal,
                        context: Any) -> tuple[str | None, str]:
    """For a trend strategy TREND_STRATEGIES_INDEPENDENT exempts: (None, TREND_NOT_APPLIED), except the one existing
    refusal its switch keeps (KEPT_REFUSALS), given by the regime's own admission (A-1 or A-3) without X-1."""
    kept = KEPT_REFUSALS.get(strategy)
    if kept is None or not switch_on(settings, kept[0]):
        return None, TREND_NOT_APPLIED
    name, regimes, switch = kept
    r = getattr(context, "regime", None) if context is not None else None
    regime = getattr(r, "regime", None)
    note = f"{TREND_NOT_APPLIED}, except the {regimes[0] if len(regimes) == 1 else 'at-barrier'} refusal ({switch})"
    if regime not in regimes:
        return None, note
    with_journey = regime == "RANGING" or ((direction == BUY) == (getattr(r, "direction", None) == UP))
    if not with_journey:                                # A-3 refuses only continuation INTO the destination
        return None, note
    from analyser.regime import CONTINUATION, admission
    why, read = admission(context, CONTINUATION, direction, price, settings.rejection.near_level_within_pips,
                          exhaustion=False)
    return why, (f"{read} ({switch}; otherwise {TREND_NOT_APPLIED})" if why else note)


def regime_admission(settings: Any, strategy: str, direction: str, price: Decimal, context: Any,
                     level: Decimal | None = None) -> tuple[str | None, str]:
    """REGIME_ADMISSION (owner, 8 December 2026: Phase 4, P4-D1 to P4-D7; off if left out): the market regime's reason
    to refuse this idea (analyser/regime.py admission: in RANGING, continuation waits for a confirmed breakout and a
    rejection strategy enters only at its boundary, inside the band before the first inner zone; the same at a
    journey's destination; nothing in TREND, EMERGING, CORRECTION, UNKNOWN or without a context). (reason or None,
    what it read); (None, "") while the switch is off. Never for STP structural (P-STP-IND), nor, with
    TREND_STRATEGIES_INDEPENDENT, for a trend-continuation strategy (P-TREND-IND). `level`: the idea's own level (the
    level reversal's candidate "level"), used only by LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE (own_level); None: as before."""
    if not switch_on(settings, "regime_admission"):
        return None, ""
    if strategy in INDEPENDENT_OF_MARKET_INTELLIGENCE:
        return None, NOT_APPLIED
    if trend_independent(settings, strategy):          # owner, 9 December 2026 (P-TREND-IND): Phases 4 and 6
        return kept_regime_refusal(settings, strategy, direction, price, context)
    from analyser.regime import CONTINUATION, REJECTION, admission
    group = CONTINUATION if strategy in CONTINUATION_STRATEGIES else REJECTION
    # REGIME_EXHAUSTION (owner, 8 December 2026: Phase 6, P6-D1): also the confirmed 4-hour journey (X-1)
    return admission(context, group, direction, price, settings.rejection.near_level_within_pips,
                     exhaustion=switch_on(settings, "regime_exhaustion"),
                     arrived_refusal=switch_on(settings, "rejection_arrived_refusal"),   # owner, 18 December 2026 (B)
                     level=own_level(settings, strategy, level))       # LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE (20 Dec)


def own_level(settings: Any, strategy: str, level: Any) -> Decimal | None:
    """LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE (owner, 20 December 2026; off if left out): the level reversal's own level
    (S2, R2 or the 00 it rejected) for the regime's admission in RANGING (analyser/regime.py own_level_band), or None:
    every other strategy, no level, or the switch off (A-2 and RT-3 exactly as before)."""
    if level is None or strategy != LEVEL_REVERSAL or not switch_on(settings, "level_reversal_own_level_in_range"):
        return None
    return Decimal(level)


def trade_premise(settings: Any, strategy: str, direction: str, context: Any) -> dict | None:
    """REGIME_MANAGEMENT (owner, 8 December 2026: Phase 5, P5-D1; off if left out): the trade's structural premise,
    destination and invalidation from the context of the candles finished before it opened (analyser/regime.py
    premise), or None (the switch off, STP structural (M-7; independent of the programme), a trend-continuation
    strategy with TREND_STRATEGIES_INDEPENDENT (P-TREND-IND), or no premise: its existing exits only)."""
    if not switch_on(settings, "regime_management") or strategy in INDEPENDENT_OF_MARKET_INTELLIGENCE:
        return None
    if trend_independent(settings, strategy):          # owner, 9 December 2026 (P-TREND-IND): Phases 5 and 6
        return None
    from analyser.regime import CONTINUATION, JOURNEY, REJECTION, h4_premise, premise
    group = CONTINUATION if strategy in CONTINUATION_STRATEGIES else REJECTION
    p = premise(context, group, direction)
    if p is not None and p["kind"] == JOURNEY and switch_on(settings, "regime_exhaustion"):
        p = p | h4_premise(context, direction)          # Phase 6 X-1: the confirmed 4-hour journey at entry
    return p


def premise_text(p: dict | None) -> str:
    from analyser.regime import premise_text as text
    return text(p)


def structure_event(settings: Any, p: dict, context: Any, high: Any, low: Any) -> tuple[str | None, str, dict]:
    """Phase 5 (M-2 to M-5): the structural event for a trade's premise in the context of the candle just finished
    (analyser/regime.py management_event); then, with REGIME_EXHAUSTION (Phase 6, P6-D1, P6-D2), the 4-hour
    destination of a journey trade with no hourly one and the developing reversal (exhaustion_event)."""
    from analyser.regime import exhaustion_event, management_event
    ev, why, q = management_event(p, context, high, low, settings.rejection.near_level_within_pips)
    if ev is None and switch_on(settings, "regime_exhaustion"):
        ev, why, q = exhaustion_event(q, context)
    return ev, why, q


@dataclass
class Candidate:
    """A strategy's entry price was reached (before the checks)."""
    strategy: str
    direction: str                      # buy or sell
    time: datetime                      # the moment the entry price was reached (replay: the candle's start)
    entry_price: Decimal
    steps: list[str]                    # the reason, step by step
    context: dict = field(default_factory=dict)   # what the trade manager may need (e.g. the breakout's range)


@dataclass
class Idea:
    pair: str
    strategy: str
    direction: str
    time: datetime
    entry_price: Decimal
    state: str                          # the analyser's state at that moment
    state_direction: str
    trend_type: str | None
    direction_rule: str                 # buy side, sell side or no clear direction
    steps: list[str]
    allowed: bool = True
    blocked_by: str = ""
    context: dict = field(default_factory=dict)   # from the candidate (e.g. the breakout's consolidation range)
    # when the analyser's current state began (the 5-minute candle it was decided on); None when not known. Rule 3's
    # hourly confirmation looks back to it (owner, 24 November 2026).
    state_since: datetime | None = None

    def as_dict(self) -> dict:
        return {"pair": self.pair, "strategy": self.strategy, "direction": self.direction,
                "time_utc": self.time.strftime("%Y-%m-%dT%H:%M:%SZ"), "entry_price": str(self.entry_price),
                "state": self.state, "state_direction": self.state_direction, "trend_type": self.trend_type,
                "direction_rule": self.direction_rule, "steps": list(self.steps), "allowed": self.allowed,
                "blocked_by": self.blocked_by}

    def line(self) -> str:
        from prices.model import plain, uk_short
        kind = f", {self.trend_type}" if self.trend_type else ""
        head = (f"{uk_short(self.time)}  {self.strategy} {self.direction.upper()} at {plain(self.entry_price)}  "
                f"[{self.state} {self.state_direction}{kind}; {self.direction_rule}]")
        return head + ("" if self.allowed else f"  BLOCKED: {self.blocked_by}")


# ---- hours, news and the forced close per strategy (design sections 4 and 6), for the safety
# part and the trade manager. The EMA pullback has its own rules (owner, 7 November 2026).

def may_open(settings: Any, pair: str, strategy: str, t: datetime, calendar: list | None = None) -> list[str]:
    """Every reason a new trade of this strategy may not open at t (empty: hours and news allow it).
    EMA pullback: any time the market is open, big-news windows included, except after
    hours.close_all_trades_at (20:30) UK on Friday, so none is held over the weekend (owner,
    7 November 2026), and from ema_pullback.rollover_no_new_trades_from (21:55) to
    ema_pullback.rollover_no_new_trades_until (22:15) UK, the rollover (owner, 13 November 2026); while
    EMA_PULLBACK_TRADING_HOURS is on, also only within the trading hours NEW_TRADES_FROM to NEW_TRADES_UNTIL UK
    (trading_hours_reasons, as every other strategy; owner, 21 November 2026).
    Slow grind (owner, 8 November 2026): any time the market is open, big-news windows included,
    except from hours.close_all_trades_at (20:30) to midnight UK every day, in the first
    slow_grind.week_open_no_new_trades_minutes (15) after the week opens, and from
    slow_grind.rollover_no_new_trades_from (21:55) to slow_grind.rollover_no_new_trades_until (22:15) UK.
    Breakout: UK time from NEW_TRADES_FROM to NEW_TRADES_UNTIL; big-news windows allowed.
    Every other strategy: UK time from NEW_TRADES_FROM to NEW_TRADES_UNTIL, and not in a big-news
    no-new-trades window. The New York open reversal also not on a day with big news for the pair released at
    new_york_open_reversal.no_trade_if_big_news_at (13:30) UK (owner, 16 November 2026)."""
    from zoneinfo import ZoneInfo
    from news.calendar import no_new_trades
    from prices.calendar import MarketHours
    reasons = []
    hours = MarketHours(settings.market_hours)
    if not hours.is_open(t):
        reasons.append("the market is closed")
    tz = settings.hours.timezone
    if strategy == SLOW_GRIND:
        from datetime import timedelta
        sg = settings.slow_grind
        lt = t.astimezone(ZoneInfo(tz) if isinstance(tz, str) else tz).time()
        if lt >= settings.hours.close_all_trades_at:
            reasons.append(f"from {settings.hours.close_all_trades_at:%H:%M} UK to midnight: no new {strategy} trade")
        if sg.rollover_no_new_trades_from <= lt < sg.rollover_no_new_trades_until:
            reasons.append(f"from {sg.rollover_no_new_trades_from:%H:%M} to {sg.rollover_no_new_trades_until:%H:%M} UK "
                           f"(the rollover): no new {strategy} trade")
        if hours.is_open(t):
            opened = hours.session(t)[0]
            if t < opened + timedelta(minutes=sg.week_open_no_new_trades_minutes):
                reasons.append(f"in the first {sg.week_open_no_new_trades_minutes} minutes after the week opened: "
                               f"no new {strategy} trade")
        return reasons
    if strategy == EMA_PULLBACK:
        lt = t.astimezone(ZoneInfo(tz) if isinstance(tz, str) else tz)
        if lt.weekday() == 4 and lt.time() >= settings.hours.close_all_trades_at:
            reasons.append(f"after {settings.hours.close_all_trades_at:%H:%M} UK on Friday: "
                           f"no {strategy} trade is held over the weekend")
        ep = settings.ema_pullback
        if ep.rollover_no_new_trades_from <= lt.time() < ep.rollover_no_new_trades_until:
            reasons.append(f"from {ep.rollover_no_new_trades_from:%H:%M} to {ep.rollover_no_new_trades_until:%H:%M} UK "
                           f"(the rollover): no new {strategy} trade")
        if settings.hours.close_all_trades_at <= lt.time() < ep.rollover_no_new_trades_until:
            # mandatory end-of-day closure (owner, 6 December 2026): a trade opened from the 20:30 UK close until the
            # rollover ends would be held over the rollover; from 22:15 UK it opens as in Step 3 and is closed at 20:30
            reasons.append(f"from {settings.hours.close_all_trades_at:%H:%M} UK (every trade closed) until the "
                           f"rollover ends at {ep.rollover_no_new_trades_until:%H:%M} UK: no new {strategy} trade")
        if switch_on(settings, "ema_pullback_trading_hours"):     # the other strategies' trading hours (21 Nov 2026)
            reasons += trading_hours_reasons(settings, t)
        return reasons
    if strategy in TICK_STRATEGIES:
        # their own trading hours (strategies/tick): the universal NEW_TRADES window does not apply (owner, 11 December
        # 2026); the entry window itself is the strategy's recognition, so here only: no new trade at or after its close.
        # No big-news window (NEWS_ALLOWED; owner, 11 December 2026: D-18 (a), as researched), except Momentum's while
        # MOMENTUM_NEWS_NO_OPENS is on (owner, 15 December 2026: D-18 (b), the no-opens part only; incident report
        # momentum_news_spike_incident_20261215.md): the existing big-news window refuses a new Momentum trade.
        # Momentum stays in NEWS_ALLOWED, so an open Momentum trade is not closed before big news; LSR is unchanged.
        reasons += tick_hours_reasons(settings, strategy, t)
        if strategy == MOMENTUM and switch_on(settings, "momentum_news_no_opens"):
            windows = no_new_trades(settings, pair, t, calendar)
            if windows:
                reasons.append("in a big-news window: " + ", ".join(sorted({w.event for w in windows}))
                               + f" (MOMENTUM_NEWS_NO_OPENS): no new {strategy} trade")
        return reasons
    else:
        reasons += trading_hours_reasons(settings, t)
    if strategy == BREAKOUT:
        return reasons
    windows = no_new_trades(settings, pair, t, calendar)
    if windows:
        reasons.append("in a big-news window: " + ", ".join(sorted({w.event for w in windows})))
    if strategy == NEW_YORK_OPEN_REVERSAL:
        at = settings.new_york_open_reversal.no_trade_if_big_news_at
        if big_news_at(settings, pair, t, at, calendar):
            reasons.append(f"big news is released at {at:%H:%M} UK today: no {strategy} (owner, 16 November 2026)")
    return reasons


def trading_hours_reasons(settings: Any, t: datetime) -> list[str]:
    """The trading hours: a new trade only from NEW_TRADES_FROM up to NEW_TRADES_UNTIL (.env), UK clock (GMT in
    winter, BST in summer). Shared by every strategy that keeps them (may_open)."""
    from zoneinfo import ZoneInfo
    tz = settings.hours.timezone
    lt = t.astimezone(ZoneInfo(tz) if isinstance(tz, str) else tz).time()
    sw = settings.switches
    if not (sw.new_trades_from <= lt < sw.new_trades_until):
        return [f"outside the trading hours {sw.new_trades_from:%H:%M} to {sw.new_trades_until:%H:%M} UK"]
    return []


def tick_close_at(settings: Any, strategy: str, t: datetime) -> datetime:
    """A tick strategy's own close on t's UK day (LSR: lsr.close_at_summer 18:55 BST / close_at_winter 19:55 GMT;
    Momentum: momentum.close_at_summer / _winter, 18:00 UK), UTC."""
    from datetime import datetime as dt
    from zoneinfo import ZoneInfo
    from strategies.tick.session import is_summer
    uk = ZoneInfo("Europe/London")
    day = t.astimezone(uk).date()
    sec = settings.lsr if strategy == LSR else settings.momentum
    at = sec.close_at_summer if is_summer(day) else sec.close_at_winter
    return dt.combine(day, at, tzinfo=uk).astimezone(t.tzinfo or uk)


def tick_hours_reasons(settings: Any, strategy: str, t: datetime) -> list[str]:
    """A tick strategy: no new trade at or after its own close on the UK day (as researched: an entry at or after the
    deadline is refused)."""
    from zoneinfo import ZoneInfo
    close = tick_close_at(settings, strategy, t)
    if t >= close:
        return [f"at or after the {strategy} close ({close.astimezone(ZoneInfo('Europe/London')):%H:%M} UK): "
                f"no new {strategy} trade"]
    return []


def forced_close_at(settings: Any, strategy: str, opened: datetime) -> datetime:
    """When a trade opened at `opened` is closed by the clock: hours.close_all_trades_at (20:30) UK,
    the first one after it opened; for the breakout, the first FRIDAY 20:30 UK after it opened, as in Step 3 and in
    production. (A slow grind trade never opens between 20:30 and midnight UK, so it is always closed at 20:30 the day
    it opened.) The EMA pullback is closed at 20:30 UK every day, as every other strategy: the mandatory end-of-day
    closure (production's since 21 November 2026, kept by the owner's restoration of Step 3, 6 December 2026)."""
    from datetime import datetime as dt, timedelta, timezone
    from zoneinfo import ZoneInfo
    if strategy in TICK_STRATEGIES:
        # their own close (owner, 11 December 2026), or the 20:30 UK close if that came first (the safety net)
        own_close = tick_close_at(settings, strategy, opened).astimezone(timezone.utc)
        if own_close > opened:
            return min(own_close, forced_close_at(settings, LEVEL_REVERSAL, opened))
    tz = settings.hours.timezone
    uk = ZoneInfo(tz) if isinstance(tz, str) else tz
    lt = opened.astimezone(uk)
    own = strategy == BREAKOUT
    for k in range(0, 8):
        day = lt.date() + timedelta(days=k)
        cut = dt.combine(day, settings.hours.close_all_trades_at, tzinfo=uk)
        if cut > lt and (not own or day.weekday() == 4):
            return cut.astimezone(timezone.utc)
    raise AssertionError("no close found within a week")


def trail(settings: Any, strategy: str) -> tuple[Decimal, int] | None:
    """The trail behind the last candles as (from pips, candles): once a trade has been `from` pips in profit, after
    each finished 5-minute candle its stop is moved at IG beyond the last `candles` finished candles. The Bollinger
    bounce (bounce.trail_from_pips 12, bounce.trail_candles 3; owner, 15 November 2026) and the session strategies,
    each with its own trail_from_pips and trail_candles (12 and 3; owner, 16 November 2026); None for every other
    strategy."""
    section = {BOLLINGER_BOUNCE: "bounce", ASIAN_RANGE_BREAKOUT: "asian_range_breakout",
               SESSION_SWEEP: "session_sweep", NEW_YORK_OPEN_REVERSAL: "new_york_open_reversal"}.get(strategy)
    if section is None:
        return None
    sec = getattr(settings, section)
    return Decimal(str(sec.trail_from_pips)), int(sec.trail_candles)


def most_trail_candles(settings: Any) -> int:
    """The most finished candles any strategy's trail looks back over (the trade manager keeps at least these)."""
    return max(trail(settings, n)[1] for n in WITHOUT_HINDRANCE)


def big_news_at(settings: Any, pair: str, t: datetime, at: Any, calendar: list | None = None) -> bool:
    """Whether a BIG release for the pair (the news table) comes out at UK clock time `at` on t's UK day."""
    from datetime import datetime as dt, time as tm, timedelta, timezone
    from zoneinfo import ZoneInfo
    from news.calendar import big_news_windows
    tz = settings.hours.timezone
    uk = ZoneInfo(tz) if isinstance(tz, str) else tz
    day = t.astimezone(uk).date()
    start = dt.combine(day, tm(0, 0), tzinfo=uk).astimezone(timezone.utc)
    end = dt.combine(day + timedelta(days=1), tm(0, 0), tzinfo=uk).astimezone(timezone.utc)
    return any(w.release_utc.astimezone(uk).time().replace(second=0, microsecond=0) == at
               for w in big_news_windows(settings, pair, start, end, calendar))


def closed_before_big_news(strategy: str) -> bool:
    """Open trades are closed 15 minutes before big news, except the EMA pullback's, the breakout's
    and the slow grind's."""
    return strategy not in NEWS_ALLOWED


def closed_on_level_rejection(strategy: str) -> bool:
    """Section 4's close on a confirmed rejection at a level: the range trade only (not the EMA pullback, the
    breakout, the slow grind, the level reversal, nor the Bollinger bounce: owner, 15 November 2026)."""
    return strategy not in NO_LEVEL_CLOSE


def profit_lock(settings: Any, strategy: str, take_profit: int | Decimal | None = None) -> tuple[int, int] | None:
    """Section 4's profit lock as (from, at) in pips: once a trade has been `from` pips in profit it is
    closed if price comes back to `at` pips in profit. The slow grind has one (15, 10; owner, 8 November 2026).
    EMA_PULLBACK_TP100_LOCK (owner, 6 December 2026; off if left out): an EMA pullback whose take profit
    `take_profit` is TAKE_PROFIT_PIPS (100: a big-news day or a trend day in its direction) instead of its own
    ema_pullback.take_profit_pips (30) gets the slow grind's lock too; its 100 take profit stays. None otherwise."""
    lock = settings.slow_grind.lock_from_pips, settings.slow_grind.lock_at_pips
    if strategy == SLOW_GRIND:
        return lock
    if (strategy == EMA_PULLBACK and take_profit is not None and switch_on(settings, "ema_pullback_tp100_lock")
            and int(take_profit) == int(settings.switches.take_profit_pips)
            and int(take_profit) != int(settings.ema_pullback.take_profit_pips)):
        return lock
    return None


def big_news_day(settings: Any, pair: str, t: datetime, calendar: list | None = None) -> bool:
    """Whether the UK calendar day of t has a BIG release for the pair (the news table)."""
    from datetime import datetime as dt, time as tm, timedelta, timezone
    from zoneinfo import ZoneInfo
    from news.calendar import big_news_windows
    tz = settings.hours.timezone
    uk = ZoneInfo(tz) if isinstance(tz, str) else tz
    day = t.astimezone(uk).date()
    start = dt.combine(day, tm(0, 0), tzinfo=uk).astimezone(timezone.utc)
    end = dt.combine(day + timedelta(days=1), tm(0, 0), tzinfo=uk).astimezone(timezone.utc)
    return any(start <= w.release_utc < end for w in big_news_windows(settings, pair, start, end, calendar))


def take_profit_pips(settings: Any, strategy: str, opened: datetime | None = None, pair: str | None = None,
                     calendar: list | None = None, direction: str | None = None, trend_day: str | None = None) -> int | None:
    """Design section 4: every strategy uses TAKE_PROFIT_PIPS (100), except
    - the EMA pullback: its own ema_pullback.take_profit_pips (30) (owner, 7 November 2026);
    - the slow grind: its own slow_grind.take_profit_pips (20) (owner, 8 November 2026);
      each of these two gets TAKE_PROFIT_PIPS instead for a trade opened on a UK day with big news
      for the pair. Give `opened` and `pair`; without them the normal take profit is returned;
    - the breakout: breakout.take_profit_pips (50) on any day;
    - the level reversal: level_reversal.take_profit_pips (20) on any day (owner, 8 November 2026).
    On a trend day (analyser/trend_day.py, design 2.4; owner, 8 November 2026), an EMA pullback or slow
    grind trade in the trend day's direction gets TAKE_PROFIT_PIPS too: give `direction` (buy or sell)
    and `trend_day` (the day's check: "down", "up" or None)."""
    if strategy in TICK_STRATEGIES:                     # no take profit (as researched; owner, 11 December 2026)
        return None
    if strategy == BREAKOUT:
        return settings.breakout.take_profit_pips
    if strategy == LEVEL_REVERSAL:
        return settings.level_reversal.take_profit_pips
    if strategy not in (EMA_PULLBACK, SLOW_GRIND):
        return settings.switches.take_profit_pips
    if trend_day is not None and direction == {"down": SELL, "up": BUY}.get(trend_day):
        return settings.switches.take_profit_pips
    if opened is not None and pair is not None and big_news_day(settings, pair, opened, calendar):
        return settings.switches.take_profit_pips
    return settings.ema_pullback.take_profit_pips if strategy == EMA_PULLBACK else settings.slow_grind.take_profit_pips


def counts_towards_most_at_once(strategy: str) -> bool:
    """Section 6: "most at once: 5" counts every open trade except the EMA pullback's and STP structural's (D-10,
    7 December 2026: an STP trade never takes a place another strategy could use, and is not held back by them)."""
    return strategy not in (EMA_PULLBACK, STP_STRUCTURAL)


def stop_loss_pips(settings: Any, strategy: str) -> int:
    """Design section 4: the EMA pullback's own stop (STOP_LOSS_PIPS_EMA_PULLBACK), the breakout's
    (breakout.stop_loss_pips) and the slow grind's (slow_grind.stop_loss_pips, 15); every other
    strategy uses STOP_LOSS_PIPS. The level reversal's stop is not a distance from the entry but
    level_reversal.stop_beyond_furthest_pips (6) beyond the furthest point price reached: see
    stop_price(); this returns that 6. The session strategies (owner, 16 November 2026): the Asian range
    breakout's asian_range_breakout.stop_loss_pips (12), the New York open reversal's
    new_york_open_reversal.stop_loss_pips (12); the session sweep's stop is a price (stop_price()), at least
    session_sweep.min_stop_pips (12) from the entry, which this returns."""
    sw = settings.switches
    if strategy == LEVEL_REVERSAL:
        return settings.level_reversal.stop_beyond_furthest_pips
    if strategy == ASIAN_RANGE_BREAKOUT:
        return settings.asian_range_breakout.stop_loss_pips
    if strategy == NEW_YORK_OPEN_REVERSAL:
        return settings.new_york_open_reversal.stop_loss_pips
    if strategy == SESSION_SWEEP:
        return settings.session_sweep.min_stop_pips
    if strategy == BREAKOUT:
        return settings.breakout.stop_loss_pips
    if strategy == SLOW_GRIND:
        return settings.slow_grind.stop_loss_pips
    if strategy == LSR:                                 # LSR's initial stop (lsr.initial_stop_pips, 18)
        return settings.lsr.initial_stop_pips
    if strategy == MOMENTUM:                            # Momentum's starting trail (its stop is a price: stop_price())
        return settings.momentum.initial_trail_pips
    return sw.stop_loss_pips_ema_pullback if strategy == EMA_PULLBACK else sw.stop_loss_pips


def stop_price(settings: Any, idea: Any) -> Decimal | None:
    """Design section 4: the stop as a price (chart price) when a strategy sets it from its setup:
    the level reversal's, level_reversal.stop_beyond_furthest_pips beyond the furthest point price
    reached past (or short of) the level (the idea's context); the session sweep's,
    session_sweep.stop_beyond_furthest_pips (1) beyond the sweep's furthest point and at least
    session_sweep.min_stop_pips (12) from the entry (worked out by the strategy, in the idea's context).
    STP structural's: the opportunity's zone-break price plus STP's stop buffer (D-4 B; in the idea's context).
    Momentum's: the starting level of its 30-pip trail from the signal tick's bid (a buy: bid - 30, held on the bid; a
    sell: bid + 30, held on the offer), so the broker's stop is the researched trail's first level (in the context).
    None for every other strategy, whose stop is stop_loss_pips() from the entry."""
    if idea.strategy not in (LEVEL_REVERSAL, SESSION_SWEEP, STP_STRUCTURAL, MOMENTUM):
        return None
    return idea.context["stop_price"]


def allowed(settings: Any, strategy: str, direction: str, price: Decimal, state: Any, pivot: Decimal | None,
            ema100: Decimal | None, t: datetime | None = None, context: Any = None,
            regime_price: Decimal | None = None, level: Decimal | None = None) -> tuple[list[str], Any]:
    """Every reason the switch, the state (2.2), the direction rule (2.3) or the market regime (REGIME_ADMISSION,
    Phase 4; `context`: the Market Context of the candles finished before the idea) does not allow this strategy in
    this direction at this price (empty: allowed), and the direction rule. `regime_price`: the price the regime's band
    is checked at, when not `price` (the range trade's edge entry, EDGE_ENTRY: its executable price). `level`: the
    level reversal's own level (LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE; None: as before)."""
    rule = decide(price, "the price", pivot, ema100, "5m 100 EMA", ema100 is not None)
    reasons = []
    if not getattr(settings.switches, SWITCH[strategy]):
        reasons.append(f"its switch STRATEGY_{SWITCH[strategy].upper()} is off")
    ok_in = ALLOWED_IN[strategy]
    if strategy == EMA_PULLBACK and switch_on(settings, "ema_pullback_trend_only"):
        ok_in = EMA_PULLBACK_TREND_ONLY_IN             # "trend" only, not "emerging trend" (owner, 25 November 2026)
    if strategy in WITHOUT_HINDRANCE:
        pass                                            # not checked against the state (owner, 15 and 16 November 2026)
    elif _stp_bypassed(settings, strategy, "analyser_state") and not (
            state.state == CONSOLIDATION and switch_on(settings, "stp_keeps_consolidation")):
        pass                                            # STP authorises it instead (OD-05; stp/authorise.py at entry)
    # STP_KEEPS_CONSOLIDATION (owner, 3 December 2026; off if left out): in consolidation the state check is made for
    # an STP-gated strategy too, so consolidation refuses it (section 2.2); the hourly bounce opens in every state anyway
    elif range_regime_decides(settings, strategy, context):
        pass                                            # RT-1: in a confirmed range the regime's A-2 permits it instead
    elif strategy == BREAKOUT and switch_on(settings, "breakout_hourly_range_setup"):
        pass                                            # BREAKOUT_HOURLY_RANGE_SETUP: its setup is the hourly layer's
                                                        # confirmed breakout; the analyser's table (and its "in the
                                                        # trend's direction") is not applied; everything below is
    elif slow_grind_hourly_decides(settings, strategy, context):
        why = slow_grind_hourly_refusal(direction, context.hourly)  # SLOW_GRIND_HOURLY_STRUCTURE: the hourly layer's
        if why:                                         # movement replaces the state table for the slow grind only;
            reasons.append(why)                         # everything below (direction rule, regime, A-1) still applies
    elif level_reversal_hourly_on(settings, strategy):
        pass                                            # LEVEL_REVERSAL_HOURLY_STRUCTURE (L1(a)): the analyser's table
                                                        # is not applied to the level reversal in any regime; the
                                                        # regime's admission (B, X-1, RT-3) below and C still decide
    elif state.state not in ok_in:
        reasons.append(f"the analyser's state is {state.state}, which does not allow {strategy}"
                       + (" (EMA_PULLBACK_TREND_ONLY: trend only)" if ok_in is EMA_PULLBACK_TREND_ONLY_IN else ""))
    elif ok_in[state.state] in ("trend", "against"):
        want = SELL if state.direction == DOWN else BUY if state.direction == UP else None
        if ok_in[state.state] == "against":
            want = {SELL: BUY, BUY: SELL}.get(want)
        if direction != want:
            how = "in" if ok_in[state.state] == "trend" else "against"
            reasons.append(f"the {state.state} is {state.direction}: {strategy} only {how} the trend's direction")
    need = BUY_SIDE if direction == BUY else SELL_SIDE
    if rule.side != need and strategy not in NO_DIRECTION_RULE:
        reasons.append(f"the direction rule says {rule.side} ({rule.reason})")
    reasons += bounce_reasons(settings, strategy, t)
    why, _ = range_admission(settings, strategy, direction, price if regime_price is None else regime_price,
                             context, level)            # every strategy but STP structural, with RT-3 (EDGE_REACH)
    if why:
        reasons.append(why)
    return reasons, rule


# ---- Range trading corrections (owner, 8 December 2026: RT-D1 to RT-D4; design
# range_trading_corrections_design_20261208.md) ------------------------------------------------------------------------

RANGING_REGIME = "RANGING"                              # the Market Context's regime name (analyser/regime.py)


def _regime_name(context: Any) -> str | None:
    r = getattr(context, "regime", None) if context is not None else None
    return getattr(r, "regime", None)


def range_regime_decides(settings: Any, strategy: str, context: Any) -> bool:
    """RANGE_REGIME_TIMING (RT-1, RT-D1; off if left out; needs REGIME_ADMISSION): while the Market Context's regime is
    RANGING, the 5-minute state table (section 2.2) is not applied to a rejection strategy: the regime's A-2 (the
    latest edge event at its boundary, the entry inside the band) is its permission, and the 5-minute state is timing
    only. False in every other regime, with no context, for a continuation strategy, or with either switch off. Never
    for STP structural (owner, 8 December 2026, P-STP-IND: independent of the programme, RT-1 to RT-3 included)."""
    if strategy in INDEPENDENT_OF_MARKET_INTELLIGENCE:  # owner, 8 December 2026 (P-STP-IND): no RT intervention
        return False
    return (switch_on(settings, "range_regime_timing") and switch_on(settings, "regime_admission")
            and strategy in REJECTION_STRATEGIES and _regime_name(context) == RANGING_REGIME)


# ---- SLOW_GRIND_HOURLY_STRUCTURE (off if left out; owner's programme: Market Intelligence structure replaces the
# analyser as the slow grind's admission) -------------------------------------------------------------------------------
# The hourly layer's states (the hourly classifier's own names; named here, as strategies read the context only through what
# it is given): which direction the hourly structure is moving in.
HOURLY_EST_UP, HOURLY_EST_DOWN = "established up trend", "established down trend"
HOURLY_CORRECTION, HOURLY_EMERGING, HOURLY_REVERSAL = "temporary correction", "emerging trend", "developing reversal"


def slow_grind_hourly_decides(settings: Any, strategy: str, context: Any) -> bool:
    """SLOW_GRIND_HOURLY_STRUCTURE on, the slow grind, and a context with an hourly layer: the hourly layer's movement
    direction replaces the analyser's state table (ALLOWED_IN) for it. False for every other strategy, with the switch
    off, or with no context or no hourly layer (the state table decides, as before)."""
    return (strategy == SLOW_GRIND and switch_on(settings, "slow_grind_hourly_structure")
            and getattr(context, "hourly", None) is not None)


def hourly_movement(hourly: Any) -> str | None:
    """The direction the hourly structure is moving in (UP / DOWN), or None: an established trend's direction; a
    temporary correction's corrected trend (its `trend`, not the correction's own `direction`); an emerging trend's and
    a developing reversal's own direction; ranging and not enough structure: none."""
    st = getattr(hourly, "state", None)
    if st == HOURLY_EST_UP:
        return UP
    if st == HOURLY_EST_DOWN:
        return DOWN
    d = getattr(hourly, "trend", None) if st == HOURLY_CORRECTION else \
        getattr(hourly, "direction", None) if st in (HOURLY_EMERGING, HOURLY_REVERSAL) else None
    return d if d in (UP, DOWN) else None


def slow_grind_hourly_refusal(direction: str, hourly: Any) -> str | None:
    """SLOW_GRIND_HOURLY_STRUCTURE's reason to refuse a slow grind idea in `direction`, or None (admitted by it)."""
    moving = hourly_movement(hourly)
    st, d = getattr(hourly, "state", None), getattr(hourly, "direction", None)
    if moving is None:
        return (f"the hourly structure is {st} {d}: no movement direction, which does not allow {SLOW_GRIND} "
                "(SLOW_GRIND_HOURLY_STRUCTURE)")
    if direction != (BUY if moving == UP else SELL):
        how = f" (correcting the {moving} trend)" if st == HOURLY_CORRECTION else ""
        return (f"the hourly structure is {st} {d}{how}: {SLOW_GRIND} only in the hourly movement's direction "
                f"{moving} (SLOW_GRIND_HOURLY_STRUCTURE)")
    return None


# ---- LEVEL_REVERSAL_HOURLY_STRUCTURE (owner, 20 December 2026: L1(a) "Remove the Market Analyser state-table
# restriction entirely for Level Reversal"; L2(a) "Use hourly structural direction for the counter-trend assessment.
# During a correction, reference the established trend being corrected."; off if left out) ---------------------------
# The hourly layer's states (the hourly classifier's own names; named here, as strategies read the context only through what
# it is given). The same mapping as SLOW_GRIND_HOURLY_STRUCTURE's.
LR_HOURLY_EST_UP, LR_HOURLY_EST_DOWN = "established up trend", "established down trend"
LR_HOURLY_CORRECTION, LR_HOURLY_EMERGING, LR_HOURLY_REVERSAL = ("temporary correction", "emerging trend",
                                                                "developing reversal")


def level_reversal_hourly_on(settings: Any, strategy: str) -> bool:
    """LEVEL_REVERSAL_HOURLY_STRUCTURE on, for the level reversal: no analyser state table (L1(a)) and rule 3 from
    the hourly layer (L2(a)). False for every other strategy or with the switch off."""
    return strategy == LEVEL_REVERSAL and switch_on(settings, "level_reversal_hourly_structure")


def level_reversal_hourly_movement(hourly: Any) -> str | None:
    """The direction the hourly structure is moving in (UP / DOWN), or None: an established trend's direction; a
    temporary correction's corrected trend (its `trend`, not the correction's own `direction`); an emerging trend's and
    a developing reversal's own direction; ranging, not enough structure or no hourly layer: none."""
    st = getattr(hourly, "state", None)
    if st == LR_HOURLY_EST_UP:
        return UP
    if st == LR_HOURLY_EST_DOWN:
        return DOWN
    d = getattr(hourly, "trend", None) if st == LR_HOURLY_CORRECTION else \
        getattr(hourly, "direction", None) if st in (LR_HOURLY_EMERGING, LR_HOURLY_REVERSAL) else None
    return d if d in (UP, DOWN) else None


def level_reversal_hourly_record(context: Any) -> dict:
    """What rule 3 reads for the level reversal (LEVEL_REVERSAL_HOURLY_STRUCTURE, L2(a)), recorded in the idea's
    context as "hourly_movement": the hourly layer's state, direction, trend, since and the movement direction."""
    h = getattr(context, "hourly", None) if context is not None else None
    if h is None:
        return {"state": None, "direction": None, "trend": None, "since_utc": None, "moving": None}
    since = getattr(h, "since_utc", None)
    return {"state": h.state, "direction": h.direction, "trend": h.trend,
            "since_utc": since.strftime("%Y-%m-%dT%H:%M:%SZ") if since is not None else None,
            "moving": level_reversal_hourly_movement(h)}


def range_admission(settings: Any, strategy: str, direction: str, price: Decimal, context: Any,
                    level: Decimal | None = None) -> tuple[str | None, str]:
    """The market regime's reason to refuse this idea and what it read (regime_admission, Phase 4), with EDGE_REACH
    (RT-3, RT-D3; off if left out; RANGING only): when the first inner zone lies within the edge's own reach, the band
    ends at the rejection line instead (analyser/regime.py reach_override). Never for STP structural (owner, 8 December
    2026, P-STP-IND). `level`: the level reversal's own level (LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE; with
    LEVEL_REVERSAL_OWN_LEVEL_REACH also on, RT-3's reach applies to its zone as to an edge's; None: as before)."""
    why, read = regime_admission(settings, strategy, direction, price, context, level)
    if strategy in INDEPENDENT_OF_MARKET_INTELLIGENCE:  # owner, 8 December 2026 (P-STP-IND): no RT intervention
        return why, read
    if switch_on(settings, "edge_reach") and switch_on(settings, "regime_admission"):
        from analyser.regime import CONTINUATION, REJECTION, exhaustion_admission, reach_override
        group = CONTINUATION if strategy in CONTINUATION_STRATEGIES else REJECTION
        got = reach_override(context, group, direction, price, settings.rejection.near_level_within_pips,
                             level=own_level(settings, strategy, level)
                             if switch_on(settings, "level_reversal_own_level_reach") else None)
        if got is not None:
            # RT-3 replaces only A-2's band reason: Phase 6's 4-hour destination check (X-1, REGIME_EXHAUSTION) still
            # applies to what it admits (owner, 8 December 2026: the consolidated release's merge approach)
            if got[0] is None and switch_on(settings, "regime_exhaustion"):
                x1, x1_read = exhaustion_admission(context, group, direction, price,
                                                   settings.rejection.near_level_within_pips)
                if x1:
                    return x1, x1_read
            return got
    return why, read


def _stp_bypassed(settings: Any, strategy: str, name: str) -> bool:
    """STP_AUTHORISES_ENTRIES (owner, 24 November 2026; OD-05): a filter STP replaces for the strategies it authorises;
    every such idea is then refused at entry unless a live STP opportunity authorises it (stp/authorise.py)."""
    from stp.gate import bypassed
    return bypassed(settings, strategy, name)


def bounce_reasons(settings: Any, strategy: str, t: datetime | None) -> list[str]:
    """The Bollinger bounce's own switch in .env (owner, 15 November 2026; off if left out): BOUNCE_ONLY_NEAR_TIMES,
    it opens only within bounce.near_times_within_minutes (60) of one of bounce.near_times (10:00, 14:00, 16:00 UK),
    both ends included, judged at the moment it opens. (The 15 November BOUNCE_ONLY_WHEN_HOURLY_RANGING switch needs
    the hourly read, which first-build-plus does not have: owner, 19 November 2026.)"""
    if strategy != BOLLINGER_BOUNCE or not getattr(settings.switches, "bounce_only_near_times", False):
        return []
    b = settings.bounce
    if t is None or not near_times(settings, t):
        names = ", ".join(f"{x:%H:%M}" for x in b.near_times)
        return [f"BOUNCE_ONLY_NEAR_TIMES is on and it is not within {b.near_times_within_minutes} minutes of {names} UK"]
    return []


def near_times(settings: Any, t: datetime) -> bool:
    """t is within bounce.near_times_within_minutes of one of bounce.near_times (UK clock time), both ends included."""
    from datetime import datetime as dt, timedelta
    from zoneinfo import ZoneInfo
    tz = settings.hours.timezone
    uk = ZoneInfo(tz) if isinstance(tz, str) else tz
    lt = t.astimezone(uk)
    within = timedelta(minutes=int(settings.bounce.near_times_within_minutes))
    return any(abs(lt - dt.combine(lt.date(), x, tzinfo=uk)) <= within for x in settings.bounce.near_times)


def signal_context(direction: str, rejection_start: datetime, furthest: Decimal | None,
                   rejection_close: Decimal | None = None) -> dict:
    """What a reversal-group candidate carries (from main, 18 November 2026, kept because the hourly-pierce bounce
    passes it on every idea): "furthest", the setup's furthest point, and "signal", its direction and the start of its
    rejection candle. In first-build-plus nothing decides on it: it is recorded with the idea only."""
    return {"furthest": furthest, "rejection_close": rejection_close,
            "rejection_candle": rejection_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "signal": f"{direction} {rejection_start.strftime('%Y-%m-%dT%H:%M:%SZ')}"}


def check(settings: Any, pair: str, c: Candidate, state: Any, pivot: Decimal | None,
          ema100: Decimal | None, context: Any = None) -> Idea:
    """Turn a candidate into an idea, or a blocked one with every reason. `context`: the Market Context of the
    candles finished before the idea (REGIME_ADMISSION; None: no regime, the existing checks decide)."""
    at = c.context.get("executable_price")             # the range trade's edge entry (EDGE_ENTRY): its band at it
    level = c.context.get("level") if c.strategy == LEVEL_REVERSAL else None    # LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE
    reasons, rule = allowed(settings, c.strategy, c.direction, c.entry_price, state, pivot, ema100, c.time, context,
                            regime_price=at, level=level)
    idea = Idea(pair, c.strategy, c.direction, c.time, c.entry_price, state.state, state.direction,
                state.trend_type, rule.side, list(c.steps), context=dict(c.context),
                state_since=getattr(state, "since", None))
    _, read = range_admission(settings, c.strategy, c.direction, c.entry_price if at is None else at, context, level)
    if read:
        idea.steps.append(f"market regime at entry: {read}")
    if range_regime_decides(settings, c.strategy, context):
        idea.steps.append(f"5-minute state {state.state} {state.direction}: timing only; in the RANGING regime the "
                          f"regime's edge rule permits {c.strategy} (RT-1, RANGE_REGIME_TIMING)")
    if c.strategy == BREAKOUT and switch_on(settings, "breakout_hourly_range_setup"):
        idea.steps.append(f"5-minute state {state.state} {state.direction}: the analyser's state table is not applied "
                          "to the breakout (BREAKOUT_HOURLY_RANGE_SETUP: its setup is the hourly layer's breakout)")
    if slow_grind_hourly_decides(settings, c.strategy, context):
        h = context.hourly
        idea.steps.append(f"5-minute state {state.state} {state.direction}: the analyser's state table is not applied; "
                          f"hourly structure {h.state} {h.direction} (trend {h.trend}), moving "
                          f"{hourly_movement(h) or 'nowhere'} (SLOW_GRIND_HOURLY_STRUCTURE)")
    elif c.strategy == SLOW_GRIND and switch_on(settings, "slow_grind_hourly_structure"):
        idea.steps.append("no Market Context hourly layer: the analyser's state table decides, as before "
                          "(SLOW_GRIND_HOURLY_STRUCTURE)")
    if level_reversal_hourly_on(settings, c.strategy):
        hm = level_reversal_hourly_record(context)
        idea.context["hourly_movement"] = hm            # rule 3 reads it (strategies/entry_filters.py, L2(a))
        what = ("no Market Context hourly layer" if hm["state"] is None else
                f"hourly structure {hm['state']} {hm['direction']} (trend {hm['trend']}), moving {hm['moving'] or 'nowhere'}")
        idea.steps.append(f"5-minute state {state.state} {state.direction}: the analyser's state table is not applied to "
                          f"{c.strategy}; {what} (LEVEL_REVERSAL_HOURLY_STRUCTURE)")
    if reasons:
        idea.allowed, idea.blocked_by = False, "; ".join(reasons)
    else:
        exempt = c.strategy in NO_DIRECTION_RULE
        idea.steps.append(f"allowed at entry: {c.strategy} in a {state.state} {state.direction}; direction rule "
                          f"{rule.side} ({rule.reason.replace('the price', 'the entry price')})"
                          + (f"; the direction rule does not apply to {c.strategy}" if exempt else ""))
    return idea
