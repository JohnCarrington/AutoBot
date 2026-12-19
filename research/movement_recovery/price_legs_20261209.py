"""Price-only directional legs, based on the original NMS structure primitives.

Original NMS: three completed bars each side of a confirmed swing; HH+HL
or LH+LL demonstrate direction; three closes two pips beyond a confirmed
swing demonstrate a structural break. No indicator or voting gate.
Unlike its legacy state table, neutral structure does not cancel a live leg.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

from prices.model import Candle, UK

Direction = Literal["buy", "sell"]
# Original NMS defaults, not calibrated to the September replay.
SWING_SIDE = 3
BREAK_CLOSES = 3
BREAK_BUFFER_PIPS = Decimal(2)


@dataclass(frozen=True)
class LegSignal:
    at: datetime
    direction: Direction
    boundary: Decimal
    reason: str


@dataclass(frozen=True)
class Swing:
    at: datetime
    price: Decimal


@dataclass(frozen=True)
class Hour:
    start: datetime
    high: Decimal
    low: Decimal
    close: Decimal


class PriceLegTracker:
    def __init__(self, points_per_pip=Decimal(1)):
        self.ppp = Decimal(points_per_pip)
        self.reset()

    def reset(self):
        self._parts = []
        self._hour = None
        self.hours = deque(maxlen=2)
        self.bars = deque(maxlen=2 * SWING_SIDE + 1)
        self.highs = deque(maxlen=2)
        self.lows = deque(maxlen=2)
        self.previous = None
        self.direction = self.extreme = self.protected = None
        self.session = self.date = self.trend_day = None
        self.signal = self.continuation = self.reversal = None
        self.structure = None

    @staticmethod
    def session_at(at):
        h = at.astimezone(UK).hour
        return 14 if h >= 14 else 10 if h >= 10 else 6 if h >= 6 else 0

    def _swings(self):
        if len(self.bars) != self.bars.maxlen:
            return
        bars = list(self.bars)
        centre = bars[SWING_SIDE]
        others = bars[:SWING_SIDE] + bars[SWING_SIDE + 1:]
        if all(centre.sell_high > b.sell_high for b in others):
            self.highs.append(Swing(centre.start, centre.sell_high))
        if all(centre.sell_low < b.sell_low for b in others):
            self.lows.append(Swing(centre.start, centre.sell_low))

    def _structure(self):
        if len(self.highs) != 2 or len(self.lows) != 2:
            return None
        a, b = self.highs
        x, y = self.lows
        if b.price > a.price and y.price > x.price:
            return "buy"
        if b.price < a.price and y.price < x.price:
            return "sell"
        return None

    def _break(self, direction, level):
        if level is None or len(self.bars) < BREAK_CLOSES:
            return False
        closes = [b.sell_close for b in list(self.bars)[-BREAK_CLOSES:]]
        buffer = BREAK_BUFFER_PIPS * self.ppp
        return (all(c > level + buffer for c in closes) if direction == "buy"
                else all(c < level - buffer for c in closes))

    def _begin(self, c, direction, why):
        self.direction = direction
        self.extreme = c.sell_high if direction == "buy" else c.sell_low
        self.protected = self.lows[-1].price if direction == "buy" else self.highs[-1].price
        self.signal = LegSignal(c.end, direction, self.protected, why)

    def advance(self, c: Candle):
        if c.timeframe != "5m" or c.end - c.start != timedelta(minutes=5):
            raise ValueError("price legs require complete five-minute candles")
        if self.previous is not None and c.start < self.previous.end:
            raise ValueError("candles must be strictly chronological")
        if self.previous is not None and c.start != self.previous.end:
            self.reset()
        self.signal = self.continuation = self.reversal = None
        local = c.end.astimezone(UK)
        if self.date != local.date():
            self.date, self.trend_day = local.date(), None
        self.session = self.session_at(c.end)
        self.bars.append(c)
        self._swings()
        structure = self.structure = self._structure()
        if self.direction:
            old = self.direction
            opposite = "sell" if old == "buy" else "buy"
            # Evaluate against the protected swing in force before this close.
            if self._break(opposite, self.protected):
                self.reversal = opposite
                self.direction = self.extreme = self.protected = None
                if self.highs and self.lows:
                    self._begin(c, opposite, "three closes broke the protected swing")
            else:
                # A more recent swing is protected only once price extends the
                # previous extreme; small overlapping swings cannot end a leg.
                if old == "buy" and c.sell_close > self.extreme:
                    low = self.lows[-1].price
                    self.extreme = c.sell_high
                    if low > self.protected:
                        self.protected = low
                        self.continuation = LegSignal(c.end, old, low, "higher low and new high")
                elif old == "sell" and c.sell_close < self.extreme:
                    high = self.highs[-1].price
                    self.extreme = c.sell_low
                    if high < self.protected:
                        self.protected = high
                        self.continuation = LegSignal(c.end, old, high, "lower high and new low")
        elif structure:
            self._begin(c, structure, "confirmed HH and HL" if structure == "buy" else "confirmed LH and LL")
        elif self.highs and self.lows:
            if self._break("buy", self.highs[-1].price):
                self._begin(c, "buy", "three closes above confirmed swing")
            elif self._break("sell", self.lows[-1].price):
                self._begin(c, "sell", "three closes below confirmed swing")
        if self.trend_day and self.reversal:
            self.trend_day = None
        # Actual H1 OHLC, no synthetic incomplete candles.
        utc_hour = c.start.replace(minute=0, second=0, microsecond=0)
        if self._hour != utc_hour:
            self._hour, self._parts = utc_hour, []
        self._parts.append(c)
        if c.end == utc_hour + timedelta(hours=1) and len(self._parts) == 12:
            self.hours.append(Hour(utc_hour, max(x.sell_high for x in self._parts),
                                   min(x.sell_low for x in self._parts), c.sell_close))
        if local.hour == 6 and local.minute == 0 and structure == self.direction:
            self.trend_day = structure
        self.previous = c
        return self.signal
