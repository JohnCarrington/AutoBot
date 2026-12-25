"""Putting it together (design sections 1, 3, 4, 6, 7 and 13): the strategies, the safety rules, the order
sender and the trade manager, run inside the price service on its IG login.

  * After each finished 5-minute candle is stored: the analyser takes it (this engine's own StateTracker, as the
    replay); the trade manager runs every open trade on it (the scheduled closes, IG's stop and take profit, the
    slow grind's lock, the range trade's half close, the close on a rejection at a level, "watching a level");
    then the strategies run on it (strategies.replay.StrategyRunner, the same code as the replay) and every idea
    goes to the order sender, which applies the safety rules before anything is sent. A trade it opens is handed
    to the trade manager.
  * Every second, the latest price from the stream: the trade manager runs every open trade on it.
  * The master switch TRADING (.env): while it is off, everything runs and is recorded but the order sender is in
    paper mode: no order is ever sent to IG.
  * At start-up: the order sender's start-up (live: finds its own trades at IG; reads the funds), the trade
    manager takes over the open trades, and the strategies replay the week from its open up to now WITHOUT
    sending anything for the past, so they carry on from where the week is.
  * Live entries (design 3: a trade opens as soon as the live price reaches its trigger): on every live price the
    5-minute candle forming so far is given to COPIES of the strategies (StrategyRunner.peek, the same code as for
    a finished candle), once the candle before it has been stored and taken (at each candle's turn the live prices
    arrive before IG's finished candle; StrategyRunner.waiting_for_finished_candle); an idea whose entry price it has reached goes to the order sender at once. When that
    candle finishes, the strategies take it as always (so their state, and the replay, are unchanged) and an idea
    already sent live is not sent again; one the live prices did not show (a gap in the stream) is sent then.
    A trade opened during a candle is not run on that candle's earlier prices.
  * The Bollinger bounce (design 3.3; owner, 15 November 2026) opens at the open of the candle after its
    confirmation candle: live, on that candle's first price. It is never sent late: an entry the live prices did
    not show (a gap in the stream) is recorded as not sent. It closes nothing else when it opens. Once it has
    been 12 pips up its stop trails behind the last 3 finished candles (the trade manager, after each finished
    candle; the last candles are seeded from the store at start-up).
  * The session strategies (design 3.7 to 3.9; owner, 16 November 2026: the Asian range breakout, the session sweep
    and the New York open reversal) open the same way: at the next candle's open, live on its first price, never
    sent late, with the same trail (each with its own settings).
  * The trade manager's saved state (each open trade's best pips so far, half close, watching a level) is restored
    at start-up.
  * Records (records/book.py, design 9): every trade (opened and closed, with everything section 9 lists) and every
    decision (ideas and why they were blocked, the order sender's answers, the analyser's state changes, the trade
    manager's decisions, the pause switch); the daily and weekly summaries at trading.daily_summary_at (20:35 UK).
  * Telegram: "trade opened" and "trade closed" for every real trade (TRADING on); the daily summary every weekday
    (marked paper while TRADING is off).
  * The pause switch: while the file trading.pause_file exists, no new trade is sent; open trades are still run.
  * The dashboard's status (dashboard.status_folder/<PAIR>/status.json, every dashboard.status_every_seconds):
    the analyser's state and direction, the strategies allowed now, the open trades with live pips, today's
    trades and pips, warnings, whether TRADING is on and whether new trades are paused.
"""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable

from analyser.day_direction import day_directions
from analyser.market_state import MemoStore, StateTracker
from analyser.trend_day import trend_day_at
from orders.sender import OrderSender, Result
from records.book import Book, daily_text
from trading.opportunity import OpportunityRecorder, fields as opportunity_fields
from trading import authority, prospective_recording as prospective
from trading.reasons import level_note, one_line, take_profit_kind
from levels.current import build
from prices.calendar import floor_5m
from prices.model import Candle, plain
from strategies.common import (DIRECT_MOVEMENT, SESSION_STRATEGIES, STP_STRUCTURAL, TICK_STRATEGIES, most_trail_candles,
                               opens_at_next_candle)
from strategies import entry_filters
from stp.gate import gated as stp_gated
from strategies.replay import StrategyRunner
from trade_manager.manager import Bar, Rejection, TradeManager, plan

log = logging.getLogger("autobot.trading")
UTC = timezone.utc


