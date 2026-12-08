"""The Market Context's HOURLY layer (owner's approval, 8 December 2026: Phase 1 of the market intelligence roadmap,
decisions P1-D4 and P1-D5). Is the market trending or ranging on the hourly chart, and between which boundaries?

It is the structural classification recorder's own classifier (its classify module, imported below), on the planner's hourly
swings (planner/structure.py swings: [levels] turning_*), with the recorder's 2-close confirmation, with three
corrections. The recorder keeps running unchanged, for comparison.

  H-1  A correction is decided by the HOURLY chart, not by the analyser's 5-minute calls. Inside an established trend
       a correction begins when a finished hourly candle closes on the far side of its hourly Bollinger middle band
       (below it in an up trend, above it in a down trend: STP's own correction rule, planner/assess.py condition) and
       ends when a finished hourly candle closes back on the trend's side of it, or price goes beyond the trend's last
       swing (the recorder's rule). The analyser's 5-minute state is recorded beside it (the 5-minute layer) and
       changes nothing here.
  H-2  Equal swings are not a trend. Two swing highs (or two swing lows) no more than [planner] break_beyond_pips
       (3, the existing confirmed-break distance) apart are EQUAL: neither a higher nor a lower one. Equal highs or
       equal lows make the sequence mixed (a range), never up or down.
  H-3  A failed breakout's extreme is not a higher high (lower low). When the layer records a FALSE BREAKOUT (2 closes
       back inside: the recorder's rule), the breakout's furthest price is remembered. A swing at that price (within
       the H-2 distance), made before the false breakout, counts in the sequence as the range's OUTER LIMIT, not as a
       higher high (lower low): the sequence is mixed. It becomes a real swing once persistence_candles (2)
       5-minute closes in a row go beyond it.

Only finished candles and swings already KNOWN at each 5-minute close are used, so a replay gives exactly what a live
run gave. Reads the candle store only; writes nothing; never contacts the broker.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Sequence

from planner.structure import swings
from prices.indicators import bollinger
from prices.model import Candle
from structure_watch.classify import (DOWN, EMERGING, NONE, UP, Classifier, Hourly, Swing)

UPPER_WORD = {UP: "up", DOWN: "down"}


@dataclass(frozen=True)
class FailedExtreme:
    """A false breakout's furthest price (H-3)."""
    side: str                    # "up" (a breakout above the range top) or "down"
    price: Decimal
    break_utc: datetime          # when the breakout was confirmed
    failed_utc: datetime         # when the false breakout was confirmed (the 5-minute candle's start)

    def as_dict(self) -> dict:
        return {"side": self.side, "price": float(self.price), "break_utc": _iso(self.break_utc),
                "failed_utc": _iso(self.failed_utc)}


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.strftime("%Y-%m-%dT%H:%M:%SZ")


def sequence_of(highs: Sequence[Swing], lows: Sequence[Swing], tol: Decimal, failed: Sequence[FailedExtreme],
                fmt=lambda x: f"{x:.1f}") -> tuple[str, str]:
    """(up / down / mixed, why) from the last two known swing highs and lows, with H-2 and H-3."""
    said = (f"swing highs {fmt(highs[0].price)} then {fmt(highs[1].price)}, "
            f"swing lows {fmt(lows[0].price)} then {fmt(lows[1].price)}")
    notes = []
    for s in (*highs, *lows):
        side = UP if s.kind == "high" else DOWN
        for f in failed:
            if f.side == side and abs(s.price - f.price) <= tol and s.candle_utc <= f.failed_utc:
                notes.append(f"the swing {s.kind} {fmt(s.price)} is a failed breakout's extreme: the range's outer "
                             f"limit, not a {'higher high' if side == UP else 'lower low'}")
                break
    eq_h = abs(highs[1].price - highs[0].price) <= tol
    eq_l = abs(lows[1].price - lows[0].price) <= tol
    if eq_h:
        notes.append(f"equal highs (within {fmt(tol)})")
    if eq_l:
        notes.append(f"equal lows (within {fmt(tol)})")
    if notes:
        return "mixed", f"mixed: {said}; " + "; ".join(notes)
    up = highs[1].price > highs[0].price and lows[1].price > lows[0].price
    down = highs[1].price < highs[0].price and lows[1].price < lows[0].price
    if up:
        return "up", f"higher highs and higher lows: {said}"
    if down:
        return "down", f"lower highs and lower lows: {said}"
    return "mixed", f"mixed: {said}"


