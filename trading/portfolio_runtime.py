"""The portfolio profiles at work (multi-currency specification sections 2, 6, 7 and 9): one runtime for the replay and for a
rehearsal through the real order sender, with the same decisions.

Order of work at every moment: the account's marks and the clock's closes, then what the structure closes, then protection,
then new entries by rank. Every order goes on the next executable quote after the finished candle that caused it, never on that
candle's own price. A position changes only when the broker port says it did. Nothing opens on a pair that is not confirmed flat.
Everything is journalled before it is asked for, so a restart knows what was open, on its way, failed or used up."""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

from market_structure.pair_assessment import SIGN, UP, Level, PairAssessment, Snapshot
from trading import campaign as cp
from trading.campaign import LONG, Position, Proposal, Signal
from trading.portfolio import Book, Session

UTC = timezone.utc
SIGNAL_LIFE = {"campaign": timedelta(hours=1), "intraday": timedelta(seconds=3)}
RETRY = timedelta(seconds=30)
STOP_TRIES = 3


@dataclass(frozen=True)
class Answer:
    """What the broker said. `ok` only when it confirmed. `unknown`: it may have happened."""
    ok: bool
    level: Decimal | None = None
    size: Decimal | None = None
    deal: str = ""
    why: str = ""
    unknown: bool = False


class Broker(Protocol):
    def open(self, p: Proposal, size: Decimal, bid: Decimal, offer: Decimal, t: datetime) -> Answer: ...
    def close(self, p: Position, why: str, t: datetime) -> Answer: ...
    def amend(self, p: Position, stop: Decimal, t: datetime) -> Answer: ...


@dataclass
class Waiting:
    signal: Signal
    horizon: str
    rank: int = 0
    reserved: Proposal | None = None
    native: dict | None = None                  # an intraday trigger's stop, target and lock


