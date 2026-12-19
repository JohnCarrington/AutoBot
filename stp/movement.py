"""STP sequential structural movement: the design's rules as pure functions (owner, 18 December 2026: "Approve ID-1 to
ID-5; build after the queue and A-C deployment"; design autobot_reports stp_sequential_movement_implementation_design_
20261218.md, fa2786e). Switches STP_SEQUENTIAL_MOVEMENT and STP_SEQUENTIAL_FAILED_PASSAGE, both off if left out. The
executor (trading/stp_zone_entry.py) holds the movement's state and records; nothing here reads a file or the clock.

No new indicator, numerical setting or filter: every level, status, event and tolerance used is STP's own
(rejection.near_level_within_pips, planner.break_beyond_pips, planner.failed_breakout_within_candles), and the hourly
break rule is the planner's own (planner/opportunities.py beyond_edge, closed_back).

Movement M (a dict, JSON-safe, saved in the zone-entry state file):
  dir "SELL"/"BUY"; origin (recommendation ID); zone [oL, oH], primary P, intermediate, extended, zone_break (frozen at
  initiation from the origin's version in force); initiated_utc; cause (initial selection / terminal arrival / failed
  passage / restored from open trades); state ADVANCING / AT DESTINATION / BREAK PENDING; bp (hourly closes counted
  while BREAK PENDING); before_bp (the state BREAK PENDING interrupted).
"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Any, Iterable

SELL, BUY = "SELL", "BUY"
ADVANCING, AT_DESTINATION, BREAK_PENDING = "ADVANCING", "AT DESTINATION", "BREAK PENDING"
KIND = "STP movement"

# The current plan in a direction (design section 1, with the owner's 19 December 2026 amendment in current_plans):
# the plan the latest planning evaluation chose for it, "issued" (new or superseding) or "kept" (re-checked
# "supported"/"changed", the same opportunity kept by a 15-minute evaluation, or the live one it overlaps).
CURRENT_OUTCOMES = ("issued", "kept")

_SWEEP = re.compile(r"went to ([0-9.]+), beyond the zone edge ([0-9.]+), and closed back at ([0-9.]+)")


def _d(x: Any) -> Decimal:
    return Decimal(str(x))


# ---- section 1: the current plan in each direction -------------------------------------------------------------------

def current_plans(state: dict | None, prev: dict | None = None) -> tuple[dict, dict]:
    """({"SELL": id or None, "BUY": id or None}, {direction: why}) after the planner's last evaluation (last_plans and
    each one's outcome), given the current plans before it (prev).

    Current-plan amendment (owner, 19 December 2026: "An intra-hour evaluation that produces no new recommendation
    must not withdraw an existing valid current plan. A completed, invalidated or superseded plan must never be
    resurrected."). Four cases, per direction:
      * a new opportunity published ("issued")             -> it is the current plan;
      * an existing opportunity remaining valid ("kept", or "withheld" as the duplicate of a plan that still
        authorises: the planner found the same, still-valid opportunity again)
                                                           -> it (the kept plan / that duplicate) is the current plan;
      * no new opportunity identified at a 15-minute evaluation ("no recommendation", or "withheld" as the duplicate
        of a plan that has ended)                          -> the previous current plan stays current while its record
                                                              still authorises (WAITING or ACTIVE); the ended duplicate
                                                              is never made current;
      * an existing opportunity genuinely ending (COMPLETED, INVALIDATED, SUPERSEDED, BROKEN, or gone)
                                                           -> no current plan, until a later evaluation issues or keeps
                                                              one: an ended plan never returns.
    The hourly evaluation is the full re-plan (the add-only rule covers only the 15-minute ones), so at the hour the
    plan it chooses is the current plan, as approved (design fa2786e section 1)."""
    from planner.opportunities import AUTHORISING
    st = state or {}
    ids: dict = {SELL: None, BUY: None}
    notes: dict = {SELL: "no evaluation", BUY: "no evaluation"}
    recs = {o.get("id"): o for o in st.get("opportunities") or [] if isinstance(o, dict)}
    intra = (st.get("last_plans_cadence") or {}).get("cadence") == "15-minute"
    prev = prev or {}
    for key, lp in (st.get("last_plans") or {}).items():
        d = (lp or {}).get("trade") or key
        if d not in ids:
            continue
        o = (lp or {}).get("outcome") or {}
        st_ = o.get("status")
        if st_ in CURRENT_OUTCOMES and o.get("id"):
            ids[d], notes[d] = o["id"], st_
            continue
        what = st_ or "no outcome"
        if st_ == "withheld":
            dup = o.get("duplicate_of")
            dst = (recs.get(dup) or {}).get("status")
            if dup and dst in AUTHORISING:
                ids[d], notes[d] = dup, f"withheld as the duplicate of {dup}, which still authorises ({dst}): {dup}"
                continue
            what = f"withheld (duplicate of {dup}, {dst or 'gone'})"
        p = prev.get(d)
        if not intra or not p:
            notes[d] = what + ("" if intra else " at the hourly re-plan: no current plan")
            continue
        status = (recs.get(p) or {}).get("status")
        if status in AUTHORISING:
            ids[d] = p
            notes[d] = f"{what} at a 15-minute evaluation: no new opportunity; {p} remains current ({status})"
        else:
            notes[d] = f"{what}; {p} has ended ({status or 'gone'}): no current plan"
    return ids, notes


def outcome_time(state: dict | None) -> str | None:
    """When the evaluation behind current_plans ran (the newest outcome time), ISO."""
    ts = [((lp or {}).get("outcome") or {}).get("time_utc") for lp in ((state or {}).get("last_plans") or {}).values()]
    ts = [t for t in ts if t]
    return max(ts) if ts else None


def current_at(history: Iterable[dict], before: datetime, parse: Any) -> dict | None:
    """The current plans chosen by the latest evaluation strictly before `before` (F2: "the latest planning evaluation
    before e had chosen it"). history: [{"time_utc", "ids"}] in any order."""
    best = None
    for h in history:
        t = parse(h.get("time_utc"))
        if t is not None and t < before and (best is None or t > best[0]):
            best = (t, h)
    return None if best is None else best[1]["ids"]


# ---- the movement -------------------------------------------------------------------------------------------------

def frozen(o: dict, cause: str, at: str, evidence: dict | None = None) -> dict:
    """M from its origin recommendation's version in force now (its path frozen: design section 1)."""
    dest = o.get("destinations") or {}
    price = lambda k: (dest.get(k) or {}).get("price")          # noqa: E731
    return {"dir": o["trade"], "origin": o["id"], "lineage": o.get("lineage") or o["id"],
            "zone": [str(o["entry_zone"]["low"]), str(o["entry_zone"]["high"])], "primary": str(price("primary")),
            "intermediate": price("intermediate"), "extended": price("extended"),
            "zone_break": (o.get("invalidation") or {}).get("zone_break_close"),
            "initiated_utc": at, "cause": cause, "evidence": evidence, "state": ADVANCING}


def from_plan(plan: dict, cause: str, at: str) -> dict:
    """M from an open trade's frozen plan (design section 7, deployment with trades open in one direction only)."""
    return {"dir": plan["trade"], "origin": plan["opportunity"], "lineage": plan.get("lineage") or plan["opportunity"],
            "zone": [str(plan["zone"][0]), str(plan["zone"][1])], "primary": str(plan["primary"]),
            "intermediate": plan.get("intermediate"), "extended": plan.get("extended"),
            "zone_break": plan.get("zone_break"), "initiated_utc": at, "cause": cause,
            "evidence": {"trade_key": plan.get("key"), "planned_utc": plan.get("planned_utc")}, "state": ADVANCING}


def classify(m: dict, trade: str, low: Any, high: Any) -> str:
    """Section 3: an opposing zone [L, H] against M: alternative (overlaps the origin zone, edges included), behind,
    obstacle (before P) or terminal (contains P, edges included, or lies beyond it). Same direction: aligned."""
    if trade == m["dir"]:
        return "aligned"
    L, H = _d(low), _d(high)
    oL, oH, P = _d(m["zone"][0]), _d(m["zone"][1]), _d(m["primary"])
    if L <= oH and oL <= H:
        return "alternative"
    if m["dir"] == BUY:
        if H < oL:
            return "behind"
        return "terminal" if H >= P else "obstacle"
    if L > oH:
        return "behind"
    return "terminal" if L <= P else "obstacle"


# ---- section 5: failed passage -------------------------------------------------------------------------------------

def sweep_fields(event: dict) -> dict:
    """The wick sweep's candle, extreme, close and edge: the planner's structured fields (STP_SEQUENTIAL_MOVEMENT on),
    else read from its unchanged text (files written before the switch)."""
    out = {k: event.get(k) for k in ("candle_start_utc", "candle_end_utc", "extreme", "close", "edge", "zone")}
    if out["extreme"] is None:
        m = _SWEEP.search(event.get("why") or "")
        if m:
            out["extreme"], out["edge"], out["close"] = m.group(1), m.group(2), m.group(3)
    return out


def failed_passage(m: dict, x_trade: str, x_id: str, candle_start: datetime, initiated: datetime,
                   current_at_end: dict | None, zone_at_end: tuple, x_status: str | None,
                   authorising: Iterable[str]) -> tuple[bool, dict]:
    """F1-F5 (design 5.1) for a wick sweep on X recorded for the hourly candle starting candle_start. F4 (the sweep
    itself, under the planner's unchanged rule) is the event being tested. Returns (qualifies, the evidence of each)."""
    f1 = initiated <= candle_start
    cur = (current_at_end or {}).get(x_trade)
    f2 = x_trade != m["dir"] and cur == x_id
    cls = None if x_trade == m["dir"] else classify(m, x_trade, zone_at_end[0], zone_at_end[1])
    f3 = f2 and cls == "obstacle"
    f5 = x_status in tuple(authorising)
    return f1 and f2 and f3 and f5, {"F1": f1, "F2": f2, "F3": f3, "F4": True, "F5": f5, "class": cls,
                                     "current_at_candle_end": cur, "origin": m["origin"],
                                     "zone_in_force": [str(zone_at_end[0]), str(zone_at_end[1])]}


# ---- section 7: the first direction ----------------------------------------------------------------------------------

def approach(settings: Any, candles: Iterable[Any], low: Any, high: Any, since: datetime | None, upto: datetime) -> str:
    """I2: the most recent FINISHED 5-minute candle (finished after the plan's lineage was created, and by `upto`, the
    start of the 5-minute candle forming now) lying wholly clear of the zone (P-C8, rejection.near_level_within_pips):
    below it, price arrived "rising"; above it, "falling"; none, "undetermined". A candle that started before the
    lineage's creation but finished after it counts (the design's 18 December walkthrough: the 06:00 candle for a
    plan created at 06:00:03)."""
    from planner.measure import hi, side_of
    from planner.zones import wholly_clear
    L, H = _d(low), _d(high)
    side = side_of(settings)
    for c in sorted((c for c in candles if c.end <= upto and (since is None or c.end > since)),
                    key=lambda c: c.end, reverse=True):
        if wholly_clear(settings, c, L, H):
            return "rising" if hi(c, side) < L else "falling"
    return "undetermined"


def matches(trade: str, how: str) -> bool:
    """I3: a SELL ("UP into resistance, then DOWN") qualifies when price arrived rising; a BUY ("DOWN into support,
    then UP") when it arrived falling."""
    return how == ("rising" if trade == SELL else "falling")


def select(cands: list[tuple[str, str, str]]) -> tuple[str | None, str]:
    """I4 over [(id, trade, approach)]: the one qualifying direction, or None with the reason."""
    dirs = {t for _, t, a in cands if matches(t, a)}
    if not dirs:
        return None, "none qualifies"
    if len(dirs) > 1:
        return None, "both qualify: no initiation; re-evaluated when the next 5-minute candle finishes"
    d = dirs.pop()
    return d, f"{d} qualifies"


# ---- section 8: invalidation on M's frozen zone -----------------------------------------------------------------------

def break_inputs(settings: Any, candle: Any, ppp: Decimal) -> tuple[Any, Decimal, int]:
    """The hourly candle's close on the chart side and the planner's own break settings (break_beyond_pips as price,
    failed_breakout_within_candles), read here so the executor needs no planner import (boundary test, test_planner)."""
    from planner.measure import cl, side_of
    return (cl(candle, side_of(settings)), Decimal(settings.planner.break_beyond_pips) * ppp,
            int(settings.planner.failed_breakout_within_candles))


def break_step(m: dict, close: Any, beyond: Decimal, window: int) -> str | None:
    """One finished hourly close against M's frozen origin zone, by the planner's own rule (beyond_edge, closed_back):
    returns "break pending", "break restored", "invalidated" or None, and updates m (not on "invalidated")."""
    from planner.opportunities import beyond_edge, closed_back
    bear = m["dir"] == SELL
    edge = _d(m["zone"][1] if bear else m["zone"][0])
    close = _d(close)
    if m["state"] == BREAK_PENDING:
        m["bp"] = int(m.get("bp") or 0) + 1
        if closed_back(close, edge, bear):
            m["state"] = m.pop("before_bp", ADVANCING)
            m.pop("bp", None)
            return "break restored"
        if m["bp"] >= int(window):
            return "invalidated"
        return None
    if beyond_edge(close, edge, bear) >= beyond:
        m["before_bp"], m["state"], m["bp"] = m["state"], BREAK_PENDING, 0
        return "break pending"
    return None
