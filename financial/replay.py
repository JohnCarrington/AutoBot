"""One profile over the recorded market (multi-currency specification section 11): the profile's own runtime, on real two-sided ticks.

    python -m financial.replay FEED OUT PROFILE COST            one run -> OUT/<PROFILE>.<COST>.json

Every decision is made on finished candles and goes on the first tick at least DELAY after it. A stop is filled at the first tick
at or past it, at that tick's price, so a gap costs what it cost; a target at its own price. The spread is the recorded one:
nothing is added for it, except in the stress cases. Financing is not known: the nights are counted, and `night` charges an
assumed amount. Each period starts flat with the same money; the readings are carried on, and what is open at a period's end is
marked, not closed."""
from __future__ import annotations

import json
import pickle
import sys
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np

UTC, UK = timezone.utc, ZoneInfo("Europe/London")
NS = 10**9
DELAY = NS                                      # assumed: one second from a decision to its price
EQUITY = Decimal(10000)
PERIODS = (("2024", date(2024, 1, 8), date(2025, 1, 1)), ("2025", date(2025, 1, 1), date(2026, 1, 1)), ("2026", date(2026, 1, 1), date(2026, 2, 28)))
MIN_STAKE, MARGIN = Decimal("0.5"), Decimal("0.04")      # the smallest stake of the bot's settings; the margin is an estimate


@dataclass(frozen=True)
class Cost:
    name: str
    slip: Decimal = Decimal(0)                  # pips, against, each side
    spread: float = 1.0
    night: Decimal = Decimal(0)                 # pips a night
    min_stake: Decimal = MIN_STAKE


COSTS = {c.name: c for c in (
    Cost("recorded"), Cost("slip", slip=Decimal("0.5")), Cost("spread", spread=1.5), Cost("night", night=Decimal("1.5")),
    Cost("combined", Decimal("0.5"), 1.5, Decimal("1.5")), Cost("small_stake", min_stake=Decimal("0.01")))}


def ns(t: datetime) -> int:
    return int(t.timestamp()) * NS + t.microsecond * 1000


