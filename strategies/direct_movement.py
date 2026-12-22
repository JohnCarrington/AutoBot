"""Price-led EMA entries and movement-based management, using native indicators."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, time
from decimal import Decimal as D
from typing import Callable

from prices.calendar import MarketHours, floor_5m
from prices.hourly_chart import HourlyChart, Hour
from prices.indicators import ema, macd, rsi, needs_macd, needs_rsi
from prices.model import Candle, Tick
from strategies.ema_pullback.strategy import EmaPullback, HourlyTrendReader

UP, DOWN = "up", "down"
ZERO = D(0)


def opposite(direction):
    return DOWN if direction == UP else UP


def sign(direction):
    return 1 if direction == UP else -1


@dataclass(frozen=True)
class Momentum:
    rsi: D
    histogram: D
    previous_rsi: D
    previous_histogram: D
    macd_line: D
    signal: D

    def reversal_watch(self, direction):
        """Positive/negative histogram contracting from its previous magnitude.
        A watch, never an entry or an exit by itself."""
        s = sign(direction)
        return s * self.previous_histogram > 0 and s * self.histogram < s * self.previous_histogram

    def improving(self, direction):
        s = sign(direction)
        return (s * (self.rsi - self.previous_rsi) > 0,
                s * (self.histogram - self.previous_histogram) > 0)


class HourlyReading:
    """Native H1 Bollinger band; native MACD/RSI seed once per completed hour.
    Extend the last completed indicator state with the forming bid, WITHOUT
    advancing the seed on ticks. Same Wilder and EMA recurrences as
    prices.indicators. No historical file reads or full-history tick calculations.
    """
    def __init__(self, settings, completed, timeframe="1h"):
        self.settings = settings
        self.timeframe = timeframe
        self.chart = HourlyChart(settings)
        self.ind = settings.indicators
        self.side = settings.chart.price
        self.candles = []
        self.seed = None
        for c in completed:
            self._append(c)
        self._seed()

    def _append(self, c):
        if c.timeframe != self.timeframe or (self.candles and c.start <= self.candles[-1].start):
            raise ValueError("completed H1 candles must be in increasing order")
        self.candles.append(c)
        self.candles = self.candles[-self.ind.history_candles:]
        vals = [getattr(c, f"{self.side}_{k}") for k in ("open", "high", "low", "close")]
        if self.timeframe == "1h":
            self.chart.hours.append(Hour(c.start, c.end, *vals))
            self.chart.hours = self.chart.hours[-(self.chart.periods + 5):]
            self.chart._complete.clear()

    def close(self, c):
        self._append(c)
        self._seed()

    def _seed(self):
        c, i, side = self.candles, self.ind, self.side
        f, s, sig, n = i.macd_fast_periods, i.macd_slow_periods, i.macd_signal_periods, i.rsi_periods
        pct = i.warm_up_seed_weight_percent
        self.seed = None
        if len(c) < max(needs_macd(f, s, sig, pct), needs_rsi(n, pct)):
            return
        last = c[-1].start
        fast, slow = ema(c, side, f)[last], ema(c, side, s)[last]
        m = macd(c, side, f, s, sig)[last]
        r = rsi(c, side, n)[last]
        closes = [getattr(x, f"{side}_close") for x in c]
        changes = [b - a for a, b in zip(closes, closes[1:])]
        # Native RSI exposes the value but not its gain/loss seed.
        gain = sum(max(x, ZERO) for x in changes[:n]) / D(n)
        loss = sum(max(-x, ZERO) for x in changes[:n]) / D(n)
        for x in changes[n:]:
            gain = (gain * (n - 1) + max(x, ZERO)) / D(n)
            loss = (loss * (n - 1) + max(-x, ZERO)) / D(n)
        self.seed = (last, closes[-1], fast, slow, m.signal, m.histogram, r, gain, loss)

    def at(self, t, bid):
        band = self.chart.band_at(t, bid) if self.timeframe == "1h" else None
        if self.seed is None or (self.timeframe == "1h" and band is None):
            return None, None
        # Ensure the preceding hour has actually been received (not merely
        # seeded by a stale file). The native chart handles weekend gaps.
        if self.candles[-1].end > t:
            raise ValueError("future hourly data")
        _, last, ef, es, signal, histogram, old_rsi, gain, loss = self.seed
        i = self.ind
        ef += (bid - ef) * (D(2) / D(i.macd_fast_periods + 1))
        es += (bid - es) * (D(2) / D(i.macd_slow_periods + 1))
        line = ef - es
        signal += (line - signal) * (D(2) / D(i.macd_signal_periods + 1))
        n = D(i.rsi_periods)
        gain = (gain * (n - 1) + max(bid - last, ZERO)) / n
        loss = (loss * (n - 1) + max(last - bid, ZERO)) / n
        live_rsi = (D(50) if gain == 0 else D(100)) if loss == 0 else D(100) - D(100) / (1 + gain / loss)
        return band, Momentum(live_rsi, line - signal, old_rsi, histogram, line, signal)


class EmaSignals:
    """Exactly two entry triggers: the native live EMA pullback, or a
    genuine price crossing of the last completed M5 EMA21. Moving the EMA
    at a completed candle cannot itself manufacture a price crossing.
    """
    def __init__(self, settings, hourly):
        self.s = settings
        self.hourly = hourly
        self.pullback = EmaPullback(settings, HourlyTrendReader(settings, hourly.candles))
        self.pullback.live = True
        self.candles = []
        self.ema200 = self.fast = self.slow = self.last_price = self.side = self.last_time = None

    def close_hour(self):
        self.pullback.hourly = HourlyTrendReader(self.s, self.hourly.candles)

    def _lines(self):
        c = self.candles[-1]
        e = self.s.ema_pullback
        self.fast = ema(self.candles, self.s.chart.price, e.fast_ema_periods).get(c.start)
        self.slow = ema(self.candles, self.s.chart.price, e.slow_ema_periods).get(c.start)
        self.ema200 = ema(self.candles, self.s.chart.price, 200).get(c.start)

    def _rebase(self):
        if self.slow is not None and self.last_price is not None:
            self.side = (UP if self.last_price > self.slow else DOWN
                         if self.last_price < self.slow else None)

    def warm(self, candles):
        self.candles = list(candles)[-self.s.indicators.history_candles:]
        if not self.candles:
            return
        self._lines()
        self.pullback.done = list(self.candles)
        self.pullback.prev_fast, self.pullback.prev_slow = self.fast, self.slow
        self.last_price = self.candles[-1].sell_close
        self.last_time = self.candles[-1].end
        self._rebase()

    def close(self, c):
        self.candles.append(c)
        self.candles = self.candles[-self.s.indicators.history_candles:]
        self._lines()
        self.pullback._intrabar_candle(c, self.fast, self.slow,
                                       float(self.s.tick_strategies.max_gap_seconds))
        self.pullback.done = self.pullback.done[-self.s.indicators.history_candles:]
        self.pullback.notes.clear()
        self._rebase()

    def tick(self, tick):
        bid = tick.sell
        cross = None
        if self.last_time is not None and (tick.time - self.last_time).total_seconds() > self.s.tick_strategies.max_gap_seconds:
            self.side = None
            self.pullback.setups.clear()  # do not trade hypothetical crossings in a quote gap
        self.last_time = tick.time
        if self.slow is not None and bid != self.slow:
            side = UP if bid > self.slow else DOWN
            if self.side is not None and side != self.side:
                cross = side
            self.side = side
        self.last_price = bid
        # Let the existing detector maintain its actual intrabar touch,
        # cancellation, lookback and entry mechanics.
        candidates = self.pullback.on_live_tick(tick.time, bid, float(self.s.tick_strategies.max_gap_seconds))
        self.pullback.notes.clear()
        if cross is not None:
            self.pullback.setups = [x for x in self.pullback.setups
                                    if x.direction == ("buy" if cross == UP else "sell")]
            return cross, "EMA21 price cross"
        if candidates:
            d = UP if candidates[0].direction == "buy" else DOWN
            return d, "EMA pullback"
        return None, None


class CandlePace:
    """Reuse analyser.features' existing spike range rule (not a new threshold)."""
    def __init__(self, settings):
        self.n = settings.market_states.spike_average_candles
        self.multiple = D(settings.market_states.spike_range_multiple)
        self.bodies = deque(maxlen=self.n)  # completed ranges, kept for replay compatibility
        self.bar = self.open = self.high = self.low = None
        self.last_stretched = None

    def _spike(self, size):
        return len(self.bodies) == self.n and size > sum(self.bodies) / self.n * self.multiple > 0

    def close(self, c):
        self.last_stretched = None
        if self._spike(c.sell_high - c.sell_low) and c.sell_close != c.sell_open:
            self.last_stretched = (UP if c.sell_close > c.sell_open else DOWN, c.sell_close, c.end)
        self.bodies.append(c.sell_high - c.sell_low)
        self.bar = self.open = self.high = self.low = None

    def tick(self, tick):
        bar, p = floor_5m(tick.time), tick.sell
        if self.bar != bar:
            self.bar, self.open, self.high, self.low = bar, p, p, p
        self.high, self.low = max(self.high, p), min(self.low, p)

    def chasing(self, tick, direction, near, retrace_distance):
        p, s = tick.sell, sign(direction)
        extreme = self.high if direction == UP else self.low
        if self._spike(self.high-self.low) and s * (p-self.open) > 0 and s * (extreme-p) <= near:
            return True
        if self.last_stretched:
            d, close, end = self.last_stretched
            if d == direction and self.bar == end and s * (p-close) > -retrace_distance:
                return True
        return False


