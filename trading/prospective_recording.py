"""The prospective-movement record and the PMA's reading of it, recorded on each strategy's ideas and trades (owner, 20
December 2026: F-14..F-17 approved as amended, "context and recording only" (P6-D3 level 1); "Complete the shared
machinery and demonstrate its use across the active strategies"). One switch per strategy, each off if left out:

    PROSPECTIVE_RECORD_EMA_PULLBACK, PROSPECTIVE_RECORD_BREAKOUT, PROSPECTIVE_RECORD_SLOW_GRIND,
    PROSPECTIVE_RECORD_LEVEL_REVERSAL, PROSPECTIVE_RECORD_RANGE_TRADE, PROSPECTIVE_RECORD_MOMENTUM,
    PROSPECTIVE_RECORD_LSR, PROSPECTIVE_RECORD_STP_STRUCTURAL

All off (the default): nothing here is built, read or written, and every record is exactly as before (no field, not
even null). A strategy's switch on: its records gain separate "prospective" decision rows carrying one field, FIELD
("prospective"), built only through planner.prospective.recorded_fields: one per idea (its strategy, direction, entry
price and time) and one per trade at its open (`reference`, `at_open`: true). The `idea` and `opened` records
themselves are exactly as with the switch off; the closed record carries FIELD (the open's, read again at the close).

Never before an order (architecture assurance, 20-21 December 2026: building the record must never delay an order,
the next idea's on the same tick or candle included). Every engine event (a finished candle, a price, a tick:
trading/engine.py on_candle, on_price, on_tick) runs in one scope (_recording_after); during it the engine only queues
each item's inputs (_prospective_later: the moment, strategy, direction, entry, stop, take profit, reference; for the
PMA, the price or the finished candle), and at the end of the outermost scope, after all of the event's orders, the
queue is done in the order queued (_prospective_flush): the PMA's prices and candles, then each record. The PMA
changes only through the queue, in the same order, so each reading is the reading at the decision. One exception: a
trade's close recorded in the same event (a replay's trade closed in its own candle, or a trade closed on the price
that also opened one) first does the queue (the close is recorded after its order; its open's record must be there).

Decision-time information: the moment is the idea's (or open's) own; news is read as_of that moment; the planner's
state is the one held in memory at the decision (snapshot(): a reference, no file read, parse or stat before the
order; the freshest of the engine's copies of the planner's file: this recorder's own, read again after every event,
and the strategies' own sources). A planner publish while the order is sent is not in that row; the next event's
rows have it. A replay's planner snapshots are by time (state_at(t)). The news calendar store is read again when its
modification time or size changes (the actuals fetched during the day), at the write, after the orders; the read
writes nothing. (The existing expected-direction step, news.calendar.time_directions, unchanged, notes a release in no
row of the news table once in the news folder's unmatched log, as the safety rules' own reading of the calendar does.)

After a restart, the trades still open were recorded at their open without FIELD (it is on their "prospective" row),
and the engine's _rebuild_meta reads the opened records only: their closed records carry no FIELD.

The field holds:

  * the strategy's opportunity attached to the planner's current record in its own direction (planner.prospective
    .attach: the record's identity or "no anticipated movement", the strategy's own entry, stop, target and their
    reward-to-risk by the existing formula, the record's destination, invalidation and reward-to-risk, its news
    forecasts);
  * `record_pma`: the PMA's reading (pma.evidence.PMA.assess) of the record's own scenario (STP's entry zone near
    edge, primary destination, zone-break close, approach first; research/movement_recovery/pma_stp_trace.py);
  * `strategy_pma`: from the trade's open, the PMA's reading of the strategy's own scenario (entry, its own stop, its
    own take profit); at the close, the same reading at the close (the closed record's `strategy_pma`).

The PMA is fed every live price as it comes (after its event's orders): at once when it lies in the candle forming
after the PMA's last finished candle, otherwise kept until that candle has finished, so the PMA never sees a price
after a later one, a candle after a later price, or a price twice. Every finished 5-minute candle (the engine's own)
follows as the structural confirmation; its high, low and close count as price only when it had no prices (the
PMA's contract). A replay of candles is bar-only (labelled by the PMA). The trade's own scenario is added once the
PMA's clock has reached its open (live: the next price), so the reading at the open itself is "not yet observed".
At each candle's close the PMA also takes the M5 and hourly structure events the shared market structure publishes
(market_structure.htf.Live.close: the strict 3/3 M5 swing shape, and the hourly layer of market_structure.hourly,
whose range reading is context only), read from the candle store as at the close. The shared module is built and
primed when the recorder is (before the engine starts), never inside a tick or a candle.

Recording only: nothing in admission, execution, management or safety reads the field (tests/functional/
test_prospective_recording_20261220.py). Every failure is caught, recorded as null and warned about once; it never
blocks an idea or an order. News (roadmap 7.7): the record's `news` holds the existing NewsForecast entries (kind
"forecast") and the news build's NewsActual entries (kind "actual", news/context.py, research/news-intel-20261220
a629e9e) for the UK day of the moment recorded; only what was knowable then; empty = unresolved."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from market_structure.htf import raw_fact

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


DIRECTIONAL_SWITCH = "pma_directional_assessment"
DIRECTIONAL_VALIDATION_SWITCH = "pma_directional_validation"


def directional_on(settings: Any) -> bool:
    """PMA_DIRECTIONAL_ASSESSMENT (owner, 21 December 2026, P1-P6; off if left out): the PMA's continuous directional
    assessment (pma/direction.py), with the shared market structure given every live price (P2)."""
    return bool(getattr(getattr(settings, "switches", None), DIRECTIONAL_SWITCH, False))


STRUCTURAL_SWITCH = "structural_opportunity_record"


def structural_on(settings: Any) -> bool:
    """STRUCTURAL_OPPORTUNITY_RECORD (owner, 21 December 2026, proposal 1377a18 O1: "Record only first at 0.5, Major
    zones only, all strategies"; off if left out): every recorded strategy's prospective record carries the structural
    opportunity assessment (pma/opportunity.py). Recording only: nothing reads it to admit, refuse, size or exit."""
    return bool(getattr(getattr(settings, "switches", None), STRUCTURAL_SWITCH, False))


def directional_validation_on(settings: Any) -> bool:
    """PMA_DIRECTIONAL_VALIDATION (P3; off if left out): the PMA validation step's verdict (for the strategies whose
    PMA_VALIDATION_<STRATEGY> is on) is the directional assessment's, not the single scenario's latest event.
    Needs PMA_DIRECTIONAL_ASSESSMENT."""
    sw = getattr(settings, "switches", None)
    return directional_on(settings) and bool(getattr(sw, DIRECTIONAL_VALIDATION_SWITCH, False))


def validation_on(settings: Any) -> bool:
    """Any PMA_VALIDATION_<STRATEGY> switch on (strategies.common.pma_validation_on): the recorder builds its PMA."""
    from strategies.common import pma_validation_on
    return pma_validation_on(settings)


# the PMA's movement statuses as the PMA validation step reads them (pma.evidence.MOVEMENT_STATUS; no other status)
SUPPORTED_STATUS = ("materialising", "continuing")
CONTRADICTED_STATUS = ("failing", "reversing")


def outcome_of(status: str | None) -> str:
    return ("supported" if status in SUPPORTED_STATUS else "contradicted" if status in CONTRADICTED_STATUS
            else "unresolved")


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


class DecisionSnapshot:
    """Decision-time references; recording may occur after more than one completed candle."""
    def __init__(self, planner, context, reading):
        self.planner, self.context, self.reading = planner, context, reading


class ProspectiveRecorder:
    """Built by the engine. While every switch is off it holds nothing and every call returns {} at once."""

    def __init__(self, engine: Any):
        self.e = engine
        self.s = engine.s
        self.on = switched_on(engine.s) or validation_on(engine.s) or directional_on(engine.s)
        self.operational = directional_validation_on(engine.s)
        self.directional = directional_on(engine.s)     # PMA_DIRECTIONAL_ASSESSMENT (P1, P2, P4, P5)
        self._direction: dict | None = None             # the latest directional assessment (pma/direction.py)
        self._quoted_start = None       # the 5-minute bar whose ticks the shared structure was given one by one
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
        self._news_store = None         # the calendar copy, read again when its UK day or the file changes
        self._news_day = None
        self._news_seen = None          # the calendar file's (modification time, size) when last read
        self._next_end = None           # the end of the candle forming after the PMA's last finished candle
        self._last_fed = None           # the time of the last live price given to the PMA
        self._file_class = None
        self.live: frozenset = frozenset()  # the live record scenarios ("P:<id>") as of the latest current()
        self._published_at = None       # MARKET_ASSESSMENT_PUBLISH: when pma.json was last written
        if self.on:
            from pma.evidence import PMA
            self.pma = PMA(Decimal(self.s.market.points_per_pip))
            self._build_structure()
            if not self.replay:         # the planner's live file, read now (at start-up), then after each event
                from stp.source import FileSource
                self._file_class = FileSource
                self._file = FileSource(self.s)
                try:
                    self._file.current()
                except Exception as ex:                 # noqa: BLE001
                    self._warn("the planner's file", ex)

    def _warn(self, what: str, ex: BaseException) -> None:
        if not self.warned:
            log.warning("PROSPECTIVE_RECORD: %s failed (%s: %s); %s. Warned once.", what, type(ex).__name__, ex,
                        "operational evidence may be unresolved" if getattr(self, "operational", False)
                        else "recorded as null; recording only")
            self.warned = True

    # ---- the planner's published file (read only) -------------------------------------------------------------

    def snapshot(self) -> Any:
        """At an idea or an open, before its order: the planner's state as already in memory, by reference (no file
        read, parse or stat). Live: the freshest of the copies of the planner's file the engine already holds (this
        recorder's own, read after every event, and the strategies' own sources, read by the decision itself), by
        the file's modification time as last seen. A replay (snapshots by time): None, read at the moment itself."""
        if self.replay or self.source is not None or self._file is None:
            return None
        best, runner = self._file, getattr(self.e, "runner", None)
        for src in (getattr(runner, "stp", None), getattr(runner, "stp_structural_source", None)):
            if (isinstance(src, self._file_class) and src.path == self._file.path and src._seen is not None
                    and (best._seen is None or src._seen[0] > best._seen[0])):
                best = src
        return (best._state,)

    def refresh(self) -> None:
        """After every event's orders: the planner's live file read again if it has changed (stp.source.FileSource:
        its modification time and size), so the next event's snapshot is current."""
        if self._file is not None:
            try:
                self._file.current()
            except Exception as ex:                     # noqa: BLE001
                self._warn("the planner's file", ex)

    def state_at(self, t: datetime, planner: Any = None) -> Any:
        if planner is not None:                         # a snapshot taken at the decision (snapshot())
            return planner[0]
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
            v = self._news_version(s)
            if self._news_store is None or self._news_day != a or v != self._news_seen:
                self._news_store, self._news_day, self._news_seen = read_store(s), a, v
            cal = list(self._news_store.get("events", []))
            fc = news_forecasts(time_directions(s, s.market.pair, a, b, cal))
            return tuple(fc) + tuple(record_news_entries(news_context(s, self._news_store, as_of=t, start=a, end=b)))
        except Exception as ex:                         # noqa: BLE001
            self._warn("the news context", ex)
            return ()

    @staticmethod
    def _news_version(s: Any) -> tuple | None:
        """The calendar store's (modification time, size), as stp.source.FileSource checks the planner's file: the
        store is read again when it changes (the actuals fetched during the day). Read only."""
        from news.finnhub import store_path
        try:
            st = store_path(s).stat()
        except OSError:
            return None
        return (st.st_mtime_ns, st.st_size)

    def current(self, t: datetime, news: tuple = (), planner: Any = None) -> dict:
        from planner.prospective import live_from_state
        cur = live_from_state(self.state_at(t, planner), news)
        for rs in cur.values():
            for r in rs:
                self._add_record(r)
        self.live = frozenset("P:" + r.identity for rs in cur.values() for r in rs)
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

    # ---- PMA_VALIDATION_<STRATEGY>: the one decision read (LEVEL_2_DECISION_USE) -----------------------------------

    def validation(self, strategy: str, t: datetime, direction: str, entry, own: dict | None = None) -> dict:
        """The PMA validation step's verdict for one idea, at decision time and in memory: the planner state by
        snapshot() (a reference, no file read), the PMA as of the last flush (the previous event; never flushed here),
        the strategies' own finished candles. The one recorder call before a send (it is the decision itself). {basis, outcome, why,
        membership, movement_status}. The STP movement is used ONLY when the idea belongs to it (its PMA reading:
        materialising/continuing supported, failing/reversing contradicted, otherwise unresolved). Any other
        membership (no anticipated movement, direction only, not yet active, beyond destination or invalidation,
        invalidated, destination reached) gives no STP-based verdict: the strategy's own movement (`own`, from
        strategies.common.own_movement) is judged instead, a PMA scenario of its own (origin, its own stop, its own
        take profit) given the finished 5-minute candles from its setup to the idea's own time `t` (never a candle ending
        after it: on the idea's own candle, no price yet, so not yet observed), with the same statuses. The
        membership is recorded as context. Never raises: a failure is unresolved."""
        from planner.prospective import BELONGS, attach, live_from_state
        membership = None
        if directional_validation_on(self.s):
            return self._directional_validation(strategy, t, direction, entry, own)
        try:
            snap = self.snapshot()                      # live: the in-memory reference (no file read)
            live = not self.replay and self.source is None
            state = (snap[0] if snap is not None else None) if live else self.state_at(t)    # replay: by t
            cur = live_from_state(state)
            att = attach(strategy, t, direction, entry, cur, progress=self.progress(cur))
            membership = att.membership
            if membership == BELONGS:
                a = self._assess("P:" + att.record) or {}
                st = a.get("movement_status")
                why = (f"STP movement {att.record}: {st}" if st else
                       f"STP movement {att.record}: {a.get('not_representable') or 'no PMA reading yet'}")
                return {"basis": "STP movement", "outcome": outcome_of(st), "why": why, "membership": membership,
                        "movement_status": st}
        except Exception as ex:                         # noqa: BLE001
            self._warn("the PMA validation's STP movement", ex)
        return self._own(strategy, t, direction, own, membership)

    def _directional_validation(self, strategy: str, t: datetime, direction: str, entry, own: dict | None = None) -> dict:
        """P3 (PMA_DIRECTIONAL_VALIDATION): the verdict is the directional assessment's for the idea's direction; the
        STP membership is recorded as context only (an anticipated movement neither supports nor refuses: P4)."""
        from pma.direction import verdict
        membership = None
        try:
            from planner.prospective import attach, live_from_state
            snap = self.snapshot()
            live = not self.replay and self.source is None
            state = (snap[0] if snap is not None else None) if live else self.state_at(t)
            cur = live_from_state(state)
            membership = attach(strategy, t, direction, entry, cur, progress=self.progress(cur)).membership
        except Exception as ex:                         # noqa: BLE001
            self._warn("the PMA validation's STP context", ex)
        v = verdict(getattr(self, "_direction", None), direction)
        out = {"basis": "PMA directional assessment", "outcome": v["outcome"], "why": v["why"],
               "membership": membership, "movement_status": v.get("category"),
               "assessment_at": (getattr(self, "_direction", None) or {}).get("at")}
        if v["outcome"] != "contradicted":
            # At execution the caller supplies actual prices. For live setup checks the chart trigger
            # is nominal, so translate fixed distances to the executable quote already in memory.
            tick = getattr(getattr(self, "e", None), "_pma_tick", None)
            if own and own.get("setup") is not None and tick is not None and not getattr(self, "replay", False):
                original = Decimal(str(entry))
                entry = tick.buy if direction == "buy" else tick.sell
                delta = entry - original
                own = dict(own)
                if own.get("stop") is not None and not own.get("price_stop"):
                    own["stop"] += delta
                if own.get("target") is not None:
                    own["target"] += delta
            why = self._structural_refusal(strategy, direction, entry, own)
            if why:
                out |= {"outcome": "contradicted", "why": why, "structural": True}
        return out

    def _structural_refusal(self, strategy: str, direction: str, entry: Any, own: dict | None) -> str | None:
        """Decisions A(ii) and B (owner, 22 December 2026), inside the one validation step: the idea is contradicted
        when (ii) it continues into a range edge Market Intelligence's latest edge event has already reached (a
        genuine Breakout setup beyond the edge is not a rotation), including a continuation idea beyond the
        destination while the hourly classifier still reads ranging, or (B) the reward the structure leaves it
        (pma/opportunity.py available: the nearest Major zone, range edge, opposing protected level or its own
        target) against its own stop is below the 0.5 reference. STP structural keeps its own minimum (1). None: no
        refusal (also when unknown). Never raises."""
        from strategies.common import BREAKOUT, STP_STRUCTURAL
        if strategy == STP_STRUCTURAL:
            return None
        try:
            from pma.opportunity import assess, available
            ppp = self.s.market.points_per_pip
            mi = self._context()
            e = Decimal(str(entry))
            rd = self._range_destination(mi, direction, e, ppp)
            # Crossing the destination does not give a rotation fresh room. A quote outside an
            # hourly range is not confirmation of its breakout. Preserve Breakout's own setup
            # (confirmed by the hourly layer) and trades directed back towards the range.
            if rd and rd.get("beyond") == rd["destination_edge"] and strategy != BREAKOUT:
                return (f"the movement is beyond its range {rd['destination_edge']} destination "
                        f"{rd['destination']}, but the hourly breakout is not confirmed")
            if rd and rd.get("reached"):
                le = rd["last_edge"]
                return (f"the movement's destination, the range {rd['destination_edge']} {rd['destination']}, is "
                        f"already reached (Market Intelligence: {le['kind']}, test {le['test']}, "
                        f"{le['time_utc'][11:16]} UTC); continuing through it is a breakout, a different movement")
            stop = (own or {}).get("stop")
            target = (own or {}).get("target")
            if stop is None:
                return None
            got = available(assess(direction, e, stop, target, mi, getattr(self, "_direction", None), None, ppp, rd))
            if got["below_reference"]:
                return (f"available reward {got['reward_pips']} pips to {got['reward_to']} against its stop "
                        f"{got['risk_pips']} pips: below the 0.5 reference (rounded R:R {got['rr']})")
        except Exception as ex:                         # noqa: BLE001
            self._warn("the structural opportunity check", ex)
        return None

    def _own(self, strategy: str, t: datetime, direction: str, own: dict | None, membership: str | None) -> dict:
        base = {"basis": "strategy's own movement", "membership": membership}
        if not own:
            return base | {"outcome": "unresolved", "why": "the strategy's own movement is not known",
                           "movement_status": None}
        try:
            from pma.evidence import PMA, Level, Scenario
            known = own["known_at"]
            p = PMA(Decimal(self.s.market.points_per_pip))
            sign = 1 if direction == "buy" else -1
            origin = Decimal(str(own["origin"]))
            stop = None if own.get("stop") is None else Decimal(str(own["stop"]))
            target = None if own.get("target") is None else Decimal(str(own["target"]))
            left = []                   # the strategy's own levels the PMA cannot take against this origin (omitted)
            if stop is not None and sign * (stop - origin) > 0:
                stop = None
                left.append("stop ahead of the setup's origin")
            if target is not None and sign * (target - origin) <= 0:
                target = None
                left.append("take profit not beyond the setup's origin")
            ref = own.get("reference")
            sc = Scenario(strategy, f"V:{strategy}", "up" if direction == "buy" else "down", known,
                          Level(origin, known, f"{strategy} setup origin ({own.get('origin_source')})"),
                          destination=None if target is None else Level(target, known, f"{strategy} take profit"),
                          stop=None if stop is None else Level(stop, known, f"{strategy} stop"),
                          structural_reference=None if ref is None else Level(Decimal(str(ref)), known,
                                                                               f"{strategy} level"),
                          premise=own.get("premise", "directional"))
            p.add(sc)
            side = self.s.chart.price
            for c in getattr(getattr(self.e, "runner", None), "week", None) or ():
                if c.start < known or c.end > t:   # only price known at the idea's own moment (no look-ahead)
                    continue
                hi, lo, cl = (getattr(c, f"{side}_{f}", None) for f in ("high", "low", "close"))
                if hi is None:
                    hi, lo, cl = c.high, c.low, c.close
                p.on_m5_close(c.start, c.end, hi, lo, cl, (), has_ticks=False)
            a = p.assess(sc.identity)
            st = a["movement_status"]
            d = a.get("defining_evidence") or {}
            return base | {"outcome": outcome_of(st), "movement_status": st,
                           "why": f"own movement from {own.get('origin_source')} {origin} since "
                                  f"{known.strftime('%H:%M')} ({own.get('setup')}): {st}"
                                  + (f", {d.get('kind')}" if d.get("kind") else "")
                                  + (f" ({'; '.join(left)})" if left else "")}
        except Exception as ex:                         # noqa: BLE001
            self._warn("the PMA validation's own movement", ex)
            return base | {"outcome": "unresolved", "why": f"the strategy's own movement could not be judged ({ex})",
                           "movement_status": None}

    # ---- the PMA's prices ---------------------------------------------------------------------------------------

    def on_price(self, t: datetime, price: Any, bid: Any = None, offer: Any = None) -> None:
        """A live price (chart side), after its event's orders: given to the PMA at once (pma.evidence.PMA.on_tick)
        when it lies in the candle forming after the PMA's last finished candle; otherwise (that candle has not yet
        finished, or no candle has yet) kept until its candle has finished (on_candle), so the PMA never sees a
        price after a later one or a candle after a later price. A price older than the PMA's clock is not given."""
        if self.pma is None or price is None:
            return
        try:
            p = Decimal(str(price))
            if getattr(self, "operational", False):
                from datetime import timedelta
                if self._next_end is None:
                    start = t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)
                    self._next_end = start + timedelta(minutes=5)
                self.drain_pending()
            if self._next_end is None or self._pending or t >= self._next_end:
                self._pending.append((t, p, bid, offer))
                if getattr(self, "operational", False):
                    # The preceding candle has not arrived. Never use its direction as current evidence.
                    self._direction = None
            elif self.pma.clock is None or t >= self.pma.clock:
                self.pma.on_tick(t, p)
                self._last_fed = t
                self._structure_tick(t, bid, offer)
                if self._waiting:
                    self._add_waiting()
        except Exception as ex:                         # noqa: BLE001
            if getattr(self, "operational", False):
                self._direction = None
            self._warn("a price for the PMA", ex)

    def _build_structure(self) -> None:
        """The shared market structure the PMA's structure events come from (market_structure.htf.Live), built and
        primed here, when the engine is built and before it starts: its warm-up (the weekly and daily records, the
        hourly layer's rebuild from its anchor) is never done inside a tick. Its clock starts at the start of the
        5-minute candle in progress (a replay: the engine's start). Its candle store parses each day file once and
        reads it again only once the file has changed (market_structure.htf.StatMemoStore: the same candles)."""
        self._ms, self._ms_off = None, False
        store, now = getattr(self.e, "store", None), getattr(self.e, "now", None)
        if store is None or now is None:
            self._ms_off = True                         # no candle store (a test's pretend engine): no structure
            return
        try:
            from market_structure.htf import Live, StatMemoStore
            t = now().astimezone(UTC)
            t = t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)
            self._ms = Live(t, settings=self.s, store=StatMemoStore(store), evidence=False)
            self._ms.prime()
        except Exception as ex:                         # noqa: BLE001
            self._structure_failed(ex)
            return
        if getattr(self, "directional", False):
            self._start_warm(t, store)

    # ---- the 5-minute warm-up (owner, 21 December 2026: "initialise the shared 5-minute structure from existing
    # completed historical candles at startup"; PMA_DIRECTIONAL_ASSESSMENT only) ----------------------------------------

    def _start_warm(self, t: datetime, store: Any) -> None:
        """Live.warmed: the shared structure as a run that never stopped since the hourly layer's anchor would hold it
        at t. It costs minutes (the hourly layer is stepped at every past 5-minute candle), so live it is built on its
        own thread with its own candle store reader; the structure built at start-up serves meanwhile (readings as
        before the warm-up existed) and the warmed one replaces it at a finished candle (_take_warm, on the engine's
        thread). A replay builds it here, before its first candle (deterministic). A failure: the start-up structure
        stays, warned."""
        import threading
        from market_structure.htf import Live, StatMemoStore
        self._warm, self._warm_state, self._warm_error = None, "warming", None

        def work():
            try:
                w = Live.warmed(t, settings=self.s, store=StatMemoStore(store), evidence=False)
                w.prime()
                self._warm = w
            except Exception as ex:                     # noqa: BLE001
                self._warm_error = ex
        if self.replay:
            work()
            self._take_warm(None)
            return
        th = threading.Thread(target=work, name="pma-structure-warm-up", daemon=True)
        self._warm_thread = th
        th.start()

    def _take_warm(self, c: Any) -> None:
        """At a finished candle c (before it is closed), once the warm-up is done: the warmed structure is stepped
        through the stored candles finished since its clock and before c, then replaces the start-up one; c is then
        closed on it as a bar (its prices went to the start-up structure). Engine thread only."""
        if getattr(self, "_warm_state", None) != "warming":
            return
        if self._warm_error is not None:
            self._warm_state = "failed"
            log.warning("PROSPECTIVE_RECORD: the shared 5-minute structure's warm-up failed (%s: %s); the structure "
                        "built at start-up continues. Recording only.", type(self._warm_error).__name__,
                        self._warm_error)
            return
        w = self._warm
        if w is None:
            return                                      # still warming
        until = w.clock if c is None else c.start
        for x in sorted(w.st.read_range("5m", w.clock, until), key=lambda x: x.start):
            if x.start >= w.clock and x.end <= until:
                w.step(x)
                w.past.append(raw_fact(w.ob, x, self.s.chart.price))
        self._ms, self._warm, self._warm_state = w, None, "ready"
        self._quoted_start = None                       # c's prices went to the start-up structure: c is a bar here

    def warm_status(self) -> dict:
        st = getattr(self, "_warm_state", None)
        ms = getattr(self, "_ms", None)
        return {"state": st or "not used",
                "from": None if st != "ready" or getattr(ms, "warmed_from", None) is None else ms.warmed_from.isoformat()}

    def _structure_failed(self, ex: BaseException) -> None:
        self._ms, self._ms_off = None, True
        log.warning("PROSPECTIVE_RECORD: the shared market structure failed (%s: %s); no structure events from now "
                    "on. Recording only: no idea or order is delayed or blocked.", type(ex).__name__, ex)

    def structure_events(self, c: Any) -> tuple:
        """The M5 / hourly structure events the shared market structure publishes at c's close (market_structure.htf
        Live.close), from the candle store as at c.end only (no planner file, no later candle). The recorder's own
        instance of the shared module: it never steps the strategies' hourly layer, so nothing here can change a setup.
        A failure: no structure events from then on (the PMA's readings say only what the price did), warned once."""
        if getattr(self, "_warm_state", None) == "warming":
            try:
                self._take_warm(c)
            except Exception as ex:                     # noqa: BLE001
                self._warm_state, self._warm = "failed", None
                log.warning("PROSPECTIVE_RECORD: the shared 5-minute structure's warm-up failed at its hand-over "
                            "(%s: %s); the structure built at start-up continues.", type(ex).__name__, ex)
        ms = getattr(self, "_ms", None)
        if ms is None or getattr(self, "_ms_off", False) or c.end <= ms.clock:
            return ()
        try:
            quoted = getattr(self, "_quoted_start", None) == c.start      # its ticks were given one by one (P2): not given again
            self._quoted_start = None
            if not quoted:                      # P2 off, or no price came in the bar: the close exactly as before
                return tuple(ms.close(c))
            return tuple(ms.close(c, quoted=True))
        except Exception as ex:                         # noqa: BLE001
            self._structure_failed(ex)
            return ()

    # ---- PMA_DIRECTIONAL_ASSESSMENT (P1, P2, P4, P5) ------------------------------------------------------------

    def _structure_tick(self, t: datetime, bid: Any, offer: Any) -> None:
        """P2: a live broker price to the shared market structure as it comes (Live.tick), in the same order and under
        the same rule as the PMA's own prices (only the bar forming after the last finished candle), then the
        directional assessment refreshed. A failure: no structure from then on, warned (never reaches trading)."""
        if not getattr(self, "directional", False):
            return
        ms = getattr(self, "_ms", None)
        if ms is None or getattr(self, "_ms_off", False) or bid is None or offer is None:
            return
        try:
            if ms.tick(t, bid, offer):
                self._quoted_start = t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)
        except Exception as ex:                         # noqa: BLE001
            self._structure_failed(ex)
            return
        self._refresh_direction(t)

    def _context(self) -> Any:
        """Market Intelligence as the engine already holds it (its context source's last reading: no file read)."""
        if getattr(self, "operational", False) and hasattr(self, "_decision_context"):
            return self._decision_context
        src = getattr(self.e, "context_source", None)
        last = getattr(src, "last", None)
        return None if not last else last[1]

    def _refresh_direction(self, at: datetime) -> None:
        if not getattr(self, "directional", False):
            return
        ms = getattr(self, "_ms", None)
        if ms is None:
            self._direction = None
            return
        try:
            from pma.direction import reading
            self._direction = reading(ms.ob, self._context(), at)
        except Exception as ex:                         # noqa: BLE001
            self._direction = None
            self._warn("the PMA directional assessment", ex)

    def direction_now(self) -> dict | None:
        """The latest directional assessment, as of its observed price or candle. Reads only."""
        return getattr(self, "_direction", None)

    def directional_verdict(self, direction: str) -> dict:
        """P6's one read (safety rule 12, OPPOSITE_POSITION_RULE=pma): a movement in `direction` against the latest
        directional assessment. Never raises: a failure is unresolved."""
        try:
            from pma.direction import verdict
            return verdict(getattr(self, "_direction", None), direction)
        except Exception as ex:                         # noqa: BLE001
            self._warn("the PMA directional verdict", ex)
            return {"outcome": "unresolved", "why": "the PMA directional assessment failed"}

    def on_candle(self, c: Any, planner: Any = None, *, decision: bool = False) -> None:
        """A finished 5-minute candle (chart side): the prices kept for it, then the candle (with ticks when any of its
        prices was given), then the prices kept that lie in the next candle. Prices already given are never given
        again: the candle's high, low and close count as price only when it had no prices (the PMA's contract)."""
        if self.pma is None:
            return
        try:
            if self.pma.clock is not None and c.end <= self.pma.clock:
                return                                  # already seen (a restart's history)
            keep, ticks = [], self._last_fed is not None and self._last_fed >= c.start
            for t, p, bid, offer in self._pending:
                if t >= c.end:
                    keep.append((t, p, bid, offer))
                elif t >= c.start and (self.pma.clock is None or t >= self.pma.clock):
                    self.pma.on_tick(t, p)
                    self._structure_tick(t, bid, offer)
                    ticks = True
            self._pending = keep
            side = self.s.chart.price                   # the chart side ("sell": the bid), as the strategies
            hi, lo, cl = (getattr(c, f"{side}_{f}", None) for f in ("high", "low", "close"))
            if hi is None:
                hi, lo, cl = c.high, c.low, c.close
            self.pma.on_m5_close(c.start, c.end, hi, lo, cl, self.structure_events(c), has_ticks=ticks)
            self._next_end = c.end + (c.end - c.start)
            if decision:
                # Stop at the completed candle; no later queued tick may affect its decision.
                self._refresh_direction(c.end)
            else:
                keep, self._pending = self._pending, []
                for t, p, bid, offer in keep:
                    self.on_price(t, p, bid, offer)
                self.record_candle(c, planner)
                self._refresh_direction(c.end)
        except Exception as ex:                         # noqa: BLE001
            if getattr(self, "operational", False):
                self._direction = None
            self._warn("the PMA's candle", ex)

    def drain_pending(self) -> None:
        """Feed only ticks whose preceding candle has been processed, in arrival order."""
        if self._next_end is None or not self._pending:
            return
        keep = []
        for t, p, bid, offer in self._pending:
            if t >= self._next_end:
                keep.append((t, p, bid, offer))
            elif self.pma.clock is None or t >= self.pma.clock:
                self.pma.on_tick(t, p)
                self._last_fed = t
                self._structure_tick(t, bid, offer)
        self._pending = keep
        if keep:
            self._direction = None
        if self._waiting:
            self._add_waiting()

    def record_candle(self, c: Any, planner: Any = None) -> None:
        """Publish and record after orders; do not advance operational evidence again."""
        self.current(c.end, planner=planner)
        self._add_waiting()
        self.publish_structure(c.end)

    # ---- the field ----------------------------------------------------------------------------------------------

    def fields(self, strategy: str, t: datetime, direction: str, entry, stop=None, target=None,
               reference: str | None = None, planner: Any = None) -> dict:
        if not self.on or not switched_on(self.s, strategy):
            return {}
        from planner.prospective import BELONGS, attach, recorded_fields
        import dataclasses
        try:
            held = planner if isinstance(planner, DecisionSnapshot) else None
            if held is not None:
                planner = held.planner
            news = self.news_at(t)
            cur = self.current(t, news, planner)
            if reference is not None:
                self._add_strategy(reference, strategy, t, direction, entry, stop, target)
            att = attach(strategy, t, direction, entry, cur, stop=stop, target=target, progress=self.progress(cur))
            rec = None if att.record.startswith("no ") else "P:" + att.record
            # no anticipated movement: the moment's news context all the same (the record's own, otherwise)
            att = dataclasses.replace(att, news=att.news if rec else news, record_pma=self._assess(rec),
                                      strategy_pma=self._assess(self._by_ref.get(reference)) if reference else None)
            # an idea: the strategy's own stop and target are not known yet (the order sender sets them): None
            out = recorded_fields({}, att, True)
            if getattr(self, "directional", False) and isinstance(out.get(FIELD), dict):
                out[FIELD] = dict(out[FIELD]) | {"pma_direction": self.directional_record(direction, held=held)}
            if structural_on(self.s) and isinstance(out.get(FIELD), dict):
                out[FIELD] = dict(out[FIELD]) | {"structural_opportunity": self.structural_record(
                    strategy, t, direction, entry, stop, target,
                    att.record_destination if att.membership == BELONGS else None, held=held)}
            return out
        except Exception as ex:                         # noqa: BLE001
            self._warn("the prospective record", ex)
            return {FIELD: None}

    def structural_record(self, strategy: str, t: datetime, direction: str, entry: Any, stop: Any = None,
                          target: Any = None, stp_destination: Any = None, held: Any = None) -> dict | None:
        """O1 (record only): the idea's or trade's room to the first Major Market Intelligence zone ahead against the
        strategy's own stop (pma/opportunity.py). An idea's stop and target are the strategy's own distances (its
        stop when it is a distance; a stop set as a price at the order, stop_price()'s: the level reversal's, the
        session sweep's, STP structural's and Momentum's, is known only at the open); a trade's are its own prices.
        Never raises (recording only)."""
        from pma.opportunity import assess
        from strategies.common import (LEVEL_REVERSAL, MOMENTUM, SESSION_SWEEP, STP_STRUCTURAL, stop_loss_pips,
                                       take_profit_pips)
        try:
            e = Decimal(str(entry))
            ppp = Decimal(self.s.market.points_per_pip)
            sign = 1 if direction in ("buy", "up") else -1
            # the strategies whose stop is a price set at the order (stop_price()): known only at the open
            if stop is None and strategy not in (LEVEL_REVERSAL, SESSION_SWEEP, STP_STRUCTURAL, MOMENTUM):
                pips = stop_loss_pips(self.s, strategy)
                stop = None if pips is None else e - sign * Decimal(pips) * ppp
            if target is None and stop is not None and strategy != STP_STRUCTURAL:
                tp = take_profit_pips(self.s, strategy, direction=direction)
                target = None if tp is None else e + sign * Decimal(tp) * ppp
            mi = held.context if held is not None else self._context()
            reading = held.reading if held is not None else getattr(self, "_direction", None)
            out = assess(direction, e, stop, target, mi, reading,
                         stp_destination, ppp, self._range_destination(mi, direction, e, ppp))
            out["strategy"], out["at"] = strategy, t.isoformat()
            return out
        except Exception as ex:                         # noqa: BLE001
            self._warn("the structural opportunity record", ex)
            return None

    def directional_record(self, direction: str, held: Any = None) -> dict | None:
        """The common PMA assessment on a record (D4: all eight strategies): the verdict for its direction, the movement
        materialising and each layer's category. Recording only."""
        r = held.reading if held is not None else getattr(self, "_direction", None)
        if r is None:
            return None
        from pma.direction import verdict
        return {"verdict": verdict(r, direction), "materialising": r["materialising"],
                "immediate": {k: r["immediate"].get(k) for k in ("category", "confirmation", "leg", "phase",
                                                                 "protected", "why")},
                "hourly": {k: r["hourly"].get(k) for k in ("category", "state", "direction",
                                                          "relation_to_prevailing")},
                "prevailing": {k: r["prevailing"].get(k) for k in ("category", "direction", "condition")},
                "at": r["at"]}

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

    # ---- MARKET_ASSESSMENT_PUBLISH: the dashboard's market-assessment files (display only) ---------------------------

    def structure_assessment(self) -> dict | None:
        """The shared market structure's five-scale assessment as it stands (market_structure.htf Live.assessment),
        read only: never builds, steps or switches off the recorder's instance (structure_events owns it). None
        while it is not built (before the first candle, not merged into this build, or after a failure)."""
        ms = getattr(self, "_ms", None)
        if ms is None:
            return None
        import json
        from market_structure.htf import jsonable       # a json.dumps default (Decimal, datetime, dataclass, tuple)
        return json.loads(json.dumps(ms.assessment(higher=False), default=jsonable))

    def publish_due(self, t: datetime) -> bool:
        """pma.json is due at t: the switch on, the PMA running, live (never a replay), and at least
        dashboard.status_every_seconds since the last one (the dashboard's existing refresh cadence)."""
        if self.pma is None or self.replay or not publishing(self.s):
            return False
        last = self._published_at
        return last is None or (t - last).total_seconds() >= self.s.dashboard.status_every_seconds

    def _reading(self, sid: str) -> dict | None:
        """The PMA's reading of one scenario now (PMA.assess reads only: no scenario added, no clock moved)."""
        if sid in self._unrepresentable:
            return {"scenario": sid, "not_representable": self._unrepresentable[sid]}
        if sid not in self.pma.states:
            return None
        try:
            a = self.pma.assess(sid)
        except ValueError:
            return None
        return summary(a) | {"price_known_at": a.get("price_known_at")}

    def publish_pma(self, t: datetime) -> None:
        """MARKET_ASSESSMENT_PUBLISH (owner, 21 December 2026: "Publish PMA's latest tick-level assessment at the
        existing dashboard refresh cadence, independently of candle completion ... Do not write a file on every tick
        or delay order execution. Publish from existing in-memory information"). Called from the engine's queue after
        the price event's orders, only when publish_due: pma.json with the PMA's reading of every live record
        scenario and every open trade's scenario (this recorder's own _by_ref), from the PMA in memory. Read only.
        A failure is warned once and never reaches trading."""
        if not self.publish_due(t):
            return
        self._published_at = t
        try:
            body = {"schema": PMA_SCHEMA, "pair": self.s.market.pair, "written_utc": _iso(datetime.now(UTC)),
                    "as_of_utc": _iso(t), "clock_utc": _iso(self.pma.clock), "last_price_utc": _iso(self._last_fed),
                    "producer": PRODUCER_NAME,
                    "records": {sid: self._reading(sid) for sid in sorted(self.live)},
                    "trades": {ref: self._reading(sid) for ref, sid in sorted(self._by_ref.items())}}
            if getattr(self, "directional", False):
                body |= self._directional_body()
            _write(assessment_folder(self.s) / PMA_FILE, body)
        except Exception as ex:                         # noqa: BLE001
            self._warn("the market-assessment PMA file", ex)

    def _directional_body(self) -> dict:
        """pma.json's directional part (display only): the assessment, each live STP record's anticipated direction
        read against it (P4: an anticipated movement is not a materialising one), and each open position's (P5: every
        open trade the order sender holds, those taken over at a restart included; display only, no exit)."""
        from pma.direction import verdict
        r = getattr(self, "_direction", None)
        recs = {}
        for sid in sorted(self.live):
            st = self.pma.states.get(sid)
            if st is not None:
                recs[sid] = verdict(r, st.sc.direction)
        pos = []
        sender = getattr(self.e, "sender", None)
        for tr in list(getattr(sender, "trades", {}).values()):
            if getattr(tr, "status", None) != "open":
                continue
            pos.append({"reference": tr.reference, "deal_id": tr.deal_id, "strategy": tr.strategy,
                        "direction": tr.direction, "opened_utc": _iso(tr.opened_at),
                        "reading": verdict(r, tr.direction), "rotation": self._rotation(tr, r)})
        return {"direction": r, "records_against_direction": recs, "positions": pos,
                "structure_warm_up": self.warm_status()}

    def movement_action(self, t: Any, price: Any) -> list[tuple[str, str]]:
        """Decisions D, F, G (owner, 22 December 2026): the PMA's reading of an open trade's movement, as the actions
        the engine applies through the trade manager (trading/engine.py _movement):
          ("protect", why): the movement confirmed AGAINST the trade (also how a credible opposite opportunity shows:
              decision F), or the trade's own movement failing (its 5-minute leg breached, a failed extension: loss of
              its structural protection);
          ("reduce", why): a trade with no structural premise (the tick strategies) inside a recognised range whose
              destination edge Market Intelligence has reached since the trade opened (trades with a premise reach it
              through REGIME_MANAGEMENT's M-2).
        Healthy continuation, a temporary correction, consolidation short of the destination: no action. Never
        raises (a failure: no action)."""
        out: list[tuple[str, str]] = []
        r = getattr(self, "_direction", None)
        if r is None:
            return out
        try:
            from pma.direction import DEVELOPING, verdict
            m, imm = r["materialising"], r["immediate"]
            want = "up" if t.direction == "buy" else "down"
            v = verdict(r, t.direction)
            if v["outcome"] == "contradicted":
                out.append(("protect", f"PMA: the confirmed movement is against the trade ({v['why']})"))
            elif m.get("confirmation") == DEVELOPING and imm.get("developing_against") == want:
                out.append(("protect", f"PMA: the trade's {want} movement is failing ({m.get('why')})"))
            if not getattr(t, "premise", None):
                rd = self._range_destination(self._context(), t.direction, price, self.s.market.points_per_pip)
                e = (rd or {}).get("last_edge")
                if (rd and (rd.get("reached") or rd.get("beyond") == rd["destination_edge"])
                        and e and e["edge"] == rd["destination_edge"]
                        and datetime.fromisoformat(e["time_utc"]) > t.opened_at):
                    out.append(("reduce", f"arrived at the range {rd['destination_edge']} {rd['destination']} "
                                          f"({e['kind']}, test {e['test']})"))
        except Exception as ex:                         # noqa: BLE001
            self._warn("the open trade's movement", ex)
        return out

    def _range_destination(self, mi: Any, direction: str, price: Any, ppp: Any) -> dict | None:
        """The range rotation's destination (pma/direction.py range_destination); a failure here is warned once and
        never loses the rest of the record."""
        try:
            from pma.direction import range_destination
            return range_destination(mi, direction, price, ppp)
        except Exception as ex:                         # noqa: BLE001
            self._warn("the range rotation's destination", ex)
            return None

    def _rotation(self, tr: Any, r: dict | None) -> dict | None:
        """M1 (owner, 22 December 2026; display only): an open trade's range-rotation destination (the hourly range's
        edge in its direction, pma/direction.py range_destination), and what the EXISTING destination management
        (REGIME_MANAGEMENT, analyser/regime.py management_event) does at that edge: M-2 arrival (testing) half closes
        and moves the stop to break-even, M-3 rejection closes, each on an edge event after the trade opened and only
        for a trade with a premise. Never acts; never raises."""
        try:
            price = ((r or {}).get("immediate") or {}).get("price")
            rd = self._range_destination(self._context(), tr.direction, price, self.s.market.points_per_pip)
            if rd is None:
                return None
            e, opened = rd.get("last_edge"), getattr(tr, "opened_at", None)
            after = (e is not None and opened is not None
                     and datetime.fromisoformat(e["time_utc"]) > opened)
            event = None
            if after and e["edge"] == rd["destination_edge"]:
                event = ("M-3 rejection at the destination: close" if e["kind"] == "rejected"
                         else "M-2 arrival at the destination: half close, stop to break-even")
            manager = getattr(getattr(self.e, "manager", None), "trades", {}) or {}
            premise = getattr(manager.get(tr.reference), "premise", None)
            return rd | {"at_destination_since_open": event is not None, "destination_management": {
                "event": event, "acts_on_this_trade": bool(premise),
                "why": ("the trade has a premise: REGIME_MANAGEMENT acts on its own premise's destination"
                        if premise else "no premise for this trade (trend strategies: TREND_STRATEGIES_INDEPENDENT; "
                                        "STP structural and the tick strategies: independent): nothing acts")}}
        except Exception as ex:                         # noqa: BLE001
            self._warn("the open position's rotation", ex)
            return None

    def publish_structure(self, at: datetime) -> None:
        """MARKET_ASSESSMENT_PUBLISH: current.json at each finished 5-minute candle (from on_candle, already after the
        candle's orders): the shared market structure's assessment as it stands. Read only."""
        if self.replay or not publishing(self.s):
            return
        try:
            st = self.structure_assessment()
            body = {"schema": SNAPSHOT_SCHEMA, "pair": self.s.market.pair, "written_utc": _iso(datetime.now(UTC)),
                    "as_of_utc": _iso(at), "producer": PRODUCER_NAME}
            body |= {"structure": st} if st is not None else {
                "structure_unavailable": "the shared market structure is not built in the recorder (not in this "
                                         "build, no candle yet, or it failed: see the log)"}
            _write(assessment_folder(self.s) / SNAPSHOT_FILE, body)
        except Exception as ex:                         # noqa: BLE001
            self._warn("the market-assessment structure file", ex)


