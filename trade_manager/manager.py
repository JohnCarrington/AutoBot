"""The trade manager (design sections 3 and 4): runs each open trade by its own strategy's exits and tells
the order sender to close it, in full or by half. Not connected to the live service yet.

For each open trade, on each price bar (a finished 5-minute candle in a replay; live, a tick can be given as
a bar whose open, high, low and close are the same), in this order (as the research of 8 November 2026):
  1. the scheduled close, at the bar's open, once its time has come: 20:30 UK every day (bounce, range trade,
     slow grind, level reversal) or 20:30 UK on Friday only (EMA pullback, breakout)
     (strategies.common.forced_close_at), or 15 minutes before big news for the strategies closed before it
     (strategies.common.closed_before_big_news), whichever comes first. The bot closes it;
  2. the stop at IG (each strategy's own, strategies.common.stop_loss_pips; the level reversal's beyond the
     furthest point), filled at the stop or at the bar's open if it opened past it. In the entry bar the stop
     counts only if the bar opened past the entry price or closed beyond the stop (a candle does not say
     which came first). The slow grind's lock (strategies.common.profit_lock, 15/10): once the trade has been
     lock_from pips up (in an earlier bar), the bot closes it if price comes back to lock_at pips up. A tick
     may arm it and a later tick may trigger it, but a finished candle starting before the lock became eligible
     cannot trigger it: its extremes may precede activation. The
     Bollinger bounce's trail (owner, 15 November 2026; the session strategies the same, each with its own
     trail_from_pips and trail_candles: owner, 16 November 2026): once the trade has been bounce.trail_from_pips up (12),
     after each FINISHED 5-minute candle its stop is moved at IG to a tenth of a pip beyond the last
     bounce.trail_candles (3) finished candles (a sell: above their highest buy price; a buy: below their lowest
     sell price), only ever closer than the stop IG holds (TradeManager.on_bar with finished=True); from then on
     the stop at IG is there. The order sender sends the nearest level IG allows if the rule's level is on the
     wrong side of IG's price or inside IG's minimum stop distance (owner, 17 November 2026). Live, each move counts
     only once IG confirms it ("stop moved"); if IG does not confirm it the old stop stays ("stop not moved") and the
     move is tried again after orders.close_retry_seconds, up to orders.stop_move_attempts (3) in all; then the bot
     gives up on that level (one alert to the owner) and works the trail out again after the next finished candle.
     A later candle's level replaces one still waiting (owner, 17 November 2026).
     Johnny's exit for emerging-trend trades (owner, 21 November 2026; switch EMERGING_LADDER, on if left out;
     [emerging_ladder]): a trade opened while the analyser said "emerging trend" (up or down, as recorded on the trade
     at open; every strategy) has its stop at IG moved to +5 once it is +10, and to +10 once it is +15 (pips as IG
     closes it, from the fill). Checked after every price (each tick live, each candle in a replay), from the best
     pips reached so far. It goes through the same stop-move path as the trail (_move_stop: the nearest level IG
     allows, counted only once IG confirms it, 3 attempts then given up until the next finished candle). A level is
     asked for once; it is asked for again only at a new step, or after the next finished candle if IG's stop is not
     there yet (the nearest level IG allowed, or a move given up), at the trail's pace. Never
     backwards, and whichever stop is tighter wins: the ladder moves only to a level closer than the stop IG holds and
     than a move still waiting, and a trail level looser than the ladder's is not sent. The take profit is unchanged.
     EMERGING_LADDER_EXCLUDES_EMA_PULLBACK (owner, 15 December 2026: PR-2 of profit_retention_investigation_20261215.md;
     off if left out): the EMA pullback is left out of the ladder, whatever state it opened in (plan(): ladder False, the same
     opt-out a strategy can give through `exits`); its stop, take profit and TP100 lock are unchanged, and every other
     strategy keeps the ladder exactly as before.
     RANGE_TRADE_NO_EMERGING_LADDER (owner, 21 December 2026: R3 of range_trade_recovery_design_20261220.md; off if
     left out): the range trade is left out of the ladder the same way (plan(): ladder False); every other strategy
     unchanged.
     Every confirmed stop move (trail or ladder) is kept on the trade (ManagedTrade.stop_moves) and recorded;
  3. the range trade's half close at the opposite band (range_trade.close_percent_at_opposite_band, 50%),
     the band as it stood at the last finished candle; the bot closes that part;
     3b. a strategy's own targets, worked out by the strategy when the trade opens and given to plan() as `exits`
     (owner, 7 December 2026): IG's take profit, a half close by the bot once
     half_at_pips up, and break-even (break_even_after, the same path as the bounce's) once that many pips up. The
     trade manager does not know where they come from. Options a strategy may also give (owner, 9 December 2026:
     exit corrections D-1 to D-7), each False unless given: "targets_on_chart" (a sell's half and take profit count
     as reached on the chart's sell price, and the bot closes at market at the buy price then; IG's limit stays),
     "break_even_on_chart" (its break-even counts on the chart's sell price), "room_wait" (live: inside IG's minimum
     stop distance a stop move waits for room instead of failing; _step_stop);
  4. the take profit at IG (strategies.common.take_profit_pips: 100 on a big-news day or in a trend day's
     direction where the design gives it);
  5. the close on a confirmed rejection at a level against the trade (the analyser's rejection part: a bounce
     the other way at a level that counts), only for the strategies the design says (the range trade; not while
     RANGE_TRADE_NO_ANALYSER_LEVEL_CLOSE is on, owner 21 December 2026: R2) (strategies.common.closed_on_level_rejection),
     from the bar after the entry bar, at the rejection's trigger. Not for a trade in the day's expected news direction on a day with big news (design 2.4 and 4:
     the expected news direction takes precedence).
Prices: a buy closes on the sell price, a sell on the buy price; pips are from the price the trade opened at.
The stop and take profit are IG's: the manager records them (in a replay or a paper trade it fills them as IG
would); it never sends a close for them. Live, it asks the order sender to confirm with IG that IG closed the
trade, and the trade stays open until IG has; the record then has IG's own level and time.
Live, a close the bot sends counts only once IG confirms it (owner, 10 November 2026): if the order sender reports
it refused or unclear, the trade is put back exactly as it was before that bar (a close not done is recorded, never
a close), and the close is tried again after orders.close_retry_seconds. If IG had already closed the position
(the order sender's "gone at IG", also from its regular check of IG's open positions), the trade is finished as
"closed at IG" at IG's own level and time.
"Watching a level" (design 4): a trade the close on a rejection applies to is watching a level while the
analyser's rejection part has a setup running against it at a level that counts (after its pierce, before it
triggers, is cancelled or expires). It goes back to hold when there is none.
Every decision is recorded in trade_manager.folder/<PAIR>/decisions.jsonl. Each open trade's best pips reached so
far, its half close and whether it is watching a level are saved in trade_manager.folder/<PAIR>/open_trades.json
whenever they change, and restored after a restart (restore()), so the slow grind's lock and the rest carry on.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path
from typing import Any

from analyser.states import EMERGING, switch_on
from trade_manager.strategy_policy import POLICIES, revised, apply_plan
from strategies.common import (BOLLINGER_BOUNCE_5M, BUY, EMA_PULLBACK, LEVEL_REVERSAL, RANGE_TRADE, SELL, TICK_STRATEGIES,
                               closed_on_level_rejection, forced_close_at, profit_lock,
                               take_profit_pips, trail)
from zoneinfo import ZoneInfo
UK_TZ = ZoneInfo("Europe/London")

UTC = timezone.utc
# The decisions (design 4: hold, half close, close, forced close, stopped by IG, take profit hit at IG).
HOLD, HALF_CLOSE, CLOSE, FORCED_CLOSE, STOPPED_BY_IG, TAKE_PROFIT_AT_IG, WATCHING = (
    "hold", "half close", "close", "forced close", "stopped by IG", "take profit hit at IG", "watching a level")
# Live only: IG closed the position without the bot (found by the order sender: IG's level and time), and a
# close the bot sent that IG did not confirm (the trade stays open; recorded, never a close).
CLOSED_AT_IG, CLOSE_NOT_DONE = "closed at IG", "close not done"
# The Bollinger bounce's stop moved at IG by its trail, and a move IG did not confirm (owner, 15 November 2026).
STOP_MOVED, STOP_NOT_MOVED = "stop moved", "stop not moved"
# A stop move waiting for room inside IG's minimum stop distance, not a failure (owner, 9 December 2026: D-5), and the
# order sender's answer for it.
STOP_WAITING, ROOM_WAIT = "stop waiting for room", "waiting for room"
# Who asked for a stop move: a strategy's trail, or Johnny's emerging-trend ladder (owner, 21 November 2026).
BY_TRAIL, BY_LADDER = "trail", "emerging ladder"
# Live only: the owner closed it by hand at IG (IG's channel SYSTEM or WEB, not at the stop or take profit; owner,
# 11 November 2026, WEB 23 November 2026). Kept apart from the bot's own exits in the records, the dashboard and the summaries.
CLOSED_BY_OWNER = "closed by owner"
GONE = ("gone at IG", CLOSED_BY_OWNER)
BOT_CLOSES = (HALF_CLOSE, CLOSE, FORCED_CLOSE)
# Projection R1 (owner, 16 December 2026: 082760d decision A): a part step the order sender did not send because the
# part, or what it would leave open, is under the broker's smallest stake (orders/sender.py PART_SKIPPED); recorded,
# never retried. The order sender's answer for it has the same name.
PART_SKIPPED = "part skipped"
BY_PROTECTION = "projected intermediate protection"
IG_CLOSES = (STOPPED_BY_IG, TAKE_PROFIT_AT_IG)


@dataclass
class Bar:
    """A price bar with both of IG's prices: a 5-minute candle, or a single tick (all four the same)."""
    start: datetime
    buy_open: Decimal
    buy_high: Decimal
    buy_low: Decimal
    buy_close: Decimal
    sell_open: Decimal
    sell_high: Decimal
    sell_low: Decimal
    sell_close: Decimal

    @classmethod
    def of(cls, c: Any) -> "Bar":
        return cls(c.start, c.buy_open, c.buy_high, c.buy_low, c.buy_close, c.sell_open, c.sell_high, c.sell_low,
                   c.sell_close)


@dataclass
class Rejection:
    """A confirmed rejection at a level from the analyser's rejection part: its direction (sell: rejected
    from above) and its trigger price (the chart, sell, price)."""
    direction: str
    price: Decimal
    levels: str = ""


@dataclass
class Decision:
    kind: str
    price: Decimal | None = None        # the closing-side price
    pips: Decimal | None = None         # for this part
    why: str = ""
    part: Decimal = Decimal(1)          # the share of the trade this decision closes
    at: datetime | None = None          # the start of the bar it was made on
    step: str | None = None             # projection R1: the part step this half close is (None: every other)