def level(row, key):
    v = row.get(key)
    if isinstance(v, dict):
        v = v.get("price")
    return None if v is None else D(str(v))


@dataclass(frozen=True)
class Context:
    directions: dict
    range_low: D | None = None
    range_high: D | None = None
    m5_direction: str | None = None
    m5_protected: D | None = None
    m5_phase: str | None = None
    m5_status: str | None = None

    @classmethod
    def read(cls, shared):
        h1, m5 = shared.get("1h", {}), shared.get("5m", {})
        box = h1.get("range") or {}
        layer = h1.get("hourly_layer") or {}
        # Prefer the existing confirmed hourly range, not an M5 trend label.
        lo, hi = level(box, "lower"), level(box, "upper")
        if layer.get("state") not in (None, "ranging"):
            lo = hi = None
        if (lo is None or hi is None) and (layer.get("state") == "ranging" or h1.get("status") == "range"):
            lo, hi = level(layer, "lower"), level(layer, "upper")
        directions = {tf: shared.get(tf, {}).get("direction") for tf in ("1h", "4h", "1d", "1w")}
        return cls(directions, lo, hi, m5.get("direction"), level(m5, "protected"), m5.get("phase"), m5.get("status"))

    def opposing(self, direction):
        return tuple(tf for tf, d in self.directions.items() if d == opposite(direction))

    def destination(self, direction, price):
        if self.range_low is None or self.range_high is None or self.range_low >= self.range_high:
            return None
        if self.range_low <= price <= self.range_high:
            return self.range_high if direction == UP else self.range_low
        return None


