"""STP opportunities (switch STP_OPPORTUNITIES; owner, 24 November 2026; docs/design/STP_STRATEGY_INTEGRATION_20261124.md
sections 6 and 11; OD-01, OD-02, OD-06, OD-13, OD-16, OD-17, OD-31). OBSERVE ONLY by itself: nothing here opens,
refuses, changes or closes a trade. The authorisation check (stp/authorise.py) only reads what is written here.

The planner's tracker (planner/keeper.py) with several opportunities instead of one. Every rule is the tracker's
own, reused; only these change:
  * several opportunities may be live at once (OD-01, D-23 amended): each hourly re-plan's proposal (one per
    direction while STP_BIDIRECTIONAL is on, OD-17) is ADDED unless an opportunity with the same identity (trade +
    fixed levels, FC-05) is already live; then it is updated in place when the zones overlap ("supported"/"changed"),
    or SUPERSEDED by the new one (which keeps its lineage and so its duplicate keys) when they no longer overlap;
  * a new forecast never ends an opportunity (OD-02, H11): no invalidation because the re-plan chose another zone,
    recommended nothing, or because the 4-hour direction or condition changed (OD-06);
  * Watch & Wait (the tracker's ACTIVE) is never demoted back to WAITING when price moves clear (H18);
  * a confirmed break (D-20: an hourly close at least planner.break_beyond_pips beyond the far edge) makes it BROKEN,
    which authorises nothing; the first hourly close back inside the far edge within
    planner.failed_breakout_within_candles (P-F7, 3) closes restores Watch & Wait at that close (OD-07, OD-31); if the
    break holds through them it is INVALIDATED;
  * a 4-hour close at or beyond the plan's own structure_break_close invalidates it (ARCH 10.2; the single tracker
    relied on the direction change for this);
  * at the 00:00 UK re-plan (also the week's first), an opportunity whose daily or weekly fixed levels are no longer in
    the level map is INVALIDATED "structural levels changed" (OD-13, D-21);
  * no time expiry anywhere (H16);
  * review, 25 November 2026: while BROKEN the single tracker's destination check still runs on every 5-minute candle
    (not its zone activation), so a destination reached while BROKEN ends it before any reclaim; and the tracker keeps
    each opportunity's D-25 tests ("tests": every finished hourly candle counted once, against the zone in force at
    that hour; a successor inherits them), which stp.authorise.which_test reads for the duplicate key.
Owner, 18 December 2026 (stp_planning_cadence_spec_20261218.md, approved with C-1..C-5), each on its own switch, off if
left out (off: exactly as before):
  * STP_INTRA_HOUR_PLANNING: the same planning (plan_at, finished higher-timeframe candles only) also at each
    planner.intra_hour_every_minutes (15) boundary inside the hour. It only ADDS a new opportunity: it never updates,
    supersedes or ends one (no D-1 ending, no rollover check, no hourly or 4-hour rule), and it adds nothing whose zone
    overlaps a tracked opportunity of the same direction (C-1). The hourly re-plan is unchanged;
  * STP_NO_REISSUE_AFTER_DESTINATION: an opportunity that ended "destination reached before entry" is not issued again
    as a new one (the same direction, an overlapping zone and the same primary destination: a new ID or an added session
    level is not a new opportunity) until the next 00:00 UK re-plan (C-2);
  * STP_ROLLOVER_AFTER_DAILY_CANDLE: the 00:00 UK re-plan waits for the previous trading day's daily candle (and the
    previous week's weekly candle) to be stored; until then nothing is re-planned (no fallback: the plan never runs
    without them), STP is "not current", and the hourly and 4-hour checks still run on time.
Statuses: WAITING and ACTIVE ("Watch & Wait") authorise; BROKEN is tracked but does not; COMPLETED, INVALIDATED and
SUPERSEDED end it.

Files: the tracker's own, in planner.folder/<PAIR>/. current.json gains "opportunities" (the tracked list) and keeps
"recommendation" as a copy of the newest live opportunity, so the dashboard and, after a switch-off, the single
tracker read it as before. recommendations.jsonl and issued.jsonl as before (every event carries its id).
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from planner.keeper import (ACTIVE, BEFORE, COMPLETED, EVENT_BASIS, INVALIDATED, LIVE, SUPERSEDED, UTC, WAITING,
                            Keeper, _d, _iso, identity, overlaps, summary)
from planner.measure import cl, freshness, hi, lo, ppp, side_of
from planner.zones import interacts, wholly_clear
from prices.model import UK, parse_iso, plain, uk_short

BROKEN = "BROKEN"
TRACKED = (WAITING, ACTIVE, BROKEN)
AUTHORISING = LIVE                      # WAITING and ACTIVE (Watch & Wait)
WATCH_AND_WAIT = "Watch & Wait"         # the label shown for ACTIVE (OD-11)


def beyond_edge(close: Decimal, edge: Decimal, bear: bool) -> Decimal:
    """How far an hourly close lies beyond a zone's far edge (a SELL zone's top, a BUY zone's bottom): positive beyond,
    zero or negative inside. The hourly break rule (D-20, OD-31) in one place, shared with the STP sequential movement's
    break check on its frozen origin zone (stp/movement.py; design fa2786e section 8)."""
    return (close - edge) if bear else (edge - close)


def closed_back(close: Decimal, edge: Decimal, bear: bool) -> bool:
    """After a confirmed break: the hourly close is back inside the far edge (the failed-breakout rule, OD-07/OD-31)."""
    return close < edge if bear else close > edge


def label(status: str) -> str:
    return WATCH_AND_WAIT if status == ACTIVE else status.capitalize() if status else status


def _key(ident: list) -> str:
    return json.dumps(ident)


class OpportunityKeeper(Keeper):
    """The tracker with several opportunities (see the module text). The single tracker's per-recommendation methods
    (five_minute, _new, _update_from, _event) are reused unchanged: each is called with the opportunity in hand put in
    the tracker's one slot, state["recommendation"], for the length of the call."""

    def __init__(self, settings: Any, store: Any, planner: Any = None, calendar: list | None = None):
        super().__init__(settings, store, planner, calendar)
        sw = getattr(settings, "switches", None)
        self.bidirectional = bool(getattr(sw, "stp_bidirectional", False))
        self.intra_hour = bool(getattr(sw, "stp_intra_hour_planning", False))
        self.no_reissue = bool(getattr(sw, "stp_no_reissue_after_destination", False))
        self.wait_for_day = bool(getattr(sw, "stp_rollover_after_daily_candle", False))
        self.sequential = bool(getattr(sw, "stp_sequential_movement", False))

    # ---- state ------------------------------------------------------------------------------------------------------

    def _load(self) -> dict:
        st = super()._load()
        if "opportunities" not in st:                   # first run after the switch-on: the single tracker's one
            rec = st.get("recommendation")
            st["opportunities"] = [rec] if rec is not None and rec.get("status") in LIVE else []
            for r in st["opportunities"]:
                r.setdefault("lineage", r["id"])
                r.setdefault("lineage_created_utc", r.get("created_utc"))
        st["recommendation"] = None                     # the slot; the saved copy is only for other readers
        st.setdefault("ended_by_identity", {})
        return st

    @property
    def opportunities(self) -> list[dict]:
        return self.state["opportunities"]

    def _save(self, now: datetime) -> None:
        live = [r for r in self.opportunities if r["status"] in AUTHORISING]
        self.state["recommendation"] = max(live, key=lambda r: r["created_utc"]) if live else None
        self.state["mode"] = "opportunities"
        try:
            super()._save(now)
        finally:
            self.state["recommendation"] = None

    @contextmanager
    def _slot(self, rec: dict | None):
        before = self.state["recommendation"]
        self.state["recommendation"] = rec
        try:
            yield
        finally:
            self.state["recommendation"] = before

    # ---- ending and duplicates (the single tracker's, per opportunity) ----------------------------------------------

    def _retire(self, t: datetime, status: str, why: str, evidence: dict | None = None) -> None:
        rec = self.state["recommendation"]
        rec["status"], rec["status_reason"], rec["ended_utc"] = status, why, _iso(t)
        self._event(t, status.lower(), why, status=status, **(evidence or {}))
        self.state["recent"] = ([{"id": rec["id"], "trade": rec["trade"], "zone": [rec["entry_zone"]["low"], rec["entry_zone"]["high"]],
                                  "status": status, "why": why, "created_utc": rec["created_utc"], "ended_utc": rec["ended_utc"]}]
                                + self.state.get("recent", []))[: self.s.planner.panel_history]
        ended = {"id": rec["id"], "status": status, "identity": rec["identity"],
                 "primary": (rec.get("destinations") or {}).get("primary", {}).get("price")}
        self.state["last_ended"] = ended
        self.state["ended_by_identity"][_key(rec["identity"])] = ended
        if self.no_reissue and status == INVALIDATED and why.startswith("destination reached before entry") and \
                not rec.get("ever_active") and ended["primary"] is not None:
            self.state.setdefault("reached_before_entry", []).append(
                {"id": rec["id"], "trade": rec["trade"], "zone": {"low": rec["entry_zone"]["low"],
                                                                  "high": rec["entry_zone"]["high"]},
                 "primary": ended["primary"], "ended_utc": rec["ended_utc"]})
        self.state["opportunities"] = [r for r in self.opportunities if r is not rec]
        self.state["recommendation"] = None

    def _end(self, rec: dict, t: datetime, status: str, why: str, evidence: dict | None = None) -> None:
        with self._slot(rec):
            self._retire(t, status, why, evidence)

    def _note(self, rec: dict, t: datetime, kind: str, why: str, **more: Any) -> None:
        with self._slot(rec):
            self._event(t, kind, why, **more)

    def _duplicate_of(self, p: dict) -> str | None:
        """The single tracker's duplicate rule (FC-05, D-1), per identity: the most recently ended opportunity with
        this identity was COMPLETED with this primary destination."""
        le = self.state["ended_by_identity"].get(_key(identity(p)))
        if not le or le.get("status") != COMPLETED or le.get("primary") is None:
            return None
        primary = ((p.get("destinations") or {}).get("primary") or {}).get("price")
        if primary is not None and _d(primary) == _d(le["primary"]):
            return le["id"]
        return None

    def _reached_before_entry(self, p: dict) -> dict | None:
        """STP_NO_REISSUE_AFTER_DESTINATION (owner, 18 December 2026, C-2): an opportunity ended "destination reached
        before entry" since the last 00:00 UK re-plan, in the same direction, with a zone overlapping this proposal's
        and the same primary destination. A new ID or an added session level (a new identity) is not a new
        opportunity; a different primary or a zone that does not overlap is."""
        if not self.no_reissue:
            return None
        primary = ((p.get("destinations") or {}).get("primary") or {}).get("price")
        if primary is None:
            return None
        for r in reversed(self.state.get("reached_before_entry") or []):
            if r["trade"] == p.get("trade") and _d(r["primary"]) == _d(primary) and overlaps(r["zone"], p["entry_zone"]):
                return r
        return None

    def _new_opp(self, t: datetime, plan: dict, why: str, inherit: dict | None = None) -> dict:
        with self._slot(None):
            self._new(t, plan, why)
            rec = self.state["recommendation"]
        rec["lineage"] = inherit["lineage"] if inherit else rec["id"]
        rec["lineage_created_utc"] = inherit["lineage_created_utc"] if inherit else rec["created_utc"]
        if inherit:
            rec["ever_active"] = bool(inherit.get("ever_active"))
            rec["supersedes"] = inherit["id"]
        # the D-25 tests of the lineage, as the tracker counted them (review, 25 November 2026): a successor keeps them
        # (design 6.1, "the successor keeps its history and test count")
        rec["tests"] = json.loads(json.dumps(inherit["tests"])) if inherit and inherit.get("tests") else \
            {"events": [], "through_utc": None}
        if plan.get("relation_to_h4") is not None:
            rec["relation_to_h4"] = plan["relation_to_h4"]
        self.opportunities.append(rec)
        return rec

    # ---- the checks ---------------------------------------------------------------------------------------------------

    def five_minute(self, c: Any, at: datetime | None = None) -> None:
        """The single tracker's 5-minute checks, on each opportunity that authorises. A BROKEN one gets the single
        tracker's destination check only (review, 25 November 2026): a primary destination reached while BROKEN ends
        it, COMPLETED or INVALIDATED by the same rule, so a later reclaim cannot restore an opportunity whose
        destination was already reached. It is never activated while BROKEN (its zone test applies only to WAITING)."""
        for rec in list(self.opportunities):
            if rec["status"] in AUTHORISING:
                with self._slot(rec):
                    Keeper.five_minute(self, c, at)
            elif rec["status"] == BROKEN:
                with self._slot(rec):
                    rec["status"] = ACTIVE          # the single tracker's checks run on a live record: as ACTIVE, only
                    try:                            # its destination rule applies (the zone test needs WAITING)
                        Keeper.five_minute(self, c, at)
                    finally:
                        if rec["status"] == ACTIVE:
                            rec["status"] = BROKEN

    def hourly(self, c: Any) -> None:
        side = side_of(self.s)
        beyond = Decimal(self.s.planner.break_beyond_pips) * ppp(self.s)
        window = self.s.planner.failed_breakout_within_candles
        for rec in list(self.opportunities):
            low, high = _d(rec["entry_zone"]["low"]), _d(rec["entry_zone"]["high"])
            self._count_test(rec, c, low, high)
            bear = rec["trade"] == "SELL"
            edge = high if bear else low
            close = cl(c, side)
            if rec["status"] == BROKEN:
                b = rec["broken"]
                b["candles"] += 1
                if closed_back(close, edge, bear):
                    rec["status"] = ACTIVE
                    rec.pop("broken", None)
                    self._note(rec, c.end, "failed breakout", f"after the zone break, the {uk_short(c.start)} hourly "
                               f"candle closed back {'below' if bear else 'above'} {plain(edge)} within {b['candles']} "
                               f"candle(s): back to Watch & Wait (OD-07, OD-31)", status=ACTIVE)
                elif b["candles"] >= window:
                    self._end(rec, c.end, INVALIDATED, f"confirmed break held: no hourly close back "
                              f"{'below' if bear else 'above'} {plain(edge)} within {window} candles of the break "
                              f"({b['broken_utc']})")
                continue
            if rec["status"] not in AUTHORISING:
                continue
            ext = hi(c, side) if bear else lo(c, side)
            past = beyond_edge(close, edge, bear)
            if past >= beyond:
                rec["status"], rec["zone_broken_at"] = BROKEN, _iso(c.end)
                rec["broken"] = {"broken_utc": _iso(c.end), "candles": 0}
                self._note(rec, c.end, "broken", f"confirmed break: the {uk_short(c.start)} hourly candle closed at "
                           f"{plain(close)}, {plain((past / ppp(self.s)).quantize(Decimal('0.1')))} pips beyond the zone's "
                           f"{'top' if bear else 'bottom'} {plain(edge)}: BROKEN, authorises nothing; a close back inside "
                           f"within {window} hourly candles restores Watch & Wait (OD-31)", status=BROKEN)
                continue
            if past > 0:
                rec["beyond_close_utc"] = _iso(c.end)
                self._note(rec, c.end, "closed beyond", f"the {uk_short(c.start)} hourly candle closed {plain(close)}, "
                           f"beyond the zone edge {plain(edge)} by less than {self.s.planner.break_beyond_pips} pips "
                           f"(recorded only)")
            elif rec.get("beyond_close_utc"):
                rec["beyond_close_utc"] = None
                self._note(rec, c.end, "reclaim", f"the {uk_short(c.start)} hourly candle closed back inside the zone "
                           f"edge {plain(edge)} (recorded only)")
            elif (ext > edge) if bear else (ext < edge):
                # STP_SEQUENTIAL_MOVEMENT (owner, 18 December 2026; design fa2786e 11.2 (b)): the same event gains
                # structured fields for the failed-passage test; the rule and the text are unchanged.
                more = {"candle_start_utc": _iso(c.start), "candle_end_utc": _iso(c.end), "extreme": plain(ext),
                        "close": plain(close), "edge": plain(edge),
                        "zone": [rec["entry_zone"]["low"], rec["entry_zone"]["high"]]} if self.sequential else {}
                self._note(rec, c.end, "wick sweep", f"the {uk_short(c.start)} hourly candle went to {plain(ext)}, "
                           f"beyond the zone edge {plain(edge)}, and closed back at {plain(close)} (recorded only)",
                           **more)

    def _count_test(self, rec: dict, c: Any, low: Decimal, high: Decimal) -> None:
        """D-25 (planner/zones.py count_tests, the rule stp.authorise.which_test applies): this finished hourly candle,
        against the zone in force now, starts a test (it interacts with the zone, the count armed) or re-arms the count
        (wholly clear). Each candle is counted once, so a later zone change or supersession never renumbers a test
        already counted (design section 10: the key "is a function of the rejection candle alone")."""
        t = rec.setdefault("tests", {"events": [], "through_utc": None})
        since = rec.get("lineage_created_utc") or rec.get("created_utc")
        if since and c.start < parse_iso(since):
            return
        if t.get("through_utc") and c.end <= parse_iso(t["through_utc"]):
            return
        armed = not t["events"] or t["events"][-1][1] == "rearm"
        if armed and (interacts(self.s, c, low, high, True) or interacts(self.s, c, low, high, False)):
            t["events"].append([_iso(c.start), "test"])
        elif not armed and wholly_clear(self.s, c, low, high):
            t["events"].append([_iso(c.start), "rearm"])
        t["through_utc"] = _iso(c.end)

    def four_hour(self, c: Any) -> None:
        """ARCH 10.2: a 4-hour close at or beyond the opportunity's own structure-break price invalidates it."""
        side = side_of(self.s)
        for rec in list(self.opportunities):
            sb = (rec.get("invalidation") or {}).get("structure_break_close")
            if sb is None:
                continue
            bear = rec["trade"] == "SELL"
            close = cl(c, side)
            if (close >= _d(sb)) if bear else (close <= _d(sb)):
                self._end(rec, c.end, INVALIDATED, f"structure break: the {uk_short(c.start)} 4-hour candle closed at "
                          f"{plain(close)}, at or {'above' if bear else 'below'} {sb}")

    def rollover(self, now: datetime, plans: list[dict]) -> None:
        """At the 00:00 UK re-plan: an opportunity whose daily or weekly fixed levels are gone from the level map."""
        levels = None
        for p in plans:
            got = (p.get("structure") or {}).get("levels")
            if got is not None:
                levels = {(m.get("name"), m.get("price")) for m in got}
                break
        if levels is None:
            return                                      # no level map to judge by: nothing is ended
        for rec in list(self.opportunities):
            gone = [f"{m['name']} {m['price']}" for m in rec["entry_zone"]["levels"]
                    if m.get("fixed") and m.get("daily_or_weekly") is True and (m["name"], m["price"]) not in levels]
            if gone:
                self._end(rec, now, INVALIDATED, "structural levels changed at the pivot rollover: "
                          + ", ".join(gone) + " no longer in the level map (D-21, OD-13)")

    # ---- the hourly re-plan -----------------------------------------------------------------------------------------

    def _plans(self, now: datetime) -> list[dict]:
        trades = ("SELL", "BUY") if self.bidirectional else (None,)
        out = []
        for t in trades:
            if t is None:
                plan = self.planner(self.s, self.store, now, self.calendar) if self.calendar is not None else \
                    self.planner(self.s, self.store, now)
            else:
                plan = self.planner(self.s, self.store, now, self.calendar, trade=t)
            out.append(plan.as_dict())
        return out

    def replan(self, now: datetime, rollover: bool = False, intra: bool = False) -> list[dict]:
        """The re-plan. intra (STP_INTRA_HOUR_PLANNING, owner, 18 December 2026): an evaluation inside the hour, which
        only adds a new opportunity (see the module text); the hourly one (intra False) is unchanged."""
        plans = self._plans(now)
        cadence = "15-minute" if intra else "hourly"
        self.state["last_plan"] = plans[0]
        asked = ("SELL", "BUY") if self.bidirectional else (None,)
        keys = [a or p.get("trade") or "4-hour direction" for a, p in zip(asked, plans)]   # the direction asked for
        self.state["last_plans"] = {k: summary(p) for k, p in zip(keys, plans)}
        for p in plans:
            self._append({"time_utc": _iso(now), "event": "analysis", "id": None, "plan": summary(p)}
                         | ({"relation_to_h4": p["relation_to_h4"]} if p.get("relation_to_h4") else {})
                         | ({"cadence": cadence} if self.intra_hour else {}))
        if rollover:
            self.rollover(now, plans)
            self.state.pop("reached_before_entry", None)     # C-2: until midnight
            self.state.pop("reissue_noted", None)
        self.state.pop("not_issued", None)
        # Each hourly plan's own outcome, recorded only (owner, 17 December 2026: "Display both hourly STP plans on the
        # dashboard, clearly identifying which was published and why the other was withheld"); nothing decides on it.
        outcome: dict[str, dict] = {}
        for key, p in zip(keys, plans):
            hit = p.get("destination_reached")
            if hit and not intra:                       # D-1: an opportunity's own primary found already reached
                for rec in list(self.opportunities):
                    if rec["status"] in AUTHORISING and rec["trade"] == p.get("trade") and \
                            _d(hit["primary"]) == _d(rec["destinations"]["primary"]["price"]):
                        if rec["ever_active"]:
                            self._end(rec, now, COMPLETED, f"price reached the primary destination "
                                      f"{rec['destinations']['primary']['price']} after the zone (found at the hourly "
                                      f"re-check: {hit['how']})")
                        else:
                            self._end(rec, now, INVALIDATED, f"destination reached before entry: {hit['how']}, without "
                                      f"reaching the zone (found at the hourly re-check)")
            if p.get("no_recommendation") is not None or p.get("entry_zone") is None:
                outcome[key] = {"published": False, "status": "no recommendation",
                                "why": p.get("no_recommendation") or "no entry zone"}
                continue
            ident = identity(p)
            same = [r for r in self.opportunities if r["identity"] == ident]
            match = next((r for r in same if overlaps(p["entry_zone"], r["entry_zone"])), None)
            if intra:                                   # add only (owner, 18 December 2026; C-1)
                over = match or next((r for r in self.opportunities if r["status"] in TRACKED and
                                      r["trade"] == p.get("trade") and overlaps(p["entry_zone"], r["entry_zone"])), None)
                if over is not None:
                    outcome[key] = {"published": True, "status": "kept", "id": over["id"], "cadence": cadence,
                                    "why": (f"the same opportunity as {over['id']}, already published: kept as it is "
                                            f"until the hourly re-plan") if over is match else
                                           (f"overlaps live {over['id']}: an evaluation inside the hour adds only a "
                                            f"zone that no tracked {p.get('trade')} opportunity covers")}
                    continue
                if same:
                    outcome[key] = {"published": True, "status": "kept", "id": same[0]["id"], "cadence": cadence,
                                    "why": f"the same identity as {same[0]['id']} in another zone: kept until the "
                                           f"hourly re-plan"}
                    continue
            if match is not None:
                with self._slot(match):
                    changed = self._update_from(p)
                    self._event(now, "changed" if changed else "supported",
                                ("re-checked, still supported; changed: " + "; ".join(changed)) if changed else
                                "re-checked: the structural basis still holds", plan=summary(p))
                outcome[key] = {"published": True, "status": "kept", "id": match["id"],
                                "why": f"the same opportunity as {match['id']}, already published: "
                                       + ("re-checked, still supported; changed: " + "; ".join(changed) if changed
                                          else "re-checked, the structural basis still holds")}
                continue
            if same:                                    # D-22 narrowed: the same identity, a zone that moved away
                old = same[0]
                oz, nz = old["entry_zone"], p["entry_zone"]
                self._end(old, now, SUPERSEDED, f"the same identity in a zone that does not overlap the previous one "
                          f"({oz['low']}-{oz['high']} to {nz['low']}-{nz['high']}): " + (p.get("selection_reason") or ""))
                new = self._new_opp(now, p, f"supersedes {old['id']}: {p.get('selection_reason')}", inherit=old)
                outcome[key] = {"published": True, "status": "issued", "id": new["id"], "supersedes": old["id"],
                                "why": f"supersedes {old['id']}: {p.get('selection_reason') or ''}"}
            else:
                gone = self._reached_before_entry(p)
                if gone is not None:
                    why = (f"not issued: the same zone and primary destination {p['destinations']['primary']['price']} "
                           f"as {gone['id']}, whose destination was reached before entry ({gone['ended_utc']}); "
                           f"withheld until the 00:00 UK re-plan")
                    noted = self.state.setdefault("reissue_noted", [])
                    if gone["id"] not in noted:         # recorded once per blocked opportunity (until midnight)
                        noted.append(gone["id"])
                        self._append({"time_utc": _iso(now), "event": "duplicate", "id": None, "why": why,
                                      "duplicate_of": gone["id"], "rule": "destination reached before entry"})
                    outcome[key] = {"published": False, "status": "withheld", "why": why, "duplicate_of": gone["id"]}
                    continue
                dup = self._duplicate_of(p)
                if dup is not None:
                    why = (f"not issued: the same identity and primary destination {p['destinations']['primary']['price']} "
                           f"as {dup}, which already reached it")
                    self.state["not_issued"] = {"time_utc": _iso(now), "why": why, "duplicate_of": dup}
                    if self.state.get("duplicate_noted") != dup:
                        self.state["duplicate_noted"] = dup
                        self._append({"time_utc": _iso(now), "event": "duplicate", "id": None, "why": why,
                                      "duplicate_of": dup})
                    outcome[key] = {"published": False, "status": "withheld", "why": why, "duplicate_of": dup}
                    continue
                new = self._new_opp(now, p, p.get("selection_reason") or "")
            outcome.setdefault(key, {"published": True, "status": "issued", "id": new["id"],
                                     "why": p.get("selection_reason") or ""} | ({"cadence": cadence} if intra else {}))
            self._in_zone_at_creation(new, now)
        if self.intra_hour:
            self.state["last_plans_cadence"] = {"cadence": cadence, "time_utc": _iso(now)}
        for key, o in outcome.items():
            if key in self.state["last_plans"]:
                self.state["last_plans"][key] = dict(self.state["last_plans"][key], outcome=o | {"time_utc": _iso(now)})
        if self.sequential:                             # design fa2786e 11.2 (a): recorded only, from the outcomes above
            from stp.movement import current_plans
            ids, notes = current_plans(self.state, (self.state.get("current_ids") or {}).get("ids"))
            self.state["current_ids"] = {"time_utc": _iso(now), "cadence": cadence, "ids": ids, "notes": notes}
        return plans

    # ---- the planning cadence (owner, 18 December 2026) --------------------------------------------------------------

    def _boundary(self, now: datetime) -> datetime:
        """The latest planner.intra_hour_every_minutes boundary at or before now (UTC)."""
        step = int(getattr(self.s.planner, "intra_hour_every_minutes", 15))
        t = now.astimezone(UTC).replace(second=0, microsecond=0)
        return t - timedelta(minutes=t.minute % step)

    def _boundary_candle_stored(self, b: datetime) -> bool:
        """The 5-minute candle ending at the boundary is stored (the evaluation uses finished candles only)."""
        return any(c.end == b for c in self.store.read_range("5m", b - timedelta(minutes=5), b))

    def _day_candles_missing(self, now: datetime) -> list[str]:
        """STP_ROLLOVER_AFTER_DAILY_CANDLE: what the 00:00 UK re-plan still needs: the previous trading day's daily
        candle (the daily pivots, R/S and the previous day's high and low: levels/current.py) and the previous week's
        weekly candle (the weekly pivots: planner/zones.py, D-35). Empty: nothing is missing."""
        from levels.current import previous_trading_day
        from prices.calendar import Boundaries, MarketHours
        b = Boundaries(self.s.candles, MarketHours(self.s.market_hours))
        out = []
        day_start, _ = b.regular("1d", now)
        period = previous_trading_day(b, day_start)
        if period is not None and self.store.get("1d", period[0]) is None:
            out.append(f"the previous day's daily candle ({period[0].astimezone(UK):%a %d %b})")
        week_start, _ = b.regular("1w", now)
        ps, pe = b.regular("1w", week_start - timedelta(seconds=1))
        if b.expected_parts(ps, pe) > 0 and self.store.get("1w", ps) is None:
            out.append(f"the previous week's weekly candle (from {ps.astimezone(UK):%a %d %b})")
        return out

    def _waiting_for_day(self, now: datetime, missing: list[str]) -> None:
        """Nothing is re-planned without the new day's levels (owner, 18 December 2026: no fallback). Recorded once,
        and again after planner.rollover_warn_after_minutes as a warning; it re-plans as soon as they are stored."""
        w = self.state.setdefault("day_wait", {"since_utc": _iso(now), "warned": False})
        if not w.get("noted"):
            w["noted"] = True
            self._append({"time_utc": _iso(now), "event": "rollover waiting", "id": None,
                          "why": "the 00:00 UK re-plan waits for " + " and ".join(missing)
                                 + ": no re-plan without the new day's levels; the hourly and 4-hour checks go on"})
        limit = timedelta(minutes=int(getattr(self.s.planner, "rollover_warn_after_minutes", 30)))
        if not w["warned"] and now - parse_iso(w["since_utc"]) >= limit:
            w["warned"] = True
            self._append({"time_utc": _iso(now), "event": "rollover still waiting", "id": None,
                          "why": f"WARNING: still waiting after {limit.seconds // 60} minutes for " + " and ".join(missing)
                                 + ": STP stays not current (no new STP entry) until they are stored"})

    def _in_zone_at_creation(self, rec: dict, now: datetime) -> None:
        last5 = [c for c in self.store.read_range("5m", now - timedelta(hours=1), now) if c.end <= now]
        low, high = _d(rec["entry_zone"]["low"]), _d(rec["entry_zone"]["high"])
        if last5 and interacts(self.s, last5[-1], low, high, from_below=rec["trade"] == "SELL"):
            c = last5[-1]
            self._note(rec, now, "in zone at creation", f"the {uk_short(c.start)} 5-minute candle, finished before the "
                       f"opportunity was created, was already at the zone: not an activation (recorded only)",
                       candle_start_utc=_iso(c.start), candle_end_utc=_iso(c.end), candle_timing=BEFORE,
                       event_time_basis=EVENT_BASIS)

    # ---- one run ------------------------------------------------------------------------------------------------------

    def run(self, now: datetime) -> None:
        from analyser.indicators import last_candles
        now = now.astimezone(UTC)
        h1 = last_candles(self.store, "1h", now, 1)
        h1_end = h1[-1].end if h1 else None
        fives_since = parse_iso(self.state["m5_checked_until"]) if self.state.get("m5_checked_until") else None
        if fives_since is not None and self.opportunities:
            for c in self.store.read_range("5m", fives_since, now):
                if c.end <= now and c.start >= fives_since:
                    self.five_minute(c)
        validated = parse_iso(self.state["validated_h1_end"]) if self.state.get("validated_h1_end") else None
        uk_day = now.astimezone(UK).date().isoformat()
        rollover = self.state.get("last_replan_uk_day") not in (None, uk_day)
        waiting = None
        if h1_end is not None and (validated is None or h1_end > validated or rollover):
            # The hourly checks start where they last stopped: after a re-plan, or (STP_ROLLOVER_AFTER_DAILY_CANDLE)
            # where the checks ran on time while the re-plan waited for the previous day's candle.
            checked = parse_iso(self.state["hourly_checked_until"]) if self.state.get("hourly_checked_until") else None
            since = max(x for x in (validated, checked) if x is not None) if (validated or checked) else None
            if since is not None:
                for c in self.store.read_range("1h", since, h1_end):
                    if c.start >= since and c.end <= h1_end:
                        self.hourly(c)
            h4_since = parse_iso(self.state["h4_checked_until"]) if self.state.get("h4_checked_until") else None
            h4 = last_candles(self.store, "4h", now, 1)
            if h4_since is not None:
                for c in self.store.read_range("4h", h4_since, now):
                    if c.start >= h4_since and c.end <= now:
                        self.four_hour(c)
            if h4:
                self.state["h4_checked_until"] = _iso(h4[-1].end)
            waiting = self._day_candles_missing(now) if (rollover and self.wait_for_day) else None
            if waiting:
                self.state["hourly_checked_until"] = _iso(h1_end)
                self._waiting_for_day(now, waiting)
            else:
                self.replan(now, rollover=rollover)
                self.state["validated_h1_end"] = _iso(h1_end)
                self.state["last_replan_uk_day"] = uk_day
                self.state.pop("hourly_checked_until", None)
                self.state.pop("day_wait", None)
                if self.intra_hour:
                    self.state["intra_hour_done_utc"] = _iso(self._boundary(now))
        elif self.intra_hour and h1_end is not None and validated is not None and h1_end <= validated:
            b = self._boundary(now)                     # STP_INTRA_HOUR_PLANNING: once per boundary, the latest only
            done = parse_iso(self.state["intra_hour_done_utc"]) if self.state.get("intra_hour_done_utc") else None
            if b > validated and (done is None or b > done) and self._boundary_candle_stored(b):
                self.replan(now, intra=True)            # at the run's time, as the hourly re-plan (finished candles)
                self.state["intra_hour_done_utc"] = _iso(b)
        five = [c for c in self.store.read_range("5m", now - timedelta(days=4), now) if c.end <= now]
        if five:
            self.state["m5_checked_until"] = _iso(five[-1].end)
        fresh, why = freshness(self.s, five[-1] if five else None, h1[-1] if h1 else None, now)
        reasons = list(why)
        if self.state.get("validated_h1_end") != _iso(h1_end):
            reasons.append("not re-checked at the latest finished hourly candle")
        if waiting:
            reasons.append("the 00:00 UK re-plan is waiting for " + " and ".join(waiting))
        self.state["data_fresh"] = fresh
        self.state["current"] = fresh and not reasons
        self.state["not_current_reasons"] = reasons
        self.state["last_analysis_utc"] = (self.state.get("last_plan") or {}).get("as_of_utc")
        self.state["last_run_utc"] = _iso(now)
        for rec in self.opportunities:
            rec["label"] = label(rec["status"])
        self._save(now)


def make_keeper(settings: Any, store: Any, planner: Any = None, calendar: list | None = None) -> Keeper:
    """The tracker the switches ask for: OpportunityKeeper while STP_OPPORTUNITIES is on, else the single tracker."""
    if getattr(getattr(settings, "switches", None), "stp_opportunities", False):
        return OpportunityKeeper(settings, store, planner, calendar)
    return Keeper(settings, store, planner, calendar)
