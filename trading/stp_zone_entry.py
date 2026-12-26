"""STP structural's direct zone entry (STP_STRUCTURAL_ZONE_ENTRY; owner, 14 December 2026: authorisation to build the
executor redesign; defect register autobot_reports 5fbe2ee). Off if left out: nothing here is built and STP structural
runs exactly as before (its own rejection watcher, strategies/stp_structural/strategy.py).

STP (the hourly structural trade plan) is the decision-maker: direction, opportunity, entry zone, destinations, invalidation. This
module is its executor. It opens a trade when the EXECUTABLE price is inside an authorised zone: a BUY when the ask is
inside a live BUY recommendation's zone, a SELL when the bid is inside a live SELL recommendation's zone, both edges
included, no allowance, never widened, never chased. No bounce, rejection, reversal or confirmation candle, breakout
trigger, market-analyser admission or per-candle "already fired" rule is applied.

Every price update the stream delivers (prices/feed.py, every checked tick, in arrival order: prices/service.py
_tick_hook -> Trading.on_tick) is evaluated; the order sender then checks the zone again on its own quote immediately
before anything is sent (orders/sender.py _stp_boundary).

IDENTITY (requirements R1, R2, R6). The executor keeps a book of STP's recommendations by ID (RecommendationBook): the
direction, the zone in force, the lineage, the publication time and an "authorised version" counted by the executor
each time the authorising content (zone, invalidation, destinations) changes. An entry is made FOR one ID: it is never
found by matching zone edges, never moved to another recommendation, and the plan, the order, the trade and the records
carry that ID, its direction, its version and its visit key. A zone amendment keeps the ID; eligibility uses the zone in
force from the moment the executor reads it. Nothing before publication counts: only ticks stamped at or after the
recommendation's creation time are used, each received after the executor has read the recommendation.

VISITS (D-8, owner: one trade per visit). A visit is STP's own D-25 test of the zone (STP's opportunities module
_count_test, stp.authorise.which_test): a test starts with an hourly candle reaching the zone and a new one can start only
after a whole hourly candle more than [rejection] near_level_within_pips clear of it. Its key <lineage>#t<n> is the
order sender's existing one-trade-per-key rule (orders/sender.py used_stp_keys: every opened, unsettled and unclear
order). A continuous stay inside the zone stays one visit: one trade. A trade closing while price is still in the same
visit makes no new entry. A genuine departure (a whole hour clear) and return is a new visit and may trade again. No
cooldown, expiry or departure distance of the executor's own (the review of D-25 against tick-level visits is in the
implementation report; any finer rule is an owner decision). Proposed finer rule, behind STP_ZONE_ENTRY_VISIT_DEPARTURE
(off if left out): within one D-25 test, a visit ends with a FINISHED 5-minute candle wholly more than
near_level_within_pips clear of the zone (P-C8 on the 5-minute candle instead of the hourly one) and the next starts
when price returns; keys <lineage>#t<n> for the test's first visit (unchanged), <lineage>#t<n>.v<m> for later ones.
Worked out from the stored candles, so the same after a restart; a return inside the same 5-minute candle, or before a
whole 5-minute candle clear, is the same visit (tick fluctuations never make a new one).

LIFECYCLE per recommendation (recorded on each change, "STP zone entry", never once per tick): published (read; no
eligible tick yet), awaiting zone entry, inside zone, temporarily refused (with the reason; reassessed on every tick),
suspended (an opposite-direction recommendation eligible at the same tick; BROKEN), order pending (sent, not yet settled
by the broker), position open, visit consumed (the visit's key used: traded, or an unclear order), awaiting independent
revisit (consumed and price outside), ended (completed, invalidated, superseded: no longer in STP's file).

REFUSALS. Every refusal is temporary and reassessed on the next tick, except the visit's key already used (the visit is
consumed). An order the sender or the broker refuses is tried again for the same visit no sooner than
orders.close_retry_seconds later (the existing retry interval for the broker; owner to confirm). Several eligible
recommendations of one direction: the oldest lineage first (then the stronger class), among those whose zone holds the
executable price only. Opposite directions (owner, 14 December 2026, review of f5a12c8): suspended only when a BUY and a
SELL recommendation are BOTH eligible at the same tick, each at its own executable price (the ask inside the BUY zone
and the bid inside the SELL zone, each published, live, its visit unused and no order of it pending or open); zones that
merely overlap somewhere, with only one side's executable price inside, do not suspend: that side trades.

RESTART (R8). Persisted in trade_manager.folder/<PAIR>/stp_zone_entry.json: when each ID was first read, its version
and zone, and the retry times. Open trades, unsettled and unclear orders and used keys come from the order journal, as
for every trade. Nothing is rebuilt from past candles or from today's file applied to the past: after a restart an entry
needs a live tick after the restart. A recommendation first read after a restart counts from then.

Trade management is unchanged: the frozen plan (strategies/stp_structural frozen_plan), the stop at the zone break plus
STP's buffer, the targets, half close, break-even, the structural breaks, the 20:30 close, news, reconciliation, all as
for STP structural before. The account-wide safety rules (orders/sender.py decide: hours, news, one each way, pause,
funds) apply; the market analyser's admission does not (P-STP-IND, R9).

SEQUENTIAL MOVEMENT (STP_SEQUENTIAL_MOVEMENT, STP_SEQUENTIAL_FAILED_PASSAGE; owner, 18 December 2026: ID-1..ID-5, design
autobot_reports fa2786e; both off if left out, and off everything above is exactly as before). One active structural
movement M (rules in stp/movement.py), saved in the state file above under "movement":
  * only the CURRENT plan in each direction (STP's latest evaluation) is ever entered; superseded plans never;
  * M's origin enters in M's direction (its re-entries by the unchanged visit rules); an aligned intermediate plan never
    (SQ-4); an opposing current plan only as M's successor: TERMINAL arrival (its zone contains or lies beyond M's primary
    destination; direct zone entry, every check and safety rule passed) or, with the second switch, FAILED PASSAGE (the
    STP's wick sweep on the current opposing OBSTACLE plan, F1-F5);
  * the successor is initiated, and its order sent, only once every open STP structural trade of M is closed by the
    trade manager's market close (completion close, SQ-3); until then nothing enters;
  * with no movement, the first direction comes from the approach (I1-I4: the last finished 5-minute candle wholly clear
    of each candidate's zone against the plan's expected movement) in place of the pair suspension (SQ-5);
  * M is invalidated by STP's own hourly break rule on M's frozen origin zone (BREAK PENDING for up to
    failed_breakout_within_candles closes); positions keep their own management throughout (no new exit).
Every movement event is recorded as "STP movement"."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from strategies.common import STP_STRUCTURAL

# STP_FIRST_DIRECTION_ONLY (owner, 23 December 2026; off if left out; stp/live_zones.py): "STP structural should work
# in the first direction and the reversal should require the Bollinger bounce strategy or level reversal strategy."
#   * a plan labelled "countertrend reversal" by STP at this moment is never entered, and so never concludes the
#     movement: neither by terminal arrival nor by a failed passage at it;
#   * when a Bollinger bounce or a level reversal opens with its setup at the zone of a live plan in its direction, the
#     open STP structural trades the other way are closed (an exception to D-9, 7 December 2026, for this only);
#   * the movement ends when its STP structural trade closes, so the next plan can be selected (I1-I4, unchanged).
# Any other plan (with the 4-hour direction, or without a label) and its handover: unchanged.

log = logging.getLogger("autobot.trading.stp_zone_entry")
UTC = timezone.utc
KIND = "STP zone entry"
AUTHORISING = ("WAITING", "ACTIVE")
PUBLISHED, AWAITING, INSIDE, REFUSED, SUSPENDED = ("published", "awaiting zone entry", "inside zone",
                                                  "temporarily refused", "suspended")
PENDING, OPEN, CONSUMED, REVISIT, ENDED = ("order pending", "position open", "visit consumed",
                                           "awaiting independent revisit", "ended")
ACCEPTED = "order accepted"
NOT_FIRST = "not the first direction"              # STP_FIRST_DIRECTION_ONLY: a "countertrend reversal" plan
MOVEMENT = "not an entry of the movement"          # STP_SEQUENTIAL_MOVEMENT: superseded / aligned / opposing non-successor


def visit_departure(settings: Any) -> bool:
    """STP_ZONE_ENTRY_VISIT_DEPARTURE (proposed for the owner's approval, 14 December 2026; off if left out): visits
    within one D-25 test are told apart on finished 5-minute candles (ZoneEntry._visit). Off: one visit per D-25 test."""
    return bool(getattr(getattr(settings, "switches", None), "stp_zone_entry_visit_departure", False))


def one_per_physical_visit(settings: Any) -> bool:
    """STP_ONE_ENTRY_PER_PHYSICAL_VISIT (owner, 18 December 2026, C-3; off if left out): one same-direction STP zone
    entry per physical visit of an overlapping zone, across recommendations (ZoneEntry._same_visit_traded)."""
    return bool(getattr(getattr(settings, "switches", None), "stp_one_entry_per_physical_visit", False))


def sequential(settings: Any) -> tuple[bool, bool]:
    """(STP_SEQUENTIAL_MOVEMENT, STP_SEQUENTIAL_FAILED_PASSAGE), each off if left out; the second only with the first."""
    sw = getattr(settings, "switches", None)
    on = bool(getattr(sw, "stp_sequential_movement", False))
    return on, on and bool(getattr(sw, "stp_sequential_failed_passage", False))


def switched_on(settings: Any) -> bool:
    sw = getattr(settings, "switches", None)
    return bool(getattr(sw, "stp_structural", False)) and bool(getattr(sw, "stp_structural_zone_entry", False))


def _d(x: Any) -> Decimal:
    return Decimal(str(x))


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def _parse(s: str | None) -> datetime | None:
    """STP's times (2026-12-15T10:00:00Z) and the executor's own (with milliseconds)."""
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def executable(direction: str, bid: Decimal, ask: Decimal) -> tuple[str, Decimal]:
    return ("bid", _d(bid)) if direction == "sell" else ("ask", _d(ask))


def fingerprint(o: dict) -> str:
    """What authorises an entry: changes to any of it make a new authorised version of the same recommendation."""
    return json.dumps({"trade": o.get("trade"), "zone": [str(o["entry_zone"]["low"]), str(o["entry_zone"]["high"])],
                       "invalidation": o.get("invalidation"), "destinations": o.get("destinations")},
                      sort_keys=True, default=str)


class TickCandle:
    """The 5-minute candle forming now, from EVERY tick (not the once-a-second samples): for STP's catch-up."""
    def __init__(self):
        self.c = None

    def on_tick(self, tick: Any) -> Any:
        from prices.model import Candle
        from prices.calendar import floor_5m
        start = floor_5m(tick.time)
        p = self.c
        if p is None or p.start != start:
            p = Candle("5m", start, start + timedelta(minutes=5), tick.buy, tick.buy, tick.buy, tick.buy,
                       tick.sell, tick.sell, tick.sell, tick.sell)
        else:
            p = Candle("5m", p.start, p.end, p.buy_open, max(p.buy_high, tick.buy), min(p.buy_low, tick.buy), tick.buy,
                       p.sell_open, max(p.sell_high, tick.sell), min(p.sell_low, tick.sell), tick.sell)
        self.c = p
        return p


class ZoneEntry:
    def __init__(self, engine: Any, source: Any = None):
        from stp.source import FileSource
        self.e = engine
        self.s = engine.s
        self.source = source if source is not None else FileSource(engine.s)
        self.path = Path(self.s.trade_manager.folder) / self.s.market.pair / "stp_zone_entry.json"
        self.ppp = Decimal(self.s.market.points_per_pip)
        self.book: dict[str, dict] = {}         # id -> the executor's record of the recommendation
        self.retry_after: dict[str, str] = {}   # visit key -> no new submission before (ISO)
        self.noted: dict[str, tuple] = {}       # id -> the last state recorded (state, reason, key, version)
        self.candle = TickCandle()
        self.disabled: str | None = None
        self._dirty = False
        self._test_cache: dict = {}
        self._visit_ended: dict[str, bool] = {}  # STP_ONE_ENTRY_PER_PHYSICAL_VISIT: trade key -> its visit ended
        self.last_state: dict | None = None
        self.seq, self.fp = sequential(self.s)
        from stp.live_zones import first_direction_only
        self.first_only = first_direction_only(self.s)  # STP_FIRST_DIRECTION_ONLY
        from stp.approach_history import ApproachHistory
        self.approach_history = (ApproachHistory(self.ppp * Decimal(str(self.s.rejection.near_level_within_pips)))
                                 if self.seq and self.first_only else None)
        self.mv: dict | None = None             # STP_SEQUENTIAL_MOVEMENT: the active movement M
        self.mvx: dict = {"current": {"SELL": None, "BUY": None}, "history": [], "swept": [], "pending": None,
                          "h1_through": None}
        self._mv_loaded = False
        self._last_sel = None

    # ---- persistence -------------------------------------------------------------------------------------------

    def _load(self) -> None:
        try:
            st = json.loads(self.path.read_text())
        except FileNotFoundError:
            return
        except (OSError, ValueError) as e:
            log.warning("STP zone entry: its state file %s could not be read (%s): every recommendation counts from now.",
                        self.path, e)
            return
        self.book = st.get("book") or {}
        self.retry_after = st.get("retry_after") or {}
        if self.seq and "movement" in st:
            self.mv = st.get("movement")
            self.mvx.update(st.get("movement_aux") or {})
            self._mv_loaded = True

    def _save(self) -> None:
        if not self._dirty:
            return
        from housekeeping.files import safe_write
        data = {"book": self.book, "retry_after": self.retry_after, "written_utc": _iso(self.e.now())}
        if self.seq:
            data |= {"movement": self.mv, "movement_aux": self.mvx}
        safe_write(self.path, (json.dumps(data, indent=1, default=str) + "\n").encode())
        self._dirty = False

    # ---- start-up ----------------------------------------------------------------------------------------------

    def start(self, now: datetime) -> None:
        """After a restart: the saved book (when each recommendation was first read, its version); the file read now.
        Nothing is rebuilt from past prices: an entry needs a live tick after this."""
        self._load()
        state = self.source.current()
        self._sync(state, now)
        if self.seq:
            self._mv_start(state, now)
        self._save()
        self.e.book.decision(KIND, now, event="started", recommendations=sorted(self.book),
                             note="no setup is rebuilt from past prices; entries need live ticks from now")

    # ---- the book --------------------------------------------------------------------------------------------

    def _sync(self, state: dict | None, now: datetime) -> None:
        if state is not None and state is self.last_state:
            return                                      # the same file as on the last tick (FileSource caches it)
        self.last_state = state
        if not state or not isinstance(state.get("opportunities"), list):
            return
        present = {}
        for o in state["opportunities"]:
            if not isinstance(o, dict) or "id" not in o:
                continue
            present[o["id"]] = o
            b = self.book.get(o["id"])
            fp = fingerprint(o)
            if b is None:
                self.book[o["id"]] = {"id": o["id"], "trade": o["trade"], "lineage": o.get("lineage") or o["id"],
                                      "lineage_created_utc": o.get("lineage_created_utc") or o.get("created_utc"),
                                      "created_utc": o.get("created_utc"), "first_seen_utc": _iso(now), "version": 1,
                                      "fingerprint": fp, "zone": [str(o["entry_zone"]["low"]), str(o["entry_zone"]["high"])],
                                      "status": o.get("status"), "ended": None}
                self._dirty = True
                self._note(o["id"], now, PUBLISHED, f"{o['trade']} {o['id']} read: zone {o['entry_zone']['low']}-"
                           f"{o['entry_zone']['high']}, status {o.get('status')}, published {o.get('created_utc')}",
                           key=None, force=True)
                continue
            if b.get("ended"):
                continue
            if fp != b["fingerprint"]:
                old = b["zone"]
                b["version"] += 1
                b["fingerprint"] = fp
                b["zone"] = [str(o["entry_zone"]["low"]), str(o["entry_zone"]["high"])]
                b.setdefault("amendments", []).append({"seen_utc": _iso(now), "version": b["version"], "zone_from": old,
                                                        "zone_to": b["zone"]})
                self._dirty = True
                self.e.book.decision(KIND, now, event="amended", opportunity=o["id"], trade=o["trade"],
                                     version=b["version"], zone_from=old, zone_to=b["zone"],
                                     note="the same recommendation (its ID kept); eligibility uses the zone in force now")
            if o.get("status") != b.get("status"):
                b["status"] = o.get("status")
                self._dirty = True
        recent = {r.get("id"): r for r in (state.get("recent") or []) if isinstance(r, dict)}
        for i, b in self.book.items():
            if i not in present and not b.get("ended"):
                r = recent.get(i) or {}
                b["ended"] = r.get("status") or "no longer in STP's file"
                b["ended_utc"] = r.get("ended_utc") or _iso(now)
                self._dirty = True
                self._note(i, now, ENDED, f"{b['trade']} {i} ended: {b['ended']}" + (f" ({r['why']})" if r.get("why") else ""),
                           key=None, force=True)

    # ---- every tick --------------------------------------------------------------------------------------------

    def on_tick(self, tick: Any) -> None:
        if self.disabled:
            return
        try:
            self._on_tick(tick)
        except Exception as ex:                     # noqa: BLE001  (never stop the prices or the other strategies)
            self.disabled = f"{type(ex).__name__}: {ex}"
            log.exception("STP zone entry stopped after a problem on a tick.")
            self.e.book.decision(KIND, tick.time, event="stopped", why=self.disabled,
                                 note="no new STP structural entry for the rest of this run; open trades keep their "
                                      "stops at the broker and their management")
            self.e.alerts.problem("stp-zone-entry-stopped", f"STP zone entry stopped after a problem on a tick "
                                  f"({self.disabled}). No new STP structural entry until a restart; open trades are "
                                  f"still managed.")

    def _on_tick(self, tick: Any) -> None:
        now = self.e.now()
        partial = self.candle.on_tick(tick)
        if self.approach_history is not None:
            self.approach_history.record(tick.time, getattr(tick, self.s.chart.price))
        state = self.source.current()
        fresh = state is not None and state is not self.last_state
        self._sync(state, now)
        live = [b for b in self.book.values() if not b.get("ended") and b.get("status") in AUTHORISING]
        opps = {o["id"]: o for o in (state or {}).get("opportunities") or [] if isinstance(o, dict) and "id" in o}
        role: dict = {}
        if self.first_only:
            live = self._first_direction(live, opps, now)
        if self.seq:
            if self.first_only:
                self._mv_trade_closed(now)
            if fresh and isinstance(state.get("opportunities"), list):
                self._mv_file(state, now)
                self._mv_hourly(now)
            live = self._mv_filter(live, opps, now, tick, role)
        for b in self.book.values():                    # BROKEN: tracked by STP, authorises nothing
            if not b.get("ended") and b.get("status") not in AUTHORISING:
                self._note(b["id"], now, SUSPENDED, f"STP status {b.get('status')}: authorises nothing", key=None)
        if not live:
            self._save()
            return
        used = self._used_keys()
        pending = self._pending_keys()
        open_keys = self._open_keys()
        eligible: dict[str, list] = {"buy": [], "sell": []}
        inside_free: list[tuple] = []
        for b in live:
            o = opps.get(b["id"])
            if o is None:
                continue
            d = "sell" if b["trade"] == "SELL" else "buy"
            name, price = executable(d, tick.sell, tick.buy)
            low, high = _d(b["zone"][0]), _d(b["zone"][1])
            inside = low <= price <= high
            created = _parse(b.get("created_utc"))
            key = self._key(b, o, tick.time, low, high)
            where = f"the {name} {price} {'inside' if inside else 'outside'} the zone {b['zone'][0]}-{b['zone'][1]}"
            if created is not None and tick.time < created:
                self._note(b["id"], now, PUBLISHED, f"ticks stamped before its publication {b['created_utc']} are "
                           f"not used", key)
                continue
            if key in open_keys:
                self._note(b["id"], now, OPEN, f"visit {key}: trade {open_keys[key]} open", key)
                continue
            if key in pending:
                self._note(b["id"], now, PENDING, f"visit {key}: order {pending[key]} sent, not yet settled by the "
                           f"broker: never sent twice", key)
                continue
            if key in used:
                self._note(b["id"], now, CONSUMED if inside else REVISIT,
                           f"visit {key} already traded (one trade per visit, D-8); {where}"
                           + ("" if inside else ("; a new visit needs a finished 5-minute candle wholly clear of the zone"
                                                       if visit_departure(self.s) else
                                                       "; a new visit needs a whole hourly candle clear of the zone (D-25)")), key)
                continue
            if not inside:
                self._note(b["id"], now, AWAITING, where, key)
                continue
            if one_per_physical_visit(self.s):
                other = self._same_visit_traded(b, d, low, high, tick.time)
                if other is not None:
                    self._note(b["id"], now, CONSUMED, f"same physical visit already traded: {other['direction']} "
                               f"{other['key']} in the zone {other['zone'][0]}-{other['zone'][1]} at "
                               f"{other['tick_utc']}, and no finished 5-minute candle wholly clear of that zone since "
                               f"(one same-direction STP entry per physical visit; owner, 18 December 2026); {where}",
                               key)
                    continue
            inside_free.append((b, o, key, name, price, d))
        # Each recommendation's own strategic validity FIRST (owner, 14 December 2026, OD-Z5): STP's checks on it
        # (file fresh and current, the catch-up: destination, zone break, structure break; FC-07) and the Bollinger
        # extreme exception. A recommendation that fails them is not eligible and suspends nothing.
        valid = []
        for b, o, key, name, price, d in inside_free:
            why = self._strategic(b, o, d, price, tick, now, state, partial)
            if why:
                self._note(b["id"], now, REFUSED, why, key)
                continue
            valid.append((b, o, key, name, price, d))
        inside_free = valid
        if self.seq:                                    # the movement's own selection, in place of the pair suspension
            inside_free = self._mv_select(inside_free, role, tick, now)
        # Opposite directions: suspended only when both are eligible at THIS tick, each at its own executable price
        # (owner, 14 December 2026); an overlap of the zones elsewhere does not suspend. A broker retry pending stays
        # eligible (OD-Z5).
        for b, o, key, name, price, d in inside_free:
            conflict = [] if self.seq else [x for x in inside_free if x[5] != d]
            if conflict:
                self._note(b["id"], now, SUSPENDED, f"inside the zone on the {name}; suspended: the opposite "
                           "direction is eligible at the same tick (each on its own executable price): " + ", ".join(
                               f"{x[0]['trade']} {x[0]['id']} {x[0]['zone'][0]}-{x[0]['zone'][1]} on the {x[3]}"
                               for x in conflict), key)
                continue
            ra = _parse(self.retry_after.get(key))
            if ra is not None and now < ra:
                self._note(b["id"], now, REFUSED, f"inside the zone; the last submission for visit {key} was "
                           f"refused: tried again from {self.retry_after[key]}", key)
                continue
            eligible[d].append((b, o, key, name, price))
        for d, cands in eligible.items():
            if not cands:
                continue
            from stp.authorise import CLASS_RANK
            cands.sort(key=lambda x: (x[0].get("lineage_created_utc") or x[0].get("created_utc") or "",
                                      -CLASS_RANK.get(x[1]["entry_zone"].get("class"), 0), x[0]["id"]))
            for b, o, key, name, price in cands:
                hook = self._mv_before_place(b, o, role.get(b["id"]), tick, now) if self.seq else None
                r = self._attempt(b, o, key, d, name, price, tick, now, state, partial, before_place=hook)
                if r is not None:
                    break                               # one submission per direction per tick (sent or refused)
            if self.seq and any(role.get(x[0]["id"]) == "terminal" for x in cands):
                break                                   # a terminal arrival is the only order on its tick
        self._save()

    # ---- STP_FIRST_DIRECTION_ONLY (owner, 23 December 2026) ---------------------------------------------------

    def _first_direction(self, live: list, opps: dict, now: datetime) -> list:
        """The recommendations STP structural owns now: those in the first direction (stp/live_zones.py first_direction)."""
        from stp.live_zones import first_direction
        out = []
        for b in live:
            o = opps.get(b["id"])
            if o is not None and not first_direction(o):
                self._note(b["id"], now, NOT_FIRST, f"{o.get('shared_role') or o.get('opportunity')}: not opened by STP "
                           "structural; a reversal is a Bollinger bounce's or a level reversal's "
                           "(STP_FIRST_DIRECTION_ONLY)", None)
                continue
            out.append(b)
        return out

    def _movement_trades(self) -> list:
        """The open STP structural trades in the movement's direction."""
        d = self.mv["dir"].lower()
        return [mt for mt in self.e.manager.trades.values()
                if mt.open and mt.strategy == STP_STRUCTURAL and mt.direction == d]

    def _mv_trade_closed(self, now: datetime) -> None:
        """The movement ends when its STP structural trade closes. A movement that has not had a trade yet is left as it
        is; an order in its direction the broker has not yet settled keeps it."""
        M = self.mv
        if M is None:
            return
        if self._movement_trades():
            if not M.get("traded"):
                M["traded"] = True
                self._dirty = True
            return
        if not M.get("traded") or any(u.get("strategy") == STP_STRUCTURAL and u.get("direction") == M["dir"].lower()
                                      for u in self.e.sender.unresolved.values()):
            return
        self._mv_rec(now, "ended", origin=M["origin"], direction=M["dir"],
                     why="its STP structural trade has closed (STP_FIRST_DIRECTION_ONLY)")
        self.mv = None
        self.mvx["classes"] = {}
        self._dirty = True

    def _mv_traded_before(self) -> None:
        """At start-up: a saved movement whose own trade opened after it began has had its trade, open or closed."""
        M = self.mv
        if M is None or M.get("traded"):
            return
        since = _parse(M.get("initiated_utc"))          # to the second: the order record's own precision
        since = None if since is None else since.replace(microsecond=0)
        for t in self.e.sender.trades.values():
            plan = (t.recovery or {}).get("stp_plan") or {}
            if plan.get("opportunity") == M["origin"] and since is not None and t.opened_at >= since:
                M["traded"] = True
                self._dirty = True
                return

    def reversal_opened(self, idea: Any, r: Any, at: datetime) -> None:
        """A trade has just opened (trading/engine.py _opened): a Bollinger bounce or a level reversal whose setup turned
        at the zone of a live plan in its direction closes the open STP structural trades the other way. A problem here
        never touches the trade that opened."""
        if not self.first_only:
            return
        try:
            from stp.live_zones import reversal_zone, setup_point
            if setup_point(idea) is None:
                return
            now = self.e.now()
            held = [mt for mt in self.e.manager.trades.values()
                    if mt.open and mt.strategy == STP_STRUCTURAL and mt.direction != idea.direction]
            o = reversal_zone(self.s, idea, self.source.current(), now) if held else None
            if o is None:
                return
            # as the pace and target rule's closes: a sell opens at the bid, where a buy closes; a buy at the offer
            price = _d(idea.entry_price) if idea.direction == "sell" else _d(self.e.sender.trades[r.reference].level)
            why = (f"the reversal opened: {idea.strategy} {idea.direction} {r.reference} at the "
                   f"{o['trade']} zone {o['entry_zone']['low']}-{o['entry_zone']['high']} of {o['id']}")
            for mt in held:
                done = self.e.manager.close_now(mt.reference, price, why, at)
                self.e.book.decision(KIND, now, event="closed by the reversal", trade=mt.reference,
                                     direction=mt.direction, opportunity=o["id"], by=r.reference, done=done is not None,
                                     why=why)
            self.e._after_bars()
        except Exception as ex:                         # noqa: BLE001
            log.exception("The STP structural trade was not closed for the reversal that opened.")
            self.e.alerts.problem("stp-reversal-close", f"A {idea.strategy} opened but the STP structural trade the other "
                                  f"way could not be checked or closed ({type(ex).__name__}: {ex}); it keeps its own "
                                  f"stop, target and management.")

    # ---- STP_SEQUENTIAL_MOVEMENT (owner, 18 December 2026: ID-1..ID-5; design fa2786e) -------------------------

    def _mv_rec(self, now: datetime, event: str, **k: Any) -> None:
        from stp.movement import KIND as MKIND
        self.e.book.decision(MKIND, now, event=event, **k)

    def _mv_start(self, state: dict | None, now: datetime) -> None:
        """Restart: M from the saved state (design 11). First activation (no saved movement): the deployment rule of
        section 7 (STP structural trades open in one direction only: M from the most recent one's frozen plan; in both
        directions: no movement until I1-I4 select)."""
        from stp.movement import from_plan
        self._dirty = True
        if self._mv_loaded:
            self._mv_rec(now, "restored after restart", movement=self.mv, pending=self.mvx.get("pending"))
        else:
            plans = [t.recovery["stp_plan"] for t in self.e.sender.trades.values()
                     if t.status == "open" and ((t.recovery or {}).get("stp_plan") or {}).get("opportunity")]
            dirs = {p.get("trade") for p in plans}
            if len(dirs) == 1:
                p = max(plans, key=lambda p: p.get("eligible_tick_utc") or p.get("planned_utc") or "")
                self.mv = from_plan(p, "deployment: STP structural trades open in one direction", _iso(now))
                self.mvx["h1_through"] = _iso(now)
                self._mv_rec(now, "initiated", movement=self.mv, cause=self.mv["cause"],
                             open_trades=[x.get("key") for x in plans])
            else:
                self._mv_rec(now, "no movement", why=("STP structural trades open in both directions: no movement "
                                                      "until the first-direction rule selects (section 7)") if dirs
                             else "first activation: no movement until the first-direction rule selects (section 7)",
                             open_trades=[x.get("key") for x in plans])
        if self.first_only:
            self._mv_traded_before()
        if state is not None and isinstance(state.get("opportunities"), list):
            self._mv_file(state, now)

    def _zone_at(self, oid: str, t: datetime) -> tuple | None:
        """A recommendation's zone in force before t, from the executor's book (its amendments as read)."""
        b = self.book.get(oid)
        if b is None:
            return None
        am = b.get("amendments") or []
        z = am[0]["zone_from"] if am else b["zone"]
        for a in am:
            if (_parse(a.get("seen_utc")) or t) < t:
                z = a["zone_to"]
        return _d(z[0]), _d(z[1])

    def _mv_file(self, state: dict, now: datetime) -> None:
        """Each new STP file: the current plans (and their evaluation time, kept for F2), M at destination, class
        changes, and the failed-passage test on each new wick sweep (section 5)."""
        from stp.movement import (ADVANCING, AT_DESTINATION, BREAK_PENDING, classify, current_at, current_plans,
                                  failed_passage, outcome_time, sweep_fields)
        from stp.live_zones import countertrend
        x = self.mvx
        t = outcome_time(state)
        ci = state.get("current_ids") or {}
        if ci.get("ids") and ci.get("time_utc") and t and ci["time_utc"][:16] == t[:16]:
            cur, notes = dict(ci["ids"]), dict(ci.get("notes") or {})     # as STP recorded them for this evaluation
        else:
            cur, notes = current_plans(state, x.get("current"))
        if t and (not x["history"] or x["history"][-1]["time_utc"] != t):
            x["history"] = (x["history"] + [{"time_utc": t, "ids": cur}])[-96:]
            self._dirty = True
        if cur != x["current"] or notes != x.get("current_notes"):
            x["current"], x["current_notes"] = cur, notes
            self._dirty = True
            self._mv_rec(now, "current plans", SELL=cur["SELL"], BUY=cur["BUY"], why=notes, evaluated_utc=t)
        live = {o["id"]: o for o in state.get("opportunities") or [] if isinstance(o, dict) and "id" in o}
        M = self.mv
        if M is not None:
            b = self.book.get(M["origin"]) or {}
            if b.get("ended") == "COMPLETED" and (M["state"] == ADVANCING or M.get("before_bp") == ADVANCING):
                if M["state"] == BREAK_PENDING:
                    M["before_bp"] = AT_DESTINATION
                else:
                    M["state"] = AT_DESTINATION
                self._dirty = True
                self._mv_rec(now, "at destination", origin=M["origin"],
                             note="the origin COMPLETED (primary reached): a target, not a reversal; M continues")
            seen = x.setdefault("classes", {})
            for i, o in live.items():
                tr = o["trade"]
                if cur.get(tr) != i:
                    c = "superseded"
                elif tr == M["dir"]:
                    c = "origin" if i == M["origin"] else "aligned"
                else:
                    c = classify(M, tr, o["entry_zone"]["low"], o["entry_zone"]["high"])
                if seen.get(i) != c:
                    seen[i] = c
                    self._dirty = True
                    self._mv_rec(now, "class", opportunity=i, trade=tr, cls=c, movement=M["origin"],
                                 zone=[o["entry_zone"]["low"], o["entry_zone"]["high"]])
        swept = x.setdefault("swept", [])
        for i, o in live.items():
            for h in o.get("history") or []:
                if h.get("event") != "wick sweep":
                    continue
                k = f"{i}|{h.get('time_utc')}"
                if k in swept:
                    continue
                swept.append(k)
                self._dirty = True
                f = sweep_fields(h)
                end = _parse(f.get("candle_end_utc") or h.get("time_utc"))
                start = _parse(f.get("candle_start_utc")) or end - timedelta(hours=1)
                ev = {"opportunity": i, "trade": o["trade"], "candle_start_utc": _iso(start),
                      "candle_end_utc": _iso(end), "extreme": f.get("extreme"), "close": f.get("close"),
                      "edge": f.get("edge")}
                M = self.mv
                if M is None or x.get("pending"):
                    self._mv_rec(now, "wick sweep", qualifies=False, why="no active movement", **ev)
                    continue
                zone = tuple(_d(z) for z in f["zone"]) if f.get("zone") else (self._zone_at(i, end) or
                                                                               (_d(o["entry_zone"]["low"]),
                                                                                _d(o["entry_zone"]["high"])))
                ok, why = failed_passage(M, o["trade"], i, start, _parse(M["initiated_utc"]),
                                         current_at(x["history"], end, _parse), zone, o.get("status"), AUTHORISING)
                self._mv_rec(now, "wick sweep", qualifies=ok and self.fp, failed_passage_switch=self.fp, **ev, **why)
                if ok and self.fp and self.first_only and countertrend(o):
                    self._mv_rec(now, "failed passage not used", opportunity=i, why="labelled \"countertrend reversal\": "
                                 "the first-direction trade and the movement are kept (STP_FIRST_DIRECTION_ONLY)")
                elif ok and self.fp:
                    self._mv_conclude(now, "failed passage", o, ev | why,
                                      f"failed passage at {i} (candle {_iso(start)})")
        x["swept"] = swept[-500:]

    def _mv_hourly(self, now: datetime) -> None:
        """Section 8: each finished hourly candle since the last checked, against M's frozen origin zone, by the
        STP's own break rule (stp.movement.break_step). Run when a new STP file is read (STP's own hourly check runs on
        the same stored candle before it writes the file)."""
        from stp.movement import break_inputs, break_step
        M = self.mv
        if M is None or self.mvx.get("pending"):
            return
        through = _parse(self.mvx.get("h1_through")) or _parse(M["initiated_utc"])
        if now - through < timedelta(hours=1) and now.replace(minute=0, second=0, microsecond=0) <= through:
            return
        for c in sorted(self.e.store.read_range("1h", through - timedelta(hours=1), now), key=lambda c: c.end):
            if c.end <= through or c.end > now:
                continue
            close, beyond, window = break_inputs(self.s, c, self.ppp)
            ev = break_step(M, close, beyond, window)
            self.mvx["h1_through"] = _iso(c.end)
            self._dirty = True
            if ev:
                self._mv_rec(now, ev, origin=M["origin"], direction=M["dir"], candle_end_utc=_iso(c.end),
                             close=str(close), zone=M["zone"], closes_counted=M.get("bp"),
                             note={"break pending": "an hourly close at or beyond the zone break against M; the origin "
                                                    "authorises nothing until a close back inside (V1, V3)",
                                   "break restored": "a close back inside the far edge within the window (OD-31)",
                                   "invalidated": "the break held for the window: no movement (V1); open positions "
                                                  "keep their own management, no new exit (V4)"}[ev])
            if ev == "invalidated":
                self.mv = None
                self.mvx["classes"] = {}
                return

    def _mv_initiate(self, o: dict, cause: str, evidence: Any, now: datetime) -> None:
        from stp.movement import frozen
        prev = self.mv
        self.mv = frozen(o, cause, _iso(now), evidence)
        self.mvx["h1_through"] = _iso(now)
        self.mvx["classes"] = {}
        self._dirty = True
        self._mv_rec(now, "initiated", movement=self.mv, cause=cause, previous=(prev or {}).get("origin"))

    def _mv_conclude(self, now: datetime, by: str, x: dict, evidence: Any, why: str) -> None:
        """M concluded by its successor X (terminal arrival or failed passage): the completion close comes first; the
        successor is initiated once every scoped trade is closed (_mv_resolve)."""
        M = self.mv
        self._mv_rec(now, "concluded", origin=M["origin"], direction=M["dir"], by=by, at=x["id"], evidence=evidence)
        self.mvx["pending"] = {"cause": by, "successor": json.loads(json.dumps(x, default=str)), "close_dir": M["dir"],
                               "previous": M, "why": why, "evidence": evidence, "concluded_utc": _iso(now),
                               "close_sent": [], "noted": False}
        self.mv = None
        self._dirty = True

    def _mv_resolve(self, tick: Any, now: datetime) -> bool:
        """The completion close (section 9.1): the trade manager's existing market close of every open STP structural
        trade in the concluded movement's direction (other strategies never touched; closes are never subject to the
        entry safety rules). True once none is open: the successor is then initiated."""
        p = self.mvx["pending"]
        d = p["close_dir"].lower()
        m = self.e.manager
        scoped = [(ref, mt) for ref, mt in m.trades.items()
                  if mt.open and mt.strategy == STP_STRUCTURAL and mt.direction == d]
        for ref, mt in scoped:
            if ref in p["close_sent"]:
                continue                                # the manager's own close retry handles an unconfirmed close
            price = _d(tick.buy) if d == "sell" else _d(tick.sell)
            done = m.close_now(ref, price, f"completion of movement {p['previous']['origin']}: {p['why']}", now)
            p["close_sent"].append(ref)
            self._dirty = True
            self._mv_rec(now, "completion close", trade=ref, direction=d, price=str(price), done=done is not None,
                         half_done=getattr(mt, "half_done", None), why=p["why"])
        if any(mt.open for _, mt in scoped):
            if not p.get("noted"):
                p["noted"] = True
                self._mv_rec(now, "completion close pending", trades=[r for r, mt in scoped if mt.open],
                             note="the successor's order is withheld until every scoped trade is closed (C4)")
            return False
        self.mvx["pending"] = None
        self._mv_initiate(p["successor"], p["cause"], p["evidence"], now)
        return True

    def _mv_filter(self, live: list, opps: dict, now: datetime, tick: Any, role: dict) -> list:
        """Sections 3, 4 and 6: which recommendations may enter at all on this tick, and as what (role)."""
        from stp.movement import BREAK_PENDING, classify
        if self.mvx.get("pending") and not self._mv_resolve(tick, now):
            for b in live:
                self._note(b["id"], now, MOVEMENT, "completion close of the previous movement pending: no entry "
                           "until every scoped trade is closed (C4)", None)
            return []
        M, cur, out = self.mv, self.mvx["current"], []
        for b in live:
            i, tr = b["id"], b["trade"]
            if cur.get(tr) != i:
                self._note(i, now, MOVEMENT, f"superseded: the current {tr} plan is {cur.get(tr) or 'none'} "
                           f"(design section 1: superseded plans are never entered)", None)
                continue
            if M is None:
                role[i] = "initial"
            elif tr == M["dir"]:
                if i != M["origin"]:
                    self._note(i, now, MOVEMENT, f"aligned with movement {M['origin']}: not an independent "
                               f"opportunity (SQ-4)", None)
                    continue
                if M["state"] == BREAK_PENDING:
                    self._note(i, now, MOVEMENT, f"origin of movement {M['origin']} during BREAK PENDING: "
                               f"authorises nothing (V3)", None)
                    continue
                role[i] = "origin"
            else:
                c = classify(M, tr, b["zone"][0], b["zone"][1])
                if c != "terminal":
                    self._note(i, now, MOVEMENT, f"{c} for movement {M['dir']} {M['origin']} (zone {M['zone'][0]}-"
                               f"{M['zone'][1]}, primary {M['primary']}): not an entry (sections 3-5)", None)
                    continue
                role[i] = "terminal"
            out.append(b)
        return out

    def _mv_select(self, inside_free: list, role: dict, tick: Any, now: datetime) -> list:
        """With M: a terminal arrival, when one is eligible, is the only candidate on its tick. Without M: I1-I4 (the
        candidates that pass every check and safety rule; the approach on finished 5-minute candles)."""
        from prices.calendar import floor_5m
        from stp.movement import approach, matches, select
        if self.mv is not None:
            term = [x for x in inside_free if role.get(x[0]["id"]) == "terminal"]
            return term or inside_free
        upto = floor_5m(tick.time)
        from stp.approach_history import recover_approach
        fallbacks = {}
        q = []
        for x in inside_free:
            b, o, key, name, price, d = x
            built = self._idea(b, o, key, d, name, price, tick, now)
            if built is None:
                continue
            safety = self.e.sender.safety_reasons(built[0], paused=self.e._paused(), calendar=self.e.calendar,
                                                  day=None)
            if safety:
                self._note(b["id"], now, REFUSED, "; ".join(safety), key)
                continue
            since = _parse(b.get("lineage_created_utc") or b.get("created_utc"))
            ck = ("approach", b["id"], upto, tuple(b["zone"]))
            how = self._test_cache.get(ck)
            if how is None:
                frm = floor_5m(since) if since is not None else upto - timedelta(days=2)
                how = approach(self.s, self.e.store.read_range("5m", frm, upto), b["zone"][0], b["zone"][1], since,
                               upto)
                self._test_cache[ck] = how
            how, evidence = recover_approach(how, self.approach_history, *b["zone"], tick.time)
            if evidence is not None:
                fallbacks[b["id"]] = evidence
            q.append((x, how))
        if not q:
            return []
        sel, why = select([(x[0]["id"], x[0]["trade"], how) for x, how in q])
        sig = (_iso(upto), tuple(sorted((x[0]["id"], how) for x, how in q)))
        if sig != self._last_sel:
            self._last_sel = sig
            self._mv_rec(now, "selection", result=why, candidates=[
                {"opportunity": x[0]["id"], "trade": x[0]["trade"], "approach": how,
                 "expected_movement": x[1].get("expected_movement"), "qualifies": matches(x[0]["trade"], how),
                 **({"approach_evidence": fallbacks[x[0]["id"]]} if x[0]["id"] in fallbacks else {})}
                for x, how in q])
        if sel is None:
            for x, how in q:
                self._note(x[0]["id"], now, MOVEMENT, f"first direction (section 7): approach {how}; {why}", x[2])
            return []
        out = []
        for x, how in q:
            if x[0]["trade"] == sel and matches(sel, how):
                role[x[0]["id"]] = ("initial", how)
                out.append(x)
        return out

    def _mv_before_place(self, b: dict, o: dict, r: Any, tick: Any, now: datetime) -> Any:
        """Called once every safety rule has passed, before the order: an initial selection initiates M (its entry
        permitted); a terminal arrival concludes M, closes its trades and initiates the successor (False: the closes
        are not all confirmed, the order is withheld)."""
        if isinstance(r, tuple) and r[0] == "initial":
            def initial() -> bool:
                self._mv_initiate(o, "initial selection", {"approach": r[1], "tick_utc": _iso(tick.time),
                                                           "bid": str(tick.sell), "ask": str(tick.buy)}, now)
                return True
            return initial
        if r == "terminal":
            def terminal() -> bool:
                M = self.mv
                self._mv_conclude(now, "terminal arrival", o, {"tick_utc": _iso(tick.time), "bid": str(tick.sell),
                                                               "ask": str(tick.buy), "primary": M["primary"]},
                                  f"terminal arrival at {o['id']}")
                return self._mv_resolve(tick, now)
            return terminal
        return None

    # ---- the visit key (D-25) ------------------------------------------------------------------------------

    def _key(self, b: dict, o: dict, t: datetime, low: Decimal, high: Decimal) -> str:
        from stp.authorise import which_test
        hour = t.replace(minute=0, second=0, microsecond=0)
        tests = o.get("tests")
        ck = (b["id"], hour, str(low), str(high), json.dumps(tests, sort_keys=True, default=str))
        got = self._test_cache.get(ck)
        if got is None:
            since = b.get("lineage_created_utc") or b.get("created_utc")
            got = which_test(self.s, self.e.store, low, high, _parse(since), t, tests=tests, with_start=True)
            if len(self._test_cache) > 512:
                self._test_cache.clear()
            self._test_cache[ck] = got
        n, start = got
        if not visit_departure(self.s):
            return f"{b['lineage']}#t{n}"
        m = self._visit(b, low, high, n, start, t)
        return f"{b['lineage']}#t{n}" if m <= 1 else f"{b['lineage']}#t{n}.v{m}"

    def _visit(self, b: dict, low: Decimal, high: Decimal, n: int, start: datetime, t: datetime) -> int:
        """STP_ZONE_ENTRY_VISIT_DEPARTURE: the visit within D-25 test n (from `start`, the hour that began it), from the
        FINISHED 5-minute candles before t (chart price): a visit starts with a candle interacting with the zone (FC-01,
        [rejection] near_level_within_pips) and ends with a candle wholly more than that distance clear (P-C8, on the
        5-minute candle). Price departed and not yet back in a finished candle: the tick is the next visit's."""
        from stp.authorise import interacts, wholly_clear
        from prices.calendar import floor_5m
        upto = floor_5m(t)
        ck = ("v", b["id"], n, start, upto, str(low), str(high))
        got = self._test_cache.get(ck)
        if got is not None:
            return got
        m, phase = 0, "none"
        frm = max(start, _parse(b.get("lineage_created_utc") or b.get("created_utc")) or start)
        for c in self.e.store.read_range("5m", frm, upto):
            if c.start < frm or c.end > upto:
                continue
            if phase != "in" and (interacts(self.s, c, low, high, True) or interacts(self.s, c, low, high, False)):
                m, phase = m + 1, "in"
            elif phase == "in" and wholly_clear(self.s, c, low, high):
                phase = "out"
        got = max(1, m + 1 if phase == "out" else m)
        if len(self._test_cache) > 512:
            self._test_cache.clear()
        self._test_cache[ck] = got
        return got

    # ---- one same-direction entry per physical visit (owner, 18 December 2026) -------------------------------

    def _stp_entries(self) -> list[dict]:
        """Every STP zone entry the order sender holds that used its key (opened, open or closed; sent and not yet
        settled; not placed and unclear): exactly what uses a visit key today (used_stp_keys). A refused order is not
        among them. From the sender's journal, so it holds across restarts."""
        snd = self.e.sender
        recs = ([t.recovery for t in snd.trades.values()] + [u.get("recovery") for u in snd.unresolved.values()]
                + [u.get("recovery") for u in snd.not_placed.values()])
        out = []
        for rec in recs:
            plan = (rec or {}).get("stp_plan") or {}
            if plan.get("key") and plan.get("zone") and plan.get("eligible_tick_utc") and plan.get("direction"):
                out.append({"key": plan["key"], "zone": [str(plan["zone"][0]), str(plan["zone"][1])],
                            "direction": plan["direction"], "tick_utc": plan["eligible_tick_utc"]})
        return out

    def _same_visit_traded(self, b: dict, d: str, low: Decimal, high: Decimal, t: datetime) -> dict | None:
        """STP_ONE_ENTRY_PER_PHYSICAL_VISIT: a same-direction STP entry of ANOTHER recommendation lineage whose zone
        overlaps this one (edges included; C-3) and whose physical visit has not ended. Its visit starts at its entry
        tick and ends with the first FINISHED 5-minute candle after it lying wholly clear of ITS zone (the existing
        departure tolerance, near_level_within_pips; P-C8). The recommendation's own lineage is left to its own keys
        (D-8/D-25 and the visit departure rule, unchanged); the opposite direction is never looked at."""
        from stp.authorise import wholly_clear
        from prices.calendar import floor_5m
        lineage = b.get("lineage") or b["id"]
        upto = floor_5m(t)
        for x in self._stp_entries():
            if x["direction"] != d or x["key"].split("#", 1)[0] == lineage:
                continue
            zl, zh = _d(x["zone"][0]), _d(x["zone"][1])
            if not (zl <= high and low <= zh):
                continue
            entered = _parse(x["tick_utc"])
            if entered is None or t - entered > timedelta(days=2):
                continue                                # a visit never lasts two days without a clear 5-minute candle
            ck = (x["key"], x["tick_utc"])
            if self._visit_ended.get(ck):
                continue
            ended = False
            for c in self.e.store.read_range("5m", floor_5m(entered), upto):
                if c.start >= floor_5m(entered) and c.end <= upto and wholly_clear(self.s, c, zl, zh):
                    ended = True
                    break
            if ended:
                self._visit_ended[ck] = True
                continue
            return x
        return None

    # ---- the broker's side (orders/sender.py) ----------------------------------------------------------------

    def _plan_key(self, rec: Any) -> str | None:
        return ((rec or {}).get("stp_plan") or {}).get("key")

    def _used_keys(self) -> set:
        return set(self.e.sender.used_stp_keys())

    def _pending_keys(self) -> dict:
        return {self._plan_key(u.get("recovery")): ref for ref, u in self.e.sender.unresolved.items()
                if self._plan_key(u.get("recovery"))}

    def _open_keys(self) -> dict:
        return {self._plan_key(t.recovery): ref for ref, t in self.e.sender.trades.items()
                if t.status == "open" and self._plan_key(t.recovery)}

    # ---- one attempt ---------------------------------------------------------------------------------------

    def _attempt(self, b: dict, o: dict, key: str, d: str, name: str, price: Decimal, tick: Any, now: datetime,
                 state: dict, partial: Any, before_place: Any = None) -> Any:
        """before_place (STP_SEQUENTIAL_MOVEMENT only): called once every safety rule has passed and before the order
        is sent; False withholds the order on this tick (no submission, the visit unused)."""
        built = self._idea(b, o, key, d, name, price, tick, now)
        if built is None:
            return None
        idea, plan = built
        paused = self.e._paused()
        safety = self.e.sender.safety_reasons(idea, paused=paused, calendar=self.e.calendar, day=None)
        if safety:
            self._note(b["id"], now, REFUSED, "; ".join(safety), key)
            return None
        why = self._not_yet(idea)
        if why:                                         # asked again on the next tick: the visit is not used
            self._note(b["id"], now, REFUSED, why, key)
            return None
        if before_place is not None and not before_place():
            return None
        return self._send(b, o, key, d, name, price, tick, now, idea, paused)

    def _not_yet(self, idea: Any) -> str | None:
        """The shared assessment's reason this zone is not entered on this tick (the order sender asks it again)."""
        a, q = getattr(self.e, "authority", None), self.e.sender.quote()
        if a is None or not q:
            return None
        entry = _d(q[1] if idea.direction == "buy" else q[0])
        return a(idea, self.e.now(), q, abs(entry - idea.context["stop_price"]), None)

    def _idea(self, b: dict, o: dict, key: str, d: str, name: str, price: Decimal, tick: Any, now: datetime) -> Any:
        """The order idea with its frozen plan, or None (recorded) when STP's stop buffer cannot be measured."""
        from strategies.common import Idea
        from strategies.stp_structural.strategy import frozen_plan, stop_buffer
        buffer = stop_buffer(self.s, self.e.store, now)
        if buffer is None:
            self._note(b["id"], now, REFUSED, f"not enough finished hourly candles for STP's stop buffer "
                       f"({self.s.stp_technical.avg_range_candles} needed)", key)
            return None
        plan = frozen_plan(self.s, o, key.split(".v", 1)[0], buffer, now)
        if ".v" in key:                                 # STP_ZONE_ENTRY_VISIT_DEPARTURE: a later visit of the test
            plan["key"], plan["visit"] = key, int(key.rsplit(".v", 1)[1])
        plan |= {"version": b["version"], "direction": d, "entry": "zone entry", "eligible_tick_utc": _iso(tick.time),
                 "eligible_bid": str(tick.sell), "eligible_ask": str(tick.buy)}
        m = getattr(self.e.tracker, "machine", None)
        st = getattr(m, "now", None)
        steps = [f"STP zone entry: {o['trade']} {o['id']} (version {b['version']}, visit {key}): the {name} {price} "
                 f"inside the authorised zone {plan['zone'][0]}-{plan['zone'][1]} on the tick at "
                 f"{tick.time:%H:%M:%S} UTC (bid {tick.sell}, ask {tick.buy}); stop {plan['stop_price']} (zone break "
                 f"{plan['zone_break']} + {plan['stop_buffer_pips']} pips), primary {plan['primary']}"
                 + (f", extended {plan['extended']}" if plan.get("extended") else "")
                 + (f", intermediate {plan['intermediate']}" if plan.get("intermediate") else "")]
        idea = Idea(self.s.market.pair, STP_STRUCTURAL, d, tick.time, price,
                    st.state if st is not None else "unknown", st.direction if st is not None else "none",
                    st.trend_type if st is not None else None, "not applied (STP zone entry)", steps,
                    context={"stp_plan": plan, "stop_price": _d(plan["stop_price"]),
                             "stp_zone_entry": {"opportunity": o["id"], "trade": o["trade"], "version": b["version"],
                                                "key": key, "tick_utc": _iso(tick.time), "bid": str(tick.sell),
                                                "ask": str(tick.buy)}})
        return idea, plan

    def _send(self, b: dict, o: dict, key: str, d: str, name: str, price: Decimal, tick: Any, now: datetime,
              idea: Any, paused: Any) -> Any:
        from trading.authority import journal
        from trading.engine import recovery_of
        from trading.opportunity import fields as opportunity_fields
        self._note(b["id"], now, INSIDE, f"the {name} {price} inside the zone: order sent (visit {key}, version "
                   f"{b['version']})", key, force=True)
        self.e.book.decision("idea", tick.time, strategy=STP_STRUCTURAL, direction=d, entry_price=price, allowed=True,
                             blocked_by="", state=idea.state, zone_entry=True, opportunity=o["id"], version=b["version"],
                             stp_key=key, **opportunity_fields(self.e, tick.time))
        r = self.e.sender.place(idea, paused=paused, trend_day=None, calendar=self.e.calendar, day=None,
                                recovery=recovery_of(idea, None))
        self.e.book.decision("order", self.e.now(), strategy=STP_STRUCTURAL, direction=d, result=r.what,
                             reference=r.reference, reasons=r.reasons, level=r.level, stp_key=key, opportunity=o["id"],
                             version=b["version"])
        journal(self.e.book, idea, self.e.now())
        if not r.ok:
            if key not in self._used_keys():            # a refusal never uses the key; an unclear order does
                retry = self.e.now() + timedelta(seconds=int(self.s.orders.close_retry_seconds))
                self.retry_after[key] = _iso(retry)
                self._dirty = True
            self._note(b["id"], now, REFUSED if key not in self._used_keys() else CONSUMED,
                       f"{r.what}: {'; '.join(r.reasons or [])}", key, force=True)
            log.info("STP zone entry %s %s not opened: %s", d, o["id"], "; ".join(r.reasons or [r.what]))
            return r
        self.retry_after.pop(key, None)
        if self.first_only and self.mv is not None and self.mv["origin"] == o["id"]:
            self.mv["traded"] = True                    # STP_FIRST_DIRECTION_ONLY: the movement ends when it closes
        self._dirty = True
        self.e._opened(idea, r, self.e.now(), None)
        self._note(b["id"], now, OPEN, f"opened {r.reference} at {r.level} (visit {key}, version {b['version']})", key,
                   force=True)
        log.info("STP zone entry: %s %s opened at %s (%s %s, visit %s).", d, o["id"], r.level, name, price, key)
        return r

    def _strategic(self, b: dict, o: dict, d: str, price: Decimal, tick: Any, now: datetime, state: dict,
                   partial: Any) -> str | None:
        """Why this recommendation is not strategically eligible on this tick (STP's own checks, then the Bollinger
        extreme exception), or None."""
        from strategies.stp_structural.extremes import extreme_exception
        why = self._recommendation_check(o, state, now, partial, tick, price)
        if why:
            return "; ".join(why)
        ex = extreme_exception(self.s, self.e.store, d, tick, now)
        if ex:
            return f"Bollinger extreme exception: {ex}"
        return None

    def _recommendation_check(self, o: dict, state: dict, now: datetime, partial: Any, tick: Any,
                              price: Decimal) -> list[str]:
        """STP's own checks for THIS recommendation only (no search, no rejection candle): its file fresh and current,
        the price fresh, the catch-up (the tracker's destination, zone-break and structure-break rules on what it has
        not yet seen, the forming candle built from every tick, and this tick), and FC-07."""
        from prices.model import plain
        from stp.authorise import _catch_up
        limit = timedelta(minutes=int(self.s.analyser.out_of_date_after_minutes))
        if not state or not state.get("written_utc"):
            return ["STP not current: its opportunities file is missing or unreadable"]
        age = now - _parse(state["written_utc"])
        if age > limit:
            return [f"STP not current: its tracker last ran {int(age.total_seconds() // 60)} minutes ago"]
        if state.get("current") is not True:
            return ["STP not current: " + ("; ".join(state.get("not_current_reasons") or []) or "not marked current")]
        if now - tick.time > limit:
            return [f"stale price: the tick is from {tick.time:%H:%M:%S} UTC"]
        why = [f"{o['id']}: {w}" for w in _catch_up(self.s, self.e.store, state, o, now, partial, tick)]
        zb = (o.get("invalidation") or {}).get("zone_break_close")
        if zb is not None and ((price >= _d(zb)) if o["trade"] == "SELL" else (price <= _d(zb))):
            why.append(f"{o['id']}: the entry {plain(price)} is at or beyond the zone break {zb} (FC-07)")
        return why

    # ---- records -------------------------------------------------------------------------------------------

    def _note(self, oid: str, now: datetime, state: str, why: str, key: str | None, force: bool = False) -> None:
        b = self.book.get(oid) or {}
        sig = (state, why if state in (REFUSED, SUSPENDED, PUBLISHED, ENDED, MOVEMENT) else "", key, b.get("version"))
        if not force and self.noted.get(oid) == sig:
            return
        self.noted[oid] = sig
        b["state"], b["state_why"], b["state_utc"], b["visit"] = state, why, _iso(now), key
        self.e.book.decision(KIND, now, event=state, opportunity=oid, trade=b.get("trade"), version=b.get("version"),
                             zone=b.get("zone"), visit=key, why=why)

    def status(self) -> dict:
        extra = {"movement": self.mv, "movement_pending": self.mvx.get("pending"),
                 "current_plans": self.mvx.get("current")} if self.seq else {}
        return extra | {"on": True, "stopped": self.disabled,
                "recommendations": [{k: b.get(k) for k in ("id", "trade", "zone", "version", "state", "state_why",
                                                           "visit", "first_seen_utc", "ended")}
                                    for b in self.book.values() if not b.get("ended")]}
