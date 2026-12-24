"""The trading models of the portfolio profiles (multi-currency specification section 6; policy P: proposed, replay only).

LONG   an hourly-structure campaign: opened on a signal event, held through corrections, ended by its own structure.
INTRADAY  the native EMA pullback and slow grind triggers, taken only inside a confirmed movement.
Both only propose and manage. Whether an order may go out is trading/portfolio.py's one decision, and only the order sender
opens or closes anything. Every signal lives for one decision: refused or not, it is used up."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Any

from market_structure.pair_assessment import (DOWN, FAILED, OTHER, SIGN, UP, Level, PairAssessment, Snapshot)
from strategies.common import INTRADAY_EMA, INTRADAY_SG, LONG, PORTFOLIO_STRATEGIES  # noqa: F401

NATIVE = {"ema pullback": INTRADAY_EMA, "slow grind": INTRADAY_SG}
SLOW, CONTINUATION, EARLY = "slow direction confirmed", "continuation", "early turn"
BUY, SELL = "buy", "sell"
SIDE = {UP: BUY, DOWN: SELL}
TENTH = Decimal("0.1")
HOLD, CLOSE, AMEND = "HOLD", "CLOSE", "AMEND_PROTECTION"


@dataclass(frozen=True)
class Signal:
    id: str
    pair: str
    strategy: str
    direction: str                              # up / down
    kind: str
    at: datetime
    snapshot: Snapshot
    movement_id: str | None
    reference: Decimal | None = None            # the trigger's price, for the slippage check
    evidence: tuple = ()


@dataclass(frozen=True)
class Proposal:
    id: str
    signal: Signal
    side: str
    protection: Level                           # what governs the trade
    stop: Decimal                               # at the price that closes it: a buy's on the bid, a sell's on the offer
    target_pips: Decimal | None
    lock: tuple | None                          # (at pips, stop to pips): the native profit lock
    horizon: str
    expires: datetime | None = None


@dataclass
class Position:
    """One owned position. It changes only when the broker has confirmed (portfolio_runtime.py)."""
    key: str
    pair: str
    strategy: str
    direction: str
    kind: str
    movement_id: str | None
    entry: Decimal
    opened: datetime
    size: Decimal                               # GBP a pip
    first_stop: Decimal
    stop: Decimal
    protection: Level
    premise: dict = field(default_factory=dict)
    target: Decimal | None = None
    lock: tuple | None = None
    early: bool = False                         # opened on the early turn, and the H1 direction has not followed yet
    state: str = "OPEN"
    deal: str = ""
    closing: str = ""                           # a close asked for and not yet confirmed, with its reason
    movement_exit: bool = False

    @property
    def sign(self) -> int:
        return SIGN[self.direction]


# ---- the long campaign's signals --------------------------------------------------------------------------------------------


class LongSignals:
    """Signal events of one pair, one finished hourly candle at a time."""

    def __init__(self, profile: Any):
        self.c = profile.campaign
        self.adverse = False                    # a finished hourly close against the direction since the last signal
        self.edge: Decimal | None = None
        self.edge_dir: str | None = None
        self.prev: Decimal | None = None
        self.was_backed: dict = {}              # strength route: the currencies backed it at the first close too
        self.first_backed = False

    def hour(self, a: PairAssessment, snap: Snapshot, backed: dict | None = None) -> list[Signal]:
        """The signals of the hourly candle just taken by `a`. `backed`: direction -> whether the currency strength backs it
        now (the strength route), or None."""
        b, d = snap.last_hour, snap.h1_slow
        prev, self.prev = self.prev, b.close
        out: list[Signal] = []
        turned = any(e["kind"] == "slow_confirmed" for e in a.events)
        if d is None:
            return out
        if turned:
            self.adverse, self.edge, self.edge_dir = False, None, None
            m = a.move
            out.append(self._signal(snap, d, SLOW, m.id, (f"H1 direction {d} confirmed by two closes",)))
        else:
            got = self._continuation(snap, d, b, prev)
            if got:
                out.append(self._signal(snap, d, CONTINUATION, a.move.id if a.move else None, got))
            early = self._early(a, snap, backed)
            if early:
                out.append(early)
        self.was_backed = dict(backed or {})
        return out

    def _continuation(self, snap: Snapshot, d: str, b: Any, prev: Decimal | None) -> tuple | None:
        s, top = SIGN[d], snap.channel_high if d == UP else snap.channel_low
        if self.edge is not None and self.edge_dir == d and s * (b.close - self.edge) > 0:
            edge, self.edge, self.adverse = self.edge, None, False
            return (f"two hourly closes beyond the 24-hour channel edge {edge} after a pullback",)
        self.edge = None
        if self.adverse and top is not None and s * (b.close - top) > 0:
            self.edge, self.edge_dir = top, d
        if prev is not None and s * (b.close - prev) < 0:
            self.adverse = True
        return None

    def _early(self, a: PairAssessment, snap: Snapshot, backed: dict | None) -> Signal | None:
        route = self.c.early_route
        if route == "off":
            return None
        for e in a.events:
            if e["kind"] != "early_reversal" or e["cross"] is not (route == "usd"):
                continue
            d = e["direction"]
            if route == "strength" and not ((backed or {}).get(d) and self.was_backed.get(d)):
                continue
            why = ("EUR/USD and USD/JPY agree at both closes",) if route == "usd" else ("the currency strength backs it at both closes",)
            # the same turn may already have a movement of its own; with the dollar comparison it can start later than without
            m = a.probe if a.probe is not None and a.probe.direction == d else None
            return self._signal(snap, d, EARLY, m.id if m else f"{snap.pair}:1h:{d}:early@{snap.as_of:%Y%m%dT%H%M}", why)
        return None

    def _signal(self, snap: Snapshot, d: str, kind: str, mid: str | None, why: tuple) -> Signal:
        return Signal(f"{snap.pair}|{LONG}|{kind}|{d}|{snap.last_hour.end:%Y%m%dT%H%M}", snap.pair, LONG, d, kind, snap.last_hour.end, snap,
                      mid, snap.last_hour.close, why)


def parents(snap: Snapshot, d: str) -> list[str]:
    """Section 5.2 for a new campaign: Daily and 4-hour confirmed the same way, Weekly not confirmed the other way."""
    out = []
    if not snap.data_ready:
        out.append("NOT_READY: " + "; ".join(snap.reasons))
    if snap.weekly == OTHER[d]:
        out.append(f"WEEKLY_OPPOSED: Weekly is {snap.weekly}")
    if snap.daily != d:
        out.append(f"DAILY_NOT_CONFIRMED: Daily is {snap.daily or 'missing'}")
    if snap.h4 != d:
        out.append(f"H4_NOT_CONFIRMED: the 4-hour direction is {snap.h4 or 'missing'}")
    return out


def locked(a: PairAssessment, sig: Signal) -> str | None:
    """After a failure: only a new movement, or closes beyond the failed furthest price, open this way again (section 6.1)."""
    f = a.last_failed.get(sig.direction)
    if f is None or f.state != FAILED or f.failed_extreme is None:
        return None
    if sig.kind == SLOW or (sig.movement_id is not None and sig.movement_id != f.id and sig.kind == EARLY):
        return None
    if SIGN[sig.direction] * (sig.reference - f.failed_extreme) > 0:
        return None
    return f"FAILED_MOVEMENT: {f.why}; no two closes beyond {f.failed_extreme} yet"


def outward(price: Decimal, d: str) -> Decimal:
    """To the broker's tenth of a point, away from the trade."""
    return price.quantize(TENTH, ROUND_FLOOR if d == UP else ROUND_CEILING)


