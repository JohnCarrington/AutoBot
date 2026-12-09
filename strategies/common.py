"""Strategy candidates and account controls. Price structure is the sole market admission read; STP remains independent."""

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
SWITCH = {SLOW_GRIND: "slow_grind", EMA_PULLBACK: "ema_pullback", BOLLINGER_BOUNCE: "bollinger_bounce",
          RANGE_TRADE: "range_trade", BREAKOUT: "breakout", LEVEL_REVERSAL: "level_reversal",
          BOLLINGER_BOUNCE_5M: "bollinger_bounce_5m",
          ASIAN_RANGE_BREAKOUT: "asian_range_breakout", SESSION_SWEEP: "session_sweep",
          NEW_YORK_OPEN_REVERSAL: "new_york_open_reversal", STP_STRUCTURAL: "stp_structural"}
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
NEWS_ALLOWED = (EMA_PULLBACK, BREAKOUT, SLOW_GRIND)
# Not closed on a rejection at a level (owner, 7 and 8 November 2026).
NO_LEVEL_CLOSE = (EMA_PULLBACK, BREAKOUT, SLOW_GRIND, LEVEL_REVERSAL, BOLLINGER_BOUNCE, STP_STRUCTURAL) + SESSION_STRATEGIES
# The direction rule (section 2.3) does not apply to these (owner, 7 and 8 November 2026).
NO_DIRECTION_RULE = (RANGE_TRADE, BOLLINGER_BOUNCE, BREAKOUT, SLOW_GRIND, LEVEL_REVERSAL, BOLLINGER_BOUNCE_5M,
                     STP_STRUCTURAL) + SESSION_STRATEGIES
BUY, SELL = "buy", "sell"
# Section 2.2: which states allow which strategy: "any" direction, only in the trend's direction
# ("trend"), or only against it ("against").
ALLOWED_IN = {}
for _name in (SLOW_GRIND, EMA_PULLBACK, BREAKOUT, ASIAN_RANGE_BREAKOUT):
    ALLOWED_IN[_name] = {EMERGING: "trend", TREND: "trend"}
for _name in (RANGE_TRADE, LEVEL_REVERSAL, BOLLINGER_BOUNCE, BOLLINGER_BOUNCE_5M,
              SESSION_SWEEP, NEW_YORK_OPEN_REVERSAL):
    ALLOWED_IN[_name] = {RANGING: "any", POSSIBLE_REVERSAL: "any"}
EMA_PULLBACK_TREND_ONLY_IN = {TREND: "trend"}  # historical setting; no longer an authority
ALLOWED_IN[STP_STRUCTURAL] = {k: "any" for k in (RANGING, EMERGING, TREND, POSSIBLE_REVERSAL, CONSOLIDATION)}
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
INDEPENDENT_OF_MARKET_INTELLIGENCE = (STP_STRUCTURAL,)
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


def regime_admission(settings: Any, strategy: str, direction: str, price: Decimal, context: Any) -> tuple[str | None, str]:
    return None, "not applied: price structure is the admission authority"


def trade_premise(settings: Any, strategy: str, direction: str, context: Any) -> dict | None:
    return None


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


def forced_close_at(settings: Any, strategy: str, opened: datetime) -> datetime:
    """When a trade opened at `opened` is closed by the clock: hours.close_all_trades_at (20:30) UK,
    the first one after it opened; for the breakout, the first FRIDAY 20:30 UK after it opened, as in Step 3 and in
    production. (A slow grind trade never opens between 20:30 and midnight UK, so it is always closed at 20:30 the day
    it opened.) The EMA pullback is closed at 20:30 UK every day, as every other strategy: the mandatory end-of-day
    closure (production's since 21 November 2026, kept by the owner's restoration of Step 3, 6 December 2026)."""
    from datetime import datetime as dt, timedelta, timezone
    from zoneinfo import ZoneInfo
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
                     calendar: list | None = None, direction: str | None = None, trend_day: str | None = None) -> int:
    """Continuation trades run to a reversal; the existing broker limit is a backstop."""
    if strategy == LEVEL_REVERSAL:
        return settings.level_reversal.take_profit_pips
    return settings.switches.take_profit_pips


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
    return sw.stop_loss_pips_ema_pullback if strategy == EMA_PULLBACK else sw.stop_loss_pips


