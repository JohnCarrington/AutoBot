"""Research-only adapters: AutoBot's EXISTING structural providers -> the foundation's MovementContext (method C),
plus the comparison methods A (original NMS) and B (current Market Analyser) on the same price records.

Nothing here writes outside this folder, contacts the broker or touches /opt/autobot. Parameters are the loaded
AutoBot settings; no number is added or tuned. Every reading is stamped with the time it was KNOWABLE (5-minute
candle END; swing known_utc; tick time), never the pivot time.

Readings (one per method per timeframe): "up" / "down" / "none". Changes only are kept: [(known_utc, reading, note)].
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]                      # the research worktree (code of the live commit efc7754)
for p in (str(HERE), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from movement import Bar, HistoricM5Structure, MovementContext, Reference, Structure  # noqa: E402
from nms_original import NMSOriginal  # noqa: E402

from analyser.context_hourly import HourlyClassifier, HourlyView  # noqa: E402
from analyser.market_state import StateTracker  # noqa: E402
from config.settings_loader import load_settings  # noqa: E402
from planner.assess import direction as h4_direction  # noqa: E402
from planner.measure import four_hour_from_hourly  # noqa: E402
from planner.structure import dominant_structure  # noqa: E402
from prices.store import CandleStore  # noqa: E402
from structure_watch.classify import EMERGING, EST_DOWN, EST_UP, RANGING, REVERSAL, CORRECTION  # noqa: E402

UTC = timezone.utc
SWITCHES = HERE / "prod_switches.env"
STORE = ROOT / "data" / "candles" / "GBPUSD"
TICKS = ROOT / "data" / "ticks" / "GBPUSD"
LOOKBACK_4H_WEEKS = None   # taken from settings.planner.h4_swing_lookback_weeks


def settings():
    return load_settings(switches_from=SWITCHES).for_pair("GBPUSD")


def store(s):
    return CandleStore(STORE, 10 ** 6)


class Recorder:
    """Keeps only the changes of a reading."""

    def __init__(self):
        self.changes: list[tuple[datetime, str, str]] = []

    def put(self, t: datetime, reading: str, note: str = "") -> None:
        if not self.changes or self.changes[-1][1] != reading:
            self.changes.append((t, reading, note))

    def at(self, t: datetime) -> str:
        r = "none"
        for ct, v, _ in self.changes:
            if ct <= t:
                r = v
            else:
                break
        return r


def load(s, st, start: datetime, end: datetime):
    """Finished candles for the run: 5m (start..end), 1h (start-6w..end), 4h made from the 1h (as the planner does)."""
    m5 = [c for c in st.read_range("5m", start, end) if c.start >= start and c.end <= end]
    h1 = [c for c in st.read_range("1h", start - timedelta(weeks=12), end) if c.end <= end]
    h4 = four_hour_from_hourly(s, h1, end)
    return m5, h1, h4


# ---- 4H provider: planner/structure.dominant_structure at each 4-hour close ----------------------------------------

def h4_facts(s, h4, start, end):
    """[(known_utc, planner Structure, B reading)] at every 4H candle end in [start, end]."""
    weeks = s.planner.h4_swing_lookback_weeks
    out = []
    for i, c in enumerate(h4):
        if c.end < start or c.end > end:
            continue
        cs = [x for x in h4[:i + 1] if x.start >= c.end - timedelta(weeks=weeks)]
        ds = dominant_structure(s, cs, "4h")
        d, _ = h4_direction(s, ds)
        b = {"BULLISH": "up", "BEARISH": "down"}.get(d, "none")
        out.append((c.end, ds, b, d))
    return out


def _ref(sw, src):
    return Reference(sw.price, sw.known_utc, src, sw.candle_utc)


_H4_LAST_BREAK = {}


def h4_structure(t, ds, key="main") -> Structure:
    src = "planner.structure.dominant_structure 4h"
    hs, ls = ds.highs, ds.lows
    kw = dict(swing_high=_ref(hs[-1], "4h swing high") if hs else None,
              swing_low=_ref(ls[-1], "4h swing low") if ls else None)
    if ds.sequence in ("up", "down") and len(hs) >= 2 and len(ls) >= 2:
        origin, prot = ((ls[0], ls[-1]) if ds.sequence == "up" else (hs[0], hs[-1]))
        return Structure("4h", t, ds.sequence, src, _ref(origin, "4h origin swing"), _ref(prot, "4h protecting swing"),
                         invalidates_previous=_h4_break_event(key, ds), **kw)
    return Structure("4h", t, "mixed" if len(hs) >= 2 and len(ls) >= 2 else "unknown", src, **kw)


def _h4_break_event(key, ds) -> bool:
    """True only on the 4H close where the planner's confirmed break first appears (an event, not a state)."""
    b = None if ds.broken is None else (ds.broken[0], ds.broken[2].candle_utc, ds.broken[2].kind)
    first = b is not None and _H4_LAST_BREAK.get(key) != b
    _H4_LAST_BREAK[key] = b
    return first


# ---- 1H provider: the Market Context's hourly layer (HourlyView + HourlyClassifier) on every 5-minute close -----------