def _iso_utc(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def broker_exits(mt: Any, t: Any) -> None:
    """A recovered trade (accounted for by IG only after it was sent) is managed on IG's ACTUAL attached exits: its
    stop distance comes from IG's stop already (orders/sender.py _adopt), and here its take-profit distance from
    IG's limit, where IG gave one (pre-deployment verification, 27 November 2026). Every other trade unchanged."""
    if getattr(mt, "management_policy", None):
        stop = t.stop_level if t.stop_level is not None else (t.recovery or {}).get("ig_stop_level")
        if stop is not None:
            mt.stop_level = Decimal(str(stop))
    if getattr(t, "adopted", False) and (t.recovery or {}).get("ig_limit_level") and (t.recovery or {}).get("take_profit_pips"):
        mt.take_profit_pips = Decimal(str(t.recovery["take_profit_pips"]))


def recovery_of(idea: Any, td: str | None) -> dict:
    """What the records and the trade manager need if IG accounts for this order only later (owner, 27 November
    2026): recorded with the order before IG is contacted (orders/sender.py place)."""
    out = {"entry_price": str(idea.entry_price),
           "market_state": f"{idea.state} {idea.state_direction}" + (f", {idea.trend_type}" if idea.trend_type else ""),
           "reason": one_line(idea), "level": level_note(idea), "steps": list(idea.steps), "trend_day": td}
    plan_ = (getattr(idea, "context", None) or {}).get("stp_plan")
    if plan_:                                               # STP structural's frozen plan travels with its order
        out["stp_plan"] = plan_
    tick = (getattr(idea, "context", None) or {}).get("tick")
    if tick:                                                # a tick strategy's signal tick (its exits after a restart)
        out["tick"] = tick
    return out


def stp_exits(settings: Any, direction: str, fill: Any, stp_plan: dict | None) -> dict | None:
    """An STP structural trade's targets from its frozen plan (strategies/stp_structural trade_exits); None for every
    other trade, whose targets are its strategy's settings, as before."""
    if not stp_plan or fill is None:
        return None
    from strategies.stp_structural.strategy import trade_exits
    return trade_exits(settings, direction, fill, stp_plan)


def analyser_rejections(watcher: Any, at: datetime) -> list[Rejection]:
    """The analyser's confirmed rejections at levels that count, triggered in the candle starting at `at`."""
    out = []
    for e in watcher.events:
        if e.version == "bounce" and e.kind == "trigger" and e.time == at:
            st = watcher.setups[e.setup - 1]
            levels = [p for p in st.pierced if "Bollinger" not in p["what"]]
            if levels and st.counts:
                out.append(Rejection(e.direction, e.price, ", ".join(f"{p['what']} {p['price']}" for p in levels)))
    return out


def analyser_watching(watcher: Any) -> set[str]:
    """The directions of the analyser's bounce setups running now at levels that count."""
    return {st.direction for st in watcher.setups
            if st.version == "bounce" and st.status == "running" and st.counts
            and any("Bollinger" not in p["what"] for p in st.pierced)}


def _pma_validation_field(idea) -> dict:
    """PMA_VALIDATION_<STRATEGY>: the verdict on the idea's decision row, only when the strategy's switch is on and
    the step was applied; {} otherwise (the row exactly as before)."""
    v = getattr(idea, "pma_validation", None)
    return {} if v is None else {"pma_validation": v}


class _ExecutionAssessment:
    """Apply the approved opportunity assessment to the actual order geometry, not a nominal trigger."""
    def __init__(self, engine):
        self.engine = engine

    def applies(self, strategy):
        from strategies.common import pma_validated
        return strategy != STP_STRUCTURAL and (pma_validated(self.engine.s, strategy) or strategy in TICK_STRATEGIES)

    def __call__(self, idea, now, quote, stop_points, tp):
        e = self.engine
        bid, offer = (Decimal(str(x)) for x in quote)
        buy = idea.direction == "buy"
        entry = offer if buy else bid
        sign = 1 if buy else -1
        ppp = Decimal(e.s.market.points_per_pip)
        own = {"stop": entry - sign * stop_points,
               "target": None if tp is None else entry + sign * Decimal(tp) * ppp}
        ctx = idea.context
        why = None
        if idea.strategy not in TICK_STRATEGIES and not ctx.get("edge_entry"):
            # The trigger must still be reached at the actual send, not merely in an earlier candle extreme.
            chart = bid if e.s.chart.price == "sell" else offer
            slip = sign * (chart - Decimal(idea.entry_price)) / ppp
            if slip < 0:
                why = "the current chart price no longer reaches the entry trigger"
            elif idea.strategy == "EMA pullback" and getattr(e.s.switches, "ema_pullback_intrabar", False):
                if slip > Decimal(e.s.ema_pullback.intrabar_max_entry_slippage_pips):
                    why = "the current quote exceeds the existing EMA Pullback slippage limit"
        if why is None:
            if idea.strategy in TICK_STRATEGIES:
                why = e.prospective._structural_refusal(idea.strategy, idea.direction, entry, own)
            else:
                v = e.prospective.validation(idea.strategy, now, idea.direction, entry, own)
                if v["outcome"] == "contradicted" or (v["outcome"] == "unresolved"
                        and getattr(e.s.pma_validation, "unresolved", "refuse") != "admit"):
                    why = v["why"]
        ctx["execution_assessment"] = {"at": now.isoformat(), "entry": str(entry), "stop": str(own["stop"]),
                                       "target": None if own["target"] is None else str(own["target"]),
                                       "passed": why is None, "why": why}
        return why


class Trading:
    def __init__(self, settings: Any, store: Any, client: Any, alerts: Any, *, trading_on: bool,
                 now: Callable[[], datetime] = lambda: datetime.now(UTC),
                 quote: Callable[[], tuple[Decimal, Decimal] | None] = lambda: None,
                 calendar: list | None = None, replay_end: datetime | None = None,
                 sleep: Callable[[float], None] | None = None):
        """`replay_end`: a replay (the replay check): the hourly trend read once up to it, each new trade run on
        the candle it opened in, as the research. `calendar`: the economic calendar (None: the one on disk)."""
        self.trading_on, self.calendar, self.replay = trading_on, calendar, replay_end is not None
        # The one movement and opportunity decision for every strategy (specification v1.15; trading/authority.py).
        # Always there on live prices: no switch, and nothing in .env, can leave it out
        shared = authority.mandatory(self)
        if shared:
            settings = authority.operational(settings)
        self.s, self.store, self.alerts, self.now = settings, store, alerts, now
        # The analyser and the strategies each read the store afresh on every call (never a copy kept from
        # start-up; owner, 11 November 2026)
        self.tracker = StateTracker(settings, store)
        self.runner = StrategyRunner(settings, store, self.tracker, hourly_end=replay_end)
        # REGIME_ADMISSION (owner, 8 December 2026: market intelligence Phase 4, P4-D6; off if left out): the ideas are
        # checked against the market regime of the candles finished before them: live, the Market Context the price
        # service published (it needs MARKET_CONTEXT); a replay, its own context engine on the stored candles
        # REGIME_MANAGEMENT (owner, 8 December 2026: Phase 5, P5-D5; off if left out): each trade's premise from the same
        # context, and the trade manager's structural events from the context of each finished candle
        self.context_source = None
        self._structure_unmatched = False                   # D-MI-1: a missing context already warned about
        admit = getattr(settings.switches, "regime_admission", False)
        manage = getattr(settings.switches, "regime_management", False)
        if admit or manage:
            from analyser.context import ContextBefore
            self.context_source = ContextBefore(settings, store if replay_end is not None else None)
            if admit:
                self.runner.context = self.context_source
            if replay_end is None and not getattr(settings.switches, "market_context", False):
                log.warning("%s on but MARKET_CONTEXT is off: no context is published, so the regime refuses and "
                            "manages nothing and the existing checks and exits decide.",
                            " and ".join(n for n, on in (("REGIME_ADMISSION", admit), ("REGIME_MANAGEMENT", manage))
                                         if on) + (" are" if admit and manage else " is"))
        self.quote = quote
        kw = {"sleep": sleep} if sleep is not None else {}
        self.sender = OrderSender(settings, client, alerts, now=now, quote=quote, paper=not trading_on, **kw)
        self.manager = TradeManager(settings, self.sender, now=now, ig_confirms=trading_on)
        self.book = Book(settings, paper=not trading_on)
        self.manager.on_decision = lambda t, d, sent: self.book.decision(
            "trade manager", self.now(), reference=t.reference, strategy=t.strategy, decision=d.kind,
            price=d.price, pips=d.pips, why=d.why, order_sender=getattr(sent, "what", None))
        # Johnny's slow-grind trend day (owner, 21 November 2026; strategies/entry_filters.py): its start and cancel
        # are recorded; while it is on, the RSI stretch does not apply to trades in its direction
        self.trend_watch = entry_filters.TrendDayWatch(settings, record=lambda kind, t, **d: self._trend_record(kind, t, d))
        self.meta: dict = {}                                # reference -> what the records and messages need
        self._changes_seen = 0
        self._was_paused: bool | None = None
        self.ready = False
        self._lock = threading.RLock()
        self._last_tick = None
        self.opened: list[tuple[Any, Any]] = []            # (idea, trade manager's trade), for checks
        self._asked: Any = None                             # what the last live check was asked on (_live_entries)
        self.fired: set = set()                             # (strategy, direction, candle start) sent live
        self.partial: Candle | None = None                  # the 5-minute candle forming now, from the live prices
        self._levels: tuple | None = None                   # (candle start, its levels), for the live check
        # The tick strategies LSR and Momentum (owner, 11 December 2026; trading/tick_strategies.py): only while either
        # switch is on, and never in a replay of candles (they are not candle strategies). Off: nothing is built.
        self.ticks = None
        if replay_end is None:
            from trading.tick_strategies import TickStrategies, switched_on
            if switched_on(settings):
                self.ticks = TickStrategies(self)
        # STP structural's direct zone entry (STP_STRUCTURAL_ZONE_ENTRY; owner, 14 December 2026): every tick, bound to
        # the recommendation's ID, one trade per visit (trading/stp_zone_entry.py). Live only; off: nothing is built
        # EMA_PULLBACK_INTRABAR (owner, 17 December 2026): live only, the tick log for the EMA pullback's start-up
        # rebuild (strategies/ema_pullback/ticks.py; read only). Off, or a replay of candles: nothing is built
        if replay_end is None and getattr(settings.switches, "ema_pullback_intrabar", False):
            from strategies.ema_pullback.ticks import TickLogSource
            self.runner.tick_source = TickLogSource.for_settings(settings)
        self.zone_entry = None
        if replay_end is None:
            from trading import stp_zone_entry
            if stp_zone_entry.switched_on(settings):
                self.zone_entry = stp_zone_entry.ZoneEntry(self)
        # O-1 (OPPORTUNITY_RECORDING; owner, 15 December 2026: recording only): the opportunity as published, on every
        # idea record and on the trade record at open (trading/opportunity.py). Written, never read; off: {} (records
        # exactly as before)
        self.opportunity = OpportunityRecorder(self)
        # PROSPECTIVE_RECORD_<strategy> (owner, 20 December 2026: F-14..F-17, recording only; off if left out): STP's
        # prospective-movement record and the PMA's reading on that strategy's records. All off: nothing built
        self.prospective = prospective.ProspectiveRecorder(self)
        # Owner 22 Dec: operational alongside the existing strategies on IG DEMO. With TRADING off it runs the same way on
        # paper, like every other strategy (nothing is sent to IG): a replay runs exactly what the live service runs.
        self.direct_movement = None
        if (replay_end is None and settings.market.pair == "GBPUSD"
                and getattr(getattr(settings, "account", None), "account_type", None) == "demo"):
            from trading.direct_movement import LiveMovement
            self.direct_movement = LiveMovement(self)
        # its per-event queue: what each idea, trade open, candle and price needs for the record, taken at the moment
        # (no record built) and recorded only once the event's orders have all been sent (_recording_after)
        self._prospective_queue: list = []
        self._prospective_depth = 0
        # PMA_VALIDATION_<STRATEGY> (owner, 21 December 2026; off if left out): the strategies' PMA validation step
        # reads the recorder's PMA through this one narrow callable (LEVEL_2_DECISION_USE); all off: never set
        if prospective.validation_on(settings):
            self.runner.pma_validation = self.prospective.validation
        # OPPOSITE_POSITION_RULE=pma (owner, 21 December 2026, P6; needs PMA_DIRECTIONAL_ASSESSMENT): safety rule 12
        # reads the PMA's directional assessment through this one narrow callable (a direction -> its verdict)
        if (getattr(settings.switches, "opposite_position_rule", "off") == "pma"
                and prospective.directional_on(settings)):
            self.sender.pma_verdict = self.prospective.directional_verdict
        self.authority = None
        if shared:
            self.authority = authority.Authority(self)
            self.sender.movement_validation = self.authority
            self.runner.pma_validation = authority.at_the_order
            if self.runner.live_zones is not None:
                self.runner.live_zones = authority.Owned(self.runner.live_zones, self.authority)
            if self.zone_entry is not None:
                self.zone_entry.source = authority.Owned(self.zone_entry.source, self.authority)
        elif self._operational_pma() and not self.replay:
            self.sender.movement_validation = _ExecutionAssessment(self)

    # ---- start-up ------------------------------------------------------------------------------

    def start(self, now: datetime | None = None) -> None:
        with self._lock:
            now = now or self.now()
            self.sender.start()
            self._rebuild_meta()
            saved = self.manager.load_state()
            for t in [t for t in self.sender.trades.values() if t.status == "open"]:
                # the analyser's state as recorded on the trade when it opened (the emerging-trend ladder)
                mt = plan(self.s, t.reference, t.strategy, t.direction, t.opened_at, t.level, t.level, t.stop_pips,
                          self.calendar, self._trend_day(t.opened_at),
                          market_state=(self.meta.get(t.reference) or {}).get("market_state"),
                          exits=stp_exits(self.s, t.direction, t.level, (t.recovery or {}).get("stp_plan")),
                          management_policy=(t.recovery or {}).get("management_policy"))
                if t.half_closed:
                    mt.half_done, mt.state = True, "half close"
                if t.stop_level is not None:                # the bounce's stop already moved by its trail at IG
                    mt.stop_level = t.stop_level
                broker_exits(mt, t)                         # a recovered trade: IG's own attached limit
                mt.bars = 1                                 # already open: no entry-candle rule
                if self.manager.restore(mt, saved):         # its best pips so far, half close, watching
                    log.info("Trade %s: its saved best (%s pips) restored.", t.reference, mt.best)
                if t.half_closed and t.strategy == STP_STRUCTURAL:  # the order journal's half close stands over a
                    mt.half_done, mt.state = True, "half close"     # trade manager state saved before it
                if t.half_closed:
                    self._restore_half(mt, t)
                if getattr(t, "parts", None):                # STP projection R1: the order journal's part closes
                    self._restore_parts(mt, t)              # stand over an older trade manager state (082760d)
                self.manager.add(mt)
            self._unbooked_recoveries()                     # from the journal, not a memory queue (review R2)
            self._take_recovered()                          # orders IG accounted for only after they were sent
            self._take_gone()                               # trades IG closed while the bot was away
            self._restore_trend_day(now)
            self._after_bars()
            self._take_corrections()                        # IG's closes confirmed before a restart (review R3)
            if not self.replay:
                self.tracker.replay(now)
                self.runner.step()                          # the week so far: nothing is sent for the past
                if self._operational_pma() and self.context_source is not None:
                    self.prospective._decision_context = self.context_source(floor_5m(now))
                for note in (self.runner.pullback_go_live(now)  # EMA_PULLBACK_INTRABAR: from here, every tick
                             if hasattr(self.runner, "pullback_go_live") else []):
                    self.book.decision("EMA pullback start-up", now, strategy="EMA pullback", why=note)
                n = most_trail_candles(self.s)              # the last finished candles, for the trails
                self.manager.recent = [Bar.of(h[0].candle) for h in self.tracker.history[-n:]]
            if self.authority is not None:
                self.authority.start(now)
            self._changes_seen = len(self.tracker.changes)
            if self.ticks is not None:
                self.ticks.start(now)                       # warmed up from the tick log; their open trades' exits
            if self.zone_entry is not None:
                self.zone_entry.start(now)                  # its saved book; nothing rebuilt from past prices
            self.ready = True
            log.info("Trading %s: %d open trade(s) taken over; the strategies are up to %s.",
                     "ON" if self.trading_on else "OFF (paper trades, nothing sent to IG)",
                     len([t for t in self.manager.trades.values() if t.open]), now.strftime("%Y-%m-%d %H:%M UTC"))

    def _restore_half(self, mt: Any, t: Any) -> None:
        """After a restart, a trade already half closed (9 December 2026: the 07:07 STP structural buy, half closed at
        07:16, taken over at the 09:35 restart and closed at its take profit at 11:56, stopped trading on a half close
        that was in the saved state but not in the trade's decisions): its half close is given back as a decision, from
        the order journal's "half closed" record (IG's level and time), so that the whole trade is booked once, the half
        at its own level and the rest at its close. The saved half pips stand when the journal has no level."""
        from trade_manager.manager import HALF_CLOSE, Decision
        if any(d.kind == HALF_CLOSE for d in mt.decisions):
            return
        h = getattr(t, "half_close", None) or {}
        ppp = Decimal(self.s.market.points_per_pip)
        level, pips = h.get("level"), mt.half_pips
        if level is not None and mt.fill is not None:
            pips = ((mt.fill - level) if mt.direction == "sell" else (level - mt.fill)) / ppp
        if pips is None:
            log.warning("Trade %s: half closed before the restart, its half's level is not known: its result will be "
                        "recorded as unknown.", t.reference)
            return
        if level is None and mt.fill is not None:
            level = (mt.fill - pips * ppp) if mt.direction == "sell" else (mt.fill + pips * ppp)
        if mt.half_pips is None and h.get("size") and h.get("remaining") is not None:
            mt.half_share = h["size"] / (h["size"] + h["remaining"])
        mt.half_pips = pips
        mt.decisions.insert(0, Decision(HALF_CLOSE, level, pips, "half closed before the restart (the order journal)",
                                        mt.half_share, h.get("at")))
        log.info("Trade %s: its half close before the restart restored (%s pips at %s).", t.reference, pips, level)

    def _restore_parts(self, mt: Any, t: Any) -> None:
        """After a restart (STP projection R1, owner, 16 December 2026: 082760d): each part step the order journal shows
        closed ("part closed") is given back to the trade manager once, at IG's level (the saved one when the journal
        has none) and the share IG actually closed, with its break-even and protection armed (restore_part)."""
        ppp = Decimal(self.s.market.points_per_pip)
        for name, p in t.parts.items():
            saved = mt.parts_done.get(name) or {}
            if saved and not saved.get("skipped"):
                continue
            level = p.get("level")
            pips = None if level is None or mt.fill is None else \
                ((mt.fill - level) if mt.direction == "sell" else (level - mt.fill)) / ppp
            if level is None:
                log.warning("Trade %s: its %s part was closed before the restart at a level not known: its result will "
                            "be recorded as unknown.", t.reference, name)
            share = p.get("share") or next((x["share"] for x in mt.partials or () if x["step"] == name), Decimal(0))
            at = p.get("at")
            self.manager.restore_part(mt, name, {
                "price": None if level is None else str(level), "pips": None if pips is None else str(pips),
                "share": str(share), "at": None if at is None else _iso_utc(at),
                "why": f"its {name} part, closed before the restart (the order journal)"})
            log.info("Trade %s: its %s part close before the restart restored (%s pips at %s).", t.reference, name,
                     pips, level)

    # ---- Johnny's slow-grind trend day ---------------------------------------------------------------

    def _trend_on(self) -> bool:
        return bool(getattr(self.s.switches, "trend_day_rsi_off", False))

    def _trend_watch(self, bar: Any, refs: list | None = None) -> None:
        """A price or a 5-minute candle, with the trades open at it (`refs`: only these), to the trend-day watch."""
        if not self._trend_on():
            return
        trades = [t for ref, t in self.manager.trades.items() if t.open and (refs is None or ref in refs)]
        self.trend_watch.on_bar(bar, trades)

    def _trend_record(self, kind: str, t: datetime, data: dict) -> None:
        self.book.decision(kind, t, **data)
        log.info("Slow-grind %s: %s", kind, data.get("why", ""))

    def _restore_trend_day(self, now: datetime) -> None:
        """After a restart: today's recorded trend-day start and cancel, read back from decisions.jsonl."""
        import json
        f = self.book.decisions_file
        if not self._trend_on() or not f.exists():
            return
        kinds = (entry_filters.TREND_DAY_STARTED, entry_filters.TREND_DAY_CANCELLED)
        rows = []
        for line in f.read_text().splitlines()[-5000:]:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("kind") in kinds:
                rows.append(r)
        self.trend_watch.restore(rows, now)
        if self.trend_watch.direction is not None:
            log.info("Slow-grind trend day restored: %s since %s.", self.trend_watch.direction, self.trend_watch.started)

    def _trend_day(self, t: datetime) -> str | None:
        try:
            return trend_day_at(self.s, self.store, t).direction
        except Exception:                                   # noqa: BLE001  (no trend day if it cannot be worked out)
            return None

    # ---- each finished 5-minute candle --------------------------------------------------------------

    def on_candle(self, now: datetime) -> None:
        """After a new 5-minute candle is stored (the price service's after_new_candle)."""
        with self._lock, self._recording_after():
            if not self.ready:
                return
            self.tracker.advance(now)
            for ch in self.tracker.changes[self._changes_seen:]:
                self.book.decision("analyser state change", ch.time, state=ch.state, direction=ch.direction,
                                   trend_type=ch.trend_type, line=ch.line() if hasattr(ch, "line") else str(ch))
            self._changes_seen = len(self.tracker.changes)
            self._take_new_candles()
            if self._operational_pma():
                self.prospective.drain_pending()
            for idea, tick in (self.runner.pullback_flush()    # EMA_PULLBACK_INTRABAR: ticks that waited for the candle
                               if hasattr(self.runner, "pullback_flush") else []):
                self._pullback_entry(idea, tick)
            self._stp_structural_breaks(now)                # STP structural's closes on STP's own breaks
            self._stp_projection_protection(now)            # R1 step 2 (STP_PROJECTED_INTERMEDIATE): none armed, nothing
            if not self._operational_pma():
                self._structure(now)
                self._movement(now)
            self._levels = None                             # the forming candle's levels again, with this candle stored
            self._sync_ig()
            if self.trading_on:
                self.sender.reconcile("after the candle")   # the bot's open trades against IG's open positions
            self._take_recovered()
            self._take_gone()
            self._after_bars()
            self._take_corrections()
            if getattr(self, "direct_movement", None) is not None:
                self.direct_movement.boundary = None  # a delayed IG candle can arrive after the next tick

    def _take_new_candles(self) -> None:
        hist = self.tracker.history
        first = self.runner.done if self.runner.week_open == self.tracker.week_open else 0
        new = [h[0] for h in hist[first:]]
        operational = self._operational_pma()
        ideas_by_candle: dict = {}
        groups = None
        if operational:
            groups = self.runner.steps(None if self.replay else self._assess_candle)
        else:
            for c, idea in self.runner.step():
                ideas_by_candle.setdefault(c.start, []).append(idea)
        watching = analyser_watching(self.tracker.watcher)
        for k, f in enumerate(new):
            c = f.candle
            ideas = next(groups)[1] if groups is not None else ideas_by_candle.get(c.start, [])
            i = first + k
            band = (hist[i - 1][0].upper, hist[i - 1][0].lower) if i > 0 and hist[i - 1][0].upper is not None else None
            rej = analyser_rejections(self.tracker.watcher, c.start)
            before = [ref for ref, t in self.manager.trades.items() if t.open and t.opened_at <= c.start]
            self._trend_watch(Bar.of(c), before)
            self.manager.on_bar(Bar.of(c), band, rej, watching if k == len(new) - 1 else frozenset(), only=before,
                                finished=True)
            self._after_bars()
            if operational and not self.replay:
                self._structure(c.end)
                self._movement(c.end)
                self._prospective_later("candle_record", c)
            elif not operational:
                self._prospective_later("candle", c)
            tried: set = set()          # one try per strategy, direction and candle, as the live prices give (owner,
            for idea in ideas:          # 16 November 2026: no second EMA pullback)
                key = (idea.strategy, idea.direction, c.start)
                sent_live = key in self.fired
                self.book.decision("idea", idea.time, strategy=idea.strategy, direction=idea.direction,
                                   entry_price=idea.entry_price, allowed=idea.allowed, blocked_by=idea.blocked_by,
                                   state=idea.state, already_sent_live=sent_live,
                                   **opportunity_fields(self, idea.time), **_pma_validation_field(idea))
                self._prospective_later("idea", idea.time, idea.strategy, idea.direction, idea.entry_price)
                if idea.allowed and not sent_live and key in tried:
                    self.book.decision("idea not sent again", idea.time, strategy=idea.strategy,
                                       direction=idea.direction, entry_price=idea.entry_price,
                                       why="this strategy already had a try in this direction on this candle")
                    continue
                if idea.allowed and not sent_live:
                    tried.add(key)
                if idea.allowed and not sent_live and (opens_at_next_candle(self.s, idea.strategy)
                                                       or idea.context.get("edge_entry")) and not self.replay:
                    # it opens at the candle's open; the live prices did not show it: never sent late
                    self.book.decision("bounce not sent" if idea.strategy == "Bollinger bounce" else "not sent late",
                                       idea.time, strategy=idea.strategy, direction=idea.direction,
                                       entry_price=idea.entry_price,
                                       why="its entry is the open of this candle, which the live prices did not "
                                           "show (a gap in the stream): not sent late")
                    log.warning("%s %s at %s not sent: the live prices did not show its candle's open.",
                                idea.strategy, idea.direction, idea.time)
                elif idea.allowed and not sent_live:
                    self._send(idea, c, band, rej)
            if operational and self.replay:
                # Historical candle ideas are stamped at its START. Never admit using its future close.
                self._assess_candle(c)
                self._structure(c.end)
                self._movement(c.end)
                self._prospective_later("candle_record", c)
        if new:
            last = new[-1].candle.start
            self.fired = {k for k in self.fired if k[2] > last}

    def _send(self, idea: Any, candle: Any, band: Any, rej: list[Rejection]) -> None:
        td = self._trend_day(idea.time)
        if self.replay:
            sell = idea.direction == "sell"
            fill = idea.entry_price if sell else idea.entry_price + (candle.buy_open - candle.sell_open)
            self.sender.quote = lambda: (fill, fill)        # the research's fill: the entry, plus the spread for a buy
        verdict = self._against_trend(idea, candle.start)
        if verdict is not None and not verdict.valid:
            return
        r = self._place(idea, td)
        if not r.ok:
            return
        opened_at = candle.start if self.replay else self.now()
        self._opened(idea, r, opened_at, td)
        if verdict is not None:
            self._close_against(idea, r, opened_at, verdict)
        if self.replay:                                     # as the research: it may close in the candle it opened in
            self._trend_watch(Bar.of(candle), [r.reference])
            self.manager.on_bar(Bar.of(candle), band, rej, only=[r.reference], finished=True)
            self._after_bars()

    # ---- the pace and target rule (trading/against_trend.py; Step 3, restored 6 December 2026) -----------------

    def _against_trend(self, idea: Any, candle_start: datetime) -> Any:
        """A Bollinger bounce about to be sent while trend trades are open against it: the rule's verdict, recorded
        in the decision log (refused, with the reason, or valid). None: the rule does not apply."""
        from trading.against_trend import Verdict, check, trend_trades_against
        try:
            v = check(self.s, self.store, idea, candle_start, list(self.manager.trades.values()))
        except Exception as e:                              # noqa: BLE001  (never open it unchecked)
            log.exception("The pace and target rule could not be checked for a %s %s.", idea.strategy, idea.direction)
            opp = trend_trades_against(self.manager.trades.values(), idea.direction) \
                if idea.strategy == "Bollinger bounce 5m" else []
            if not opp:
                return None
            v = Verdict(False, f"the rule could not be checked ({e})", [f"{x.strategy} {x.direction} {x.reference}"
                        for x in opp], Decimal(0), None)
        if v is None:
            return None
        self.book.decision("bounce refused" if not v.valid else "bounce against trend trades", idea.time,
                           strategy=idea.strategy, direction=idea.direction, entry_price=idea.entry_price,
                           rule="pace and target", line=v.line(), **v.as_dict())
        if not v.valid:
            log.info("Bollinger bounce %s refused (pace and target rule): %s", idea.direction, v.line())
        return v

    def _close_against(self, idea: Any, r: Any, opened_at: datetime, verdict: Any) -> None:
        """The bounce opened at a level, price moving slowly: every trade open in the other direction is closed now.
        Its price: a bounce sell opens at the sell price, where a buy closes; a bounce buy opens at the buy price,
        where a sell closes (live, IG's own close level replaces it)."""
        fill = self.sender.trades[r.reference].level
        price = idea.entry_price if idea.direction == "sell" else fill
        pace = "" if verdict.pips_per_hour is None else f" ({verdict.pips_per_hour.quantize(Decimal('0.1'))} pips an hour)"
        why = f"a Bollinger bounce {idea.direction} opened at {verdict.level}, price moving slowly{pace}"
        for mt in list(self.manager.trades.values()):
            if mt.strategy in (STP_STRUCTURAL, DIRECT_MOVEMENT):
                continue                                    # D-9 (owner, 7 December 2026): not another strategy's to close
            if mt.strategy in TICK_STRATEGIES:
                continue                                    # their own exits only (owner, 11 December 2026)
            if mt.open and mt.direction != idea.direction and mt.reference != r.reference:
                self.manager.close_now(mt.reference, price, why, opened_at)
        self._after_bars()

    def _paused(self) -> bool:
        """The pause switch (the dashboard): while the file trading.pause_file exists, no new trade is sent."""
        from pathlib import Path
        paused = Path(self.s.trading.pause_file).exists()
        if paused != self._was_paused:
            if self._was_paused is not None or paused:
                self.book.decision("pause switch", self.now(), paused=paused)
            self._was_paused = paused
        return paused

    def _place(self, idea: Any, td: str | None) -> Any:
        if idea.strategy == STP_STRUCTURAL:
            return self._place_stp_structural(idea, td)
        # STP_AUTHORISES_ENTRIES (owner, 24 November 2026; stp/authorise.py): an idea of a strategy STP authorises
        # opens only at a live STP opportunity in its direction; checked once, here, after the try was recorded
        bypass: frozenset = frozenset()
        if stp_gated(self.s, idea.strategy):
            from stp.authorise import authorise              # only while STP_AUTHORISES_ENTRIES is on
            sv = authorise(self.s, self.store, idea, self.now(), getattr(self.runner, "stp", None), None if self.replay else self.partial,
                           None if self.replay else self._last_tick)
            if not sv.allowed:
                self.book.decision("STP refused", self.now(), strategy=idea.strategy, direction=idea.direction,
                                   idea_time=idea.time, entry_price=idea.entry_price, why="; ".join(sv.reasons))
                log.info("%s %s at %s refused by STP: %s", idea.strategy, idea.direction, idea.entry_price,
                         "; ".join(sv.reasons))
                r = Result(False, "STP refused", reasons=list(sv.reasons))
                self.book.decision("order", self.now(), strategy=idea.strategy, direction=idea.direction, result=r.what,
                                   reference=r.reference, reasons=r.reasons, level=r.level)
                return r
            idea.context = dict(idea.context) | {"signal": sv.signal, "stp": {
                "opportunity": sv.opportunity["id"], "key": sv.stp_key, "bypass": sorted(sv.bypass)}}
            idea.steps.extend(sv.steps)
            bypass = sv.bypass
            self.book.decision("STP authorised", self.now(), strategy=idea.strategy, direction=idea.direction,
                               idea_time=idea.time, entry_price=idea.entry_price, opportunity=sv.opportunity["id"],
                               signal=sv.signal)
        # STP structural alignment (owner, 1 December 2026; stp/alignment.py): every strategy, while Stage B is on
        if getattr(self.s.switches, "stp_authorises_entries", False):
            from stp.alignment import check as stp_alignment
            al = stp_alignment(self.s, self.store, idea, self.now(), getattr(self.runner, "stp", None),
                               None if self.replay else self.partial, None if self.replay else self._last_tick,
                               authorised=stp_gated(self.s, idea.strategy))
            if not al.allowed:
                self.book.decision("STP alignment refused", self.now(), strategy=idea.strategy, direction=idea.direction,
                                   idea_time=idea.time, entry_price=idea.entry_price, why="; ".join(al.reasons))
                log.info("%s %s at %s refused by STP alignment: %s", idea.strategy, idea.direction, idea.entry_price,
                         "; ".join(al.reasons))
                r = Result(False, "STP alignment refused", reasons=list(al.reasons))
                self.book.decision("order", self.now(), strategy=idea.strategy, direction=idea.direction, result=r.what,
                                   reference=r.reference, reasons=r.reasons, level=r.level)
                return r
            idea.steps.append(al.note)
        # the entry filters (owner, 21 November 2026): every trade, once, here, just before it opens
        trend = self.trend_watch.direction_at(idea.time) if self._trend_on() else None
        v = entry_filters.check(self.s, MemoStore(self.store), idea, trend=trend, **({"bypass": bypass} if bypass else {}))
        if not v.allowed:
            self.book.decision("entry filter refused", self.now(), strategy=idea.strategy, direction=idea.direction,
                               idea_time=idea.time, entry_price=idea.entry_price, rule=v.rule, why=v.why,
                               details=v.details)
            log.info("%s %s at %s refused by the entry filter (%s): %s", idea.strategy, idea.direction,
                     idea.entry_price, v.rule, v.why)
            r = Result(False, "entry filter refused", reasons=[f"{v.rule}: {v.why}"])
            self.book.decision("order", self.now(), strategy=idea.strategy, direction=idea.direction, result=r.what,
                               reference=r.reference, reasons=r.reasons, level=r.level)
            return r
        if v.checked:
            idea.steps.append("entry filters: " + "; ".join(v.checked))
        day = day_directions(self.s, self.store, idea.time, self.calendar, td)     # the day's directions (safety rule 9)
        r = self.sender.place(idea, paused=self._paused(), trend_day=td, calendar=self.calendar, day=day,
                              recovery=recovery_of(idea, td))
        self.book.decision("order", self.now(), strategy=idea.strategy, direction=idea.direction, result=r.what,
                           reference=r.reference, reasons=r.reasons, level=r.level)
        self._after_execution_assessment(idea)
        return r

    def _after_execution_assessment(self, idea: Any) -> None:
        if not self._operational_pma():
            return
        at = self.now()
        assessment = authority.journal(self.book, idea, at)
        if assessment is not None and assessment["passed"]:
            self._movement(at, opposite=idea.direction)

    def _place_stp_structural(self, idea: Any, td: str | None) -> Any:
        """STP structural (owner, 7 December 2026; strategies/stp_structural): its own entry check at the trigger (STP's
        opportunity, its frozen plan, the executable price inside the entry zone), then the order sender, which applies
        the safety rules and checks the entry zone again on a fresh quote just before sending. Stage B, the alignment
        check and the entry filters are other strategies' rules: not applied to it, and not changed."""
        from strategies.stp_structural.strategy import entry_check
        e = entry_check(self.s, self.store, idea, self.now(), getattr(self.runner, "stp_structural_source", None),
                        self.sender.quote, None if self.replay else self.partial,
                        None if self.replay else self._last_tick)
        if not e.ok:
            self.book.decision("STP structural refused", self.now(), strategy=idea.strategy, direction=idea.direction,
                               idea_time=idea.time, entry_price=idea.entry_price, why="; ".join(e.reasons),
                               opportunity=(e.plan or {}).get("opportunity"), entry_zone=(e.plan or {}).get("zone"))
            log.info("%s %s at %s not opened: %s", idea.strategy, idea.direction, idea.entry_price, "; ".join(e.reasons))
            r = Result(False, "STP structural refused", reasons=list(e.reasons))
            self.book.decision("order", self.now(), strategy=idea.strategy, direction=idea.direction, result=r.what,
                               reference=r.reference, reasons=r.reasons, level=r.level)
            return r
        idea.context = dict(idea.context) | {"stp_plan": e.plan, "stop_price": Decimal(e.plan["stop_price"])}
        idea.steps.extend(e.steps)
        r = self.sender.place(idea, paused=self._paused(), trend_day=td, calendar=self.calendar, day=None,
                              recovery=recovery_of(idea, td))
        self.book.decision("order", self.now(), strategy=idea.strategy, direction=idea.direction, result=r.what,
                           reference=r.reference, reasons=r.reasons, level=r.level, stp_key=e.plan["key"])
        return r

    def _stp_structural_breaks(self, now: datetime) -> None:
        """Each open STP structural trade, after each finished candle: closed by the bot at STP's zone break (an hourly
        close at or beyond its plan's zone-break price) or structure break (a 4-hour close at or beyond it), the hour
        or four hours it opened in included (D-4 B; design 2.6)."""
        from strategies.stp_structural.strategy import structural_break
        for ref, mt in list(self.manager.trades.items()):
            if not mt.open or mt.strategy != STP_STRUCTURAL:
                continue
            if mt.retry_close_at is not None and now < mt.retry_close_at:
                continue                                    # a close IG did not confirm: tried again by the manager
            t = self.sender.trades.get(ref)
            p = ((t.recovery if t is not None else None) or {}).get("stp_plan")
            if not p:
                continue
            why = structural_break(self.s, self.store, p, mt.opened_at, now)
            if why is None:
                continue
            q = self.quote() if not self.replay else None
            if q:
                price = Decimal(str(q[1] if mt.direction == "sell" else q[0]))
            else:                                       # the 5-minute candle that ended at `now` (a replay's store
                done = [c for c in self.store.read_range("5m", now - timedelta(minutes=15), now) if c.end <= now]
                last = done[-1] if done else self.store.newest("5m")      # holds later days too)
                price = (last.buy_close if mt.direction == "sell" else last.sell_close) if last is not None else mt.fill
            self.manager.close_now(ref, price, why, now)

    def _stp_projection_protection(self, now: datetime) -> None:
        """STP projection R1 step 2 (owner, 16 December 2026: 082760d decision A): each open STP structural trade whose
        protection is armed (its projected-intermediate part done) is given the hourly candles finished by `now` since
        it was armed (trade_manager hourly_protection: an hourly close beyond the level moves its stop; a wick never
        does). Nothing is read for a trade without one (every switch off: none)."""
        for ref, mt in list(self.manager.trades.items()):
            pr = getattr(mt, "protect", None)
            if not mt.open or mt.strategy != STP_STRUCTURAL or not pr or pr.get("done"):
                continue
            armed = datetime.fromisoformat(pr["armed_at"].replace("Z", "+00:00"))
            done = [c for c in self.store.read_range("1h", armed - timedelta(hours=1), now) if armed < c.end <= now]
            if done:
                self.manager.hourly_protection(ref, done)

    def _last_candle(self, now: datetime) -> Any:
        """The 5-minute candle that ended at `now` (a replay's store holds later days too)."""
        done = [c for c in self.store.read_range("5m", now - timedelta(minutes=15), now) if c.end <= now]
        return done[-1] if done else self.store.newest("5m")

    def _close_price(self, mt: Any, now: datetime) -> Decimal:
        """A trade's closing-side price now: live, the latest quote; otherwise the close of the candle that ended at
        `now`."""
        q = self.quote() if not self.replay else None
        if q:
            return Decimal(str(q[1] if mt.direction == "sell" else q[0]))
        last = self._last_candle(now)
        return (last.buy_close if mt.direction == "sell" else last.sell_close) if last is not None else mt.fill

    def _structure(self, now: datetime) -> None:
        """REGIME_MANAGEMENT (owner, 8 December 2026: market intelligence Phase 5, P5-D1 to P5-D6): after each finished
        candle, once the trade manager has run the trades' own exits on it, each open trade with a premise is managed
        on the Market Context of that candle (trade_manager/manager.py on_structure: half close and break-even at
        arrival, close on rejection or invalidation; M-6). No context (not published, or out of date): nothing, with a
        warning (D-MI-1 fix, owner, 14 December 2026).

        `now` is when the candle arrived: live, the wall clock, a moment after the 5-minute mark (prices/feed.py); in a
        replay, the candle's end exactly. The context and the candle are read at the finished candle's END, the
        5-minute mark (D-MI-1, owner, 14 December 2026: the published context is kept by the exact candle start, so
        the wall clock never found it and no structural action was ever taken live); the close price is still the
        price `now`."""
        if self.context_source is None or not getattr(self.s.switches, "regime_management", False):
            return
        # decision C (owner, 22 December 2026): an open trade with no premise (taken over at a restart, or opened under
        # the 9 December exemption) gets one, once, from the first finished candle's context after it is held: from
        # then on only events after that candle manage it
        tried = self.__dict__.setdefault("_premise_tried", set())
        missing = [t for t in self.manager.trades.values() if t.open and not t.premise and t.reference not in tried]
        if missing:
            c0 = self.context_source(floor_5m(now))
            if c0 is not None:
                from strategies.common import trade_premise
                for t in missing:
                    t.premise = trade_premise(self.s, t.strategy, t.direction, c0)
                    if t.premise:
                        tried.add(t.reference)
                        log.info("Trade %s (%s %s): premise from the context at %s: %s", t.reference, t.strategy,
                                 t.direction, f"{floor_5m(now):%H:%M} UTC", t.premise.get("kind"))
                self.manager.save_state()
        held = [t.reference for t in self.manager.trades.values() if t.open and t.premise]
        if not held:
            return
        end = floor_5m(now)                                 # the finished candle's end (= now in a replay)
        ctx = self.context_source(end)
        if ctx is None:
            if not self._structure_unmatched:
                log.warning("Structural trade management (REGIME_MANAGEMENT): no Market Context for the candle ending "
                            "%s, so %d open trade(s) with a premise (%s) get no structural check on it. Warned once "
                            "until a context is found again.", f"{end:%Y-%m-%d %H:%M} UTC", len(held), ", ".join(held))
                self._structure_unmatched = True
            return
        if self._structure_unmatched:
            log.info("Structural trade management (REGIME_MANAGEMENT): the Market Context is found again (candle ending "
                     "%s).", f"{end:%Y-%m-%d %H:%M} UTC")
            self._structure_unmatched = False
        last = self._last_candle(end)
        high, low = (last.sell_high, last.sell_low) if last is not None and last.end == end else (None, None)
        self.manager.on_structure(ctx, high, low, lambda mt: self._close_price(mt, now), now)

    def _movement(self, now: datetime, opposite: str | None = None) -> None:
        """Decisions D, F and G (owner, 22 December 2026: "AutoBot must continuously assess whether the movement for
        which the trade was opened remains valid"): after each finished candle, once the trades' own exits and their
        structural events (_structure) have run, every open trade (those taken over at a restart included; STP
        structural excepted: its own approved management) is read against the PMA's continuous assessment through
        the recorder's one read (trading/prospective_recording.py movement_action), and its answer is applied through
        the trade manager's existing actions: PROTECT (the stop to break-even if in profit) or REDUCE (half close and
        break-even if in profit). Each once per trade; never widens a stop; never closes (closing is M-3/M-4's).
        Never raises."""
        pr = getattr(self, "prospective", None)
        if pr is None or not getattr(pr, "directional", False):
            return
        try:
            from strategies.common import STP_STRUCTURAL
            done = self.__dict__.setdefault("_movement_done", set())
            for t in list(self.manager.trades.values()):
                if not t.open or t.strategy in (STP_STRUCTURAL, DIRECT_MOVEMENT):
                    continue
                price = self._close_price(t, now)
                if opposite is None:
                    actions = pr.movement_action(t, price)
                else:
                    actions = [] if t.direction == opposite else [("protect", f"credible opposite {opposite} opportunity")]
                for action, why in actions:
                    if (t.reference, action) in done:
                        continue
                    if action == "protect":
                        if self.manager.protect(t.reference, "movement: " + why, price):
                            done.add((t.reference, action))
                    elif action == "reduce":
                        if self.manager.reduce(t.reference, "movement: " + why, price, now):
                            done.add((t.reference, action))
        except Exception as ex:                         # noqa: BLE001 - management never stops the trade's own exits
            log.warning("Movement management: %s (the trades keep their own exits)", ex)

    def _unbooked_recoveries(self) -> None:
        """After a restart (review R2): every adopted trade in the order journal that the records do not have yet is
        handed over again (an "adopted" record written, the process stopped before the records): recorded as opened
        once; and if IG had already closed it ("gone at IG" in the journal) and its close is not in the records, that
        close is recorded too, at IG's level and time. The order journal and trades.jsonl are the only sources: the
        hand-over never depends on a memory queue."""
        closed_before = getattr(self, "_closed_before", set())
        queued = {t.reference for t in self.sender.recovered_new}
        gone_queued = {g.reference for g in self.sender.gone_new}
        for ref, t in self.sender.trades.items():
            if not t.adopted:
                continue
            if ref not in getattr(self, "_opened_before", set()) and ref not in self.meta and ref not in queued:
                self.sender.recovered_new.append(t)
            if ref in self.sender.gone and ref not in closed_before and ref not in gone_queued:
                self.sender.gone_new.append(self.sender.gone[ref])

    def _take_recovered(self) -> None:
        """Orders IG accounted for only after they were sent (the order sender's regular check or start-up; the
        25 November 2026 18:02 slow grind): the bot's own trades, taken into the trade manager with the strategy's
        own management (its stop and take profit are IG's, as sent) and recorded as opened, once."""
        from types import SimpleNamespace
        ppp = Decimal(self.s.market.points_per_pip)
        for t in self.sender.take_recovered():
            ref, ctx = t.reference, t.recovery or {}
            if t.level is None:
                self.alerts.problem(f"recovered-no-fill-{ref}", f"Order {ref} ({t.strategy}) is the bot's at IG (deal "
                                    f"{t.deal_id}) but IG's fill is not known: it is not managed; please check it at IG.")
                continue
            entry = Decimal(str(ctx.get("entry_price") or ctx.get("idea_price") or t.level))
            td = ctx.get("trend_day")
            mt = self.manager.trades.get(ref)
            if mt is None:
                mt = plan(self.s, ref, t.strategy, t.direction, t.opened_at, entry, t.level, t.stop_pips, self.calendar,
                          td, market_state=ctx.get("market_state"),
                          exits=stp_exits(self.s, t.direction, t.level, ctx.get("stp_plan")),
                          management_policy=(t.recovery or {}).get("management_policy"))
                mt.bars = 1                                 # already open: every later price is after it
                self.manager.add(mt)
            broker_exits(mt, t)
            if ref in self.meta or ref in getattr(self, "_opened_before", set()):
                continue                                    # already in the records: never twice
            sign = Decimal(1) if t.direction == "buy" else Decimal(-1)
            tp_ = ctx.get("take_profit_pips") or mt.take_profit_pips
            tp = None if tp_ is None else Decimal(str(tp_))         # None: no take profit (the tick strategies)
            why = (f"recovered: IG had not confirmed this order when it was sent; found at IG as deal {t.deal_id}, "
                   f"opened {t.opened_at:%H:%M:%S} UTC at {t.level}")
            rec = {"reference": ref, "deal_id": t.deal_id, "pair": self.s.market.pair, "strategy": t.strategy,
                   "direction": t.direction, "size_gbp_per_pip": t.size * ppp,      # IG's actual size
                   "market_state": ctx.get("market_state") or "", "opened_utc": t.opened_at, "entry_price": entry,
                   "open_price": t.level, "stop_pips": t.stop_pips,
                   "stop_price": Decimal(ctx["ig_stop_level"]) if ctx.get("ig_stop_level") else t.level - sign * t.stop_pips * ppp,
                   "take_profit_pips": tp,
                   "take_profit_price": Decimal(ctx["ig_limit_level"]) if ctx.get("ig_limit_level") else
                   None if tp is None else t.level + sign * tp * ppp,
                   "take_profit_kind": take_profit_kind(self.s, SimpleNamespace(strategy=t.strategy), tp, td),
                   "reason": f"{why} | {ctx.get('reason') or t.strategy}", "level": ctx.get("level") or "",
                   "steps": list(ctx.get("steps") or []) + [why], "recovered": True}
            self.meta[ref] = rec
            self.book.opened(rec)
            self.book.decision("order recovered", self.now(), reference=ref, strategy=t.strategy, direction=t.direction,
                               deal_id=t.deal_id, level=t.level, opened_utc=t.opened_at)
            if self.trading_on:
                self.alerts.trade_opened(self._opened_message(rec))

    def _take_corrections(self) -> None:
        """IG's own close level and time found after a close was recorded at the bot's price: one "close corrected"
        record (owner, 27 November 2026); one not yet in the records is kept for the next candle."""
        keep = []
        for c in self.sender.take_corrections():
            row = self.book.closed_row(c["reference"])
            if row is None:
                keep.append(c)
                continue
            from records.book import corrected_figures
            fig = corrected_figures(row, c["close_price"])
            when = c.get("closed_utc")
            stamp = _iso_utc(when) if when is not None else row.get("closed_utc")
            if any(x.get("close_price") == fig["close_price"] and x.get("closed_utc") == stamp
                   for x in self.book.corrections_for(c["reference"])):
                continue                                    # already applied (a restart hands it on again: review R3)
            same = fig["close_price"] == str(row.get("close_price")) and stamp == row.get("closed_utc")
            if same and row.get("price_source") == c.get("price_source"):
                continue                                    # IG's level and source are the ones recorded
            # the same figures as recorded: still written, so the source shows IG's evidence (review R3)
            self.book.corrected({"reference": c["reference"], "closed_utc": when or row.get("closed_utc"),
                                 "price_source": c.get("price_source")} | fig |
                                {"before": {k: row.get(k) for k in ("close_price", "closed_utc", "pips", "gbp")}})
            self.alerts.info(f"AutoBot: IG's own close of {row.get('strategy')} {row.get('direction')} "
                             f"{c['reference']} was {fig['close_price']} (the records had {row.get('close_price')}): "
                             f"now {fig['pips']} pips, £{fig['gbp']}.")
        self.sender.corrections_new[:0] = keep

    def _opened(self, idea: Any, r: Any, opened_at: datetime, td: str | None) -> None:
        """A trade the order sender opened: to the trade manager, the records, and Telegram (real trades)."""
        t = self.sender.trades[r.reference]
        state = f"{idea.state} {idea.state_direction}" + (f", {idea.trend_type}" if idea.trend_type else "")
        mt = plan(self.s, r.reference, idea.strategy, idea.direction, opened_at, idea.entry_price, r.level,
                  t.stop_pips, self.calendar, td, market_state=state,
                  exits=stp_exits(self.s, idea.direction, r.level, (getattr(idea, "context", None) or {}).get("stp_plan")),
                  management_policy=(t.recovery or {}).get("management_policy"))
        if mt.management_policy:
            broker_exits(mt, t)
        if not self.replay:
            mt.bars = 1                                     # opened at the market: every later price is after it
        if self.context_source is not None and getattr(self.s.switches, "regime_management", False):
            from strategies.common import trade_premise     # Phase 5 M-1: the premise from its admission's context
            start = opened_at.replace(minute=opened_at.minute - opened_at.minute % 5, second=0, microsecond=0)
            ctx = self.prospective._context() if self._operational_pma() and not self.replay else self.context_source(start)
            mt.premise = trade_premise(self.s, idea.strategy, idea.direction, ctx,
                                       entry=r.level if self._operational_pma() else None)
            if self._operational_pma() and ctx is not None:
                self.__dict__.setdefault("_premise_tried", set()).add(mt.reference)
        self.manager.add(mt)
        self.opened.append((idea, mt))
        ppp = Decimal(self.s.market.points_per_pip)
        sign = Decimal(1) if idea.direction == "buy" else Decimal(-1)
        r2 = ((getattr(idea, "context", None) or {}).get("stp_plan") or {}).get("r2") or {}
        stake = self.s.trade.size_gbp_per_pip if not r2.get("applied_at_entry") else Decimal(r2["stake_gbp_per_pip"])
        rec = {"reference": r.reference, "deal_id": r.deal_id, "pair": self.s.market.pair, "strategy": idea.strategy,
               "direction": idea.direction, "size_gbp_per_pip": stake, "market_state": state,
               "opened_utc": opened_at, "entry_price": idea.entry_price, "open_price": r.level,
               "stop_pips": mt.stop_pips, "stop_price": mt.fill - sign * mt.stop_pips * ppp,
               "take_profit_pips": mt.take_profit_pips, "take_profit_price": None if mt.take_profit_pips is None
               else mt.fill + sign * mt.take_profit_pips * ppp,
               "take_profit_kind": take_profit_kind(self.s, idea, mt.take_profit_pips, td),
               "reason": one_line(idea), "level": level_note(idea), "steps": list(idea.steps)}
        if (getattr(idea, "context", None) or {}).get("stp_plan"):
            rec["stp"] = idea.context["stp_plan"]           # STP structural: its opportunity, key and frozen plan
        if (getattr(idea, "context", None) or {}).get("tick"):
            rec["tick"] = idea.context["tick"]              # a tick strategy: its signal tick and the send
        if getattr(self.s.switches, "regime_management", False):
            from strategies.common import premise_text
            rec["premise"] = premise_text(mt.premise)
        rec |= opportunity_fields(self, opened_at)          # O-1 (OPPORTUNITY_RECORDING): off, nothing added
        self.meta[r.reference] = rec
        self.book.opened(rec)
        if self.trading_on:
            self.alerts.trade_opened(self._opened_message(rec))
        self._prospective_later("open", opened_at, idea.strategy, idea.direction,
                                r.level if self._operational_pma() else idea.entry_price, rec["stop_price"],
                                rec["take_profit_price"], r.reference)
        if self.zone_entry is not None:                     # STP_FIRST_DIRECTION_ONLY: off, nothing
            self.zone_entry.reversal_opened(idea, r, opened_at)

    def _opened_message(self, rec: dict) -> Any:
        from alerts.trades import TradeOpened
        return TradeOpened(rec["pair"], rec["direction"], Decimal(rec["size_gbp_per_pip"]), rec["strategy"],
                           rec["market_state"], Decimal(rec["open_price"]), Decimal(rec["stop_price"]),
                           None if rec["take_profit_price"] is None else Decimal(rec["take_profit_price"]),
                           rec["opened_utc"], self.s.market.price_scale, rec["reference"], Decimal(rec["stop_pips"]),
                           None if rec["take_profit_pips"] is None else Decimal(rec["take_profit_pips"]),
                           rec["take_profit_kind"], rec["reason"], rec["level"], self.s.market.epic)

    def _after_bars(self) -> None:
        """Every trade the trade manager has just finished: to the records, and Telegram (real trades)."""
        from alerts.trades import PartClose, TradeClosed
        for ref, mt in self.manager.trades.items():
            rec = self.meta.get(ref)
            if mt.open or rec is None or rec.get("closed"):
                continue
            if self._prospective_queue:                     # its open's record (and the PMA's moment) first: a close
                self._prospective_flush()                   # is recorded after its order, as at the moment
            # the trade's own size as recorded at its open (IG's actual size for a recovered trade; the configured
            # size for every other, which is the size sent)
            size = Decimal(str(rec.get("size_gbp_per_pip") or self.s.trade.size_gbp_per_pip))
            last = mt.decisions[-1]
            pips = mt.total_pips()
            half_close = next((d for d in mt.decisions if d.kind == "half close"), None)
            if mt.half_done and half_close is None:         # half closed, its half not known (9 December 2026):
                pips = None                                 # recorded as unknown, never as the whole trade's
            # the owner's closes by hand are kept apart from the bot's own exits (owner, 11 November 2026)
            by = "owner" if last.kind == "closed by owner" else "bot"
            if pips is None:                                # closed at IG at a level IG's activity did not give
                rec |= {"closed": True}
                self.book.closed({k: v for k, v in rec.items() if k not in ("closed", "steps")} | {
                    "closed_utc": last.at or self.now(), "close_price": None, "how_closed": last.kind,
                    "close_reason": last.why, "pips": None, "gbp": None, "result": "unknown", "closed_by": by}
                    | prospective.closed(self, ref, last.at or self.now(), rec))
                continue
            gbp = (pips * size).quantize(Decimal("0.01"))
            half = rest = None
            parts = mt.parts_closed() if getattr(mt, "parts_done", None) else []
            if parts:                                       # STP projection R1 (082760d): each part at its own share
                ps = [PartClose(datetime.fromisoformat(p["at"].replace("Z", "+00:00")) if p.get("at") else last.at,
                                Decimal(p["price"]), Decimal(p["pips"]),
                                (Decimal(p["pips"]) * size * Decimal(p["share"])).quantize(Decimal("0.01")), p["why"])
                      for p in parts]
                half = ps[0]                                # the first part (the message and the dashboard's flag)
                rest = PartClose(last.at, last.price, last.pips,
                                 (last.pips * size * mt.rest_share()).quantize(Decimal("0.01")), last.why)
            elif mt.half_pips is not None:
                h = half_close
                half = PartClose(h.at or last.at, h.price, h.pips, (h.pips * size * mt.half_share).quantize(Decimal("0.01")), h.why)
                rest = PartClose(last.at, last.price, last.pips,
                                 (last.pips * size * (1 - mt.half_share)).quantize(Decimal("0.01")), last.why)
            best = max([x for x in (mt.best, last.pips) if x is not None], default=None)
            closed_at = last.at or self.now()
            lined = last.why.split("a confirmed rejection at a level: ", 1)[1] if "rejection at a level" in last.why else ""
            rec |= {"closed": True}
            row = {k: v for k, v in rec.items() if k not in ("closed", "steps")} | {
                "closed_utc": closed_at, "close_price": last.price, "how_closed": last.kind, "close_reason": last.why,
                "pips": pips, "gbp": gbp, "result": "win" if gbp > 0 else "loss" if gbp < 0 else "break even",
                "minutes_open": int((closed_at - rec["opened_utc"]).total_seconds() // 60), "best_pips": best,
                "levels_lined_up": lined,
                "half_close": None if half is None else vars(half), "rest": None if rest is None else vars(rest),
                "closed_by": by, "stop_moves": list(mt.stop_moves)}
            if parts:                                       # R1: every part, its step and the share IG closed
                row["parts"] = [vars(x) | {"step": p["step"], "share": p["share"]} for x, p in zip(ps, parts)]
                row["rest"] = vars(rest) | {"share": str(mt.rest_share())}
            row["price_source"] = self.sender.close_source.get(ref, "")
            row |= prospective.closed(self, ref, closed_at, rec)   # PROSPECTIVE_RECORD: off, nothing
            self.book.closed(row)
            if self.trading_on and by == "bot":            # the owner's close: the order sender's short message
                today = self.book.today(closed_at)
                self.alerts.trade_closed(TradeClosed(self._opened_message(rec), last.price, closed_at, last.why, gbp,
                                                     pips, best, half, rest, today.trades, today.pips,
                                                     tuple((p["step"], x) for x, p in zip(ps, parts)) if parts else ()))

    def _rebuild_meta(self) -> None:
        """After a restart: what the records and messages need for each trade opened before it and not yet
        closed in the records (otherwise its close could never be recorded)."""
        opened, closed = {}, set()
        if self.book.trades_file.exists():
            import json
            for line in self.book.trades_file.read_text().splitlines():
                r = json.loads(line)
                if r.get("event") == "opened":
                    opened[r["reference"]] = r
                elif r.get("event") == "closed":
                    closed.add(r["reference"])
        self._opened_before = set(opened)
        for ref, r in opened.items():
            if ref in closed or ref in self.meta:
                continue
            rec = {k: v for k, v in r.items() if k not in ("event", "paper")}
            rec["opened_utc"] = datetime.fromisoformat(str(r["opened_utc"]).replace("Z", "+00:00"))
            self.meta[ref] = rec
        self._closed_before = closed

    def _take_gone(self) -> None:
        """Trades the order sender found closed at IG without the bot (start-up, a refused close, the regular
        check): finished by the trade manager at IG's level, then recorded once."""
        for f in self.sender.take_gone():
            ref = f.reference
            if ref not in self.manager.trades:
                t = self.sender.trades.get(ref)
                if t is None:
                    continue
                mt = plan(self.s, ref, t.strategy, t.direction, t.opened_at, t.level, t.level, t.stop_pips,
                          self.calendar, self._trend_day(t.opened_at),
                          management_policy=(t.recovery or {}).get("management_policy"))
                mt.bars = 1
                self.manager.add(mt)
            if ref in getattr(self, "_closed_before", set()) and ref not in self.meta:
                # already closed in the records before this start (by the bot's own reading): IG's close is
                # recorded as a decision, the record is not written twice
                kind = "closed by owner" if f.what == "closed by owner" else "closed at IG"
                self.book.decision(kind, self.now(), reference=ref, level=f.level,
                                   ig_time_utc=f.closed_utc, note="; ".join(f.reasons))
                self.manager.trades[ref].state = kind
                continue
            self.manager.gone_at_ig(f)

    def _sync_ig(self) -> None:
        """Live: a trade whose stop or take profit the trade manager expected IG to have closed, but IG had not yet,
        is asked about again (once a candle)."""
        if not self.trading_on:
            return
        for ref, mt in self.manager.trades.items():
            if mt.open and getattr(mt, "expected_at_ig", None):
                r = self.sender.closed_at_ig(ref, mt.expected_at_ig[0], mt.expected_at_ig[1])
                if r.ok and r.what == "closed by owner":     # not IG's stop or limit: the owner closed it
                    self.manager.gone_at_ig(r)              # (found again in _take_gone: already finished)
                elif r.ok:
                    self.manager.closed_at_ig(ref, r)       # at IG's own level and time (27 November 2026)
                elif getattr(mt, "management_policy", None) and r.what == "still open at IG":
                    # The triggered close remains latched; a later tick issues the market close.
                    mt.expected_at_ig = None

    def daily_summary(self, now: datetime) -> None:
        """At trading.daily_summary_at (20:35 UK) each weekday, once: the daily and weekly summaries are written and
        the daily one sent on Telegram."""
        import json
        from pathlib import Path
        uk_now = now.astimezone(self.book.uk)
        if uk_now.weekday() > 4 or uk_now.time() < self.s.trading.daily_summary_at:
            return
        marker = self.book.folder / "summary_sent.json"
        day = uk_now.date()
        try:
            if json.loads(marker.read_text()).get("day") == day.isoformat():
                return
        except (FileNotFoundError, ValueError):
            pass
        s = self.book.write_daily(day)
        from datetime import timedelta as td_
        week = self.book.summary(day - td_(days=day.weekday()), day)
        self.alerts.info(daily_text(self.s.market.pair, day, s, week, self.book.paper), html=True)
        Path(marker).parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps({"day": day.isoformat()}) + "\n")

    def _operational_pma(self) -> bool:
        return bool(getattr(getattr(self, "prospective", None), "operational", False))

    def _assess_candle(self, c: Any) -> None:
        # One completed context, frozen for the whole decision and management event.
        pr = self.prospective
        pr._decision_context = self.context_source(c.end) if self.context_source is not None else None
        pr.on_candle(c, decision=True)
        if self.authority is not None:
            self.authority.candle(c)

    def _assess_tick(self, tick: Any) -> None:
        last = getattr(self, "_pma_tick", None)
        if tick is last or (last is not None and tick.time < last.time):
            return
        self._pma_tick = tick
        if self.authority is not None:
            self.authority.clock(tick.time)             # the daily close comes before a tick at the same moment
        self.prospective.on_price(tick.time, getattr(tick, self.s.chart.price, None),
                                  getattr(tick, "sell", None), getattr(tick, "buy", None))

    # ---- every second: the latest price -----------------------------------------------------------

    def on_price(self, tick: Any) -> None:
        """The latest price (prices.model.Tick): the live check of every waiting setup's trigger, then the trade
        manager runs every open trade on it."""
        with self._lock, self._recording_after():
            if not self.ready or tick is None or tick is self._last_tick:
                return
            self._last_tick = tick
            # If the per-tick callback has been disabled by a feed error, the existing
            # every-second callback still protects live policy positions. Paper replay
            # retains its exact every-tick order and does not reprocess an opening tick.
            if (not getattr(self.sender, "paper", True)
                    and any(t.open and getattr(t, "management_policy", None) for t in self.manager.trades.values())
                    and self.manager.on_policy_tick(tick)):
                self._after_bars()
            if self._operational_pma():
                last = getattr(self, "_pma_tick", None)
                if last is None or tick.time > last.time:
                    self._assess_tick(tick)
            else:
                self._prospective_later("price", tick.time, getattr(tick, self.s.chart.price, None),
                                        getattr(tick, "sell", None), getattr(tick, "buy", None))
            if getattr(self.s.switches, "market_assessment_publish", False):   # pma.json: queued here; its cadence
                self._prospective_later("publish", tick.time)   # is checked and the file written after the orders
            if self.ticks is not None:
                self.ticks.flush()                          # the tick log on disk at least once a second
            self.daily_summary(tick.time)
            self.write_status(tick.time)
            self._live_entries(tick)
            if not any(t.open for t in self.manager.trades.values()):
                return
            b = Bar(tick.time, tick.buy, tick.buy, tick.buy, tick.buy, tick.sell, tick.sell, tick.sell, tick.sell)
            hist = self.tracker.history
            band = (hist[-1][0].upper, hist[-1][0].lower) if hist and hist[-1][0].upper is not None else None
            self._trend_watch(b)
            self.manager.on_bar(b, band, [], analyser_watching(self.tracker.watcher))
            self._after_bars()

    # ---- every tick: the tick strategies (owner, 11 December 2026) -----------------------------------------------

    def on_tick(self, tick: Any) -> None:
        """Every tick the stream delivers, in order (prices/feed.py): the tick strategies (trading/tick_strategies.py)
        and STP zone entry (trading/stp_zone_entry.py). Nothing while none of them is on."""
        intrabar = getattr(self.s.switches, "ema_pullback_intrabar", False)
        direct = getattr(self, "direct_movement", None)
        if self.ticks is None and self.zone_entry is None and not intrabar and direct is None and not self._operational_pma() and not any(
                t.open and getattr(t, "management_policy", None) for t in self.manager.trades.values()):
            return
        with self._lock, self._recording_after():
            if not self.ready or tick is None:
                return
            if self.manager.on_policy_tick(tick):
                self._after_bars()
            if self._operational_pma():
                self._assess_tick(tick)
            if self.ticks is not None:
                self.ticks.on_tick(tick)
            if self.zone_entry is not None:
                self.zone_entry.on_tick(tick)
            if intrabar:
                from trading.entry_repair import release_pullback
                release_pullback(self, tick)
                for idea, t in self.runner.pullback_tick(tick):
                    self._pullback_entry(idea, t)
            if direct is not None:
                direct.on_tick(tick)

    def _pullback_entry(self, idea: Any, tick: Any) -> Any:
        """EMA_PULLBACK_INTRABAR (owner, 17 December 2026, design 02f8fc9 "with both safeguards"): an EMA pullback idea
        whose entry a tick reached, sent on that tick as a market order through the order sender (the safety rules,
        never sent twice), unless:
          * it is not allowed (analyser state, direction rule, regime, entry filters: as at entry today);
          * the strategy already had a try in this direction in this 5-minute candle (owner, 16 November 2026);
          * the triggering tick is more than ema_pullback.intrabar_max_quote_age_seconds (3) old at sending, or more
            than ema_pullback.intrabar_max_entry_slippage_pips (2) beyond the entry on the chart side (AutoBot 161's
            QUOTE_MAX_AGE_SECONDS and MAX_ENTRY_SLIPPAGE_PIPS).
        A refused idea ends its setup (the strategy has already let it go)."""
        import dataclasses
        e, ppp = self.s.ema_pullback, Decimal(self.s.market.points_per_pip)
        start = floor_5m(tick.time)
        key = (idea.strategy, idea.direction, start)
        idea = dataclasses.replace(idea, time=tick.time)
        price = getattr(tick, self.s.chart.price)
        slip = ((price - idea.entry_price) if idea.direction == "buy" else (idea.entry_price - price)) / ppp
        age = (self.now() - tick.time).total_seconds()
        idea.steps.append(f"reached on the tick at {tick.time.strftime('%H:%M:%S')} UTC (bid {tick.sell}, offer "
                          f"{tick.buy}); {age:.1f} s old at sending, {plain(slip.quantize(Decimal('0.1')))} pips beyond "
                          "the entry")
        self.book.decision("idea", tick.time, strategy=idea.strategy, direction=idea.direction,
                           entry_price=idea.entry_price, allowed=idea.allowed, blocked_by=idea.blocked_by,
                           state=idea.state, live=True, tick=True, trigger_price=price,
                           quote_age_seconds=round(age, 3), slippage_pips=str(slip.quantize(Decimal("0.1"))),
                           **opportunity_fields(self, tick.time), **_pma_validation_field(idea))
        try:
            if not idea.allowed:
                return None
            if key in self.fired:
                from trading.entry_repair import hold_pullback
                hold_pullback(self, idea, tick, same_candle=True)
                self.book.decision("idea not sent again", tick.time, strategy=idea.strategy, direction=idea.direction,
                                   entry_price=idea.entry_price,
                                   why="this strategy already had a try in this direction on this candle")
                return None
            self.fired.add(key)
            why = None
            if age > float(e.intrabar_max_quote_age_seconds):
                why = (f"the triggering tick was {age:.1f} s old at sending (more than "
                       f"{e.intrabar_max_quote_age_seconds} s)")
            elif slip > Decimal(e.intrabar_max_entry_slippage_pips):
                why = (f"the triggering tick {price} was {plain(slip.quantize(Decimal('0.1')))} pips beyond the entry "
                       f"{idea.entry_price} (more than {e.intrabar_max_entry_slippage_pips})")
            if why is not None:
                self.book.decision("EMA pullback refused", tick.time, strategy=idea.strategy, direction=idea.direction,
                                   entry_price=idea.entry_price, why=why + " (EMA_PULLBACK_INTRABAR safeguard)")
                log.info("EMA pullback %s not sent: %s.", idea.direction, why)
                return None
            td = self._trend_day(idea.time)
            r = self._place(idea, td)
            if not r.ok:
                from trading.entry_repair import hold_pullback
                hold_pullback(self, idea, tick, result=r)
                return r
            self._opened(idea, r, tick.time, td)
            log.info("Tick entry: EMA pullback %s at %s (entry %s, tick %s).", idea.direction, r.level,
                     idea.entry_price, price)
            return r
        finally:                                            # after the send, or after none (recording only)
            self._prospective_later("idea", tick.time, idea.strategy, idea.direction, idea.entry_price)

    def _tick_trade(self, strategy: str, direction: str, sig: Any, tick: Any) -> Any:
        """A tick strategy's signal: one market order through the order sender (the safety rules, never sent twice), at
        once on the signal tick. No candle-based recognition, direction or exit logic is applied to it (owner,
        11 December 2026): not the analyser's state, the direction rule, the market regime, STP's authorisation or
        alignment, the entry filters or the bounce's pace and target rule. Its stop at the broker: LSR's initial stop as
        a distance; Momentum's 30-pip trail's first level from the signal's bid (a price, turned into a distance from the
        same quote by the order sender). No take profit."""
        from strategies.common import MOMENTUM, Idea
        ppp = Decimal(self.s.market.points_per_pip)
        m = getattr(self.tracker, "machine", None)
        st = getattr(m, "now", None)
        entry = tick.buy if direction == "buy" else tick.sell
        ctx: dict = {"tick": {"signal_utc": tick.time.strftime("%Y-%m-%dT%H:%M:%S.") + f"{tick.time.microsecond // 1000:03d}Z",
                              "bid": str(tick.sell), "offer": str(tick.buy), "why": sig.why,
                              "ambiguous": bool(getattr(sig, "ambiguous", False))}}
        if strategy == MOMENTUM:
            r0 = Decimal(str(self.s.momentum.initial_trail_pips)) * ppp
            ctx["stop_price"] = tick.sell - r0 if direction == "buy" else tick.sell + r0
        steps = [f"{strategy} {direction} on the tick at {tick.time:%H:%M:%S} UTC (bid {tick.sell}, offer {tick.buy}): "
                 f"{sig.why}"]
        idea = Idea(self.s.market.pair, strategy, direction, tick.time, entry,
                    st.state if st is not None else "unknown", st.direction if st is not None else "none",
                    st.trend_type if st is not None else None, "not applied (tick strategy)", steps, context=ctx)
        self.book.decision("idea", tick.time, strategy=strategy, direction=direction, entry_price=entry, allowed=True,
                           blocked_by="", state=idea.state, tick=True, **opportunity_fields(self, tick.time))
        try:
            td = None
            r = self.sender.place(idea, paused=self._paused(), trend_day=td, calendar=self.calendar, day=None,
                                  recovery=recovery_of(idea, td))
            self._after_execution_assessment(idea)
            sent_after = (self.now() - tick.time).total_seconds()
            self.book.decision("order", self.now(), strategy=strategy, direction=direction, result=r.what,
                               reference=r.reference, reasons=r.reasons, level=r.level,
                               signal_utc=ctx["tick"]["signal_utc"], seconds_after_signal=round(sent_after, 3),
                               slippage_pips=None if r.level is None else
                               str(((r.level - entry) if direction == "buy" else (entry - r.level)) / ppp))
            if not r.ok:
                log.info("%s %s not opened: %s", strategy, direction, "; ".join(r.reasons or [r.what]))
                return r
            self._opened(idea, r, self.now(), td)
            log.info("Tick entry: %s %s at %s (signal tick bid %s offer %s).", strategy, direction, r.level, tick.sell,
                     tick.buy)
            return r
        finally:                                            # after the send (recording only)
            self._prospective_later("idea", tick.time, strategy, direction, entry)

    # ---- live entries ---------------------------------------------------------------------------------

    def _forming(self, tick: Any) -> Candle:
        """The 5-minute candle forming now, as far as the live prices have gone."""
        start = floor_5m(tick.time)
        p = self.partial
        if p is None or p.start != start:
            p = Candle("5m", start, start + timedelta(minutes=5),
                       tick.buy, tick.buy, tick.buy, tick.buy, tick.sell, tick.sell, tick.sell, tick.sell)
        else:
            p = Candle("5m", p.start, p.end, p.buy_open, max(p.buy_high, tick.buy), min(p.buy_low, tick.buy), tick.buy,
                       p.sell_open, max(p.sell_high, tick.sell), min(p.sell_low, tick.sell), tick.sell)
        self.partial = p
        return p

    def _live_entries(self, tick: Any) -> None:
        import dataclasses
        p = self._forming(tick)
        if getattr(self.runner, "stp", None) is not None:
            # STP_AUTHORISES_ENTRIES: the strategies' levels with the live STP zones, renewed also when STP's file
            # changes, so a zone published at the hourly close is seen from the next price (design 8, 9.5)
            version = self.runner.stp_version()
            if self._levels is None or self._levels[0] != p.start or self._levels[2:] != (version,):
                self._levels = (p.start, self.runner.levels_at(p.start, MemoStore(self.store)), version)
        elif self._levels is None or self._levels[0] != p.start:
            self._levels = (p.start, build(self.s, MemoStore(self.store), p.start))
        if hasattr(self.runner, "live_price"):
            # EMA_PULLBACK_CANCEL_ON_EMA21_CROSS (owner, 17 December 2026): the EMA pullback's immediate cancel on this
            # price, before its entries are checked (nothing while the switch is off)
            self.runner.live_price(p, tick.time, getattr(tick, self.s.chart.price))
        if hasattr(self.runner, "could_open"):
            # what the strategies could open on, asked on every price; the ideas are worked out only when that is new
            asked = self.runner.could_open(p, self._levels[1])
            if asked is None or asked == self._asked:
                return
        else:
            asked = None
        for idea in self.runner.peek(p, self._levels[1]):
            key = (idea.strategy, idea.direction, p.start)
            from strategies.common import pma_validated
            operational = self._operational_pma() and pma_validated(self.s, idea.strategy)
            if key in self.fired or (not idea.allowed and not operational):
                continue
            if not idea.allowed:
                # A refused trigger must not be retried from an old partial-bar extreme.
                self.fired.add(key)
                self.book.decision("idea", tick.time, strategy=idea.strategy, direction=idea.direction,
                                   entry_price=idea.entry_price, allowed=False, blocked_by=idea.blocked_by,
                                   state=idea.state, live=True, **_pma_validation_field(idea))
                self._prospective_later("idea", tick.time, idea.strategy, idea.direction, idea.entry_price)
                continue
            self.fired.add(key)
            idea = dataclasses.replace(idea, time=tick.time)
            idea.steps.append(f"reached on the live price at {tick.time.strftime('%H:%M:%S')} UTC "
                              f"(bid {tick.sell}, offer {tick.buy})")
            self.book.decision("idea", tick.time, strategy=idea.strategy, direction=idea.direction,
                               entry_price=idea.entry_price, allowed=True, blocked_by="", state=idea.state, live=True,
                               **opportunity_fields(self, tick.time), **_pma_validation_field(idea))
            try:
                verdict = self._against_trend(idea, p.start)
                if verdict is not None and not verdict.valid:
                    continue
                td = self._trend_day(idea.time)
                r = self._place(idea, td)
                if not r.ok:
                    continue
                self._opened(idea, r, tick.time, td)
                if verdict is not None:
                    self._close_against(idea, r, tick.time, verdict)
                log.info("Live entry: %s %s at %s (entry price %s).", idea.strategy, idea.direction, r.level,
                         idea.entry_price)
            finally:                                        # after the send, or after none (recording only)
                self._prospective_later("idea", tick.time, idea.strategy, idea.direction, idea.entry_price)
        self._asked, self._asked_levels = asked, self._levels[1]        # (the levels kept: the answer names them by id)

    # ---- PROSPECTIVE_RECORD_<strategy>: after every order of the event (recording only) ----------------------

    @contextmanager
    def _recording_after(self):
        """One engine event (a finished candle, a price, a tick): the prospective record's work queued during it is
        done at its end, after all of its orders, in the order queued. Nested: only the outermost scope does it."""
        self._prospective_depth += 1
        try:
            yield
        finally:
            self._prospective_depth -= 1
            if self._prospective_depth == 0:
                self._prospective_flush()

    def _prospective_later(self, kind: str, *args: Any) -> None:
        """Queue one item for the record: the moment's inputs only (and, for an idea, an open or a candle, the
        published STP state already in memory, by reference). Nothing is built here. All switches off: nothing."""
        if not prospective.on(self):
            return
        held = None if kind in ("price", "publish") else prospective.snapshot(self)
        if kind in ("idea", "open") and self._operational_pma():
            held = prospective.DecisionSnapshot(held, self.prospective._context(), self.prospective.direction_now())
        self._prospective_queue.append((kind, args, held))
        if self._prospective_depth == 0:                    # outside an event (after its order all the same)
            self._prospective_flush()

    def _prospective_flush(self) -> None:
        """The queue, in order: the PMA's prices and candles, each idea's "prospective" row as at the idea, each trade's
        "prospective" row as at its open (also merged into the trade's record, so its close carries it). A failure is
        warned once and never reaches trading."""
        if not self._prospective_queue:
            return
        q, self._prospective_queue = self._prospective_queue, []
        for kind, args, held in q:
            try:
                if kind == "price":
                    prospective.price(self, *args)
                elif kind == "publish":                     # MARKET_ASSESSMENT_PUBLISH (display only)
                    prospective.publish(self, *args)
                elif kind == "candle":
                    prospective.candle(self, *args, held=held)
                elif kind == "candle_record":
                    self.prospective.record_candle(*args, held)   # held: the recording snapshot, positional
                elif kind == "idea":
                    t, strategy, direction, entry = args
                    extra = prospective.fields(self, strategy, t, direction, entry, held=held)
                    if extra:
                        self.book.decision("prospective", t, strategy=strategy, direction=direction,
                                           entry_price=entry, **extra)
                else:                                       # "open"
                    t, strategy, direction, entry, stop, target, ref = args
                    extra = prospective.fields(self, strategy, t, direction, entry, stop, target, reference=ref,
                                               held=held)
                    if extra:
                        if ref in self.meta:
                            self.meta[ref].update(extra)
                        self.book.decision("prospective", t, strategy=strategy, direction=direction,
                                           entry_price=entry, reference=ref, at_open=True, **extra)
            except Exception as ex:                         # noqa: BLE001  (recording only)
                prospective.warn(self, f"the queued {kind} record", ex)
        try:
            prospective.refresh(self)
        except Exception as ex:                             # noqa: BLE001
            prospective.warn(self, "the published STP file", ex)

    # ---- the dashboard's status ----------------------------------------------------------------------

    def status(self, now: datetime) -> dict:
        """What the dashboard shows (written to its status file)."""
        from analyser.states import ALLOWED, TREND, switch_on
        from strategies.common import DIRECT_MOVEMENT, EMA_PULLBACK, SWITCH
        tick = self._last_tick
        ppp = Decimal(self.s.market.points_per_pip)
        m = getattr(self.tracker, "machine", None)
        st = getattr(m, "now", None)
        warnings = []
        if tick is None or (now - tick.time).total_seconds() > 60:
            warnings.append("No live price for over a minute")
        if self.sender.funds is None:
            warnings.append("The account's available funds are not known: new trades are refused")
        for ref, t in self.manager.trades.items():
            if t.open and t.expected_at_ig:
                warnings.append(f"Trade {ref}: IG's {t.expected_at_ig[0]} expected but not yet confirmed by IG")
        for u in self.sender.unresolved_orders():
            warnings.append(f"Order {u['reference']} ({u.get('strategy')} {u.get('direction')}) sent but not yet "
                            "accounted for by IG: counted as an open trade until IG's records settle it")
        shared = self.authority.as_dict() if self.authority is not None else None
        if shared is not None and not shared["ready"]:
            warnings.append("No new trades yet, waiting for: " + ", ".join(shared["waiting_for"]))
        allowed = list(ALLOWED.get(st.state, ())) if st is not None else []
        if st is not None and st.state != TREND and switch_on(self.s, "ema_pullback_trend_only"):
            allowed = [a for a in allowed if a != EMA_PULLBACK]   # trend only (EMA_PULLBACK_TREND_ONLY, 25 Nov 2026)
        allowed.append("Bollinger bounce")                  # in every state (owner, 15 November 2026)
        allowed += list(SESSION_STRATEGIES)                 # in every state (owner, 16 November 2026)
        if getattr(self.s.switches, "stp_structural", False):
            allowed.append(STP_STRUCTURAL)                  # not governed by the analyser's state (D-10)
        if self.ticks is not None:                          # the tick strategies: every state, their own hours
            allowed += [f"{n} (every tick, own hours)" for n in self.ticks.names]
        by_name = {n.lower(): n for n in SWITCH}
        switches = {name: bool(getattr(self.s.switches, key, False)) for name, key in SWITCH.items()}
        shown = None if st is None else {"state": st.state, "direction": st.direction, "trend_type": st.trend_type,
                                         "since_utc": st.since.strftime("%Y-%m-%dT%H:%M:%SZ")}
        eligible = [{"name": a, "switched_on": switches.get(by_name.get(a.split(" (")[0].lower().replace(
            "bollinger band bounce", "bollinger bounce"), ""), True)} for a in allowed]
        if shared is not None:                              # the one assessment every order is judged by, not the old table
            shown = self.authority.display(now)
            if self.direct_movement is not None:
                switches[DIRECT_MOVEMENT] = True
            uk = now.astimezone(self.s.hours.timezone).time()
            entries = (shared["ready"] and self.trading_on and not self._paused()
                       and self.s.switches.new_trades_from <= uk < self.s.switches.new_trades_until)
            eligible = [{"name": n, "switched_on": True} for n, on in switches.items() if on] if entries else []
        trades = []
        for ref, t in self.manager.trades.items():
            if not t.open:
                continue
            live = None
            if tick is not None:
                live = ((t.fill - tick.buy) if t.direction == "sell" else (tick.sell - t.fill)) / ppp
            rec = self.meta.get(ref, {})
            trades.append({"reference": ref, "strategy": t.strategy, "direction": t.direction,
                           "opened_utc": t.opened_at.strftime("%Y-%m-%dT%H:%M:%SZ"), "open_price": str(t.fill),
                           "stop_pips": str(t.stop_pips),
                           "take_profit_pips": None if t.take_profit_pips is None else str(t.take_profit_pips),
                           "live_pips": None if live is None else str(live.quantize(Decimal("0.1"))),
                           "best_pips": None if t.best is None else str(t.best), "decision": t.decision,
                           "half_closed": t.half_done, "reason": rec.get("reason", "")})
        today = self.book.today(now)
        return {"generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "pair": self.s.market.pair,
                "trading_on": self.trading_on, "paused": self._paused(),
                "analyser": shown,
                "strategies_allowed": eligible,
                "price": None if tick is None else {"bid": str(tick.sell), "offer": str(tick.buy),
                                                    "time_utc": tick.time.strftime("%Y-%m-%dT%H:%M:%SZ")},
                "open_trades": trades,
                "trend_day": self.trend_watch.status(now) if self._trend_on() else None,
                "tick_strategies": None if self.ticks is None else self.ticks.status(now),
                "stp_zone_entry": None if self.zone_entry is None else self.zone_entry.status(),
                "today": {"trades": today.trades, "wins": today.wins, "losses": today.losses,
                          "pips": str(today.pips), "gbp": str(today.gbp)},
                "warnings": warnings} | ({} if shared is None else {"movement_assessment": shared})

    def write_status(self, now: datetime, force: bool = False) -> None:
        import json
        from pathlib import Path
        every = self.s.dashboard.status_every_seconds
        last = getattr(self, "_status_at", None)
        if not force and last is not None and (now - last).total_seconds() < every:
            return
        self._status_at = now
        folder = Path(self.s.dashboard.status_folder) / self.s.market.pair
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / "status.json.tmp"
        tmp.write_text(json.dumps(self.status(now), indent=1, default=str) + "\n")
        tmp.replace(folder / "status.json")