@dataclass
class ManagedTrade:
    reference: str
    strategy: str
    direction: str
    opened_at: datetime                 # the start of the bar it opened in
    entry_price: Decimal                # the strategy's entry price (chart, sell price)
    fill: Decimal                       # the price it opened at (IG's level)
    stop_pips: Decimal                  # its stop's distance from the fill
    take_profit_pips: Decimal | None    # None: no take profit (the tick strategies; owner, 11 December 2026)
    close_at: datetime                  # its scheduled close
    close_why: str
    lock: tuple[int, int] | None
    level_close: bool
    band_close: Decimal                 # the share closed at the opposite band (0: none, 1: all of it)
    news_direction: str | None          # the day's expected news direction (buy or sell), if any
    best: Decimal | None = None         # the best pips reached in earlier bars
    bars: int = 0
    half_done: bool = False
    half_pips: Decimal | None = None
    half_share: Decimal = Decimal("0.5")
    state: str = HOLD
    watching: bool = False
    expected_at_ig: tuple | None = None     # live: IG's stop or take profit expected, not yet confirmed
    retry_close_at: datetime | None = None  # live: a close IG did not confirm is tried again from this time
    close_attempts: int = 0                 # live: closes sent that IG did not confirm
    half_retry_at: datetime | None = None   # live: a half close not done is tried again from this time (its own
                                            # timer: a failed half close never holds back a full close; 7 Dec 2026)
    half_attempts: int = 0                  # live: half closes sent that IG did not confirm
    trail_from: Decimal | None = None       # the bounce: its stop trails once this many pips up
    break_even_after: Decimal | None = None  # Step 3's bounce: its stop moves to break-even once this many pips up
    trail_candles: int = 3                  # ... beyond the last this many finished candles
    stop_level: Decimal | None = None       # its stop at IG as a price once moved (confirmed); None: not moved
    trail_want: Decimal | None = None       # a stop move not yet confirmed by IG
    retry_move_at: datetime | None = None   # live: a stop move IG did not confirm is tried again from this time
    move_attempts: int = 0                  # live: stop moves IG did not confirm (for the level waiting)
    decisions: list[Decision] = field(default_factory=list)
    market_state: str | None = None         # the analyser's state when it opened, as recorded ("emerging trend up")
    want_by: str | None = None              # who asked for the stop move waiting (BY_TRAIL or BY_LADDER)
    want_why: str | None = None             # ... and why
    ladder_asked: Decimal | None = None     # the ladder's level last asked for: asked again only for a new step, or
                                            # after the next finished candle (as the trail's pace)
    stop_moves: list[dict] = field(default_factory=list)   # every confirmed stop move (owner, 21 November 2026)
    ladder: bool = True                     # False: a strategy's own exits leave out the emerging-trend ladder
    half_at_pips: Decimal | None = None     # a strategy's own half-close target: half closed once this many pips up,
                                            # the rest to IG's take profit (given by plan()'s `exits`; 7 December 2026)
    premise: dict | None = None             # REGIME_MANAGEMENT (Phase 5, M-1): its structural premise, destination and
                                            # invalidation, recorded at entry (analyser/regime.py premise), and how far
                                            # it has got (arrived, done); saved and restored with the trade
    structure_pending: str | None = None    # live: a structural half close IG did not confirm, tried again (M-6)
    # A strategy's own exit options (given by plan()'s `exits`; owner, 9 December 2026, exit corrections D-1 to D-7):
    targets_on_chart: bool = False          # a sell's half and take profit count as reached on the chart's sell price
                                            # (the bid), and the bot closes at market at the buy price quoted then
    break_even_on_chart: bool = False       # its break-even counts on the chart's sell price
    best_chart: Decimal | None = None       # the best pips reached on the chart's sell price (only with either above)
    room_wait: bool = False                 # live: IG's minimum stop distance is a wait for room, not a failure
    room_gap: Decimal | None = None         # ... IG's minimum stop distance (points) as last seen
    room_level: Decimal | None = None       # ... the level IG's room allowed at the last wait: asked again only beyond it
    room_waiting: bool = False              # ... a wait recorded (once) and not yet over
    step_sent_at: datetime | None = None    # ... when the last step short of the wanted level was sent
    lock_eligible_from: datetime | None = None  # first price/bar start eligible for the profit lock; saved on restart
    # Projection R1 (owner, 16 December 2026: 082760d decision A; the strategy's own switch, off if left out): an
    # ordered list of part steps given by plan()'s `exits` "partials" (worked out by the strategy): {"step", "at_pips", "share" (of the original stake), "break_even", "protect"}. None: every other trade,
    # and a trade without them (the single half close exactly as before).
    partials: list | None = None
    parts_done: dict = field(default_factory=dict)      # step -> {"price", "pips", "share", "at", "why"} or
                                                        # {"skipped": True, "why"}; saved and restored with the trade
    part_retry_at: dict = field(default_factory=dict)   # live: step -> a part IG did not confirm is tried again from then
    part_attempts: int = 0                              # live: part closes sent that IG did not confirm
    protect: dict | None = None             # R1 step 2, armed once the step with "protect" is done: {"level", "target",
                                            # "beyond_pips", "armed_at", "last_hour", "done"}; saved and restored

    policy_move_attempted_at: datetime | None = None
    policy_exit_pending: str | None = None
    management_policy: str | None = None
    direct_state: dict | None = None  # direct movement lifecycle, saved with existing open-trade state

    @property
    def open(self) -> bool:
        return self.state in (HOLD, HALF_CLOSE)

    @property
    def decision(self) -> str:
        """The trade's decision now (design 4): hold, watching a level, half close (done), or how it closed."""
        return WATCHING if (self.open and self.watching) else self.state

    def total_pips(self) -> Decimal | None:
        """The whole trade's pips once closed (the half close's share included; with R1's part steps, each part at its
        own share and the rest at its share)."""
        last = self.decisions[-1] if self.decisions else None
        if last is None or self.open:
            return None
        if self.parts_done and self.parts_closed():
            if last.pips is None or any(p.get("pips") is None for p in self.parts_closed()):
                return None
            got = sum((Decimal(p["pips"]) * Decimal(p["share"]) for p in self.parts_closed()), Decimal(0))
            return got + last.pips * self.rest_share()
        if self.half_pips is None:
            return last.pips
        return self.half_pips * self.half_share + last.pips * (1 - self.half_share)

    def parts_closed(self) -> list[dict]:
        """R1: the part steps closed (not skipped), in the order of the steps."""
        order = [p["step"] for p in (self.partials or [])]
        done = [(k, v) for k, v in self.parts_done.items() if not v.get("skipped")]
        done.sort(key=lambda kv: order.index(kv[0]) if kv[0] in order else len(order))
        return [dict(v, step=k) for k, v in done]

    def rest_share(self) -> Decimal:
        """The share of the original trade still open: 1, or after the half close 1 less its share (as before); with
        R1's part steps, 1 less every part closed."""
        if self.partials is None and not self.parts_done:
            return (1 - self.half_share) if self.half_done else Decimal(1)
        return Decimal(1) - sum((Decimal(p["share"]) for p in self.parts_closed()), Decimal(0))


def day_news_direction(settings: Any, pair: str, t: datetime, calendar: list | None = None) -> str | None:
    """The expected news direction of t's UK day (design 2.4): the first big release time of the day with an
    expected direction, as buy (up) or sell (down); None on a day without one."""
    from datetime import datetime as dt, time as tm, timedelta
    from zoneinfo import ZoneInfo
    from news.calendar import time_directions
    tz = settings.hours.timezone
    uk = ZoneInfo(tz) if isinstance(tz, str) else tz
    day = t.astimezone(uk).date()
    start = dt.combine(day, tm(0, 0), tzinfo=uk).astimezone(UTC)
    end = dt.combine(day + timedelta(days=1), tm(0, 0), tzinfo=uk).astimezone(UTC)
    for td in time_directions(settings, pair, start, end, calendar):
        if td.direction in ("up", "down"):
            return BUY if td.direction == "up" else SELL
    return None


def plan(settings: Any, reference: str, strategy: str, direction: str, opened_at: datetime, entry_price: Decimal,
         fill: Decimal, stop_pips: Decimal, calendar: list | None = None, trend_day: str | None = None,
         market_state: str | None = None, exits: dict | None = None,
         management_policy: str | None = None) -> ManagedTrade:
    """A trade's exits, worked out when it opens. `market_state`: the analyser's state recorded on the trade when it
    opened (e.g. "emerging trend down"), for the emerging-trend ladder. `exits`: a strategy's own targets in pips from
    the fill ("take_profit_pips", "half_at_pips", "break_even_after"; 3b), replacing the settings' ones, and
    "ladder": False to leave out the emerging-trend ladder."""
    from news.calendar import big_news_windows
    from datetime import timedelta
    pair = settings.market.pair
    tp = take_profit_pips(settings, strategy, opened_at, pair, calendar, direction=direction, trend_day=trend_day)
    close_at = forced_close_at(settings, strategy, opened_at)
    why = f"{settings.hours.close_all_trades_at:%H:%M} UK close"
    if strategy in TICK_STRATEGIES and close_at < forced_close_at(settings, LEVEL_REVERSAL, opened_at):
        why = f"the {strategy} close ({close_at.astimezone(UK_TZ):%H:%M} UK)"
    windows = big_news_windows(settings, pair, opened_at, close_at + timedelta(minutes=1), calendar)
    news = [w.close_open_trades_at for w in windows if w.close_open_trades_at > opened_at]     # every strategy
    if news and min(news) < close_at:
        close_at, why = min(news), "closed 15 minutes before big news"
    t = ManagedTrade(reference, strategy, direction, opened_at, Decimal(entry_price), Decimal(fill), Decimal(stop_pips),
                     None if tp is None else Decimal(tp), close_at, why, profit_lock(settings, strategy, tp), closed_on_level_rejection(strategy, settings),
                     band_close_share(settings, strategy), day_news_direction(settings, pair, opened_at, calendar),
                     trail_from=trail_from(settings, strategy), trail_candles=_trail_candles(settings, strategy),
                     break_even_after=break_even_after(settings, strategy),
                     market_state=market_state)
    for k in ("take_profit_pips", "half_at_pips", "break_even_after"):
        if exits and k in exits:
            setattr(t, k, None if exits[k] is None else Decimal(str(exits[k])))
    from strategies.common import DIRECT_MOVEMENT
    if (exits and exits.get("ladder") is False) or strategy in TICK_STRATEGIES or strategy == DIRECT_MOVEMENT:
        t.ladder = False                                # the tick strategies: their own exits only
    if strategy == EMA_PULLBACK and switch_on(settings, "emerging_ladder_excludes_ema_pullback"):
        t.ladder = False                                # PR-2 (owner, 15 December 2026): no ladder for the EMA pullback
    if strategy == RANGE_TRADE and switch_on(settings, "range_trade_no_emerging_ladder"):
        t.ladder = False                                # R3 (owner, 21 December 2026): no ladder for the range trade
    for k in ("targets_on_chart", "break_even_on_chart", "room_wait"):
        if exits and exits.get(k):
            setattr(t, k, True)
    if exits and exits.get("partials"):               # projection R1 (082760d)
        t.partials = [dict(p, at_pips=Decimal(str(p["at_pips"])), share=Decimal(str(p["share"])))
                      for p in exits["partials"]]
    return apply_plan(t, management_policy)


