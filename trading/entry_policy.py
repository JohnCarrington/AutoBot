"""Consolidated v1.15 entry policy. Native signals, baseline movement authority,
order safeguards and management remain authoritative. The same policy applies
to paper and broker execution when explicitly enabled in settings.
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from market_structure.lifecycle import EXHAUSTION, RANGE_REJECTION, FAILED_MOVEMENT, FAILED_PREMISE, FAILED_PASSAGE
from strategies.common import DIRECT_MOVEMENT, EMA_PULLBACK, SLOW_GRIND, LEVEL_REVERSAL

RULES = ("distinct_ema", "arrived_pullback", "correction_room", "unconfirmed_break", "weak_reversal", "movement_admission")
MAJOR_RECOVERED = "movement recovered at new Major rejection"

def enabled(engine):
    return bool(getattr(getattr(getattr(engine, "s", None), "switches", None), "v115_entry_policy", False))

def recoverable_stop(authority, direction):
    if authority is None:
        return None
    want = "up" if direction == "buy" else "down"
    stop = authority.life.stops.get(want)
    return stop if stop is not None and stop.kind in (EXHAUSTION, RANGE_REJECTION, FAILED_MOVEMENT, FAILED_PREMISE, FAILED_PASSAGE) else None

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
    """Keep only a native setup refused by its movement stop, not safety or broker refusals."""
    if not enabled(engine) or not idea.allowed:
        return False
    price = getattr(tick, engine.s.chart.price)
    ppp = D(engine.s.market.points_per_pip)
    slip = (price - idea.entry_price if idea.direction == "buy" else idea.entry_price - price) / ppp
    age = (engine.now() - tick.time).total_seconds()
    if not 0 <= age <= engine.s.ema_pullback.intrabar_max_quote_age_seconds or not 0 <= slip <= D(engine.s.ema_pullback.intrabar_max_entry_slippage_pips):
        return False
    authority = engine.authority
    stop = recoverable_stop(authority, idea.direction)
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
    if not enabled(engine) or engine.authority is None:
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
            # The original stopped movement never becomes valid merely from
            # another trigger. A later failure cancels the deferred setup.
            if stop.at != st.deferred_stop_at or recoverable_stop(engine.authority, st.direction) is None:
                return "cancel"
            # Require independent structural recovery AFTER the refused
            # trigger, not just the original setup or an intrabar recross.
            # Entry-only; no mutation of lifecycle state or open positions.
            # The break must originate AFTER the failed movement, and its
            # completed confirmation must be newer than the deferred trigger.
            # The immediately preceding close can be before the trigger:
            # requiring that baseline close to occur after deferral discards
            # genuine two-close recovery of the original protection break.
            last = life.last
            if (stop.kind != EXHAUSTION and last is not None and last.at > st.deferred_at
                    and engine.authority._fresh_entry_origin(want, stop.at, price)):
                return "resume"
            return "wait"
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
    if not enabled(authority.e):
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
    if not enabled(authority.e):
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
    if idea.strategy != SLOW_GRIND or not enabled(authority.e):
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
    if "movement_admission" in active:
        return movement_admission_refusal(authority, idea, record, pips)
    return None

def movement_admission_refusal(authority, idea, record, stop_pips):
    """Admission only: distinguish evidence of a prior leg from fresh progress.

    Existing evidence() supplies the evidence taxonomy at the executable quote.
    A confirmed M5 leg or price just beyond the previous close does not by
    itself prove renewed expansion, but a new range/channel break, opposite
    protection break or confirmed rejection can be independent evidence.
    No timers, trade counts, date-specific thresholds or management changes.
    """
    strategy = idea.strategy
    if strategy not in (DIRECT_MOVEMENT, LEVEL_REVERSAL, SLOW_GRIND, EMA_PULLBACK):
        return None
    facts = record.get("evidence") or []
    continuation_only = bool(facts) and all(
        f.startswith(("confirmed 5-minute movement", "hourly continuation"))
        for f in facts
    )
    # Range emergence is not the same as continuation. For a reversal with
    # exhausted room, an emerging range break still needs a new destination.
    generic_progress = bool(facts) and all(
        f.startswith(("confirmed 5-minute movement", "hourly continuation",
                      "hourly emerging_from_range"))
        for f in facts
    )
    reward = record.get("reward", "UNKNOWN")
    room = record.get("room_check", {}).get("room_pips")
    no_room = room not in (None, "UNKNOWN") and D(str(room)) <= 0

    if (strategy == EMA_PULLBACK and no_room and not facts
            and str(record.get("room_check", {}).get("boundary", "")).startswith("hourly Bollinger")
            and isinstance(reward, dict) and reward.get("reward_to") not in (None, "the strategy's own target")
            and reward.get("reward_pips") is not None and D(str(reward["reward_pips"])) < stop_pips):
        return "E12: pullback trigger after reaching the hourly band without fresh movement and with less than one stop of structural room"
    if strategy == DIRECT_MOVEMENT and generic_progress and record.get("state") == "slowing momentum":
        # An emerging label is not independent breakout evidence either.
        # Do not enter a slowing leg near its own hourly boundary.
        if continuation_only or room in (None, "UNKNOWN") or D(str(room)) < stop_pips / 2:
            return "E6: slowing movement; prior M5/H1 progression alone is not a fresh extension with room"
    if strategy == DIRECT_MOVEMENT and continuation_only:
        if reward == "UNKNOWN":
            return "E7: continuation without an identified destination or fresh structural evidence; await renewed movement"

    if strategy == LEVEL_REVERSAL and no_room and reward == "UNKNOWN" and generic_progress:
        return "E8: level reversal has exhausted hourly room and no identified destination or independent reversal evidence"

    # A pause break after reaching the hourly band is not an early entry.
    # For a known structural destination, require enough *remaining* room
    # to justify joining this extended movement. Do not treat the strategy's
    # distant safety target as actual structural room.
    if (strategy == SLOW_GRIND and no_room
            and str(record.get("room_check", {}).get("boundary", "")).startswith("hourly Bollinger")
            and isinstance(reward, dict)
            and reward.get("reward_to") not in (None, "the strategy's own target")
            and reward.get("reward_pips") is not None
            and D(str(reward["reward_pips"])) < D("1.5") * stop_pips):
        return "E11: late Slow Grind after reaching the hourly band; remaining structural room below 1.5R"

    if (strategy == SLOW_GRIND and no_room and continuation_only
            and isinstance(reward, dict) and reward.get("reward_to") == "the strategy's own target"):
        return "E9: late Slow Grind; hourly boundary reached, configured target is not evidence of a new structural destination"

    # Keep the approved Williams H4 campaign authoritative; where established
    # H4 structure explicitly describes an opposite correction, do not elevate
    # generic local continuation into an established reversal. Apply the
    # existing correction room requirement to these unsupported entries.
    if strategy in (DIRECT_MOVEMENT, LEVEL_REVERSAL) and generic_progress:
        mi = authority.e.prospective._context()
        h4 = getattr(mi, "h4", None)
        want = "BULLISH" if idea.direction == "buy" else "BEARISH"
        opposite = "BEARISH" if want == "BULLISH" else "BULLISH"
        if (getattr(h4, "direction", None) == opposite
                and getattr(h4, "condition", None) == "CORRECTION_ACTIVE"):
            if room in (None, "UNKNOWN") or D(str(room)) < D("1.5") * stop_pips:
                return "E10: local movement is an H4 correction, not a confirmed reversal; insufficient hourly room"
    return None