class Runtime:
    signal_life = SIGNAL_LIFE

    def __init__(self, profile: Any, assess: Mapping[str, PairAssessment], book: Book, session: Session, broker: Broker, *,
                 journal: Path | None = None, strength: Callable[[str, datetime], dict | None] = lambda pair, t: None,
                 capture_ok: Callable[[str], tuple] = lambda pair: (True, "")):
        """`strength(pair, t)`: the currency evidence for the pair (financial/strength_feed.py's shape), or None: unknown.
        `capture_ok(pair)`: whether its market data is being kept whole (prices/collector.py)."""
        self.p, self.a, self.book, self.session, self.broker = profile, dict(assess), book, session, broker
        self.strength, self.capture_ok, self.file = strength, capture_ok, journal
        self.long = {x: cp.LongSignals(profile) for x in self.a} if not hasattr(profile.top, "schema") else {}
        self.positions: dict[str, Position] = {}    # pair -> its one position
        self.waiting: dict[str, list[Waiting]] = {}
        self.quotes: dict[str, tuple] = {}
        self.used: set[str] = set()
        self.rows: list[dict] = []
        self.tries: dict[str, tuple] = {}           # action key -> (times asked, not before)
        self.pending: dict[str, str] = {}           # pair -> why its position must close
        self.amend: dict[str, tuple] = {}           # pair -> (Action, times)
        self.closed: list[dict] = []
        self.armed: set[str] = set()                # positions whose profit lock is set
        self.hourly_states = cp.confirmed_hourly()

    # ---- the journal ----------------------------------------------------------------------------------------------------------

    def _row(self, event: str, t: datetime, **x: Any) -> None:
        r = {"event": event, "t": t.isoformat()} | {k: _plain(v) for k, v in x.items()}
        self.rows.append(r)
        if self.file is not None:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            with self.file.open("a") as f:
                f.write(json.dumps(r) + "\n")

    def refuse(self, sig: Signal, t: datetime, why: list | tuple, stage: str, detail: Any = None) -> None:
        self.used.add(sig.id)
        self._row("refused", t, signal=sig.id, pair=sig.pair, strategy=sig.strategy, direction=sig.direction, kind=sig.kind,
                  movement=sig.movement_id, snapshot=sig.snapshot.snapshot_id, stage=stage, reasons=list(why), detail=detail)

    # ---- finished candles -------------------------------------------------------------------------------------------------------

    def on_hour(self, t: datetime, pairs: list[str]) -> None:
        """The hourly candles that finished at `t`, already given to their assessments. All pairs' positions first, then all
        pairs' signals, ranked together."""
        snaps = {x: self.a[x].snapshot() for x in sorted(pairs)}
        for x, snap in snaps.items():
            p = self.positions.get(x)
            if p is None or p.strategy != LONG:
                continue
            if cp.adopted(p, snap):
                p = self.positions[x] = replace(p, early=False)
                self._row("adopted", t, key=p.key, pair=x)
            self._act(p, cp.manage_long(self.p, self.a[x], p, snap, self._spread(x)), t)
        if "long" not in self.p.top.models:
            return
        fresh = []
        for x, snap in snaps.items():
            if x not in self.p.top.execution_allowlist:
                continue
            ev = self.strength(x, t) if self._needs_strength else None
            backed = None if ev is None else {d: ev["why"][d] is None for d in ("up", "down")}
            for s in self.long[x].hour(self.a[x], snap, backed):
                self._row("signal", t, signal=s.id, pair=x, strategy=LONG, direction=s.direction, kind=s.kind, movement=s.movement_id,
                          snapshot=snap.snapshot_id, evidence=list(s.evidence))
                if self.p.strength.rank:
                    if ev is None:
                        self.refuse(s, t, ["STRENGTH: unknown"], "strength")
                        continue
                    if ev["why"][s.direction] is not None:
                        self.refuse(s, t, [f"STRENGTH: {ev['why'][s.direction]}"], "strength")
                        continue
                fresh.append((s, ev))
        self._reserve(self._ranked(fresh), t)

    @property
    def _movement_exit(self) -> bool:
        return self.p.intraday.movement_exit

    @property
    def _needs_strength(self) -> bool:
        return self.p.strength.rank or self.p.campaign.early_route == "strength"

    def _ranked(self, fresh: list) -> list[Signal]:
        if not self.p.strength.rank:
            return [s for s, _ in sorted(fresh, key=lambda x: x[0].pair)]
        from trading.strength import order
        rows = []
        for s, ev in fresh:
            atr = self.a[s.pair].atr
            rows.append({"signal": s, "pair": s.pair, "direction": s.direction, "D5": ev["D5"], "H4_6": ev["H4_6"], "D5_sd": ev["D5_sd"],
                         "H4_6_sd": ev["H4_6_sd"], "spread_atr": float(self._spread(s.pair) / atr) if atr else 9e9})
        got = order(rows)
        if got:
            self._row("ranked", got[0]["signal"].at, order=[[r["pair"], r["direction"], r["D5"].differential] for r in got])
        return [r["signal"] for r in got]

    def _reserve(self, signals: list[Signal], t: datetime) -> None:
        """In rank order, each takes its room in the account on the last quote; it is decided again on the quote it is sent on."""
        for k, s in enumerate(signals):
            if s.id in self.used:
                continue
            self.used.add(s.id)
            w = Waiting(s, "campaign", k)
            q = self.quotes.get(s.pair)
            closing = s.pair in self.positions and s.pair in self.pending
            if q is not None and not closing:
                prop, why = cp.propose_long(self.p, self.a[s.pair], s, q[1], q[2])
                if prop is None:
                    self.refuse(s, t, why, "proposal")
                    continue
                d = self.book.decide(prop, q[2] if s.direction == UP else q[1], q[2] - q[1], self.a[s.pair].atr, t, 0.0)
                if not d.allowed:
                    self.refuse(s, t, d.reasons, "risk", d.detail)
                    continue
                w.reserved = prop
            self.waiting.setdefault(s.pair, []).append(w)

    def on_five(self, t: datetime, pair: str) -> None:
        """A finished 5-minute candle, already given to the assessment: the MOVEMENT_EXIT positions."""
        p = self.positions.get(pair)
        if p is None or not p.movement_exit:
            return
        a = self.a[pair]
        act = cp.manage_movement_exit(a, p, a.snapshot(), self._spread(pair), self.p.campaign.protection_buffer_pips * a.ppp, self.hourly_states)
        self._act(p, act, t)

    def on_trigger(self, t: datetime, pair: str, native: str, direction: str, trigger: Decimal, stop_pips: Decimal,
                   target_pips: Decimal, lock: tuple | None) -> None:
        """A native trigger was reached on a real tick: it is decided on the next executable quote."""
        if "intraday" not in self.p.top.models or native not in self.p.intraday.triggers:
            return
        a, name = self.a[pair], cp.NATIVE[native]
        snap = a.snapshot()
        f = snap.m5
        mid = None if f is None or f.established is None else f"{pair}:5m:{f.direction}:{f.origin}@{f.established:%Y%m%dT%H%M}"
        s = Signal(f"{pair}|{name}|{direction}|{t:%Y%m%dT%H%M%S%f}", pair, name, direction, native, t, snap, mid, trigger, (f"trigger {trigger}",))
        self._row("signal", t, signal=s.id, pair=pair, strategy=name, direction=direction, kind=native, movement=mid, snapshot=snap.snapshot_id)
        if s.id not in self.used:
            self.used.add(s.id)
            self.waiting.setdefault(pair, []).append(Waiting(s, "intraday", 100 + (native != "ema pullback"), None, {
                "stop_pips": Decimal(stop_pips), "target_pips": Decimal(target_pips), "lock": lock}))

    def _act(self, p: Position, act: cp.Action, t: datetime) -> None:
        if act.kind == cp.CLOSE:
            self.pending.setdefault(p.pair, f"{act.code}: {act.why}")
            if act.failed:
                a = self.a[p.pair]
                m = a.move if a.move is not None and a.move.direction == p.direction else a.probe
                far = m.extreme if m is not None and m.direction == p.direction else p.entry
                a.fail(p.direction, far, act.why)
                self._row("movement failed", t, key=p.key, pair=p.pair, direction=p.direction, extreme=far, why=act.why)
        elif act.kind == cp.AMEND:
            if act.stop is None:
                self.positions[p.pair] = replace(p, protection=act.level)
                self._row("protection", t, key=p.key, pair=p.pair, level=act.level, stop=p.stop, sent=False)
            else:
                self.amend[p.pair] = (act, 0)

    # ---- quotes -----------------------------------------------------------------------------------------------------------------------

    def _spread(self, pair: str) -> Decimal:
        q = self.quotes.get(pair)
        return Decimal(0) if q is None else q[2] - q[1]

    @property
    def busy(self) -> bool:
        """Something waits for a quote."""
        return bool(self.pending or self.amend or any(self.waiting.values()))

    def lock_check(self, t: datetime, pair: str, bid: Decimal, offer: Decimal) -> None:
        """A native trade's profit lock: once `from` pips in profit, back at `at` pips closes it (strategies.common.profit_lock)."""
        p = self.positions.get(pair)
        if p is None or p.lock is None:
            return
        won = p.sign * ((bid if p.direction == UP else offer) - p.entry) / self.a[pair].ppp
        if p.key not in self.armed and won >= p.lock[0]:
            self.armed.add(p.key)
            self._row("lock set", t, key=p.key, pair=pair)
        elif p.key in self.armed and won <= p.lock[1]:
            self.pending.setdefault(pair, f"PROFIT_LOCK: back at {p.lock[1]} pips after {p.lock[0]}")

    def on_quote(self, t: datetime, pair: str, bid: Decimal, offer: Decimal, age: float = 0.0) -> None:
        self.quotes[pair] = (t, bid, offer)
        self.lock_check(t, pair, bid, offer)
        p = self.positions.get(pair)
        if p is not None:
            must = self.session.must_close(p.strategy, pair, p.opened, t)
            if must:
                self.pending.setdefault(pair, f"{must[0]}: {must[1]}")
            if self.book.halted:
                self.pending.setdefault(pair, f"DRAWDOWN: {self.book.halted}")
            if pair in self.pending:
                self._close(p, t)
            elif pair in self.amend:
                self._amend(p, t)
        for w in sorted(self.waiting.pop(pair, []), key=lambda w: w.rank):
            self._enter(w, t, bid, offer, age)

    def _due(self, key: str, t: datetime) -> bool:
        n, at = self.tries.get(key, (0, t))
        return t >= at

    def _asked(self, key: str, t: datetime) -> int:
        n = self.tries.get(key, (0, t))[0] + 1
        self.tries[key] = (n, t + RETRY)
        return n

    def _close(self, p: Position, t: datetime) -> None:
        key, why = f"{p.key}|close", self.pending[p.pair]
        if not self._due(key, t):
            return
        n = self._asked(key, t)
        self._row("close asked", t, key=p.key, pair=p.pair, why=why, attempt=n)
        got = self.broker.close(p, why, t)
        if got.ok:
            self.flat(p, t, got.level, why)
        else:
            self._row("close not confirmed", t, key=p.key, pair=p.pair, why=got.why, unknown=got.unknown)

    def flat(self, p: Position, t: datetime, level: Decimal | None, why: str) -> None:
        """The broker confirmed the position is closed (by the bot, or by its own stop or limit)."""
        self.positions.pop(p.pair, None)
        self.pending.pop(p.pair, None)
        self.amend.pop(p.pair, None)
        self.tries.pop(f"{p.key}|close", None)
        self.armed.discard(p.key)
        self.book.release(p.key)
        row = dict(key=p.key, pair=p.pair, strategy=p.strategy, direction=p.direction, kind=p.kind, movement=p.movement_id, opened=p.opened,
                   entry=p.entry, closed=t, level=level, size=p.size, first_stop=p.first_stop, stop=p.stop, why=why)
        self.closed.append(row)
        self._row("closed", t, **row)

    def _amend(self, p: Position, t: datetime) -> None:
        act, n = self.amend[p.pair]
        key = f"{p.key}|stop|{act.stop}"
        if not self._due(key, t):
            return
        self._asked(key, t)
        self._row("stop asked", t, key=p.key, pair=p.pair, level=act.level, stop=act.stop)
        got = self.broker.amend(p, act.stop, t)
        if got.ok:
            self.amend.pop(p.pair)
            new = replace(cp.tightened(p, act), stop=got.level if got.level is not None else act.stop)
            self.positions[p.pair] = new
            self.book.confirmed(new)
            self._row("protection", t, key=p.key, pair=p.pair, level=act.level, stop=new.stop, sent=True)
            return
        self._row("stop not confirmed", t, key=p.key, pair=p.pair, stop=act.stop, why=got.why)
        if n + 1 >= STOP_TRIES:                                     # the old stop holds; the market's new level is still known
            self.amend.pop(p.pair)
            self._row("stop kept", t, key=p.key, pair=p.pair, stop=p.stop, wanted=act.stop)
        else:
            self.amend[p.pair] = (act, n + 1)

    def _enter(self, w: Waiting, t: datetime, bid: Decimal, offer: Decimal, age: float) -> None:
        s = w.signal
        if w.reserved is not None:
            self.book.release(s.id)                                 # decided again, on the quote it would go on
        if t - s.at > self.signal_life[w.horizon]:
            return self.refuse(s, t, [f"EXPIRED: the first quote came {t - s.at} after the signal"], "expiry")
        whole, broken = self.capture_ok(s.pair)
        why = [] if whole else [f"MARKET_DATA: {broken}"]
        why += self.session.entry(s.strategy, s.pair, t)
        if why:
            return self.refuse(s, t, why, "session")
        prop, why = self._propose(w, bid, offer)
        a = self.a[s.pair]
        entry = offer if s.direction == UP else bid
        if prop is None:
            return self.refuse(s, t, why, "proposal")
        if w.native is not None:                                    # a native trigger: not too far past its price
            slip = SIGN[s.direction] * (bid - s.reference) / a.ppp
            if slip > self.p.risk.adverse_trigger_slippage_max_pips:
                return self.refuse(s, t, [f"SLIPPAGE: {slip:.1f} pips past the trigger"], "execution")
        d = self.book.decide(prop, entry, offer - bid, a.atr, t, age)
        if not d.allowed:
            return self.refuse(s, t, d.reasons, "risk", d.detail)
        size = d.reservation.size
        self._row("sending", t, key=s.id, signal=s.id, pair=s.pair, strategy=s.strategy, direction=s.direction, kind=s.kind, movement=s.movement_id,
                  snapshot=s.snapshot.snapshot_id, bid=bid, offer=offer, stop=prop.stop, target_pips=prop.target_pips, lock=prop.lock,
                  protection=prop.protection, size=size, detail=dict(d.detail), premise=self._premise(s))
        got = self.broker.open(prop, size, bid, offer, t)
        if got.ok:
            self._opened(prop, got, size, t)
        elif got.unknown:                                           # it may be open: its room stays taken, nothing is sent again
            self.book.unknown.add(s.id)
            self._row("unknown", t, key=s.id, pair=s.pair, why=got.why)
        else:
            self.book.release(s.id)
            self._row("not opened", t, key=s.id, pair=s.pair, why=got.why)

    def _propose(self, w: Waiting, bid: Decimal, offer: Decimal) -> tuple[Proposal | None, list]:
        s, a = w.signal, self.a[w.signal.pair]
        if w.horizon == "campaign":
            return cp.propose_long(self.p, a, s, bid, offer)
        backed = None
        if self.p.intraday.h1_strength:
            from trading.strength import backs
            ev = self.strength(s.pair, s.at)
            backed = None if ev is None else backs(ev.get("H1_6"), s.pair, s.direction)
        return cp.propose_intraday(self.p, a, s, bid, offer, hourly_states=self.hourly_states, strength=backed, **w.native)

    def _premise(self, s: Signal) -> dict:
        return premise(s.snapshot)

    def _opened(self, prop: Proposal, got: Answer, size: Decimal, t: datetime) -> None:
        s = prop.signal
        a = self.a[s.pair]
        target = None if prop.target_pips is None else got.level + SIGN[s.direction] * prop.target_pips * a.ppp
        p = Position(s.id, s.pair, s.strategy, s.direction, s.kind, s.movement_id, got.level, t, got.size or size, prop.stop, prop.stop,
                     prop.protection, self._premise(s), target, prop.lock, s.kind == cp.EARLY, deal=got.deal,
                     movement_exit=prop.horizon == "intraday" and self._movement_exit)
        self.positions[s.pair] = p
        self._row("opened", t, key=p.key, position=position_row(p))
        over = self.book.confirmed(p)
        if over:                                                    # a fill that took the risk past its limit is not kept
            self.pending[s.pair] = f"FILL_RISK: {over}"

    # ---- the broker's own news -----------------------------------------------------------------------------------------------------------

    def settle(self, key: str, t: datetime, prop: Proposal | None, got: Answer | None) -> None:
        """An order whose answer was unknown is now accounted for: open (with its fill), or never placed."""
        self.book.unknown.discard(key)
        if got is not None and got.ok and prop is not None:
            self._opened(prop, got, got.size, t)
        else:
            self.book.release(key)
            self._row("not opened", t, key=key, why="the broker has no record of it")

    def mark(self, t: datetime, equity: Decimal) -> None:
        if self.book.mark(t, equity):
            self._row("drawdown stop", t, why=self.book.halted, equity=equity)

    def view(self, t: datetime) -> dict:
        """What the dashboard shows (dashboard/assessment.py): decisions and state, no setting and no account detail."""
        b, r = self.book, self.p.risk
        held = [{"pair": x.pair, "side": x.side, "strategy": x.strategy, "size": x.size, "risk_gbp": x.risk, "exposure_gbp": x.base_gbp,
                 "margin_gbp": x.margin, "state": "open" if any(p.key == k for p in self.positions.values()) else "unknown" if k in b.unknown else "reserved"}
                for k, x in b.held.items()]
        currencies: dict = {}
        for x in b.held.values():
            for c in x.currencies:
                a, e = currencies.get(c, (Decimal(0), Decimal(0)))
                currencies[c] = (a + x.risk, e + x.base_gbp)
        last = [x for x in self.rows if x["event"] == "refused"][-12:]
        rank = next((x["order"] for x in reversed(self.rows) if x["event"] == "ranked"), None)
        return _plain({"schema": 1, "written_utc": t, "profile": self.p.name, "profile_sha256": self.p.sha256, "mode": self.p.top.mode,
                       "equity": b.equity, "day_start": b.day_start, "highest": b.high, "day_stopped": b.day_stopped, "halted": b.halted,
                       "positions": [position_row(p) | {"closing": self.pending.get(p.pair)} for p in self.positions.values()], "reserved": held,
                       "currencies": {c: {"risk_gbp": a, "exposure_gbp": e} for c, (a, e) in currencies.items()},
                       "limits": {"risk_gbp": r.total_stop_risk_fraction * b.equity, "currency_risk_gbp": r.per_currency_risk_fraction * b.equity,
                                  "currency_exposure_gbp": r.currency_gross_notional_multiple * b.equity, "positions": r.max_positions},
                       "rank": rank, "refused": [{k: x[k] for k in ("t", "pair", "strategy", "direction", "kind", "reasons")} for x in reversed(last)],
                       "closed": [{k: x[k] for k in ("pair", "strategy", "direction", "opened", "closed", "entry", "level", "size", "why")}
                                  for x in self.closed[-12:]]})

    # ---- restart -----------------------------------------------------------------------------------------------------------------------------

    def restore(self, rows: list[dict]) -> None:
        """From the journal: the open positions with their protection and premise, the orders not accounted for, the failed
        movements, the used signals. The broker's own list then confirms them (the order sender's reconcile)."""
        sent: dict[str, dict] = {}
        for r in rows:
            e, k = r["event"], r.get("key")
            if r.get("signal"):
                self.used.add(r["signal"])
            if e == "sending":
                sent[k] = r
            elif e in ("not opened",):
                sent.pop(k, None)
            elif e == "opened":
                sent.pop(k, None)
                p = read_position(r["position"])
                self.positions[p.pair] = p
            elif e == "adopted" and r["pair"] in self.positions:
                self.positions[r["pair"]] = replace(self.positions[r["pair"]], early=False)
            elif e == "protection" and r["pair"] in self.positions:
                self.positions[r["pair"]] = replace(self.positions[r["pair"]], protection=read_level(r["level"]), stop=Decimal(r["stop"]))
            elif e == "movement failed" and r["pair"] in self.a:
                self.a[r["pair"]].fail(r["direction"], Decimal(r["extreme"]), r["why"])
            elif e == "lock set":
                self.armed.add(k)
            elif e == "close asked" and r["pair"] in self.positions:
                self.pending[r["pair"]] = r["why"]
            elif e == "closed":
                self.positions.pop(r["pair"], None)
                self.pending.pop(r["pair"], None)
        for p in self.positions.values():
            self.book.confirmed(p)
        self.book.unknown |= set(sent)
        self.rows = list(rows)


