"""The PMA's continuous directional assessment (PMA_DIRECTIONAL_ASSESSMENT; owner, 21 December 2026: "PMA should provide
the continuous directional assessment for AutoBot ... founded on price-action structure ... Use the existing shared
market-structure and swing-recognition machinery"; "PMA's directional assessment must operate within Market
Intelligence's shared structural understanding, including the prevailing higher-timeframe trend"; proposal 60f9272
P1-P6 approved with: keep refusing when unresolved (D1), the 5-minute structure approved (D2), open-position readings
display only (D3), the common assessment published for all eight strategies (D4)).

A COMPOSITION, not an analyser: it calculates no swing, structure, level or number. It reads
  * PREVAILING (4-hour) and HOURLY context from Market Intelligence as published (analyser.context.MarketContext: the
    H4 layer's direction, condition and invalidation, planner/assess.py; the hourly layer's state, direction, trend and
    range box, structure_watch/classify.py), and
  * the IMMEDIATE movement (5-minute) from the ONE shared movement record (market_structure/htf.py FiveScaleObserver:
    the strict 3/3 HH/HL - LH/LL leg, its protected swing, observed extreme and phase; tick-level breach episodes
    resolved at the completed M5 close),
and names, per layer, which of the owner's categories applies BY THE EXISTING RULE that defines it (each reading carries
that rule): dominant trend continuation, temporary correction, resumption, consolidation, range rotation, exhaustion,
failed extension, structural break, genuine trend reversal, development of a new trend. Where no existing rule decides,
the layer is "unresolved" (no rule is invented: no approved M5 break, consolidation or exhaustion rule exists, so at 5
minutes those are reported as developments only).

THE MOVEMENT MATERIALISING is the immediate (5-minute) movement when its structure is CONFIRMED: an established strict
3/3 leg, its structure reading still in that direction, not invalidated, its protected swing not breached (no breach
episode open, unconfirmed or held), no failed-extension swing since. A tick or single-bar development (a breach of the
protected swing, a failed-extension swing) makes it DEVELOPING; a mixed or absent structure UNRESOLVED. Its relation to
the hourly and prevailing trend is stated beside it, never used to refuse: a 5-minute leg against the hourly trend is a
CORRECTION (not a reversal) while the higher structure is intact; a reversal is only what the higher layer's own rule
confirms.

verdict(direction): supported (the confirmed movement is in that direction), contradicted (confirmed in the opposite
direction), unresolved (developing or unresolved). Higher-timeframe direction never decides a verdict.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

SCHEMA = "pma_direction/1"
SUPPORTED, CONTRADICTED, UNRESOLVED = "supported", "contradicted", "unresolved"
CONFIRMED, DEVELOPING = "confirmed", "developing"

# the owner's categories (21 December 2026), named exactly
CONTINUATION = "dominant trend continuation"
CORRECTION = "temporary correction"
RESUMPTION = "resumption of the dominant trend"
CONSOLIDATION = "consolidation"
ROTATION = "range rotation"
EXHAUSTION = "exhaustion"
FAILED_EXTENSION = "failed extension"
BREAK = "structural break"
REVERSAL = "genuine trend reversal"
NEW_TREND = "development of a new trend"
UNRESOLVED_CAT = "unresolved"

# the shared 5-minute phases (market_structure/htf.py Phases): which say the leg is intact, which are developments
INTACT_PHASES = ("established", "restored", "opposite_established", "continuation", "correction", "reclaimed")
DEVELOPING_PHASES = ("failed_extension_swing", "breach_unconfirmed", "breach_held")

# Market Intelligence's 4-hour condition classes (planner/assess.py) -> category (the condition's own rule)
H4_CONDITION = {"CONTINUATION": CONTINUATION, "CORRECTION_ACTIVE": CORRECTION, "CORRECTION_LIKELY": EXHAUSTION,
                "EXHAUSTION": EXHAUSTION}
# the hourly classifier's states (structure_watch/classify.py)
EST_UP, EST_DOWN = "established up trend", "established down trend"
H_CORRECTION, H_REVERSAL, H_EMERGING, H_RANGING = ("temporary correction", "developing reversal", "emerging trend",
                                                    "ranging")
H4_DIRECTION = {"BULLISH": "up", "BEARISH": "down"}


def _dir(x: Any) -> str | None:
    return x if x in ("up", "down") else None


def prevailing(mi: Any) -> dict:
    """The 4-hour layer as Market Intelligence publishes it (analyser.context.H4Layer). Context only."""
    h4 = getattr(mi, "h4", None)
    if h4 is None:
        return {"direction": None, "category": UNRESOLVED_CAT, "rule": "no Market Intelligence 4-hour layer"}
    d = H4_DIRECTION.get(h4.direction)
    cat = H4_CONDITION.get(h4.condition, UNRESOLVED_CAT) if d else UNRESOLVED_CAT
    return {"direction": d, "mi_direction": h4.direction, "condition": h4.condition, "category": cat,
            "invalidation": None if h4.invalidation is None else str(h4.invalidation),
            "rule": f"Market Intelligence 4-hour layer: direction {h4.direction}, condition {h4.condition} "
                    "(planner/assess.py)"}


def hourly(mi: Any, prev: dict) -> dict:
    """The hourly layer as Market Intelligence publishes it (analyser.context.HourlyLayer: the hourly classifier), its
    category by the classifier's own state, and its relation to the prevailing 4-hour direction. A trend against the
    prevailing direction while the 4-hour structure stands (its condition a correction, or no break) is a CORRECTION of
    it, not a reversal."""
    h = getattr(mi, "hourly", None)
    if h is None:
        return {"direction": None, "category": UNRESOLVED_CAT, "rule": "no Market Intelligence hourly layer"}
    d, pd = _dir(h.direction), prev.get("direction")
    rel = None if d is None or pd is None else ("with" if d == pd else "against")
    st = h.state
    if st in (EST_UP, EST_DOWN):
        cat = CONTINUATION if rel != "against" else CORRECTION
    elif st == H_CORRECTION:
        cat = CORRECTION
    elif st == H_REVERSAL:
        cat = BREAK                     # the hourly invalidation (the hourly layer's own break); not yet a reversal
    elif st == H_EMERGING:
        cat = NEW_TREND
    elif st == H_RANGING:
        cat = CONSOLIDATION if h.consolidation else ROTATION
    else:
        cat = UNRESOLVED_CAT
    out = {"state": st, "direction": d, "trend": _dir(h.trend), "relation_to_prevailing": rel, "category": cat,
           "rule": f"Market Context hourly classifier state '{st}' (structure_watch/classify.py)"}
    if st == H_RANGING:
        out["range"] = {"lower": None if h.lower is None else str(h.lower),
                        "upper": None if h.upper is None else str(h.upper)}
    return out


def immediate(ob: Any) -> dict:
    """The 5-minute movement from the shared movement record (market_structure.htf.FiveScaleObserver): its leg, structure
    reading, phase and protected swing; CONFIRMED, DEVELOPING or UNRESOLVED (module notes). Reads only."""
    f = ob.ctx.frames["5m"]
    leg, ph = f.leg, ob.phases.now("5m")
    reading = f.structure.direction if f.structure is not None else "unknown"
    base = {"phase": ph, "reading": reading, "price": None if f.last_price is None else str(f.last_price),
            "price_at": None if f.last_observed is None else f.last_observed.isoformat()}
    if leg is None or leg.invalidated:
        return base | {"direction": None, "confirmation": UNRESOLVED, "why": "no established 5-minute leg"}
    base |= {"leg": leg.direction, "protected": str(leg.protected.price),
             "observed_extreme": None if leg.extreme is None else str(leg.extreme),
             "established": leg.established.isoformat()}
    if f.quality == "gap":
        return base | {"direction": None, "confirmation": UNRESOLVED, "why": "a price gap"}
    if leg.breach or ph in DEVELOPING_PHASES:
        why = ("a failed-extension swing" if ph == "failed_extension_swing" else
               "price beyond the protected swing (breach episode open)")
        return base | {"direction": None, "confirmation": DEVELOPING, "developing_against": leg.direction,
                       "why": f"{why}; no confirmed structure yet"}
    if reading != leg.direction:
        return base | {"direction": None, "confirmation": UNRESOLVED,
                       "why": f"the 5-minute structure reads {reading} (the {leg.direction} leg not confirmed now)"}
    if ph not in INTACT_PHASES:
        return base | {"direction": None, "confirmation": UNRESOLVED, "why": f"phase {ph}"}
    return base | {"direction": leg.direction, "confirmation": CONFIRMED,
                   "why": f"strict 3/3 {'HH/HL' if leg.direction == 'up' else 'LH/LL'} leg intact, protected swing "
                          f"{leg.protected.price} held"}


def immediate_category(imm: dict, hr: dict) -> str:
    """The immediate movement's category relative to the hourly movement (no new rule: the shared phase and the hourly
    classifier's direction)."""
    c = imm.get("confirmation")
    if c == DEVELOPING:
        return FAILED_EXTENSION if imm.get("phase") == "failed_extension_swing" else BREAK
    if c != CONFIRMED:
        return UNRESOLVED_CAT
    d, hd = imm["direction"], hr.get("direction")
    if hr.get("state") == H_RANGING:
        return ROTATION
    if hd is None:
        return CONTINUATION
    if d == hd:
        return RESUMPTION if imm.get("phase") in ("opposite_established", "restored") else CONTINUATION
    return CORRECTION