def when(n: int) -> datetime:
    return datetime.fromtimestamp(n // NS, UTC) + timedelta(microseconds=n % NS // 1000)


def nights(a: datetime, b: datetime) -> int:
    """Nights charged between two moments: each 22:00 London, three on a Wednesday."""
    n, d = 0, a.astimezone(UK).date()
    while True:
        at = datetime.combine(d, time(22), UK)
        if at >= b:
            return n
        if at >= a and d.weekday() < 5:
            n += 3 if d.weekday() == 2 else 1
        d += timedelta(days=1)


class Book_:
    """The pretend broker: fills on the tick it is given, never better."""

    def __init__(self, cost: Cost):
        self.cost, self.quote, self.cash, self.n = cost, None, EQUITY, 0

    def open(self, p: Any, size: Decimal, bid: Decimal, offer: Decimal, t: datetime) -> Any:
        from trading.portfolio_runtime import Answer
        self.n += 1
        up = p.side == "buy"
        return Answer(True, offer + self.cost.slip if up else bid - self.cost.slip, size, f"R{self.n}")

    def close(self, p: Any, why: str, t: datetime) -> Any:
        from trading.portfolio_runtime import Answer
        return Answer(True, self.out(p, self.quote[0] if p.sign > 0 else self.quote[1]))

    def amend(self, p: Any, stop: Decimal, t: datetime) -> Any:
        from trading.portfolio_runtime import Answer
        bid, offer = self.quote
        if p.sign * ((bid if p.sign > 0 else offer) - stop) <= 0:
            return Answer(False, why="the stop is past the price")
        return Answer(True, stop)

    def out(self, p: Any, level: Decimal) -> Decimal:
        return level - p.sign * self.cost.slip


class Run:
    def __init__(self, feed: dict, profile: Any, cost: Cost, ticks: Any, plain: bool = False):
        from config.settings_loader import load_settings
        from market_structure.pair_assessment import PairAssessment
        from prices.calendar import MarketHours
        self.feed, self.p, self.cost, self.ticks, self.plain = feed, profile, cost, ticks, plain
        self.s = load_settings(switches_from=Path(__file__).parents[1] / "deploy/rebuild_v115.env.example").for_pair("GBPUSD")
        self.hours = MarketHours(self.s.market_hours)
        self.a = PairAssessment(self.s, self.hours)
        self.news = feed["news"]
        self.i = 0
        self.rt: Any = None

    def _news(self, pair: str, t: datetime) -> list:
        return self.news.get(t.astimezone(UTC).date(), []) + self.news.get(t.astimezone(UTC).date() + timedelta(days=1), [])

    def begin(self) -> None:
        from trading.portfolio import Book, Session, Spec
        from trading.portfolio_runtime import Runtime
        spec = Spec("GBPUSD", "REPLAY", Decimal("0.0001"), Decimal(self.s.market.points_per_pip), self.cost.min_stake, None,
                    Decimal(4), MARGIN)
        self.broker = Book_(self.cost)
        self.rt = Runtime(self.p, {"GBPUSD": self.a}, Book(self.p, {"GBPUSD": spec}, EQUITY, lambda c: Decimal(1)),
                          Session(self.p, lambda t: self.hours.session(t)[1], self._news), self.broker)
        self.best: dict = {}
        self.daily: dict = {}
        self.trades: list = []
        self.signals: list = []
        self.low = self.top = EQUITY
        self.dd = (Decimal(0), None)
        self.busy_until = 0

    # ---- prices -----------------------------------------------------------------------------------------------------------

    def q(self, i: int) -> tuple:
        return Decimal(int(self.ticks.bid[i])) / 10, Decimal(int(self.ticks.offer[i])) / 10

    def give(self, i: int) -> None:
        """The runtime sees tick i."""
        b, o = self.q(i)
        self.broker.quote = (b, o)
        n = len(self.rt.closed)
        had = self.rt.positions.get("GBPUSD")
        self.rt.on_quote(when(int(self.ticks.t[i])), "GBPUSD", b, o)
        self._book(n)
        now = self.rt.positions.get("GBPUSD")
        if now is not None and now is not had and (had is None or now.key != had.key):
            self.best[now.key] = [0, 0]

    def _book(self, n: int) -> None:
        for r in self.rt.closed[n:]:
            sign = 1 if r["direction"] == "up" else -1
            k = nights(r["opened"], r["closed"])
            pips = sign * (r["level"] - r["entry"])
            gbp = (pips - k * self.cost.night) * r["size"]
            self.broker.cash += gbp
            hi, lo = self.best.pop(r["key"], (0, 0))
            self.trades.append({
                "id": r["key"], "movement": r["movement"], "strategy": r["strategy"], "kind": r["kind"], "direction": r["direction"],
                "opened": r["opened"].isoformat(), "closed": r["closed"].isoformat(), "entry": str(r["entry"]), "exit": str(r["level"]),
                "size": str(r["size"]), "pips": str(pips), "nights": k, "gbp": str(gbp), "first_stop_pips": str(sign * (r["entry"] - r["first_stop"])),
                "why": r["why"], "mfe": hi / 10, "mae": lo / 10})

    def advance(self, end: int) -> None:
        """The held position's own prices up to `end` (not included): its stop, its target, its profit lock."""
        t = self.ticks
        j = int(np.searchsorted(t.t, end))
        while self.i < j:
            p = self.rt.positions.get("GBPUSD")
            if p is None:
                break
            closing = "GBPUSD" in self.rt.pending           # asked for, and going out at `due`: until then its stop still works
            top = min(j, int(np.searchsorted(t.t, self.due))) if closing and self.due else j
            if self.i >= top:
                return
            up = p.sign > 0
            px = (t.bid if up else t.offer)[self.i:top]
            stop = int(p.stop * 10)
            hits = [(k, w) for k, w in ((self._first(px <= stop if up else px >= stop), "stop"),
                                        (None if p.target is None else self._first(px >= int(p.target * 10) if up else px <= int(p.target * 10)), "target"),
                                        (None if p.lock is None or closing else self._lock(p, px), "lock")) if k is not None]
            k, w = min(hits, default=(None, None), key=lambda x: x[0])
            seen = px if k is None else px[:k + 1]
            e, m = int(p.entry * 10), self.best.setdefault(p.key, [0, 0])
            hi, lo = (int(seen.max()) - e, int(seen.min()) - e) if up else (e - int(seen.min()), e - int(seen.max()))
            m[0], m[1] = max(m[0], hi), min(m[1], lo)
            if k is None:
                self.i = top
                if top < j:
                    return
                break
            i = self.i + k
            b, o = self.q(i)
            at = when(int(t.t[i]))
            self.i = i + 1
            if w == "lock":
                self.rt.lock_check(at, "GBPUSD", b, o)
                if self.rt.pending:
                    self.soon(int(t.t[i]))
                continue
            n = len(self.rt.closed)
            level = self.broker.out(p, b if up else o) if w == "stop" else p.target
            self.rt.flat(p, at, level, "BROKER_STOP" if w == "stop" else "TARGET")
            self._book(n)
        self.i = max(self.i, j)

    @staticmethod
    def _first(x: Any) -> int | None:
        k = int(np.argmax(x))
        return k if x[k] else None

    def _lock(self, p: Any, px: Any) -> int | None:
        won = (px - int(p.entry * 10)) * p.sign
        return self._first(won <= p.lock[1] * 10 if p.key in self.rt.armed else won >= p.lock[0] * 10)

    def soon(self, now: int) -> None:
        """What waits goes on the first tick a second later (its own stop may be hit before)."""
        self.due = min(self.due, now + DELAY) if self.due else now + DELAY

    # ---- time ---------------------------------------------------------------------------------------------------------------

    def until(self, end: int) -> None:
        """All ticks before `end`: the native triggers, what waits, and the held position."""
        tr = self.feed["triggers"]
        while True:
            nxt = end
            if self.k < len(tr) and tr[self.k][0] < nxt:
                nxt = tr[self.k][0]
            if self.due and self.due < nxt:
                nxt = self.due
            if nxt >= end:
                self.advance(end)
                if self.due and self.due < end:
                    continue
                return
            before = self.due
            self.advance(nxt)
            if self.due and self.due != before and self.due < nxt:
                continue
            if self.due and nxt == self.due:
                self.due = 0
                if self.i < len(self.ticks.t):
                    if self.ticks.t[self.i] >= end:             # no tick yet: it waits for the next one
                        self.due = int(self.ticks.t[self.i])
                        return self.advance(end)
                    self.i += 1
                    self.give(self.i - 1)
                    if self.rt.busy:
                        self.soon(int(self.ticks.t[self.i - 1]))
                continue
            t, name, d, trigger, stop, target, lock = tr[self.k]
            self.k += 1
            if "intraday" in self.p.top.models:
                self.rt.on_trigger(when(t), "GBPUSD", name, d, trigger, stop, target, lock)
                if self.rt.busy:
                    self.soon(t)

    def mark(self, t: datetime) -> None:
        eq = self.broker.cash
        p = self.rt.positions.get("GBPUSD")
        if p is not None and self.i:
            b, o = self.q(self.i - 1)
            eq += (p.sign * ((b if p.sign > 0 else o) - p.entry) - nights(p.opened, t) * self.cost.night) * p.size
        self.rt.mark(t, eq)
        self.top = max(self.top, eq)
        down = (self.top - eq) / self.top
        if down > self.dd[0]:
            self.dd = (down, t.isoformat())
        self.daily[t.astimezone(UK).date().isoformat()] = eq

    def go(self) -> dict:
        five, hourly = self.feed["five"], self.feed["hourly"]
        out, h, week, self.k, self.due = {}, 0, None, 0, 0
        cross = self.feed["cross"]
        for name, first, last in PERIODS:
            a = datetime.combine(first, time(), UTC)
            b = datetime.combine(last, time(), UTC)
            started = False
            for x in range(self.at if hasattr(self, "at") else 0, len(five)):
                end, close, hist, row = five[x]
                if end > b:
                    self.at = x
                    break
                if end >= a and not started:
                    self.begin()
                    started, week = True, None
                if started:
                    w = self.hours.session(end - timedelta(minutes=5))
                    if w != week:
                        if week is not None:
                            self.until(ns(week[1]))
                        week = w
                        self.ticks.week(*w)
                        self.i, self.due = 0, 0
                        while self.k < len(self.feed["triggers"]) and self.feed["triggers"][self.k][0] < ns(w[0]):
                            self.k += 1
                    if self.i == 0 and len(self.ticks.t):
                        b0, o0 = self.q(0)
                        self.rt.quotes.setdefault("GBPUSD", (end, b0, o0))
                    self.until(ns(end))
                    if self.i:
                        q = self.q(self.i - 1)
                        self.rt.quotes["GBPUSD"] = (end, *q)
                        self.broker.quote = q
                self.a.five(end, close, row, hist)
                hour = False
                while h < len(hourly) and hourly[h].end <= end:
                    self.a.hour(hourly[h], cross[h])
                    hour = hourly[h].end == end
                    h += 1
                if not started:
                    continue
                self.mark(end)
                self.rt.on_five(end, "GBPUSD")
                if hour:
                    self.rt.on_hour(end, ["GBPUSD"])
                if self.rt.busy or "GBPUSD" in self.rt.positions:
                    self.soon(ns(end))
            else:
                self.at = len(five)
            if started:
                self.until(ns(week[1]))
                p = self.rt.positions.get("GBPUSD")
                out[name] = {"trades": self.trades, "daily": {k: str(v) for k, v in self.daily.items()}, "cash": str(self.broker.cash),
                             "max_drawdown": [str(self.dd[0]), self.dd[1]], "halted": self.rt.book.halted,
                             "open": None if p is None else {"id": p.key, "entry": str(p.entry), "size": str(p.size), "stop": str(p.stop)},
                             "events": [r for r in self.rt.rows if r["event"] not in ("sending",)]}
        return out


def load_feed(path: Path) -> dict:
    with path.open("rb") as f:
        return pickle.load(f)


def main(argv: list[str]) -> int:
    from config import profile as pf
    from financial.market import Ticks
    feed, out, name, cost = Path(argv[0]), Path(argv[1]), argv[2], COSTS[argv[3]]
    done = out / f"{name}.{cost.name}.json"
    if done.exists():
        return 0
    p = pf.load(name)
    f = load_feed(feed)
    got = Run(f, p, cost, Ticks(spread=cost.spread)).go()
    done.with_suffix(".part").write_text(json.dumps({"profile": name, "sha256": p.sha256, "cost": {k: str(v) for k, v in cost.__dict__.items()},
                                                     "feed": f["about"], "periods": got}))
    done.with_suffix(".part").rename(done)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
