"""Direct movement: existing IG DEMO sender, journal, protective stop and mandatory close.

No new setting or competing market-structure observer. Refresh candle history
once per boundary, not on every tick. An open trade comes from the broker-
confirmed manager, never from a speculative fill.
"""
from datetime import timedelta
from decimal import Decimal as D
import logging
from pathlib import Path

from analyser.indicators import last_candles
from levels.current import read_current
from levels.rules import PIVOT, R1, R2, R3, S1, S2, S3, PREVIOUS_DAY_HIGH, PREVIOUS_DAY_LOW, TURNING_HIGH, TURNING_LOW
from prices.calendar import floor_5m
from prices.model import parse_iso
from strategies.common import DIRECT_MOVEMENT, Idea, stop_loss_pips
from strategies.direct_movement import Context, HourlyReading, Position, Strategy, UP, DOWN, sign
from trading.authority import journal
from trading.movement_management import MovementManagement

log = logging.getLogger("autobot.trading.direct_movement")


class LiveMovement:
    def __init__(self, engine):
        self.e = engine
        self.s = engine.s
        self.strategy = None
        self.boundary = None
        self.shared = {}
        self.ref = None
        self.observers = {}
        self.warned = False
        self.context = None
        self.crossed = None                             # the direction of an EMA21 crossing on this tick
        self.said, self.said_at = set(), None
        self.managed = MovementManagement(engine)       # the EMA pullback and P4, on the same levels and structure

    def _refresh(self, tick):
        at = floor_5m(tick.time)
        if self.boundary == at and self.strategy is not None:
            return
        s, e = self.s, self.e
        if self.strategy is None:
            hours = last_candles(e.store, "1h", at, s.indicators.history_candles)
            hourly = HourlyReading(s, hours)
            st = Strategy(s, hourly, stop_pips=stop_loss_pips(s, DIRECT_MOVEMENT),
                          entry_from=s.switches.new_trades_from, entry_until=s.switches.new_trades_until)
            st.warm(last_candles(e.store, "5m", at, s.indicators.history_candles))
            if getattr(e, "authority", None) is not None:
                st.crossing = self._crossing
            self.strategy = st
        else:
            st = self.strategy
            old = st.signals.candles[-1].end
            for c in sorted(e.store.read_range("5m", old, at), key=lambda c: c.start):
                if old <= c.start and c.end <= at:
                    self.managed.candle(c, st.levels, st.signals.ema200, st.ppp)
                    self._sync()
                    for p in self.observers.values():
                        _, failed = p.finished(c, st.levels, st.signals.ema200, st.ppp)
                        if failed is not None and getattr(e, "authority", None) is not None:
                            e.authority.trade_failed(c.end, *failed)
                    st.close_m5(c)
                    if st.failed_passage is not None and getattr(e, "authority", None) is not None:
                        e.authority.trade_failed(c.end, *st.failed_passage)
                    st.failed_passage = None
            if st.hourly.candles and at >= st.hourly.candles[-1].end + timedelta(hours=1):
                for c in sorted(e.store.read_range("1h", st.hourly.candles[-1].end, at), key=lambda c: c.start):
                    if c.start > st.hourly.candles[-1].start and c.end <= at:
                        st.close_h1(c)
        # The shared structure is maintained by AutoBot's existing observer.
        self.shared = e.prospective.structure_assessment() or {}
        self.managed.structure()
        self.context = e.context_source(at) if e.context_source is not None else None
        levels = {}
        try:
            data = read_current(Path(s.levels.folder))
            if parse_iso(data["as_of_utc"]) <= at:
                for row in data["levels"]:
                    if row["type"] in (PIVOT, R1, R2, R3, S1, S2, S3, PREVIOUS_DAY_HIGH,
                                       PREVIOUS_DAY_LOW, TURNING_HIGH, TURNING_LOW):
                        price = D(str(row["price"]))
                        levels[f'{row["type"]} {price}'] = price
        except FileNotFoundError:
            log.warning("Direct movement: published levels unavailable")
        if self.context is not None:
            for b in self.context.barriers:
                if b.klass == "Major":
                    levels[f"Major zone {b.low}-{b.high} lower"] = D(str(b.low))
                    levels[f"Major zone {b.low}-{b.high} upper"] = D(str(b.high))
        box = Context.read(self.shared)
        if box.range_low is not None:
            levels[f"hourly range floor {box.range_low}"] = box.range_low
        if box.range_high is not None:
            levels[f"hourly range ceiling {box.range_high}"] = box.range_high
        st.levels = levels
        self.boundary = at

    def _sync(self):
        e, st = self.e, self.strategy
        held = [t for t in e.manager.trades.values() if t.open and t.strategy == DIRECT_MOVEMENT]
        from trade_manager.strategy_policy import enabled, revised
        legacy = [t for t in held if not revised(t)]
        if legacy or (not enabled(self.e.s) and not held):
            self.observers.clear()
            held = legacy
            if not held:
                if st.position is not None:
                    st.closed()
                self.ref = None
                return None
            if len(held) != 1:
                raise RuntimeError("more than one direct movement trade found; broker stop and scheduled close remain")
            t = held[0]
            if self.ref != t.reference or st.position is None:
                d = UP if t.direction == "buy" else DOWN
                sent = e.sender.trades[t.reference]
                saved = (sent.recovery or {}).get("tick", {})
                dest = saved.get("direct_destination")
                stop = t.stop_level if t.stop_level is not None else t.fill-sign(d)*t.stop_pips*st.ppp
                st.position = Position(d, t.fill, stop, None if dest is None else D(str(dest)), t.fill)
                restored = t.direct_state or {}
                st.position.attempts = {k: (D(v[0]), D(v[1])) for k,v in restored.get("attempts", {}).items()}
                st.position.cleared = set(restored.get("cleared", ()))
                if restored.get("protected") is not None:
                    st.position.protected = D(restored["protected"])
                st.position.histogram_peaks = {k: D(v) for k,v in restored.get("peaks", {}).items()}
                st.pending_close = restored.get("pending_close")
                self.ref = t.reference
            return t
        active = {t.reference for t in held}
        for ref in set(self.observers)-active:
            del self.observers[ref]
        for t in held:
            if t.reference not in self.observers:
                d = UP if t.direction == "buy" else DOWN
                sent = e.sender.trades[t.reference]
                dest = (sent.recovery or {}).get("tick", {}).get("direct_destination")
                stop = t.fill-sign(d)*t.stop_pips*st.ppp
                p = self.observers[t.reference] = Position(d, t.fill, stop, None if dest is None else D(str(dest)), t.fill)
                restored = t.direct_state or {}
                p.attempts = {k: (D(v[0]), D(v[1])) for k,v in restored.get("attempts", {}).items()}
                p.cleared = set(restored.get("cleared", ()))
                if restored.get("protected") is not None:
                    p.protected = D(restored["protected"])
                p.histogram_peaks = {k: D(v) for k,v in restored.get("peaks", {}).items()}
        # Keep the very same original signal/entry branch eligible while a position is open.
        # Position observations are now maintained per reference instead of in a single slot.
        if st.position is not None:
            st.closed()
        return None

    def on_tick(self, tick):
        try:
            self._on_tick(tick)
            self.warned = False
        except Exception:
            # Keep the other strategies and price stream running. This does not
            # disable the broker's protective stop or the existing scheduled close.
            if not self.warned:
                log.exception("Direct movement error; existing strategies and broker protection remain active")
                self.warned = True

    def _crossing(self, tick, d):
        self.crossed = d
        return self.e.authority.crossing(tick.time, d, tick.sell, tick.buy, floor_5m(tick.time))

    def _say(self, tick, why):
        """An actual EMA21 crossing that opened nothing, with the reason: once per reason, direction and 5-minute candle."""
        d, at = "buy" if self.crossed == UP else "sell", self.boundary
        key = (at, d, "".join(c for c in why if not c.isdigit()))
        if self.said_at != at:
            self.said, self.said_at = set(), at
        if key not in self.said:
            self.said.add(key)
            self.e.book.decision("idea", tick.time, strategy=DIRECT_MOVEMENT, direction=d,
                                 entry_price=tick.buy if d == "buy" else tick.sell, allowed=False, blocked_by=why,
                                 state="EMA21 crossing", live=True)

    def _on_tick(self, tick):
        e, s = self.e, self.s
        self.crossed = None
        self._refresh(tick)
        st = self.strategy
        t = self._sync()
        # No entry from stale warm-up context. Existing positions remain managed
        # from their broker stop/destination and observed price passage.
        a = getattr(e, "authority", None)
        warm = e.prospective.warm_status().get("state") == "ready" if a is None else not a.missing()
        complete = (bool(st.signals.candles) and st.signals.candles[-1].end == self.boundary
                    and bool(st.hourly.candles)
                    and st.hourly.candles[-1].end == st.hourly.chart.hour_of(tick.time)[0])
        age = (e.now() - tick.time).total_seconds()
        allowed = (warm and complete and bool(self.shared) and not e._paused()
                   and age <= float(s.ema_pullback.intrabar_max_quote_age_seconds))
        if not st.signals.candles or not st.hourly.candles:
            return
        current = st.signals.candles[-1].end == self.boundary
        self.managed.tick(tick, st.signals.last_price, st.levels, st.signals.ema200, st.ppp, self.shared, observe=current)
        for ref, p in self.observers.items():
            if current:
                p.observe(tick.sell, st.signals.last_price, st.levels, st.signals.ema200, st.ppp)
            p.follow(Context.read(self.shared))
            e.manager.trades[ref].direct_state = {
                "attempts": {k: [str(v[0]), str(v[1])] for k,v in p.attempts.items()},
                "cleared": sorted(p.cleared), "protected": None if p.protected is None else str(p.protected),
                "peaks": {k: str(v) for k,v in p.histogram_peaks.items()}}
        action = st.on_tick(tick, lambda: self.shared, entry_allowed=allowed, observe_levels=current)
        if t is not None and st.position is not None:
            p = st.position
            # Existing manager saves this with its open-trade state, not a new file.
            t.direct_state = {"attempts": {k: [str(v[0]), str(v[1])] for k,v in p.attempts.items()},
                              "cleared": sorted(p.cleared), "protected": None if p.protected is None else str(p.protected),
                              "peaks": {k:str(v) for k,v in p.histogram_peaks.items()},
                              "pending_close": st.pending_close}
        if action is None:
            if self.crossed is not None and t is None:
                self._say(tick, st.last_reason if allowed else "not ready, paused or an old quote")
            return
        if action.kind == "close" and t is not None:
            # Stop / scheduled or news close is handled by the existing manager.
            if action.reason in ("protective stop", "required close"):
                return
            if t.retry_close_at is not None and e.now() < t.retry_close_at:
                return
            px = tick.sell if t.direction == "buy" else tick.buy
            e.manager.close_now(t.reference, px, action.reason, tick.time)
            e._after_bars()
            self._sync()
            return
        if action.kind != "enter" or t is not None:
            return
        direction = "buy" if action.direction == UP else "sell"
        entry = tick.buy if direction == "buy" else tick.sell
        ctx = Context.read(self.shared)
        details = {"signal_utc": tick.time.isoformat(), "why": action.reason,
                   "direct_destination": None if action.destination is None else str(action.destination),
                   "higher_directions": ctx.directions, "m5_direction": ctx.m5_direction}
        idea = Idea(s.market.pair, DIRECT_MOVEMENT, direction, tick.time, entry,
                    "range rotation" if action.destination is not None else "price movement",
                    action.direction, None, "price movement", [action.reason], context={"tick": details, "direct_basis": action.basis})
        r = e.sender.place(idea, paused=e._paused(), trend_day=None, calendar=e.calendar, day=None,
                           recovery=self._recovery(idea))
        e.book.decision("order", e.now(), strategy=DIRECT_MOVEMENT, direction=direction, result=r.what,
                        reference=r.reference, reasons=r.reasons, level=r.level)
        journal(e.book, idea, e.now())
        if r.ok:
            e._opened(idea, r, e.now(), None)
            self._sync()

    @staticmethod
    def _recovery(idea):
        from trading.engine import recovery_of
        return recovery_of(idea, None)
