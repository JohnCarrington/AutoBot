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
protected swing, a failed-extension swing) makes it DEVELOPING; a mixed or absent structure UNRESOLVED. It is then
INTERPRETED WITHIN the hourly and 4-hour structure (in_context): range rotation toward the opposite edge inside an hourly
range (price beyond the range while the hourly layer still reads ranging: a breakout not yet confirmed, DEVELOPING);
continuation, resumption or a temporary correction of the hourly trend (a 5-minute leg against it is a correction, never
a reversal: a reversal is only what the higher layer's own rule confirms); the structural break or a new trend where the
hourly classifier says so. Higher-timeframe direction never refuses a direction.

verdict(direction): supported (the confirmed movement is in that direction), contradicted (confirmed in the opposite
direction), unresolved (developing or unresolved). Higher-timeframe direction never decides a verdict.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

SCHEMA = "pma_direction/2"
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


def _dec(x: Any) -> Any:
    try:
        return None if x is None else Decimal(str(x))
    except Exception:                                   # noqa: BLE001
        return None


def _range_box(mi: Any, hr: dict) -> dict | None:
    """The hourly range while the hourly classifier reads ranging (its box), with Market Intelligence's latest edge
    test or rejection (RB-1, the regime layer) when the regime is that range. None outside a range."""
    if hr.get("state") != H_RANGING:
        return None
    rg = hr.get("range") or {}
    lo, hi = _dec(rg.get("lower")), _dec(rg.get("upper"))
    reg = getattr(mi, "regime", None)
    if (lo is None or hi is None) and reg is not None and getattr(reg, "regime", None) == "RANGING":
        lo, hi = reg.range_low, reg.range_high
    if lo is None or hi is None:
        return None
    edge = None
    if reg is not None and getattr(reg, "regime", None) == "RANGING" and getattr(reg, "last_edge", None) is not None:
        e = reg.last_edge
        edge = {"edge": e.edge, "kind": e.kind, "test": e.test, "extreme": str(e.extreme),
                "time_utc": e.time_utc.isoformat()}
    return {"lower": lo, "upper": hi, "last_edge": edge}


def _reached(edge: dict | None, direction: str | None) -> bool:
    """R1: a rotation in `direction` has reached its destination edge when Market Intelligence's LATEST edge event
    (RB-1, the regime layer: testing or rejected) is at that edge: the range's most recent interaction is with the
    destination, and the other edge has not been reached since. Market Intelligence's own events; no distance."""
    want = "top" if direction in ("up", "buy") else "bottom" if direction in ("down", "sell") else None
    return edge is not None and want is not None and edge.get("edge") == want


def range_destination(mi: Any, direction: str, price: Any, ppp: Any = None) -> dict | None:
    """R1/R2/M1 (owner, 22 December 2026: "Build the rotation destination display and record release"; display and
    record only: nothing reads it to admit, refuse, size or exit). Inside the hourly range Market Intelligence
    recognises (_range_box), a movement in `direction` ("buy"/"up" or "sell"/"down") rotates toward the opposite edge:
    that edge is its destination; the room is the distance from `price` to it (pips when `ppp` is given); "reached"
    when Market Intelligence's latest edge event is at that edge (_reached). None outside a recognised range."""
    if mi is None:
        return None
    box = _range_box(mi, hourly(mi, prevailing(mi)))
    p = _dec(price)
    if p is None:
        p = _dec(getattr(mi, "price", None))
    if box is None or p is None:
        return None
    up = direction in ("up", "buy")
    lo, hi, edge = box["lower"], box["upper"], box["last_edge"]
    side, dest = ("top", hi) if up else ("bottom", lo)
    out = {"range": {"lower": str(lo), "upper": str(hi)}, "destination_edge": side, "destination": str(dest),
           "last_edge": edge}
    if p > hi or p < lo:
        return out | {"beyond": "top" if p > hi else "bottom", "room_pips": None, "reached": None,
                      "why": f"price {p} beyond the hourly range while the hourly classifier still reads ranging"}
    room = (dest - p) if up else (p - dest)
    unit = _dec(ppp)
    reached = _reached(edge, direction)
    return out | {"room_pips": None if not unit else str((room / unit).quantize(Decimal("0.1"))),
                  "room_price_distance": str(room), "room_pips_exact": None if not unit else str(room / unit),
                  "reached": reached,
                  "why": f"rotation {'up' if up else 'down'} toward the range {side} {dest}"
                         + (f"; the {side} is already reached (latest edge event {edge['kind']}, test {edge['test']}, "
                            f"{edge['time_utc'][11:16]} UTC)" if reached else "")}


def range_event(box: dict | None) -> str | None:
    """Item 2 (owner, 22 December 2026): what is happening at the range's edges, from Market Intelligence's own latest
    edge event (no other classifier): testing an edge; rejection at an edge; a failed breakout back into the range (a
    rejection whose extreme went beyond the boundary). None: no edge event, or no range."""
    e = (box or {}).get("last_edge")
    if not e:
        return None
    if e["kind"] == "testing":
        return f"testing the {e['edge']} (test {e['test']})"
    x = _dec(e.get("extreme"))
    beyond = x is not None and ((x > box["upper"]) if e["edge"] == "top" else (x < box["lower"]))
    if beyond:
        return f"failed breakout {'above the top' if e['edge'] == 'top' else 'below the bottom'}, back in the range"
    return f"rejection at the {e['edge']} (test {e['test']})"


def in_context(imm: dict, hr: dict, prev: dict, mi: Any) -> dict:
    """THE MOVEMENT MATERIALISING, interpreted within Market Intelligence's structure (owner, 21 December 2026: "PMA
    interprets movements within the prevailing H4/H1 structural context, rather than simply publishing that context
    alongside an independent directional assessment"). The 5-minute structure says WHETHER a movement is confirmed;
    the hourly and 4-hour structure say WHAT that movement is (proposal 60f9272 section 2, existing rules only):

      * hourly RANGING: a confirmed 5-minute leg inside the box is RANGE ROTATION toward the opposite edge (its
        destination); after a rejection at an edge (RB-1) it is the rotation away from that edge. Price beyond the box
        while the hourly classifier still reads ranging is an edge test or a breakout NOT CONFIRMED (the hourly
        layer's breakout rule decides it; there is no 5-minute break rule): DEVELOPING, not a materialising movement.
      * hourly trend (established, temporary correction): a leg with the hourly dominant direction is CONTINUATION,
        or RESUMPTION when it re-establishes after a correction; a leg against it is a TEMPORARY CORRECTION of it
        (never a reversal: a reversal is only what the hourly or 4-hour layer's own rule confirms).
      * hourly developing reversal: a leg in its direction is the STRUCTURAL BREAK developing (not yet a reversal);
        against it, the hourly dominant trend resuming.
      * hourly emerging trend: a leg with it is the DEVELOPMENT OF A NEW TREND; against it, a correction of it.
      * the 4-hour relation is stated ("within a 4-hour correction" when the hourly movement is against the 4-hour
        direction); it never changes the confirmation or the direction.
    Confirmation is CONFIRMED only for a confirmed 5-minute movement that the context does not leave unconfirmed (the
    range-edge case); the context never makes a movement confirmed that the 5-minute structure does not confirm."""
    c, d = imm.get("confirmation"), imm.get("direction")
    hd_dom = _dir(hr.get("trend")) or _dir(hr.get("direction"))
    pd = prev.get("direction")
    out = {"direction": None, "confirmation": c, "category": UNRESOLVED_CAT, "destination": None,
           "relation_to_hourly": None, "relation_to_prevailing": None}
    box = _range_box(mi, hr)
    if box is not None:
        out["range_event"] = range_event(box)
    if c == DEVELOPING:
        out["category"] = FAILED_EXTENSION if imm.get("phase") == "failed_extension_swing" else BREAK
        out["why"] = imm.get("why")
        return out
    if c != CONFIRMED:
        out["category"] = (CONSOLIDATION if hr.get("category") == CONSOLIDATION else
                           ROTATION if box is not None else UNRESOLVED_CAT)
        out["why"] = imm.get("why") + (" (inside the hourly range)" if box is not None else "")
        return out
    price = _dec(imm.get("price"))
    if price is None:                                   # no observed price on the frame: Market Intelligence's own
        price = _dec(getattr(mi, "price", None))        # (the close of the last finished 5-minute candle)
    if box is not None:
        lo, hi = box["lower"], box["upper"]
        edge = box["last_edge"]
        if price is not None and (price > hi or price < lo):
            side = "top" if price > hi else "bottom"
            out |= {"confirmation": DEVELOPING, "category": BREAK, "range": {"lower": str(lo), "upper": str(hi)},
                    "why": f"price {price} beyond the hourly range {side} ({hi if side == 'top' else lo}) while the "
                           "hourly classifier still reads ranging: an edge test or a breakout not yet confirmed by "
                           "the hourly layer"}
            return out
        dest = hi if d == "up" else lo
        away = edge is not None and edge["kind"] == "rejected" and edge["edge"] == ("bottom" if d == "up" else "top")
        reached = _reached(edge, d)
        out |= {"direction": d, "category": ROTATION, "destination": str(dest),
                "range": {"lower": str(lo), "upper": str(hi)},
                # R1 (owner, 22 December 2026; display only, no verdict reads it): the room left to the destination
                # and whether Market Intelligence's latest edge event is already at that edge
                "destination_room": None if price is None else str(abs(dest - price)),
                "destination_reached": reached,
                # the movement's origin (its protected swing) and how far it has come
                "origin": imm.get("protected"),
                "progress": None if price is None or _dec(imm.get("protected")) is None
                else str(abs(price - _dec(imm.get("protected")))),
                "why": f"{imm.get('why')}; range rotation {d} toward the range {'top' if d == 'up' else 'bottom'} "
                       f"{dest}" + (f", away from the {edge['edge']} after its rejection (test {edge['test']})"
                                    if away else "")
                       + (f"; the range {edge['edge']} is already reached (Market Intelligence's latest edge event: "
                          f"{edge['kind']}, test {edge['test']}, {edge['time_utc'][11:16]} UTC)" if reached else "")}
    else:
        st = hr.get("state")
        with_h = hd_dom is not None and d == hd_dom
        if hd_dom is None:
            cat = UNRESOLVED_CAT
        elif st == H_REVERSAL:
            cat = BREAK if d == _dir(hr.get("direction")) else RESUMPTION
        elif st == H_EMERGING:
            cat = NEW_TREND if with_h else CORRECTION
        elif with_h:
            cat = RESUMPTION if imm.get("phase") in ("opposite_established", "restored") or st == H_CORRECTION \
                else CONTINUATION
        else:
            cat = CORRECTION
        out |= {"direction": d, "category": cat,
                "why": f"{imm.get('why')}; {cat} within the hourly '{st}'"}
    if hd_dom is not None:
        out["relation_to_hourly"] = "with" if d == hd_dom else "against"
    if pd is not None:
        out["relation_to_prevailing"] = "with" if d == pd else "against"
        if hr.get("relation_to_prevailing") == "against":
            out["why"] += f"; within a 4-hour {prev.get('category')} of the {pd} trend"
    return out


def journey(mi: Any) -> dict | None:
    """Market Intelligence's active journey, for display (P4: arrival at a destination is arrival, not a reversal)."""
    j = getattr(mi, "journey", None)
    if j is None:
        return None
    dest = getattr(j, "destination", None)
    return {"direction": j.direction, "status": j.status, "at_destination": j.at_destination,
            "destination_tests": j.destination_tests,
            "destination": None if dest is None else getattr(dest, "text", lambda: str(dest))(),
            "note": "arrival is recorded as arrival; a reversal needs a failed extension, a break and opposite "
                    "structure by their own rules"}


def reading(ob: Any, mi: Any, at: datetime | None) -> dict:
    """The whole assessment at `at`: the movement materialising interpreted within the hourly and 4-hour structure,
    with the layers it was read from."""
    prev = prevailing(mi)
    hr = hourly(mi, prev)
    imm = immediate(ob)
    mat = in_context(imm, hr, prev, mi)
    imm["category"] = mat["category"]
    return {"schema": SCHEMA, "at": None if at is None else at.isoformat(), "materialising": mat,
            "prevailing": prev, "hourly": hr, "immediate": imm, "journey": journey(mi),
            "context_as_of": None if mi is None else getattr(mi, "as_of", None) and mi.as_of.isoformat()}


def verdict(r: dict | None, direction: str) -> dict:
    """A movement in `direction` ("buy"/"sell" or "up"/"down") read against the assessment: supported, contradicted or
    unresolved, with why. Higher-timeframe direction never decides it."""
    want = {"buy": "up", "sell": "down"}.get(direction, direction)
    if not r:
        return {"outcome": UNRESOLVED, "why": "no PMA directional assessment"}
    m = r["materialising"]
    if m["confirmation"] != CONFIRMED or m["direction"] is None:
        return {"outcome": UNRESOLVED, "why": f"movement {m['confirmation']}: {m.get('why')}",
                "category": m.get("category")}
    ok = m["direction"] == want
    return {"outcome": SUPPORTED if ok else CONTRADICTED,
            "why": f"the confirmed movement is {m['direction']}: {m.get('why')}", "category": m.get("category")}
