"""The version 1.3 trading rules (specification of 25 December 2026, sections 5 and 6; policy P: proposed, replay only).

A native entry (the EMA pullback or the slow grind) becomes a trade when a movement that way exists, is not finished, and has a
confirmed level that protects the trade. No scale has to agree with another. Against the Daily or the 4-hour direction the
approved Fix B asks for 1.5 times the trade's own first stop in hourly room; a Weekly direction the other way is recorded only.

The movement a campaign follows is the hourly one; without a confirmed hourly movement that way, the 4-hour campaign. That movement's
own structure ends the trade, or a confirmed opposite movement at that scale that began after the trade: a larger direction that
was already the other way never does."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from typing import Any

from market_structure.context_assessment import H1, H4, M5_PHASE, TRADABLE, Context, ContextAssessment, Move  # noqa: F401
from market_structure.pair_assessment import CONFIRMED, DEVELOPING, EXHAUSTED, OTHER, SIGN, UP, Level
from pma import room as fix_b
from trading.campaign import AMEND, CLOSE, HOLD, SIDE, Action, Position, Proposal, Signal, executable

EMA, SLOW = "EMA_PULLBACK", "SLOW_GRIND"
SOURCES = {"D1S1_RESEARCH_NATIVE": {EMA: "ema pullback A", SLOW: "slow grind"}, "V115_NATIVE": {EMA: "ema pullback B", SLOW: "slow grind"}}


def sources(part: Any) -> tuple:
    """The native triggers a profile reads."""
    return tuple(SOURCES[part.entry_source_profile][x] for x in part.entry_strategies)


@dataclass(frozen=True)
class Failed:
    """A movement of which a trade was ended by its structure."""
    id: str
    at: datetime
    extreme: Decimal
    why: str


def governing(c: Context, d: str) -> tuple[Move | None, str]:
    """The movement a trade that way would follow, or why there is none."""
    h1, h4 = c.h1_move, c.h4_move
    mine = h1 is not None and h1.direction == d
    if mine and h1.state in TRADABLE:
        return h1, ""
    if mine and h1.state == EXHAUSTED:
        return None, f"MOVEMENT_EXHAUSTED: the hourly movement {h1.why}"
    if h4 is not None and h4.direction == d:
        if h4.state in TRADABLE:
            return h4, ""
        if h4.state == EXHAUSTED:
            return None, f"MOVEMENT_EXHAUSTED: the 4-hour movement {h4.why}"
    if mine and h1.state == DEVELOPING:
        return None, f"MOVEMENT_DEVELOPING: the hourly movement is not confirmed yet ({h1.why.lower()})"
    return None, f"NO_MOVEMENT: no confirmed hourly or 4-hour movement {d}"


def locked(m: Move, failed: Failed | None, close: Decimal | None) -> str | None:
    """A failed movement is not traded again until it is another one, resumes by its own rule, or closes an hour beyond its
    furthest price."""
    if failed is None or m.id != failed.id:
        return None
    if m.state == "RESUMED" and m.phase_since is not None and m.phase_since > failed.at:
        return None
    if close is not None and SIGN[m.direction] * (close - failed.extreme) > 0:
        return None
    return f"FAILED_MOVEMENT: {failed.why}; it has not resumed"


def m5_refusal(c: Context, d: str) -> str | None:
    f = c.m5
    if f is None or f.direction != d or f.invalidated:
        return "M5_NOT_CONFIRMED: no 5-minute movement this way"
    if c.m5_refused.get(d):
        return f"M5_STOPPED: {c.m5_refused[d]}"
    return None


def room(a: ContextAssessment, c: Context, d: str, entry: Decimal, bid: Decimal, t: datetime, dist: Decimal, part: Any) -> tuple[dict, str | None]:
    """The room ahead of this order, and why it is not enough: Fix B against the Daily or the 4-hour direction, else the profile's own
    least room to the nearest known hourly structure (nothing known ahead passes)."""
    side = SIDE[d]
    if fix_b.opposed(side, c.daily, c.h4):
        r = a.fix_b_room(side, entry, bid, t)
        got = fix_b.check(side, entry, dist, {"direction": c.daily}, {"direction": c.h4}, r, a.ppp)
        only = r["levels_only"]
        out = {"rule": "FIX_B", "against": got["against"], "room_pips": got["room_pips"], "boundary": got["boundary"], "stop_pips": got["stop_pips"],
               "ratio": None if r["room"] is None else str(round(r["room"] / dist, 3)), "levels_only_ratio": None if only is None else str(round(only / dist, 3))}
        return out, None if got["refused"] is None else f"COUNTER_TREND_ROOM: {got['refused']}"
    near = a.obstacle(d, entry)
    if near is None:
        return {"rule": "KNOWN_ROOM", "against": [], "room_pips": None, "boundary": None, "stop_pips": str(dist / a.ppp), "ratio": None}, None
    far = abs(near[1] - entry)
    out = {"rule": "KNOWN_ROOM", "against": [], "room_pips": str(far / a.ppp), "boundary": near[0], "stop_pips": str(dist / a.ppp), "ratio": str(round(far / dist, 3))}
    if far < part.known_room_min_rr * dist:
        return out, f"ROOM: {far / a.ppp:.1f} pips to {near[0]} is {far / dist:.2f} of the {dist / a.ppp:.1f}-pip stop"
    return out, None


def currency(mode: str, d: str, says: dict | None, agree: str | None) -> str | None:
    if mode == "usd_agreement" and agree != d:
        return f"USD_AGREEMENT: EUR/USD and USD/JPY say {agree or 'nothing known'}"
    if mode == "usd_breadth":
        bad = [f"{h} {(says or {}).get(h, 'UNKNOWN')}" for h in ("D5", "H4_6") if (says or {}).get(h) != "SUPPORT"]
        if bad:
            return f"USD_BREADTH: {', '.join(bad)}"
    if mode == "rank":
        return "STRENGTH: the 28 pairs are not collected: the eight-currency rank is UNKNOWN"
    return None


def record(a: ContextAssessment, c: Context, d: str, m: Move | None, entry: Decimal, t: datetime) -> dict:
    """What is written beside every proposal, taken or refused: facts about the movement, none of them a limit."""
    rel, f = c.relation(d), c.m5
    out = {"relation": rel, "countertrend": any(rel[x] == "opposed" for x in ("1d", "4h")), "m5_phase": c.m5_phase,
           "h1_phase": None if c.h1_move is None else f"{c.h1_move.direction} {c.h1_move.state}",
           "h4_phase": None if c.h4_move is None else f"{c.h4_move.direction} {c.h4_move.state}", "hourly_state": c.hourly_state,
           "local": None if f is None or f.established is None else f"{c.pair}:5m:{f.direction}:{f.origin}@{f.established:%Y%m%dT%H%M}"}
    if m is None:
        return out
    s = SIGN[d]
    gone = s * (entry - m.origin.price)
    top = max(s * (m.extreme - m.origin.price), Decimal(0))
    return out | {"governing": m.id, "scale": m.scale, "phase": m.state, "reversal": m.reversal, "origin": str(m.origin.price),
                  "protection_of_scale": None if c.protected.get(m.scale) is None else str(c.protected[m.scale]),
                  "displacement_pips": str(gone / a.ppp), "travel_pips": str(top / a.ppp),
                  "retraced": None if top == 0 else str(round((top - gone) / top, 3)),
                  "hours_since_seen": round((t - m.since).total_seconds() / 3600, 2),
                  "hours_since_confirmed": None if m.confirmed is None else round((t - m.confirmed).total_seconds() / 3600, 2),
                  "atr_pips": None if c.atr is None else str(round(c.atr / a.ppp, 2))}


def propose(profile: Any, a: ContextAssessment, sig: Signal, bid: Decimal, offer: Decimal, t: datetime, *, failed: Failed | None, says: dict | None,
            agree: str | None) -> tuple[Proposal | None, list[str], dict]:
    """The campaign's order on this quote, or every reason there is none; and the record."""
    d, c, p = sig.direction, sig.snapshot, profile.campaign
    why = [] if c.ready else ["NOT_READY: " + "; ".join(c.reasons)]
    entry = offer if d == UP else bid
    m, no = governing(c, d)
    rec = record(a, c, d, m, entry, t)
    for x in (no, m5_refusal(c, d), None if m is None else locked(m, failed, a.bars[-1].close if a.bars else None), currency(p.currency, d, says, agree)):
        if x:
            why.append(x)
    if p.alignment == "all":
        rel = rec["relation"]
        if rel["1w"] == "opposed" or rel["1d"] != "aligned" or rel["4h"] != "aligned":
            why.append(f"ALIGNMENT: Weekly {c.weekly}, Daily {c.daily}, 4-hour {c.h4}")
    if m is None:
        return None, why, rec
    near = [x for x in a.protections(m) if SIGN[d] * (bid - x.price) > 0]
    prot = near[-1] if near else a.h4_protection(d)
    if prot is None or SIGN[d] * (bid - prot.price) <= 0:
        return None, why + ["NO_PROTECTION: no confirmed hourly or 4-hour protected level on the trade's losing side"], rec
    stop = executable(prot, d, p.protection_buffer_pips * a.ppp, offer - bid)
    dist = SIGN[d] * (entry - stop)
    rec["protection"], (rec["room"], no) = f"{prot.scale} {prot.price}", room(a, c, d, entry, bid, t, dist, p)
    if no:
        why.append(no)
    return (None if why else Proposal(sig.id, sig, SIDE[d], prot, stop, None, None, "campaign")), why, rec


