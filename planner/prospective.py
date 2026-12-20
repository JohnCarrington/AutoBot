"""The prospective-movement record (roadmap 7.3; F-14..F-17 approved by the owner on 20 Dec 2026 as amended, for
context and recording only: P6-D3 level 1).

The Structural Trade Planner (C3) is the ONLY producer: from_plan() reads a plan exactly as the planner published it
(Plan.to_dict() form, as written to the planner's issued records) and copies its existing fields into an immutable
record. Nothing is calculated here except the existing reward-to-risk formula (planner/technical.py, planner/assess.py:
reward / risk, rounded to 0.1) applied to a strategy's own entry, stop and target when a strategy attaches.

This is the one named module outside C3's internals that other components may import from the planner (architecture
test (a)). It anticipates; it never authorises. No threshold, filter, stop, target or exit comes from it, and STP's
own recommendations, plans and orders never read it (STP news-invariance test).

News: the existing news/calendar.py expected direction (forecast vs previous, headline precedence) is attached as a
FORECAST (kind "forecast"), never as an outcome. The actual result, its availability time and the surprise belong to
the news intelligence build; the observed price response belongs to the PMA (pma.evidence.response). Unknown news is
an empty tuple: unresolved, never a bias.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

SCHEMA = "prospective-movement/1"
PRODUCER = "planner (C3)"
NO_ANTICIPATED_MOVEMENT = "no anticipated movement"
_DIR = {"BUY": "up", "SELL": "down", "buy": "up", "sell": "down"}


def _d(x: Any) -> str | None:
    if x is None:
        return None
    try:
        return str(Decimal(str(x)))
    except (InvalidOperation, ValueError):
        return None


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


@dataclass(frozen=True)
class Location:
    """A destination or turning location with its provenance (structure, or the projection technique)."""
    price: str
    provenance: str
    rank: str | None = None


@dataclass(frozen=True)
class NewsForecast:
    """One release time's EXPECTED direction for the pair (news/calendar.py time_direction). A forecast only."""
    release_utc: str
    direction: str
    reason: str
    releases: tuple = ()          # ((event, currency, direction, estimate, prev), ...)
    kind: str = "forecast"


@dataclass(frozen=True)
class ProspectiveMovement:
    identity: str
    known_at: datetime
    direction: str                         # "up" / "down"
    opportunity: str | None
    expected_movement: str | None
    origin_price: str | None               # the plan's reference entry level
    origin_level: str | None
    entry_zone: tuple                      # (low, high, class)
    invalidation_close: str | None         # the plan's zone break (an hourly-close rule in STP)
    structure_break_close: str | None
    destination: str | None                # primary
    intermediate: str | None
    extended: str | None
    turning_locations: tuple = ()          # Location, ranked as the planner ranked them
    projection_candidates: tuple = ()      # Location from STP projection R1 candidates (P6-D3 level 1)
    credibility: str | None = None         # the planner's reachability
    reward_to_invalidation: str | None = None   # planner/assess.py
    tdst_reward_to_risk: str | None = None      # planner/projection r2, when applied
    structure: tuple = ()                  # ((name, value), ...) the planner's own structure facts
    news: tuple = ()                       # NewsForecast; empty = unresolved
    status: str | None = None              # the plan's own lifecycle status as published (WAITING, ACTIVE, ...)
    producer: str = PRODUCER
    schema: str = SCHEMA

    def to_dict(self) -> dict:
        d = asdict(self)
        d["known_at"] = self.known_at.isoformat()
        return d


def from_plan(plan: dict, news: tuple = ()) -> ProspectiveMovement:
    """The record of one published planner plan (read-only: the plan is not modified)."""
    z = plan.get("entry_zone") or {}
    inv = plan.get("invalidation") or {}
    dest = plan.get("destinations") or {}
    obs = plan.get("observations") or {}
    proj = plan.get("projection") or {}
    r2 = proj.get("r2") or {}
    six = plan.get("six_factors") or {}
    ref = plan.get("reference_entry") or {}
    cands = (((proj.get("uses") or {}).get("R1") or {}).get("pi_candidates")) or []
    structure = (("dominant_direction", plan.get("dominant_direction")), ("condition", plan.get("condition")),
                 ("h4_direction", six.get("2_higher_timeframe_direction")),
                 ("daily_structure", obs.get("daily_structure")),
                 ("h4_last_swing", json.dumps(plan.get("h4_last_swing"), sort_keys=True)),
                 ("structure_reference", json.dumps(inv.get("structure_reference"), sort_keys=True)))
    return ProspectiveMovement(
        identity=plan["id"], known_at=_t(plan["created_utc"]), direction=_DIR[plan["trade"]],
        opportunity=plan.get("opportunity"), expected_movement=plan.get("expected_movement"),
        origin_price=_d(ref.get("price")), origin_level=ref.get("level"),
        entry_zone=(_d(z.get("low")), _d(z.get("high")), z.get("class")),
        invalidation_close=_d(inv.get("zone_break_close")), structure_break_close=_d(inv.get("structure_break_close")),
        destination=_d((dest.get("primary") or {}).get("price")),
        intermediate=_d((dest.get("intermediate") or {}).get("price")),
        extended=_d((dest.get("extended") or {}).get("price")),
        turning_locations=tuple(Location(_d(x.get("price")), x.get("source") or "structural", x.get("rank"))
                                for x in dest.get("ranked", []) if _d(x.get("price"))),
        projection_candidates=tuple(Location(_d(x.get("price")), "projection: " + "+".join(x.get("families", [])),
                                             x.get("class")) for x in cands if _d(x.get("price"))),
        credibility=plan.get("reachability"), reward_to_invalidation=_d(obs.get("reward_to_invalidation")),
        tdst_reward_to_risk=_d(r2.get("reward_to_risk")) if r2.get("applied") else None,
        structure=structure, news=tuple(news), status=plan.get("status"))


