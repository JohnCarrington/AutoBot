"""The pair assessment of the version 1.3 profiles: every scale kept on its own, and the movement a trade would really follow.

It adds to pair_assessment.py, and changes nothing there (the version 1.0 profiles still read that one):
  * the H1 movement from the operational hourly structure (structure_watch/classify.py as analyser/context.py steps it): its
    identity (its direction and the swing it started from, so that a pause in a range does not make it another one), origin, furthest price, protection and phase. The hourly channel of the Stage 3 research plays no part;
  * the H4 movement from the accepted Williams C1 campaign, with the same facts;
  * the hourly room of Fix B as pma/room.py defines it, the hourly Bollinger band included.
No scale is ever changed by another, and none has to agree with another: disagreement is recorded, it refuses nothing here.

The phases (specification section 5.3.1), each from an event the existing structure itself gives:
  DEVELOPING   the hourly classifier's emerging trend (its range broken by two closes) or developing reversal;
  CONFIRMED    its established trend; for H4 a C1 campaign;
  PULLBACK     its temporary correction; for H4 an hourly movement the other way while the campaign's protection holds;
  RESUMED      "the trend resumed" by the classifier; for H4 (and after an exhaustion) a close beyond the furthest price before;
  EXHAUSTED    the approved failed extension, range rejection or failed passage (lifecycle.py) at the movement's furthest price;
  FAILED       the protected swing broken by the classifier's own rule; for H4 a four-hour close beyond the campaign's origin; or
               a trade of it ended by its structure (that lock belongs to the runtime of the trade, trading/movement_campaign.py);
  ended        the structure became a range: nothing failed and nothing is confirmed.
There is no clock, age or distance in any of them. Age, distance, retracement and the rest are recorded as facts."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Mapping

from .lifecycle import EXHAUSTION, FAILED_PASSAGE, RANGE_REJECTION, M5Fact
from .pair_assessment import (CONFIRMED, DEVELOPING, DOWN, EXHAUSTED, FAILED, OTHER, PULLBACK, RESUMED, SIGN, UP, Level, PairAssessment,
                              shared_line)

UTC = timezone.utc
H1, H4 = "1h", "4h"
TRADABLE = (CONFIRMED, PULLBACK, RESUMED)
ACTIVE = (*TRADABLE, EXHAUSTED)
UNKNOWN = "UNKNOWN"
M5_PHASE = {"established": CONFIRMED, "opposite_established": CONFIRMED, "continuation": CONFIRMED, "correction": PULLBACK, "restored": RESUMED,
            "reclaimed": RESUMED, "failed_extension_swing": EXHAUSTED, "invalidated": FAILED, "breach_unconfirmed": PULLBACK,
            "breach_held": PULLBACK}


def context_line(live: Any, c: Any, side: str) -> dict:
    """shared_line and what the hourly classifier says of its movement: state, own direction, the trend it belongs to, the level
    that protects it (or that it broke), and its last two swing highs and lows."""
    out = shared_line(live, c, side)
    lay = live.ob.h1p
    k, v = lay.eng.cls, lay.eng.view
    if k is None or v is None:
        out["h"] = None
        return out
    h = v.at(c.end, k.failed)
    sw = lambda xs: [[str(x.price), int(x.candle_utc.timestamp()), int(x.known_utc.timestamp())] for x in xs]           # noqa: E731
    out["h"] = [k.state, k.direction, k.trend, None if k.boundary is None else str(k.boundary), sw(h.highs), sw(h.lows)]
    return out


@dataclass(frozen=True)
class Move:
    """One movement at one scale. `origin` and `ref` do not change with later swings, so its identity lasts."""
    id: str
    scale: str
    direction: str
    state: str
    origin: Level
    since: datetime                             # when this scale's structure first showed it
    confirmed: datetime | None                  # when it was confirmed; None: it has not been
    extreme: Decimal                            # the furthest close
    extreme_at: datetime
    after: str | None = None                    # the opposite movement whose failure it follows: a reversal, not a first movement
    phase_since: datetime | None = None
    why: str = ""
    exhausted_at: Decimal | None = None         # the furthest price of the failed extension
    active: datetime | None = None              # since when it has been confirmed without ending: later than `confirmed` after a pause

    @property
    def reversal(self) -> bool:
        return self.after is not None


@dataclass(frozen=True)
class Context:
    """The immutable reading of one moment that every proposal and decision is made on."""
    snapshot_id: str
    pair: str
    as_of: datetime
    ready: bool
    reasons: tuple
    weekly: str | None
    daily: str | None
    h4: str | None
    protected: Mapping                          # scale -> protected price or None
    h1_move: Move | None
    h4_move: Move | None
    hourly_state: str | None
    m5: M5Fact | None
    m5_refused: Mapping
    m5_phase: str
    atr: Decimal | None
    close: Decimal

    def relation(self, d: str) -> dict:
        """Each scale beside a trade that way: aligned, opposed, neutral (no direction) or UNKNOWN (missing). Never a permission."""
        out = {}
        for name, x in (("1w", self.weekly), ("1d", self.daily), ("4h", self.h4), ("1h", None if self.h1_move is None else self.h1_move.direction)):
            missing = x is None and name != "1h"
            out[name] = UNKNOWN if missing else "aligned" if x == d else "opposed" if x == OTHER[d] else "neutral"
        return out


class ContextAssessment(PairAssessment):
    def __init__(self, settings: Any, hours: Any):
        super().__init__(settings, hours)
        from prices.hourly_chart import HourlyChart
        self.chart = HourlyChart(settings)
        self.chart.hours_ = hours
        self.h1m: Move | None = None
        self.h4m: Move | None = None
        self.last_h1: Move | None = None            # the one before, however it ended
        self.kept: dict[str, Move] = {}             # the last ended one each way
        self.broken: list[str] = []
        self.log: list[dict] = []                   # the phase changes of the last finished candle
        self.look = int(settings.ema_pullback.hourly_history_candles)
        self.close: Decimal | None = None

    # ---- finished candles ------------------------------------------------------------------------------------------------------

    def candle(self, c: Any, row: dict | None, hist: Decimal | None) -> None:
        """A finished 5-minute candle with its line. The hourly candle that ends with it comes after (hour)."""
        self.chart.add(c)
        self.log = []
        self.close = Decimal(getattr(c, f"{self.side}_close"))
        self.five(c.end, self.close, row, hist)
        if row is not None and row.get("h"):
            self._h1(c.end, self.close, row["h"])
        self._exhaust(c.end)

    def hour(self, c: Any, agree: str = "unresolved") -> None:
        super().hour(c, agree)
        self._h4(self.bars[-1])

    def _step(self, m: Move, state: str, at: datetime, why: str, **more: Any) -> Move:
        if state != m.state:
            self.log.append({"at": at, "id": m.id, "scale": m.scale, "direction": m.direction, "from": m.state, "to": state, "why": why})
            on = m.active if m.state in ACTIVE and state in ACTIVE else at if state in ACTIVE else None
            m = replace(m, state=state, phase_since=at, why=why, active=on)
        return replace(m, **more) if more else m

    def _new_h1(self, d: str, state: str, at: datetime, close: Decimal, swings: list, after: str | None, why: str) -> Move:
        """Its origin is the classifier's own: the earlier of the two swings an established sequence stands on; for one that is
        only developing, the last swing it left from."""
        s = swings[0] if state != DEVELOPING else swings[-1]
        when = lambda x: datetime.fromtimestamp(x, UTC)                                          # noqa: E731
        ref = f"{self.pair}:1h:{d}:{s[0]}@{when(s[1]):%Y%m%dT%H%M}"
        old = self.kept.get(d)
        if old is not None and old.id.split("#")[0] == ref and (old.state == "ENDED" or old.confirmed is None):
            # the same start, not broken since: the same movement again. One that had been confirmed and paused in a range is restored by
            # the classifier's own new sequence; one that never was goes on developing or is now confirmed for the first time
            if SIGN[d] * (close - old.extreme) > 0:
                old = replace(old, extreme=close, extreme_at=at)
            now = RESUMED if old.confirmed is not None and state == CONFIRMED else state
            return self._step(old, now, at, why, confirmed=old.confirmed or (None if state == DEVELOPING else at), exhausted_at=None)
        n = 1 + sum(x == ref for x in self.broken)
        o = Level(Decimal(s[0]), H1, when(s[1]), when(s[2]), f"1h swing {'low' if d == UP else 'high'} {s[0]}")
        m = Move(ref + (f"#{n}" if n > 1 else ""), H1, d, state, o, at, None if state == DEVELOPING else at, close, at, after, at, why,
                 active=None if state == DEVELOPING else at)
        self.log.append({"at": at, "id": m.id, "scale": H1, "direction": d, "from": None, "to": state, "why": why})
        return m

    def _h1(self, at: datetime, close: Decimal, h: list) -> None:
        from .htf import CORRECTION, EMERGING, EST_DOWN, EST_UP, REVERSAL
        state, own, trend, _, highs, lows = h
        m = self.h1m
        if m is not None and SIGN[m.direction] * (close - m.extreme) > 0:
            m = replace(m, extreme=close, extreme_at=at)
        d = {EST_UP: UP, EST_DOWN: DOWN, CORRECTION: trend}.get(state) or (own if state in (EMERGING, REVERSAL) else None)
        if d is None or not (lows if d == UP else highs):               # a range, or not enough structure
            if m is not None:
                broke = m.state == DEVELOPING
                self._gone(self._step(m, FAILED if broke else "ENDED", at, "the breakout did not hold" if broke else "the hourly structure is a range"))
            self.h1m = None
            return
        sw = lows if d == UP else highs
        if m is None or m.direction != d:
            after = None
            if m is not None:
                failed = state == REVERSAL or m.state == DEVELOPING
                m = self._step(m, FAILED if failed else "ENDED", at, "its protecting swing was broken" if failed else "the hourly sequence turned")
                after = m.id
                self._gone(m)
            elif self.last_h1 is not None and self.last_h1.direction == OTHER[d] and self.last_h1.state == FAILED:
                after = self.last_h1.id
            m = self._new_h1(d, DEVELOPING if state in (EMERGING, REVERSAL) else PULLBACK if state == CORRECTION else CONFIRMED, at, close, sw,
                             after, state)
        elif state in (EMERGING, REVERSAL):
            if m.state != DEVELOPING:                   # its structure broke and it starts again: another movement
                self._gone(self._step(m, FAILED, at, "its structure was broken"))
                m = self._new_h1(d, DEVELOPING, at, close, sw, None, state)
        elif state == CORRECTION:
            if m.state != EXHAUSTED:
                m = self._step(m, PULLBACK, at, "a temporary correction inside it", confirmed=m.confirmed or at)
        elif m.state == DEVELOPING:
            m = self._step(m, CONFIRMED, at, "its hourly sequence is established", confirmed=at)
        elif m.state == PULLBACK:
            m = self._step(m, RESUMED, at, "the trend resumed (the classifier's own restoration)")
        elif m.state == EXHAUSTED and m.phase_since is not None and self._was == CORRECTION:
            m = self._step(m, RESUMED, at, "the trend resumed after its correction", exhausted_at=None)
        self.h1m, self._was = m, state

    _was: str | None = None

    def _gone(self, m: Move) -> None:
        self.last_h1 = self.kept[m.direction] = m
        if m.state == FAILED and m.confirmed is not None:       # broken after it was confirmed: from the same start it is another one
            self.broken = [*self.broken[-20:], m.id.split("#")[0]]

    def _h4(self, b: Any) -> None:
        """After a finished hourly candle; the C1 campaign itself changes only with a finished four-hour one."""
        e = self.h4.engine
        c = e.campaign
        if c is None:
            return
        d, at = {"UP": UP, "DOWN": DOWN}[c.direction], b.end
        ref = f"{self.pair}:4h:{d}:{c.origin.value}@{e.bars[c.established].end:%Y%m%dT%H%M}"
        m, price = self.h4m, Decimal(c.origin.value)
        if m is None or m.id != ref:
            run = Decimal(getattr(e.bars[e.running], c.side)) if e.running is not None else b.close
            o = Level(price, H4, e.bars[c.origin.formation].end - timedelta(hours=4), e.bars[c.established].end, f"4h campaign origin {price}")
            after = None if m is None or m.direction == d else m.id
            if m is not None:
                self.log.append({"at": at, "id": m.id, "scale": H4, "direction": m.direction, "from": m.state, "to": FAILED, "why": "C1 has another campaign"})
            m = Move(ref, H4, d, CONFIRMED, o, e.bars[c.established].end, e.bars[c.established].end, run, at, after, at, "Williams C1 campaign",
                     active=e.bars[c.established].end)
            self.log.append({"at": at, "id": ref, "scale": H4, "direction": d, "from": None, "to": CONFIRMED, "why": m.why})
        s = SIGN[d]
        if self.h4_end == at and s * (b.close - price) < 0:
            m = self._step(m, FAILED, at, f"a four-hour close beyond its origin {price}")
        elif s * (b.close - m.extreme) > 0:
            m = self._step(m, RESUMED if m.state in (PULLBACK, EXHAUSTED, FAILED) else m.state, at, "a close beyond its furthest price",
                           extreme=b.close, extreme_at=at, exhausted_at=None)
        elif m.state in (CONFIRMED, RESUMED) and self.h1m is not None and (self.h1m.direction != d or self.h1m.state == PULLBACK):
            m = self._step(m, PULLBACK, at, f"the hourly movement is {self.h1m.direction}, {self.h1m.state.lower()}")
        self.h4m = m

    def _exhaust(self, at: datetime) -> None:
        for name in ("h1m", "h4m"):
            m = getattr(self, name)
            if m is None:
                continue
            s = self.life.stops.get(m.direction)
            far = None if s is None else s.extreme
            if m.state in TRADABLE and s is not None and s.at == at and s.kind in (EXHAUSTION, RANGE_REJECTION, FAILED_PASSAGE) \
                    and far is not None and SIGN[m.direction] * (far - m.extreme) >= 0:
                m = self._step(m, EXHAUSTED, at, f"{s.kind} at its furthest price {far}", exhausted_at=far)
            elif m.state == EXHAUSTED and m.exhausted_at is not None and SIGN[m.direction] * (self.close - m.exhausted_at) > 0:
                m = self._step(m, RESUMED, at, f"a close beyond the failed price {m.exhausted_at}", exhausted_at=None)
            setattr(self, name, m)

    # ---- the reading ----------------------------------------------------------------------------------------------------------------

    def context(self) -> Context:
        """What is missing is named and nothing is opened on it. (An hour without a quote is not waited out for a day, as the parent
        does for the whole hours of its channel: no channel is read here, and the hourly band says itself when it is not known.)"""
        row, h = self.row or {}, self.h4.reading()
        w, d, k = row.get("1w"), row.get("1d"), row.get("h")
        why = []
        if w is None:
            why.append("no Weekly structure")
        if d is None:
            why.append("no Daily structure")
        if not h["ready"]:
            why.append("no 4-hour direction yet")
        if k is None:
            why.append("no hourly structure")
        if self.atr is None:
            why.append("no hourly ATR yet")
        at = self.watermarked or datetime.min.replace(tzinfo=UTC)
        lv = lambda x: None if x is None or x[1] is None else Decimal(x[1][0])                  # noqa: E731
        f = self.life.last
        phase = UNKNOWN if f is None or f.direction is None else FAILED if f.invalidated else M5_PHASE.get(f.phase, UNKNOWN)
        return Context(f"{self.pair}@{at:%Y%m%dT%H%M%S}#{self.n}", self.pair, at, not why, tuple(why), None if w is None else w[0],
                       None if d is None else d[0], h["direction"],
                       {"1w": lv(w), "1d": lv(d), "4h": None if not h["ready"] else Decimal(h["protected"]), "1h": None if k is None or k[3] is None else Decimal(k[3])},
                       self.h1m, self.h4m, None if k is None else k[0], f,
                       {x: self.life.refusal(x) for x in (UP, DOWN) if self.life.refusal(x)}, phase, self.atr, self.close)

    # ---- levels ------------------------------------------------------------------------------------------------------------------------

    def protections(self, m: Any) -> list[Level]:
        """pair_assessment.py's rule, worked out faster: the hourly swings on the movement's adverse side since its origin that no
        later hourly close went through. The nearest last."""
        up = m.direction == UP
        hour = timedelta(hours=1)
        bars, out = self.bars, []
        ends = [x.end for x in bars]
        worst: list = [None] * (len(bars) + 1)          # the most adverse close from each candle on
        for k in range(len(bars) - 1, -1, -1):
            c, w = bars[k].close, worst[k + 1]
            worst[k] = c if w is None else min(c, w) if up else max(c, w)
            if ends[k] < m.origin.formed:
                break
        for s in self.swings:
            made = s.candle_utc + hour
            if s.kind != ("low" if up else "high") or made < m.origin.formed or ((s.price < m.origin.price) if up else (s.price > m.origin.price)):
                continue
            w = worst[bisect_left(ends, made + timedelta(microseconds=1))]
            if w is None or ((w >= s.price) if up else (w <= s.price)):
                out.append(Level(s.price, H1, s.candle_utc, s.known_utc, f"1h swing {s.kind} {s.price}@{s.candle_utc:%Y%m%dT%H%M}"))
        return sorted(out, key=lambda x: x.price, reverse=not up)

    def fix_b_room(self, side: str, entry: Decimal, bid: Decimal, t: datetime) -> dict:
        """The approved counter-trend room, on the same facts as at the order today (trading/authority.py _room): the hourly
        Bollinger band as it stands at `bid`, the hourly swings of the last 600 hours that price has not gone past, and the hourly structure's own levels.
        The planner's zones are not worked out over the archive, so they are not among the levels here."""
        from pma.room import nearest
        kept = min(len(self.bars), self.look)
        since = self.bars[-kept].end - timedelta(hours=1) if kept else None
        levels = [(f"hourly swing {s.kind} {s.price}", s.price) for s in (*self._open_high, *self._open_low) if since is not None and s.candle_utc >= since]
        r = self.row or {}
        if r.get("1h"):
            levels += [(f"hourly range {n} {x}", Decimal(x)) for n, x in (("upper", r["1h"][2]), ("lower", r["1h"][3])) if x is not None]
        if r.get("h") and r["h"][3] is not None:
            levels.append((f"hourly protected level {r['h'][3]}", Decimal(r["h"][3])))
        out = nearest(side, entry, self.chart.band_at(t, bid), levels)
        sign = 1 if side == "buy" else -1
        ahead = [sign * (p - entry) for _, p in levels if sign * (p - entry) > 0]
        return out | {"levels_only": min(ahead) if ahead else None}
