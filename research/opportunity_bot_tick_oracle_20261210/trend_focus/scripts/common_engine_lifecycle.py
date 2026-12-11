"""Extended common chronological execution engine with:

  1. Strict single-unit (as before).
  2. Post-exhaustion direction gate: after a trade exits with an
     EXHAUSTION reason ('stall' or 'structure'), block admission of
     any signal in the SAME direction for `exhaustion_cooldown_s` seconds.
     This prevents repeated losing entries in the direction of a dying
     leg.

Signals carry a 'reason-aware executor' — the executor returns a trade
whose `reason` attribute is inspected to classify exits. For integration
with `manage_trade_adaptive`, the AdaptiveTrade dataclass carries `reason`
directly.
"""
from __future__ import annotations
from typing import Callable
from dataclasses import dataclass


EXHAUSTION_REASONS = {"stall", "structure"}
PROTECT_REASONS = {"protect_hit"}
LOSER_REASONS = {"initial_stop"}
WRONG_DIRECTION_REASONS = {"initial_stop"}   # losing trades at init SL — direction likely wrong


@dataclass
class ExecutedTrade:
    source: str
    trade: object
    blocked_by_exhaustion: bool = False


def run_lifecycle_engine(signals: list, ts, bid, ask, deadline_ns: int,
                            exhaustion_cooldown_s: float = 1200.0,
                            wrong_direction_cooldown_s: float = 0.0):
    """Walk signals chronologically; admit one-at-a-time with post-exhaustion
    direction gate.

    signals: list of (sig_ns, sig_idx, source, side, executor) tuples.
    Returns (admitted_list, skipped_list, exhaustion_blocks).

    `admitted_list` has ExecutedTrade entries.
    `skipped_list` has dicts: {sig_ns, sig_idx, source, side, reason, busy_until_at_sig}
    `exhaustion_blocks` has dicts: {sig_ns, source, side, blocked_by_exh_until}
    """
    admitted: list[ExecutedTrade] = []
    skipped: list[dict] = []
    exh_blocks: list[dict] = []
    busy_until = -1
    exh_cd_ns = int(exhaustion_cooldown_s * 1_000_000_000)
    # Per-direction exhaustion cooldown end
    exh_until = {+1: -1, -1: -1}

    for (sig_ns, sig_idx, source, side, executor) in sorted(signals,
                                                              key=lambda s: s[0]):
        if sig_ns < busy_until:
            skipped.append(dict(sig_ns=int(sig_ns), sig_idx=int(sig_idx),
                                  source=source, side=int(side),
                                  reason="busy",
                                  busy_until_at_sig=int(busy_until)))
            continue
        if sig_ns < exh_until[int(side)]:
            exh_blocks.append(dict(sig_ns=int(sig_ns), source=source,
                                     side=int(side),
                                     blocked_by_exh_until=int(exh_until[int(side)])))
            skipped.append(dict(sig_ns=int(sig_ns), sig_idx=int(sig_idx),
                                  source=source, side=int(side),
                                  reason="exhaustion_gate",
                                  busy_until_at_sig=int(exh_until[int(side)])))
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
        reason = getattr(tr, "reason", "")
        if reason in EXHAUSTION_REASONS:
            exh_until[int(side)] = int(tr.exit_ns) + exh_cd_ns
        elif reason in WRONG_DIRECTION_REASONS and wrong_direction_cooldown_s > 0:
            wd_cd_ns = int(wrong_direction_cooldown_s * 1_000_000_000)
            # After losing at init_stop, block SAME-direction signals briefly
            exh_until[int(side)] = max(exh_until[int(side)],
                                         int(tr.exit_ns) + wd_cd_ns)

    return admitted, skipped, exh_blocks