def stop_price(settings: Any, idea: Any) -> Decimal | None:
    """Design section 4: the stop as a price (chart price) when a strategy sets it from its setup:
    the level reversal's, level_reversal.stop_beyond_furthest_pips beyond the furthest point price
    reached past (or short of) the level (the idea's context); the session sweep's,
    session_sweep.stop_beyond_furthest_pips (1) beyond the sweep's furthest point and at least
    session_sweep.min_stop_pips (12) from the entry (worked out by the strategy, in the idea's context).
    STP structural's: the opportunity's zone-break price plus STP's stop buffer (D-4 B; in the idea's context).
    None for every other strategy, whose stop is stop_loss_pips() from the entry."""
    if idea.strategy not in (LEVEL_REVERSAL, SESSION_SWEEP, STP_STRUCTURAL):
        return None
    return idea.context["stop_price"]


def allowed(settings: Any, strategy: str, direction: str, price: Decimal, state: Any, pivot: Decimal | None,
            ema100: Decimal | None, t: datetime | None = None, context: Any = None,
            regime_price: Decimal | None = None) -> tuple[list[str], Any]:
    """One directional admission decision. Existing strategy triggers and account controls remain."""
    rule = decide(price, "the price", pivot, ema100, "5m 100 EMA", ema100 is not None)
    reasons = []
    if not getattr(settings.switches, SWITCH[strategy]):
        reasons.append(f"its switch STRATEGY_{SWITCH[strategy].upper()} is off")
    if strategy == STP_STRUCTURAL:
        return reasons, rule
    if context is None:
        return reasons + ["market context unavailable: watch and wait"], rule
    want = BUY if state.direction == UP else SELL if state.direction == DOWN else None
    if strategy in CONTINUATION_STRATEGIES:
        if state.state not in ALLOWED_IN[strategy] or want != direction:
            reasons.append(f"price structure: {state.state} {state.direction}, not {direction}")
    elif state.state not in ALLOWED_IN[strategy]:
        reasons.append(f"price structure: {state.state} {state.direction}, no confirmed range or reversal")
    upper, lower = getattr(state, "upper", None), getattr(state, "lower", None)
    at_outer = (upper is not None and direction == BUY and price >= upper) or (lower is not None and direction == SELL and price <= lower)
    # A fresh directional move can walk a band; never chase an extended move or take a rejection into its outer band.
    reading = context.read(state, direction, price) if context is not None else None
    session_distance = reading["session_move_pips"] if reading else None
    extended = getattr(state, "extended", False) or (
        session_distance is not None and session_distance >= (30 if reading["session"] == "New York" else 20))
    if reading and strategy in CONTINUATION_STRATEGIES and reading["rejected"]:
        reasons.append(reading["rejected"])
    if at_outer and (strategy not in CONTINUATION_STRATEGIES or extended):
        reasons.append("entry would chase the outer Bollinger band")
    reasons += bounce_reasons(settings, strategy, t)
    return reasons, rule


# ---- Range trading corrections (owner, 8 December 2026: RT-D1 to RT-D4; design
# range_trading_corrections_design_20261208.md) ------------------------------------------------------------------------

RANGING_REGIME = "RANGING"                              # the Market Context's regime name (analyser/regime.py)


def _regime_name(context: Any) -> str | None:
    r = getattr(context, "regime", None) if context is not None else None
    return getattr(r, "regime", None)


def range_regime_decides(settings: Any, strategy: str, context: Any) -> bool:
    return False


def range_admission(settings: Any, strategy: str, direction: str, price: Decimal, context: Any) -> tuple[str | None, str]:
    return regime_admission(settings, strategy, direction, price, context)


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
    reasons, rule = allowed(settings, c.strategy, c.direction, c.entry_price, state, pivot, ema100, c.time, context,
                            regime_price=at)
    idea = Idea(pair, c.strategy, c.direction, c.time, c.entry_price, state.state, state.direction,
                state.trend_type, rule.side, list(c.steps), context=dict(c.context),
                state_since=getattr(state, "since", None))
    if c.strategy != STP_STRUCTURAL and context is not None:
        read = context.read(state, c.direction, c.entry_price)
        idea.steps.append("; ".join(f"{k}: {v}" for k, v in read.items() if v is not None))
    if reasons:
        idea.allowed, idea.blocked_by = False, "; ".join(reasons)
    else:
        idea.steps.append(f"allowed at entry: {c.strategy}; price structure {state.state} {state.direction}"
                          + ("; independent STP plan" if c.strategy == STP_STRUCTURAL else ""))
    return idea