def executable(level: Level, d: str, buffer: Decimal, spread: Decimal) -> Decimal:
    """A structural level (the chart's bid) as a stop at the price that closes the trade, one buffer beyond it."""
    return outward(level.price - buffer, UP) if d == UP else outward(level.price + spread + buffer, DOWN)


def propose_long(profile: Any, a: PairAssessment, sig: Signal, bid: Decimal, offer: Decimal) -> tuple[Proposal | None, list[str]]:
    """The campaign's order on this quote, or every reason there is none."""
    d, c = sig.direction, profile.campaign
    snap = sig.snapshot
    why = parents(snap, d)
    if c.cross_all and not (snap.cross == snap.cross_before == d):
        why.append(f"CROSS: the US dollar pairs say {snap.cross_before} then {snap.cross}")
    lock = locked(a, sig)
    if lock:
        why.append(lock)
    m = a.probe if sig.kind == EARLY and a.probe is not None else a.move
    near = [p for p in (a.protections(m) if m is not None and m.direction == d else []) if SIGN[d] * (bid - p.price) > 0]
    prot = near[-1] if near else a.h4_protection(d)
    if prot is None or SIGN[d] * (bid - prot.price) <= 0:
        return None, why + ["NO_PROTECTION: no confirmed hourly or 4-hour protected level on the trade's losing side"]
    entry = offer if d == UP else bid
    stop = executable(prot, d, c.protection_buffer_pips * a.ppp, offer - bid)
    dist = SIGN[d] * (entry - stop)
    room = a.obstacle(d, entry)
    if room is not None:
        rr = abs(room[1] - entry) / dist
        if rr < c.known_room_min_rr:
            why.append(f"ROOM: {abs(room[1] - entry) / a.ppp:.1f} pips to {room[0]} is {rr:.2f} of the {dist / a.ppp:.1f}-pip stop")
    if why:
        return None, why
    return Proposal(sig.id, sig, SIDE[d], prot, stop, None, None, "campaign"), []