class H1Provider:
    def __init__(self, s, h1):
        self.s = s
        self.view = HourlyView(s, h1)
        self.cl = HourlyClassifier(s)
        self._prev_state = None
        self._box = None

    def step(self, c):
        st = self.cl.step_hourly(c.start, c.sell_close, self.view, c.end, False, c.sell_high, c.sell_low)
        # B reading: the classifier's own direction field (established trend, correction, developing reversal,
        # emerging trend; ranging / not enough structure -> none)
        b = st.direction if st.direction in ("up", "down") else "none"
        return st, b

    def structure(self, t, st) -> Structure:
        h = self.view.at(t, self.cl.failed)
        src = "analyser.context_hourly HourlyView/HourlyClassifier"
        kw = {}
        if h.highs:
            kw["swing_high"] = Reference(h.highs[-1].price, h.highs[-1].known_utc, "1h swing high", h.highs[-1].candle_utc)
        if h.lows:
            kw["swing_low"] = Reference(h.lows[-1].price, h.lows[-1].known_utc, "1h swing low", h.lows[-1].candle_utc)
        # the confirmed break is an EVENT: sent once, on the close the classifier enters a developing reversal
        inval = st.state == REVERSAL and self._prev_state != REVERSAL
        self._prev_state = st.state
        box = None
        if st.state == RANGING and st.upper is not None and st.lower is not None and st.lower < st.upper:
            box = (st.upper, st.lower, t)
        elif st.state == EMERGING and self.cl.origin_box is not None:
            box = self.cl.origin_box                     # the range it broke out of keeps its identity
        if box is not None and box[1] < box[0]:
            if self._box is None or (box[0], box[1]) != self._box[:2]:
                self._box = (box[0], box[1], t)     # boundaries known from the first close they were in force
            return Structure("1h", t, "range", src, upper=Reference(box[0], self._box[2], "1h range top"),
                             lower=Reference(box[1], self._box[2], "1h range bottom"), invalidates_previous=inval, **kw)
        if h.enough and h.sequence in ("up", "down"):
            hs, ls = h.highs, h.lows
            o, p = (ls[0], ls[-1]) if h.sequence == "up" else (hs[0], hs[-1])
            return Structure("1h", t, h.sequence, src, Reference(o.price, o.known_utc, "1h origin swing", o.candle_utc),
                             Reference(p.price, p.known_utc, "1h protecting swing", p.candle_utc),
                             invalidates_previous=inval, **kw)
        return Structure("1h", t, "mixed" if h.enough else "unknown", src, invalidates_previous=inval, **kw)


# ---- ticks --------------------------------------------------------------------------------------------------------

_TICK_DAYS: dict = {}


def _day_ticks(d):
    if d not in _TICK_DAYS:
        rows = []
        f = TICKS / f"{d.isoformat()}.csv"
        if f.exists():
            with f.open() as fh:
                for row in csv.reader(fh):
                    try:
                        rows.append((datetime.fromtimestamp(int(row[0]) / 1000, UTC), Decimal(row[1]), Decimal(row[2])))
                    except (ValueError, IndexError, ArithmeticError):
                        continue
        rows.sort(key=lambda r: r[0])
        if len(_TICK_DAYS) > 3:
            _TICK_DAYS.clear()
        _TICK_DAYS[d] = rows
    return _TICK_DAYS[d]


def ticks_between(a: datetime, b: datetime):
    """Recorded broker ticks (ms, bid, offer) with a <= t < b, from the copied tick log (files by UTC date)."""
    out = []
    d = a.date()
    while d <= b.date():
        rows = _day_ticks(d)
        i = _lo(rows, a)
        while i < len(rows) and rows[i][0] < b:
            out.append(rows[i])
            i += 1
        d += timedelta(days=1)
    return out


def _lo(rows, a):
    lo, hi = 0, len(rows)
    while lo < hi:
        m = (lo + hi) // 2
        if rows[m][0] < a:
            lo = m + 1
        else:
            hi = m
    return lo


# ---- the whole run ---------------------------------------------------------------------------------------------------

def readings_of(ctx: MovementContext, tf: str) -> str:
    leg = ctx.frames[tf].leg
    if leg is None or leg.invalidated:
        return "none"
    return leg.direction


