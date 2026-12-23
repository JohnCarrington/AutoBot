"""Level reversal (design 3.6, owner, 8 November 2026), written for a sell; a buy is the mirror image.
Its ideas are the triggers of the strategies' own rejection watcher (rejection/watch.py,
design_only=True, the same setups as the Bollinger bounce, design 3.3), kept only when:

  0. LEVEL_REVERSAL_SIDE_CHECK (off if left out; owner, 20 December 2026: "Restore the previously approved
     approach-direction check from commit 51e1960"): price came into the level from the right side (the side
     check; owner's rule from October, built 16 November 2026): a level counts for a sell only if the piercing
     candle opened at or below it (price rising into it), for a buy only if it opened at or above it (price
     falling into it). A candle opening exactly on the level counts both ways (owner, 16 November 2026). This is
     the shared watcher's own side check, which design_only switches off; it is done here so the range trade,
     which shares that watcher, is not changed;
  1. the setup reached one of the levels in level_reversal.level_types: S2, R2 and round numbers,
     the round numbers only on a multiple of level_reversal.round_numbers_every_pips (100: the 00s,
     not the 50s);
  2. the furthest price went past that level, from the piercing candle to the confirmation candle,
     is no more than that kind of level's allowance: level_reversal.allowance_pips_r2 (12),
     allowance_pips_s2 (12), allowance_pips_round_number (5) (owner, 8 November 2026). It may also
     have stopped short of the level
     (by up to rejection.near_level_within_pips, as the rejection part allows);
  3. entry when price breaks past the confirmation candle (the watcher's trigger: at the confirmation
     candle's low for a sell, or at the candle's open if it opened past it).

The stop is level_reversal.stop_beyond_furthest_pips (6) beyond that furthest point (the candidate's
context: "furthest", "stop_price"); the take profit level_reversal.take_profit_pips (20). The other
rules (states, no direction rule, hours, news, the 20:30 close, no level close) are the shared checks
in strategies/common.py.

Choices the owner's rules do not make (the simplest, as in the research of 8 November 2026):
  * the piercing candle is the setup's last one (a pierce again starts the count again, rejection/watch.py);
  * if several of these levels were reached, the first that passes rule 2 is the level (S2 and R2 before
    round numbers);
  * several setups triggering on the same candle and direction give one idea.
Sell (bid) prices, as the chart. Ideas only.
"""

from __future__ import annotations

from collections import deque
from decimal import Decimal
from typing import Any

from prices.model import Candle, plain, uk_short
from strategies.common import BUY, LEVEL_REVERSAL, SELL, Candidate

ROUND_NUMBER = "round_number"
STP_ZONE = "stp_zone"       # stp/levels.py: a live STP zone's level, only while STP_AUTHORISES_ENTRIES is on (OD-28)
KEEP_CANDLES = 300          # more than any setup lasts (pierce, reversal and confirmation within a few candles)


