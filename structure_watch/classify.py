"""The structural classification (owner's decisions, 6 December 2026). OBSERVE ONLY: it reads candles and the
analyser's record and writes its own files; nothing in trading reads it.

Structure: the planner's approved hourly swing model, unchanged (planner/structure.py): hourly swings by the
turning-level rule ([levels] turning_*), the last two confirmed swing highs and lows give the sequence: up (higher
highs and higher lows), down (lower highs and lower lows) or mixed. Only swings already KNOWN (Swing.known_utc) and
hourly candles already FINISHED at the 5-minute close are used: nothing is seen in hindsight.

Confirmation: a boundary counts as broken after persistence_candles (2) completed 5-minute closes in a row beyond
it (the owner's decision 1, 6 December 2026: option A, the existing two closes).

States (the owner's list):
  established up trend    the hourly sequence is up; the boundary that protects it is the last swing low
  established down trend  the mirror; protected by the last swing high
  temporary correction    an established trend, the analyser calling a move against it (emerging trend, trend or
                          possible reversal the other way), price still inside the trend's structure (the
                          protecting swing not broken); ends when price goes beyond the last swing the trend's way
                          or the analyser calls the trend's way again (trend resumed), or by a reversal
  (hourly-sequence changes count only when a swing has become known since the last state change: no stale flips)
  developing reversal     an established trend (or its correction) whose protecting swing is broken by 2 closes:
                          the new direction is not yet an hourly sequence; it becomes the established trend the new
                          way when the hourly sequence turns, fails back with 2 closes back past the broken swing,
                          or becomes ranging when a new hourly box forms after the break with price inside it, or
                          when it stalls: no new extreme for evidence_fades_after_candles (24), the analyser's own
                          fade; the range is then between its extreme and the level it broke
  emerging trend          a confirmed breakout from a range: 2 closes beyond the range's top or bottom; it becomes
                          an established trend when the hourly sequence turns its way, is a FALSE BREAKOUT with 2
                          closes back inside (back to the range it broke out of), or becomes ranging when a new box
                          forms after the break or it stalls (as the developing reversal)
  ranging                 the hourly sequence is mixed: the range's boundaries are the last known hourly swing high
                          and swing low; price moving between them is movement inside the range, not a trend, and
                          one close beyond is only a breakout attempt
Range boundaries: the outer extremes of the last two known hourly swing highs and swing lows.
Consolidation (the analyser's own compression reading, StateMachine.consolidation) is a CONDITION recorded beside
the state, within a trend or a range: it never replaces the structural state. It begins or ends once the reading has
changed for persistence_candles (2) candles in a row, as the analyser's own conditions.
Before the hourly structure has two swing highs and two swing lows: "not enough structure".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

EST_UP, EST_DOWN = "established up trend", "established down trend"
EMERGING, CORRECTION, REVERSAL, RANGING = "emerging trend", "temporary correction", "developing reversal", "ranging"
NOT_YET = "not enough structure"
UP, DOWN, NONE = "up", "down", "none"
# the analyser's states that call a direction
DIRECTIONAL = ("emerging trend", "trend", "possible reversal")


@dataclass(frozen=True)
class Swing:
    kind: str                # "high" or "low"
    price: Decimal
    candle_utc: datetime
    known_utc: datetime


@dataclass(frozen=True)
class Hourly:
    """The hourly structure as known at a 5-minute close."""
    sequence: str                       # up, down or mixed
    highs: tuple[Swing, ...]            # the last two known swing highs, oldest first
    lows: tuple[Swing, ...]
    why: str

    @property
    def enough(self) -> bool:
        return len(self.highs) >= 2 and len(self.lows) >= 2


@dataclass
class Step:
    """One 5-minute candle's record."""
    time_utc: datetime
    close: Decimal
    state: str
    direction: str
    trend: str | None                   # the underlying trend (correction) or the old one (reversal)
    upper: Decimal | None               # the range top, or the last swing high
    lower: Decimal | None               # the range bottom, or the last swing low
    boundary: Decimal | None            # the protecting swing (trend) / the broken level (reversal, emerging)
    reason: str
    consolidation: bool
    analyser_state: str
    analyser_direction: str
    events: list[dict] = field(default_factory=list)   # state changes and boundary / breakout events


def _dir(seq: str) -> str:
    return UP if seq == "up" else DOWN if seq == "down" else NONE


def _opp(d: str) -> str:
    return UP if d == DOWN else DOWN if d == UP else NONE


