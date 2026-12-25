"""Profiles over the seven pairs' recorded market, on one shared account: python -m financial.seven.replay ROOT PROFILE.COST ...

Each profile and cost has its own runtime, account and pretend broker; they read the same assessments, so all are run in one pass. Every
decision is made on what had finished by then and goes on the first real quote at least DELAY after it. Events of all the pairs are taken in
the order of time. A stop fills at the first quote at or past it, at that quote's price; a target at its own price. The spread is the
recorded one. Financing is not known: the nights are counted, and `night` charges an assumed amount. Each period starts flat with the same
money; the readings are carried on, and what is open at a period's end is marked, not closed."""
from __future__ import annotations

import gzip
import json
import pickle
import sys
from bisect import bisect_left
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np

from financial.replay import COSTS, DELAY, EQUITY, UK, Book_, Cost, nights, ns, when
from financial.seven.market import SEVEN, Dollar, Ticks, hours, news, settings

UTC = timezone.utc
PERIODS = (("2024", date(2024, 1, 8), date(2025, 1, 1)), ("2025", date(2025, 1, 1), date(2026, 1, 1)), ("2026", date(2026, 1, 1), date(2026, 10, 31)))
MARGIN = {"AUDUSD": Decimal("0.05"), "NZDUSD": Decimal("0.05")}          # an estimate, as the others' 0.04
MIN_STOP = Decimal(4)


class Shared:
    """What every run reads: the pairs' assessments, stepped once, and this week's ticks."""

    def __init__(self, root: Path, pairs: tuple = SEVEN):
        from market_structure.context_assessment import ContextAssessment
        self.root, self.pairs = root, pairs
        s = {p: settings(p) for p in pairs}
        self.hours = hours(s[pairs[0]])
        self.a = {p: ContextAssessment(s[p], self.hours) for p in pairs}
        for p in pairs:
            for c in pickle.loads((root / "feed" / p / "before.pkl").read_bytes()):
                self.a[p].hour(c)
        self.about = {p: json.loads((root / "feed" / p / "about.json").read_text()) for p in pairs}
        self.dollar = Dollar({p: pickle.loads((root / "feed" / p / "closes.pkl").read_bytes()) for p in SEVEN})
        got, self.news_missing = news(pairs, datetime(2023, 12, 1, tzinfo=UTC), datetime(2026, 11, 10, tzinfo=UTC))
        self.news: dict = {p: {} for p in pairs}
        for p, v in got.items():
            for at, name in v:
                self.news[p].setdefault(at.date(), []).append((at, name))
        self.ticks: dict = {}

    def near(self, pair: str, t: datetime) -> list:
        d = t.astimezone(UTC).date()
        return self.news[pair].get(d, []) + self.news[pair].get(d + timedelta(days=1), [])

    def quotes(self, pair: str, spread: float, week: tuple) -> Ticks:
        x = self.ticks.setdefault((pair, spread), Ticks(pair, spread))
        x.week(*week)
        return x