def trail_from(settings: Any, strategy: str) -> Decimal | None:
    """The pips in profit after which a trade's stop trails behind the last candles (strategies.common.trail):
    bounce.trail_from_pips for the Bollinger bounce (owner, 15 November 2026: 12), and each session strategy's own
    trail_from_pips (owner, 16 November 2026: 12); None for every other strategy (the first build's bounce,
    Bollinger bounce 5m, has no trail, as on 9 November 2026)."""
    got = trail(settings, strategy)
    return None if got is None else got[0]


def band_close_share(settings: Any, strategy: str) -> Decimal:
    """The share of a trade closed at the opposite Bollinger band (owner, 11 November 2026; Step 3, restored 6 December
    2026): the range trade's range_trade.close_percent_at_opposite_band (100: in full), Step 3's Bollinger bounce
    (Bollinger bounce 5m) bounce.close_percent_at_opposite_band (50: half, the rest to its normal exits); 0 for every
    other strategy."""
    if strategy == RANGE_TRADE:
        return Decimal(settings.range_trade.close_percent_at_opposite_band) / 100
    if strategy == BOLLINGER_BOUNCE_5M:
        return Decimal(settings.bounce.close_percent_at_opposite_band) / 100
    return Decimal(0)


def break_even_after(settings: Any, strategy: str) -> Decimal | None:
    """The pips in profit after which a trade's stop moves to break-even at IG: bounce.break_even_after_pips for
    Step 3's Bollinger bounce (Bollinger bounce 5m; owner, 13 November 2026: 6; restored 6 December 2026); None for
    every other strategy, or when the setting is 0."""
    if strategy != BOLLINGER_BOUNCE_5M:
        return None
    pips = Decimal(str(settings.bounce.break_even_after_pips))
    return pips if pips > 0 else None


def _trail_candles(settings: Any, strategy: str) -> int:
    """How many finished candles the trail looks back over (3); the bounce's for a strategy without a trail."""
    got = trail(settings, strategy)
    return int(settings.bounce.trail_candles) if got is None else got[1]


def ladder_applies(settings: Any, t: ManagedTrade) -> bool:
    """Johnny's emerging-trend ladder runs this trade: the switch is on and the trade opened in "emerging trend"."""
    return (bool(getattr(settings.switches, "emerging_ladder", False)) and t.ladder
            and (t.market_state or "").startswith(EMERGING))


def ladder_stop_pips(settings: Any, t: ManagedTrade) -> Decimal | None:
    """The ladder's stop, in pips up from the fill, for the best pips reached so far: second_stop_pips once
    second_from_pips up, first_stop_pips once first_from_pips up, otherwise None."""
    if t.best is None or not ladder_applies(settings, t):
        return None
    el = settings.emerging_ladder
    if t.best >= Decimal(el.second_from_pips):
        return Decimal(el.second_stop_pips)
    if t.best >= Decimal(el.first_from_pips):
        return Decimal(el.first_stop_pips)
    return None


def _closer(direction: str, a: Decimal, b: Decimal) -> bool:
    """Stop level a is tighter (closer to the price, in the trade's favour) than b."""
    return a < b if direction == SELL else a > b


def step(settings: Any, t: ManagedTrade, bar: Bar, band: tuple[Decimal, Decimal] | None = None,
         rejections: list[Rejection] = (), *, finished: bool = True) -> list[Decision]:
    """One bar for one open trade: the decisions it brings (empty: hold). `band` is the (upper, lower)
    Bollinger band at the last finished candle; `rejections` the analyser's confirmed rejections at levels
    that triggered in this bar. `finished`: a full 5-minute candle rather than an individual live price."""
    if not t.open:
        return []
    ppp = Decimal(settings.market.points_per_pip)
    sell = t.direction == SELL
    side = "buy" if sell else "sell"                                  # the price it closes on
    g = lambda name: Decimal(getattr(bar, f"{side}_{name}"))          # noqa: E731
    pips = lambda v: ((t.fill - v) if sell else (v - t.fill)) / ppp    # noqa: E731
    first = t.bars == 0
    t.bars += 1
    out: list[Decision] = []

    def finish(kind: str, price: Decimal, why: str) -> list[Decision]:
        d = Decision(kind, price, pips(price), why, t.rest_share(), bar.start)
        t.decisions.append(d)
        t.state = kind
        out.append(d)
        return out

    if not first and bar.start >= t.close_at:                          # 1. the scheduled close
        return finish(FORCED_CLOSE, g("open"), t.close_why)
    level = -t.stop_pips                                               # 2. the stop at IG, or the lock
    if t.stop_level is not None:                                       # the bounce's stop moved by its trail
        level = max(level, pips(t.stop_level))
    # The finished candle is delivered after its live ticks, but its high/low may be from BEFORE the
    # tick that armed the lock. Use event time, not processing order, to decide eligibility.
    locked = (t.lock is not None and t.best is not None and t.best >= t.lock[0]
              and (t.lock_eligible_from is None or bar.start >= t.lock_eligible_from))
    if locked:
        level = max(level, Decimal(t.lock[1]))
    worst = pips(g("high") if sell else g("low"))
    best = pips(g("low") if sell else g("high"))
    chart = t.targets_on_chart or t.break_even_on_chart
    best_chart = pips(Decimal(bar.sell_low if sell else bar.sell_high)) if chart else None
    by_chart = t.targets_on_chart and sell

    def on_chart(target: Decimal) -> Decimal:
        """A sell's close once the chart's sell price reaches `target` pips up: at the buy price then (the bar's own
        spread at its open in a candle; a single price live), or at the open if the bar opened past it."""
        at = t.fill - target * ppp
        if Decimal(bar.sell_open) <= at:
            return g("open")
        tenth = ppp / 10
        raw = at + (Decimal(bar.buy_open) - Decimal(bar.sell_open))
        return (raw / tenth).to_integral_value(ROUND_CEILING) * tenth

    hit = worst <= level
    if first:
        opened_past = (bar.sell_open <= t.entry_price) if sell else (bar.sell_open >= t.entry_price)
        hit = hit and (opened_past or pips(g("close")) <= -t.stop_pips)
    if hit:
        at_open = pips(g("open"))
        fill_pips = at_open if (not first and at_open <= level) else level
        price = (t.fill - fill_pips * ppp) if sell else (t.fill + fill_pips * ppp)
        if locked and level > 0:
            return finish(CLOSE, price, f"the profit lock: back to {t.lock[1]} pips up after {t.lock[0]} up")
        return finish(STOPPED_BY_IG, price, f"the stop at IG (trailed to {t.stop_level})"
                      if t.stop_level is not None and level == pips(t.stop_level) else "the stop at IG")
    if t.band_close > 0 and not t.half_done and band is not None:      # 3. the close at the opposite band (Step 3)
        upper, lower = (Decimal(x) for x in band)
        b = lower if sell else upper
        reached = (bar.sell_low <= b) if sell else (bar.sell_high >= b)
        if reached:
            if (bar.sell_open <= b) if sell else (bar.sell_open >= b):
                price = g("open")                                       # opened past it: closed at the open
            else:
                step_ = ppp / 10                                        # IG quotes a tenth of a pip
                raw = (b + (bar.buy_open - bar.sell_open)) if sell else b   # the band is a sell price
                price = (raw / step_).to_integral_value(ROUND_CEILING if sell else ROUND_FLOOR) * step_
            if t.band_close >= 1:
                return finish(CLOSE, price, "the opposite Bollinger band")
            share = t.band_close
            d = Decision(HALF_CLOSE, price, pips(price), "the opposite Bollinger band", share, bar.start)
            t.half_done, t.half_pips, t.half_share, t.state = True, d.pips, share, HALF_CLOSE
            t.decisions.append(d)
            out.append(d)
    if t.half_at_pips is not None and not t.half_done and \
            (best_chart if by_chart else best) >= t.half_at_pips:      # 3b. a strategy's own half close target
        why = "its half-close target (the rest to its take profit)"
        if by_chart:
            price = on_chart(t.half_at_pips)
            why += " reached on the chart's sell price; closed at the buy price"
        else:
            price = (t.fill - t.half_at_pips * ppp) if sell else (t.fill + t.half_at_pips * ppp)
            if (g("open") <= price) if sell else (g("open") >= price):
                price = g("open")                                       # opened past it: closed at the open
        share = Decimal("0.5")
        d = Decision(HALF_CLOSE, price, pips(price), why, share, bar.start)
        t.half_done, t.half_pips, t.half_share, t.state = True, d.pips, share, HALF_CLOSE
        t.decisions.append(d)
        out.append(d)
    for p in t.partials or ():                                         # 3c. R1's part steps, in order (082760d)
        if p["step"] in t.parts_done:
            continue
        if (best_chart if by_chart else best) < p["at_pips"]:
            break                                                       # a later step waits for this one
        why = f"its {p['step']} part target ({p['at_pips']} pips; {p['share']} of the trade)"
        if by_chart:
            price = on_chart(p["at_pips"])
            why += " reached on the chart's sell price; closed at the buy price"
        else:
            price = (t.fill - p["at_pips"] * ppp) if sell else (t.fill + p["at_pips"] * ppp)
            if (g("open") <= price) if sell else (g("open") >= price):
                price = g("open")                                       # opened past it: closed at the open
        d = Decision(HALF_CLOSE, price, pips(price), why, p["share"], bar.start, step=p["step"])
        t.parts_done = {**t.parts_done, p["step"]: _part_entry(d)}     # replaced, never changed in place (_before)
        t.state = HALF_CLOSE
        t.decisions.append(d)
        out.append(d)
    if by_chart and t.take_profit_pips is not None and best_chart >= t.take_profit_pips:                  # 4. its take profit destination reached on
        return finish(CLOSE, on_chart(t.take_profit_pips),             # the chart: the bot closes (IG's limit stays)
                      f"its take profit destination ({t.take_profit_pips} pips) reached on the chart's sell price; "
                      f"closed at the buy price")
    if t.take_profit_pips is not None and best >= t.take_profit_pips:  # 4. the take profit at IG (none: no TP)
        price = (t.fill - t.take_profit_pips * ppp) if sell else (t.fill + t.take_profit_pips * ppp)
        return finish(TAKE_PROFIT_AT_IG, price, f"the take profit at IG ({t.take_profit_pips} pips)")
    if t.level_close and not first and t.news_direction != t.direction:   # 5. a rejection at a level against it
        against = BUY if sell else SELL
        got = [r for r in rejections if r.direction == against]
        if got:
            r = got[0]
            price = r.price + (bar.buy_open - bar.sell_open) if sell else r.price
            return finish(CLOSE, price, f"a confirmed rejection at a level: {r.levels}")
    if t.lock is not None and (t.best is None or t.best < t.lock[0]) and best >= t.lock[0]:
        # A candle only proves the threshold was reached by its end; a tick proves it at its own
        # time. A strictly later tick can trigger even within the same candle.
        t.lock_eligible_from = bar.start + (timedelta(minutes=5) if finished else timedelta(microseconds=1))
    t.best = best if t.best is None else max(t.best, best)
    if best_chart is not None:
        t.best_chart = best_chart if t.best_chart is None else max(t.best_chart, best_chart)
    return out


