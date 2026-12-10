"""Common chronological execution engine for multi-strategy single-unit books.

Signals from different strategies are merged by their raw firing timestamps,
walked in chronological order, and admitted ONE AT A TIME. Each admitted
signal is managed by its OWN per-strategy management function (so M keeps
its ratchet exit and SEF / CB keep their protect-plus-trail exits).

Signal shape: tuple (sig_ns: int, sig_idx: int, source: str, side: int,
executor: Callable[[ts, bid, ask, sig_idx, side, deadline_ns], Trade | None])

This fixes the bug of merging INDEPENDENTLY-COMPLETED trade lists — in which
each strategy's book was computed in isolation, so a later strategy's trade
could overlap a prior strategy's position in time but still get admitted if
we only de-duplicated by looking at ENTRY timestamps of the merged trade
list. By merging SIGNALS and gating on busy-until, we correctly suppress
subsequent entries while the single position is open, regardless of which
strategy would have fired them.
"""
from __future__ import annotations
from typing import Callable, Any
from dataclasses import dataclass, field


@dataclass
class ExecutedTrade:
    source: str
    trade: Any            # whatever the executor returned (common: Trade dataclass)


def run_common_engine(signals: list, ts, bid, ask, deadline_ns: int) -> list[ExecutedTrade]:
    """Walk signals chronologically; admit one-at-a-time.

    signals: list of (sig_ns, sig_idx, source, side, executor) tuples.
             executor(ts, bid, ask, sig_idx, side, deadline_ns) must return a
             Trade-like object with .entry_ns and .exit_ns, or None.
    Returns a list of ExecutedTrade in admit order.
    """
    out: list[ExecutedTrade] = []
    busy_until = -1
    for (sig_ns, sig_idx, source, side, executor) in sorted(signals,
                                                              key=lambda s: s[0]):
        if sig_ns < busy_until: continue
        tr = executor(ts, bid, ask, sig_idx, side, deadline_ns)
        if tr is None: continue
        out.append(ExecutedTrade(source=source, trade=tr))
        busy_until = int(tr.exit_ns)
    return out


def run_common_engine_tracked(signals: list, ts, bid, ask, deadline_ns: int):
    """Same as run_common_engine but ALSO returns the list of signals that
    were seen but not admitted, with the reason. Each skipped entry is a
    dict {sig_ns, sig_idx, source, side, reason, busy_until_at_sig}."""
    admitted: list[ExecutedTrade] = []
    skipped: list[dict] = []
    busy_until = -1
    for (sig_ns, sig_idx, source, side, executor) in sorted(signals,
                                                              key=lambda s: s[0]):
        if sig_ns < busy_until:
            skipped.append(dict(sig_ns=int(sig_ns), sig_idx=int(sig_idx),
                                  source=source, side=int(side),
                                  reason="busy",
                                  busy_until_at_sig=int(busy_until)))
            continue
        tr = executor(ts, bid, ask, sig_idx, side, deadline_ns)
        if tr is None:
            skipped.append(dict(sig_ns=int(sig_ns), sig_idx=int(sig_idx),
                                  source=source, side=int(side),
                                  reason="executor_none",
                                  busy_until_at_sig=int(busy_until)))
            continue
        admitted.append(ExecutedTrade(source=source, trade=tr))
        busy_until = int(tr.exit_ns)
    return admitted, skipped
