"""The one movement and opportunity decision, at the order, for every strategy (specification v1.15 sections 3 to 5).

    market recognition    market_structure/htf.py (one five-scale structure), h4_direction.py, channel.py, cross.py
    movement assessment   market_structure/lifecycle.py, pma/direction.py
    opportunity           pma/opportunity.py, pma/room.py
    this module           holds them together, live and in a tick replay alike, and answers "may this order go?"

The order sender asks judge() with the executable quote and the actual first stop. No strategy goes round it: STP
structural, the direct price movement and the tick strategies included. It has no switch. Anything it needs and does
not have is "not ready": no order. It opens nothing and closes nothing."""
from __future__ import annotations

import copy
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from market_structure.h4_direction import four_hours
from market_structure.dominant import FIRST, REVERSAL, dominant, role
from market_structure.htf import raw_fact
from market_structure.lifecycle import Lifecycle, M5Fact
from strategies.common import (ASIAN_RANGE_BREAKOUT, BREAKOUT, DIRECT_MOVEMENT, EMA_PULLBACK, LEVEL_REVERSAL, LSR, MOMENTUM, RANGE_TRADE,
                               SLOW_GRIND, STP_STRUCTURAL, TICK_STRATEGIES)

UTC = timezone.utc
FIVE = timedelta(minutes=5)
log = logging.getLogger("autobot.trading.authority")

WANT = {"buy": "up", "sell": "down"}
# A strategy that joins a movement: refused when the confirmed movement is the other way. The range trade keeps the same
# rule (owner, 21 December 2026: "Unresolved admits; contradicted refuses"). The others enter on their own confirmed
# rejection, which is itself the evidence of a developing turn (policy P2).
JOINS = (SLOW_GRIND, EMA_PULLBACK, BREAKOUT, ASIAN_RANGE_BREAKOUT, DIRECT_MOVEMENT, MOMENTUM, RANGE_TRADE)
# pma/opportunity.py's 0.5 calculation, where it already applied (owner, 22 December 2026), and the direct model
MINIMUM_REWARD = (SLOW_GRIND, EMA_PULLBACK, RANGE_TRADE, BREAKOUT, DIRECT_MOVEMENT, LSR, MOMENTUM)
PLANNER_H4 = "4-hour invalidation"          # pma/opportunity.py's source name for the planner's reading: diagnostic only


def mandatory(engine: Any) -> bool:
    """Every engine that can send an order on live prices. A replay of finished candles has no quotes to judge."""
    return not engine.replay


def operational(settings: Any) -> Any:
    """The settings with the shared assessment on. It is not a choice in .env: a missing line cannot remove it."""
    s, sw = object.__new__(type(settings)), copy.copy(settings.switches)
    s.__dict__.update(settings.__dict__)                # (copy.copy would ask its __getattr__ before it has a base)
    for name in ("pma_directional_assessment", "pma_directional_validation", "pma_validation_slow_grind",
                 "pma_validation_range_trade"):
        object.__setattr__(sw, name, True)
    s.__dict__["switches"] = sw
    return s


def at_the_order(*_: Any) -> dict:
    """What the strategies' own step is told: the movement is judged once, on the quote the order would get."""
    return {"basis": "shared movement assessment", "outcome": "supported", "why": "judged once, at the order",
            "membership": None, "movement_status": None}


class Owned:
    """The planner's file with each plan's owner from the shared hierarchy. The planner's own label decides nothing."""

    def __init__(self, source: Any, authority: "Authority"):
        self.source, self.authority = source, authority
        self._key = self._state = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self.source, name)

    def _own(self, state: dict | None) -> dict | None:
        if state is None:
            return None
        d = self.authority.dominant["direction"]
        basis = self.authority.dominant.get("scale")
        # Use the confirmed H4 movement to classify a plan only when both
        # parent assessments are available but neither has a direction.
        # This is not a new Weekly/Daily parent or a countertrend exemption.
        from trading.entry_policy import enabled
        if d is None and enabled(getattr(self.authority, "e", None)):
            rows = self.authority.rows
            if all((rows.get(tf) or {}).get("provider_decision") is not None for tf in ("1w", "1d")):
                h = self.authority.h4.reading()
                if h["ready"] and h["direction"] in ("up", "down"):
                    d, basis = h["direction"], "4h local ownership"
        # An H1 correction can reverse *towards* the parent direction. It is
        # a reversal at the hourly scale, not a change of the dominant trend.
        # Keep STP ownership unchanged; this additionally labels the native
        # hourly bounce's eligibility, never its countertrend risk or room.
        h1 = (getattr(self.authority, "rows", {}).get("1h") or {}).get("direction")
        correction_reversal = (enabled(getattr(self.authority, "e", None))
                               and d in ("up", "down") and h1 in ("up", "down") and d != h1)
        if self._key is None or self._key[0] is not state or self._key[1:] != (d, basis, h1, correction_reversal):
            self._key = (state, d, basis, h1, correction_reversal)
            self._state = state | {"opportunities": [
                o | {"shared_role": role(d, str(o.get("trade"))), "shared_ownership_basis": basis,
                     "shared_hourly_correction_reversal": (correction_reversal
                          and role(d, str(o.get("trade"))) == "first direction")} if isinstance(o, dict) else o
                for o in state.get("opportunities") or []]}
        return self._state

    def current(self) -> dict | None:
        return self._own(self.source.current())

    def state_at(self, t: datetime | None = None) -> dict | None:
        return self._own(self.source.state_at(t))


