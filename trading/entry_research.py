"""Isolated, replay-only entry failure hypotheses. Never used in a production environment.

The tested management, order geometry, original signals, aggregate cap, and all baseline safety
refusals are unchanged. A candidate may only refuse an order which the baseline authority admits.
"""
from decimal import Decimal
from strategies.common import DIRECT_MOVEMENT, EMA_PULLBACK, SLOW_GRIND, LEVEL_REVERSAL

D = Decimal
RULES = ("distinct_ema", "arrived_pullback", "correction_room", "unconfirmed_break", "weak_reversal")

def extra_refusal(authority, idea, quote, stop_points, record, active):
    """Read only the executable quote and already-available movement context."""
    ctx = idea.context
    strategy = idea.strategy
    want = "up" if idea.direction == "buy" else "down"
    bid, offer = map(lambda x: D(str(x)), quote)
    entry = offer if want == "up" else bid
    pips = D(str(stop_points)) / authority.pip
    state = record.get("state")
    facts = record.get("evidence") or []
    # A separate strategy may not resubmit the pullback signal under a different name.
    if "distinct_ema" in active and strategy == DIRECT_MOVEMENT:
        reason = (ctx.get("tick") or {}).get("why", "")
        if reason.startswith("EMA pullback;"):
            return "E1: EMA pullback signal belongs to EMA Pullback, not EMA21 crossover"
    # An already-arrived continuation has no remaining journey. Use the very same
    # causal premise the trade manager would record on opening, rather than an RSI cutoff.
    if "arrived_pullback" in active and strategy == EMA_PULLBACK:
        from strategies.common import trade_premise
        p = trade_premise(authority.s, strategy, idea.direction, authority.e.prospective._context(), entry)
        if p and p.get("arrived_before_entry"):
            return "E2: pullback journey already arrived at its structural destination; wait for resumption"
    # A short correction is not an established reversal. Apply the existing 1.5R hourly
    # room standard to it, without requiring Daily/H4 alignment or inventing a fixed cap.
    if "correction_room" in active and strategy in (DIRECT_MOVEMENT, SLOW_GRIND) and state == "temporary correction":
        room = record.get("room_check", {}).get("room_pips")
        if room in (None, "UNKNOWN") or D(str(room)) < D("1.5") * pips:
            return f"E3: temporary correction has {room} pips of usable room, {D('1.5')*pips} required"
    # A breakout followed by a re-cross inside the old flat range, without independent
    # directional evidence, is a failed passage rather than a fresh breakout entry.
    if "unconfirmed_break" in active and strategy == DIRECT_MOVEMENT and ctx.get("direct_basis") == "break" and not facts:
        b = authority.guard.broke
        if b is None or (bid <= b.upper if want == "up" else bid >= b.lower):
            return "E4: EMA21 recross is back inside the broken range without fresh directional evidence"
    # Native level reversal already supplies a rejection. Only challenge an uncorroborated
    # reversal against a still-established hourly movement with inadequate room.
    if "weak_reversal" in active and strategy == LEVEL_REVERSAL and not facts:
        h = getattr(authority.e.prospective._context(), "hourly", None)
        if getattr(h, "direction", None) not in (None, want) and "established" in str(getattr(h,"state", "")):
            room = record.get("room_check", {}).get("room_pips")
            if room in (None, "UNKNOWN") or D(str(room)) < D("1.5") * pips:
                return f"E5: uncorroborated level reversal against established H1; room {room}, {D('1.5')*pips} required"
    return None

def fresh_major_rejection(authority, direction, bid, stop):
    """A new confirmed Major-zone rejection, NOT an automatic reversal of exhaustion.

    Re-arm only the exhaustion refusal for the prospective direction. A broken protected
    swing / failed premise, all ordinary entry rules, and all risk/room checks still stand.
    """
    from datetime import datetime
    if stop is None or stop.kind != "exhaustion":
        return None
    j = getattr(authority.e.prospective._context(), "journey", None)
    if j is None or not j.live or j.status != "REJECTED" or j.direction not in ("up","down") or j.direction == direction:
        return None
    ra = j.rejected_at or {}
    if ra.get("class") != "Major" or not ra.get("time_utc"):
        return None
    at = datetime.fromisoformat(ra["time_utc"].replace("Z","+00:00"))
    if at <= stop.at or (j.resumed_utc is not None and at <= j.resumed_utc):
        return None
    if direction == "up" and bid <= D(str(ra["high"])) or direction == "down" and bid >= D(str(ra["low"])):
        return None
    return f"E6: new confirmed Major-zone rejection at {at:%H:%M} after prior {direction} exhaustion"