def premise(s: Snapshot) -> dict:
    """What the trade was opened on, frozen with it."""
    return {"snapshot": s.snapshot_id, "weekly": s.weekly, "daily": s.daily, "h4": s.h4, "h1": s.h1_slow, "h1_early": s.h1_early,
            "cross": s.cross, "hourly": s.hourly_state, "m5": None if s.m5 is None else s.m5.direction}


def _plain(x: Any) -> Any:
    if isinstance(x, Decimal):
        return str(x)
    if isinstance(x, datetime):
        return x.isoformat()
    if isinstance(x, Level):
        return {"price": str(x.price), "scale": x.scale, "formed": _plain(x.formed), "known": _plain(x.known), "ref": x.ref}
    if isinstance(x, Mapping):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return x


def read_level(d: dict) -> Level:
    when = lambda v: None if v is None else datetime.fromisoformat(v)                           # noqa: E731
    return Level(Decimal(d["price"]), d["scale"], when(d["formed"]), when(d["known"]), d["ref"])


def position_row(p: Position) -> dict:
    return _plain(dict(p.__dict__))


def read_position(d: dict) -> Position:
    dec = lambda k: None if d[k] is None else Decimal(d[k])                                     # noqa: E731
    return Position(**(d | {k: dec(k) for k in ("entry", "size", "first_stop", "stop", "target")} | {
        "opened": datetime.fromisoformat(d["opened"]), "protection": read_level(d["protection"]),
        "lock": None if d["lock"] is None else tuple(d["lock"])}))