def propose_intraday(profile: Any, a: ContextAssessment, sig: Signal, bid: Decimal, offer: Decimal, t: datetime, *, stop_pips: Decimal, target_pips: Decimal,
                     lock: tuple | None, says: dict | None) -> tuple[Proposal | None, list[str], dict]:
    """The native trade inside its own 5-minute movement. The hourly and larger scales are its context."""
    d, c, p = sig.direction, sig.snapshot, profile.intraday
    entry = offer if d == UP else bid
    dist = stop_pips * a.ppp
    stop = entry - SIGN[d] * dist
    rec = record(a, c, d, governing(c, d)[0], entry, t)
    why: list = []
    if p.lifecycle:
        if not c.ready:
            why.append("NOT_READY: " + "; ".join(c.reasons))
        rec["room"], no = room(a, c, d, entry, bid, t, dist, p)
        why += [x for x in (m5_refusal(c, d), no) if x]
    if p.alignment == "all":
        h = c.h1_move
        if h is None or h.direction != d or h.state == DEVELOPING:
            why.append(f"ALIGNMENT: the hourly movement is {'missing' if h is None else h.direction + ' ' + h.state}")
        if rec["countertrend"]:
            why.append(f"ALIGNMENT: Daily {c.daily}, 4-hour {c.h4}")
    no = currency(p.currency, d, says, None)
    if no:
        why.append(no)
    own = p.exits == "MOVEMENT_EXIT"
    prot = Level(stop, "fixed", None, sig.at, f"native {stop_pips}-pip stop")
    if own:
        x = None if c.m5 is None else c.m5.protected
        if x is None or c.m5.direction != d or SIGN[d] * (bid - x) <= 0:
            why.append("NO_PROTECTION: no valid 5-minute protected level")
        else:
            prot = Level(x, "5m", None, c.m5.at, f"5m protected {x}")
    rec["protection"] = f"{prot.scale} {prot.price}"
    return (None if why else Proposal(sig.id, sig, SIDE[d], prot, stop, None if own else target_pips, None if own else lock, "intraday")), why, rec