class Run:
    def __init__(self, sh: Shared, name: str, profile: Any, cost: Cost, out: Path):
        self.sh, self.name, self.p, self.cost, self.out = sh, name, profile, cost, out
        self.pairs = tuple(x for x in sh.pairs if x in profile.top.execution_allowlist)
        from trading.movement_campaign import sources
        self.reads = set(sources(profile.campaign) if "campaign" in profile.top.models else ()) | set(
            sources(profile.intraday) if "intraday" in profile.top.models else ())
        self.results: dict = {}
        self.rt: Any = None
        self.log = gzip.open(out / f"{name}.{cost.name}.decisions.jsonl.gz.part", "wt", compresslevel=3) if cost.name == "recorded" else None

    def begin(self, period: str) -> None:
        from trading.movement_campaign import MovementRuntime
        from trading.portfolio import Book, Session, Spec
        self.period = period
        specs = {x: Spec(x, "REPLAY", Decimal("0.01") if x.endswith("JPY") else Decimal("0.0001"), Decimal(1), self.cost.min_stake, None, MIN_STOP,
                         MARGIN.get(x, Decimal("0.04"))) for x in self.pairs}
        self.brokers = {}
        self.broker = Broker(self.cost)
        self.rt = MovementRuntime(self.p, {x: self.sh.a[x] for x in self.pairs}, Book(self.p, specs, EQUITY, lambda c: Decimal(1)),
                                  Session(self.p, lambda t: self.sh.hours.session(t)[1], self.sh.near), self.broker, dollar=self.sh.dollar)
        self.i = dict.fromkeys(self.pairs, 0)
        self.due: dict = {}
        self.best, self.daily, self.trades, self.why = {}, {}, [], {}
        self.top, self.dd = EQUITY, (Decimal(0), None)
        self.signals = 0
        self.hit: dict = {}
        self.flat_marked = False

    def week(self, w: tuple) -> None:
        self.t = {x: self.sh.quotes(x, self.cost.spread, w) for x in self.pairs}
        self.i = dict.fromkeys(self.pairs, 0)
        self.due, self.hit = {x: ns(w[0]) for x in self.pairs if self.waits(x) or x in self.rt.positions}, {}

    def waits(self, x: str) -> bool:
        return x in self.rt.pending or x in self.rt.amend or bool(self.rt.waiting.get(x))

    def soon(self, x: str, now: int) -> None:
        self.due[x] = min(self.due.get(x, now + DELAY), now + DELAY)

    def q(self, x: str, i: int) -> tuple:
        t = self.t[x]
        return Decimal(int(t.bid[i])) / 10, Decimal(int(t.offer[i])) / 10

    # ---- the held position -------------------------------------------------------------------------------------------------------

    def scan(self, x: str, j: int) -> tuple | None:
        """The first tick from here to j at which the position's stop, target or profit lock is reached: (tick, what)."""
        p, i, t = self.rt.positions[x], self.i[x], self.t[x]
        if i >= j:
            return None
        up = p.sign > 0
        px = (t.bid if up else t.offer)[i:j]
        stop, found = int(p.stop * 10), []
        tests = [(px <= stop if up else px >= stop, 0)]
        if p.target is not None:
            g = int(p.target * 10)
            tests.append((px >= g if up else px <= g, 1))
        if p.lock is not None and x not in self.rt.pending:
            won = (px - int(p.entry * 10)) * p.sign
            tests.append((won <= p.lock[1] * 10 if p.key in self.rt.armed else won >= p.lock[0] * 10, 2))
        for hit, w in tests:
            k = int(np.argmax(hit))
            if hit[k]:
                found.append((i + k, w))
        return min(found) if found else None

    def seen(self, x: str, j: int) -> None:
        """The position has lived through the ticks up to j (not included)."""
        i, p = self.i[x], self.rt.positions.get(x)
        if p is not None and j > i:
            px = (self.t[x].bid if p.sign > 0 else self.t[x].offer)[i:j]
            e, m = int(p.entry * 10), self.best.setdefault(p.key, [0, 0])
            hi, lo = (int(px.max()) - e, int(px.min()) - e) if p.sign > 0 else (e - int(px.min()), e - int(px.max()))
            m[0], m[1] = max(m[0], hi), min(m[1], lo)
        self.i[x] = max(i, j)

    def _book(self, n: int) -> None:
        for r in self.rt.closed[n:]:
            sign = 1 if r["direction"] == "up" else -1
            k = nights(r["opened"], r["closed"])
            pips = sign * (r["level"] - r["entry"])
            gbp = (pips - k * self.cost.night) * r["size"]
            self.broker.cash += gbp
            hi, lo = self.best.pop(r["key"], (0, 0))
            self.trades.append({
                "id": r["key"], "pair": r["pair"], "movement": r["movement"], "strategy": r["strategy"], "source": r["kind"], "direction": r["direction"],
                "opened": r["opened"].isoformat(), "closed": r["closed"].isoformat(), "entry": str(r["entry"]), "exit": str(r["level"]),
                "size": str(r["size"]), "pips": str(pips), "nights": k, "gbp": str(gbp), "first_stop_pips": str(sign * (r["entry"] - r["first_stop"])),
                "why": r["why"], "mfe": hi / 10, "mae": lo / 10} | self.why.pop(r["key"], {}))
            self.flat_marked = False
        del self.rt.closed[:]

    # ---- time ----------------------------------------------------------------------------------------------------------------------------

    def until(self, end: int, triggers: list) -> None:
        """Everything before `end`, in the order of time over all pairs. `triggers`: (ns, pair's place, pair, trigger row)."""
        mine = [x for x in triggers if x[3][1] in self.reads and x[2] in self.i]
        if not mine and not self.rt.positions and not any(t < end for t in self.due.values()):
            return
        k, stop = 0, {x: int(np.searchsorted(self.t[x].t, end)) for x in self.pairs}
        hit: dict = {}
        while True:
            best = None
            for n, x in enumerate(self.pairs):
                if x in self.rt.positions:
                    if x not in hit:
                        hit[x] = self.scan(x, stop[x])
                    if hit[x] is not None:
                        c = (int(self.t[x].t[hit[x][0]]), 0, n, x, hit[x])
                        best = c if best is None or c < best else best
                if x in self.due:
                    j = max(self.i[x], int(np.searchsorted(self.t[x].t, self.due[x])))
                    if j < stop[x]:
                        c = (int(self.t[x].t[j]), 1, n, x, (j, 0))
                        best = c if best is None or c < best else best
            if k < len(mine) and (best is None or mine[k][0] < best[0]):
                t, _, x, r = mine[k]
                k += 1
                self.signals += 1
                self.rt.on_trigger(when(t), x, *r[1:])
                if self.waits(x):
                    self.soon(x, t)
                continue
            if best is None:
                break
            at, kind, _, x, (j, w) = best
            b, o = self.q(x, j)
            t = when(at)
            self.seen(x, j + 1)
            hit.pop(x, None)
            if kind == 0:
                p = self.rt.positions[x]
                if w == 2:
                    self.rt.lock_check(t, x, b, o)
                    if x in self.rt.pending:
                        self.soon(x, at)
                    continue
                self.rt.flat(p, t, self.broker.out(p, b if p.sign > 0 else o) if w == 0 else p.target, "BROKER_STOP" if w == 0 else "TARGET")
                self._book(0)
                self.due.pop(x, None)
                if self.waits(x):
                    self.soon(x, at)
                continue
            self.due.pop(x)
            self.broker.quote = (b, o)
            self.rt.on_quote(t, x, b, o)
            self._book(0)
            if self.waits(x):
                self.soon(x, at)
        for x in self.rt.positions:
            self.seen(x, stop[x])
        self.last = stop

    def step(self, t: datetime, pairs: list, hourly: list) -> None:
        """After the candles that finished at t were given to the assessments."""
        rt = self.rt
        self.mark(t)
        for x in [x for x in rt.positions if x in pairs]:
            if self.i[x]:
                rt.quotes[x] = (t, *self.q(x, self.i[x] - 1))
            rt.on_five(t, x)
        if hourly and (rt.positions or rt.failed):
            rt.on_hour(t, [x for x in hourly if x in self.i])
        for x in rt.positions:
            self.soon(x, ns(t))
        if rt.rows:
            self.drain()

    def mark(self, t: datetime) -> None:
        day = t.astimezone(UK).date()
        if not self.rt.positions and self.flat_marked and day == self.rt.book.day:
            return
        eq = self.broker.cash
        for x, p in self.rt.positions.items():
            i = self.i[x]
            if i:
                b, o = self.q(x, i - 1)
                eq += (p.sign * ((b if p.sign > 0 else o) - p.entry) - nights(p.opened, t) * self.cost.night) * p.size
            else:
                eq += p.sign * (self.rt.quotes[x][1 if p.sign > 0 else 2] - p.entry) * p.size
        self.rt.mark(t, eq)
        self.top = max(self.top, eq)
        down = (self.top - eq) / self.top
        if down > self.dd[0]:
            self.dd = (down, t.isoformat())
        self.daily[day.isoformat()] = eq
        self.flat_marked = not self.rt.positions

    def drain(self) -> None:
        """The runtime's journal goes to the file; what a trade was opened on stays with the trade."""
        for r in self.rt.rows:
            e = r["event"]
            if e == "sending":
                self.why[r["key"]] = {"record": r["premise"]["record"], "bid": r["bid"], "offer": r["offer"]}
            if e in ("sending", "opened", "not opened", "refused"):
                self.rt.record.pop(r.get("signal") or r.get("key"), None)
            if self.log is not None:
                self.log.write(json.dumps({"period": self.period} | r, separators=(",", ":")) + "\n")
        del self.rt.rows[:]

    def finish(self) -> None:
        if self.rt.rows:
            self.drain()
        opened = []
        for x, p in self.rt.positions.items():
            q = self.rt.quotes[x]
            opened.append({"id": p.key, "pair": x, "entry": str(p.entry), "size": str(p.size), "stop": str(p.stop), "quote": [str(q[1]), str(q[2])],
                           "gbp": str(p.sign * (q[1 if p.sign > 0 else 2] - p.entry) * p.size)})
        self.results[self.period] = {"trades": self.trades, "daily": {k: str(v) for k, v in self.daily.items()}, "cash": str(self.broker.cash),
                                     "max_drawdown": [str(self.dd[0]), self.dd[1]], "halted": self.rt.book.halted, "signals": self.signals, "open": opened}

    def write(self) -> None:
        done = self.out / f"{self.name}.{self.cost.name}.json"
        if self.log is not None:
            self.log.close()
            Path(self.log.name).rename(self.out / f"{self.name}.{self.cost.name}.decisions.jsonl.gz")
        part = done.with_suffix(".part")
        part.write_text(json.dumps({"profile": self.name, "sha256": self.p.sha256, "cost": {k: str(v) for k, v in self.cost.__dict__.items()},
                                    "feed": self.sh.about, "news_not_covered": self.sh.news_missing, "periods": self.results}))
        part.rename(done)