class HourlyView:
    """The hourly structure (with H-2 and H-3) and the hourly Bollinger middle, as known at any moment."""

    def __init__(self, settings: Any, hourly: Sequence[Candle]):
        self.s = settings
        self.side = settings.chart.price
        self.cs = list(hourly)
        self.found = swings(settings, self.cs, "1h")
        ind = settings.indicators
        self.band = bollinger(self.cs, self.side, ind.bollinger_periods, ind.bollinger_std_devs)
        self.tol = Decimal(settings.planner.break_beyond_pips) * Decimal(settings.market.points_per_pip)
        self._memo: dict = {}

    def finished(self, t: datetime) -> int:
        lo, hi = 0, len(self.cs)
        while lo < hi:                                  # candles finished by t (the store is in time order)
            mid = (lo + hi) // 2
            if self.cs[mid].end <= t:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def at(self, t: datetime, failed: Sequence[FailedExtreme]) -> Hourly:
        n = self.finished(t)
        known = [s for s in self.found if s.known_utc <= t and s.index < n]
        key = (n, len(known), tuple(failed))
        if key not in self._memo:
            highs = [s for s in known if s.kind == "high"][-2:]
            lows = [s for s in known if s.kind == "low"][-2:]
            conv = lambda xs: tuple(Swing(x.kind, x.price, x.candle_utc, x.known_utc) for x in xs)  # noqa: E731
            if len(highs) < 2 or len(lows) < 2:
                h = Hourly("mixed", conv(highs), conv(lows),
                           f"too few known hourly swings ({len(highs)} highs, {len(lows)} lows; 2 of each needed)")
            else:
                seq, why = sequence_of(conv(highs), conv(lows), self.tol, failed)
                h = Hourly(seq, conv(highs), conv(lows), why)
            self._memo[key] = h
        return self._memo[key]

    def call(self, t: datetime) -> tuple[str, str]:
        """H-1: (up / down / none, why) from the last hourly candle finished by t against its Bollinger middle."""
        n = self.finished(t)
        if n == 0:
            return NONE, "no finished hourly candle"
        c = self.cs[n - 1]
        b = self.band.get(c.start)
        if b is None:
            return NONE, "the hourly Bollinger band is not worked out yet"
        close = getattr(c, f"{self.side}_close")
        if close > b.middle:
            return UP, f"the hourly close {close:.1f} is above the hourly middle band {b.middle:.1f}"
        if close < b.middle:
            return DOWN, f"the hourly close {close:.1f} is below the hourly middle band {b.middle:.1f}"
        return NONE, f"the hourly close {close:.1f} is on the hourly middle band"


class HourlyClassifier(Classifier):
    """The recorder's classifier with H-1 (its calls come from the hourly chart) and H-3 (it remembers false
    breakouts' extremes and when they become real)."""

    notes_analyser = False

    def __init__(self, settings: Any):
        super().__init__(settings)
        self.failed: list[FailedExtreme] = []
        self._beyond_failed: dict[FailedExtreme, int] = {}
        self._why_call = ""

    def _call(self, analyser_state: str, analyser_direction: str) -> str:
        return analyser_direction                       # the hourly call (H-1), given as analyser_direction

    def _why_against(self, analyser_state: str, a_dir: str, d: str) -> str:
        return f"a correction {a_dir} in the {d} trend: {self._why_call}"

    def _why_again(self, d: str) -> str:
        return f"the hourly chart is back with the trend: {self._why_call}"

    def step_hourly(self, t: datetime, close: Decimal, view: HourlyView, end: datetime, consolidating: bool,
                    high: Decimal, low: Decimal):
        """One 5-minute candle (t its start, end its end): everything known at its close."""
        # H-3: a failed extreme becomes a real swing after persistence_candles closes in a row beyond it
        for f in list(self.failed):
            out = close > f.price if f.side == UP else close < f.price
            self._beyond_failed[f] = self._beyond_failed.get(f, 0) + 1 if out else 0
            if self._beyond_failed[f] >= self.need:
                self.failed.remove(f)
                del self._beyond_failed[f]
        call, self._why_call = view.call(end)
        before_state, before_dir, before_ext, before_break = self.state, self.direction, self.extreme, self.break_time
        st = self.step(t, close, view.at(end, self.failed), "hourly", call, consolidating, high, low)
        if before_state == EMERGING and any(e.get("kind") == "state change" and str(e.get("detail", "")).startswith(
                "FALSE BREAKOUT") for e in st.events) and before_ext is not None:
            f = FailedExtreme(before_dir, before_ext, before_break or t, t)
            self.failed.append(f)
            self._beyond_failed[f] = 0
            st.events.append({"kind": "failed breakout extreme",
                              "detail": f"{before_ext:.1f}: the range's outer limit, not a "
                                        f"{'higher high' if before_dir == UP else 'lower low'} until "
                                        f"{self.need} closes beyond it (H-3)"})
        # a failed extreme no longer matters once both of the last two known swings of its kind came after it
        h = view.at(end, self.failed)
        for f in list(self.failed):
            mine = h.highs if f.side == UP else h.lows
            if len(mine) >= 2 and all(x.candle_utc > f.failed_utc for x in mine):
                self.failed.remove(f)
                self._beyond_failed.pop(f, None)
        return st