class SenderBroker:
    """The broker port through the existing order sender (orders/sender.py): its reference, confirmation, journal, retry and
    reconciliation rules are the only ones. One sender per pair."""

    def __init__(self, senders: Mapping[str, Any], profile: Any):
        self.senders, self.sha = dict(senders), profile.sha256

    def _idea(self, p: Proposal, size: Decimal, entry: Decimal, t: datetime) -> Any:
        from strategies.common import Idea
        s = p.signal
        return Idea(s.pair, s.strategy, p.side, t, entry, s.snapshot.hourly_state or "", s.snapshot.h1_slow or "", None, "", list(s.evidence),
                    context={"portfolio": {"size": str(size), "stop": str(p.stop), "target_pips": p.target_pips, "key": p.id, "profile": self.sha}})

    def open(self, p: Proposal, size: Decimal, bid: Decimal, offer: Decimal, t: datetime) -> Answer:
        sender = self.senders[p.signal.pair]
        idea = self._idea(p, size, offer if p.side == "buy" else bid, t)
        r = sender.place(idea, recovery={"portfolio": {"key": p.id, "stop": str(p.stop), "protection": _plain(p.protection)}})
        if r.ok:
            tr = sender.trades[r.reference]
            return Answer(True, r.level, tr.size * sender.ppp, r.reference)
        return Answer(False, deal=r.reference, why="; ".join(r.reasons) or r.what, unknown=r.what == "not found")

    def close(self, p: Position, why: str, t: datetime) -> Answer:
        r = self.senders[p.pair].close(p.deal, why=why)
        return Answer(r.ok, r.level, None, r.deal_id, "; ".join(r.reasons) or r.what, r.what == "unclear")

    def amend(self, p: Position, stop: Decimal, t: datetime) -> Answer:
        r = self.senders[p.pair].move_stop(p.deal, stop, why="new protected structure")
        return Answer(r.ok, r.level if r.ok else None, None, r.deal_id, "; ".join(r.reasons))
