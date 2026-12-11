"""LSR, the local swing reversal (research: trend_focus/scripts/local_swing_reversal_v1_fix.py at b97a1a0, with
exp_F_original_ml.py manage_trade and the I profile 18 / 20 / 10 / 35; owner, 11 December 2026).

Recognition, on the bid (the broker's sell price) of every tick, never on candles:
  * the window is the ticks from the last one at or before 30 minutes ago up to the tick before this one, and it must
    span at least 80 % of the 30 minutes;
  * its highest and lowest bid (the earliest tick on a tie) are at most 15 pips apart (the compression);
  * a SELL when the high was touched within the last 15 minutes and the bid is now at least 4 pips below it; a BUY
    the mirror; when both hold, the side whose extreme was touched more recently (the v1_fix rule);
  * only inside the strategy's entry window (07:00 to 18:00 UK), and not within 30 minutes of the last signal, every
    signal counting, including one not traded because a trade was open (as researched).
The rolling high and low are monotonic queues with the research's earliest-index rule, so each tick costs O(1).

Trade management, on every tick after the entry (side +1 buy, -1 sell; a buy's profit on the bid, a sell's on the ask):
  * not yet protected: closed once the profit is -18 pips or worse (the initial stop);
  * protected once the profit reaches +20 (the broker minimum check of 4 pips, always true here, kept as researched):
    from then on closed once the price comes back to +10 (a buy: the bid at or below entry + 10; a sell: the ask at or
    above entry - 10);
  * the trail, in every state: closed once the bid is 35 pips below the best bid since entry (a buy), or the ask 35
    pips above the lowest bid since entry (a sell: the research measures the ask against the bid's trough);
  * the end of day (18:55 BST, 19:55 GMT) is the trade manager's scheduled close, not here.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import time
from typing import Any

from strategies.tick import NS
from strategies.tick.session import Clock, Seasonal, Windows


@dataclass(frozen=True)
class LSRParams:
    compress_min: Any = 30
    compress_rng_pip: Any = 15
    retreat_pip: Any = 4
    watch_min: Any = 15
    coverage: Any = 0.8                 # the window must span this share of compress_min
    cooldown_s: Any = 1800
    entries_from: Seasonal = Seasonal(time(7), time(7))
    entries_until: Seasonal = Seasonal(time(18), time(18))
    close_at: Seasonal = Seasonal(time(18, 55), time(19, 55))
    init_sl: Any = 18
    protect_at: Any = 20
    protect_lock: Any = 10
    trail_pip: Any = 35
    broker_min_stop: Any = 4

    @classmethod
    def from_settings(cls, s: Any) -> "LSRParams":
        from decimal import Decimal
        x = s.lsr
        d = lambda v: Decimal(str(v))         # noqa: E731
        return cls(compress_min=d(x.compress_minutes), compress_rng_pip=d(x.compress_range_pips),
                   retreat_pip=d(x.retreat_pips), watch_min=d(x.watch_minutes),
                   coverage=d(x.window_coverage_percent) / 100, cooldown_s=d(x.cooldown_seconds),
                   entries_from=Seasonal(x.entries_from_summer, x.entries_from_winter),
                   entries_until=Seasonal(x.entries_until_summer, x.entries_until_winter),
                   close_at=Seasonal(x.close_at_summer, x.close_at_winter),
                   init_sl=d(x.initial_stop_pips), protect_at=d(x.protect_at_pips), protect_lock=d(x.protect_lock_pips),
                   trail_pip=d(x.trail_pips), broker_min_stop=d(x.broker_min_stop_pips))

    def windows(self) -> Windows:
        return Windows(entries_from=self.entries_from, entries_until=self.entries_until, close_at=self.close_at)


@dataclass(frozen=True)
class Signal:
    ts: int                             # the tick's UTC nanoseconds
    side: int                           # +1 buy, -1 sell
    hi: Any
    lo: Any
    ambiguous: bool
    why: str


class LSRDetector:
    """Feed every tick in order: on_tick(ts_ns, bid) -> Signal or None."""

    def __init__(self, p: LSRParams, pip: Any):
        self.p, self.pip = p, pip
        self.T_ns = int(p.compress_min * 60 * NS)
        self.cd_ns = int(p.cooldown_s * NS)
        self.watch_ns = int(p.watch_min * 60 * NS)
        self.R_px = p.compress_rng_pip * pip
        self.K_px = p.retreat_pip * pip
        self.min_span = int(p.coverage * self.T_ns)
        self.windows = p.windows()
        self.clock = Clock()
        self.ts: list[int] = []
        self.bid: list[Any] = []
        self.base = 0                       # absolute index of ts[0]
        self.n = 0                          # ticks seen
        self.k = 0
        self.dmax: deque = deque()
        self.dmin: deque = deque()
        self.last_fire = -10 ** 18

    def _t(self, i: int) -> int:
        return self.ts[i - self.base]

    def _b(self, i: int) -> Any:
        return self.bid[i - self.base]

    def in_window(self, ts: int) -> bool:
        w = self.windows(self.clock.uk_date(ts))
        return w["entries_from"] <= ts < w["entries_until"]

    def cooldown_until(self) -> int | None:
        return None if self.last_fire < 0 else self.last_fire + self.cd_ns

    def on_tick(self, ts: int, bid: Any) -> Signal | None:
        self.ts.append(ts)
        self.bid.append(bid)
        i = self.n
        self.n += 1
        if i == 0:
            return None
        j = i - 1                                   # the window is [k, i-1]
        while self.dmax and self._b(self.dmax[-1]) < self._b(j):
            self.dmax.pop()
        self.dmax.append(j)
        while self.dmin and self._b(self.dmin[-1]) > self._b(j):
            self.dmin.pop()
        self.dmin.append(j)
        cutoff = ts - self.T_ns
        while self.k + 1 <= i - 1 and self._t(self.k + 1) <= cutoff:
            self.k += 1
        while self.dmax[0] < self.k:
            self.dmax.popleft()
        while self.dmin[0] < self.k:
            self.dmin.popleft()
        self._prune()
        if not self.in_window(ts):
            return None
        if ts - self.last_fire < self.cd_ns:
            return None
        if self._t(i - 1) - self._t(self.k) < self.min_span:
            return None
        hi_idx, lo_idx = self.dmax[0], self.dmin[0]
        hi, lo = self._b(hi_idx), self._b(lo_idx)
        if hi - lo > self.R_px:
            return None
        se = (ts - self._t(hi_idx) <= self.watch_ns) and (hi - bid >= self.K_px)
        le = (ts - self._t(lo_idx) <= self.watch_ns) and (bid - lo >= self.K_px)
        if se and le:
            side = -1 if self._t(hi_idx) > self._t(lo_idx) else +1
            amb = True
        elif se:
            side, amb = -1, False
        elif le:
            side, amb = +1, False
        else:
            return None
        self.last_fire = ts
        why = (f"30-minute window high {hi} low {lo} ({(hi - lo) / self.pip} pips); "
               + (f"{(hi - bid) / self.pip} pips back from the high" if side < 0
                  else f"{(bid - lo) / self.pip} pips up from the low")
               + ("; both sides eligible, the more recent extreme decides" if amb else ""))
        return Signal(ts, side, hi, lo, amb, why)

    def _prune(self) -> None:
        keep_from = min(self.k, self.dmax[0], self.dmin[0])
        drop = keep_from - self.base
        if drop > 5000:
            del self.ts[:drop]
            del self.bid[:drop]
            self.base = keep_from


class LSRExit:
    """One LSR trade's exits: on_tick(bid, ask) -> the reason it closes now, or None."""

    def __init__(self, p: LSRParams, pip: Any, side: int, entry_px: Any, entry_bid: Any):
        self.p, self.pip, self.side, self.entry_px = p, pip, side, entry_px
        self.peak = entry_bid
        self.stop_px = entry_px - p.init_sl * pip if side == +1 else entry_px + p.init_sl * pip
        self.protected = False
        self.mfe = 0
        self.mae = 0

    def on_tick(self, bid: Any, ask: Any) -> str | None:
        p, pip, side = self.p, self.pip, self.side
        if side == +1 and bid > self.peak:
            self.peak = bid
        if side == -1 and bid < self.peak:
            self.peak = bid
        pnl = (bid - self.entry_px) / pip if side == +1 else (self.entry_px - ask) / pip
        self.mfe = max(self.mfe, pnl)
        self.mae = min(self.mae, pnl)
        if not self.protected and pnl >= p.protect_at:
            if pnl - p.protect_lock >= p.broker_min_stop:
                self.protected = True
                self.stop_px = (self.entry_px + p.protect_lock * pip if side == +1
                                else self.entry_px - p.protect_lock * pip)
        reason = None
        if not self.protected:
            if pnl <= -p.init_sl:
                reason = "initial_stop"
        else:
            if side == +1 and bid <= self.stop_px:
                reason = "protect_hit"
            elif side == -1 and ask >= self.stop_px:
                reason = "protect_hit"
        if reason is None:
            if side == +1 and (self.peak - bid) / pip >= p.trail_pip:
                reason = "trail_hit"
            elif side == -1 and (ask - self.peak) / pip >= p.trail_pip:
                reason = "trail_hit"
        return reason

    def stop_level(self) -> Any:
        """The level at which these rules close the trade now (a buy: on the bid; a sell: on the ask): the tighter of
        the stop (initial or protected) and the trail. Only ever tightens, so it can be held at the broker."""
        trail = (self.peak - self.p.trail_pip * self.pip) if self.side == +1 else (self.peak + self.p.trail_pip * self.pip)
        return max(self.stop_px, trail) if self.side == +1 else min(self.stop_px, trail)

    def state(self) -> dict:
        return {"protected": self.protected, "peak": str(self.peak), "stop_level": str(self.stop_level()),
                "best_pips": str(self.mfe), "worst_pips": str(self.mae)}


REASONS = {"initial_stop": "LSR initial stop ({init_sl} pips)",
           "protect_hit": "LSR protection: back to +{protect_lock} after +{protect_at}",
           "trail_hit": "LSR trail ({trail_pip} pips from the best price)"}