def _part_entry(d: Decision) -> dict:
    """R1: a part step closed, as saved with the trade (strings, so open_trades.json keeps it as it is)."""
    return {"price": None if d.price is None else str(d.price), "pips": None if d.pips is None else str(d.pips),
            "share": str(d.part), "at": None if d.at is None else d.at.strftime("%Y-%m-%dT%H:%M:%SZ"), "why": d.why}


class TradeManager:
    """Keeps the open trades, takes each bar, and tells the order sender to close (in full or by half).
    The stop and take profit are IG's: recorded, never sent."""

    def __init__(self, settings: Any, sender: Any, *, now: Any = lambda: datetime.now(UTC), ig_confirms: bool = False):
        """`ig_confirms`: live trades, where IG's stop and take profit close the trade only once the order sender
        has confirmed it with IG (otherwise, in a replay or for paper trades, the manager's decision closes it)."""
        self.s, self.sender, self.now, self.ig_confirms = settings, sender, now, ig_confirms
        self.trades: dict[str, ManagedTrade] = {}
        self.folder = Path(settings.trade_manager.folder) / settings.market.pair
        self.journal = self.folder / "decisions.jsonl"
        self.state_file = self.folder / "open_trades.json"
        self._saved: dict = {}
        self._policy_move_at = None
        self.recent: list[Bar] = []                     # the last finished 5-minute candles (the bounce's trail)
        self.on_decision = None                         # the records (trading/engine.py): (trade, decision, answer)
        self._quote: tuple[Decimal, Decimal] | None = None   # the latest (sell, buy) prices given to on_bar

    def _record(self, t: ManagedTrade, d: Decision, sent: Any = None) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        row = {"time_utc": self.now().strftime("%Y-%m-%dT%H:%M:%SZ"), "reference": t.reference, "strategy": t.strategy,
               "decision": d.kind, "price": str(d.price) if d.price is not None else None,
               "pips": str(d.pips) if d.pips is not None else None, "part": str(d.part), "why": d.why}
        if d.step is not None:                          # R1: which part step (082760d); every other row as before
            row["step"] = d.step
        if sent is not None:
            row["order_sender"] = getattr(sent, "what", str(sent))
        with self.journal.open("a") as f:
            f.write(json.dumps(row) + "\n")
        if self.on_decision is not None:
            self.on_decision(t, d, sent)

    def add(self, t: ManagedTrade) -> None:
        self.trades[t.reference] = t
        self.save_state()

    @staticmethod
    def _snapshot(t: ManagedTrade) -> dict:
        return {"best": None if t.best is None else str(t.best), "bars": t.bars, "half_done": t.half_done,
                "half_pips": None if t.half_pips is None else str(t.half_pips), "half_share": str(t.half_share),
                "watching": t.watching, "opened_at": t.opened_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "stop_moves": list(t.stop_moves)} | ({"premise": t.premise} if t.premise else {}) \
            | ({"best_chart": str(t.best_chart)} if t.best_chart is not None else {}) \
            | ({"lock_eligible_from": t.lock_eligible_from.isoformat()} if t.lock_eligible_from is not None else {}) \
            | ({"parts": dict(t.parts_done)} if t.parts_done else {}) \
            | ({"protect": dict(t.protect)} if t.protect else {}) \
            | ({"direct_state": t.direct_state} if t.direct_state else {}) \
            | ({"policy_exit_pending": t.policy_exit_pending, "management_policy": t.management_policy} if revised(t) else {})

    def save_state(self) -> None:
        """Save each open trade's best pips so far, half close and watching (only when something changed)."""
        now = {ref: self._snapshot(t) for ref, t in self.trades.items() if t.open}
        if now == self._saved:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(now, indent=1) + "\n")
        tmp.replace(self.state_file)
        self._saved = now

    def load_state(self) -> dict:
        """What was saved for the open trades (read once at start-up, before any trade is added)."""
        try:
            return json.loads(self.state_file.read_text())
        except (FileNotFoundError, ValueError):
            return {}

    def restore(self, t: ManagedTrade, saved_all: dict | None = None) -> bool:
        """After a restart: give a trade back its saved best pips, half close and watching. False if none saved."""
        saved = (saved_all if saved_all is not None else self.load_state()).get(t.reference)
        if not saved:
            return False
        t.best = None if saved["best"] is None else Decimal(saved["best"])
        if saved.get("lock_eligible_from") is not None:
            t.lock_eligible_from = datetime.fromisoformat(saved["lock_eligible_from"])
        elif t.lock is not None and t.best is not None and t.best >= t.lock[0]:
            # Legacy state knows the lock armed, not when. Keep the lock for new prices, but do
            # not infer a retracement from a candle that started before this restart.
            t.lock_eligible_from = self.now()
        t.bars = max(int(saved["bars"]), 1)
        t.half_done = bool(saved["half_done"])
        t.half_pips = None if saved["half_pips"] is None else Decimal(saved["half_pips"])
        t.half_share = Decimal(saved["half_share"])
        t.watching = bool(saved["watching"])
        t.stop_moves = list(saved.get("stop_moves") or [])
        t.premise = saved.get("premise")
        t.direct_state = saved.get("direct_state")
        if revised(t):
            t.policy_exit_pending = saved.get("policy_exit_pending")
        if saved.get("best_chart") is not None:
            t.best_chart = Decimal(saved["best_chart"])
        if saved.get("parts"):                          # R1: each part step done (or skipped) is never asked again
            t.parts_done = {k: dict(v) for k, v in saved["parts"].items()}
        if saved.get("protect"):                        # R1 step 2: armed, and how far it has got
            t.protect = dict(saved["protect"])
        if t.half_done and t.state == HOLD:
            t.state = HALF_CLOSE
        if t.parts_closed() and t.state == HOLD:
            t.state = HALF_CLOSE
        return True

    def on_policy_tick(self, tick):
        """Executable-side tick exits; paper follows the replay exactly. Live orders require IG confirmation."""
        ppp = Decimal(self.s.market.points_per_pip)
        if not any(t.open and revised(t) for t in self.trades.values()):
            return False
        paper = self.sender.paper
        changed = closed = False
        # Live fairness: never let the oldest position monopolise the shared REST budget.
        trades = self.trades.values() if paper else sorted(self.trades.values(),
            key=lambda t: (t.policy_move_attempted_at is not None, t.policy_move_attempted_at or t.opened_at))
        for t in trades:
            if not t.open or not revised(t):
                continue
            sig = Decimal(1) if t.direction == BUY else Decimal(-1)
            px = tick.sell if sig == 1 else tick.buy
            now_pips = sig * (px - t.fill) / ppp
            stop, target, arm, gap = POLICIES[t.strategy]
            floor = -stop if t.stop_level is None else max(-stop, sig*(t.stop_level-t.fill)/ppp)
            if not paper:
                floor = -t.stop_pips if t.stop_level is None else sig*(t.stop_level-t.fill)/ppp
            # The ideal trail remains armed, even while a broker amendment is delayed.
            ideal = max(floor, -stop)
            if arm is not None and t.best is not None and t.best >= arm:
                ideal = max(floor, t.best-gap)
            kind = why = None
            price = px
            if not paper and t.expected_at_ig is not None:
                continue  # reconcile outstanding broker closure before another request
            if tick.time >= t.close_at:
                kind, why = FORCED_CLOSE, t.close_why
            elif not paper and t.policy_exit_pending:
                kind, why = FORCED_CLOSE, t.policy_exit_pending
            elif now_pips <= floor:
                kind, why = STOPPED_BY_IG, "strategy policy protective stop" if t.stop_level is None else "strategy policy trailing stop"
            elif target is not None and now_pips >= target:
                kind, why = TAKE_PROFIT_AT_IG, "strategy policy take profit"
                price = t.fill + sig * target * ppp
            elif not paper and now_pips <= ideal:
                kind, why = FORCED_CLOSE, "strategy policy trailing stop (software exit while broker amendment pending)"
            if kind is not None:
                d = Decision(kind, price, sig*(price-t.fill)/ppp, why, Decimal(1), tick.time)
                if not paper:
                    if kind not in IG_CLOSES:
                        # Latch a required close even if the next quote rebounds.
                        if t.policy_exit_pending is None:
                            t.policy_exit_pending = why
                            self.save_state()
                        if t.retry_close_at is not None and self.now() < t.retry_close_at:
                            continue
                sent = (self.sender.closed_at_ig(t.reference, kind, price) if kind in IG_CLOSES
                        else self.sender.close(t.reference, why=why, price=price))
                if not paper and getattr(sent, "what", "") in GONE:
                    self._closed_at_ig(t, sent)
                    changed = closed = True
                    continue
                if not sent.ok:
                    if paper:
                        raise RuntimeError(f"Paper close failed for {t.reference}: {sent}")
                    if kind in IG_CLOSES:
                        # Broker confirmed the position is still open, or its status is unclear.
                        # Preserve the trigger even if the quote subsequently rebounds.
                        t.policy_exit_pending = why
                        if getattr(sent, "what", "") == "still open at IG":
                            t.retry_close_at = self.now() + timedelta(seconds=self.s.orders.close_retry_seconds)
                        else:
                            t.expected_at_ig = (kind, price, d)
                    else:
                        t.retry_close_at = self.now() + timedelta(seconds=self.s.orders.close_retry_seconds)
                        self._record(t, Decision(CLOSE_NOT_DONE, price, None, why), sent)
                    changed = True
                    continue
                t.state = kind
                t.decisions.append(d)
                if not paper:
                    d = self._at_igs_level(t, d, sent)
                self._record(t, d, sent)
                changed = closed = True
                continue
            before = t.best
            t.best = now_pips if before is None else max(before, now_pips)
            if not paper and t.best != before:
                changed = True  # persist the high-water mark, not just confirmed amendments
            if arm is not None and t.best >= arm:
                want = t.fill + sig * (t.best-gap)*ppp
                if sig*(want-t.fill)/ppp > floor:
                    if not paper:
                        # Coalesce broker amendments globally; preserve the ideal trail in software.
                        now = self.now()
                        if ((self._policy_move_at is not None and now < self._policy_move_at)
                                or (t.retry_move_at is not None and now < t.retry_move_at)):
                            continue
                        self._policy_move_at = now + timedelta(seconds=max(1, self.s.orders.close_retry_seconds))
                        t.policy_move_attempted_at = now
                    t.trail_want = want
                    t.want_by = BY_TRAIL
                    t.want_why = "strategy policy: 20 pip trail armed at +20 pips"
                    self._move_stop(t)
                    if paper and t.stop_level != want:
                        raise RuntimeError(f"Paper stop not confirmed for {t.reference}: {want}")
                    if not paper and t.trail_want is None and t.stop_level != want:
                        # A refused / constrained amendment must not create a request storm.
                        t.retry_move_at = self.now() + timedelta(minutes=5)
                    changed = True
        if changed:
            self.save_state()
        return closed

    def on_bar(self, bar: Bar, band: tuple[Decimal, Decimal] | None = None, rejections: list[Rejection] = (),
               watching: set[str] | frozenset = frozenset(), only: list[str] | None = None,
               finished: bool = False) -> list[tuple[ManagedTrade, Decision]]:
        """One bar for every open trade (or only the references given). `watching`: the directions (buy, sell) of
        the analyser's rejection setups running at levels that count, after this bar. `finished`: the bar is a
        finished 5-minute candle (not a live price): after it, the bounce's trail is moved."""
        done = []
        self._quote = (Decimal(bar.sell_close), Decimal(bar.buy_close))     # the latest prices (room for a stop)
        for t in [t for t in self.trades.values() if t.open and not revised(t) and (only is None or t.reference in only)]:
            self._break_even(t)
            self._move_stop(t)
            before = self._before(t)
            kept: list[Decision] = []                   # bot closes IG confirmed in this bar (a half close)
            decided = step(self.s, t, bar, band, rejections, finished=finished)
            held_parts = False                          # R1: a part step not done holds back the later steps of this bar
            for i, d in enumerate(decided):
                sent = None
                if d.kind == HALF_CLOSE and d.step is not None:
                    got = self._part(t, d, decided[i + 1:], before, kept, held_parts)
                    if got == "gone":
                        done.append((t, t.decisions[-1]))
                        break
                    if got == "held":
                        held_parts = True
                    elif got is not None:
                        done.append((t, got))
                    continue
                if d.kind == HALF_CLOSE and self.ig_confirms:
                    # A half close not done (owner, 7 December 2026) undoes only itself: the best pips, the bars and
                    # every other exit of this bar stand, so break-even, the trail, the ladder, the lock, the take
                    # profit and the full closes carry on as if no half close had been asked for.
                    if t.half_retry_at is not None and self.now() < t.half_retry_at:
                        self._undo_half(t, before, d, decided[i + 1:])     # not tried again yet
                        continue
                    sent = self.sender.close(t.reference, half=True, why=d.why, price=d.price)
                    if getattr(sent, "what", "") in GONE:
                        self._put_back(t, before, kept)
                        self._closed_at_ig(t, sent)
                        done.append((t, t.decisions[-1]))
                        break
                    if not getattr(sent, "ok", False):
                        self._undo_half(t, before, d, decided[i + 1:])
                        t.half_attempts += 1
                        t.half_retry_at = self.now() + timedelta(seconds=self.s.orders.close_retry_seconds)
                        why = "; ".join(getattr(sent, "reasons", None) or [getattr(sent, "what", "no answer")])
                        self._record(t, Decision(CLOSE_NOT_DONE, d.price, None,
                                                 f"{d.kind} ({d.why}) not done: IG did not confirm it ({why}); the trade "
                                                 f"stays open in full, its other exits carry on, and the half close is "
                                                 f"tried again in {self.s.orders.close_retry_seconds} seconds", d.part),
                                     sent)
                        continue
                    t.half_retry_at = None
                    d = self._at_igs_level(t, d, sent)          # IG's confirmed price and time
                    t.half_pips = d.pips
                    kept.append(d)
                    self._record(t, d, sent)
                    done.append((t, d))
                    continue
                if d.kind in BOT_CLOSES and self.ig_confirms and t.retry_close_at is not None \
                        and self.now() < t.retry_close_at:
                    self._put_back(t, before, kept)     # a close IG did not confirm: not tried again yet
                    break
                if d.kind in BOT_CLOSES:
                    sent = self.sender.close(t.reference, half=d.kind == HALF_CLOSE, why=d.why, price=d.price)
                    if self.ig_confirms and getattr(sent, "what", "") in GONE:
                        self._put_back(t, before, kept)
                        self._closed_at_ig(t, sent)
                        done.append((t, t.decisions[-1]))
                        break
                    if self.ig_confirms and not getattr(sent, "ok", False):
                        # never closed unless IG confirms it: the trade stays as it was, the close is tried again
                        self._put_back(t, before, kept)
                        t.close_attempts += 1
                        t.retry_close_at = self.now() + timedelta(seconds=self.s.orders.close_retry_seconds)
                        why = "; ".join(getattr(sent, "reasons", None) or [getattr(sent, "what", "no answer")])
                        self._record(t, Decision(CLOSE_NOT_DONE, d.price, None,
                                                 f"{d.kind} ({d.why}) not done: IG did not confirm it ({why}); the trade "
                                                 f"stays open and the close is tried again in "
                                                 f"{self.s.orders.close_retry_seconds} seconds", d.part), sent)
                        break
                    t.retry_close_at = None
                    if self.ig_confirms:                    # IG's confirmed price and time, not the bot's own
                        d = self._at_igs_level(t, d, sent)
                        if d.kind == HALF_CLOSE:
                            t.half_pips = d.pips
                    if d.kind == HALF_CLOSE:
                        kept.append(d)
                elif d.kind in IG_CLOSES and hasattr(self.sender, "closed_at_ig"):
                    sent = self.sender.closed_at_ig(t.reference, d.kind, d.price)
                    if self.ig_confirms and getattr(sent, "what", "") in GONE:
                        self._put_back(t, before, kept)     # not IG's stop or limit: the owner closed it
                        self._closed_at_ig(t, sent)
                        done.append((t, t.decisions[-1]))
                        break
                    if self.ig_confirms and getattr(sent, "ok", False):
                        d = self._at_igs_level(t, d, sent)
                    if self.ig_confirms and not getattr(sent, "ok", False):
                        t.expected_at_ig = (d.kind, d.price, d)
                        t.state, t.decisions = HOLD if not t.half_done else HALF_CLOSE, t.decisions[:-1]
                        d = Decision(d.kind, d.price, d.pips, d.why + " (expected; IG has not closed it yet)", d.part)
                self._record(t, d, sent)
                done.append((t, d))
            if t.open:
                self._ladder(t)                         # Johnny's emerging-trend ladder, from the best so far
            if t.open and t.level_close:
                against = BUY if t.direction == SELL else SELL
                now_watching = against in watching and t.news_direction != t.direction
                if now_watching != t.watching:
                    t.watching = now_watching
                    self._record(t, Decision(WATCHING if now_watching else HOLD, why="the analyser's rejection setup "
                                             + ("running against it at a level" if now_watching else "is over")))
        if finished:
            self.candle_finished(bar)
        self.save_state()
        return done

    def candle_finished(self, bar: Bar) -> None:
        """A finished 5-minute candle: kept as one of the last candles, then the bounce's trail (every open trade
        with one, whether or not it was run on this bar)."""
        if not self.recent or bar.start > self.recent[-1].start:
            self.recent.append(bar)
            del self.recent[:-50]
        for t in [t for t in self.trades.values() if t.open]:
            t.ladder_asked = None                       # the ladder's level is worked out again now, as the trail's
        for t in [t for t in self.trades.values() if t.open and t.trail_from is not None]:
            self._trail(t)
        for t in [t for t in self.trades.values() if t.open]:
            self._ladder(t)

    def _ladder_level(self, t: ManagedTrade) -> Decimal | None:
        """The ladder's stop as a price (IG's level) for the best so far, or None."""
        pips = ladder_stop_pips(self.s, t)
        if pips is None:
            return None
        ppp = Decimal(self.s.market.points_per_pip)
        return (t.fill - pips * ppp) if t.direction == SELL else (t.fill + pips * ppp)

    def _ladder(self, t: ManagedTrade) -> None:
        """Johnny's emerging-trend ladder (owner, 21 November 2026): once the trade is first_from_pips up its stop
        moves to first_stop_pips up, once second_from_pips up to second_stop_pips up. Only to a level tighter than the
        stop IG holds (never backwards; a tighter trail or earlier move is kept) and tighter than a move still
        waiting; through _move_stop, as the trail."""
        if not t.open:
            return
        level = self._ladder_level(t)
        if level is None or level == t.ladder_asked:
            return                                      # nothing yet, or this level already asked for since the candle
        ppp = Decimal(self.s.market.points_per_pip)
        sell = t.direction == SELL
        now = t.stop_level if t.stop_level is not None else ((t.fill + t.stop_pips * ppp) if sell else (t.fill - t.stop_pips * ppp))
        if not _closer(t.direction, level, now):
            return
        if t.trail_want is not None and not _closer(t.direction, level, t.trail_want):
            return                                      # a move as tight or tighter is already waiting
        el = self.s.emerging_ladder
        second = t.best >= Decimal(el.second_from_pips)
        rule = (f"+{el.second_from_pips} reached: stop to +{el.second_stop_pips}" if second
                else f"+{el.first_from_pips} reached: stop to +{el.first_stop_pips}")
        pips = ladder_stop_pips(self.s, t)
        t.trail_want, t.want_by, t.ladder_asked = level, BY_LADDER, level
        t.want_why = (f"{t.best} pips up at best, opened in {t.market_state}: the emerging-trend ladder ({rule}) moves "
                      f"the stop to {level} ({pips} pips up)")
        t.retry_move_at, t.move_attempts = None, 0
        self._move_stop(t)

    def _break_even(self, t: ManagedTrade) -> None:
        """Step 3's Bollinger bounce break-even (owner, 13 November 2026; restored 6 December 2026): once the trade has
        been break_even_after pips up (its best, from earlier bars or prices), its stop is moved at IG to the price it
        opened at, through the same stop-move path as the trail (_move_stop: counted only once IG confirms it, tried
        again, never backwards)."""
        reach = t.best_chart if t.break_even_on_chart else t.best
        if t.break_even_after is None or reach is None or reach < t.break_even_after:
            return
        if t.stop_level is not None and not _closer(t.direction, t.fill, t.stop_level):
            return                                      # the stop at IG is already at break-even or tighter
        if t.trail_want is not None and not _closer(t.direction, t.fill, t.trail_want):
            return                                      # a move as tight or tighter is already waiting
        t.trail_want, t.want_by = t.fill, "break-even"
        t.want_why = (f"{reach} pips up{' on the chart' if t.break_even_on_chart else ''} (break-even from "
                      f"{t.break_even_after}): the stop moves to the open price {t.fill}")
        t.retry_move_at, t.move_attempts = None, 0

    def _trail(self, t: ManagedTrade) -> None:
        """The Bollinger bounce's trail (owner, 15 November 2026): once the trade has been trail_from pips up, its
        stop goes to a tenth of a pip beyond the last trail_candles finished candles (a sell: above their highest buy
        price; a buy: below their lowest sell price), only ever closer."""
        if t.best is None or t.best < t.trail_from or len(self.recent) < t.trail_candles:
            return
        ppp = Decimal(self.s.market.points_per_pip)
        last = self.recent[-t.trail_candles:]
        sell = t.direction == SELL
        want = (max(b.buy_high for b in last) + ppp / 10) if sell else (min(b.sell_low for b in last) - ppp / 10)
        # "Only ever closer" than the stop IG actually holds, never than a move IG refused (17 November 2026: a
        # refused 13181.6 blocked every newer level while price rose, and the same level was sent 31 times).
        now = t.stop_level
        if now is None:
            now = (t.fill + t.stop_pips * ppp) if sell else (t.fill - t.stop_pips * ppp)
        lad = self._ladder_level(t)
        if lad is not None and not _closer(t.direction, want, lad):
            return                                  # the emerging-trend ladder's stop is as tight or tighter: it wins
        if ((want < now) if sell else (want > now)) and want != t.trail_want:
            t.trail_want = want                     # a newer level replaces one still waiting: a fresh set of attempts
            t.want_by, t.want_why = BY_TRAIL, None
            t.retry_move_at = None
            t.move_attempts = 0
            self._move_stop(t)

    def _move_stop(self, t: ManagedTrade) -> None:
        """A stop move the trail asked for: the order sender moves the stop at IG (to the nearest level IG allows, if
        need be). It counts only once IG confirms it; otherwise the old stop stays and the move is tried again after
        orders.close_retry_seconds, up to orders.stop_move_attempts in all, then given up until the next finished
        candle with one alert (live; in a replay or a paper trade the move is recorded at once)."""
        want = t.trail_want
        if want is None:
            return
        if t.room_wait and self.ig_confirms:
            return self._step_stop(t)
        if self.ig_confirms and t.retry_move_at is not None and self.now() < t.retry_move_at:
            return
        by = t.want_by or BY_TRAIL
        why = t.want_why or (f"{t.best} pips up at best (the trail from {t.trail_from}): the stop moves to {want}, "
                             f"beyond the last {t.trail_candles} candles")
        sent = self.sender.move_stop(t.reference, want, why=why) if hasattr(self.sender, "move_stop") else None
        if sent is None or getattr(sent, "ok", False) or not self.ig_confirms:
            # the order sender may have sent the nearest level IG allows instead (owner, 17 November 2026)
            level = getattr(sent, "level", None) or want
            if level != want:
                why += f"; sent as {level}, the nearest level IG allowed at that moment"
            if t.move_attempts and hasattr(self.sender, "alerts"):
                self.sender.alerts.info(f"AutoBot: the stop of {t.strategy} {t.direction} trade {t.reference} is now at "
                                        f"{level} at IG, after {t.move_attempts} move(s) IG did not confirm.")
            t.stop_level, t.trail_want, t.retry_move_at, t.move_attempts = level, None, None, 0
            t.want_by = t.want_why = None
            ppp = Decimal(self.s.market.points_per_pip)
            pips = ((t.fill - level) if t.direction == SELL else (level - t.fill)) / ppp
            t.stop_moves.append({"time_utc": self.now().strftime("%Y-%m-%dT%H:%M:%SZ"), "level": str(level),
                                 "pips": str(pips), "by": by, "why": why})
            self._record(t, Decision(STOP_MOVED, level, pips, why), sent)
            return
        self._move_failed(t, sent, why, by, want)

    def _move_failed(self, t: ManagedTrade, sent: Any, why: str, by: str, want: Decimal) -> None:
        """A stop move IG did not confirm: tried again after orders.close_retry_seconds, up to
        orders.stop_move_attempts in all, then given up with one alert (owner, 17 November 2026)."""
        t.move_attempts += 1
        attempts = int(self.s.orders.stop_move_attempts)
        reason = "; ".join(getattr(sent, "reasons", None) or [getattr(sent, "what", "no answer")])
        tried = getattr(sent, "level", None) or want
        if t.move_attempts >= attempts:
            # owner, 17 November 2026: give up on this level after orders.stop_move_attempts (3); the stop stays where
            # IG has it and the trail is worked out again after the next finished candle. One alert, not one a try.
            stays = t.stop_level if t.stop_level is not None else "its stop when it opened"
            self._record(t, Decision(STOP_NOT_MOVED, tried, None,
                                     f"{why}: not done, IG did not confirm it ({reason}); gave up after {attempts} "
                                     f"attempts: the stop stays at {stays} and the {by} is worked out again after "
                                     f"the next finished candle"), sent)
            alerts = getattr(self.sender, "alerts", None)
            if alerts is not None and hasattr(alerts, "problem"):
                alerts.problem(f"stop-move-gave-up-{t.reference}",
                               f"IG did not move the stop of {t.strategy} {t.direction} trade {t.reference} to {tried} "
                               f"(the {by}) in {attempts} attempts: {reason}. The stop stays at {stays} at IG and in "
                               f"the bot's records; the {by} is worked out again after the next finished candle.")
            t.trail_want, t.retry_move_at, t.move_attempts = None, None, 0
            t.want_by = t.want_why = None           # the ladder, as the trail: worked out again after the next candle
            return
        t.retry_move_at = self.now() + timedelta(seconds=self.s.orders.close_retry_seconds)
        self._record(t, Decision(STOP_NOT_MOVED, tried, None,
                                 f"{why}: not done, IG did not confirm it ({reason}); attempt {t.move_attempts} of "
                                 f"{attempts}: the old stop stays and the move is tried again in "
                                 f"{self.s.orders.close_retry_seconds} seconds"), sent)

    # ---- waiting for room inside IG's minimum stop distance (owner, 9 December 2026: D-5, D-6, D-7) ----------

    def _room_now(self, t: ManagedTrade) -> Decimal | None:
        """The closest stop IG allows now, from the latest prices and IG's minimum stop distance as last seen (a sell's
        at least the minimum above the buy price, a buy's below the sell price, to IG's tenth of a point away from the
        price, as the order sender works it out); None while either is not known."""
        if self._quote is None or t.room_gap is None:
            return None
        tenth = Decimal(self.s.market.points_per_pip) / 10
        if t.direction == SELL:
            return ((self._quote[1] + t.room_gap) / tenth).to_integral_value(ROUND_CEILING) * tenth
        return ((self._quote[0] - t.room_gap) / tenth).to_integral_value(ROUND_FLOOR) * tenth

    def _room_seen(self, t: ManagedTrade, sent: Any) -> None:
        """IG's minimum stop distance, as the order sender read it with the move (kept for _room_now)."""
        m = getattr(sent, "market", None) or {}
        if m.get("ig_min_stop_pips") is not None:
            t.room_gap = Decimal(str(m["ig_min_stop_pips"])) * Decimal(self.s.market.points_per_pip)

    def _step_stop(self, t: ManagedTrade) -> None:
        """A stop move with room_wait (live): the best level IG allows is sent, and the wanted level as soon as IG
        allows it. Inside IG's minimum stop distance the move waits: recorded once, no attempt counted, no alert, no
        request to IG until the live price leaves room closer than the stop IG holds (and closer than at the last
        wait). A step short of the wanted level is sent at most every orders.close_retry_seconds; the final move at
        once. A move IG refuses or leaves unclear is a genuine failure: the existing attempts and alert
        (_move_failed). One info message when break-even is complete."""
        want = t.trail_want
        now = self.now()
        if t.retry_move_at is not None and now < t.retry_move_at:
            return                                      # a genuine failure: tried again after its own wait
        ppp = Decimal(self.s.market.points_per_pip)
        sell = t.direction == SELL
        held = t.stop_level if t.stop_level is not None else ((t.fill + t.stop_pips * ppp) if sell else
                                                              (t.fill - t.stop_pips * ppp))
        if not _closer(t.direction, want, held):
            t.trail_want, t.want_by, t.want_why, t.room_waiting = None, None, None, False
            return                                      # the stop IG holds is already there or tighter
        room = self._room_now(t)
        final = room is None or not _closer(t.direction, want, room)    # IG allows the wanted level itself
        if room is not None:
            target = want if final else room
            if not _closer(t.direction, target, held):
                return                                  # no room yet: still waiting (nothing sent)
            if t.room_level is not None and not _closer(t.direction, target, t.room_level):
                return                                  # no more room than at the last wait
            if not final and t.step_sent_at is not None and \
                    now < t.step_sent_at + timedelta(seconds=self.s.orders.close_retry_seconds):
                return                                  # a step short of it: at most one per close_retry_seconds
        by = t.want_by or BY_TRAIL
        why = t.want_why or f"the stop moves to {want}"
        sent = self.sender.move_stop(t.reference, want, why=why, room_wait=True)
        self._room_seen(t, sent)
        if getattr(sent, "what", "") == ROOM_WAIT:
            t.room_level = room if room is not None else self._room_now(t)
            if t.room_level is None:                    # IG's minimum not known: asked again only after a wait
                t.retry_move_at = now + timedelta(seconds=self.s.orders.close_retry_seconds)
            if not t.room_waiting:
                t.room_waiting = True
                reason = "; ".join(getattr(sent, "reasons", None) or [])
                self._record(t, Decision(STOP_WAITING, getattr(sent, "level", None), None,
                                         f"{why}: waiting for room inside IG's minimum stop distance ({reason}); "
                                         f"sent as soon as IG allows a closer stop (not a failure: no alert)"), sent)
            return
        if not getattr(sent, "ok", False):
            self._move_failed(t, sent, why, by, want)
            return
        level = getattr(sent, "level", None) or want
        done = not _closer(t.direction, want, level)
        if not done:
            why += f"; sent as {level}, the nearest level IG allowed at that moment"
        if t.move_attempts and hasattr(self.sender, "alerts"):
            self.sender.alerts.info(f"AutoBot: the stop of {t.strategy} {t.direction} trade {t.reference} is now at "
                                    f"{level} at IG, after {t.move_attempts} move(s) IG did not confirm.")
        t.stop_level, t.retry_move_at, t.move_attempts, t.room_level, t.room_waiting = level, None, 0, None, False
        pips = ((t.fill - level) if sell else (level - t.fill)) / ppp
        t.stop_moves.append({"time_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "level": str(level), "pips": str(pips),
                             "by": by, "why": why})
        self._record(t, Decision(STOP_MOVED, level, pips, why), sent)
        if not done:
            t.step_sent_at = now                        # the wanted level stays wanted
            return
        t.trail_want, t.want_by, t.want_why, t.step_sent_at = None, None, None, None
        if by == "break-even" and hasattr(self.sender, "alerts"):
            self.sender.alerts.info(f"AutoBot: break-even complete: the stop of {t.strategy} {t.direction} trade "
                                    f"{t.reference} is at its open price {level} at IG.")

    # ---- projection R1: part steps and the protection of the rest (owner, 16 December 2026: 082760d A) --------

    def _part(self, t: ManagedTrade, d: Decision, later: list[Decision], before: dict, kept: list[Decision],
              held: bool) -> Decision | str | None:
        """One R1 part step decided by step(): sent through the order sender's part close (by its step name and its
        share of the original stake). Each step is done once. Live, it counts only once IG confirms it; one IG does not
        confirm is taken back (only itself, and the later steps of the bar; the trade's other exits carry on, as the
        half close) and tried again on its own timer after orders.close_retry_seconds. A part the order sender does not
        send because of the broker's smallest stake is skipped (recorded), never retried. A step done or skipped:
        break-even and the protection of the rest when the step says so (_part_protects). Returns the decision to
        report, "gone" (IG had closed the position: finished), "held" (not done) or None."""
        now = self.now()
        if held or (self.ig_confirms and t.part_retry_at.get(d.step) is not None and now < t.part_retry_at[d.step]):
            self._undo_part(t, d, later)                # not tried again yet (or an earlier step of this bar not done)
            return "held"
        sent = self.sender.close(t.reference, half=True, why=d.why, price=d.price, step=d.step, share=d.part)
        what = getattr(sent, "what", "")
        if self.ig_confirms and what in GONE:
            self._put_back(t, before, kept)
            self._closed_at_ig(t, sent)
            return "gone"
        if what == PART_SKIPPED:
            self._undo_part(t, d, later)
            why = "; ".join(getattr(sent, "reasons", None) or []) or "under the broker's smallest stake"
            t.parts_done = {**t.parts_done, d.step: {"skipped": True, "why": why}}
            t.part_retry_at.pop(d.step, None)
            self._record(t, Decision(PART_SKIPPED, d.price, None, f"its {d.step} part not sent: {why}; the step is "
                                     f"skipped (recorded, not tried again) and the rest runs on", Decimal(0), d.at,
                                     step=d.step), sent)
            self._part_protects(t, d.step)
            return None
        if self.ig_confirms and not getattr(sent, "ok", False):
            self._undo_part(t, d, later)
            t.part_attempts += 1
            t.part_retry_at[d.step] = now + timedelta(seconds=self.s.orders.close_retry_seconds)
            why = "; ".join(getattr(sent, "reasons", None) or [what or "no answer"])
            self._record(t, Decision(CLOSE_NOT_DONE, d.price, None,
                                     f"{d.kind} ({d.why}) not done: IG did not confirm it ({why}); the part is tried "
                                     f"again in {self.s.orders.close_retry_seconds} seconds, the trade's other exits "
                                     f"carry on", d.part, step=d.step), sent)
            return "held"
        t.part_retry_at.pop(d.step, None)
        if self.ig_confirms:
            d = self._at_igs_level(t, d, sent)          # IG's confirmed price and time
        share = getattr(sent, "part_share", None)
        if isinstance(share, Decimal) and share > 0 and share != d.part:
            d.part = share                              # the share the broker actually closed (size rounded down)
        t.parts_done = {**t.parts_done, d.step: _part_entry(d)}
        for x in later:                                 # a full close later in this bar closes the rest
            if x.step is None and x.kind not in (HALF_CLOSE,):
                x.part = t.rest_share()
        kept.append(d)
        self._record(t, d, sent)
        self._part_protects(t, d.step)
        return d

    @staticmethod
    def _undo_part(t: ManagedTrade, d: Decision, later: list[Decision]) -> None:
        """R1: a part step not done is taken back (the trade as it was before it); a later full close of this bar then
        closes what is still open."""
        t.parts_done = {k: v for k, v in t.parts_done.items() if k != d.step}
        at = next((i for i in range(len(t.decisions) - 1, -1, -1) if t.decisions[i] is d), None)
        if at is not None:
            del t.decisions[at]
        for x in later:
            if x.step is None and x.kind != HALF_CLOSE:
                x.part = t.rest_share()
        closes = [x for x in later if x.step is None and x.kind != HALF_CLOSE]
        t.state = closes[-1].kind if closes else (HALF_CLOSE if (t.half_done or t.parts_closed()) else HOLD)

    def _part_protects(self, t: ManagedTrade, step_name: str, send: bool = True) -> None:
        """R1 after a part step is done (or skipped: the trigger was reached either way): "break_even" moves the stop to
        break-even through the existing path (_break_even's request, then _move_stop; room_wait when the trade has it;
        never backwards); "protect" arms step 2 (hourly_protection)."""
        p = next((x for x in t.partials or () if x["step"] == step_name), None)
        if p is None or not t.open:
            return
        if p.get("protect") and t.protect is None:
            pr = p["protect"]
            ppp = Decimal(self.s.market.points_per_pip)
            level = Decimal(str(pr["level"]))
            buf = Decimal(str(pr["buffer_pips"])) * ppp
            t.protect = {"step": step_name, "level": str(level),
                         "target": str((level + buf) if t.direction == SELL else (level - buf)),
                         "beyond_pips": str(pr["beyond_pips"]), "buffer_pips": str(pr["buffer_pips"]),
                         "armed_at": self.now().strftime("%Y-%m-%dT%H:%M:%SZ"), "last_hour": None, "done": False}
        if p.get("break_even"):
            held = self._held_stop(t)
            if _closer(t.direction, t.fill, held) and (t.trail_want is None or _closer(t.direction, t.fill, t.trail_want)):
                t.trail_want, t.want_by = t.fill, "break-even"
                t.want_why = f"its {step_name} part target reached: the stop moves to the open price {t.fill}"
                t.retry_move_at, t.move_attempts = None, 0
                if send:
                    self._move_stop(t)                  # (after a restart: asked on the next price, as any move waiting)

    def _held_stop(self, t: ManagedTrade) -> Decimal:
        """The stop IG holds now, as a price."""
        if t.stop_level is not None:
            return t.stop_level
        ppp = Decimal(self.s.market.points_per_pip)
        return (t.fill + t.stop_pips * ppp) if t.direction == SELL else (t.fill - t.stop_pips * ppp)

    def hourly_protection(self, reference: str, candles: list) -> None:
        """R1 step 2 (owner, 16 December 2026: 082760d decision A): once armed, each FINISHED hourly candle that ended
        after it was armed is read once, on the chart price (settings.chart.price): a close at least "beyond_pips" beyond
        the protected level (a BUY: at or above level + beyond; a SELL: at or below level - beyond) moves the stop to
        the level less the strategy's stop buffer (a BUY: level - buffer; a SELL: level + buffer), through _move_stop (room_wait
        stepping when the trade has it), only if tighter than the stop IG holds and than a move waiting (never
        backwards). A wick never moves it: only the close counts. Done once IG holds the stop there or tighter; saved
        and restored with the trade (each candle read once, across a restart too). `candles`: hourly candles (start,
        end, <side>_close), finished by now."""
        t = self.trades.get(reference)
        if t is None or not t.open or not t.protect or t.protect.get("done"):
            return
        pr = dict(t.protect)
        ppp = Decimal(self.s.market.points_per_pip)
        sell = t.direction == SELL
        level, target = Decimal(pr["level"]), Decimal(pr["target"])
        beyond = Decimal(pr["beyond_pips"]) * ppp
        armed = datetime.fromisoformat(pr["armed_at"].replace("Z", "+00:00"))
        last = datetime.fromisoformat(pr["last_hour"].replace("Z", "+00:00")) if pr.get("last_hour") else None
        side = self.s.chart.price
        for c in sorted(candles, key=lambda c: c.start):
            if c.end <= armed or (last is not None and c.start <= last):
                continue
            last = c.start
            pr["last_hour"] = c.start.strftime("%Y-%m-%dT%H:%M:%SZ")
            close = Decimal(getattr(c, f"{side}_close"))
            if not ((close <= level - beyond) if sell else (close >= level + beyond)):
                continue
            held = self._held_stop(t)
            if not _closer(t.direction, target, held):
                pr["done"] = True
                break
            if t.trail_want is not None and not _closer(t.direction, target, t.trail_want):
                continue                                # a move as tight or tighter is already waiting
            t.trail_want, t.want_by = target, BY_PROTECTION
            t.want_why = (f"the {c.start:%H:%M} UTC hourly candle closed at {close}, {pr['beyond_pips']} pips or more "
                          f"beyond the projected intermediate {level}: the stop moves to {target} (the projected "
                          f"intermediate less the strategy's stop buffer, {pr['buffer_pips']} pips)")
            t.retry_move_at, t.move_attempts = None, 0
            t.protect = pr
            self._move_stop(t)
        if not pr.get("done") and not _closer(t.direction, target, self._held_stop(t)):
            pr["done"] = True                           # IG holds the stop there or tighter
        t.protect = pr
        self.save_state()

    def restore_part(self, t: ManagedTrade, step_name: str, entry: dict) -> None:
        """After a restart: a part step the order journal shows done that the trade manager's saved state does not
        have (the order journal stands over it, as for the half close): booked once, and its protection armed."""
        if step_name in t.parts_done and not t.parts_done[step_name].get("skipped"):
            return
        t.parts_done = {**t.parts_done, step_name: dict(entry)}
        if t.state == HOLD:
            t.state = HALF_CLOSE
        self._part_protects(t, step_name, send=False)

    def close_now(self, reference: str, price: Decimal, why: str, at: datetime) -> Decision | None:
        """Close one open trade in full at once, outside a bar (Step 3's pace and target rule, restored 6 December 2026: a Bollinger bounce at a
        level, price moving slowly, closes every trade open the other way; trading/engine.py). `price`: the bot's
        closing-side price (a paper close is recorded at it). Live, it counts only once IG confirms it: if IG had
        already closed the position it is finished as closed at IG; if IG does not confirm, the trade stays open,
        a close not done is recorded, and its scheduled close is brought forward to now so the close is tried
        again on the next price after orders.close_retry_seconds."""
        t = self.trades.get(reference)
        if t is not None and revised(t):
            return None
        if t is None or not t.open:
            return None
        ppp = Decimal(self.s.market.points_per_pip)
        pips = ((t.fill - price) if t.direction == SELL else (price - t.fill)) / ppp
        d = Decision(CLOSE, price, pips, why, t.rest_share(), at)
        sent = self.sender.close(reference, half=False, why=why, price=price)
        if self.ig_confirms and getattr(sent, "what", "") in GONE:
            self._closed_at_ig(t, sent)
            return t.decisions[-1]
        if self.ig_confirms and not getattr(sent, "ok", False):
            t.close_attempts += 1
            t.retry_close_at = self.now() + timedelta(seconds=self.s.orders.close_retry_seconds)
            t.close_at, t.close_why = min(t.close_at, self.now()), why
            reason = "; ".join(getattr(sent, "reasons", None) or [getattr(sent, "what", "no answer")])
            self._record(t, Decision(CLOSE_NOT_DONE, price, None,
                                     f"close ({why}) not done: IG did not confirm it ({reason}); the trade stays open "
                                     f"and the close is tried again in {self.s.orders.close_retry_seconds} seconds",
                                     d.part), sent)
            self.save_state()
            return None
        t.retry_close_at = None
        t.decisions.append(d)
        t.state = CLOSE
        if self.ig_confirms:
            d = self._at_igs_level(t, d, sent)
        self._record(t, d, sent)
        self.save_state()
        return d

    def on_structure(self, ctx: Any, high: Decimal | None, low: Decimal | None, price_for: Any,
                     at: datetime) -> list[tuple[ManagedTrade, str, str]]:
        """REGIME_MANAGEMENT (owner, 8 December 2026: market intelligence Phase 5, P5-D1 to P5-D6): after each finished
        candle, once its other exits have run (M-6), each open trade with a premise is read against the Market Context
        of that candle (analyser/regime.py management_event):
          M-2 arrival at its destination: half closed by the bot (unless a half close is already done: never twice),
              and its stop moved to break-even at IG if that is tighter than the stop IG holds;
          M-3 rejection at the destination, M-4 the premise invalidated: the bot closes it (in full, or the rest);
          M-5 continuation: nothing (recorded).
        Through the existing paths only (close_now, the order sender's half close, _move_stop): live, each counts only
        once IG confirms it, with the existing retries. It never widens a stop, moves a take profit or reopens.
        A trade with no premise is not touched (M-7: strategies/common.py trade_premise decides which trades get
        one). `price_for(trade)`: the closing-side price now. Returns (trade, event, cause) for each event."""
        from strategies.common import structure_event
        out = []
        for t in [t for t in self.trades.values() if t.open and t.premise and not revised(t)]:
            if t.structure_pending == "arrival" and not t.half_done:
                if t.half_retry_at is None or self.now() >= t.half_retry_at:
                    self._structure_half(t, price_for(t), t.premise.get("arrival_why", "arrival"), at)
            if t.retry_close_at is not None and self.now() < t.retry_close_at:
                continue                                # a close IG did not confirm: tried again by the manager
            try:
                ev, why, q = structure_event(self.s, t.premise, ctx, high, low)
            except Exception:                           # noqa: BLE001 - management never stops the trade's own exits
                continue
            t.premise = q
            if ev is None:
                continue
            out.append((t, ev, why))
            text = f"structure: {ev}: {why}"
            if ev == "continuation":
                self._record(t, Decision(HOLD, why=text + " (no action; its stop stays where it is)"))
            elif ev in ("developing reversal", "protect"):  # X-2 (P6-D2), decision D/E: break-even only if in profit
                self.protect(t.reference, text, price_for(t))
            elif ev == "arrival":
                t.premise = dict(q) | {"arrival_why": text}
                if not t.half_done:
                    self._structure_half(t, price_for(t), text, at)
                self._structure_break_even(t, text)
            else:
                self.close_now(t.reference, price_for(t), text, at)
        self.save_state()
        return out

    def protect(self, reference: str, why: str, price: Decimal) -> bool:
        """Decision D (owner, 22 December 2026): PROTECT, X-2's existing action: the stop to the open price if the
        trade is in profit (only if tighter than the stop IG holds; never widened), otherwise recorded and left to its
        stop. True when a break-even move was asked for."""
        t = self.trades.get(reference)
        if t is not None and revised(t):
            return False
        if t is None or not t.open:
            return False
        ahead = (price < t.fill) if t.direction == SELL else (price > t.fill)
        if not ahead:
            self._record(t, Decision(HOLD, why=why + " (not in profit: left to its stop)"))
            return False
        self._structure_break_even(t, why)
        return True

    def reduce(self, reference: str, why: str, price: Decimal, at: datetime) -> bool:
        """Decision D: REDUCE, M-2's existing action at the destination: half closed (never twice) and the stop to
        break-even. True only when the reduction has completed (or the position is no longer open).
        A declined action remains eligible while its premise is valid; follow the existing broker retry time."""
        t = self.trades.get(reference)
        if t is not None and revised(t):
            return True
        if t is None or not t.open:
            return True
        if not ((price < t.fill) if t.direction == SELL else (price > t.fill)):
            self._record(t, Decision(HOLD, why=why + " (not in profit: left to its stop)"))
            return False
        if not t.half_done:
            retry_at = getattr(t, "half_retry_at", None)
            if retry_at is not None and at < retry_at:
                return False
            self._structure_half(t, price, why, at)
        self._structure_break_even(t, why)
        return not t.open or t.half_done

    def _structure_half(self, t: ManagedTrade, price: Decimal, why: str, at: datetime) -> None:
        """M-2's half close, through the order sender's half close as step()'s own (counted only once IG confirms
        it; otherwise recorded as not done and tried again after orders.close_retry_seconds)."""
        ppp = Decimal(self.s.market.points_per_pip)
        pips = ((t.fill - price) if t.direction == SELL else (price - t.fill)) / ppp
        share = Decimal("0.5")
        d = Decision(HALF_CLOSE, price, pips, why, share, at)
        sent = self.sender.close(t.reference, half=True, why=why, price=price)
        if self.ig_confirms and getattr(sent, "what", "") in GONE:
            t.structure_pending = None
            self._closed_at_ig(t, sent)
            return
        if self.ig_confirms and not getattr(sent, "ok", False):
            t.structure_pending = "arrival"
            t.half_attempts += 1
            t.half_retry_at = self.now() + timedelta(seconds=self.s.orders.close_retry_seconds)
            reason = "; ".join(getattr(sent, "reasons", None) or [getattr(sent, "what", "no answer")])
            self._record(t, Decision(CLOSE_NOT_DONE, price, None,
                                     f"half close ({why}) not done: IG did not confirm it ({reason}); the trade stays "
                                     f"open in full and the half close is tried again after the next candle from "
                                     f"{self.s.orders.close_retry_seconds} seconds", share), sent)
            return
        t.structure_pending, t.half_retry_at = None, None
        t.half_done, t.half_pips, t.half_share, t.state = True, pips, share, HALF_CLOSE
        t.decisions.append(d)
        if self.ig_confirms:
            d = self._at_igs_level(t, d, sent)
            t.half_pips = d.pips
        self._record(t, d, sent)

    def _structure_break_even(self, t: ManagedTrade, why: str) -> None:
        """M-2's break-even: the stop to the open price through _move_stop, only if tighter than the stop IG holds and
        than a move already waiting (never backwards)."""
        if not t.open:
            return
        ppp = Decimal(self.s.market.points_per_pip)
        now = t.stop_level if t.stop_level is not None else (
            (t.fill + t.stop_pips * ppp) if t.direction == SELL else (t.fill - t.stop_pips * ppp))
        if not _closer(t.direction, t.fill, now):
            return
        if t.trail_want is not None and not _closer(t.direction, t.fill, t.trail_want):
            return
        t.trail_want, t.want_by = t.fill, "structure"
        t.want_why = f"{why}: the stop moves to the open price {t.fill}"
        t.retry_move_at, t.move_attempts = None, 0
        self._move_stop(t)

    _KEEP = ("state", "best", "bars", "half_done", "half_pips", "half_share", "expected_at_ig", "lock_eligible_from",
             "parts_done")

    @classmethod
    def _before(cls, t: ManagedTrade) -> dict:
        return {k: getattr(t, k) for k in cls._KEEP} | {"decisions": len(t.decisions)}

    @staticmethod
    def _undo_half(t: ManagedTrade, before: dict, d: Decision, later: list[Decision]) -> None:
        """A half close not done (owner, 7 December 2026): only the half close is taken back (the trade is whole
        again, in the state it had before this bar); its best pips and bars are kept. A later close of this bar
        then closes the whole trade, not the rest."""
        t.half_done, t.half_pips, t.half_share = before["half_done"], before["half_pips"], before["half_share"]
        at = next((i for i in range(len(t.decisions) - 1, -1, -1) if t.decisions[i] is d), None)
        if at is not None:
            del t.decisions[at]
        for x in later:
            x.part = Decimal(1)
        t.state = later[-1].kind if later else before["state"]

    @classmethod
    def _put_back(cls, t: ManagedTrade, before: dict, kept: list[Decision]) -> None:
        """The trade as it was before this bar, plus the half close IG confirmed in it (if any)."""
        skipped = {k: v for k, v in t.parts_done.items() if v.get("skipped")}     # R1: a skip stands
        for k in cls._KEEP:
            setattr(t, k, before[k])
        del t.decisions[before["decisions"]:]
        if skipped:
            t.parts_done = {**t.parts_done, **skipped}
        for d in kept:
            if d.step is not None:                      # R1: a part step IG confirmed in this bar
                t.parts_done = {**t.parts_done, d.step: _part_entry(d)}
                t.state = HALF_CLOSE
                t.decisions.append(d)
                continue
            t.half_done, t.half_pips, t.half_share, t.state = True, d.pips, d.part, HALF_CLOSE
            t.decisions.append(d)

    def _closed_at_ig(self, t: ManagedTrade, found: Any) -> None:
        """IG closed the position without the bot (the order sender's "gone at IG"): finished at IG's own level
        and time when IG's activity gives them."""
        ppp = Decimal(self.s.market.points_per_pip)
        level = getattr(found, "level", None)
        pips = None if level is None else (((t.fill - level) if t.direction == SELL else (level - t.fill)) / ppp)
        why = "; ".join(getattr(found, "reasons", None) or []) or "closed at IG without the bot"
        order = getattr(found, "broker_order", None)    # IG's own stop or limit (owner, 17 December 2026)
        kind = (CLOSED_BY_OWNER if getattr(found, "what", "") == CLOSED_BY_OWNER else
                STOPPED_BY_IG if order == "stop" else TAKE_PROFIT_AT_IG if order == "take profit" else CLOSED_AT_IG)
        d = Decision(kind, level, pips, why, t.rest_share(), getattr(found, "closed_utc", None) or self.now())
        t.decisions.append(d)
        t.state = kind
        self._record(t, d, found)
        self.save_state()

    def gone_at_ig(self, found: Any) -> bool:
        """The order sender found this trade gone at IG (regular check or start-up): finish it here too."""
        t = self.trades.get(getattr(found, "reference", ""))
        if t is None or not t.open:
            return False
        self._closed_at_ig(t, found)
        return True

    def _at_igs_level(self, t: ManagedTrade, d: Decision, sent: Any) -> Decision:
        """Live: IG's own close level and time (from IG's activity, via the order sender) replace the manager's."""
        level, when = getattr(sent, "level", None), getattr(sent, "closed_utc", None)
        if not isinstance(level, Decimal) or (level == d.price and (when is None or when == d.at)):
            return d
        ppp = Decimal(self.s.market.points_per_pip)
        pips = ((t.fill - level) if t.direction == SELL else (level - t.fill)) / ppp
        new = Decision(d.kind, level, pips, d.why + (" (IG's level)" if level != d.price else ""), d.part, when or d.at,
                       step=d.step)
        at = next((i for i in range(len(t.decisions) - 1, -1, -1) if t.decisions[i] is d), len(t.decisions) - 1)
        t.decisions[at] = new                           # this decision (a half close may have later ones in its bar)
        return new

    def closed_at_ig(self, reference: str, found: Any = None) -> None:
        """The order sender found the trade closed at IG (its stop or take profit): stop managing it. `found`: the
        order sender's answer; IG's own level and time in it replace the price and time the trade manager expected
        (owner, 27 November 2026: the 26 November 06:01 bounce was recorded at the bot's 09:20 reading, 13108.4,
        instead of IG's fill at 09:35:01, 13108.9)."""
        t = self.trades.get(reference)
        if t is not None and t.open:
            expected = getattr(t, "expected_at_ig", None)
            d = expected[2] if expected else Decision(STOPPED_BY_IG, why="closed at IG (found by the order sender)")
            t.decisions.append(d)
            if found is not None:
                d = self._at_igs_level(t, d, found)
            t.state = d.kind
            self._record(t, d)
            self.save_state()
