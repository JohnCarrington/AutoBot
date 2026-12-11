"""Momentum (research: strategy_research/scripts/entries_and_exits.py tf_momentum(R=30, K=60, lock=30), run_system,
common.execute and ratchet_trail(30, 10, 20) = "ratchet_30_10_20"; owner, 11 December 2026).

Recognition, on the bid (the broker's sell price) of every tick, never on candles:
  * from the session start (05:00 UK) plus the opening lock (30 minutes: the first entry at 05:30 UK) up to and
    including the end of entries (18:00 UK);
  * not within 60 seconds of the last signal (every signal counts, traded or not; the code's 60 s, which produced the
    reference results; the research comments' "1 s" is wrong);
  * a BUY when the bid is at least 30 pips above the lowest bid of the previous 60 minutes (the ticks from 60 minutes
    ago up to the one before this), else a SELL when it is at least 30 pips below the highest (a BUY wins when both
    hold). The look-back reaches back before the session start.

Trade management, on every tick after the entry (the non-latching ratchet, no initial stop and no take profit):
  * the best and lowest bid since entry, starting at the entry tick's bid;
  * the profit on the bid (a buy) or the ask (a sell); the trail distance is 10 pips while the profit is at least +20,
    otherwise 30, worked out again on every tick (so after +20 to +30 the 30 comes back);
  * closed once the bid is that distance below the best bid (a buy), or the ask that distance above the lowest bid
    (a sell);
  * the end of day (18:00 UK) is the trade manager's scheduled close, not here.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import time
from typing import Any

from strategies.tick import NS
from strategies.tick.session import Clock, Seasonal, Windows


@dataclass(frozen=True)
class MomentumParams:
    R_pip: Any = 30
    K_min: Any = 60
    lock_min: Any = 30
    cooldown_s: Any = 60
    session_start: Seasonal = Seasonal(time(5), time(5))
    entries_until: Seasonal = Seasonal(time(18), time(18))
    close_at: Seasonal = Seasonal(time(18), time(18))
    initial_R: Any = 30
    tight_R: Any = 10
    ratchet_at: Any = 20
    latching: bool = False              # research alternative only (the parity check); production: non-latching

    @classmethod
    def from_settings(cls, s: Any) -> "MomentumParams":
        from decimal import Decimal
        x = s.momentum
        d = lambda v: Decimal(str(v))         # noqa: E731
        return cls(R_pip=d(x.trigger_pips), K_min=d(x.lookback_minutes), lock_min=d(x.opening_lock_minutes),
                   cooldown_s=d(x.signal_cooldown_seconds),
                   session_start=Seasonal(x.session_start_summer, x.session_start_winter),
                   entries_until=Seasonal(x.entries_until_summer, x.entries_until_winter),
                   close_at=Seasonal(x.close_at_summer, x.close_at_winter),
                   initial_R=d(x.initial_trail_pips), tight_R=d(x.tight_trail_pips), ratchet_at=d(x.tighten_at_pips))

    def windows(self) -> Windows:
        return Windows(session_start=self.session_start, entries_until=self.entries_until, close_at=self.close_at)


@dataclass(frozen=True)
class Signal:
    ts: int
    side: int
    low: Any                            # the 60-minute lowest and highest bid
    high: Any
    ambiguous: bool = False
    why: str = ""


class MomentumDetector:
    """Feed every tick in order: on_tick(ts_ns, bid) -> Signal or None."""

    def __init__(self, p: MomentumParams, pip: Any):
        self.p, self.pip = p, pip
        self.k_ns = int(p.K_min * 60 * NS)
        self.lock_ns = int(p.lock_min * 60 * NS)
        self.cd_ns = int(p.cooldown_s * NS)
        self.windows = p.windows()
        self.clock = Clock()
        self.ts: list[int] = []
        self.bid: list[Any] = []
        self.base = 0
        self.n = 0
        self.lo_idx = 0
        self.dmax: deque = deque()
        self.dmin: deque = deque()
        self.last = -10 ** 18

    def _t(self, i: int) -> int:
        return self.ts[i - self.base]

    def _b(self, i: int) -> Any:
        return self.bid[i - self.base]

    def in_window(self, ts: int) -> bool:
        w = self.windows(self.clock.uk_date(ts))
        return w["session_start"] + self.lock_ns <= ts <= w["entries_until"]

    def cooldown_until(self) -> int | None:
        return None if self.last < 0 else self.last + self.cd_ns

    def on_tick(self, ts: int, bid: Any) -> Signal | None:
        self.ts.append(ts)
        self.bid.append(bid)
        i = self.n
        self.n += 1
        if i > 0:                                   # every earlier tick is in the queues (the research's lazy
            j = i - 1                               # push gives the same queues at each evaluation)
            while self.dmax and self._b(self.dmax[-1]) < self._b(j):
                self.dmax.pop()
            self.dmax.append(j)
            while self.dmin and self._b(self.dmin[-1]) > self._b(j):
                self.dmin.pop()
            self.dmin.append(j)
        while self.lo_idx < i and self._t(self.lo_idx) < ts - self.k_ns:     # searchsorted left
            self.lo_idx += 1
        while self.dmax and self.dmax[0] < self.lo_idx:
            self.dmax.popleft()
        while self.dmin and self.dmin[0] < self.lo_idx:
            self.dmin.popleft()
        self._prune()
        if not self.in_window(ts):
            return None
        if ts - self.last < self.cd_ns:
            return None
        if self.lo_idx >= i:
            return None
        mn, mx = self._b(self.dmin[0]), self._b(self.dmax[0])
        if (bid - mn) / self.pip >= self.p.R_pip:
            self.last = ts
            return Signal(ts, +1, mn, mx, False, f"{(bid - mn) / self.pip} pips above the {self.p.K_min}-minute low {mn}")
        if (mx - bid) / self.pip >= self.p.R_pip:
            self.last = ts
            return Signal(ts, -1, mn, mx, False, f"{(mx - bid) / self.pip} pips below the {self.p.K_min}-minute high {mx}")
        return None

    def _prune(self) -> None:
        drop = self.lo_idx - self.base
        if drop > 5000:
            del self.ts[:drop]
            del self.bid[:drop]
            self.base = self.lo_idx


class MomentumExit:
    """One Momentum trade's exits: on_tick(bid, ask) -> "ratchet_trail" when it closes now, or None."""

    def __init__(self, p: MomentumParams, pip: Any, side: int, entry_px: Any, entry_bid: Any):
        self.p, self.pip, self.side, self.entry_px = p, pip, side, entry_px
        self.peak = entry_bid
        self.trough = entry_bid
        self.mfe = 0
        self.mae = 0
        self.latched = False
        self.R = p.initial_R

    def on_tick(self, bid: Any, ask: Any) -> str | None:
        p, pip, side = self.p, self.pip, self.side
        if bid > self.peak:
            self.peak = bid
        if bid < self.trough:
            self.trough = bid
        pnl = (bid - self.entry_px) / pip if side == +1 else (self.entry_px - ask) / pip
        self.mfe = max(self.mfe, pnl)
        self.mae = min(self.mae, pnl)
        if pnl >= p.ratchet_at:
            self.latched = True
        self.R = p.tight_R if (self.latched if p.latching else pnl >= p.ratchet_at) else p.initial_R
        hit = ((self.peak - bid) / pip >= self.R) if side == +1 else ((ask - self.trough) / pip >= self.R)
        return "ratchet_trail" if hit else None

    def stop_level(self) -> Any:
        """The loosest level these rules can close at from here (the 30-pip trail: the tight 10 does not latch, so it
        is never held at the broker). Only ever tightens."""
        return (self.peak - self.p.initial_R * self.pip) if self.side == +1 else (self.trough + self.p.initial_R * self.pip)

    def state(self) -> dict:
        return {"trail_pips": str(self.R), "peak": str(self.peak), "trough": str(self.trough),
                "stop_level": str(self.stop_level()), "best_pips": str(self.mfe), "worst_pips": str(self.mae)}


REASONS = {"ratchet_trail": "Momentum ratchet trail ({R} pips from the best price)"}