def news_forecasts(time_directions) -> tuple:
    """news/calendar.py TimeDirection list -> NewsForecast tuple (copied, not interpreted)."""
    return tuple(NewsForecast(td.release_utc.astimezone(timezone.utc).isoformat(), td.direction, td.reason,
                              tuple((w.event, w.currency, w.direction, None if w.estimate is None else str(w.estimate),
                                     None if w.prev is None else str(w.prev)) for w in td.releases))
                 for td in time_directions)


def reward_to_risk(entry, stop, target) -> str | None:
    """The existing formula (planner/technical.py reward_to_risk): |target - entry| / |entry - stop|, to 0.1."""
    e, s, t = (_d(x) for x in (entry, stop, target))
    if None in (e, s, t):
        return None
    risk = abs(Decimal(e) - Decimal(s))
    if risk == 0:
        return None
    return str((abs(Decimal(t) - Decimal(e)) / risk).quantize(Decimal("0.1")))


# Why a strategy opportunity does or does not belong to an anticipated movement (owner, 20 December 2026, independent
# review item 1: "associating a strategy opportunity with an anticipated movement solely on matching direction is
# insufficient"). Pure ordering of the movement's own published levels at the idea's time: no distance, no tolerance.
BELONGS = "belongs"
NOT_YET_ACTIVE = "not yet active"
MOVEMENT_INVALIDATED = "movement invalidated"
DESTINATION_REACHED = "destination already reached"
BEYOND_INVALIDATION = "beyond invalidation"
BEYOND_DESTINATION = "entry beyond destination"
DIRECTION_ONLY = "direction only"
_INVALIDATED = ("INVALIDATED", "BROKEN")
_COMPLETED = ("COMPLETED",)


@dataclass(frozen=True)
class Attachment:
    """A strategy opportunity set against the anticipated movement(s) in its direction. Recorded only."""
    strategy: str
    at: str
    direction: str
    record: str                            # the movement examined (identity), or NO_ANTICIPATED_MOVEMENT
    membership: str                        # BELONGS, or why not (the reasons above, or NO_ANTICIPATED_MOVEMENT)
    entry: str | None
    stop: str | None
    target: str | None
    reward_to_risk: str | None             # the strategy's own entry, stop and target, existing formula
    record_destination: str | None
    record_invalidation: str | None
    rr_planned: str | None                 # the planner's own reward to invalidation at the plan (unchanged)
    rr_available: str | None               # forward: the idea's price to the destination against its price to the
    rr_state: str | None                   # invalidation (existing formula); "available", or why there is none
    stop_vs_invalidation: str | None       # where the strategy's own stop sits against the movement's invalidation
    target_vs_destination: str | None      # and its own target against the movement's destination (recorded only)
    news: tuple = ()
    # the PMA's reading (pma.evidence.PMA.assess, summarised) of the movement's scenario and of the strategy's own
    # scenario at this moment: recorded only, never an authorisation (trading/prospective_recording.py)
    record_pma: dict | None = None
    strategy_pma: dict | None = None


def _dd(x: Any) -> Decimal | None:
    v = _d(x)
    return None if v is None else Decimal(v)


def membership(r: "ProspectiveMovement | None", at: datetime, entry, progress: dict | None = None) -> str:
    """Whether an opportunity at `entry`, at time `at`, belongs to movement `r`: known and active (known_at <= at,
    not invalidated by its own lifecycle, destination not yet reached), and the entry on its path (from the entry zone's
    approach side up to, not including, the destination) and not beyond its invalidation. `progress`: the PMA's facts
    for this movement ({"destination_reached": bool}). Ordering of existing levels only."""
    if r is None:
        return NO_ANTICIPATED_MOVEMENT
    if r.known_at > at:
        return NOT_YET_ACTIVE
    p = progress or {}
    st = (r.status or "").upper()
    if st in _INVALIDATED or p.get("invalidated"):
        return MOVEMENT_INVALIDATED
    if st in _COMPLETED or p.get("destination_reached"):
        return DESTINATION_REACHED
    e = _dd(entry)
    if e is None:
        return DIRECTION_ONLY
    s = 1 if r.direction == "up" else -1
    inv, dest = _dd(r.invalidation_close), _dd(r.destination)
    lo, hi = _dd(r.entry_zone[0]) if r.entry_zone else None, _dd(r.entry_zone[1]) if r.entry_zone else None
    start = (lo if s > 0 else hi) if (lo is not None and hi is not None) else _dd(r.origin_price)
    if inv is not None and s * (e - inv) <= 0:
        return BEYOND_INVALIDATION
    if dest is not None and s * (e - dest) >= 0:
        return BEYOND_DESTINATION
    if start is None or s * (e - start) < 0:
        return DIRECTION_ONLY
    return BELONGS