def reading(ob: Any, mi: Any, at: datetime | None) -> dict:
    """The whole assessment at `at`: prevailing, hourly, immediate, the movement materialising and its relations."""
    prev = prevailing(mi)
    hr = hourly(mi, prev)
    imm = immediate(ob)
    imm["category"] = immediate_category(imm, hr)
    d = imm.get("direction")
    mat = {"direction": d, "confirmation": imm["confirmation"],
           "relation_to_hourly": None if d is None or hr.get("direction") is None else
           ("with" if d == hr["direction"] else "against"),
           "relation_to_prevailing": None if d is None or prev.get("direction") is None else
           ("with" if d == prev["direction"] else "against")}
    return {"schema": SCHEMA, "at": None if at is None else at.isoformat(), "materialising": mat,
            "prevailing": prev, "hourly": hr, "immediate": imm,
            "context_as_of": None if mi is None else getattr(mi, "as_of", None) and mi.as_of.isoformat()}


def verdict(r: dict | None, direction: str) -> dict:
    """A movement in `direction` ("buy"/"sell" or "up"/"down") read against the assessment: supported, contradicted or
    unresolved, with why. Higher-timeframe direction never decides it."""
    want = {"buy": "up", "sell": "down"}.get(direction, direction)
    if not r:
        return {"outcome": UNRESOLVED, "why": "no PMA directional assessment"}
    m, imm = r["materialising"], r["immediate"]
    if m["confirmation"] != CONFIRMED or m["direction"] is None:
        return {"outcome": UNRESOLVED, "why": f"5-minute movement {m['confirmation']}: {imm.get('why')}",
                "category": imm.get("category")}
    ok = m["direction"] == want
    return {"outcome": SUPPORTED if ok else CONTRADICTED,
            "why": f"the confirmed 5-minute movement is {m['direction']} ({imm.get('category')}; {imm.get('why')})",
            "category": imm.get("category")}
