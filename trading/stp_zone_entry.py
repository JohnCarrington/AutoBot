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
funds) apply; the market analyser's admission does not (P-STP-IND, R9)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from strategies.common import STP_STRUCTURAL

log = logging.getLogger("autobot.trading.stp_zone_entry")
UTC = timezone.utc
KIND = "STP zone entry"
AUTHORISING = ("WAITING", "ACTIVE")
PUBLISHED, AWAITING, INSIDE, REFUSED, SUSPENDED = ("published", "awaiting zone entry", "inside zone",
                                                  "temporarily refused", "suspended")
PENDING, OPEN, CONSUMED, REVISIT, ENDED = ("order pending", "position open", "visit consumed",
                                           "awaiting independent revisit", "ended")
ACCEPTED = "order accepted"


def visit_departure(settings: Any) -> bool:
    """STP_ZONE_ENTRY_VISIT_DEPARTURE (proposed for the owner's approval, 14 December 2026; off if left out): visits
    within one D-25 test are told apart on finished 5-minute candles (ZoneEntry._visit). Off: one visit per D-25 test."""
    return bool(getattr(getattr(settings, "switches", None), "stp_zone_entry_visit_departure", False))


def one_per_physical_visit(settings: Any) -> bool:
    """STP_ONE_ENTRY_PER_PHYSICAL_VISIT (owner, 18 December 2026, C-3; off if left out): one same-direction STP zone
    entry per physical visit of an overlapping zone, across recommendations (ZoneEntry._same_visit_traded)."""
    return bool(getattr(getattr(settings, "switches", None), "stp_one_entry_per_physical_visit", False))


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

    def _save(self) -> None:
        if not self._dirty:
            return
        from housekeeping.files import safe_write
        data = {"book": self.book, "retry_after": self.retry_after, "written_utc": _iso(self.e.now())}
        safe_write(self.path, (json.dumps(data, indent=1, default=str) + "\n").encode())
        self._dirty = False

    # ---- start-up ----------------------------------------------------------------------------------------------

    def start(self, now: datetime) -> None:
        """After a restart: the saved book (when each recommendation was first read, its version); the file read now.
        Nothing is rebuilt from past prices: an entry needs a live tick after this."""
        self._load()
        self._sync(self.source.current(), now)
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
        state = self.source.current()
        self._sync(state, now)
        live = [b for b in self.book.values() if not b.get("ended") and b.get("status") in AUTHORISING]
        opps = {o["id"]: o for o in (state or {}).get("opportunities") or [] if isinstance(o, dict) and "id" in o}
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
        # Opposite directions: suspended only when both are eligible at THIS tick, each at its own executable price
        # (owner, 14 December 2026); an overlap of the zones elsewhere does not suspend. A broker retry pending stays
        # eligible (OD-Z5).
        for b, o, key, name, price, d in inside_free:
            conflict = [x for x in inside_free if x[5] != d]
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
                r = self._attempt(b, o, key, d, name, price, tick, now, state, partial)
                if r is not None:
                    break                               # one submission per direction per tick (sent or refused)
        self._save()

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
                 state: dict, partial: Any) -> Any:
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
        paused = self.e._paused()
        safety = self.e.sender.safety_reasons(idea, paused=paused, calendar=self.e.calendar, day=None)
        if safety:
            self._note(b["id"], now, REFUSED, "; ".join(safety), key)
            return None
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
        sig = (state, why if state in (REFUSED, SUSPENDED, PUBLISHED, ENDED) else "", key, b.get("version"))
        if not force and self.noted.get(oid) == sig:
            return
        self.noted[oid] = sig
        b["state"], b["state_why"], b["state_utc"], b["visit"] = state, why, _iso(now), key
        self.e.book.decision(KIND, now, event=state, opportunity=oid, trade=b.get("trade"), version=b.get("version"),
                             zone=b.get("zone"), visit=key, why=why)

    def status(self) -> dict:
        return {"on": True, "stopped": self.disabled,
                "recommendations": [{k: b.get(k) for k in ("id", "trade", "zone", "version", "state", "state_why",
                                                           "visit", "first_seen_utc", "ended")}
                                    for b in self.book.values() if not b.get("ended")]}