class LevelReversal:
    def __init__(self, settings: Any, zones_only: bool = False):
        """zones_only (LEVEL_REVERSAL_PLANNER_ZONES; owner, 23 December 2026): a second reader of the same rules whose
        only levels are the live STP zones' (stp_zone); the first one's setups are unchanged."""
        self.zones_only = zones_only
        self.s = settings
        self.lr = settings.level_reversal
        self.side = settings.chart.price
        self.ppp = Decimal(settings.market.points_per_pip)
        self.candles: deque = deque(maxlen=KEEP_CANDLES)
        self.stp = bool(getattr(getattr(settings, "switches", None), "stp_authorises_entries", False))
        self.near = Decimal(settings.rejection.near_level_within_pips) * self.ppp
        self.side_check = bool(getattr(getattr(settings, "switches", None), "level_reversal_side_check", False))

    def _o(self, c): return getattr(c, f"{self.side}_open")

    def _h(self, c): return getattr(c, f"{self.side}_high")
    def _l(self, c): return getattr(c, f"{self.side}_low")

    def kind(self, what: str, price: Decimal) -> str | None:
        """The level's name if it is one this strategy trades, else None. A live STP zone's level counts while
        STP_AUTHORISES_ENTRIES is on (OD-28: alongside level_reversal.level_types, which are unchanged)."""
        if what == STP_ZONE:
            return f"STP zone level {plain(price)}" if self.stp or self.zones_only else None
        if self.zones_only:
            return None
        if what not in self.lr.level_types:
            return None
        if what == ROUND_NUMBER:
            pips = price / self.ppp
            if pips % self.lr.round_numbers_every_pips != 0:
                return None
            return f"round number {plain(price)}"
        return f"{what} {plain(price)}"

    def allowance(self, what: str) -> int:
        """How far past a level of this type price may go, in pips (design 3.6 rule 2)."""
        return getattr(self.lr, f"allowance_pips_{what.lower()}")

    def on_candle(self, c: Candle, watcher: Any, events: list) -> list[Candidate]:
        """Give it every finished candle, after the watcher has seen it, with the watcher's new events."""
        self.candles.append(c)
        out: list[Candidate] = []
        seen = set()
        for e in events:
            if e.version != "bounce" or e.kind != "trigger" or (e.time, e.direction) in seen:
                continue
            cand = self._candidate(watcher, e)
            if cand is not None:
                seen.add((e.time, e.direction))
                out.append(cand)
        return out

    def _candidate(self, watcher: Any, e: Any) -> Candidate | None:
        st = watcher.setups[e.setup - 1]
        if st.confirmation is None:
            return None
        sell = e.direction == SELL
        span = [c for c in self.candles if st.pierce.start <= c.start <= st.confirmation.start]
        if not span:
            return None
        furthest = max(self._h(c) for c in span) if sell else min(self._l(c) for c in span)
        order = sorted(st.pierced, key=lambda p: (p["what"] == ROUND_NUMBER, p["what"] == STP_ZONE))  # S2 and R2 first
        opened = self._o(st.pierce)
        for p in order:
            name = self.kind(p["what"], p["price"])
            if name is None:
                continue
            if self.side_check and ((opened > p["price"]) if sell else (opened < p["price"])):
                continue                                                            # rule 0: the wrong side
            past = (furthest - p["price"]) if sell else (p["price"] - furthest)
            if p["what"] == STP_ZONE:
                # OD-27: up to the STP zone's far edge (its high for a sell, its low for a buy) plus
                # rejection.near_level_within_pips; no new number
                zone_low, zone_high = p["zone"]
                far = zone_high if sell else zone_low
                limit = ((far - p["price"]) if sell else (p["price"] - far)) + self.near
                allowance = plain((limit / self.ppp).quantize(Decimal("0.1")))
                if past > limit:
                    continue
            else:
                allowance = self.allowance(p["what"])
                if past > Decimal(allowance) * self.ppp:
                    continue
            beyond = Decimal(self.lr.stop_beyond_furthest_pips) * self.ppp
            stop = furthest + beyond if sell else furthest - beyond
            word = "above" if sell else "below"
            steps = [x.describe() for x in watcher.events if x.setup == e.setup and x.kind != "ignored"]
            if self.side_check:
                side = ("on the level" if opened == p["price"] else
                        f"{'below' if sell else 'above'} it: price {'rose' if sell else 'fell'} into it")
                steps.append(f"{name}: the piercing candle opened at {plain(opened)}, {side}")
            steps.append(f"{name}: furthest {'high' if sell else 'low'} {plain(furthest)} from "
                         f"{uk_short(st.pierce.start)} to {uk_short(st.confirmation.start)[-9:]}, "
                         f"{plain((past / self.ppp).quantize(Decimal('0.1')))} pips past the level "
                         f"(allowance {allowance})")
            steps.append(f"stop {plain(stop)}: {self.lr.stop_beyond_furthest_pips} pips {word} the furthest point; "
                         f"take profit {self.lr.take_profit_pips} pips")
            return Candidate(LEVEL_REVERSAL, SELL if sell else BUY, e.time, e.price, steps,
                             context={"level": p["price"], "level_name": name, "furthest": furthest,
                                      "past_level_pips": past / self.ppp, "stop_price": stop,
                                      # the setup's piercing candle (LEVEL_REVERSAL_CHASE_LIMIT_KEPT: which rejection)
                                      "pierce_utc": st.pierce.start.strftime("%Y-%m-%dT%H:%M:%SZ")}
                             | ({"rejection_candle": st.pierce.start.strftime("%Y-%m-%dT%H:%M:%SZ")} if self.stp else {}))
        return None
