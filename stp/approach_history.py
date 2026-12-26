"""Causal fallback for the initial STP approach: actual chart-side quotes, not
future candles or reconstructed ticks. The one-hour evidence window is the
planning horizon, not a cooldown or an opportunity lifetime."""
from collections import deque, OrderedDict
from datetime import timedelta
from decimal import Decimal


class ApproachHistory:
    def __init__(self, margin):
        self.margin = Decimal(str(margin))
        self.history = deque()
        self.zones = OrderedDict()
        self.last = None

    def _direction(self, price, zone):
        low, high = zone
        if price > high + self.margin:
            return "falling"
        if price < low - self.margin:
            return "rising"
        return None

    def record(self, at, price):
        if self.last is not None and at < self.last[0]:
            return
        price = Decimal(str(price))
        self.last = (at, price)
        cutoff = at - timedelta(hours=1)
        self.history.append(self.last)
        while self.history and self.history[0][0] < cutoff:
            self.history.popleft()
        for zone in self.zones:
            direction = self._direction(price, zone)
            if direction:
                self.zones[zone] = (at, price, direction)

    def evidence(self, low, high, at):
        if self.last is None or at != self.last[0]:
            return None
        zone = (Decimal(str(low)), Decimal(str(high)))
        if self._direction(self.last[1], zone):
            return None
        if zone not in self.zones:
            witness = None
            for t, p in reversed(self.history):
                direction = self._direction(p, zone)
                if direction:
                    witness = (t, p, direction)
                    break
            self.zones[zone] = witness
            if len(self.zones) > 64:
                self.zones.popitem(last=False)
        self.zones.move_to_end(zone)
        witness = self.zones[zone]
        if witness is None or witness[0] < at - timedelta(hours=1):
            return None
        t, p, direction = witness
        return {"direction": direction, "tick_utc": t.isoformat(),
                "price": str(p), "source": "observed chart-side tick"}


def recover_approach(original, history, low, high, at):
    """Never override determined completed-candle evidence."""
    if original != "undetermined" or history is None:
        return original, None
    evidence = history.evidence(low, high, at)
    return (evidence["direction"], evidence) if evidence else (original, None)
