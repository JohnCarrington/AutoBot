"""Single price-led strategy. Uses the existing chart and shared structure, not
Market Analyser permissions or the existing strategy admission paths.

Offline decision/position interface only. No order sender, switch or service
changes. Thresholds are explicit research inputs, not production settings.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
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
    def __init__(self, settings, completed):
        self.settings = settings
        self.chart = HourlyChart(settings)
        self.ind = settings.indicators
        self.side = settings.chart.price
        self.candles = []
        self.seed = None
        for c in completed:
            self._append(c)
        self._seed()

    def _append(self, c):
        if c.timeframe != "1h" or (self.candles and c.start <= self.candles[-1].start):
            raise ValueError("completed H1 candles must be in increasing order")
        self.candles.append(c)
        self.candles = self.candles[-self.ind.history_candles:]
        vals = [getattr(c, f"{self.side}_{k}") for k in ("open", "high", "low", "close")]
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
        band = self.chart.band_at(t, bid)
        if self.seed is None or band is None:
            return None, None
        # Ensure the preceding hour has actually been received (not merely
        # seeded by a stale file). The native chart handles weekend gaps.
        if self.candles[-1].end > t or self.candles[-1].end > self.chart.hour_of(t)[0]:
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
        self.fast = self.slow = self.last_price = self.side = self.last_time = None

    def close_hour(self):
        self.pullback.hourly = HourlyTrendReader(self.s, self.hourly.candles)

    def _lines(self):
        c = self.candles[-1]
        e = self.s.ema_pullback
        self.fast = ema(self.candles, self.s.chart.price, e.fast_ema_periods).get(c.start)
        self.slow = ema(self.candles, self.s.chart.price, e.slow_ema_periods).get(c.start)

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
    """Reject chasing an unusually large M5 body near its extreme. Compare
    with the previous native Bollinger-period count of completed M5 bodies.
    Also remember the just-completed candle, so crossing the clock boundary
    cannot make an exhausted candle look fresh. No arbitrary seconds timer.
    """
    def __init__(self, settings):
        self.n = settings.indicators.bollinger_periods
        self.bodies = deque(maxlen=self.n)
        self.bar = self.open = self.high = self.low = None
        self.last_stretched = None

    def close(self, c):
        o, p = c.sell_open, c.sell_close
        size = abs(p - o)
        self.last_stretched = None
        if len(self.bodies) == self.n and size > ZERO and size > max(self.bodies):
            self.last_stretched = (UP if p > o else DOWN, p, c.end)
        self.bodies.append(size)
        self.bar = self.open = self.high = self.low = None

    def tick(self, tick):
        bar, p = floor_5m(tick.time), tick.sell
        if self.bar != bar:
            self.bar, self.open, self.high, self.low = bar, p, p, p
        self.high, self.low = max(self.high, p), min(self.low, p)

    def chasing(self, tick, direction, near, retrace_distance):
        if len(self.bodies) < self.n:
            return False
        p, s = tick.sell, sign(direction)
        body = s * (p - self.open)
        extreme = self.high if direction == UP else self.low
        if body > ZERO and body > max(self.bodies) and s * (extreme - p) <= near:
            return True
        if self.last_stretched:
            d, close, end = self.last_stretched
            if d == direction and self.bar == end and s * (p - close) > -retrace_distance:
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
        return cls(directions, lo, hi, m5.get("direction"), level(m5, "protected"), m5.get("phase"))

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
    follow_up: Action | None = None


@dataclass
class Position:
    direction: str
    entry: D
    stop: D
    destination: D | None
    best: D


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
        self.last_tick = None
        self.last_reason = "warming up"

    def warm(self, candles):
        candles = list(candles)
        for candle in candles:
            self.pace.close(candle)
        self.signals.warm(candles)

    def close_m5(self, candle):
        self.pace.close(candle)
        self.signals.close(candle)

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
        rsi_up, macd_up = momentum.improving(d)
        # Counter-trend moves remain possible: stronger immediate evidence,
        # never a blanket higher-timeframe veto.
        if not (rsi_up and macd_up if opposition else rsi_up or macd_up):
            self.last_reason = "hourly momentum not corroborating the movement"
            return None
        i = self.s.indicators
        if (d == UP and momentum.rsi >= i.rsi_upper_line and not rsi_up or
                d == DOWN and momentum.rsi <= i.rsi_lower_line and not rsi_up):
            self.last_reason = "hourly RSI stretched and losing direction"
            return None
        context = "range rotation" if destination is not None else "counter-trend movement" if opposition else "price movement"
        self.last_reason = context
        return Action("enter", d, trigger + "; " + context, executable - s * self.stop_distance, destination, opposition)

    def on_tick(self, tick: Tick, shared: Callable[[], dict], *, entry_allowed: bool, force_close=False):
        if self.last_tick is not None and tick.time < self.last_tick:
            raise ValueError("out-of-order tick")
        self.last_tick = tick.time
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
            if d == opposite(p.direction) and trigger == "EMA21 price cross":
                # Close before submitting the opposite entry. The opposite
                # opportunity must still pass the requested chart context.
                follow_up = self._entry(tick, d, trigger, shared, entry_allowed)
                return Action("close", p.direction, "EMA21 crossed against position", follow_up=follow_up)
            if p.destination is not None and s * (tick.sell - p.destination) >= 0:
                return Action("close", p.direction, "hourly range destination reached")
            ctx = Context.read(shared())
            if ctx.m5_direction == p.direction and ctx.m5_protected is not None:
                broken = s * (tick.sell - ctx.m5_protected) < 0
            else:
                broken = ctx.m5_direction == opposite(p.direction)
            weakening = ctx.m5_phase in ("failed_extension_swing", "breach_held", "consolidation")
            if broken or weakening:
                _, momentum = self.hourly.at(tick.time, tick.sell)
                if momentum and all(momentum.improving(opposite(p.direction))):
                    return Action("close", p.direction, "structure failed and hourly momentum weakening")
            return None
        return None if d is None else self._entry(tick, d, trigger, shared, entry_allowed and not force_close)

    def filled(self, action, price):
        if action.kind != "enter" or self.position is not None:
            raise ValueError("unexpected entry fill")
        stop = price - sign(action.direction) * self.stop_distance
        self.position = Position(action.direction, price, stop, action.destination, price)

    def closed(self):
        if self.position is None:
            raise ValueError("no open position")
        self.position = None
