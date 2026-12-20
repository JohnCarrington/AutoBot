"""The price watcher's latest-swing reference, for the Price Movement Analyser.

A line-for-line port of the FROZEN research watcher (research/movement_recovery/earlier_watch.py, sha256
8b7f9292eeae445721bacd89aed90ad22c0a06dd0c57cdc905114482825d8cd5): earlier_watch.pivots() and the parts of
earlier_watch.Tracker used with reference "pivot" (latest k-bar swing against a direction, formed after a given
moment) and resolution "m5close". The frozen file is not modified and is not imported here (it depends on research
modules); research/movement_recovery/test_pma_parity.py runs both on the same streams and requires identical output.

Preregistered values only: K in (1, 2, 3) (the frozen earlier_watch.K) and the 400-bar look-back of the frozen
Tracker. Validation C (20 Dec, 21 vendor weeks) passed K = 1 at the M5 close on the 5m frame; the hold-time variants
are not used. Tick-level episode openings are not independently validated until validation B (pending).
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

FROZEN_WATCHER_SHA256 = "8b7f9292eeae445721bacd89aed90ad22c0a06dd0c57cdc905114482825d8cd5"
K = (1, 2, 3)            # earlier_watch.K (preregistered)
LOOKBACK_BARS = 400      # earlier_watch.Tracker.reference: pivots(self.bars.b[tf][-400:], ...)


def pivots(bars, k, kind):
    """k-bar fractal pivots (strict both sides), each with its confirmation time (the k-th bar after it closes).
    bars: (start, end, high, low). Identical to earlier_watch.pivots."""
    out = []
    for i in range(k, len(bars) - k):
        v = bars[i][3] if kind == "low" else bars[i][2]
        side = [bars[j][3] if kind == "low" else bars[j][2] for j in range(i - k, i + k + 1) if j != i]
        if all((v < x) if kind == "low" else (v > x) for x in side):
            out.append((bars[i][0], v, bars[i + k][1]))
    return out


class LatestSwingWatch:
    """earlier_watch.Tracker(reference "pivot", k, resolution "m5close") for ONE direction on the 5m bars.

    An episode opens at the first price beyond the latest k-bar swing against `direction` formed after `since`; it is
    held at the first M5 close still beyond; it ends at an M5 close back inside ("m5 close inside") or when the
    reference changes ("superseded"). `bars` is the shared, never-trimmed list of completed 5m bars."""

    def __init__(self, direction: str, since: datetime, bars: list, k: int = 1):
        if direction not in ("up", "down") or k not in K:
            raise ValueError("direction up/down and a preregistered K required")
        self.direction, self.since, self.bars, self.k = direction, since, bars, k
        self.open: dict | None = None
        self.closed: list[dict] = []
        self._cache: tuple | None = None

    def reference(self):
        n = len(self.bars)
        if self._cache is None or self._cache[0] != n:
            kind = "low" if self.direction == "up" else "high"
            ps = [x for x in pivots(self.bars[-LOOKBACK_BARS:], self.k, kind) if x[0] > self.since]
            self._cache = (n, (ps[-1][1], ("k", ps[-1][0])) if ps else (None, None))
        return self._cache[1]

    def _beyond(self, price, ref) -> bool:
        return price < ref if self.direction == "up" else price > ref

    def _end(self, t, how):
        ep, self.open = self.open, None
        ep.update(resolved=t, how=how)
        self.closed.append(ep)

    def observe(self, t: datetime, price: Decimal) -> None:
        ref, rid = self.reference()
        if self.open is not None and (rid is None or self.open["rid"] != rid):
            self._end(t, "superseded")
        if ref is None:
            return
        if self.open is None:
            if self._beyond(price, ref):
                self.open = dict(opened=t, open_price=price, ref=ref, rid=rid, held_at=None)

    def m5_close(self, t: datetime, close: Decimal) -> None:
        if self.open is None:
            return
        ref, rid = self.reference()
        if rid is None or self.open["rid"] != rid:
            self._end(t, "superseded")
        elif not self._beyond(close, ref):
            self._end(t, "m5 close inside")
        elif self.open["held_at"] is None:
            self.open["held_at"], self.open["held_price"] = t, close