# ---- management --------------------------------------------------------------------------------------------------------------------------


def turned(m: Move | None, p: Position) -> bool:
    """A movement the other way whose confirmation is later than the trade: a first one, or one confirmed again after it had ended. One
    that was confirmed all along, through its own corrections, is not."""
    return m is not None and m.direction == OTHER[p.direction] and m.active is not None and m.active > p.opened


def manage(profile: Any, a: ContextAssessment, p: Position, spread: Decimal) -> Action:
    """A campaign after a finished hourly candle. A correction, a first resistance, exhaustion, a weaker currency or a larger
    direction that was the other way all along closes nothing."""
    s, b, scale = p.sign, a.bars[-1], p.premise["governing"]["scale"]
    if p.protection.scale == H1 and s * (b.close - p.protection.price) < 0:
        return Action(CLOSE, f"hourly close {b.close} beyond the protected {p.protection.price}", "STRUCTURE_H1", failed=True)
    if p.protection.scale == H4 and a.h4_end == b.end and s * (b.close - p.protection.price) < 0:
        return Action(CLOSE, f"4-hour close {b.close} beyond the protected {p.protection.price}", "STRUCTURE_H4", failed=True)
    now = a.h1m if scale == H1 else a.h4m
    if turned(now, p):
        return Action(CLOSE, f"a new {'hourly' if scale == H1 else '4-hour'} movement {now.direction} is confirmed", "MOVEMENT_REVERSED", failed=True)
    m = now if now is not None and now.direction == p.direction else None
    if m is not None:
        near = [x for x in a.protections(m) if s * (b.close - x.price) > 0]
        if near:
            new = near[-1]
            stop = executable(new, p.direction, profile.campaign.protection_buffer_pips * a.ppp, spread)
            better = p.protection.scale == H4 or s * (new.price - p.protection.price) > 0
            if better and s * (stop - p.stop) > 0 and new.known is not None and new.known > p.opened:
                return Action(AMEND, f"new protected hourly swing {new.price}", "TIGHTEN", new, stop)
    return Action(HOLD, "its protection holds")