# ---- the intraday models ---------------------------------------------------------------------------------------------------------


def confirmed_hourly() -> tuple:
    """The hourly classifier's own confirmed states: an emerging trend or a developing reversal is not one."""
    from market_structure.htf import CORRECTION, EST_DOWN, EST_UP
    return EST_UP, EST_DOWN, CORRECTION


def confirmed(snap: Snapshot, d: str, hourly_states: tuple) -> list[str]:
    """Section 6.2: a confirmed H1 movement this way, a 5-minute leg this way that nothing has stopped, Daily and 4-hour not
    the other way. An emerging movement or an early break is not enough."""
    out = []
    if not snap.data_ready:
        out.append("NOT_READY: " + "; ".join(snap.reasons))
    if snap.hourly_state not in hourly_states or snap.hourly_direction != d:
        out.append(f"H1_NOT_CONFIRMED: the hourly structure is {snap.hourly_state or 'missing'}"
                   + (f" ({snap.hourly_direction})" if snap.hourly_direction else ""))
    f = snap.m5
    if f is None or f.direction != d or f.invalidated:
        out.append("M5_NOT_CONFIRMED: no 5-minute movement this way")
    elif snap.m5_refused.get(d):
        out.append(f"M5_STOPPED: {snap.m5_refused[d]}")
    for name, x in (("Daily", snap.daily), ("4-hour", snap.h4)):
        if x == OTHER[d]:
            out.append(f"PARENT_OPPOSED: {name} is {x}")
    return out


def propose_intraday(profile: Any, a: PairAssessment, sig: Signal, bid: Decimal, offer: Decimal, *, stop_pips: Decimal,
                     target_pips: Decimal, lock: tuple | None, hourly_states: tuple, strength: bool | None = None) -> tuple[Proposal | None, list[str]]:
    d, i, snap = sig.direction, profile.intraday, sig.snapshot
    why = confirmed(snap, d, hourly_states) if i.confirmed_movement_only else []
    if i.h1_strength and strength is not True:
        why.append("H1_STRENGTH: the currencies' last six hours do not back it" if strength is False else "H1_STRENGTH: unknown")
    entry = offer if d == UP else bid
    stop = entry - SIGN[d] * stop_pips * a.ppp
    room = a.obstacle(d, entry)
    if i.confirmed_movement_only and room is not None and abs(room[1] - entry) / (stop_pips * a.ppp) < i.known_room_min_rr:
        why.append(f"ROOM: {abs(room[1] - entry) / a.ppp:.1f} pips to {room[0]} is less than {i.known_room_min_rr} of the {stop_pips}-pip stop")
    prot = Level(stop, "fixed", None, sig.at, f"native {stop_pips}-pip stop")
    if i.movement_exit:
        p = snap.m5.protected if snap.m5 is not None else None
        if p is None or SIGN[d] * (bid - p) <= 0:
            why.append("NO_PROTECTION: no valid 5-minute protected level")
        else:
            prot = Level(p, "5m", None, snap.m5.at, f"5m protected {p}")
    if why:
        return None, why
    return Proposal(sig.id, sig, SIDE[d], prot, stop, None if i.movement_exit else target_pips, None if i.movement_exit else lock, "intraday"), []


