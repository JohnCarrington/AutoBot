"""F7: the credibility of projection candidates, the shared rule behind R5 (projection zones) and R6 (destinations).

Owner, 16 December 2026: STP projection functional design 082760d (autobot_reports), decisions A-I. STP already judges a
zone by independent confluence (planner/zones.py classify: Major at major_min_families families including a daily or
weekly level, Moderate at moderate_min_families). F7 applies the same principle and the SAME approved numbers to the
projection techniques, with "at least one T1 source" in the place of the daily or weekly level. classify() itself is
untouched (the 60788ec section 3 exclusion stands): a projection candidate is classed on the same scale by this
parallel rule, so a projection zone is never automatically ranked below a structural one (owner, item 9).

Evidence tiers (completed research only; design F7 step 1):
  T1  1h Fibonacci extension of the S1 move (live recorder: median 5.8 pips on 13 swing ends, 57/72), and the
      reversal-extent q50 (frozen out-of-sample test, cf4cbe3; corrective plans only);
  T2  TDST, M15/H1, active (not closed through); the TD risk level of a perfected setup 9, M5-H1, intact;
  T3  the DeMark marker of R3 (a perfected setup 9 with the analyser's emerging trend against the prior move;
      development period only), only with STP_DEMARK_EVIDENCE on.
Grouping: sources within [levels] line_up_within_pips of the group's first member form one candidate; its families are
the distinct techniques (fibonacci, reversal_extent, tdst, td_risk, demark_turn); timeframes of one technique count once.
The equal leg is the Fibonacci F1.000 of the same anchor (S1), so it is never a separate family.
No numeric weighting, no probability of a turn (design: RESEARCH-NEEDED, not proposed).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from prices.model import plain

MAJOR, MODERATE, MINOR = "Major", "Moderate", "Minor"
T1, T2, T3 = "T1", "T2", "T3"
FIBONACCI, REVERSAL_EXTENT, TDST, TD_RISK, DEMARK_TURN = "fibonacci", "reversal_extent", "tdst", "td_risk", "demark_turn"
TIER = {FIBONACCI: T1, REVERSAL_EXTENT: T1, TDST: T2, TD_RISK: T2, DEMARK_TURN: T3}
CORRECTIVE_LABELS = ("corrective reversal", "countertrend reversal")
TF_WORDS = {"5m": "M5", "15m": "M15", "30m": "M30", "1h": "H1", "4h": "H4"}


def _d(x: Any) -> Decimal | None:
    return None if x is None else Decimal(str(x))


def _get(o: Any, k: str, default: Any = None) -> Any:
    if o is None:
        return default
    if isinstance(o, dict):
        return o.get(k, default)
    return getattr(o, k, default)


def _iso(t: Any) -> str | None:
    if t is None:
        return None
    if isinstance(t, datetime):
        return t.strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(t)


@dataclass(frozen=True)
class Source:
    price: Decimal
    technique: str
    timeframe: str
    name: str                       # stable while its anchor stands (FC-05 identity of a projection zone)
    origin_utc: datetime | None = None

    @property
    def tier(self) -> str:
        return TIER[self.technique]

    def as_dict(self) -> dict:
        return {"price": plain(self.price), "technique": self.technique, "tier": self.tier, "timeframe": self.timeframe,
                "name": self.name, "origin_utc": _iso(self.origin_utc)}


@dataclass
class Candidate:
    low: Decimal
    high: Decimal
    sources: list[Source]
    families: list[str]
    klass: str
    has_t1: bool
    structural_confluence: dict | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def reference(self) -> Source:
        """The most credible member: T1 first, then T2, then T3; then the lower price (as reference_level)."""
        return sorted(self.sources, key=lambda s: (s.tier, s.price))[0]

    def as_dict(self) -> dict:
        return {"low": plain(self.low), "high": plain(self.high), "class": self.klass, "families": self.families,
                "tiers": sorted({s.tier for s in self.sources}), "sources": [s.as_dict() for s in self.sources],
                "structural_confluence": self.structural_confluence}


def demark_marker(settings: Any, ps: Any, trade: str, analyser_state_at: Any, as_of: datetime) -> dict | None:
    """R3 (082760d; owner decision D: R3-1 and R3-4): the DeMark marker for a plan in direction `trade` ("BUY" or
    "SELL"). A setup 9 on the plan's side (a BUY: a buy setup, the exhaustion of a down move; a SELL: a sell setup),
    perfected at its completion (stage 2's E1P; a later perfection does not count), completed within
    [stp_projection] demark_recent_candles candles of its timeframe before `as_of`, on [stp_projection]
    demark_timeframes, while the analyser's state at that bar's close is "emerging trend" in the direction AGAINST the
    prior move (the stage 2 C1 cell: prior move from the 20-bar extension at the completion bar). The most recent
    qualifying setup wins. None when there is none."""
    cfg = settings.stp_projection
    side = "buy" if trade == "BUY" else "sell"
    minutes = {"5m": 5, "15m": 15, "30m": 30, "1h": 60}
    best = None
    for tf in cfg.demark_timeframes:
        st = _get(_get(ps, "td", {}) or {}, tf)
        s9 = _get(st, side)
        if not s9 or not _get(s9, "perfected_at_completion"):
            continue
        end = _get(s9, "completed_bar_end_utc")
        if end is None or end > as_of:
            continue
        if (as_of - end).total_seconds() > int(cfg.demark_recent_candles) * minutes[tf] * 60:
            continue
        prior = _get(s9, "prior_move")
        state = analyser_state_at(end) if analyser_state_at else None
        if not state or state.get("state") != "emerging trend" or prior not in ("up", "down"):
            continue
        if state.get("direction") == prior:              # emerging WITH the prior move: not the cell
            continue
        if best is None or end > best["completed_bar_end_utc_dt"]:
            best = {"timeframe": tf, "side": side, "completed_utc": _iso(_get(s9, "completed_utc")),
                    "completed_bar_end_utc": _iso(end), "completed_bar_end_utc_dt": end,
                    "risk": plain(_d(_get(s9, "risk"))) if _get(s9, "risk") is not None else None,
                    "risk_intact": _get(s9, "risk_intact"), "tdst": plain(_d(_get(s9, "tdst"))) if _get(s9, "tdst") is not None else None,
                    "prior_move": prior, "analyser": {"state": state.get("state"), "direction": state.get("direction")}}
    if best is not None:
        best.pop("completed_bar_end_utc_dt")
    return best


def sources(settings: Any, ps: Any, corrective: bool, marker: dict | None = None) -> list[Source]:
    """Every projection source available now (design F7 step 1). `corrective`: the plan is labelled corrective or
    countertrend reversal (the reversal-extent q50 is used only then). `marker`: the R3 DeMark marker, added as a T3
    source at its risk level (only passed with STP_DEMARK_EVIDENCE on)."""
    cfg = settings.stp_projection
    out: list[Source] = []
    move = _get(ps, "move_1h")
    anchor = _iso(_get(_get(move, "origin") or {}, "utc")) if move else None
    for key, price in (_get(ps, "fib_ahead") or []):
        out.append(Source(_d(price), FIBONACCI, "1h", f"1h Fibonacci {key[1:]} (S1 move from {anchor})",
                          _get(_get(move, "origin") or {}, "utc")))
    if corrective:
        for tf, ex in sorted((_get(ps, "extent") or {}).items()):
            if ex and _get(ex, "q50") is not None:
                out.append(Source(_d(_get(ex, "q50")), REVERSAL_EXTENT, tf,
                                  f"{TF_WORDS.get(tf, tf)} reversal extent q50 (from {_iso(_get(ex, 'from_utc'))})",
                                  _get(ex, "from_utc")))
    td = _get(ps, "td") or {}
    for tf in cfg.tdst_timeframes:
        act = _get(_get(td, tf), "tdst_active") or {}
        for side in ("buy", "sell"):
            p = _get(act, side)
            if p is not None:
                s9 = _get(_get(td, tf), side)
                out.append(Source(_d(p), TDST, tf, f"{TF_WORDS[tf]} TDST ({side} setup {_iso(_get(s9, 'completed_utc'))})",
                                  _get(s9, "completed_utc")))
    for tf in cfg.risk_level_timeframes:
        for side in ("buy", "sell"):
            s9 = _get(_get(td, tf), side)
            if s9 and _get(s9, "perfected") and _get(s9, "risk") is not None and _get(s9, "risk_intact"):
                out.append(Source(_d(_get(s9, "risk")), TD_RISK, tf,
                                  f"{TF_WORDS[tf]} TD risk level ({side} setup 9 {_iso(_get(s9, 'completed_utc'))})",
                                  _get(s9, "completed_utc")))
    if marker and marker.get("risk") is not None:
        out.append(Source(Decimal(marker["risk"]), DEMARK_TURN, marker["timeframe"],
                          f"{TF_WORDS[marker['timeframe']]} perfected setup 9 + emerging trend against the prior move "
                          f"({marker['completed_utc']})", None))
    return out


def classify_projection(settings: Any, families: set[str], has_t1: bool) -> str:
    """The projection class, mirroring planner/zones.py classify() with the same approved numbers."""
    p = settings.planner
    if len(families) >= p.major_min_families and has_t1:
        return MAJOR
    if len(families) >= p.moderate_min_families:
        return MODERATE
    return MINOR


def candidates(settings: Any, srcs: list[Source], ppp: Decimal) -> list[Candidate]:
    """Group the sources (design F7 step 2) and class each group (step 3), lowest first."""
    width = Decimal(settings.levels.line_up_within_pips) * ppp
    groups: list[list[Source]] = []
    for s in sorted(srcs, key=lambda s: (s.price, s.technique, s.timeframe, s.name)):
        if groups and s.price - groups[-1][0].price <= width:
            groups[-1].append(s)
        else:
            groups.append([s])
    out = []
    for g in groups:
        fams = {s.technique for s in g}
        t1 = any(s.tier == T1 for s in g)
        out.append(Candidate(g[0].price, g[-1].price, g, sorted(fams), classify_projection(settings, fams, t1), t1))
    return out


def near(a_low: Decimal, a_high: Decimal, b_low: Decimal, b_high: Decimal, width: Decimal) -> bool:
    """Two price spans overlap or lie within `width` of each other."""
    return a_low <= b_high + width and b_low <= a_high + width


def overlaps(a_low: Decimal, a_high: Decimal, b_low: Decimal, b_high: Decimal) -> bool:
    return a_low <= b_high and b_low <= a_high
