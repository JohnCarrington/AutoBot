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

log = logging.getLogger("autobot.trading.direct_movement")


class LiveMovement:
    def __init__(self, engine):
        self.e = engine
        self.s = engine.s
        self.strategy = None
        self.boundary = None
        self.shared = {}
        self.ref = None
        self.warned = False
        self.context = None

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
            self.strategy = st
        else:
            st = self.strategy
            old = st.signals.candles[-1].end
            for c in sorted(e.store.read_range("5m", old, at), key=lambda c: c.start):
                if old <= c.start and c.end <= at:
                    st.close_m5(c)
            if st.hourly.candles and at >= st.hourly.candles[-1].end + timedelta(hours=1):
                for c in sorted(e.store.read_range("1h", st.hourly.candles[-1].end, at), key=lambda c: c.start):
                    if c.start > st.hourly.candles[-1].start and c.end <= at:
                        st.close_h1(c)
        # The shared structure is maintained by AutoBot's existing observer.
        self.shared = e.prospective.structure_assessment() or {}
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

    def _on_tick(self, tick):
        e, s = self.e, self.s
        self._refresh(tick)
        st = self.strategy
        t = self._sync()
        # No entry from stale warm-up context. Existing positions remain managed
        # from their broker stop/destination and observed price passage.
        warm = e.prospective.warm_status().get("state") == "ready"
        complete = (bool(st.signals.candles) and st.signals.candles[-1].end == self.boundary
                    and bool(st.hourly.candles)
                    and st.hourly.candles[-1].end == st.hourly.chart.hour_of(tick.time)[0])
        age = (e.now() - tick.time).total_seconds()
        allowed = (warm and complete and bool(self.shared) and not e._paused()
                   and age <= float(s.ema_pullback.intrabar_max_quote_age_seconds))
        if not st.signals.candles or not st.hourly.candles:
            return
        action = st.on_tick(tick, lambda: self.shared, entry_allowed=allowed,
                            observe_levels=st.signals.candles[-1].end == self.boundary)
        if t is not None and st.position is not None:
            p = st.position
            # Existing manager saves this with its open-trade state, not a new file.
            t.direct_state = {"attempts": {k: [str(v[0]), str(v[1])] for k,v in p.attempts.items()},
                              "cleared": sorted(p.cleared), "protected": None if p.protected is None else str(p.protected),
                              "peaks": {k:str(v) for k,v in p.histogram_peaks.items()},
                              "pending_close": st.pending_close}
        if action is None:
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
                    action.direction, None, "price movement", [action.reason], context={"tick": details})
        r = e.sender.place(idea, paused=e._paused(), trend_day=None, calendar=e.calendar, day=None,
                           recovery=self._recovery(idea))
        if r.ok:
            e._opened(idea, r, e.now(), None)
            self._sync()

    @staticmethod
    def _recovery(idea):
        from trading.engine import recovery_of
        return recovery_of(idea, None)