# ---- management --------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Action:
    kind: str                                   # HOLD, CLOSE, AMEND_PROTECTION
    why: str
    code: str = ""
    level: Level | None = None                  # the new protection
    stop: Decimal | None = None
    failed: bool = False                        # the movement itself failed, not only this trade


def manage_long(profile: Any, a: PairAssessment, p: Position, snap: Snapshot, spread: Decimal) -> Action:
    """After a finished hourly candle. A loss, a gain, a weaker currency, a first resistance or a new day closes nothing."""
    d, s, b = p.direction, p.sign, snap.last_hour
    if p.protection.scale == "1h" and s * (b.close - p.protection.price) < 0:
        return Action(CLOSE, f"hourly close {b.close} beyond the protected {p.protection.price}", "STRUCTURE_H1", failed=True)
    if p.protection.scale == "4h" and a.h4_end == b.end and s * (b.close - p.protection.price) < 0:
        return Action(CLOSE, f"4-hour close {b.close} beyond the protected {p.protection.price}", "STRUCTURE_H4", failed=True)
    if snap.h4 == OTHER[d]:
        return Action(CLOSE, f"the 4-hour direction is confirmed {snap.h4}", "H4_OPPOSITE", failed=True)
    if p.early and snap.h1_slow != d:
        held = snap.h1_early_cross if profile.campaign.early_route == "usd" else snap.h1_early
        if held != d:
            return Action(CLOSE, "the early turn was invalidated before the H1 direction followed", "EARLY_INVALIDATED", failed=True)
    m = a.move if a.move is not None and a.move.direction == d else a.probe if a.probe is not None and a.probe.direction == d else None
    if m is not None:
        near = [x for x in a.protections(m) if s * (b.close - x.price) > 0]
        if near:
            new = near[-1]
            stop = executable(new, d, profile.campaign.protection_buffer_pips * a.ppp, spread)
            better = p.protection.scale == "4h" or s * (new.price - p.protection.price) > 0
            if better and s * (stop - p.stop) > 0 and new.known is not None and new.known > p.opened:
                return Action(AMEND, f"new protected hourly swing {new.price}", "TIGHTEN", new, stop)
    return Action(HOLD, "its protection holds")


def adopted(p: Position, snap: Snapshot) -> bool:
    return p.early and snap.h1_slow == p.direction


def manage_movement_exit(a: PairAssessment, p: Position, snap: Snapshot, spread: Decimal, buffer: Decimal, hourly_states: tuple) -> Action:
    """The MOVEMENT_EXIT comparison, after a finished 5-minute candle."""
    d, s, f = p.direction, p.sign, snap.m5
    if f is not None and s * (f.close - p.protection.price) < 0:
        return Action(CLOSE, f"5-minute close {f.close} beyond the protected {p.protection.price}", "STRUCTURE_M5", failed=False)
    if snap.hourly_state in hourly_states and snap.hourly_direction == OTHER[d]:
        return Action(CLOSE, f"the hourly structure is confirmed {OTHER[d]}", "H1_OPPOSITE", failed=False)
    if f is not None and f.direction == d and not f.invalidated and f.protected is not None and s * (f.protected - p.protection.price) > 0 \
            and s * (f.close - f.protected) > 0:
        new = Level(f.protected, "5m", None, f.at, f"5m protected {f.protected}")
        stop = executable(new, d, buffer, spread)
        if s * (stop - p.stop) > 0:
            return Action(AMEND, f"new protected 5-minute swing {f.protected}", "TIGHTEN", new, stop)
        return Action(AMEND, f"new protected 5-minute swing {f.protected}", "REFERENCE", new, None)
    return Action(HOLD, "its protection holds")


def tightened(p: Position, act: Action) -> Position:
    return replace(p, protection=act.level or p.protection, stop=act.stop if act.stop is not None else p.stop)