def run(start: datetime, end: datetime, warm: timedelta = timedelta(days=7), tick_mode: bool = False):
    """All methods over [start - warm, end]. Returns dict of Recorders and C event lists."""
    s = settings()
    st = store(s)
    w0 = start - warm
    m5, h1, h4 = load(s, st, w0, end)
    ppp = Decimal(s.market.points_per_pip)

    rec = {k: Recorder() for k in ("A5", "A5_legs9dec", "B5", "C5", "C5b", "B1", "C1", "B4", "C4")}
    c_events: list = []           # C (main) events
    cb_events: list = []          # C5b events
    notes: dict = {"m5_gaps": [], "tick_bars": 0, "bar_only_bars": 0}

    # A: original NMS, and the 9 December leg tracker (side reference)
    nms = NMSOriginal(ppp, s.chart.price)
    from price_legs_20261209 import PriceLegTracker
    legs9 = PriceLegTracker(ppp)

    # B5: the current 5-minute analyser, replayed per week by its own tracker (StateTracker resets every week open)
    b5 = _b5_changes(s, st, w0, end)
    for t, v, note in b5:
        rec["B5"].put(t, v, note)

    # 4H facts by end time
    f4 = {t: (ds, b, d) for t, ds, b, d in h4_facts(s, h4, w0, end)}

    # C: the foundation, fed by AutoBot's providers; C5b additionally takes the ORIGINAL NMS 3-close/2-pip break as
    # the M5 source's confirmed invalidation (existing original rule; foundation M5 comparator has none)
    ctx = MovementContext(ppp, s.chart.price)
    ctxb = MovementContext(ppp, s.chart.price)
    m5src = HistoricM5Structure()
    h1p = H1Provider(s, h1)
    prev = None
    for c in m5:
        gap = prev is not None and c.start != prev.end
        if gap:
            notes["m5_gaps"].append((prev.end, c.start))
            ctx.mark_gap(c.start)
            ctxb.mark_gap(c.start)
        # 1) price: real ticks where recorded (tick mode), else the completed bar at its end
        tk = ticks_between(c.start, c.end) if tick_mode else []
        if tk:
            notes["tick_bars"] += 1
            for t, bid, offer in tk:
                if offer < bid:
                    continue
                for cx, evs in ((ctx, c_events), (ctxb, cb_events)):
                    evs.extend(cx.quote(t, buy=offer, sell=bid))
            # the bar's own close as the last observation at its end is NOT added: no synthetic ticks (README 3.4)
        else:
            notes["bar_only_bars"] += 1
            for cx, evs in ((ctx, c_events), (ctxb, cb_events)):
                evs.extend(cx.closed_bar(c.end, high=c.sell_high, low=c.sell_low, close=c.sell_close))
        # 2) structure that became available at this close: 5m, 1h, then 4h
        a, why = nms.advance(c)
        rec["A5"].put(c.end, a, why)
        legs9.advance(c)
        rec["A5_legs9dec"].put(c.end, {"buy": "up", "sell": "down"}.get(legs9.direction, "none"))

        fact5 = m5src.advance(Bar(c.start, c.end, c.sell_high, c.sell_low, c.sell_close))
        c_events.extend(ctx.structure(fact5))
        # C5b: same M5 fact, plus invalidation when the original NMS break fires against the current leg
        legb = ctxb.frames["5m"].leg
        brk = (legb is not None and not legb.invalidated and why.startswith("choch_")
               and a != legb.direction)
        if brk:
            fact5b = Structure("5m", fact5.asof, fact5.direction, fact5.source, fact5.origin, fact5.protected,
                               fact5.upper, fact5.lower, True, fact5.swing_high, fact5.swing_low)
        else:
            fact5b = fact5
        cb_events.extend(ctxb.structure(fact5b))

        hst, b1 = h1p.step(c)
        rec["B1"].put(c.end, b1, f"{hst.state}")
        f1 = h1p.structure(c.end, hst)
        c_events.extend(ctx.structure(f1))
        cb_events.extend(ctxb.structure(f1))

        if c.end in f4:
            ds, b4, d4 = f4[c.end]
            rec["B4"].put(c.end, b4, d4)
            f = h4_structure(c.end, ds)
            c_events.extend(ctx.structure(f))
            cb_events.extend(ctxb.structure(f))

        rec["C5"].put(c.end, readings_of(ctx, "5m"))
        rec["C5b"].put(c.end, readings_of(ctxb, "5m"))
        rec["C1"].put(c.end, readings_of(ctx, "1h"))
        rec["C4"].put(c.end, readings_of(ctx, "4h"))
        prev = c
    return dict(rec=rec, c_events=c_events, cb_events=cb_events, m5=m5, h1=h1, h4=h4, notes=notes, settings=s,
                ctx=ctx)


def _b5_changes(s, st, start, end):
    """The current analyser's 5-minute state changes, week by week from each week open, as (known_utc, reading)."""
    from analyser.market_state import StateTracker
    out = []
    t = StateTracker(s, st)
    seen = set()
    cur = start
    for _ in range(60):                           # hard cap: never loop forever across a weekend (HT-02)
        if cur >= end:
            break
        if not t.hours.is_open(cur):
            cur = t.hours.next_open(cur)
            if cur >= end:
                break
        wk_open, wk_close = t.hours.session(cur)
        assert wk_close > cur
        as_of = min(end, wk_close)
        tr = StateTracker(s, st)
        tr.replay(as_of)
        for ch in tr.changes:
            known = ch.time + timedelta(minutes=5)
            key = (known, ch.state, ch.direction)
            if key in seen or known < start:
                continue
            seen.add(key)
            v = ch.direction if ch.state in ("emerging trend", "trend", "possible reversal") \
                and ch.direction in ("up", "down") else "none"
            out.append((known, v, f"{ch.state} {ch.direction}"))
        cur = wk_close
    out.sort()
    return out
