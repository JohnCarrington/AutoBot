"""Isolated paper-only follow-on to the proven five-rule entry research.

All ordinary order, safety, opportunity, management and countertrend gates remain.
Enable only the named research variants in AUTOBOT_ENTRY_REPAIR.
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from os import environ
from market_structure.lifecycle import EXHAUSTION
from strategies.common import SLOW_GRIND

RULES = frozenset(("ema", "resumption", "late_grind"))
MAJOR_RECOVERED = "movement recovered at new Major rejection"

def enabled(engine, rule):
    active = set(environ.get("AUTOBOT_ENTRY_REPAIR", "").split(","))
    if "all" not in active and rule not in active:
        return False
    if not getattr(getattr(engine, "sender", None), "paper", False):
        raise RuntimeError("entry repair experiments require paper execution")
    return True

def exhaustion_stop(authority, direction):
    if authority is None:
        return None
    want = "up" if direction == "buy" else "down"
    stop = authority.life.stops.get(want)
    return stop if stop is not None and stop.kind == EXHAUSTION else None

def confirmed_resume(life, direction, deferred_at, now):
    """Only a confirmed, later recovery event: a daily reset is not evidence."""
    want = "up" if direction == "buy" else "down"
    if want in life.stops:
        return False
    for event in reversed(life.notes):
        if event["direction"] != want:
            continue
        at = datetime.fromisoformat(event["at"])
        if at > now:
            continue
        if at <= deferred_at:
            return False
        if event["event"] == "valid again":
            return "daily close" not in event["why"]
        if event["event"] == "stopped":
            return False
    return False

def hold_pullback(engine, idea, tick, result=None, same_candle=False):
    """Keep only a native setup stopped by exhaustion, not safety or broker refusals."""
    if not enabled(engine, "ema") or not idea.allowed:
        return False
    price = getattr(tick, engine.s.chart.price)
    ppp = D(engine.s.market.points_per_pip)
    slip = (price - idea.entry_price if idea.direction == "buy" else idea.entry_price - price) / ppp
    age = (engine.now() - tick.time).total_seconds()
    if not 0 <= age <= engine.s.ema_pullback.intrabar_max_quote_age_seconds or not 0 <= slip <= D(engine.s.ema_pullback.intrabar_max_entry_slippage_pips):
        return False
    authority = engine.authority
    stop = exhaustion_stop(authority, idea.direction)
    if stop is None:
        return False
    pb = engine.runner.pullback
    if same_candle:
        # A second native trigger can be held only if this candle's earlier try
        # was actually refused for that same exhaustion (not a rejected broker order).
        start = tick.time.replace(minute=tick.time.minute // 5 * 5, second=0, microsecond=0)
        if not any(x.direction == idea.direction and x.deferred_at is not None
                   and x.deferred_at >= start and x.deferred_stop_at == stop.at for x in pb.setups):
            return False
    else:
        assessment = idea.context.get("execution_assessment") or {}
        if (result is None or result.ok or result.what != "movement refused"
            or assessment.get("why") != authority.life.refusal(stop.direction)):
            return False
    if pb.defer_entry(idea, tick.time, stop.at):
        engine.book.decision("EMA pullback held for resumption", tick.time, strategy=idea.strategy,
                             direction=idea.direction, entry_price=idea.entry_price,
                             why=authority.life.refusal(stop.direction))
        return True
    return False

def release_pullback(engine, tick):
    if not enabled(engine, "ema") or engine.authority is None:
        return
    runner = engine.runner
    if not runner.week or runner.waiting_for_finished_candle(
        tick.time.replace(minute=tick.time.minute // 5 * 5, second=0, microsecond=0)):
        return
    pb, life = runner.pullback, engine.authority.life
    price = getattr(tick, engine.s.chart.price)
    def status(st):
        want = "up" if st.direction == "buy" else "down"
        stop = life.stops.get(want)
        if stop is not None:
            return "cancel" if stop.kind != EXHAUSTION else "wait"
        return "resume" if confirmed_resume(life, st.direction, st.deferred_at, tick.time) else "wait"
    for st in pb.release_held(tick.time, price, status, float(engine.s.tick_strategies.max_gap_seconds)):
        engine.book.decision("EMA pullback rearmed", tick.time, strategy="EMA pullback",
                             direction=st.direction, entry_price=st.entry,
                             why="confirmed movement resumption; original trigger, expiry and slippage retained")

def rejection_fact(journey, direction, chart, now):
    """The existing journey tracker confirms rejection using its completed-close rule.

    Rejection must be opposite the prospective direction, still live, outside the
    zone, and not superseded by a resumption. No new indicator or arbitrary timer.
    """
    j = journey
    if j is None or not j.live or j.status != "REJECTED" or j.direction not in ("up", "down") or j.direction == direction:
        return None
    ra = j.rejected_at or {}
    if ra.get("class") != "Major" or not ra.get("time_utc"):
        return None
    at = datetime.fromisoformat(ra["time_utc"].replace("Z", "+00:00"))
    if at > now or (j.resumed_utc is not None and at <= j.resumed_utc):
        return None
    lo, hi = D(str(ra["low"])), D(str(ra["high"]))
    if direction == "up" and chart <= hi or direction == "down" and chart >= lo:
        return None
    return at, lo, hi

def recover_rejection(authority, now, chart):
    """Only an older exhaustion can be reset by a fresh structural origin."""
    if not enabled(authority.e, "resumption"):
        return
    j = getattr(authority.e.prospective._context(), "journey", None)
    for direction, stop in list(authority.life.stops.items()):
        if stop.kind != EXHAUSTION:
            continue
        fact = rejection_fact(j, direction, chart, now)
        if fact and fact[0] > stop.at and authority.life.major_rejection(direction, fact[0], now, fact[1], fact[2]):
            book = getattr(authority.e, "book", None)
            if book is not None:
                book.decision(MAJOR_RECOVERED, now, direction=direction, rejected_utc=fact[0].isoformat(),
                              low=str(fact[1]), high=str(fact[2]))

def rejection_support(authority, direction, chart):
    if not enabled(authority.e, "resumption"):
        return None
    event = authority.life.major_recoveries.get(direction)
    if event is None or direction in authority.life.stops:
        return None
    j = getattr(authority.e.prospective._context(), "journey", None)
    now = authority.life.last.at if authority.life.last else event[1]
    fact = rejection_fact(j, direction, chart, now)
    if fact is not None and fact[0] == event[0]:
        return f"new confirmed Major rejection at {fact[0]:%H:%M} after older exhaustion"
    return None

def late_grind_refusal(authority, idea, quote):
    """A journey/turn's own destination is not a new continuation entry.

    Only a known Major/Moderate destination, already reached on the executable
    price (or already arrived in the premise) is challenged. No generic 'zero
    room' or momentum cutoff; a confirmed passage must select its new target.
    """
    if idea.strategy != SLOW_GRIND or not enabled(authority.e, "late_grind"):
        return None
    from strategies.common import trade_premise
    from analyser.regime import JOURNEY, TURN
    buy = idea.direction == "buy"
    entry = D(str(quote[1] if buy else quote[0]))
    p = trade_premise(authority.s, idea.strategy, idea.direction, authority.e.prospective._context(), entry)
    if not p or p.get("kind") not in (JOURNEY, TURN):
        return None
    z = p.get("destination") or {}
    if z.get("klass") not in ("Major", "Moderate"):
        return None
    near = D(z["low"] if buy else z["high"])
    if p.get("arrived_before_entry") or (entry >= near if buy else entry <= near):
        return f"late Slow Grind: {p['kind']} destination {z['klass']} {z['low']}-{z['high']} already reached; wait for a new destination"
    return None