class Classifier:
    def __init__(self, settings: Any):
        self.need = settings.market_states.persistence_candles      # 2 (owner's decision 1)
        self.fade = settings.market_states.evidence_fades_after_candles   # 24 (the analyser's own fade)
        self.state, self.direction, self.trend = NOT_YET, NONE, None
        self.boundary: Decimal | None = None
        self.break_time: datetime | None = None
        self.changed_at: datetime | None = None
        self.upper = self.lower = None
        self.run: tuple[str, Decimal, int] | None = None          # (side, level, closes in a row beyond)
        self.consolidating = False
        self._cons_run = 0
        self.n = 0                                                 # candles seen
        self.extreme: Decimal | None = None                        # a reversal's / breakout's furthest price
        self.progress_n = 0                                        # candle of its last new extreme
        self.custom: tuple[Decimal, Decimal, datetime] | None = None   # a stalled move's range (top, bottom, since)
        self.origin_box: tuple[Decimal, Decimal, datetime] | None = None   # the range an emerging trend broke out of
        self.reason = "waiting for two hourly swing highs and two swing lows"

    # ---- what calls a move against (or with) the trend: the analyser here; the Market Context's hourly layer
    # overrides these three (analyser/context_hourly.py, owner 8 December 2026, H-1). Text and behaviour unchanged.
    notes_analyser = True

    def _call(self, analyser_state: str, analyser_direction: str) -> str:
        return analyser_direction if analyser_state in DIRECTIONAL else NONE

    def _why_against(self, analyser_state: str, a_dir: str, d: str) -> str:
        return f"the analyser calls {analyser_state} {a_dir} against the {d} trend"

    def _why_again(self, d: str) -> str:
        return f"the analyser calls {d} again"

    # ---- helpers ---------------------------------------------------------------------------------------------

    def _p(self, x: Decimal | None) -> str:
        return "-" if x is None else f"{x:.1f}"

    @staticmethod
    def _fresh(h: Hourly, since: datetime | None) -> bool:
        """The hourly structure holds a swing that became known after `since` (new information)."""
        return since is None or max(x.known_utc for x in (*h.highs, *h.lows)) > since

    def _beyond(self, side: str, level: Decimal, close: Decimal, events: list, what: str) -> int:
        """Closes in a row beyond `level` on `side` ("above" / "below"), this one included; 0 if not beyond. A run
        that ends short of confirmation is recorded as a failed attempt."""
        out = close > level if side == "above" else close < level
        if out:
            n = self.run[2] + 1 if self.run and self.run[0] == side and self.run[1] == level else 1
            self.run = (side, level, n)
            return n
        if self.run and self.run[1] == level and self.run[0] == side:
            if self.run[2] < self.need:
                events.append({"kind": "breakout attempt failed", "detail": f"{self.run[2]} close {side} {what} "
                               f"{self._p(level)}, then back inside: not confirmed (needs {self.need})"})
            self.run = None
        return 0

    def _set(self, t: datetime, events: list, state: str, direction: str, reason: str, trend: str | None = None,
             boundary: Decimal | None = None, custom: tuple[Decimal, Decimal, datetime] | None = None) -> None:
        if (state, direction) != (self.state, self.direction):
            events.append({"kind": "state change", "from": f"{self.state} ({self.direction})",
                           "to": f"{state} ({direction})", "detail": reason})
        self.state, self.direction, self.trend, self.boundary, self.reason = state, direction, trend, boundary, reason
        self.run, self.changed_at, self.custom = None, t, custom
        if state in (REVERSAL, EMERGING):
            self.break_time, self.extreme, self.progress_n = t, None, self.n

    def _hourly_box(self, h: Hourly) -> tuple[Decimal, Decimal]:
        """The outer extremes of the last two known hourly swing highs and swing lows."""
        ps = [x.price for x in (*h.highs[-2:], *h.lows[-2:])]
        return max(ps), min(ps)

    def _box(self, h: Hourly) -> tuple[Decimal, Decimal]:
        """The range's boundaries: a stalled move's own range (or the range a false breakout fell back into) while it
        lasts, else the hourly box."""
        if self.custom is not None:
            return self.custom[0], self.custom[1]
        return self._hourly_box(h)

    def _from_sequence(self, t: datetime, h: Hourly, events: list, why: str) -> None:
        if h.sequence == "up":
            self._set(t, events, EST_UP, UP, f"{why}hourly {h.why}; protected by the swing low "
                                             f"{self._p(h.lows[-1].price)}", boundary=h.lows[-1].price)
        elif h.sequence == "down":
            self._set(t, events, EST_DOWN, DOWN, f"{why}hourly {h.why}; protected by the swing high "
                                                 f"{self._p(h.highs[-1].price)}", boundary=h.highs[-1].price)
        else:
            up, lo = self._hourly_box(h)
            self._set(t, events, RANGING, NONE, f"{why}hourly {h.why}: a range {self._p(lo)} - {self._p(up)}")

    # ---- one 5-minute close ----------------------------------------------------------------------------------

    def step(self, t: datetime, close: Decimal, h: Hourly, analyser_state: str, analyser_direction: str,
             consolidating: bool, high: Decimal | None = None, low: Decimal | None = None) -> Step:
        """t: the START of the 5-minute candle (as the analyser records it); everything known at its close.
        high / low: the candle's (the close if not given), for a move's new extremes."""
        high = close if high is None else high
        low = close if low is None else low
        self.n += 1
        ev: list[dict] = []
        # a condition changes only once it has held for persistence_candles in a row (the analyser's own rule)
        self._cons_run = self._cons_run + 1 if consolidating != self.consolidating else 0
        if self._cons_run >= self.need:
            self._cons_run = 0
            ev.append({"kind": "consolidation " + ("began" if consolidating else "ended"),
                       "detail": f"the analyser's compression reading {'passes' if consolidating else 'no longer passes'}"
                                 f"; the structure stays {self.state if self.state != NOT_YET else 'unknown'}"})
            self.consolidating = consolidating
        note = ""
        if not h.enough:
            if self.state != NOT_YET:
                self._set(t, ev, NOT_YET, NONE, f"too few known hourly swings: {h.why}")
        else:
            sh, sl = h.highs[-1].price, h.lows[-1].price
            a_dir = self._call(analyser_state, analyser_direction)
            fresh = self._fresh(h, self.changed_at)
            st = self.state
            if st == NOT_YET:
                self._from_sequence(t, h, ev, "")
            elif st in (EST_UP, EST_DOWN, CORRECTION):
                d = (UP if st == EST_UP else DOWN if st == EST_DOWN else self.trend)
                protect = sl if d == UP else sh
                beyond_side = "below" if d == UP else "above"
                n = self._beyond(beyond_side, protect, close, ev, "the protecting swing")
                if n >= self.need:
                    self._set(t, ev, REVERSAL, _opp(d), f"{n} closes {beyond_side} the {d} trend's protecting swing "
                              f"{'low' if d == UP else 'high'} {self._p(protect)} (last {self._p(close)}): a developing "
                              f"reversal {_opp(d)}", trend=d, boundary=protect)
                elif n:
                    note = f"close {self._p(close)} {beyond_side} the protecting swing {self._p(protect)} ({n} of {self.need})"
                elif _dir(h.sequence) != d and fresh:
                    self._from_sequence(t, h, ev, "the hourly structure changed: ")
                elif st == CORRECTION:
                    resumed = (close > sh) if d == UP else (close < sl)
                    if resumed or a_dir == d:
                        why = (f"price beyond the last swing {'high' if d == UP else 'low'} "
                               f"{self._p(sh if d == UP else sl)}" if resumed else self._why_again(d))
                        self._set(t, ev, EST_UP if d == UP else EST_DOWN, d, f"the {d} trend resumed ({why}); "
                                  f"protected by the swing {'low' if d == UP else 'high'} {self._p(protect)}",
                                  boundary=protect)
                    else:
                        self.boundary = protect
                elif a_dir == _opp(d):
                    self._set(t, ev, CORRECTION, _opp(d), f"{self._why_against(analyser_state, a_dir, d)}; price "
                              f"{self._p(close)} still inside its structure (protecting swing "
                              f"{self._p(protect)} not broken)", trend=d, boundary=protect)
                else:
                    self.boundary = protect
            elif st in (REVERSAL, EMERGING):
                d, b = self.direction, self.boundary
                ext = low if d == DOWN else high
                if self.extreme is None or (ext < self.extreme if d == DOWN else ext > self.extreme):
                    self.extreme, self.progress_n = ext, self.n
                back = "below" if d == UP else "above"
                n = self._beyond(back, b, close, ev, "the broken level")
                if n >= self.need:
                    if st == REVERSAL:
                        self._from_sequence(t, h, ev, f"the reversal failed: {n} closes back {back} {self._p(b)}: ")
                    else:
                        top, bottom, since = self.origin_box
                        self._set(t, ev, RANGING, NONE, f"FALSE BREAKOUT: {n} closes back {back} the range "
                                  f"{'top' if d == UP else 'bottom'} {self._p(b)}; back inside the range it broke out of "
                                  f"{self._p(bottom)} - {self._p(top)}", custom=(top, bottom, since))
                elif n:
                    note = f"close {self._p(close)} back {back} the broken level {self._p(b)} ({n} of {self.need})"
                elif _dir(h.sequence) == d and fresh:
                    # (a sequence the other way does not end it: only closes back past the broken level do)
                    self._from_sequence(t, h, ev, f"the {st} became established: ")
                elif self.n - self.progress_n >= self.fade:
                    top, bottom = (b, self.extreme) if d == DOWN else (self.extreme, b)
                    self._set(t, ev, RANGING, NONE, f"the {st} {d} stalled: no new {'low' if d == DOWN else 'high'} "
                              f"beyond {self._p(self.extreme)} for {self.fade} candles; a range between its extreme "
                              f"and the broken level: {self._p(bottom)} - {self._p(top)}", custom=(top, bottom, t))
                elif h.sequence == "mixed" and fresh and self.break_time is not None \
                        and h.highs[-1].known_utc > self.break_time and h.lows[-1].known_utc > self.break_time:
                    up, lo = self._hourly_box(h)
                    if lo <= close <= up:
                        self._set(t, ev, RANGING, NONE, f"a new hourly range formed after the {st} "
                                  f"({self._p(lo)} - {self._p(up)}), price inside it")
            elif st == RANGING:
                if h.sequence in ("up", "down") and fresh:
                    self._from_sequence(t, h, ev, "the hourly structure is no longer mixed: ")
                else:
                    if self.custom is not None and self._fresh(h, self.custom[2]):
                        hu, hl = self._hourly_box(h)
                        if hl <= close <= hu:              # the hourly structure has news and price is in its box
                            self.custom = None
                    up, lo = self._box(h)
                    if (up, lo) != (self.upper, self.lower) and self.upper is not None:
                        ev.append({"kind": "range boundaries", "detail": f"{self._p(self.lower)} - {self._p(self.upper)}"
                                                                          f" -> {self._p(lo)} - {self._p(up)}"})
                    na = self._beyond("above", up, close, ev, "the range top")
                    nb = self._beyond("below", lo, close, ev, "the range bottom")
                    if na >= self.need or nb >= self.need:
                        # the range it breaks out of, to go back to on a false breakout
                        self.origin_box = (up, lo, self.custom[2] if self.custom is not None else t)
                    if na >= self.need:
                        self._set(t, ev, EMERGING, UP, f"breakout confirmed: {na} closes above the range top "
                                  f"{self._p(up)} (last {self._p(close)})", boundary=up)
                    elif nb >= self.need:
                        self._set(t, ev, EMERGING, DOWN, f"breakout confirmed: {nb} closes below the range bottom "
                                  f"{self._p(lo)} (last {self._p(close)})", boundary=lo)
                    elif na or nb:
                        note = (f"breakout attempt: close {self._p(close)} {'above the top' if na else 'below the bottom'}"
                                f" {self._p(up if na else lo)} ({na or nb} of {self.need})")
                    else:
                        pos = int((close - lo) / (up - lo) * 100) if up > lo else 50
                        note = f"inside the range {self._p(lo)} - {self._p(up)} ({pos}% of the way up)"
                        if self.notes_analyser and analyser_state == "emerging trend":
                            note += (f"; the analyser's emerging {analyser_direction} call is movement between the "
                                     f"boundaries, toward the {'top' if analyser_direction == UP else 'bottom'}")
            if self.state in (REVERSAL, EMERGING) and self.extreme is None:   # it starts at the breaking candle
                self.extreme = low if self.direction == DOWN else high
            # the boundaries shown for every state
            if self.state == RANGING:
                self.upper, self.lower = self._box(h)
            else:
                self.upper, self.lower = sh, sl
        reason = self.reason + (f" | {note}" if note else "")
        return Step(t, close, self.state, self.direction, self.trend, self.upper, self.lower, self.boundary, reason,
                    self.consolidating, analyser_state, analyser_direction, ev)