MARKET_ASSESSMENT_SWITCH = "market_assessment_publish"
SNAPSHOT_SCHEMA, SNAPSHOT_FILE = "market_assessment/1", "current.json"
PMA_SCHEMA, PMA_FILE = "market_assessment_pma/1", "pma.json"
PRODUCER_NAME = "trading.prospective_recording (engine recorder: shared market structure + PMA)"


def publishing(settings: Any) -> bool:
    return bool(getattr(getattr(settings, "switches", None), MARKET_ASSESSMENT_SWITCH, False))


def assessment_folder(settings: Any):
    """<parent of dashboard.status_folder>/market_assessment/<PAIR> (live: /opt/autobot/data/market_assessment/GBPUSD),
    the folder the dashboard reads (dashboard/assessment.py snapshot_path)."""
    from pathlib import Path
    return Path(settings.dashboard.status_folder).parent / "market_assessment" / settings.market.pair


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _write(path: Any, body: dict) -> None:
    """As the engine's status.json: a temporary file renamed over the old one (atomic; no fsync, so it never holds the
    engine for a disk flush). Display only."""
    import json
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(body, indent=1, default=str) + "\n")
    tmp.replace(path)


def on(engine: Any) -> bool:
    """Any PROSPECTIVE_RECORD_* switch on (the engine queues nothing otherwise)."""
    rec = getattr(engine, "prospective", None)
    return rec is not None and rec.on