@dataclass(frozen=True)
class Action:
    kind: str
    direction: str
    reason: str
    stop: D | None = None
    destination: D | None = None
    opposing_frames: tuple = ()


@dataclass
class Position:
    direction: str
    entry: D
    stop: D
    destination: D | None
    best: D
    attempts: dict = field(default_factory=dict)
    cleared: set = field(default_factory=set)
    protected: D | None = None
    histogram_peaks: dict = field(default_factory=dict)
    reversal_watch: tuple = ()


class Strategy:
    """One position, one movement judgment. All entries/exits are decisions,
    not observations. The caller owns fills and must call filled/closed;
    the offline runner does so using the next actual quote.
    """
    def __init__(self, settings, hourly, *, stop_pips, entry_from: time, entry_until: time):
        self.s = settings
        self.ppp = D(settings.market.points_per_pip)
        self.stop_distance = D(str(stop_pips)) * self.ppp
        if self.stop_distance <= 0:
            raise ValueError("positive protective stop distance required")
        if not entry_from < entry_until <= settings.hours.close_all_trades_at:
            raise ValueError("invalid entry window")
        self.entry_from, self.entry_until = entry_from, entry_until
        self.near = D(str(settings.market_states.near_band_pips)) * self.ppp
        self.hourly = hourly
        self.signals, self.pace = EmaSignals(settings, hourly), CandlePace(settings)
        self.hours = MarketHours(settings.market_hours)
        self.position = None
        self.lower = None
        self.levels = {}
        self.pending_close = None
        self.last_tick = None
        self.last_reason = "warming up"

    def warm(self, candles):
        candles = list(candles)
        for candle in candles:
            self.pace.close(candle)
        self.signals.warm(candles)
        self.lower = HourlyReading(self.s, candles[-self.s.indicators.history_candles:], timeframe="5m")

    def close_m5(self, candle):
        # Use the level in effect during this candle, before updating EMA200.
        p = self.position
        if p is not None:
            s = sign(p.direction)
            reversal = s * (candle.sell_close-candle.sell_open) < 0
            for name, (level_, depth) in list(p.attempts.items()):
                if s * (candle.sell_close-level_) < 0:
                    if reversal and ZERO < depth < 10*self.ppp:
                        self.pending_close = f"failed passage at {name} ({depth/self.ppp} pips beyond)"
                    del p.attempts[name]
            for name in list(p.cleared):
                value = self.signals.ema200 if name == "M5 EMA200" else self.levels.get(name)
                if value is None or s*(candle.sell_close-value) < 0:
                    p.cleared.remove(name)
            if p.protected is not None and s*(candle.sell_close-p.protected) < 0:
                self.pending_close = self.pending_close or "completed candle broke protected M5 swing"
        self.pace.close(candle)
        self.signals.close(candle)
        if self.lower is not None:
            self.lower.close(candle)

    def _observe_levels(self, tick, previous):
        p = self.position
        s = sign(p.direction)
        levels = dict(self.levels)
        if self.signals.ema200 is not None:
            levels["M5 EMA200"] = self.signals.ema200
        for name, value in levels.items():
            if name in p.cleared:
                continue
            depth = s * (tick.sell-value)
            old = p.attempts.get(name)
            if old is None:
                if depth <= 0 or previous is None or s*(previous-value) > 0:
                    continue
                anchor, peak = value, depth
            else:
                anchor, peak = old
                # Freeze the price of the level at the attempted crossing.
                peak = max(peak, s*(tick.sell-anchor))
            if peak >= 10*self.ppp:
                p.cleared.add(name)
                p.attempts.pop(name, None)
            else:
                p.attempts[name] = (anchor, peak)

    def close_h1(self, candle):
        self.hourly.close(candle)
        self.signals.close_hour()

    def _entry(self, tick, d, trigger, shared, allowed):
        clock = tick.time.astimezone(self.s.hours.timezone).time()
        if not self.hours.is_open(tick.time) or not self.entry_from <= clock < self.entry_until or not allowed:
            self.last_reason = "outside trading hours or mandatory safety refusal"
            return None
        band, momentum = self.hourly.at(tick.time, tick.sell)
        if band is None or momentum is None or len(self.pace.bodies) < self.pace.n:
            self.last_reason = "chart warming up or incomplete hourly data"
            return None
        s = sign(d)
        edge = band.upper if d == UP else band.lower
        executable = tick.buy if d == UP else tick.sell
        if s * (edge - executable) <= self.near:
            self.last_reason = "near or beyond the directional hourly Bollinger band"
            return None
        if self.pace.chasing(tick, d, self.near, self.near):
            self.last_reason = "chasing an extended five-minute candle"
            return None
        ctx = Context.read(shared())
        destination = ctx.destination(d, tick.sell)
        if destination is not None and s * (destination - executable) <= self.near:
            self.last_reason = "hourly range rotation has arrived"
            return None
        opposition = ctx.opposing(d)
        context = "range rotation" if destination is not None else "counter-trend movement" if opposition else "price movement"
        # Read both indicators without inventing a compulsory alignment gate.
        _, m5 = self.lower.at(tick.time, tick.sell) if self.lower else (None, None)
        watch = [tf for tf, m in (("H1", momentum), ("M5", m5)) if m and m.reversal_watch(d)]
        if watch:
            context += "; MACD contracting (" + ", ".join(watch) + "): watch for reversal"
        context += f"; H1 RSI {momentum.rsi:.1f}"
        if m5:
            context += f"; M5 RSI {m5.rsi:.1f}"
        ahead = [(s*(v-executable), name) for name, v in self.levels.items() if s*(v-executable)>0]
        if ahead:
            distance, name = min(ahead)
            context += f"; {name} {distance/self.ppp:.1f} pips ahead"
        self.last_reason = context
        return Action("enter", d, trigger + "; " + context, executable - s * self.stop_distance, destination, opposition)

    def on_tick(self, tick: Tick, shared: Callable[[], dict], *, entry_allowed: bool, force_close=False, observe_levels=True):
        if self.last_tick is not None and tick.time < self.last_tick:
            raise ValueError("out-of-order tick")
        self.last_tick = tick.time
        previous = self.signals.last_price
        d, trigger = self.signals.tick(tick)
        self.pace.tick(tick)
        clock = tick.time.astimezone(self.s.hours.timezone).time()
        p = self.position
        if p is not None:
            exit_px = tick.sell if p.direction == UP else tick.buy
            s = sign(p.direction)
            p.best = max(p.best, exit_px) if s == 1 else min(p.best, exit_px)
            if force_close or clock >= self.s.hours.close_all_trades_at:
                return Action("close", p.direction, "required close")
            if s * (exit_px - p.stop) <= 0:
                return Action("close", p.direction, "protective stop")
            # EMA21 crosses and EMA pullbacks are entry signals only.
            # Manage an open position by its movement, not the entry trigger.
            if p.destination is not None and s * (tick.sell - p.destination) >= 0:
                return Action("close", p.direction, "hourly range destination reached")
            if self.pending_close:
                return Action("close", p.direction, self.pending_close)
            if observe_levels:
                self._observe_levels(tick, previous)
            _, h1 = self.hourly.at(tick.time, tick.sell)
            _, m5 = self.lower.at(tick.time, tick.sell) if self.lower else (None, None)
            watch = []
            for tf, momentum in (("H1", h1), ("M5", m5)):
                if momentum is None:
                    continue
                value = s*momentum.histogram
                peak = max(p.histogram_peaks.get(tf, ZERO), s*momentum.previous_histogram, value)
                p.histogram_peaks[tf] = peak
                if peak > 0 and value < peak:
                    watch.append(tf)
            p.reversal_watch = tuple(watch)
            ctx = Context.read(shared())
            if ctx.m5_direction == p.direction and ctx.m5_protected is not None:
                if p.protected is None or s*(ctx.m5_protected-p.protected)>0:
                    p.protected = ctx.m5_protected
            # MACD contraction and an EMA cross alone do not close a position.
            # A completed candle breaks the protected swing, or a passage fails.
            return None
        return None if d is None else self._entry(tick, d, trigger, shared, entry_allowed and not force_close)

    def filled(self, action, price):
        if action.kind != "enter" or self.position is not None:
            raise ValueError("unexpected entry fill")
        stop = price - sign(action.direction) * self.stop_distance
        self.pending_close = None
        self.position = Position(action.direction, price, stop, action.destination, price)

    def closed(self):
        if self.position is None:
            raise ValueError("no open position")
        self.position = None
        self.pending_close = None