FAILED = "movement of a trade failed"                    # the journal's row (Authority.trade_failed)


def journal(book: Any, idea: Any, at: datetime) -> dict | None:
    """The journal row of the one decision the order sender asked for this order: every order path writes it."""
    got = (getattr(idea, "context", None) or {}).get("execution_assessment")
    if got is not None:
        book.decision("movement assessment at send", at, strategy=idea.strategy, direction=idea.direction, **got)
    return got


class Authority:
    def __init__(self, engine: Any):
        from market_structure.channel import H1Channel
        from market_structure.h4_direction import H4Direction
        from prices.hourly_chart import HourlyChart
        from strategies.flat_guard import FlatGuard
        self.e, self.s = engine, engine.s
        self.pip = Decimal(self.s.market.points_per_pip)
        self.side = self.s.chart.price
        self.life = Lifecycle()
        self.h4 = H4Direction(self.side)
        self.h1 = H1Channel(self.pip)
        self.chart = HourlyChart(self.s)
        self.guard = FlatGuard(self.s, lambda a, b: any(True for _ in self.chart.hours_.open_slots(a, b)))
        self.dominant = dominant(None, None)
        self.rows: dict = {}
        self.cross_pairs: dict | None = None
        self.hours: list = []                       # finished hourly candles, for the swings
        self.swings: list = []
        self.day: Any = None
        self.loaded = False
        self.rebuilt = False
        self.error: str | None = None
        self.last: dict | None = None
        self._shown: Any = None                     # what the dashboard shows, and since when

    # ---- history: every start and restart -------------------------------------------------------------------------

    def start(self, now: datetime) -> None:
        """Mandatory warm-up from the stored candles: the 4-hour direction, the H1 channel, the hourly band, the flat
        guard. The 5-minute structure warms up on the recorder's thread; the lifecycle is rebuilt when it is ready."""
        from analyser.indicators import last_candles
        store = self.e.store
        hours = sorted((c for c in last_candles(store, "1h", now, 20_000) if c.end <= now), key=lambda c: c.start)
        self.h4.feed(four_hours(hours, self.side, self.chart.hours_.open_slots, now))
        for c in hours:
            self._hour(c)
        self._read_swings()
        for c in last_candles(store, "5m", now, 40 * 12):
            self.chart.add(c)
        self.day = self._day(now)
        self.guard.restore([h[0] for h in self.e.tracker.history], self._prices, now)
        self._cross(now)
        self.loaded = True

    def _hour(self, c: Any) -> None:
        self.h1.close(c.end, *(getattr(c, f"{self.side}_{k}") for k in ("high", "low", "close")))
        self.hours.append(c)
        del self.hours[:-int(self.s.ema_pullback.hourly_history_candles)]

    def _read_swings(self) -> None:
        """The hourly swings price has not gone past since (planner/structure.py, the existing 1-hour rule)."""
        from planner.structure import swings
        hi = lo = None
        after: dict = {}
        for c in reversed(self.hours):
            after[c.start] = (hi, lo)
            h, l = getattr(c, f"{self.side}_high"), getattr(c, f"{self.side}_low")
            hi, lo = h if hi is None else max(hi, h), l if lo is None else min(lo, l)
        self.swings = []
        for sw in swings(self.s, self.hours, "1h"):
            top, bottom = after[sw.candle_utc]
            intact = (top is None or top <= sw.price) if sw.kind == "high" else (bottom is None or bottom >= sw.price)
            if intact:
                self.swings.append((f"hourly swing {sw.kind} {sw.price}", sw.price))

    def _prices(self, a: datetime, b: datetime) -> list:
        """The stored chart-side ticks from a to b (after a restart: was the waiting break already used?)."""
        from strategies.ema_pullback.ticks import TickLogSource
        src = TickLogSource.for_settings(self.s)
        out: list = []
        for c in self.e.store.read_range("5m", a, b):
            for x in src(c) or ():
                t, p = (x.time, getattr(x, self.side)) if hasattr(x, "time") else (x[0], x[1])
                if a <= t <= b:
                    out.append((t, Decimal(str(p))))
        return out

    def _cross(self, now: datetime) -> None:
        """EUR/USD and USD/JPY: finished daily candles only. Never traded; missing is unresolved."""
        from market_structure.cross import PAIRS, compare
        from prices.store import CandleStore
        got = []
        for pair in PAIRS:
            folder = self.e.store.folder.parent / pair
            got.append([] if not folder.is_dir() else
                       CandleStore(folder, self.s.candles.compress_after_days).read_range("1d", now - timedelta(days=21), now))
        self.cross_pairs = compare(*got, now, self.side, timedelta(days=4))

    # ---- one finished candle, after the shared structure has taken it ----------------------------------------------

    def _day(self, t: datetime) -> Any:
        lt = t.astimezone(self.s.hours.timezone)
        return (lt.date(), lt.time() >= self.s.hours.close_all_trades_at)

    def clock(self, t: datetime) -> None:
        """The daily close, before anything else at the same moment."""
        day = self._day(t)
        if day != self.day:
            if self.day is not None:
                self.life.daily_close(t)
            self.day = day
        self.guard.clock(t)

    def _features(self, start: datetime) -> list:
        """The native features of the candle starting at `start` and the one before it."""
        hist = self.e.tracker.history
        for i in range(len(hist) - 1, -1, -1):
            if hist[i][0].candle.start == start:
                return [h[0] for h in hist[max(0, i - 1):i + 1]]
            if hist[i][0].candle.start < start:
                break
        return []

    @staticmethod
    def weakening(fs: list) -> tuple[str, ...]:
        """The directions whose native MACD histogram has contracted from the candle before."""
        if len(fs) < 2 or fs[0].macd_hist is None or fs[1].macd_hist is None:
            return ()
        a, b = fs[0].macd_hist, fs[1].macd_hist
        return ("up",) if a > 0 and b < a else ("down",) if a < 0 and b > a else ()

    def _fact(self, raw: dict) -> M5Fact:
        x = dict(raw)
        start = x.pop("start")
        return M5Fact(**x, weakening=self.weakening(self._features(start)))

    def trade_failed(self, at: datetime, direction: str, what: str, furthest: Decimal | None) -> None:
        """A trade's movement failed at a finished candle (section 4.4: not the loss, the reason): that direction is
        stopped for every strategy until fresh evidence. Written to the journal, from which a restart takes it again."""
        self._failed(at, direction, what, furthest)
        self.e.book.decision(FAILED, at, direction=direction, what=what, furthest=None if furthest is None else str(furthest))

    def _failed(self, at: datetime, direction: str, what: str, furthest: Decimal | None) -> None:
        if furthest is None:
            self.life.swing_lost(direction, at, what)
        else:
            self.life.passage(direction, at, what, furthest)

    def _journalled(self, since: datetime) -> list:
        """The trades' failures the journal holds since then, oldest first."""
        import json
        f = getattr(getattr(self.e, "book", None), "decisions_file", None)
        if f is None or not f.exists():
            return []
        with f.open(encoding="utf-8") as rows:
            got = [json.loads(x) for x in rows if f'"{FAILED}"' in x]
        out = [(datetime.fromisoformat(r["time_utc"].replace("Z", "+00:00")), r["direction"], r["what"],
                None if r["furthest"] is None else Decimal(r["furthest"])) for r in got if r["kind"] == FAILED]
        return sorted((x for x in out if x[0] >= since), key=lambda x: x[0])

    def _recovery_journal(self, since):
        """Confirmed Major recovery facts already recorded by the entry policy."""
        import json
        from trading.entry_policy import enabled, MAJOR_RECOVERED
        if not enabled(self.e):
            return []
        f = getattr(getattr(self.e, "book", None), "decisions_file", None)
        if f is None or not f.exists():
            return []
        with f.open(encoding="utf-8") as rows:
            got = [json.loads(x) for x in rows if f'"{MAJOR_RECOVERED}"' in x]
        result = []
        for r in got:
            if r.get("kind") != MAJOR_RECOVERED:
                continue
            at = datetime.fromisoformat(r["time_utc"].replace("Z", "+00:00"))
            if at >= since:
                result.append((at,r["direction"],datetime.fromisoformat(r["rejected_utc"]),Decimal(r["low"]),Decimal(r["high"])))
        return sorted(result, key=lambda x:x[0])

    def _rebuild(self) -> None:
        """The lifecycle as a run that never stopped would hold it: the same facts, in the same order."""
        self.life = Lifecycle()
        day = None
        ms = self.e.prospective._ms
        failed = self._journalled(ms.past[0]["at"]) if ms.past else []
        recoveries = self._recovery_journal(ms.past[0]["at"]) if ms.past else []
        events = sorted([(x[0], "failure", x) for x in failed] +
                        [(x[0], "recovery", x) for x in recoveries], key=lambda x:x[0])
        def apply(event):
            _, kind, x = event
            if kind == "failure":
                self._failed(*x)
            else:
                self.life.major_rejection(x[1],x[2],x[0],x[3],x[4])
        for raw in ms.past:
            while events and events[0][0] < raw["at"]:
                apply(events.pop(0))
            now = self._day(raw["at"])
            if day is not None and now != day:
                self.life.daily_close(raw["at"])
            day = now
            self.life.candle(self._fact(raw))
        for event in events:
            apply(event)
        self.day, ms.past, self.rebuilt = day, [], True

    def candle(self, c: Any) -> None:
        try:
            self._candle(c)
            self.error = None
        except Exception as ex:                             # noqa: BLE001 - not ready: no new order; exits go on
            if self.error is None:
                log.exception("The shared movement assessment failed on the candle ending %s: no new trade.", c.end)
            self.error = f"{type(ex).__name__}: {ex}"

    def _candle(self, c: Any) -> None:
        if not self.loaded:
            return
        self.clock(c.end)
        self.chart.add(c)
        fs = self._features(c.start)
        if fs:
            self.guard.candle(fs[-1])
        last = self.hours[-1].end if self.hours else c.end - timedelta(days=1)
        new = sorted((x for x in self.e.store.read_range("1h", last, c.end) if x.start >= last and x.end <= c.end),
                     key=lambda x: x.start)
        for x in new:
            self._hour(x)
        if new:
            self._read_swings()
            self.h4.feed(four_hours(self.hours[-12:], self.side, self.chart.hours_.open_slots, c.end))
            self._cross(c.end)
        pr = self.e.prospective
        ms = getattr(pr, "_ms", None)
        if ms is None:
            return
        self.rows = ms.assessment()
        self.dominant = dominant(self.rows["1w"]["direction"], self.rows["1d"]["direction"])
        if not self.rebuilt:
            if pr.warm_status()["state"] != "ready":
                return
            self._rebuild()
            if self.life.last is None or self.life.last.at < c.end:
                self.life.candle(self._fact(raw_fact(ms.ob, c, self.side)))
        else:
            self.life.candle(self._fact(raw_fact(ms.ob, c, self.side)))
        e = getattr(getattr(pr._context(), "regime", None), "last_edge", None)
        if e is not None and e.kind == "rejected":
            self.life.edge(e.edge, e.time_utc, e.extreme)
        self.life.channel(self.h1.candidate(), self.h1.early_at)
        from trading.entry_policy import recover_rejection
        recover_rejection(self, c.end, getattr(c, f"{self.side}_close"))

    # ---- readiness --------------------------------------------------------------------------------------------------

    def missing(self) -> list[str]:
        """Everything a new trade needs and that is not there yet (shown in the status)."""
        pr = self.e.prospective
        out = []
        if self.error is not None:
            out.append(f"the assessment failed ({self.error})")
        if not self.loaded:
            out.append("the stored history is not read yet")
        if pr.warm_status()["state"] != "ready" or not self.rebuilt:
            out.append(f"the 5-minute structure ({pr.warm_status()['state']})")
        for tf, name in (("1w", "Weekly"), ("1d", "Daily")):
            row = self.rows.get(tf)
            if row is None or row.get("provider_decision") is None:
                out.append(f"the {name} structure")
        if not self.h4.ready:
            out.append("the 4-hour Williams direction")
        if not self.h1.ready:
            out.append("the H1 channel")
        if self.guard.last is None or not self.guard.ready(self.guard.last):
            out.append("the 5-minute indicators")
        if pr._context() is None:
            out.append("the Market Context of the last finished candle")
        if pr.direction_now() is None:
            out.append("the current 5-minute movement")
        return out

    # ---- the movement ------------------------------------------------------------------------------------------------

    def _rejection(self, direction: str, bid: Decimal) -> str | None:
        """The hourly range's latest edge event is a rejection at the edge this direction starts from, and price is
        still on the inward side of the close that confirmed it."""
        e = getattr(getattr(self.e.prospective._context(), "regime", None), "last_edge", None)
        if e is None or e.kind != "rejected" or e.close is None or e.edge != ("bottom" if direction == "up" else "top"):
            return None
        ok = bid >= e.close if direction == "up" else bid <= e.close
        return f"rejection at the hourly range {e.edge} at {e.time_utc:%H:%M} UTC" if ok else None

    def _reaction(self, direction: str, bid: Decimal, ctx: dict) -> str | None:
        """STP: the last finished 5-minute candle reached the plan's zone and closed back the trade's way, and the live
        price has gone on past that close. A price inside a zone alone is not evidence."""
        zone = (ctx.get("stp_plan") or {}).get("zone")
        f = self.guard.last
        if not zone or f is None:
            return None
        lo, hi = Decimal(str(zone[0])), Decimal(str(zone[1]))
        if direction == "up":
            ok = f.l <= hi and f.c > f.o and bid > f.c
        else:
            ok = f.h >= lo and f.c < f.o and bid < f.c
        return f"5-minute rejection at the zone, closed {f.c}, price past it" if ok else None

    def evidence(self, direction: str, bid: Decimal, ctx: dict | None = None) -> list[str]:
        """What supports a movement in `direction` now (policy P2): facts, never a crossing, a label or a touch."""
        r = self.e.prospective.direction_now() or {}
        imm, mat = r.get("immediate") or {}, r.get("materialising") or {}
        up, out = direction == "up", []
        against = mat.get("confirmation") == "confirmed" and mat.get("direction") not in (None, direction)
        if mat.get("confirmation") == "confirmed" and mat.get("direction") == direction:
            out.append(f"confirmed 5-minute movement ({mat.get('category')})")
        level = imm.get("protected")
        if imm.get("developing_against") not in (None, direction) and level is not None:
            if bid > Decimal(level) if up else bid < Decimal(level):
                out.append(f"5-minute break of the opposite movement's protection {level}, price beyond it")
        got = self._rejection(direction, bid)
        if got:
            out.append(got)
        if self.h1.candidate() == direction:
            out.append(f"H1 channel break confirmed at {self.h1.early_at:%d %b %H:%M} UTC")
        h1, f = self.rows.get("1h") or {}, self.guard.last
        if h1.get("direction") == direction and not against and f is not None and (bid > f.c if up else bid < f.c):
            out.append(f"hourly {h1.get('status')} {direction}, price going on past the last 5-minute close")
        got = self._reaction(direction, bid, ctx or {})
        if got:
            out.append(got)
        from trading.entry_policy import rejection_support
        got = rejection_support(self, direction, bid)
        if got:
            out.append(got)
        return out

    def _fresh_entry_origin(self, direction: str, since: datetime, bid: Decimal) -> str | None:
        """Entry-only: a new confirmed leg or a sustained break of opposing protection.

        Two *completed* closes through the same opposing protected swing, with the
        current executable/chart price still through it. The break must have
        occurred after the old event. This does not clear lifecycle stops used by
        existing positions, nor authorise an intrabar touch or a stale breach.
        """
        from market_structure.lifecycle import beyond
        facts = self.life._facts
        if not facts:
            return None
        f = facts[-1]
        if f.at <= since or f.protected is None:
            return None
        if (f.direction == direction and not f.invalidated
                and f.established is not None and f.established > since
                and beyond(direction, f.close, f.protected)
                and beyond(direction, bid, f.protected)):
            return f"new 5-minute leg established at {f.established:%H:%M} after the prior event"
        if f.direction not in ("up", "down") or f.direction == direction:
            return None
        level = f.protected
        if not (beyond(direction, f.close, level) and beyond(direction, bid, level)):
            return None
        count = 0
        for x in reversed(facts):
            if x.at <= since:
                break
            if x.direction != f.direction or x.protected != level:
                break
            if not beyond(direction, x.close, level):
                if count >= 2:
                    return f"fresh opposing 5-minute protection break {level}, held on completed closes"
                break
            count += 1
        # The opposing leg itself may have formed since the old event, so
        # its protection could not have been broken before that event.
        if count >= 2 and f.established is not None and f.established > since:
            return f"fresh opposing 5-minute protection break {level}, held on completed closes"
        return None

    def _movement(self, strategy: str, direction: str, bid: Decimal, ctx: dict) -> tuple[str | None, list[str]]:
        """Why the movement does not allow this idea (None: it does), and the evidence read."""
        from pma.direction import verdict
        found = self.evidence(direction, bid, ctx)
        s = self.life.stops.get(direction)
        if s is not None:
            # a confirmed rejection after the stop, with its own origin, is a new opportunity and not the stopped one
            setup = ctx.get("setup_known_utc") or ctx.get("rejection_candle")
            # Native Level Reversal records its confirmed rejection's pierce
            # under pierce_utc, not rejection_candle (used by planner setups).
            # A new rejection can replace an exhausted/range-rejected origin;
            # failed premises still need independent structural recovery.
            from trading.entry_policy import enabled
            from market_structure.lifecycle import RANGE_REJECTION, EXHAUSTION
            if (setup is None and enabled(self.e) and strategy == LEVEL_REVERSAL
                    and s.kind in (RANGE_REJECTION, EXHAUSTION)):
                setup = ctx.get("pierce_utc")
            if isinstance(setup, str):
                setup = datetime.fromisoformat(setup.replace("Z", "+00:00"))
            fresh = (strategy not in JOINS or strategy == RANGE_TRADE) and setup is not None and setup > s.at
            if strategy == STP_STRUCTURAL:
                fresh = self._reaction(direction, bid, ctx) is not None and self.guard.last.candle.start >= s.at
            from market_structure.lifecycle import FAILED_MOVEMENT, FAILED_PREMISE, FAILED_PASSAGE
            if not fresh and enabled(self.e) and s.kind in (
                    RANGE_REJECTION, EXHAUSTION, FAILED_MOVEMENT, FAILED_PREMISE, FAILED_PASSAGE):
                # A *new* leg or independently sustained break can supersede
                # a historical entry refusal. The lifecycle stop is retained
                # for already-open positions. No same-direction recross alone.
                origin = self._fresh_entry_origin(direction, s.at, bid)
                if origin:
                    fresh = True
                    found.append(origin)
            if not fresh:
                return self.life.refusal(direction), found
        v = verdict(self.e.prospective.direction_now(), direction)
        basis = ctx.get("direct_basis")
        if v["outcome"] == "contradicted":
            if strategy == STP_STRUCTURAL:
                if not (self._reaction(direction, bid, ctx) or self._rejection(direction, bid)):
                    return f"no rejection yet: {v['why']}", found
            elif strategy in JOINS and basis != "rotation":
                return v["why"], found
        elif strategy == STP_STRUCTURAL and not found:
            return f"the plan's zone is reached, but nothing yet supports a {direction} movement ({v['why']})", found
        elif strategy == DIRECT_MOVEMENT and not found and basis not in ("break", "rotation", "pullback"):
            return f"a crossing alone: nothing yet supports a {direction} movement ({v['why']})", found
        return None, found

    # ---- the opportunity -----------------------------------------------------------------------------------------------

    def _opportunity(self, strategy: str, direction: str, entry: Decimal, stop: Decimal, target: Any,
                     spread: Decimal = Decimal(0), ctx: dict | None = None) -> tuple[str | None, dict]:
        """The destination already reached, and the 0.5 reward against the first stop (pma/opportunity.py)."""
        from pma.direction import range_destination
        from pma.opportunity import assess, available
        if strategy == STP_STRUCTURAL:
            return None, {}                                 # its native structural minimum is checked with its plan
        pr = self.e.prospective
        mi = pr._context()
        rd = range_destination(mi, direction, entry, self.s.market.points_per_pip)
        if rd and rd.get("beyond") == rd["destination_edge"] and strategy != BREAKOUT:
            return (f"price is beyond the range {rd['destination_edge']} {rd['destination']} and the hourly breakout is "
                    "not confirmed"), {}
        if rd and rd.get("reached"):
            # "Reached" is the most recent historical edge event, not a
            # statement about current price. A new local movement originating
            # after a rejection may revisit the same edge. Keep the distance
            # to that edge in the reward test; do not waive actual room.
            from trading.entry_policy import enabled
            edge = rd.get("last_edge") or {}
            sign = 1 if direction == "up" else -1
            origin = None
            if enabled(self.e) and edge.get("kind") == "rejected" and edge.get("time_utc"):
                rejected_at = datetime.fromisoformat(edge["time_utc"])
                origin = self._fresh_entry_origin(direction, rejected_at, entry - spread if sign == 1 else entry)
                # An independently confirmed native reversal from a different
                # price origin is also a fresh rotation, not a retry at the
                # previously rejected destination. Keep the actual room test.
                if not origin and strategy == LEVEL_REVERSAL and ctx:
                    pierce = ctx.get("pierce_utc")
                    furthest = ctx.get("furthest")
                    if pierce and furthest is not None and datetime.fromisoformat(pierce) > rejected_at:
                        if sign * (Decimal(rd["destination"]) - Decimal(str(furthest))) >= abs(entry-stop)/2:
                            origin = "confirmed native level rejection after the earlier range rejection"
            if (not origin or sign * (Decimal(rd["destination"]) - entry) < abs(entry-stop)/2):
                return f"the movement's destination, the range {rd['destination_edge']} {rd['destination']}, is already reached", {}
            rd = rd | {"reached": False, "new_origin": origin}
        if strategy not in MINIMUM_REWARD:
            return None, {}
        if strategy in (DIRECT_MOVEMENT, *TICK_STRATEGIES):
            target = None                                   # a safety take profit is not a destination
        if strategy == RANGE_TRADE:                         # nor is the range trade's: it closes at the opposite band
            target = self._opposite_band(direction, spread)
            if target is not None and (target - entry if direction == "up" else entry - target) <= 0:
                return f"the range trade's own target, the opposite Bollinger band ({target:.1f}), is already reached", {}
        a = assess("buy" if direction == "up" else "sell", entry, stop, target, mi, pr.direction_now(), None,
                   self.s.market.points_per_pip, rd)
        self._h4_protection(a, direction, entry)
        got = available(a)
        if got["below_reference"]:
            return (f"{Decimal(got['reward_pips']):.1f} pips to {got['reward_to']} is less than half of its "
                    f"{Decimal(got['risk_pips']):.1f}-pip stop"), got
        return None, got

    def _opposite_band(self, direction: str, spread: Decimal) -> Decimal | None:
        """Where the range trade closes in full: the band the trade manager is given (trading/engine.py on_price: the last
        finished 5-minute candle's), at the price that closes it (a sell buys back at the offer). None: not known."""
        hist = self.e.tracker.history
        band = hist[-1][0] if hist else None
        if band is None or band.upper is None:
            return None
        return Decimal(band.upper) if direction == "up" else Decimal(band.lower) + spread

    def _h4_protection(self, a: dict, direction: str, entry: Decimal) -> None:
        """The 4-hour protected level is the accepted Williams one; the planner's own is left out."""
        info = a.setdefault("information", {})
        keep = [p for p in info.get("opposing_protected_levels") or () if not p["source"].startswith(PLANNER_H4)]
        h = self.h4.reading()
        if h["ready"] and h["direction"] != direction:
            level = Decimal(h["protected"])
            room = level - entry if direction == "up" else entry - level
            if room > 0:
                keep.append({"level": str(level), "source": f"the H4 {h['direction']} trend's protected level",
                             "pips": str(room / self.pip), "pips_exact": str(room / self.pip)})
        info["opposing_protected_levels"] = keep

    def _room(self, direction: str, entry: Decimal, bid: Decimal, now: datetime) -> dict:
        from pma.room import nearest
        mi = self.e.prospective._context()
        h, up, levels = getattr(mi, "hourly", None), direction == "buy", list(self.swings)
        for name in ("upper", "lower", "boundary"):
            v = getattr(h, name, None)
            if v is not None:
                levels.append((f"hourly {'protected level' if name == 'boundary' else 'range ' + name} {v}", Decimal(v)))
        for b in getattr(mi, "barriers", ()) or ():
            p = b.low if up else b.high
            levels.append((f"{b.klass} zone {b.low}-{b.high}", Decimal(p)))
        return nearest(direction, entry, self.chart.band_at(now, bid), levels)

    # ---- the decision ---------------------------------------------------------------------------------------------------

    def applies(self, strategy: str) -> bool:
        return True

    def __call__(self, idea: Any, now: datetime, quote: Any, stop_points: Any, tp: Any) -> str | None:
        """The order sender's question. The reason to refuse, or None. The whole reading goes with the idea."""
        try:
            why, rec = self._judge(idea, now, quote, Decimal(stop_points), tp)
            # Preserve every baseline refusal. The consolidated policy can only
            # add restrictions; exceptions are handled by the same fail-closed gate.
            from trading.entry_policy import enabled, extra_refusal, RULES, late_grind_refusal
            if why is None and enabled(self.e):
                why = extra_refusal(self, idea, quote, stop_points, rec, RULES)
                if why:
                    rec["entry_research"] = why
                else:
                    why = late_grind_refusal(self, idea, quote)
                    if why:
                        rec["entry_repair"] = why
        except Exception as ex:                             # noqa: BLE001 - never sent unjudged
            log.exception("The movement could not be judged for %s %s: not sent.", idea.strategy, idea.direction)
            why, rec = f"the movement could not be judged ({type(ex).__name__}: {ex})", {}
        self.last = {"at": now.isoformat(), "strategy": idea.strategy, "direction": idea.direction, "passed": why is None,
                     "why": why} | rec
        idea.context["execution_assessment"] = {k: v for k, v in self.last.items() if k not in ("strategy", "direction")}
        return why

    def _judge(self, idea: Any, now: datetime, quote: Any, stop_points: Decimal, tp: Any) -> tuple[str | None, dict]:
        from pma.room import check
        bid, offer = (Decimal(str(x)) for x in quote)
        buy, ctx, strategy = idea.direction == "buy", idea.context, idea.strategy
        entry, sign, want = (offer if buy else bid), (1 if buy else -1), WANT[idea.direction]
        stop = entry - sign * stop_points
        target = None if tp is None else entry + sign * Decimal(tp) * self.pip
        rec: dict = {"entry": str(entry), "stop": str(stop), "target": None if target is None else str(target)}
        gone = self.missing()
        if gone:
            return "not ready: " + ", ".join(gone), rec
        why = self._trigger(idea, bid if self.side == "sell" else offer, sign)
        if why:
            return why, rec
        why, found = self._movement(strategy, want, bid, ctx)
        rec |= {"dominant": self.dominant["direction"], "state": self.state(want), "evidence": found,
                "cross_pairs": self._cross_says(want)}
        if why:
            return why, rec
        why, got = self._opportunity(strategy, want, entry, stop, target, offer - bid, ctx)
        rec["reward"] = {k: got[k] for k in ("reward_pips", "reward_to", "rr") if got.get(k) is not None} or "UNKNOWN"
        if why:
            return why, rec
        if getattr(self.s.switches, "counter_trend_room_check", False):
            h4 = self.h4.reading()
            rec["room_check"] = check(idea.direction, entry, stop_points, self._daily(), {
                "direction": h4["direction"], "as_of": h4["as_of"]}, self._room(idea.direction, entry, bid, now), self.pip)
            return rec["room_check"]["refused"], rec
        return None, rec

    def _daily(self) -> dict:
        row = self.rows["1d"]
        d = row["direction"] if row["direction"] in ("up", "down") else None
        return {"direction": d, "as_of": (row.get("provider_decision") or {}).get("confirmation") or row.get("established")}

    def _trigger(self, idea: Any, chart: Decimal, sign: int) -> str | None:
        """The candle strategies' price must still be reached on the quote the order gets."""
        if idea.strategy in (STP_STRUCTURAL, DIRECT_MOVEMENT, *TICK_STRATEGIES) or idea.context.get("edge_entry"):
            return None
        slip = sign * (chart - Decimal(idea.entry_price)) / self.pip
        if slip < 0:
            return "the current chart price no longer reaches the entry trigger"
        if idea.strategy == EMA_PULLBACK and slip > Decimal(self.s.ema_pullback.intrabar_max_entry_slippage_pips):
            return "the current quote exceeds the existing EMA Pullback slippage limit"
        return None

    def _cross_says(self, direction: str) -> str:
        from market_structure.cross import relation
        return relation(self.cross_pairs, direction)

    # ---- E2.1: an actual crossing of the 5-minute EMA21, for the direct price movement only --------------------------------

    def crossing(self, t: datetime, direction: str, bid: Decimal, offer: Decimal, boundary: datetime) -> tuple[bool, str, str | None, Any]:
        """(allowed, why, basis, destination). Called at every crossing, whatever else would stop the trade: the first
        one its way uses up a waiting break."""
        from strategies.flat_guard import BREAK, FLAT, ORDINARY, rotation
        gate = self.guard.cross(t, direction)
        if self.guard.last is None or self.guard.last.candle.end != boundary:
            return False, "the last finished 5-minute candle is not read yet", None, None
        if gate.result == FLAT:
            r, why = rotation(direction, bid, offer if direction == "up" else bid, self.ranges(t))
            if r is None:
                return False, f"{gate.why}; {why}", None, None
            return True, why, "rotation", r["upper"] if direction == "up" else r["lower"]
        return (gate.result in (BREAK, ORDINARY)), gate.why, gate.result, None

    def ranges(self, now: datetime) -> list[dict]:
        """Every range valid now, with its latest edge rejection (hourly: the regime's; 5-minute: the native watcher's)."""
        out = []
        r = getattr(self.e.prospective._context(), "regime", None)
        if r is not None and r.regime == "RANGING" and None not in (r.range_low, r.range_high):
            e, p = r.last_edge, self.e.partial
            hit = None
            if p is not None and p.start >= self.guard.last.candle.end:
                hit = "top" if p.sell_high >= r.range_high else "bottom" if p.sell_low <= r.range_low else None
            ok = e is not None and e.kind == "rejected"
            out.append({"name": "hourly range", "lower": r.range_low, "upper": r.range_high,
                        "rejected": e.edge if ok else None, "rejection_close": e.close if ok else None, "reached_since": hit})
        f = self.guard.last
        if f is not None and self.guard.ready(f) and self.guard.reads(f)[1]:
            done = [s for s in getattr(self.e.runner.watcher, "setups", ()) if s.version == "range" and s.reversal is not None]
            s = max(done, key=lambda x: x.reversal.start) if done else None
            hit = None
            if s is not None:
                for h in reversed(self.e.tracker.history):
                    x = h[0]
                    if x.candle.start <= s.reversal.start:
                        break
                    if x.upper is not None and (x.h >= x.upper or x.l <= x.lower):
                        hit = "top" if x.h >= x.upper else "bottom"
            out.append({"name": "5-minute range", "lower": f.lower, "upper": f.upper,
                        "rejected": None if s is None else "top" if s.direction == "sell" else "bottom",
                        "rejection_close": None if s is None else getattr(s.reversal, f"{self.side}_close"),
                        "reached_since": hit})
        return out

    # ---- what the movement is, for the records and the dashboard --------------------------------------------------------------

    def state(self, direction: str) -> str:
        """One of the specification's movement states, for `direction`, from the facts above."""
        r = self.e.prospective.direction_now() or {}
        mat, imm = r.get("materialising") or {}, r.get("immediate") or {}
        h1 = (self.rows.get("1h") or {}).get("status")
        s, f = self.life.stops.get(direction), self.guard.last
        if s is not None:
            return "exhaustion" if s.kind == "exhaustion" else "failed movement" if s.kind in ("failed movement", "failed premise") else "failed extension"
        if mat.get("confirmation") == "confirmed":
            if mat["direction"] != direction:
                return "temporary correction" if h1 != "range" and (self.rows.get("1h") or {}).get("direction") == direction \
                    else "confirmed reversal" if imm.get("phase") == "opposite_established" else "opposed"
            if f is not None and direction in self.weakening(self._features(f.candle.start)):
                return "slowing momentum"
            return {"range rotation": "genuine range", "resumption of the dominant trend": "trend resumption",
                    "development of a new trend": "developing movement", "temporary correction": "temporary correction",
                    "dominant trend continuation": "trend continuation"}.get(mat.get("category"), "established movement")
        if imm.get("developing_against") not in (None, direction):
            return "developing reversal"
        if f is not None and self.guard.ready(f):
            c, g = self.guard.reads(f)
            if g or c:
                return "genuine range" if g else "stationary consolidation"
        return "developing movement" if self.h1.candidate() == direction else "unresolved"

    def display(self, now: datetime) -> dict | None:
        """The dashboard's market-state fields: the current 5-minute movement as this assessment reads it. None: not ready."""
        if self.missing():
            return None
        r = self.e.prospective.direction_now() or {}
        mat, imm = r.get("materialising") or {}, r.get("immediate") or {}
        d = mat.get("direction") or self.dominant["direction"]
        words = self.state(d) if d in ("up", "down") else "unresolved"
        parent = self.dominant["direction"]
        now_ = (words, d)
        if self._shown is None or self._shown[0] != now_:
            self._shown = (now_, now)
        return {"state": words, "direction": d, "trend_type": f"dominant {parent}" if parent else "no dominant direction",
                "since_utc": self._shown[1].strftime("%Y-%m-%dT%H:%M:%SZ"), "phase": imm.get("phase")}

    def as_dict(self) -> dict:
        """The one assessment, for the status file and the dashboard. Reads only."""
        gone = self.missing()
        row = lambda tf: {k: (self.rows.get(tf) or {}).get(k) for k in (  # noqa: E731
            "direction", "status", "origin", "protected", "established", "observed_extreme", "travelled_pips")}
        return {"ready": not gone, "waiting_for": gone, "dominant": self.dominant,
                "scales": {"1w": row("1w"), "1d": row("1d"), "4h": self.h4.reading(), "1h": row("1h"), "5m": row("5m")},
                "planner_h4_diagnostic": (self.rows.get("4h") or {}).get("direction"),
                "h1_channel": self.h1.as_dict(), "cross_pairs": self.cross_pairs,
                "states": {} if gone else {"up": self.state("up"), "down": self.state("down")},
                "movement": self.life.as_dict(), "direct_entry": self.guard.as_dict() if self.guard.last is not None else None,
                "last_decision": self.last}


__all__ = ["Authority", "Owned", "FIRST", "REVERSAL", "mandatory", "operational", "at_the_order"]
