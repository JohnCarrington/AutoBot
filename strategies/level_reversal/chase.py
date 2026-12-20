"""LEVEL_REVERSAL_CHASE_LIMIT_KEPT (owner, 18 December 2026: admission corrections C, specification
admission_corrections_spec_20261218.md; off if left out): the market regime's chase limit is kept for the same level
reversal rejection when the regime changes. "A regime change alone must not authorise a previously rejected, less
favourable entry. Retain eligibility for genuinely new rejection setups."

  1. When a level reversal idea is refused by the regime as "chasing after the rejection" (analyser/regime.py
     Refusal: the band's end it was refused at), the limit is kept with the idea's direction, its level (the
     candidate's "level") and the time of the refused idea.
  2. A later level reversal idea in the same direction at the same level, whose setup's piercing candle started at or
     before that time (the rejection was already under way when it was refused: the same rejection), is refused when
     its entry is at or past the kept limit (at or below it for a sell, at or above it for a buy). An entry short of
     the limit is decided by the regime as it stands, as before.
  3. A setup whose piercing candle starts after the refusal is a new rejection: nothing kept applies to it. No expiry,
     no new number. The kept limits end with the UK day (and with the week, the runner's fresh start).

Kept from the finished-candle step only (the authoritative path, the same in the replay and after a restart: the
runner replays the week); applied on both the finished-candle step and the live check. Ideas only: nothing else
changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from analyser.states import switch_on
from prices.model import UK, plain, uk_short
from strategies.common import BUY, LEVEL_REVERSAL, range_admission

SWITCH = "level_reversal_chase_limit_kept"


@dataclass(frozen=True)
class Kept:
    direction: str
    level: Decimal
    refused_at: datetime            # the refused idea's time
    limit: Decimal
    entry: Decimal                  # the refused entry (for the record)


def _iso(t: str | None) -> datetime | None:
    if not t:
        return None
    return datetime.fromisoformat(t.replace("Z", "+00:00"))


class ChaseLimits:
    def __init__(self, settings: Any):
        self.s = settings
        self.kept: list[Kept] = []

    def on(self) -> bool:
        return switch_on(self.s, SWITCH)

    def _prune(self, t: datetime) -> None:
        day = t.astimezone(UK).date()
        self.kept = [k for k in self.kept if k.refused_at.astimezone(UK).date() == day]

    def note(self, cand: Any, idea: Any, context: Any) -> None:
        """After check() on a FINISHED candle: keep the limit of a level reversal idea the regime refused as chasing."""
        if not self.on() or cand.strategy != LEVEL_REVERSAL or idea.allowed:
            return
        level = cand.context.get("level")
        if level is None:
            return
        at = cand.context.get("executable_price")
        why, _ = range_admission(self.s, cand.strategy, cand.direction, cand.entry_price if at is None else at, context,
                                 level)         # LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE: the own level's band and its limit
        limit = getattr(why, "limit", None)
        if limit is None:
            return
        self._prune(cand.time)
        k = Kept(cand.direction, Decimal(level), cand.time, Decimal(limit), Decimal(cand.entry_price))
        if k not in self.kept:
            self.kept.append(k)

    def apply(self, cand: Any, idea: Any) -> Any:
        """Refuse `idea` (a level reversal) at or past a limit kept for the same rejection; returns the idea."""
        if not self.on() or cand.strategy != LEVEL_REVERSAL or not self.kept:
            return idea
        self._prune(cand.time)
        pierce, level = _iso(cand.context.get("pierce_utc")), cand.context.get("level")
        if pierce is None or level is None:
            return idea
        price = Decimal(cand.entry_price)
        for k in self.kept:
            if k.direction != cand.direction or k.level != Decimal(level) or pierce > k.refused_at:
                continue
            past = price >= k.limit if cand.direction == BUY else price <= k.limit
            if not past:
                continue
            why = (f"the same rejection of {plain(k.level)} was refused at {uk_short(k.refused_at)} as chasing (entry "
                   f"{plain(k.entry)}, limit {plain(k.limit)}): the entry {plain(price)} is at or "
                   f"{'above' if cand.direction == BUY else 'below'} that limit; a regime change does not authorise "
                   f"a less favourable entry (LEVEL_REVERSAL_CHASE_LIMIT_KEPT)")
            idea.allowed = False
            idea.blocked_by = "; ".join(x for x in (idea.blocked_by, why) if x)
            return idea
        return idea