def snapshot(engine: Any) -> Any:
    """At the decision, before its order: the planner's state already in memory (ProspectiveRecorder.snapshot)."""
    try:
        return engine.prospective.snapshot()
    except Exception:                                   # noqa: BLE001
        return None


def refresh(engine: Any) -> None:
    rec = getattr(engine, "prospective", None)
    if rec is not None and rec.on:
        rec.refresh()


def warn(engine: Any, what: str, ex: BaseException) -> None:
    rec = getattr(engine, "prospective", None)
    if rec is not None:
        rec._warn(what, ex)


def fields(engine: Any, strategy: str, t: datetime, direction: str, entry, stop=None, target=None,
           reference: str | None = None, held: Any = None) -> dict:
    """The extra keyword arguments for a record: {} while the strategy's switch is off. Never raises. `held`: the
    state taken at the decision (snapshot())."""
    rec = getattr(engine, "prospective", None)
    if rec is None or not rec.on:
        return {}
    try:
        return rec.fields(strategy, t, direction, entry, stop, target, reference, held)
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


def candle(engine: Any, c: Any, held: Any = None) -> None:
    rec = getattr(engine, "prospective", None)
    if rec is not None and rec.on:
        rec.on_candle(c, held)


def publish(engine: Any, t: datetime) -> None:
    """MARKET_ASSESSMENT_PUBLISH, from the engine's flush (after the event's orders): pma.json when it is due."""
    rec = getattr(engine, "prospective", None)
    if rec is not None and rec.on:
        rec.publish_pma(t)


def price(engine: Any, t: datetime, p: Any, bid: Any = None, offer: Any = None) -> None:
    rec = getattr(engine, "prospective", None)
    if rec is not None and rec.on:
        rec.on_price(t, p, bid, offer)