def _side(own, level, sign: int, inside: str, at: str, beyond: str) -> str | None:
    a, b = _dd(own), _dd(level)
    if a is None or b is None:
        return None
    x = sign * (a - b)
    return at if x == 0 else inside if x > 0 else beyond


def attach(strategy: str, at: datetime, direction: str, entry, current: dict, stop=None, target=None,
           progress: dict | None = None) -> Attachment:
    """`current`: the planner's live records per direction at `at` ({"up": record, list of records or None, ...}),
    most recent first. The opportunity belongs to the first record in its own direction it is a member of; otherwise
    the most recent one in that direction is named with the reason it does not belong. `progress`: {identity: PMA facts}.
    R:R: planned = the planner's own; available = the existing formula from the idea's price forward, only while the
    movement is active, its destination not reached or passed and the price not beyond its invalidation."""
    d = _DIR.get(direction, direction)
    c = current.get(d)
    cands = [x for x in (c if isinstance(c, (list, tuple)) else [c]) if x is not None]
    r, why = None, NO_ANTICIPATED_MOVEMENT
    for x in cands:
        w = membership(x, at, entry, (progress or {}).get(x.identity))
        if r is None or w == BELONGS:
            r, why = x, w
        if w == BELONGS:
            break
    sign = 1 if d == "up" else -1
    if r is None:
        state, avail = None, None
    elif why == MOVEMENT_INVALIDATED:
        state, avail = "invalidated", None
    elif why in (DESTINATION_REACHED, BEYOND_DESTINATION):
        state, avail = "destination reached", None
    elif why == BEYOND_INVALIDATION:
        state, avail = "beyond invalidation", None
    elif why == NOT_YET_ACTIVE:
        state, avail = "not yet active", None
    else:
        avail = reward_to_risk(entry, r.invalidation_close, r.destination)
        state = "available" if avail is not None else "unknown"
    return Attachment(strategy, at.isoformat(), d, r.identity if r else NO_ANTICIPATED_MOVEMENT, why, _d(entry),
                      _d(stop), _d(target), reward_to_risk(entry, stop, target),
                      r.destination if r else None, r.invalidation_close if r else None,
                      r.reward_to_invalidation if r else None, avail, state,
                      _side(stop, r.invalidation_close, sign, "stop inside invalidation", "stop at invalidation",
                            "stop beyond invalidation") if r else None,
                      _side(target, r.destination, -sign, "target short of destination", "target at destination",
                            "target beyond destination") if r else None,
                      r.news if r else ())


def current_from_state(state: Any, news: tuple = ()) -> dict:
    """The planner's current record per direction ({"up": ProspectiveMovement or None, "down": ...}) from its published
    file (current.json, as the planner wrote it: `opportunities` holds only its live recommendations). Several live
    recommendations in one direction: the most recently created. Nothing published: both None. Read only."""
    out: dict = {"up": None, "down": None}
    opps = state.get("opportunities") if isinstance(state, dict) else None
    for o in opps if isinstance(opps, list) else []:
        if not isinstance(o, dict) or o.get("trade") not in _DIR or not o.get("id") or not o.get("created_utc"):
            continue
        d = _DIR[o["trade"]]
        if out[d] is None or _t(o["created_utc"]) > out[d].known_at:
            out[d] = from_plan(o, news)
    return out


def live_from_state(state: Any, news: tuple = ()) -> dict:
    """Every live record per direction from the planner's published file, most recently created first."""
    out: dict = {"up": [], "down": []}
    opps = state.get("opportunities") if isinstance(state, dict) else None
    for o in opps if isinstance(opps, list) else []:
        if isinstance(o, dict) and o.get("trade") in _DIR and o.get("id") and o.get("created_utc"):
            out[_DIR[o["trade"]]].append(from_plan(o, news))
    for k in out:
        out[k].sort(key=lambda r: r.known_at, reverse=True)
    return out


def recorded_fields(idea: dict, attachment: Attachment | None, switch_on: bool) -> dict:
    """The ONLY change to an idea/trade record: with the strategy's switch off it is returned unchanged (the same
    object); with it on, a copy with one added key "prospective". Admission, stop and take profit are never read or
    written here (architecture tests (c) and (d))."""
    if not switch_on or attachment is None:
        return idea
    out = dict(idea)
    out["prospective"] = asdict(attachment)
    return out
