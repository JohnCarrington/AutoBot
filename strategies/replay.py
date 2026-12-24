"""Runs the strategies over stored candles, as they would have run live,
and turns what they find into ideas (or blocked candidates, with the reason).
Reads the candle store only; never contacts IG; places nothing.

The week is replayed from its open, exactly as the analyser does (so the
market state at each moment is the one the service would have had). At each
5-minute candle:
  * "the current state" is the analyser's state after the previous finished
    candle (the state the strategy would see while this candle forms);
  * each strategy is given the candle; when its entry price is reached, the
    candidate is checked (strategies/common.py: switch, state, direction rule);
  * the first build's bounce (Bollinger bounce 5m), the range trade and the level reversal run their OWN
    rejection watcher with only the rules of design 3.3, 3.4 and 3.6 (design_only); the analyser's watcher is not
    changed;
  * the hourly-pierce Bollinger bounce keeps its own hourly chart (prices/hourly_chart.py), built from the same
    5-minute candles, the warm-up candles included;
  * the session strategies (the Asian range breakout, the session sweep and the
    New York open reversal) keep their own UK-day ranges from the same candles,
    the warm-up candles included.
With stored candles there are no ticks, so an entry is shown at the start of
the candle it was reached in.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

from analyser.indicators import last_candles
from analyser.market_state import MemoStore, StateTracker
from analyser.states import CONSOLIDATION, NONE, switch_on
from config.pairs import check_same_pair
from levels.current import build
from levels.rules import PIVOT
from prices.indicators import Band, ema
from prices.calendar import MarketHours
from prices.store import CandleStore
from rejection.watch import RejectionWatcher
from strategies.bollinger_bounce.strategy import BollingerBounce
from strategies.bollinger_bounce_5m.strategy import candidates as bounce_5m_candidates
from strategies.common import BOLLINGER_BOUNCE, LEVEL_REVERSAL, RANGE_TRADE, SELL, Idea, check, pma_validation_on
from strategies.ema_pullback.strategy import EmaPullback, HourlyTrendReader
from strategies.range_trade.strategy import candidates as range_candidates, edge_entry
from strategies.slow_grind.strategy import SlowGrind
from strategies.breakout.strategy import Breakout
from strategies.level_reversal.chase import ChaseLimits
from strategies.level_reversal.strategy import LevelReversal
from strategies.asian_range_breakout.strategy import AsianRangeBreakout
from strategies.session_sweep.strategy import SessionSweep
from strategies.new_york_open_reversal.strategy import NewYorkOpenReversal

SESSION_KEY = {AsianRangeBreakout: "asian_range_breakout", SessionSweep: "session_sweep", NewYorkOpenReversal: "new_york_open_reversal"}


@dataclass
class Replay:
    ideas: list[Idea]
    notes: dict = field(default_factory=dict)                 # strategy -> [(time, direction, text)]
    watcher: Any = None                                       # the strategies' rejection watcher
    states: dict = field(default_factory=dict)                # candle start -> state after that candle


def fork(strategy: Any) -> Any:
    """A copy of a strategy to try a candle on without changing it: its waiting setups are copied; the settings,
    the hourly trend and the finished candles (which never change) are shared."""
    import copy
    from collections import deque
    if hasattr(strategy, "fork"):
        return strategy.fork()
    memo = {id(v): v for v in vars(strategy).values() if not isinstance(v, (list, dict, deque, set))}
    return copy.deepcopy(strategy, memo)


def reached(watcher: Any, c: Any) -> tuple:
    """The setups waiting for their trigger whose trigger price the forming candle `c` has gone through: no other setup can
    trigger on it (a setup moves on by one stage a candle at most). Reads only."""
    return tuple(st.id for st in watcher._active.values() if st.stage == "trigger" and (
        watcher._l(c) < (st.trigger_price if st.trigger_price is not None else watcher._l(st.reversal))
        if st.direction == SELL else
        watcher._h(c) > (st.trigger_price if st.trigger_price is not None else watcher._h(st.reversal))))


def _session_candle(strat: Any, c: Any, fast: dict, slow: dict) -> list:
    """A session strategy's candle; the Asian range breakout also gets the 5-minute 8 and 21 EMAs after it (its
    pullback entry, PULLBACK_ENTRY; owner, 19 November 2026)."""
    if isinstance(strat, AsianRangeBreakout):
        return strat.on_candle(c, fast.get(c.start), slow.get(c.start))
    return strat.on_candle(c)


class StrategyRunner:
    """The strategies one finished 5-minute candle at a time, exactly as the replay below runs them (the replay
    is built on it) and as the live service runs them. Give it a StateTracker; after the tracker has taken new
    candles, step() runs the strategies on each of them and returns their ideas (checked: switch, state,
    direction rule), with the candle each came from. A new week starts everything again from its open.
    `hourly_end`: build the hourly trend reader once from the hourly candles up to it (a replay); otherwise it
    is read again for each candle (live).

    `store`: the candle store. Like the analyser (StateTracker.advance), every step() and peek() reads it afresh
    through a new MemoStore, so the strategies always see the latest candles and levels: never a copy kept from
    an earlier call (owner, 11 November 2026: the live strategies had kept the store as it was at start-up, so
    after a restart they never saw a new day's file, nor new candles in a day's file already read)."""

    def __init__(self, settings: Any, store: Any, tracker: Any, hourly_end: datetime | None = None):
        self.s, self.store, self.tracker, self.hourly_end = settings, store, tracker, hourly_end
        self.memo = MemoStore(store)                        # this call's view of the store (renewed every call)
        self.hours = MarketHours(settings.market_hours)
        self.week_open = None
        self.done = 0
        # STP_AUTHORISES_ENTRIES (owner, 24 November 2026; OD-22, OD-26): the live STP zones are added to these
        # strategies' level list (stp/levels.py); None while it is off, and then nothing is read or added
        from stp.source import source_for
        self.stp = source_for(settings)
        # BOLLINGER_BOUNCE_PLANNER_ZONES, LEVEL_REVERSAL_PLANNER_ZONES (owner, 23 December 2026; off if left out): STP's
        # live file (stp/live_zones.py); None while both are off, and then nothing is read
        from stp.live_zones import source_for as live_zones_source
        self.live_zones = live_zones_source(settings)
        self._bounce_verdicts: dict = {}
        # STRATEGY_STP_STRUCTURAL (owner, 7 December 2026): STP's own trades, with its own watcher at the live STP
        # zones only (strategies/stp_structural); None while it is off, and then nothing is read
        from strategies.stp_structural.strategy import source_for as stp_structural_source
        self.stp_structural_source = stp_structural_source(settings)
        self.stp_structural = None
        # REGIME_ADMISSION (owner, 8 December 2026: market intelligence Phase 4): t -> the Market Context of the
        # candles finished before t (analyser.context.ContextBefore), set by whoever runs the strategies; None: no
        # regime, the existing checks decide
        self.context: Any = None
        # PMA_VALIDATION_<STRATEGY> (owner, 21 December 2026; off if left out): the PMA validation step's callable,
        # (strategy, t, direction, entry, own movement) -> verdict, set by the engine (ProspectiveRecorder.validation);
        # None: never read
        self.pma_validation: Any = None
        # EMA_PULLBACK_INTRABAR (owner, 17 December 2026): the EMA pullback driven by every live tick once the engine
        # has started (pullback_live), the tick log for the replay and the start-up rebuild (tick_source: a stored
        # candle -> its ticks, or None), and the ticks that arrive before the candle before them is taken
        self.pullback_live = False
        self.tick_source: Any = None
        self._pb_waiting: list = []
        # BREAKOUT_HOURLY_RANGE_SETUP (off if left out): the breakout's setup from the Market Context's hourly layer,
        # stepped by the strategies themselves on the stored candles, one finished candle at a time (live, a restart and
        # a replay agree; strategies/breakout/hourly_range.py); None while it is off, and then nothing is read
        from strategies.breakout.hourly_range import HourlyRangeSource, hourly_range_on
        self.hourly_range = HourlyRangeSource(settings, store) if hourly_range_on(settings) else None

    def context_before(self, t: datetime) -> Any:
        return None if self.context is None else self.context(t)

    def levels_at(self, t: datetime, memo: Any = None) -> Any:
        """The strategies' levels for the candle starting at t: the bot's levels (levels.current.build, from `memo`,
        this call's view of the store by default), plus the live STP zones while STP_AUTHORISES_ENTRIES is on."""
        lv = build(self.s, memo if memo is not None else self.memo, t)
        if self.stp is not None:
            from stp.levels import with_stp
            lv = with_stp(lv, self.stp.state_at(t))
        return lv

    def stp_version(self) -> Any:
        """What changes when STP's file changes (the engine renews its levels for the forming candle then)."""
        return None if self.stp is None else self.stp.version()

    def _zone_reversals(self, c: Any, band: Any, levels: Any, found: list, copy: bool) -> list:
        """LEVEL_REVERSAL_PLANNER_ZONES: the level reversal's ideas at the live STP zones' levels, from a watcher and
        a reader of their own (copies of them for the forming candle), without one the level reversal already has
        (`found`) at that time in that direction. Nothing while the switch is off."""
        if self.zone_watcher is None or (copy and not switch_on(self.s, "level_reversal")):
            return []
        from stp.live_zones import zone_levels
        watcher, reader = (fork(self.zone_watcher), fork(self.zone_reversal)) if copy else (self.zone_watcher,
                                                                                         self.zone_reversal)
        events = watcher.on_candle(c, band, zone_levels(self.s, levels, self.live_zones.state_at(c.start), c.start))
        have = {(x.time, x.direction) for x in found if x.strategy == LEVEL_REVERSAL}
        return [x for x in reader.on_candle(c, watcher, events) if (x.time, x.direction) not in have]

    def _at_live_zone(self, cand: Any, idea: Idea, start: datetime) -> Idea:
        """BOLLINGER_BOUNCE_PLANNER_ZONES: an hourly Bollinger bounce not at a live STP zone is refused, with the
        reason added to any other. Judged once, at the first look at the candle it opens in."""
        if self.live_zones is None or cand.strategy != BOLLINGER_BOUNCE:
            return idea
        from prices.model import parse_iso
        from stp.live_zones import bounce_on, bounce_zone
        if not bounce_on(self.s):
            return idea
        key = (start, cand.direction, cand.context["rejection_candle"])
        got = self._bounce_verdicts.get(key)
        if got is None:
            got = self._bounce_verdicts[key] = bounce_zone(
                self.s, self.live_zones.state_at(start), cand.direction, cand.context["pierce_extreme"],
                parse_iso(cand.context["rejection_candle"]), start)
        o, why = got
        if o is None:
            idea.allowed = False
            idea.blocked_by = "; ".join(x for x in (idea.blocked_by, f"BOLLINGER_BOUNCE_PLANNER_ZONES: {why}") if x)
        else:
            idea.context["stp_zone_plan"] = o["id"]
            idea.steps.append(f"{why} (BOLLINGER_BOUNCE_PLANNER_ZONES)")
        return idea

    def _fresh(self) -> None:
        """A new view of the candle store for this call, as the analyser takes for each of its calls."""
        self.memo = MemoStore(self.store)

    def _new_week(self) -> None:
        s = self.s
        self.week_open = self.tracker.week_open
        self.warm = last_candles(self.memo, "5m", self.week_open, s.market_states.indicator_warm_up_candles)
        self.week: list = []
        self.done = 0
        self.pivots: dict = {}
        self.grind = SlowGrind(s)
        self.pullback = EmaPullback(s, self._hourly(self.hourly_end or self.week_open))
        self.pullback.live, self.pullback.ticks_for = self.pullback_live, self.tick_source
        self.watcher = RejectionWatcher(s, design_only=True)
        self.breakout = Breakout(s)
        self.reversal = LevelReversal(s)
        self.zone_watcher = self.zone_reversal = None
        from stp.live_zones import level_reversal_on
        if self.live_zones is not None and level_reversal_on(s):
            self.zone_watcher = RejectionWatcher(s, design_only=True)
            self.zone_reversal = LevelReversal(s, zones_only=True)
        self._bounce_verdicts = {}
        # LEVEL_REVERSAL_CHASE_LIMIT_KEPT (owner, 18 December 2026: admission corrections C; off if left out)
        self.chase = ChaseLimits(s)
        self.bounce = BollingerBounce(s)
        self.bounce.warm(self.warm)
        self.sessions = [AsianRangeBreakout(s), SessionSweep(s), NewYorkOpenReversal(s)]
        for x in self.sessions:
            x.warm(self.warm)
        if self.stp_structural_source is not None and not getattr(s.switches, "stp_structural_zone_entry", False):
            # STP_STRUCTURAL_ZONE_ENTRY (owner, 14 December 2026): the zone entry replaces this watcher (bounce,
            # rejection and confirmation are no longer required); it is not built, so no STP structural candle idea
            from strategies.stp_structural.strategy import StpStructural
            self.stp_structural = StpStructural(s, self.stp_structural_source)

    def _hourly(self, end: datetime) -> HourlyTrendReader:
        return HourlyTrendReader(self.s, last_candles(self.memo, "1h", end, self.s.ema_pullback.hourly_history_candles))

    def state_after(self, i: int):
        """The analyser's state after week candle i (before the week's first candle: consolidation)."""
        t = self.week[i].start if i >= 0 else None
        before = [ch for ch in self.tracker.changes if t is not None and ch.time <= t]
        return (SimpleNamespace(state=before[-1].state, direction=before[-1].direction, trend_type=before[-1].trend_type,
                                since=before[-1].time)
                if before else SimpleNamespace(state=CONSOLIDATION, direction=NONE, trend_type=None, since=None))

    def pivot_at(self, t: datetime, keep: bool = True):
        """The pivot at t. Kept for a finished candle (step); the live check (keep=False) only reads one already
        kept, so a pivot worked out before that candle's data was all stored is never kept."""
        if t in self.pivots:
            return self.pivots[t]
        got = [lv.price for lv in build(self.s, self.memo, t).levels if lv.type == PIVOT]
        p = got[0] if got else None
        if keep:
            self.pivots[t] = p
        return p

    def live_price(self, partial: Any, t: datetime, price: Any) -> None:
        """EMA_PULLBACK_CANCEL_ON_EMA21_CROSS (owner, 17 December 2026): one live price (the chart side) given to the
        EMA pullback ITSELF (not a copy), before peek(), so a setup is cancelled at once when the price crosses its 21
        EMA, and one whose entry the price reached first is marked. Only when peek() would look at this candle.
        Nothing while the switch is off (EmaPullback.on_live_price)."""
        if self.week_open is None or self.week_open != self.tracker.week_open or not self.week:
            return
        if partial.start <= self.week[-1].start or self.waiting_for_finished_candle(partial.start):
            return
        if switch_on(self.s, "ema_pullback_intrabar"):
            return                                       # every tick goes to pullback_tick instead
        self.pullback.on_live_price(t, price)

    # ---- EMA_PULLBACK_INTRABAR (owner, 17 December 2026: design 02f8fc9, "with both safeguards") ----------------------

    def pullback_go_live(self, now: datetime) -> list[str]:
        """After start-up (the week so far taken, with the logged ticks where the tick log covers a candle and the
        candle path elsewhere): setups armed on the candle path are dropped; the forming candle's logged ticks so far
        go through the strategy with nothing sent (an entry they reach happened while the bot was down); from now on
        every live tick drives it. Returns what was noted."""
        self.pullback_live = True
        if not self.week or not switch_on(self.s, "ema_pullback_intrabar"):
            if self.week_open is not None:
                self.pullback.live = True
            return []
        pb = self.pullback
        pb.live, pb.ticks_for = True, self.tick_source
        notes = []
        n = pb.drop_candle_path_setups(now)
        if n:
            notes.append(f"{n} EMA pullback setup(s) armed on the candle path dropped at start-up")
        start = self.week[-1].end
        if self.tick_source is not None and start <= now and not self.waiting_for_finished_candle(
                now - timedelta(minutes=now.minute % 5, seconds=now.second, microseconds=now.microsecond)):
            from types import SimpleNamespace
            got = self.tick_source(SimpleNamespace(start=start, end=now))
            for t, price in got or []:
                for cand in pb.on_tick(t, price):
                    notes.append(f"EMA pullback {cand.direction} entry {cand.entry_price} reached at {t:%H:%M:%S} UTC "
                                 "while the bot was down: not sent")
            if got:
                pb.last_tick = got[-1][0]
        return notes

    def pullback_tick(self, tick: Any) -> list[tuple[Idea, Any]]:
        """EMA_PULLBACK_INTRABAR: one live tick to the EMA pullback ITSELF; the ideas whose entry it reached (checked as
        at entry: the state after the last finished candle), each with its tick. A tick whose candle before is not yet taken waits
        (pullback_flush, after that candle is taken): the strategy's lines are that candle's EMAs."""
        if not (self.pullback_live and switch_on(self.s, "ema_pullback_intrabar")):
            return []
        if self.week_open is None or self.week_open != self.tracker.week_open or not self.week:
            return []
        start = tick.time - timedelta(minutes=tick.time.minute % 5, seconds=tick.time.second,
                                      microseconds=tick.time.microsecond)
        if start <= self.week[-1].start:
            return []                                    # a late tick of a candle already taken
        if self.waiting_for_finished_candle(start) or self._pb_waiting:
            self._pb_waiting.append(tick)
            if self.waiting_for_finished_candle(start):
                return []
            return self.pullback_flush()
        return self._pullback_ideas([(tick, self.pullback.on_live_tick(
            tick.time, getattr(tick, self.s.chart.price), float(self.s.tick_strategies.max_gap_seconds)))])

    def pullback_flush(self) -> list[tuple[Idea, Any]]:
        """The ticks that waited for the candle before them, in order, once it is taken (each idea keeps its tick)."""
        out = []
        while self._pb_waiting:
            tick = self._pb_waiting[0]
            start = tick.time - timedelta(minutes=tick.time.minute % 5, seconds=tick.time.second,
                                          microseconds=tick.time.microsecond)
            if self.week and start > self.week[-1].start and self.waiting_for_finished_candle(start):
                break
            self._pb_waiting.pop(0)
            if not self.week or start <= self.week[-1].start:
                continue
            out.append((tick, self.pullback.on_live_tick(tick.time, getattr(tick, self.s.chart.price),
                                                         float(self.s.tick_strategies.max_gap_seconds))))
        return self._pullback_ideas(out)

    def _pullback_ideas(self, got: list) -> list[tuple[Idea, Any]]:
        if not any(c for _, c in got):
            return []
        s, side = self.s, self.s.chart.price
        self._fresh()
        ema100 = ema(self.warm + self.week, side, s.analyser.direction_ema_periods)
        st = self.state_after(len(self.week) - 1)
        e100 = ema100.get(self.week[-1].start)
        out = []
        for tick, cands in got:
            for cand in cands:
                start = tick.time - timedelta(minutes=tick.time.minute % 5, seconds=tick.time.second,
                                              microseconds=tick.time.microsecond)
                idea = check(s, s.market.pair, cand, st, self.pivot_at(start, keep=False), e100,
                             self.context_before(start), validate=self.pma_validation)
                out.append((idea, tick))
        return out

    def peek(self, partial: Any, levels: Any = None) -> list[Idea]:
        """The live check (design 3: a trade opens as soon as the live price reaches its trigger): the strategies'
        COPIES are given the 5-minute candle forming now, as far as it has gone (`partial`), exactly as step()
        gives them a finished one; the ideas whose entry price it has reached are returned (checked, as at
        entry: the state after the last finished candle). Nothing in the strategies changes. `levels`: the levels
        for the forming candle (worked out here if not given)."""
        s, side = self.s, self.s.chart.price
        if self.week_open is None or self.week_open != self.tracker.week_open or not self.week:
            return []
        if partial.start <= self.week[-1].start:
            return []
        if self.waiting_for_finished_candle(partial.start):
            return []
        on, intrabar = (lambda key: switch_on(s, key)), switch_on(s, "ema_pullback_intrabar")
        if self.could_open(partial) is None:
            return []                                       # nothing copied, no indicator worked out (v1.15 section 3.1)
        self._fresh()
        allc = self.warm + self.week + [partial]
        sg_ema = ema(allc, side, s.slow_grind.ema_periods)
        fast, slow = ema(allc, side, s.ema_pullback.fast_ema_periods), ema(allc, side, s.ema_pullback.slow_ema_periods)
        ema100 = ema(self.warm + self.week, side, s.analyser.direction_ema_periods)
        f = self.tracker.history[-1][0]                     # the band as it stood at the last finished candle
        band = Band(partial.start, f.middle, f.upper, f.lower) if f.upper is not None else None
        watcher = fork(self.watcher)
        # a strategy that is off can open nothing: no copy of it is made or asked (its own finished candles go on)
        breakout, grind, reversal, bounce = (fork(x) if on(k) else None for x, k in (
            (self.breakout, "breakout"), (self.grind, "slow_grind"), (self.reversal, "level_reversal"), (self.bounce, "bollinger_bounce")))
        pullback = fork(self.pullback) if on("ema_pullback") and not intrabar else None    # intrabar: its own every-tick path
        sessions = [fork(x) for x in self.sessions if on(SESSION_KEY[type(x)])]
        stp_structural = self.stp_structural.fork() if self.stp_structural is not None else None
        lv = levels if levels is not None else self.levels_at(partial.start)
        events = watcher.on_candle(partial, band, lv)
        # (no analyser change and no hourly break on a forming candle: a breakout setup is made only at a candle's close)
        cands = ((breakout.on_candle(partial, None, None, fast.get(partial.start), slow.get(partial.start), None)
                  if breakout is not None else [])
                 + (grind.on_candle(partial, sg_ema.get(partial.start)) if grind is not None else [])
                 + (pullback.on_candle(partial, fast.get(partial.start), slow.get(partial.start)) if pullback is not None else [])
                 + (bounce.on_candle(partial) if bounce is not None else []) + bounce_5m_candidates(watcher, events, self.stp is not None)
                 + range_candidates(watcher, events, s.chart.price if pma_validation_on(s, RANGE_TRADE) else None)
                 + (reversal.on_candle(partial, watcher, events) if reversal is not None else [])
                 + [x for strat in sessions for x in _session_candle(strat, partial, fast, slow)]
                 + (stp_structural.on_candle(partial) if stp_structural is not None else [])
                 + self._edge_entries(partial))
        cands += self._zone_reversals(partial, band, lv, cands, copy=True)
        st = self.state_after(len(self.week) - 1)
        e100 = ema100.get(self.week[-1].start)
        ctx = self.context_before(partial.start) if cands else None
        return [self._at_live_zone(cand, self.chase.apply(cand, check(
                    s, s.market.pair, cand, st, self.pivot_at(partial.start, keep=False), e100, ctx,
                    validate=self.pma_validation)), partial.start) for cand in cands]

    def could_open(self, c: Any, levels: Any = None) -> tuple | None:
        """What a strategy could open on in the forming candle, from what each is already waiting for: the setups whose
        trigger price it has gone through, the slow grind's broken pause edges, a confirmed bounce due at this open, a range
        edge entry. None: nothing, and peek() would find nothing. The same answer as before in the same candle: peek() would
        find the same ideas as before, because their entry prices and all their conditions are fixed until a candle finishes
        or the levels change (the spread's one part in them, a spike, is in the answer). A strategy that cannot be told so
        simply makes every price a new answer. Reads only; tests/technical/test_live_check_v115.py."""
        s = self.s
        on = lambda key: switch_on(s, key)                  # noqa: E731
        if on("breakout") or on("ema_pullback") and not on("ema_pullback_intrabar") or any(on(SESSION_KEY[type(x)]) for x in self.sessions):
            return (c,)
        lr = on("level_reversal")
        got = (reached(self.watcher, c), reached(self.zone_watcher, c) if lr and self.zone_watcher is not None else (),
               reached(self.stp_structural.watcher, c) if self.stp_structural is not None else (),
               self.grind.reached(c) if on("slow_grind") else (),
               tuple(x.direction for x in self.bounce.due) if on("bollinger_bounce") else (),
               tuple(x.direction for x in self._edge_entries(c)))
        return (c.start, len(self.week), id(levels), self.watcher.spike(c)) + got if any(got) else None

    def _edge_entries(self, c: Any) -> list:
        """EDGE_ENTRY (range trading correction RT-2; off if left out): the range trade's idea at the open of the
        candle straight after the regime's confirmed rejection at a range edge (strategies/range_trade edge_entry),
        from the Market Context of the candles finished before `c`. Nothing is read while the switch is off."""
        if not (switch_on(self.s, "edge_entry") and switch_on(self.s, "regime_admission")) or self.context is None:
            return []
        return edge_entry(self.s, self.context_before(c.start), c)

    def waiting_for_finished_candle(self, start: datetime) -> bool:
        """True while the 5-minute candle before the forming one (starting at `start`) is not yet taken: in the
        market's hours and newer than the last finished candle the strategies have. At each candle's turn the live
        prices of the new candle arrive before IG's finished candle is stored (18 November 2026: a breakout idea at
        15:45:00, before the 15:40 candle was stored at 15:45:00); the strategies' copies would otherwise be given
        the new candle straight after the one before last, missing a candle: a setup already triggered or cancelled
        in it could trigger again. The live check waits (only seconds, normally) until that candle is stored and
        taken; nothing in the strategies' rules changes. A candle IG never sends pauses the live check for one
        candle; the candle-close step still sends what it finds then, as for a gap in the live prices."""
        prev = start - timedelta(minutes=5)
        return self.week[-1].start < prev and self.hours.is_open(prev)

    def step(self) -> list[tuple[Any, Idea]]:
        """Run the strategies on every candle the tracker has taken since the last call: [(candle, idea)]."""
        return [(c, idea) for c, ideas in self.steps() for idea in ideas]

    def steps(self, before_check=None):
        """Advance and yield a single candle, including candles with no ideas."""
        s, side = self.s, self.s.chart.price
        self._fresh()
        if self.tracker.week_open != self.week_open:
            self._new_week()
        hist = self.tracker.history
        for i in range(self.done, len(hist)):
            out = []
            f = hist[i][0]
            c = f.candle
            self.week.append(c)
            allc = self.warm + self.week
            sg_ema = ema(allc, side, s.slow_grind.ema_periods)
            fast, slow = ema(allc, side, s.ema_pullback.fast_ema_periods), ema(allc, side, s.ema_pullback.slow_ema_periods)
            ema100 = ema(allc, side, s.analyser.direction_ema_periods)
            if self.hourly_end is None:
                self.pullback.hourly = self._hourly(c.end)
            self.pullback.live, self.pullback.ticks_for = self.pullback_live, self.tick_source
            changes = self.tracker.changes
            change_at = {ch.time: (k, ch) for k, ch in enumerate(changes)}
            band = Band(c.start, f.middle, f.upper, f.lower) if f.upper is not None else None
            lv = self.levels_at(c.start)
            events = self.watcher.on_candle(c, band, lv)
            kc = change_at.get(c.start)
            since = changes[kc[0] - 1].time if kc and kc[0] > 0 else None
            hourly = self.hourly_range.at(c) if self.hourly_range is not None else None
            cands = (self.breakout.on_candle(c, kc[1] if kc else None, since, fast.get(c.start), slow.get(c.start),
                                             hourly)
                     + self.grind.on_candle(c, sg_ema.get(c.start))
                     + self.pullback.on_candle(c, fast.get(c.start), slow.get(c.start))
                     + self.bounce.on_candle(c) + bounce_5m_candidates(self.watcher, events, self.stp is not None)
                     + range_candidates(self.watcher, events, s.chart.price if pma_validation_on(s, RANGE_TRADE) else None)
                     + self.reversal.on_candle(c, self.watcher, events)
                     + [x for strat in self.sessions for x in _session_candle(strat, c, fast, slow)]
                     + (self.stp_structural.on_candle(c) if self.stp_structural is not None else [])
                     + self._edge_entries(c))
            cands += self._zone_reversals(c, band, lv, cands, copy=False)
            if before_check is not None:
                before_check(c)
            if cands:
                st = self.state_after(i - 1)
                e100 = ema100.get(self.week[i - 1].start) if i > 0 else None
                ctx = self.context_before(c.start)
                for cand in cands:
                    idea = self.chase.apply(cand, check(s, s.market.pair, cand, st, self.pivot_at(c.start), e100, ctx,
                                                             validate=self.pma_validation))
                    idea = self._at_live_zone(cand, idea, c.start)
                    self.chase.note(cand, idea, ctx)    # LEVEL_REVERSAL_CHASE_LIMIT_KEPT: kept from finished candles
                    out.append(idea)
            self.done = i + 1
            yield c, out


def run(settings: Any, store: CandleStore, start: datetime, end: datetime) -> Replay:
    check_same_pair(settings, store)
    memo = MemoStore(store)
    tracker = StateTracker(settings, memo)
    tracker.replay(end)
    if not tracker.history:
        return Replay([])
    runner = StrategyRunner(settings, memo, tracker, hourly_end=end)
    if switch_on(settings, "regime_admission"):         # Phase 4: the context stepped on the stored candles
        from analyser.context import ContextBefore
        runner.context = ContextBefore(settings, store)
    ideas = [idea for c, idea in runner.step() if start <= c.start < end]
    out = Replay(ideas, states={c.start: runner.state_after(i) for i, c in enumerate(runner.week)})
    out.notes = {"slow grind": runner.grind.notes, "EMA pullback": runner.pullback.notes, "breakout": runner.breakout.notes,
                 "Bollinger bounce": runner.bounce.notes, "Asian range breakout": runner.sessions[0].notes,
                 "session sweep": runner.sessions[1].notes, "New York open reversal": runner.sessions[2].notes}
    out.watcher = runner.watcher
    return out


def replay(settings: Any, store: CandleStore, start: datetime, end: datetime) -> list[Idea]:
    return run(settings, store, start, end).ideas
