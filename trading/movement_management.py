"""Open positions managed by the movement they were opened for (specification v1.15 section 6), beside their own stops,
targets and native exits. Every close goes through the trade manager's close_now: only IG's confirmation closes a trade, and
a refused close is tried again after orders.close_retry_seconds.

  EMA pullback  the direct model's rules (section 6: "apply to E1/E2 as originally specified"), the same code as the direct
                price movement's own (strategies/direct_movement.py Position): failed passage, protected 5-minute swing, the
                hourly range's destination.
  slow grind    policy P4, premise_failed() below. STP structural, the range trade, the bounce and the level reversal have
                their own invalidation exits (their plan; Market Context M-4), so P4 does not touch them.

An opposite EMA21 crossing, weakening momentum, consolidation or a loss closes nothing here."""
from __future__ import annotations

from decimal import Decimal as D
from typing import Any

from strategies.common import EMA_PULLBACK, SLOW_GRIND
from strategies.direct_movement import DOWN, UP, Context, Position, sign

P4_STRATEGIES = (SLOW_GRIND,)


def premise_failed(life: Any, strategy: str, direction: str, opened_at: Any) -> str | None:
    """P4 (section 10.3; the owner's approval is asked for): the 5-minute movement the trade joined was invalidated by the
    structure's own rule (its protected swing broken) after the trade opened, and the strategy has no exit for that."""
    if strategy not in P4_STRATEGIES:
        return None
    s = life.stops.get(direction)
    if s is None or s.kind != "failed movement" or s.at <= opened_at:
        return None
    return f"the movement the trade joined has failed: {s.why}"


def saved(p: Position, pending: str | None) -> dict:
    return {"attempts": {k: [str(v[0]), str(v[1])] for k, v in p.attempts.items()}, "cleared": sorted(p.cleared),
            "protected": None if p.protected is None else str(p.protected),
            "destination": None if p.destination is None else str(p.destination), "pending_close": pending}


def restored(p: Position, state: dict) -> str | None:
    p.attempts = {k: (D(v[0]), D(v[1])) for k, v in state.get("attempts", {}).items()}
    p.cleared = set(state.get("cleared", ()))
    p.protected = None if state.get("protected") is None else D(state["protected"])
    p.destination = None if state.get("destination") is None else D(state["destination"])
    return state.get("pending_close")


class MovementManagement:
    """Fed by trading/direct_movement.py, which holds the levels, the EMA200 and the shared structure."""

    def __init__(self, engine: Any):
        self.e = engine
        self.held: dict = {}                                # reference -> Position (EMA pullback)
        self.pending: dict = {}                             # reference -> why it must close

    def _open(self, strategies: tuple) -> list:
        return [t for t in self.e.manager.trades.values() if t.open and t.strategy in strategies]

    def _sync(self, bid: D, shared: dict) -> list:
        now = self._open((EMA_PULLBACK,))
        for ref in set(self.held) - {t.reference for t in now}:
            self.held.pop(ref)
        for t in now:
            if t.reference in self.held:
                continue
            d = UP if t.direction == "buy" else DOWN
            p = Position(d, t.fill, t.stop_level if t.stop_level is not None else t.fill, None, t.fill)
            if t.direct_state:
                why = restored(p, t.direct_state)
                if why:
                    self.pending[t.reference] = why
            else:
                p.destination = Context.read(shared).destination(d, bid)
            self.held[t.reference] = p
        return now

    def candle(self, c: Any, levels: dict, ema200: D | None, ppp: D) -> None:
        """One finished 5-minute candle, with the levels in effect while it formed."""
        shared = getattr(self.e, "authority", None)
        for ref, p in self.held.items():
            why, failed = p.finished(c, levels, ema200, ppp)
            if why:
                self.pending[ref] = why
            if failed and shared is not None:
                shared.trade_failed(c.end, *failed)

    def structure(self) -> None:
        """After the shared assessment has taken the candle: P4."""
        life = getattr(getattr(self.e, "authority", None), "life", None)
        if life is None:
            return
        from trade_manager.strategy_policy import revised
        for t in self._open(P4_STRATEGIES):
            if revised(t):
                continue
            why = premise_failed(life, t.strategy, UP if t.direction == "buy" else DOWN, t.opened_at)
            if why:
                self.pending.setdefault(t.reference, why)

    def tick(self, tick: Any, previous: D | None, levels: dict, ema200: D | None, ppp: D, shared: dict, *, observe: bool) -> None:
        for t in self._sync(tick.sell, shared):
            p = self.held[t.reference]
            if p.destination is not None and sign(p.direction) * (tick.sell - p.destination) >= 0:
                self.pending.setdefault(t.reference, "hourly range destination reached")
            if observe:
                p.observe(tick.sell, previous, levels, ema200, ppp)
            p.follow(Context.read(shared))
            t.direct_state = saved(p, self.pending.get(t.reference))
        for ref, why in list(self.pending.items()):
            t = self.e.manager.trades.get(ref)
            if t is None or not t.open:
                self.pending.pop(ref)
            elif t.retry_close_at is None or self.e.now() >= t.retry_close_at:
                self.e.manager.close_now(ref, tick.sell if t.direction == "buy" else tick.buy, why, tick.time)
                self.e._after_bars()