class Broker(Book_):
    pass


def go(sh: Shared, runs: list[Run], periods: tuple = PERIODS, stop: datetime | None = None) -> None:
    pairs, order = sh.pairs, {x: n for n, x in enumerate(sh.pairs)}
    names = sorted({f.stem for x in pairs for f in (sh.root / "feed" / x).glob("20*.pkl")})
    bounds = [(n, datetime.combine(a, time(), UTC), datetime.combine(b, time(), UTC)) for n, a, b in periods]
    at = 0                                          # the period now, or the one to come
    running = False
    for w in names:
        got = {x: pickle.loads(f.read_bytes()) for x in pairs if (f := sh.root / "feed" / x / f"{w}.pkl").exists()}
        five: dict = {}
        for x, g in got.items():
            for c, h, r in g["five"]:
                five.setdefault(c.end, []).append((x, c, h, r))
        hourly = {x: {c.end: c for c in g["hourly"]} for x, g in got.items()}
        trig = sorted((r[0], order[x], x, r) for x, g in got.items() for r in g["triggers"])
        starts, week = [r[0] for r in trig], None
        k = 0
        for end in sorted(five):
            if at < len(bounds) and running and end > bounds[at][2] or stop is not None and end > stop:
                for r in runs:
                    r.finish()
                running, at = False, at + 1
                if stop is not None and end > stop:
                    return
            if at < len(bounds) and not running and end >= bounds[at][1] and end <= bounds[at][2]:
                for r in runs:
                    r.begin(bounds[at][0])
                running, week = True, None
            if running:
                if week is None:
                    week = sh.hours.session(end - timedelta(minutes=5))
                    k = bisect_left(starts, ns(end - timedelta(minutes=5)))
                    for r in runs:
                        r.week(week)
                e = ns(end)
                j = bisect_left(starts, e, k)
                for r in runs:
                    r.until(e, trig[k:j])
                k = j
            hour = []
            for x, c, h, row in five[end]:
                sh.a[x].candle(c, row, h)
            for x in pairs:
                c = hourly.get(x, {}).pop(end, None)
                if c is not None:
                    sh.a[x].hour(c)
                    hour.append(x)
            if running:
                now = [x for x, *_ in five[end]]
                for r in runs:
                    r.step(end, now, hour)
        if running and week is not None:
            for r in runs:                          # what the week's last quotes still did
                r.until(ns(week[1]), trig[k:])
                r.mark(week[1])
                if r.rt.rows:
                    r.drain()
    if running:
        for r in runs:
            r.finish()


def main(argv: list[str]) -> int:
    from config import profile as pf
    root = Path(argv[0])
    out = root / "runs"
    out.mkdir(exist_ok=True)
    want = [x.rsplit(".", 1) for x in argv[1:] if not (out / f"{x}.json").exists()]
    if not want:
        return 0
    sh = Shared(root)
    runs = [Run(sh, n, pf.load(n, pf.FOLDER_2), COSTS[c], out) for n, c in want]
    go(sh, runs)
    for r in runs:
        r.write()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
