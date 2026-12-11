"""The research's conventions around the production tick strategies, for the parity proof and for checking logged
broker ticks offline. Never used by live trading (live, the entry is a market order sent on the signal tick and the
exits close at market on the trigger tick; the order sender and the trade manager do that).

Research conventions (strategy_research/scripts/common.py and exp_F_original_ml.py, reproduced exactly):
  * the entry is the tick 2 after the signal (DELAY), a buy at its ask, a sell at its bid; refused at or after the
    strategy's close; the exit rules run from the tick after the entry;
  * a rule's exit is the tick 2 after the trigger, a buy at its bid, a sell at its ask; 0.3 pips slippage per trade;
  * the end of day: LSR at the last tick before its close, Momentum at the first tick at or after it (as researched);
  * one trade at a time per strategy: a signal before the open trade's exit tick is dropped (the busy rule).
Everything else (recognition, the stops, the protection, the trails, the ratchet, the hours) is the production code.
"""

from __future__ import annotations

from typing import Any

from strategies.tick import LSR, MOMENTUM
from strategies.tick.lsr import LSRDetector, LSRExit, LSRParams
from strategies.tick.momentum import MomentumDetector, MomentumExit, MomentumParams

DELAY = 2
SLIP = 0.3


def _searchsorted_left(ts: list[int], x: int) -> int:
    lo, hi = 0, len(ts)
    while lo < hi:
        mid = (lo + hi) // 2
        if ts[mid] < x:
            lo = mid + 1
        else:
            hi = mid
    return lo


def _pips(side: int, entry: Any, px: Any, pip: Any, slip: Any) -> float:
    return round(((px - entry) / pip if side == +1 else (entry - px) / pip) - slip, 2)


def _row(strategy, side, ts, si, e, x, entry, px, pip, slip, reason, ex, trigger=None) -> dict:
    return dict(strategy=strategy, side=side, sig_ns=ts[si], entry_ns=ts[e], exit_ns=ts[x], entry_px=entry, exit_px=px,
                pips=_pips(side, entry, px, pip, slip), reason=reason, mfe=ex.mfe, mae=ex.mae,
                trigger_ns=None if trigger is None else ts[trigger])


def lsr_trade(p: LSRParams, pip: Any, ts, bid, ask, si: int, side: int, deadline: int, slip=SLIP, delay=DELAY):
    n = len(ts)
    if si + delay >= n:
        return None
    e = si + delay
    if ts[e] >= deadline:
        return None
    entry = ask[e] if side == +1 else bid[e]
    ex = LSRExit(p, pip, side, entry, bid[e])
    for i in range(e + 1, n):
        if ts[i] >= deadline:
            x = i - 1
            return _row(LSR, side, ts, si, e, x, entry, bid[x] if side == +1 else ask[x], pip, slip, "deadline", ex)
        r = ex.on_tick(bid[i], ask[i])
        if r is not None:
            x = min(i + delay, n - 1)
            return _row(LSR, side, ts, si, e, x, entry, bid[x] if side == +1 else ask[x], pip, slip, r, ex, i)
    x = n - 1
    return _row(LSR, side, ts, si, e, x, entry, bid[x] if side == +1 else ask[x], pip, slip, "end-of-ticks", ex)


def momentum_trade(p: MomentumParams, pip: Any, ts, bid, ask, si: int, side: int, deadline: int, slip=SLIP,
                   delay=DELAY):
    n = len(ts)
    e = si + delay
    if e >= n or ts[e] >= deadline:
        return None
    last = min(_searchsorted_left(ts, deadline), n - 1)
    if last <= e:
        return None
    entry = ask[e] if side == +1 else bid[e]
    ex = MomentumExit(p, pip, side, entry, bid[e])
    for i in range(e + 1, last + 1):
        if ts[i] >= deadline:
            break
        if ex.on_tick(bid[i], ask[i]) is not None:
            x = min(i + delay, n - 1)
            return _row(MOMENTUM, side, ts, si, e, x, entry, bid[x] if side == +1 else ask[x], pip, slip,
                        "ratchet_trail", ex, i)
    x = last
    return _row(MOMENTUM, side, ts, si, e, x, entry, bid[x] if side == +1 else ask[x], pip, slip, "window-end", ex)


def run_day(ts: list[int], bid: list, ask: list, pip: Any, lsr: LSRParams | None = None,
            momentum: MomentumParams | None = None, slip=SLIP) -> tuple[list[dict], dict]:
    """One day's ticks (in order) through fresh detectors (the research runs each day on its own): the trades of each
    strategy given, and the raw signal counts."""
    trades: list[dict] = []
    counts = {}
    for name, params, Det, trade in ((LSR, lsr, LSRDetector, lsr_trade), (MOMENTUM, momentum, MomentumDetector,
                                                                          momentum_trade)):
        if params is None:
            continue
        det = Det(params, pip)
        sigs = []
        for k in range(len(ts)):
            s = det.on_tick(ts[k], bid[k])
            if s is not None:
                sigs.append((k, s))
        counts[name] = len(sigs)
        busy = -1
        for k, s in sigs:
            if ts[k] < busy:
                continue
            deadline = det.windows(det.clock.uk_date(ts[k]))["close_at"]
            tr = trade(params, pip, ts, bid, ask, k, s.side, deadline, slip)
            if tr is None:
                continue
            tr["ambiguous"] = s.ambiguous
            trades.append(tr)
            busy = tr["exit_ns"]
    return trades, counts
