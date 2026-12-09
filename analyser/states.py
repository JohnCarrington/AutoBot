"""Causal M5 price structure; indicators remain descriptive, never directional vetoes."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo
from decimal import Decimal
from typing import Any, Callable

from analyser.features import Features
from prices.model import plain, uk_short

RANGING, EMERGING, TREND, POSSIBLE_REVERSAL, CONSOLIDATION = (
    "ranging", "emerging trend", "trend", "possible reversal", "consolidation")
STATES = (RANGING, EMERGING, TREND, POSSIBLE_REVERSAL, CONSOLIDATION)
UP, DOWN, NONE = "up", "down", "none"
SLOW_GRIND, STRONG_PUSH = "slow grind", "strong push"
ALLOWED = {
    RANGING: ("range trade", "level reversal", "Bollinger bounce", "Bollinger bounce 5m", "session sweep", "New York open reversal"),
    EMERGING: ("slow grind", "EMA pullback", "breakout", "Asian range breakout"),
    TREND: ("slow grind", "EMA pullback", "breakout", "Asian range breakout"),
    POSSIBLE_REVERSAL: ("Bollinger bounce", "Bollinger bounce 5m", "level reversal", "session sweep", "New York open reversal"),
    CONSOLIDATION: (),
}
TRENDING = (EMERGING, TREND)


@dataclass(frozen=True)
class StateChange:
    time: datetime                      # start of the 5-minute candle it was decided on (UTC)
    state: str
    direction: str
    trend_type: str | None
    previous_state: str
    previous_direction: str
    reason: str                         # one line
    evidence: tuple[str, ...]

    def as_dict(self) -> dict:
        return {"time_utc": self.time.strftime("%Y-%m-%dT%H:%M:%SZ"), "state": self.state,
                "direction": self.direction, "trend_type": self.trend_type,
                "previous_state": self.previous_state, "previous_direction": self.previous_direction,
                "reason": self.reason, "evidence": list(self.evidence)}

    def line(self) -> str:
        kind = f", {self.trend_type}" if self.trend_type else ""
        return f"{uk_short(self.time)}  {self.state} ({self.direction}{kind}): {self.reason}"


@dataclass
class MarketState:
    state: str
    direction: str
    trend_type: str | None
    since: datetime
    evidence: list[str]
    trend_day: str | None = None
    session: str | None = None

    @property
    def strategies_allowed(self) -> tuple[str, ...]:
        return ALLOWED[self.state]


class StateMachine:
    """One causal price-structure reading. No indicator is a trend veto."""
    def __init__(self, settings: Any, week_open: datetime):
        self.s = settings
        self.ppp = Decimal(settings.market.points_per_pip)
        self.now = MarketState(CONSOLIDATION, NONE, None, week_open, ["watch and wait"])
        self.changes: list[StateChange] = []
        self.recent = []
        self.highs = []
        self.lows = []
        self.start_price = self.extreme = self.protected = None
        self.range_high = self.range_low = None
        self.run = NONE
        self.run_count = 0
        self.day = None
        self.trend_day = None
        self.session = None
        self._display_previous = None

    def _pips(self, a, b):
        return (abs(a - b) / self.ppp).quantize(Decimal("0.1"))

    def consolidation(self, f: Features):
        # Context/structure display uses the same candle evidence, not band speed.
        a, self._display_previous = self._display_previous, f
        if a is None:
            return True, "waiting for price structure"
        inside = f.h <= a.h and f.l >= a.l
        return inside, "inside the previous candle" if inside else "price extended its range"

    def _change(self, f, state, direction, kind, reason):
        old = self.now
        self.now = MarketState(state, direction, kind, f.candle.start, [reason], self.trend_day, self.session)
        ch = StateChange(f.candle.start, state, direction, kind, old.state, old.direction, reason, (reason,))
        self.changes.append(ch)
        return ch

    def _kind(self, direction):
        if len(self.recent) == 3:
            a, b, c = self.recent
            if direction == UP and b.l > a.h and c.l > b.h:
                return STRONG_PUSH
            if direction == DOWN and b.h < a.l and c.h < b.l:
                return STRONG_PUSH
        return SLOW_GRIND

    def step(self, f: Features, events: list, setup_of: Callable[[int], Any]):
        previous = self.recent[-1] if self.recent else None
        if previous is not None:
            move = UP if f.h > previous.h and f.l > previous.l else DOWN if f.h < previous.h and f.l < previous.l else NONE
            self.run_count = self.run_count + 1 if move == self.run and move != NONE else int(move != NONE)
            self.run = move
        self.recent.append(f)
        self.recent = self.recent[-3:]
        new_swing = False
        if len(self.recent) == 3:
            a, b, c = self.recent
            if b.h > a.h and b.h >= c.h:
                self.highs = (self.highs + [b.h])[-2:]
                new_swing = True
            if b.l < a.l and b.l <= c.l:
                self.lows = (self.lows + [b.l])[-2:]
                new_swing = True

        swing = NONE
        if len(self.highs) == len(self.lows) == 2:
            h0, h1 = self.highs
            l0, l1 = self.lows
            if h1 > h0 and l1 > l0:
                swing = UP
            elif h1 < h0 and l1 < l0:
                swing = DOWN

        state, direction, kind = self.now.state, self.now.direction, self.now.trend_type
        reason = "price is not establishing direction"
        confirmed = swing if new_swing and (swing == self.run or self.run == NONE) else NONE
        if self.run_count >= 2:
            confirmed = self.run
        if state in TRENDING:
            broken = self.protected is not None and (f.c < self.protected if direction == UP else f.c > self.protected)
            if broken:
                state, direction, kind = POSSIBLE_REVERSAL, NONE, None
                self.range_high, self.range_low = self.extreme if self.now.direction == UP else self.protected, self.protected if self.now.direction == UP else self.extreme
                self.protected = None
                # Old swing evidence cannot establish the opposite trend after invalidation.
                self.highs, self.lows = [], []
                reason = "close broke the last protected pullback"
                if self.run_count < 2:
                    confirmed = NONE
            else:
                extreme = f.h if direction == UP else f.l
                new_extreme = self.extreme is None or (extreme > self.extreme if direction == UP else extreme < self.extreme)
                if new_extreme:
                    pull = self.lows[-1] if direction == UP and self.lows else self.highs[-1] if direction == DOWN and self.highs else (previous.l if direction == UP else previous.h) if previous else None
                    if pull is not None:
                        self.protected = pull if self.protected is None else max(self.protected, pull) if direction == UP else min(self.protected, pull)
                    self.extreme = extreme
                    if state == EMERGING and confirmed == direction:
                        state, kind, reason = TREND, self._kind(direction), "successive higher highs and higher lows" if direction == UP else "successive lower highs and lower lows"
                elif state == EMERGING and self.run != direction:
                    state, direction, kind = CONSOLIDATION, NONE, None
                    self.range_high = max(self.highs) if self.highs else self.extreme
                    self.range_low = min(self.lows) if self.lows else self.protected
                    reason = "initial directional move did not continue"
                elif state == TREND and new_swing and swing == NONE and len(self.highs) == len(self.lows) == 2:
                    # Overlapping swings are a range, even if a much older trend's stop still holds.
                    state, direction, kind = RANGING, NONE, None
                    self.range_high, self.range_low = max(self.highs), min(self.lows)
                    reason = "price is rotating rather than making directional swings"
        if state == EMERGING and swing == NONE and len(self.highs) == len(self.lows) == 2:
            state, direction, kind = RANGING, NONE, None
            self.range_high, self.range_low = max(self.highs), min(self.lows)
            reason = "overlapping swing highs and lows"
        if state not in TRENDING:
            # A known range is not a trend simply because price travels from one edge to the other.
            up_break = self.range_high is None or f.c > self.range_high
            down_break = self.range_low is None or f.c < self.range_low
            want = confirmed if confirmed != NONE else self.run
            if want != NONE and (up_break if want == UP else down_break):
                direction = want
                state = TREND if confirmed == want else EMERGING
                kind = self._kind(want) if state == TREND else None
                self.start_price = previous.c if previous else f.o
                self.extreme = f.h if want == UP else f.l
                self.protected = previous.l if previous and want == UP else previous.h if previous else f.l if want == UP else f.h
                self.range_high = self.range_low = None
                reason = "direction established by price highs and lows" if state == TREND else "first directional price extension"
            elif len(self.highs) == len(self.lows) == 2 and swing == NONE:
                state, direction, kind = RANGING, NONE, None
                self.range_high, self.range_low = max(self.highs), min(self.lows)
                reason = "overlapping swing highs and lows"
            elif state != POSSIBLE_REVERSAL and state != RANGING:
                state, direction, kind = CONSOLIDATION, NONE, None
        if state not in TRENDING:
            self.start_price = self.extreme = self.protected = None
        uk = f.candle.end.astimezone(ZoneInfo(str(self.s.hours.timezone)))
        if uk.date() != self.day:
            self.day, self.trend_day = uk.date(), None
        self.session = "New York" if uk.hour >= 14 else "London" if uk.hour >= 10 else "early London" if uk.hour >= 6 else "overnight"
        if uk.hour == 6 and uk.minute == 0 and state == TREND and kind == SLOW_GRIND:
            self.trend_day = direction
        if self.trend_day is not None and state == TREND and direction != self.trend_day:
            self.trend_day = None
        if (state, direction, kind) != (self.now.state, self.now.direction, self.now.trend_type):
            return self._change(f, state, direction, kind, reason)
        self.now.trend_day, self.now.session = self.trend_day, self.session
        return None


def switch_on(settings: Any, name: str) -> bool:
    """A switch from .env that is off if left out, read safely (settings loaded without the switches: off). From main
    (used by safety rules 9 and 11, brought into first-build-plus: owner, 19 November 2026)."""
    return bool(getattr(getattr(settings, "switches", None), name, False))