def manage_movement_exit(a: ContextAssessment, p: Position, spread: Decimal, buffer: Decimal) -> Action:
    """The intraday MOVEMENT_EXIT, after a finished 5-minute candle."""
    d, s, f = p.direction, p.sign, a.life.last
    if f is not None and s * (f.close - p.protection.price) < 0:
        return Action(CLOSE, f"5-minute close {f.close} beyond the protected {p.protection.price}", "STRUCTURE_M5")
    if turned(a.h1m, p):
        return Action(CLOSE, f"a new hourly movement {a.h1m.direction} is confirmed", "MOVEMENT_REVERSED")
    if f is not None and f.direction == d and not f.invalidated and f.protected is not None and s * (f.protected - p.protection.price) > 0 \
            and s * (f.close - f.protected) > 0:
        new = Level(f.protected, "5m", None, f.at, f"5m protected {f.protected}")
        stop = executable(new, d, buffer, spread)
        if s * (stop - p.stop) > 0:
            return Action(AMEND, f"new protected 5-minute swing {f.protected}", "TIGHTEN", new, stop)
        return Action(AMEND, f"new protected 5-minute swing {f.protected}", "REFERENCE", new, None)
    return Action(HOLD, "its protection holds")


# ---- the runtime ---------------------------------------------------------------------------------------------------------------------------


