"""The STP projection uses inside the planner (owner, 16 December 2026: STP projection functional design 082760d,
decisions A-I; P6-D3 amended for C3 only). Called from planner/assess.py; every function here is used only while its
switch is on, and with every switch off nothing here runs and the plan is byte-identical.

  R1 STP_PROJECTED_INTERMEDIATE   the projected-intermediate candidates between the entry zone and the primary
                                  (published; the trade picks its PI from them at entry: strategies/stp_structural)
  R2 STP_TDST_STOP                the trade's invalidation beyond an active M15/H1 TDST, with controls C1-C3 (C4-b,
                                  constant money risk, is applied by the order sender)
  R3 STP_DEMARK_EVIDENCE          the DeMark marker as a T3 projection source (R3-1); STP_DEMARK_RISK_EXIT (R3-4) uses
                                  the marker's risk level after entry. STP_DEMARK_CORRECTIVE_AUTHORISATION (R3-2) and
                                  STP_DEMARK_TURN_CONFIRMATION (R3-3) only RECORD their evidence: the Q2-C/Q2-D gates
                                  they would feed are not approved or built (owner: off unless authorised through Q2)
  R5 STP_PROJECTION_ZONES         projection zones (Moderate/Major projection class) ranked with structural zones
  R6 STP_PROJECTED_DESTINATIONS   the most credible primary/extended destination (R4 folded in: the reversal-extent
                                  q50 is a T1 source for corrective plans)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from planner.projection import credibility as cred
from planner.zones import CLASS_RANK, MAJOR, MODERATE, MapLevel, Zone, count_tests
from prices.model import plain

SWITCHES = ("stp_projected_intermediate", "stp_tdst_stop", "stp_demark_evidence", "stp_demark_risk_exit",
            "stp_demark_corrective_authorisation", "stp_demark_turn_confirmation", "stp_projection_zones",
            "stp_projected_destinations")
USES = {"R1": "stp_projected_intermediate", "R2": "stp_tdst_stop", "R3-1": "stp_demark_evidence",
        "R3-2": "stp_demark_corrective_authorisation", "R3-3": "stp_demark_turn_confirmation",
        "R3-4": "stp_demark_risk_exit", "R5": "stp_projection_zones", "R6": "stp_projected_destinations"}


def on(settings: Any, name: str) -> bool:
    return bool(getattr(getattr(settings, "switches", None), name, False))


def any_on(settings: Any) -> bool:
    return any(on(settings, n) for n in SWITCHES)


@dataclass
class Context:
    """What the projection gives one plan (direction `bear`)."""
    state: Any
    bear: bool
    corrective: bool
    marker: dict | None
    candidates: list[cred.Candidate]
    uses: dict = field(default_factory=dict)
    r2: dict | None = None
    evidence: dict = field(default_factory=dict)
    s2: list | None = None


def prepare(settings: Any, state: Any, bear: bool, opportunity: str | None, analyser_state_at: Any,
            as_of: datetime, ppp: Decimal) -> Context:
    corrective = opportunity in cred.CORRECTIVE_LABELS
    marker = None
    if state is not None and (on(settings, "stp_demark_evidence") or on(settings, "stp_demark_risk_exit")
                              or on(settings, "stp_demark_corrective_authorisation")
                              or on(settings, "stp_demark_turn_confirmation")):
        marker = cred.demark_marker(settings, state, "SELL" if bear else "BUY", analyser_state_at, as_of)
    srcs = cred.sources(settings, state, corrective,
                        marker if on(settings, "stp_demark_evidence") else None) if state is not None else []
    ctx = Context(state, bear, corrective, marker, cred.candidates(settings, srcs, ppp))
    for use, sw in USES.items():
        ctx.uses[use] = {"on": on(settings, sw), "applied": False}
    return ctx


def _width(settings: Any, ppp: Decimal) -> Decimal:
    return Decimal(settings.levels.line_up_within_pips) * ppp


def mark_confluence(settings: Any, ctx: Context, zs: list[Zone], ppp: Decimal) -> None:
    """Record, on each candidate, the structural zone it overlaps or lies within line_up_within_pips of (F7-c0: each
    keeps its own class; recorded only)."""
    w = _width(settings, ppp)
    for c in ctx.candidates:
        near = [z for z in zs if cred.near(c.low, c.high, z.low, z.high, w)]
        if near:
            z = min(near, key=lambda z: min(abs(z.low - c.low), abs(z.high - c.high)))
            c.structural_confluence = {"low": plain(z.low), "high": plain(z.high), "class": z.klass,
                                       "overlaps": cred.overlaps(c.low, c.high, z.low, z.high)}


def _level(s: cred.Source) -> MapLevel:
    return MapLevel(s.price, s.name, "projection: " + s.technique, s.timeframe, "projection", s.origin_utc, False, True,
                    note=f"{s.tier} projection source")


def projection_zones(settings: Any, ctx: Context, zs: list[Zone], hourly: Any, ppp: Decimal) -> list[Zone]:
    """R5 (owner decisions E, F: F7-c0, one shared ranking): every candidate of Moderate or Major projection class that
    does not overlap a structural zone becomes a projection zone, its class the projection class (same scale), at least
    [planner] min_executable_zone_pips wide (OD-Z3's width, symmetric about its centre). A candidate that overlaps a
    structural zone marks that zone as a projected turning location instead (the zone keeps its class)."""
    out = []
    min_w = Decimal(settings.planner.min_executable_zone_pips) * ppp
    for c in ctx.candidates:
        if c.klass not in (MAJOR, MODERATE):
            continue
        hit = [z for z in zs if cred.overlaps(c.low, c.high, z.low, z.high)]
        if hit:
            for z in hit:
                marks = (z.projection or {}).get("projected_turn", [])
                z.projection = {"projected_turn": marks + [c.as_dict()]}
            continue
        low, high = c.low, c.high
        if high - low < min_w:
            mid = (low + high) / 2
            low, high = mid - min_w / 2, mid + min_w / 2
            q = Decimal("0.1")
            low, high = low.quantize(q), high.quantize(q)
        members = [_level(s) for s in c.sources]
        z = Zone(low, high, members, sorted("projection: " + f for f in c.families), c.klass, False,
                 source="projection", projection=c.as_dict())
        z.reference = _level(c.reference)
        origins = [s.origin_utc for s in c.sources if s.origin_utc is not None]
        z.tests = count_tests(settings, z, hourly, min(origins) if origins else None)
        out.append(z)
    if out:
        ctx.uses["R5"]["applied"] = True
        ctx.uses["R5"]["zones"] = [{"low": plain(z.low), "high": plain(z.high), "class": z.klass} for z in out]
    return out


# ---- R6 ---------------------------------------------------------------------------------------------------------------

RANK_WORDS = {0: "confluent Major", 1: "Major", 2: "Moderate"}


@dataclass
class Dest:
    low: Decimal
    high: Decimal
    klass: str
    source: str                     # "structural" or "projection"
    zone: Zone | None = None
    candidate: cred.Candidate | None = None
    rank: int = 3
    beyond_q90: bool = False

    def edge(self, bear: bool) -> Decimal:
        return self.high if bear else self.low

    def as_dict(self, bear: bool) -> dict:
        d = {"price": plain(self.edge(bear)), "source": self.source, "rank": RANK_WORDS.get(self.rank, "Minor"),
             "beyond_reversal_q90": self.beyond_q90}
        if self.zone is not None:
            d["zone"] = {"low": plain(self.zone.low), "high": plain(self.zone.high), "class": self.zone.klass,
                         "families": self.zone.families}
        else:
            d["zone"] = self.candidate.as_dict()
        return d


def _q90(ctx: Context) -> Decimal | None:
    """The reversal-extent q90 of the current move (1h model; else 4h): corrective plans only."""
    if not ctx.corrective or ctx.state is None:
        return None
    ex = cred._get(ctx.state, "extent") or {}
    for tf in ("1h", "4h"):
        e = ex.get(tf) if isinstance(ex, dict) else None
        if e and cred._get(e, "q90") is not None:
            return Decimal(str(cred._get(e, "q90")))
    return None


def destinations(settings: Any, ctx: Context, entry: Zone, dests: list[Zone], ppp: Decimal) -> tuple[Dest | None, Dest | None, list[Dest]]:
    """R6 (owner, item 10; design section 2 R6): the most credible primary and extended destinations.
    Candidates beyond the entry zone in the trade's direction: the structural zones (`dests`, nearest first) and the
    projection candidates (F7) of Moderate or Major class that overlap no structural zone (one that overlaps marks
    that zone). Rank: (0) confluent Major: a structural Major with a projection candidate of Moderate or above within
    line_up_within_pips, or a projection Major within that of a structural zone of Moderate or above; (1) Major of
    either source; (2) Moderate of either source. Corrective plans only (owner's R6 clarification, 16 December 2026:
    "destinations within the reversal-extent model's q90 range take precedence over destinations outside that range.
    Within the reachable group, retain the approved credibility ranking and existing distance tie-break. More distant
    destinations remain published as potential extended destinations ... must not be applied to established trend
    continuation recommendations"): candidates inside q90 come before every candidate beyond it, and beyond-q90
    candidates stay published and may be the extended destination. Primary: the best (corrective: inside q90 first;
    then rank; then the nearer: D-18's tie-break), and it must be Major-equivalent (rank 0 or 1: "no Major, no recommendation" kept in
    that form); extended: the best Major-equivalent beyond the primary (D-19's "next Major"). Returns (primary,
    extended, every ranked candidate)."""
    bear = ctx.bear
    w = _width(settings, ppp)
    beyond = (lambda lo, hi: hi < entry.low) if bear else (lambda lo, hi: lo > entry.high)
    proj = [c for c in ctx.candidates if c.klass in (MAJOR, MODERATE) and beyond(c.low, c.high)]
    out: list[Dest] = []
    for z in dests:
        d = Dest(z.low, z.high, z.klass, "structural", zone=z)
        conf = any(cred.near(c.low, c.high, z.low, z.high, w) for c in proj)
        d.rank = 0 if (z.klass == MAJOR and conf) else {MAJOR: 1, MODERATE: 2}.get(z.klass, 3)
        out.append(d)
    for c in proj:
        if any(cred.overlaps(c.low, c.high, z.low, z.high) for z in dests):
            continue
        d = Dest(c.low, c.high, c.klass, "projection", candidate=c)
        conf = any(cred.near(c.low, c.high, z.low, z.high, w) and CLASS_RANK[z.klass] >= CLASS_RANK[MODERATE]
                   for z in dests)
        d.rank = 0 if (c.klass == MAJOR and conf) else {MAJOR: 1, MODERATE: 2}[c.klass]
        out.append(d)
    q90 = _q90(ctx)
    for d in out:
        if q90 is not None:
            d.beyond_q90 = (d.edge(bear) < q90) if bear else (d.edge(bear) > q90)
    dist = lambda d: (entry.low - d.edge(bear)) if bear else (d.edge(bear) - entry.high)   # noqa: E731
    ranked = sorted([d for d in out if d.rank <= 2], key=lambda d: (bool(d.beyond_q90), d.rank, dist(d)))
    majors = [d for d in ranked if d.rank <= 1]
    primary = majors[0] if majors else None
    extended = None
    if primary is not None:
        further = [d for d in majors if dist(d) > dist(primary) and d is not primary]
        extended = further[0] if further else None
    return primary, extended, ranked


# ---- R1 ---------------------------------------------------------------------------------------------------------------

def pi_candidates(ctx: Context, entry: Zone, primary_edge: Decimal) -> list[dict]:
    """R1: the projection candidates between the entry zone and the primary destination that may serve as the projected
    intermediate (design: Moderate or above, or a single T1 source), nearest first, at their near edge. The trade
    picks its PI from these at entry (its fill and stop buffer decide which are far enough)."""
    bear = ctx.bear
    out = []
    for c in ctx.candidates:
        if not (c.klass in (MAJOR, MODERATE) or c.has_t1):
            continue
        edge = c.high if bear else c.low
        if (bear and entry.low > edge > primary_edge) or (not bear and entry.high < edge < primary_edge):
            out.append({"price": plain(edge), "class": c.klass, "families": c.families,
                        "tiers": sorted({s.tier for s in c.sources})})
    out.sort(key=lambda d: -Decimal(d["price"]) if bear else Decimal(d["price"]))
    return out


# ---- R2 ---------------------------------------------------------------------------------------------------------------

def r2(settings: Any, ctx: Context, zone_break: Decimal, struct_break: Decimal, ref: Decimal, primary_edge: Decimal,
       beyond: Decimal) -> dict:
    """R2-b with controls C1-C3 (owner decision B). The trade's invalidation moves beyond the NEAREST active TDST
    (M15/H1, [stp_projection] tdst_timeframes; C2: active = not closed through since its setup, td.py's own rule) on
    the trade's adverse side that lies strictly between the zone break and the plan's 4-hour structure break (C1, the
    thesis's own outer limit). The trade's hourly-close test moves to that TDST plus break_beyond_pips (D-20 form) and
    the broker stop to that plus STP's stop buffer (applied at entry). C3: the distance from the entry-zone reference
    to the primary destination must be at least [stp_projection] tdst_min_reward_to_risk times the new risk (from the
    reference to the new close test). Not applied: the reason is recorded. The published invalidation is unchanged."""
    bear = ctx.bear
    td = cred._get(ctx.state, "td") or {}
    found = []
    for tf in settings.stp_projection.tdst_timeframes:
        act = cred._get(cred._get(td, tf), "tdst_active") or {}
        for side in ("buy", "sell"):
            p = cred._get(act, side)
            if p is None:
                continue
            p = Decimal(str(p))
            adverse = p > zone_break if bear else p < zone_break
            if adverse:
                found.append((p, tf, side))
    if not found:
        return {"applied": False, "reason": "no active M15/H1 TDST beyond the zone break"}
    found.sort(key=lambda x: (x[0] if bear else -x[0]))
    inside = [f for f in found if (f[0] < struct_break if bear else f[0] > struct_break)]
    if not inside:
        p, tf, side = found[0]
        return {"applied": False, "tdst": plain(p), "timeframe": tf,
                "reason": f"C1: the TDST {plain(p)} is at or beyond the 4-hour structure break {plain(struct_break)}"}
    p, tf, side = inside[0]
    trade_break = p + beyond if bear else p - beyond
    risk = abs(trade_break - ref)
    reward = abs(ref - primary_edge)
    need = Decimal(str(settings.stp_projection.tdst_min_reward_to_risk))
    if risk <= 0 or reward < need * risk:
        return {"applied": False, "tdst": plain(p), "timeframe": tf,
                "reason": (f"C3: reward {plain(reward)} is less than {plain(need)} x the risk {plain(risk)} with the "
                           f"invalidation beyond the TDST")}
    return {"applied": True, "tdst": plain(p), "timeframe": tf, "setup_side": side,
            "trade_zone_break_close": plain(trade_break), "published_zone_break_close": plain(zone_break),
            "reward_to_risk": plain((reward / risk).quantize(Decimal("0.01")))}


# ---- R3-2 / R3-3 (record only) ----------------------------------------------------------------------------------------

def authorisation_evidence(settings: Any, ctx: Context, entry: Zone, relation_to_h4: str | None) -> dict:
    """R3-2 / R3-3 (owner decision D: built, OFF unless authorised through Q2). What the DeMark evidence would
    contribute to a Q2-C or Q2-D gate. Recorded only: no gate consumes it (Q2-C/Q2-D are not approved or built)."""
    out = {}
    if on(settings, "stp_demark_corrective_authorisation"):
        out["q2c_corrective_evidence"] = {"counter_h4": relation_to_h4 == "against", "demark_marker": ctx.marker is not None}
    if on(settings, "stp_demark_turn_confirmation"):
        m = ctx.marker
        at_zone = False
        if m is not None and m["timeframe"] in ("15m", "30m") and m.get("risk") is not None:
            r = Decimal(m["risk"])
            at_zone = (r >= entry.low) if ctx.bear else (r <= entry.high)
        out["q2d_turn_confirmation"] = {"demark_9_at_or_inside_zone": at_zone}
    return out


# ---- the record block (F4) ---------------------------------------------------------------------------------------------

def _plain(x: Any) -> Any:
    if isinstance(x, Decimal):
        return plain(x)
    if isinstance(x, datetime):
        return x.strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return x


def block(ctx: Context) -> dict:
    st = ctx.state
    d = st.as_dict() if hasattr(st, "as_dict") else (st or {})
    out = {"basis": "S1", "available": st is not None, "move_1h": _plain(d.get("move_1h")), "move_1h_s2": ctx.s2, "fib_ext": _plain(d.get("fib")),
           "fib_ahead": _plain(d.get("fib_ahead")), "reversal_extent": _plain(d.get("extent")), "td": _plain(d.get("td")),
           "corrective": ctx.corrective, "demark_marker": ctx.marker,
           "candidates": [c.as_dict() for c in ctx.candidates], "uses": ctx.uses}
    if ctx.r2 is not None:
        out["r2"] = ctx.r2
    if ctx.evidence:
        out["authorisation_evidence"] = ctx.evidence
    return out
