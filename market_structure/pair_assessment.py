"""One pair's shared assessment as the portfolio models read it (multi-currency specification sections 2 and 5).

It owns no second opinion. Every reading is one the operational assessment already makes, by the same classes:
  Weekly, Daily, hourly state, 5-minute leg   market_structure/htf.py Live (given here as its line at each 5-minute close)
  4-hour direction                            h4_direction.py (Williams C1)
  H1 channel: slow direction, early break     channel.py (the recovered Stage 3 and 4 rules)
  what stops a movement, what renews it       lifecycle.py
  hourly swings                               planner/structure.py, the existing 1-hour rule
What it adds is memory: which movement this is (its identity, origin, furthest price, protection and state), kept through
every candle and rebuilt the same from the same history. Finished candles only; it opens and closes nothing."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Mapping

from .channel import H1Channel
from .h4_direction import H4Direction, four_hours
from .lifecycle import Lifecycle, M5Fact

UTC = timezone.utc
UP, DOWN = "up", "down"
OTHER = {UP: DOWN, DOWN: UP}
SIGN = {UP: 1, DOWN: -1}
CROSS = {UP: 1, DOWN: -1}
SCHEMA = 1
CHANNEL = 24
# states of a movement (section 5.3)
UNKNOWN, DEVELOPING, CONFIRMED, PULLBACK, EXHAUSTED, RESUMED, FAILED, REVERSED = (
    "UNKNOWN", "DEVELOPING", "CONFIRMED", "PULLBACK", "EXHAUSTED", "RESUMED", "FAILED", "REVERSED")


def shared_line(live: Any, c: Any, side: str) -> dict:
    """What market_structure/htf.py's Live holds after the finished 5-minute candle `c`, as one plain row."""
    from .htf import raw_fact
    ob = live.ob
    ref = lambda r: None if r is None else [str(r.price), int(r.known.timestamp())]              # noqa: E731
    out: dict = {"t": int(c.end.timestamp())}
    for tf in ("1w", "1d"):
        d = ob.rc.providers[tf].last
        out[tf] = None if d is None else [d.direction, ref(d.protected), ref(d.origin), d.change]
    h = ob.h1p.record()
    out["1h"] = [h["state"], h["moving"], None if h["upper"] is None else str(h["upper"]),
                 None if h["lower"] is None else str(h["lower"])]
    f = raw_fact(ob, c, side)
    out["5m"] = [f.get("direction"), bool(f.get("invalidated")), f["phase"],
                 None if f.get("established") is None else int(f["established"].timestamp()),
                 *(None if f.get(k) is None else str(f[k]) for k in ("origin", "protected", "extreme")), bool(f.get("progressed"))]
    # The label is persistent; carry the defining event's actual known time.
    event = ob.phases.cur["5m"][1]
    out["5m_phase_at"] = None if event is None else int(event.known.timestamp())
    return out


@dataclass(frozen=True)
class Level:
    """A structural price, and when it could first be known."""
    price: Decimal
    scale: str                                  # 1h, 4h, 5m
    formed: datetime | None
    known: datetime | None
    ref: str = ""


@dataclass(frozen=True)
class Movement:
    id: str
    parent: str | None
    direction: str
    state: str
    kind: str                                   # slow (the H1 direction itself) or early (a probe against it)
    origin: Level
    extreme: Decimal
    since: datetime
    failed_extreme: Decimal | None = None
    why: str = ""


@dataclass(frozen=True)
class Bar:
    end: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


@dataclass(frozen=True)
class Snapshot:
    """The immutable reading every proposal, decision and management step names by its id."""
    snapshot_id: str
    version: int
    pair: str
    as_of: datetime
    watermark: int                              # finished candles taken so far
    data_ready: bool
    reasons: tuple
    weekly: str | None                          # up, down, unresolved; None: missing
    daily: str | None
    h4: str | None
    weekly_protected: Decimal | None
    daily_protected: Decimal | None
    h4_protected: Level | None
    h4_warning: bool
    h1_slow: str | None
    h1_early: str | None                        # the early break held now, without the dollar comparison
    h1_early_cross: str | None                  # the same with it
    cross: str                                  # up, down, unresolved: the comparison at this close
    cross_before: str                           # and at the close before
    hourly_state: str | None
    hourly_direction: str | None
    hourly_range: tuple | None
    m5: M5Fact | None
    m5_refused: Mapping = field(default_factory=dict)       # direction -> why its 5-minute movement is stopped
    movement: Movement | None = None
    probe: Movement | None = None                           # the early movement against the slow one, while held
    channel_high: Decimal | None = None                     # of the 24 hourly candles before the last one
    channel_low: Decimal | None = None
    atr: Decimal | None = None                              # Wilder, 14 hourly candles, in price points
    last_hour: Bar | None = None
    sources: tuple = ()

    def direction(self, scale: str) -> str | None:
        return {"1w": self.weekly, "1d": self.daily, "4h": self.h4}[scale]


