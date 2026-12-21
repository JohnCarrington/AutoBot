"""The prospective-movement record and the PMA's reading of it, recorded on each strategy's ideas and trades (owner, 20
December 2026: F-14..F-17 approved as amended, "context and recording only" (P6-D3 level 1); "Complete the shared
machinery and demonstrate its use across the active strategies"). One switch per strategy, each off if left out:

    PROSPECTIVE_RECORD_EMA_PULLBACK, PROSPECTIVE_RECORD_BREAKOUT, PROSPECTIVE_RECORD_SLOW_GRIND,
    PROSPECTIVE_RECORD_LEVEL_REVERSAL, PROSPECTIVE_RECORD_RANGE_TRADE, PROSPECTIVE_RECORD_MOMENTUM,
    PROSPECTIVE_RECORD_LSR, PROSPECTIVE_RECORD_STP_STRUCTURAL

All off (the default): nothing here is built, read or written, and every record is exactly as before (no field, not
even null). A strategy's switch on: its `idea` decision records and its trade records (opened and closed) carry one
more field, FIELD ("prospective"), built only through planner.prospective.recorded_fields. On the tick and live entry
paths (the EMA pullback's tick entry, Momentum and LSR, the live forming-candle ideas) the idea record is exactly as
with the switch off, and the field is built and written only once the order has been sent (or the path has ended
without one), as a separate "prospective" decision row with the idea's strategy, direction and entry price, as at the
idea's tick (its time is the tick's). The finished-candle idea carries it on its own `idea` record. The field holds:

  * the strategy's opportunity attached to the planner's current record in its own direction (planner.prospective
    .attach: the record's identity or "no anticipated movement", the strategy's own entry, stop, target and their
    reward-to-risk by the existing formula, the record's destination, invalidation and reward-to-risk, its news
    forecasts);
  * `record_pma`: the PMA's reading (pma.evidence.PMA.assess) of the record's own scenario (STP's entry zone near
    edge, primary destination, zone-break close, approach first; research/movement_recovery/pma_stp_trace.py);
  * `strategy_pma`: from the trade's open, the PMA's reading of the strategy's own scenario (entry, its own stop, its
    own take profit); at the close, the same reading at the close (the closed record's `strategy_pma`).

The PMA is fed every finished 5-minute candle (the engine's own) and, live, the latest prices (each buffered until its
candle has finished, so the PMA never sees a candle after a later price). A replay of candles is bar-only (labelled by
the PMA). Structure events from the shared higher-timeframe observer are not yet connected (structure_events=()), so
the structure kinds of evidence are absent: recorded readings say only what the price did against the levels.

Recording only: nothing in admission, execution, management or safety reads the field (tests/functional/
test_prospective_recording_20261220.py). Every failure is caught, recorded as null and warned about once; it never
blocks an idea or an order, and on the tick and live entry paths it is built only after the order has been sent, so
its time never delays the order (the finished-candle idea, not on a sending path, and the trade record at open, written
after the order, carry it in line). News (roadmap 7.7): the record's `news` holds the existing NewsForecast entries
(kind "forecast") and the news build's NewsActual entries (kind "actual", news/context.py, research/news-intel-20261220
a629e9e) for the UK day of the moment recorded; only what was knowable then; empty = unresolved."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

log = logging.getLogger("autobot.trading.prospective_recording")
UTC = timezone.utc
FIELD = "prospective"

# the strategies with a switch (strategies.common.SWITCH names: PROSPECTIVE_RECORD_<NAME.upper()>)
RECORDED = ("EMA pullback", "breakout", "slow grind", "level reversal", "range trade", "Momentum", "LSR",
            "STP structural")


def switch_name(strategy: str) -> str | None:
    from strategies.common import SWITCH
    return "prospective_record_" + SWITCH[strategy] if strategy in RECORDED and strategy in SWITCH else None


def news_settings(settings: Any) -> Any:
    """The settings the news context is read with: the engine's own (live: the calendar copy the safety rules read).
    A replay or a test points this at a copy of the calendar, so news.table.UnmatchedLog never writes elsewhere."""
    return settings


def switched_on(settings: Any, strategy: str | None = None) -> bool:
    sw = getattr(settings, "switches", None)
    names = [switch_name(x) for x in (RECORDED if strategy is None else (strategy,))]
    return any(bool(getattr(sw, n, False)) for n in names if n)


def _s(x: Any) -> Any:
    if isinstance(x, Decimal):
        return str(x)
    if isinstance(x, float):
        return str(Decimal(str(x)).quantize(Decimal("0.1")))
    return x


def summary(a: dict | None) -> dict | None:
    """The PMA reading as recorded: its verdict, movement status, defining evidence and distances (strings)."""
    if a is None:
        return None
    d = a.get("defining_evidence") or {}
    return {"schema": a["schema"], "scenario": a["identity"], "asof": a["asof"], "state": a["state"],
            "verdict": a["verdict"], "movement_status": a["movement_status"],
            "defining": None if not d else {"kind": d.get("kind"), "t": d.get("t"), "relation": d.get("relation"),
                                             "validation": d.get("validation"), "basis": d.get("basis")},
            "price": a["price"], "progress_pips": _s(a["progress_pips"]), "remaining_pips": _s(a["remaining_pips"]),
            "observed_beyond_invalidation": a["observed_beyond_invalidation"],
            "destination_reached": a["destination_reached"], "evidence_count": a["evidence_count"]}


class ProspectiveRecorder:
    """Built by the engine. While every switch is off it holds nothing and every call returns {} at once."""

    def __init__(self, engine: Any):
        self.e = engine
        self.s = engine.s
        self.on = switched_on(engine.s)
        self.replay = bool(getattr(engine, "replay", False))
        self.source = None              # a replay's planner snapshots (stp.source.ReplaySource), set by its caller
        self._file = None
        self.pma = None
        self._pending: list = []        # live prices waiting for their candle to finish: (time, price)
        self._bar_ticks = False
        self._added: set = set()
        self._unrepresentable: dict = {}    # record scenario -> why the PMA could not take it (recorded as such)
        self._by_ref: dict = {}         # trade reference -> its strategy scenario's identity
        self._waiting: list = []        # strategy scenarios known after the PMA's clock: added once it gets there
        self.warned = False
        self._news_store = None         # the calendar copy, read once per UK day
        self._news_day = None
        if self.on:
            from pma.evidence import PMA
            self.pma = PMA(Decimal(self.s.market.points_per_pip))

    def _warn(self, what: str, ex: BaseException) -> None:
        if not self.warned:
            log.warning("PROSPECTIVE_RECORD: %s failed (%s: %s); recorded as null. Recording only: no idea or order is "
                        "delayed or blocked. Warned once.", what, type(ex).__name__, ex)
            self.warned = True

    # ---- the planner's published file (read only) -------------------------------------------------------------

    def state_at(self, t: datetime) -> Any:
        if self.source is not None:
            return self.source.state_at(t)
        if not self.replay:
            if self._file is None:
                from stp.source import FileSource
                self._file = FileSource(self.s)
            return self._file.current()
        from stp.source import ReplaySource
        for src in (getattr(getattr(self.e, "runner", None), "stp", None),
                    getattr(getattr(self.e, "runner", None), "stp_structural_source", None)):
            if isinstance(src, ReplaySource):
                return src.state_at(t)
        return None

    def news_at(self, t: datetime) -> tuple:
        """The record's news at t (roadmap 7.7): the existing expected direction of each big release time of t's UK
        day as NewsForecast entries (news.calendar.time_directions), then the news build's NewsActual entries
        (news.context.record_news_entries: actual, availability, surprise, revision, absent; only what was knowable
        at t). The price response is the PMA's. Fetch times are not given: availability is the release-time bound
        and says so ("receipt time not recorded"). A failure: no news (unresolved), warned once."""
        try:
            from news.calendar import time_directions
            from news.context import news_context, record_news_entries, uk_day
            from news.finnhub import read_store
            from planner.prospective import news_forecasts
            s = news_settings(self.s)
            a, b = uk_day(s, t)
            if self._news_store is None or self._news_day != a:
                self._news_store, self._news_day = read_store(s), a
            cal = list(self._news_store.get("events", []))
            fc = news_forecasts(time_directions(s, s.market.pair, a, b, cal))
            return tuple(fc) + tuple(record_news_entries(news_context(s, self._news_store, as_of=t, start=a, end=b)))
        except Exception as ex:                         # noqa: BLE001
            self._warn("the news context", ex)
            return ()

    def current(self, t: datetime, news: tuple = ()) -> dict:
        from planner.prospective import live_from_state
        cur = live_from_state(self.state_at(t), news)
        for rs in cur.values():
            for r in rs:
                self._add_record(r)
        return cur

    def progress(self, cur: dict) -> dict:
        """The PMA's price facts per live record (destination reached since it was added)."""
        out = {}
        for rs in cur.values():
            for r in rs:
                st = self.pma.states.get("P:" + r.identity)
                if st is not None:
                    out[r.identity] = {"destination_reached": bool(st.dest_hit)}
        return out

    # ---- the PMA's scenarios ---------------------------------------------------------------------------------

    def _add_record(self, r: Any) -> None:
        sid = "P:" + r.identity
        if sid in self._added or self.pma.clock is None or r.known_at > self.pma.clock:
            return
        from pma.evidence import Level, Scenario
        lo, hi, klass = r.entry_zone
        up = r.direction == "up"
        edge = hi if up else lo
        try:
            sc = Scenario("STP structural", sid, r.direction, r.known_at,
                          Level(Decimal(edge), r.known_at, f"STP entry zone near edge ({klass})"),
                          destination=None if r.destination is None else
                          Level(Decimal(r.destination), r.known_at, "STP primary destination"),
                          invalidation=None if r.invalidation_close is None else
                          Level(Decimal(r.invalidation_close), r.known_at,
                                "STP zone break (hourly-close rule; price fact here)"),
                          timeframe="1h", approach_first=True, note=f"{r.opportunity}: {r.expected_movement}")
            self.pma.add(sc)
        except (ValueError, TypeError, ArithmeticError) as ex:
            self._unrepresentable[sid] = str(ex)        # e.g. the destination inside the entry zone: no reading
        self._added.add(sid)

    def _add_strategy(self, reference: str, strategy: str, t: datetime, direction: str, entry, stop, target) -> None:
        """The trade's own scenario, from its open: added once the PMA's clock has reached the open (live, the
        candle the trade opened in has to finish first), so the reading at the open itself is "not yet observed"."""
        self._waiting.append((reference, strategy, t, direction, entry, stop, target))
        self._add_waiting()

    def _add_waiting(self) -> None:
        from pma.evidence import Level, Scenario
        keep = []
        for w in self._waiting:
            reference, strategy, t, direction, entry, stop, target = w
            if self.pma.clock is None or t > self.pma.clock:
                keep.append(w)
                continue
            d = "up" if direction == "buy" else "down"
            sid = f"T:{strategy}:{reference}"
            try:
                sc = Scenario(strategy, sid, d, t, Level(Decimal(str(entry)), t, f"{strategy} entry"),
                              destination=None if target is None else Level(Decimal(str(target)), t,
                                                                            f"{strategy} take profit"),
                              stop=None if stop is None else Level(Decimal(str(stop)), t, f"{strategy} stop"),
                              premise="rotation" if strategy == "range trade" else "directional")
                self.pma.add(sc)
                self._by_ref[reference] = sid
            except (ValueError, TypeError, ArithmeticError):
                pass
        self._waiting = keep

    def _assess(self, sid: str | None) -> dict | None:
        if sid in self._unrepresentable:
            return {"scenario": sid, "not_representable": self._unrepresentable[sid]}
        if sid is None or sid not in self.pma.states:
            return None
        try:
            return summary(self.pma.assess(sid))
        except ValueError:
            return None

    # ---- the PMA's prices ---------------------------------------------------------------------------------------

    def on_price(self, t: datetime, price: Any) -> None:
        if self.pma is None or price is None:
            return
        try:
            self._pending.append((t, Decimal(str(price))))
        except Exception as ex:                         # noqa: BLE001
            self._warn("a price for the PMA", ex)

    def structure_events(self, c: Any) -> tuple:
        """The M5 / hourly structure events the shared market structure publishes at c's close (market_structure.htf
        Live.close: the strict 3/3 M5 shape, and the hourly layer of market_structure.hourly, whose range reading the
        PMA keeps as context only). Built from the candle store as at c.end only (no planner file, no later candle).
        The recorder's own instance of the shared module, stepped once per finished candle from the first it is given:
        it never steps the strategies' instance, so nothing here can change a setup. A failure: no structure events
        from then on (the PMA's readings say only what the price did, as before), warned once."""
        if getattr(self, "_ms_off", False):
            return ()
        try:
            if getattr(self, "_ms", None) is None:      # the shared market structure, built at the first candle
                from market_structure.htf import Live
                self._ms = Live(c.start, settings=self.s, store=self.e.store, evidence=False)
            if c.end <= self._ms.clock:
                return ()
            return tuple(self._ms.close(c))
        except Exception as ex:                         # noqa: BLE001
            self._ms, self._ms_off = None, True
            log.warning("PROSPECTIVE_RECORD: the shared market structure failed (%s: %s); no structure events from "
                        "now on. Recording only: no idea or order is delayed or blocked.", type(ex).__name__, ex)
            return ()

    def on_candle(self, c: Any) -> None:
        """A finished 5-minute candle (chart side): the prices before its end, then the candle."""
        if self.pma is None:
            return
        try:
            if self.pma.clock is not None and c.end <= self.pma.clock:
                return                                  # already seen (a restart's history)
            keep, ticks = [], False
            for t, p in self._pending:
                if t >= c.end:
                    keep.append((t, p))
                elif t >= c.start and (self.pma.clock is None or t >= self.pma.clock):
                    self.pma.on_tick(t, p)
                    ticks = True
            self._pending = keep
            side = self.s.chart.price                   # the chart side ("sell": the bid), as the strategies
            hi, lo, cl = (getattr(c, f"{side}_{f}", None) for f in ("high", "low", "close"))
            if hi is None:
                hi, lo, cl = c.high, c.low, c.close
            self.pma.on_m5_close(c.start, c.end, hi, lo, cl, self.structure_events(c), has_ticks=ticks)
            self.current(c.end)
            self._add_waiting()
        except Exception as ex:                         # noqa: BLE001
            self._warn("the PMA's candle", ex)

    # ---- the field ----------------------------------------------------------------------------------------------

    def fields(self, strategy: str, t: datetime, direction: str, entry, stop=None, target=None,
               reference: str | None = None) -> dict:
        if not self.on or not switched_on(self.s, strategy):
            return {}
        from planner.prospective import attach, recorded_fields
        import dataclasses
        try:
            news = self.news_at(t)
            cur = self.current(t, news)
            if reference is not None:
                self._add_strategy(reference, strategy, t, direction, entry, stop, target)
            att = attach(strategy, t, direction, entry, cur, stop=stop, target=target, progress=self.progress(cur))
            rec = None if att.record.startswith("no ") else "P:" + att.record
            # no anticipated movement: the moment's news context all the same (the record's own, otherwise)
            att = dataclasses.replace(att, news=att.news if rec else news, record_pma=self._assess(rec),
                                      strategy_pma=self._assess(self._by_ref.get(reference)) if reference else None)
            # an idea: the strategy's own stop and target are not known yet (the order sender sets them): None
            return recorded_fields({}, att, True)
        except Exception as ex:                         # noqa: BLE001
            self._warn("the prospective record", ex)
            return {FIELD: None}

    def closed(self, reference: str, at: datetime, opened: dict) -> dict:
        """The closed record's field: the open's, with the strategy scenario's reading at the close; the scenario ends."""
        if not self.on or FIELD not in opened:
            return {}
        try:
            self._waiting = [w for w in self._waiting if w[0] != reference]
            sid = self._by_ref.pop(reference, None)
            value = opened[FIELD]
            if sid is None or value is None:
                return {FIELD: value}
            out = dict(value) | {"strategy_pma": self._assess(sid)}
            self.pma.end(sid, self.pma.clock, f"trade closed at {at.isoformat()}")
            return {FIELD: out}
        except Exception as ex:                         # noqa: BLE001
            self._warn("the prospective record at the close", ex)
            return {FIELD: opened.get(FIELD)}


def fields(engine: Any, strategy: str, t: datetime, direction: str, entry, stop=None, target=None,
           reference: str | None = None) -> dict:
    """The extra keyword arguments for a record: {} while the strategy's switch is off. Never raises."""
    rec = getattr(engine, "prospective", None)
    if rec is None or not rec.on:
        return {}
    try:
        return rec.fields(strategy, t, direction, entry, stop, target, reference)
    except Exception:                                   # noqa: BLE001
        return {}


def closed(engine: Any, reference: str, at: datetime, opened: dict) -> dict:
    rec = getattr(engine, "prospective", None)
    if rec is None or not rec.on:
        return {}
    try:
        return rec.closed(reference, at, opened)
    except Exception:                                   # noqa: BLE001
        return {}


def candle(engine: Any, c: Any) -> None:
    rec = getattr(engine, "prospective", None)
    if rec is not None and rec.on:
        rec.on_candle(c)


def price(engine: Any, tick: Any) -> None:
    rec = getattr(engine, "prospective", None)
    if rec is not None and rec.on:
        rec.on_price(tick.time, getattr(tick, engine.s.chart.price, None))