def _runtime() -> Any:
    from datetime import timedelta

    from trading import portfolio_runtime as rt
    from trading.campaign import LONG, NATIVE

    class MovementRuntime(rt.Runtime):
        """portfolio_runtime.Runtime with the version 1.3 decisions. Order sending, confirmation, retries, the account's limits,
        the clock and the restart are the parent's, unchanged."""

        # A trigger goes on the next real quote, whenever that comes (specification section 2, event order). What protects its price is the
        # quote's own age and the two pips past the trigger; the hour only ends a trigger that the week's close left behind.
        signal_life = dict.fromkeys(rt.SIGNAL_LIFE, timedelta(hours=1))

        def __init__(self, profile: Any, assess: Any, book: Any, session: Any, broker: Any, *, dollar: Any = None, **more: Any):
            """`dollar`: financial/seven/market.py's Dollar, or anything with says(pair, direction, t) and agreement(t)."""
            super().__init__(profile, assess, book, session, broker, **more)
            self.dollar, self.failed = dollar, {}
            self.record: dict[str, dict] = {}
            self.long_sources, self.day_sources = sources(profile.campaign), sources(profile.intraday)

        @property
        def _movement_exit(self) -> bool:
            return self.p.intraday.exits == "MOVEMENT_EXIT"

        def on_hour(self, t: datetime, pairs: list[str]) -> None:
            for x in sorted(pairs):
                a = self.a[x]
                for key, f in list(self.failed.items()):
                    if key[0] == x and SIGN[key[1]] * (a.bars[-1].close - f.extreme) > 0:
                        del self.failed[key]
                p = self.positions.get(x)
                if p is not None and p.strategy == LONG:
                    self._act(p, manage(self.p, a, p, self._spread(x)), t)

        def on_five(self, t: datetime, pair: str) -> None:
            p = self.positions.get(pair)
            if p is not None and p.movement_exit:
                a = self.a[pair]
                self._act(p, manage_movement_exit(a, p, self._spread(pair), self.p.intraday.protection_buffer_pips * a.ppp), t)

        def on_trigger(self, t: datetime, pair: str, native: str, direction: str, trigger: Decimal, stop_pips: Decimal, target_pips: Decimal,
                       lock: tuple | None) -> None:
            """A native trigger was reached on a real tick: decided on the next executable quote. The EMA pullback goes first."""
            top = self.p.top
            if pair not in top.execution_allowlist or not getattr(self.p.pair_enabled, pair):
                return
            c = None
            for model, read in (("campaign", self.long_sources), ("intraday", self.day_sources)):
                if model not in top.models or native not in read:
                    continue
                c = c or self.a[pair].context()
                name = LONG if model == "campaign" else NATIVE["slow grind" if native == "slow grind" else "ema pullback"]
                m = governing(c, direction)[0]
                f = c.m5
                mid = m.id if m is not None and model == "campaign" else None if f is None or f.established is None else \
                    f"{pair}:5m:{f.direction}:{f.origin}@{f.established:%Y%m%dT%H%M}"
                s = Signal(f"{pair}|{name}|{native}|{direction}|{t:%Y%m%dT%H%M%S%f}", pair, name, direction, native, t, c, mid, trigger, (f"trigger {trigger}",))
                if s.id in self.used:
                    continue
                self.used.add(s.id)
                self._row("signal", t, signal=s.id, pair=pair, strategy=name, direction=direction, kind=native, movement=mid, snapshot=c.snapshot_id)
                self.waiting.setdefault(pair, []).append(rt.Waiting(s, model, (0 if model == "campaign" else 100) + (native == "slow grind"), None, {
                    "stop_pips": Decimal(stop_pips), "target_pips": Decimal(target_pips), "lock": lock}))

        def _propose(self, w: Any, bid: Decimal, offer: Decimal) -> tuple:
            s, a = w.signal, self.a[w.signal.pair]
            t = self.quotes[s.pair][0]
            says = None if self.dollar is None else self.dollar.says(s.pair, s.direction, s.at)
            if w.horizon == "campaign":
                agree = None if self.dollar is None else self.dollar.agreement(s.at)
                prop, why, rec = propose(self.p, a, s, bid, offer, t, failed=self.failed.get((s.pair, s.direction)), says=says, agree=agree)
                rec["usd_agreement"] = agree
            else:
                prop, why, rec = propose_intraday(self.p, a, s, bid, offer, t, says=says, **w.native)
            self.record[s.id] = rec | {"usd_breadth": says}
            self._row("assessed", t, signal=s.id, bid=bid, offer=offer, record=self.record[s.id])
            return prop, why

        def _premise(self, s: Signal) -> dict:
            c, r = s.snapshot, self.record.get(s.id, {})
            m = governing(c, s.direction)[0]
            return {"snapshot": c.snapshot_id, "weekly": c.weekly, "daily": c.daily, "h4": c.h4, "hourly": c.hourly_state,
                    "governing": None if m is None else {"id": m.id, "scale": m.scale, "phase": m.state, "origin": str(m.origin.price)}, "record": r}

        def _act(self, p: Position, act: Action, t: datetime) -> None:
            if act.kind == CLOSE and act.failed and p.pair not in self.pending:
                a, g = self.a[p.pair], p.premise["governing"]
                now = a.h1m if g["scale"] == H1 else a.h4m
                far = now.extreme if now is not None and now.id == g["id"] else max(
                    (x.close for x in a.bars if x.end > p.opened), key=lambda v: p.sign * v, default=p.entry)
                self.failed[p.pair, p.direction] = Failed(g["id"], t, far, act.why)
                self._row("movement failed", t, key=p.key, pair=p.pair, direction=p.direction, movement=g["id"], extreme=far, why=act.why)
            super()._act(p, replace(act, failed=False), t)

        def restore(self, rows: list) -> None:
            super().restore([r for r in rows if r["event"] != "movement failed"])
            self.rows = list(rows)
            for r in rows:
                if r["event"] == "movement failed":
                    self.failed[r["pair"], r["direction"]] = Failed(r["movement"], datetime.fromisoformat(r["t"]), Decimal(r["extreme"]), r["why"])

    return MovementRuntime


def __getattr__(n: str) -> Any:                     # the runtime module imports this package's own parent rules
    if n == "MovementRuntime":
        globals()[n] = _runtime()
        return globals()[n]
    raise AttributeError(n)