class PairAssessment:
    def __init__(self, settings: Any, hours: Any):
        """`settings`: the pair's (config.pairs). `hours`: prices.calendar.MarketHours."""
        self.s, self.hours_ = settings, hours
        self.pair = settings.market.pair
        self.ppp = Decimal(settings.market.points_per_pip)
        self.side = settings.chart.price
        self.h4 = H4Direction(self.side)
        self.ch = H1Channel(self.ppp)               # Stage 3 and Stage 4 without the dollar comparison
        self.cc = H1Channel(self.ppp)               # Stage 4 with it: only the early break differs
        self.life = Lifecycle()
        self.bars: deque[Bar] = deque(maxlen=2000)
        self._recent: list = []                     # the last hourly candles, for the swing rule
        self._quarter: list = []                    # those of the 4-hour candle now forming
        self.swings: list = []                      # every confirmed hourly swing kept, oldest first
        self._open_high: list = []                  # swing highs price has not gone past since: the obstacles
        self._open_low: list = []
        self.row: dict | None = None
        self.n = 0
        self.seq = 0
        self.atr: Decimal | None = None
        self._tr: list = []
        self.move: Movement | None = None
        self.probe: Movement | None = None
        self.last_failed: dict[str, Movement] = {}
        self.cross = self.cross_before = "unresolved"
        self.h4_end: datetime | None = None         # a 4-hour candle finished with the last hourly one
        self._ch_events = self._cc_events = 0
        self.events: list[dict] = []                # what happened at the last hourly candle
        self._day: Any = None
        self._hist: Decimal | None = None
        self.watermarked: datetime | None = None
        self.gap: str | None = None                 # missing hours: nothing new is opened on them
        self._whole = 0                             # hourly candles in a row since the last gap

    # ---- the 5-minute close --------------------------------------------------------------------------------------------

    def five(self, end: datetime, close: Decimal, row: dict | None, macd_hist: Decimal | None) -> None:
        """One finished 5-minute candle: its line from the shared assessment, and its MACD histogram."""
        self.n += 1
        self.watermarked = end
        self.row = row
        lt = end.astimezone(self.s.hours.timezone)
        day = (lt.date(), lt.time() >= self.s.hours.close_all_trades_at)
        if self._day is not None and day != self._day:
            self.life.daily_close(end)
        self._day = day
        prev, self._hist = self._hist, macd_hist
        weak = ()
        if prev is not None and macd_hist is not None:
            weak = (UP,) if prev > 0 and macd_hist < prev else (DOWN,) if prev < 0 and macd_hist > prev else ()
        if row is None:
            return
        d, bad, phase, est, origin, prot, ext, prog = row["5m"]
        dec = lambda x: None if x is None else Decimal(x)                                       # noqa: E731
        self.life.candle(M5Fact(end, close, d, bad, phase, None if est is None else datetime.fromtimestamp(est, UTC), dec(origin),
                                dec(prot), dec(ext), prog, weak,
                                None if row.get("5m_phase_at") is None else datetime.fromtimestamp(row["5m_phase_at"], UTC)))
        self.life.channel(self.ch.candidate(), self.ch.early_at)

    # ---- the hourly close ----------------------------------------------------------------------------------------------------

    def hour(self, c: Any, agree: str = "unresolved") -> None:
        """One finished hourly candle. `agree`: what EUR/USD and USD/JPY say for this pair at its close."""
        b = Bar(c.end, *(Decimal(getattr(c, f"{self.side}_{k}")) for k in ("open", "high", "low", "close")))
        if self.bars and b.end <= self.bars[-1].end:
            raise ValueError("hourly candles must be finished and in time order")
        if self.bars and c.start > self.bars[-1].end:
            first = self.hours_.session(c.start)[0]         # the week's first hour may be missing: a feed that starts late
            lost = {t.replace(minute=0) for t in self.hours_.open_slots(self.bars[-1].end, c.start) if not first <= t < first + timedelta(hours=1)}
            if lost:
                self.gap, self._whole = f"{len(lost)} hourly candle(s) missing before {c.start:%Y-%m-%d %H:%M} UTC", 0
        self._whole += 1
        if self._whole > CHANNEL:                   # the channel is of whole hours again
            self.gap = None
        self.n += 1
        self.events, before = [], list(self.bars)[-CHANNEL:]
        self.channel_high = max(x.high for x in before) if len(before) == CHANNEL else None
        self.channel_low = min(x.low for x in before) if len(before) == CHANNEL else None
        self._true_range(b)
        self.cross_before, self.cross = self.cross, agree
        self.ch.close(b.end, b.high, b.low, b.close)
        self.cc.close(b.end, b.high, b.low, b.close, CROSS.get(agree, 0))
        self.bars.append(b)
        self._swing(c)
        for price, group in ((b.high, self._open_high), (b.low, self._open_low)):
            group[:] = [s for s in group if s.candle_utc >= c.start or (price <= s.price if group is self._open_high else price >= s.price)]
        self._four(c)
        self._movement(b)

    def _true_range(self, b: Bar) -> None:
        tr = b.high - b.low if not self.bars else max(b.high, self.bars[-1].close) - min(b.low, self.bars[-1].close)
        if self.atr is not None:
            self.atr = (self.atr * 13 + tr) / 14
        else:
            self._tr.append(tr)
            if len(self._tr) == 14:
                self.atr = sum(self._tr) / 14

    def _swing(self, c: Any) -> None:
        """New hourly swings by the existing rule. It looks only at the candles beside a turn, so the last few are enough."""
        from .htf import planner_structure as rule      # the package's one shared reading of that rule
        each, _, within = rule.swing_settings(self.s, "1h")
        self._recent.append(c)
        del self._recent[:-(3 * each + 2 * within + 4)]
        have = {(s.kind, s.candle_utc) for s in self.swings[-12:]}
        for s in rule.swings(self.s, self._recent, "1h"):
            if (s.kind, s.candle_utc) in have or s.known_utc != c.end or s.candle_utc < self._recent[min(each, len(self._recent) - 1)].start:
                continue
            self.swings.append(s)
            after = [x for x in self.bars if x.end > s.candle_utc + timedelta(hours=1)]
            if s.kind == "high":
                if all(x.high <= s.price for x in after):
                    self._open_high.append(s)
            elif all(x.low >= s.price for x in after):
                self._open_low.append(s)
        del self.swings[:-400]

    def _four(self, c: Any) -> None:
        self._quarter.append(c)
        del self._quarter[:-8]
        n = self.h4.feed(four_hours(self._quarter, self.side, self.hours_.open_slots, c.end))
        self.h4_end = c.end if n else None

    # ---- which movement this is ------------------------------------------------------------------------------------------------

    def _new(self, d: str, kind: str, b: Bar, parent: str | None) -> Movement:
        """Its origin: the furthest price the other way since the movement it turns from began."""
        since = self.move.since if self.move is not None else self.bars[0].end
        span = [x for x in self.bars if x.end >= since] or [b]
        o = min(span, key=lambda x: x.low) if d == UP else max(span, key=lambda x: x.high)
        price = o.low if d == UP else o.high
        self.seq += 1
        mid = f"{self.pair}:1h:{d}:{price}@{o.end:%Y%m%dT%H%M}:{self.seq}"
        return Movement(mid, parent, d, CONFIRMED if kind == "slow" else DEVELOPING, kind,
                        Level(price, "1h", o.end, b.end, f"1h origin {price}"), b.close, b.end)

    def _movement(self, b: Bar) -> None:
        new = [e for e in self.ch.events if e.at == b.end]
        cross = [e for e in self.cc.events if e.at == b.end]
        for e in new:
            self.events.append({"kind": e.kind, "direction": e.direction, "cross": False})
        self.events += [{"kind": e.kind, "direction": e.direction, "cross": True} for e in cross if e.kind != "slow_confirmed"]
        for e in new:
            if e.kind == "slow_confirmed":
                adopted = self.probe if self.probe is not None and self.probe.direction == e.direction else None
                old = self.move
                if adopted is not None:             # the early movement was the same one: it keeps its identity
                    self.move = replace(adopted, kind="slow", state=CONFIRMED, parent=None)
                else:
                    self.move = self._new(e.direction, "slow", b, None)
                if old is not None:
                    self.last_failed[old.direction] = replace(old, state=REVERSED, failed_extreme=old.extreme, why="the H1 direction turned")
                self.probe = None
            elif e.kind == "early_reversal":
                self.probe = self._new(e.direction, "early", b, None if self.move is None else self.move.id)
            elif e.kind == "early_reversal_invalidated" and self.probe is not None:
                self.last_failed[self.probe.direction] = replace(self.probe, state=FAILED, failed_extreme=self.ch.failed,
                                                                 why="the early break was invalidated")
                self.probe = None
        for name in ("move", "probe"):
            m = getattr(self, name)
            if m is None:
                continue
            s = SIGN[m.direction]
            if s * (b.close - m.extreme) > 0:
                state = RESUMED if m.state in (PULLBACK, EXHAUSTED) else m.state
                m = replace(m, extreme=b.close, state=state)
            elif s * (m.extreme - b.close) > 0 and m.state in (CONFIRMED, RESUMED):
                m = replace(m, state=PULLBACK)
            setattr(self, name, m)

    def fail(self, direction: str, extreme: Decimal, why: str) -> None:
        """A trade of this movement was ended by its structure: the direction is locked until fresh evidence (campaign.py)."""
        m = self.move if self.move is not None and self.move.direction == direction else self.probe
        if m is not None and m.direction == direction:
            self.last_failed[direction] = replace(m, state=FAILED, failed_extreme=extreme, why=why)

    # ---- levels ----------------------------------------------------------------------------------------------------------------------

    def protections(self, m: Movement) -> list[Level]:
        """The confirmed hourly swings that protect this movement: on its adverse side, made since its origin, not beyond the
        origin, and not closed through since. The most protective (nearest) last."""
        up, out = m.direction == UP, []
        closes = list(self.bars)
        for s in self.swings:
            if s.kind != ("low" if up else "high") or s.candle_utc + timedelta(hours=1) < m.origin.formed:
                continue
            if (s.price < m.origin.price) if up else (s.price > m.origin.price):
                continue
            made = s.candle_utc + timedelta(hours=1)
            lost = False
            for x in reversed(closes):
                if x.end <= made:
                    break
                if (x.close < s.price) if up else (x.close > s.price):
                    lost = True
                    break
            if not lost:
                out.append(Level(s.price, "1h", s.candle_utc, s.known_utc, f"1h swing {s.kind} {s.price}@{s.candle_utc:%Y%m%dT%H%M}"))
        return sorted(out, key=lambda x: x.price, reverse=not up)

    def h4_protection(self, direction: str) -> Level | None:
        r = self.h4.reading()
        if not r["ready"] or r["direction"] != direction:
            return None
        return Level(Decimal(r["protected"]), "4h", None, datetime.fromisoformat(r["established"]), f"4h protected {r['protected']}")

    def obstacle(self, direction: str, entry: Decimal) -> tuple[str, Decimal] | None:
        """The nearest known hourly structure in the way: a swing price has not gone past since, or the hourly range's edge."""
        up = direction == UP
        # of the same recent hourly candles as v1.15's own room reading (trading/authority.py): an older swing is no obstacle
        kept = min(len(self.bars), int(self.s.ema_pullback.hourly_history_candles))
        since = self.bars[-kept].end - timedelta(hours=1) if kept else None
        found = [(f"hourly swing {s.kind} {s.price}", s.price) for s in (self._open_high if up else self._open_low) if s.candle_utc >= since]
        rng = (self.row or {}).get("1h")
        if rng and rng[2] is not None and rng[3] is not None:
            found.append((f"hourly range {'upper' if up else 'lower'} {rng[2] if up else rng[3]}", Decimal(rng[2] if up else rng[3])))
        r = self.h4.reading()
        if r["ready"] and r["direction"] != direction:
            found.append((f"4h {r['direction']} protected level {r['protected']}", Decimal(r["protected"])))
        ahead = [x for x in found if SIGN[direction] * (x[1] - entry) > 0]
        return min(ahead, key=lambda x: abs(x[1] - entry)) if ahead else None

    # ---- the reading ------------------------------------------------------------------------------------------------------------------

    def snapshot(self) -> Snapshot:
        row, h = self.row or {}, self.h4.reading()
        why = []
        w, d = row.get("1w"), row.get("1d")
        if w is None:
            why.append("no Weekly structure")
        if d is None:
            why.append("no Daily structure")
        if not h["ready"]:
            why.append("no 4-hour direction yet")
        if not self.ch.ready:
            why.append("no H1 channel direction yet")
        if self.atr is None:
            why.append("no hourly ATR yet")
        if self.gap:
            why.append(self.gap)
        at = self.watermarked or (self.bars[-1].end if self.bars else datetime.min.replace(tzinfo=UTC))
        dec = lambda x: None if x is None or x[1] is None else Decimal(x[1][0])                 # noqa: E731
        rng = row.get("1h")
        return Snapshot(
            f"{self.pair}@{at:%Y%m%dT%H%M%S}#{self.n}", SCHEMA, self.pair, at, self.n, not why, tuple(why),
            None if w is None else w[0], None if d is None else d[0], h["direction"], dec(w), dec(d),
            None if not h["ready"] else self.h4_protection(h["direction"]), bool(h.get("warning")),
            {1: UP, -1: DOWN}.get(self.ch.slow), self.ch.candidate(), self.cc.candidate(), self.cross, self.cross_before,
            None if rng is None else rng[0], None if rng is None else rng[1],
            None if rng is None or rng[2] is None or rng[3] is None else (Decimal(rng[3]), Decimal(rng[2])),
            self.life.last, {x: self.life.refusal(x) for x in (UP, DOWN) if self.life.refusal(x)}, self.move, self.probe,
            getattr(self, "channel_high", None), getattr(self, "channel_low", None), self.atr,
            self.bars[-1] if self.bars else None, tuple(f"{e['kind']} {e['direction']}" for e in self.events))
