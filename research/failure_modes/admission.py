"""Isolated diagnostic entry controls for native strategy signals.

No new entry generator, no changes to the reference strategy or execution engine.
The late-extension condition is a hypothesis, not approved exhaustion policy.
"""
from decimal import Decimal
from trading.movement_campaign import governing, m5_refusal

def late_extension(direction, bid, fact, band):
    """True only when existing M5 MACD contraction in the proposed direction
    coincides with an executable-time chart bid at/beyond that same H1 band.

    A previous completed M5 reading and live H1 band are required. Missing
    evidence is not exhaustion. Caller retains its existing warm-up checks.
    A fresh native signal is evaluated anew; no timer or permanent lock.
    """
    if direction not in ("up", "down"):
        raise ValueError("unknown movement direction")
    if fact is None or band is None or fact.direction != direction or direction not in fact.weakening:
        return False
    b = Decimal(bid)
    return b >= Decimal(band.upper) if direction == "up" else b <= Decimal(band.lower)

def countertrend_room(relation, room, stop):
    """Existing approved Fix B: opposed to Daily OR H4 needs 1.5 times stop.
    Opposed Weekly alone never forces the entry to be refused.
    """
    if not any(relation.get(k) == "opposed" for k in ("1d", "4h")):
        return True
    return room is not None and Decimal(room) >= Decimal("1.5") * Decimal(stop)

def own_lifecycle(context, direction):
    return context.ready and m5_refusal(context, direction) is None

def parent_lifecycle(context, direction):
    return context.ready and not governing(context, direction)[1]

def late_extension_at(assessment, context, direction, bid, at):
    """Adapter using the same existing assessment and live hourly chart."""
    if context.as_of > at:
        raise ValueError("future context")
    return late_extension(direction, bid, context.m5, assessment.chart.band_at(at, bid))
