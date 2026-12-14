"""The STP authorisation check (STP_AUTHORISES_ENTRIES; owner, 24 November 2026; docs/design/
STP_STRATEGY_INTEGRATION_20261124.md sections 9 and 10; OD-03, OD-24, OD-25, OD-29, OD-32, OD-33). Called once from
trading/engine.py _place for an idea of a strategy in stp_authorisation.strategies, after the engine has recorded
the try (so a refused idea is never tried again, queued or sent later: section 9.5). Read only: it never writes STP's
file. It adds no confirmation: the strategy has already confirmed; this only says whether that confirmation happened
at a live STP opportunity in its direction.

An idea is authorised only if ALL of these hold (any failure refuses, with every reason recorded):
  1. STP_OPPORTUNITIES and STP_BIDIRECTIONAL are on (OD-24, OD-29) and ONE_SIGNAL_ONE_TRADE is on (OD-32);
  2. fresh data: STP's file was written by a tracker run no more than [analyser] out_of_date_after_minutes (10) ago,
     that run marked itself current (its "current": fresh candles and re-checked at the latest hourly candle; design
     section 4, "fail closed ... is not current"), and the live price (or, with none, the latest stored 5-minute
     candle) is no older than that (D-21 b, FC-08);
  3. its rejection candle (context["rejection_candle"], the setup's pierce candle) interacts with the zone of a live
     opportunity (WAITING or Watch & Wait) in its direction, by the tracker's own rule (planner/zones.py interacts,
     rejection.near_level_within_pips; D-29 A). The entry itself may be outside the zone;
  4. catch-up over the tracker's lag (section 9.3, OD-25): the tracker's OWN rules applied, read only, to what it has
     not yet seen: every finished 5-minute candle after its last step, the forming candle's high and low (built from
     every live price, so a touch earlier in the candle that has reversed counts) and the live price, for the primary
     destination; every finished hourly candle after its last re-plan for the zone break (D-20); every finished
     4-hour candle after its last 4-hour check for the structure break;
  5. the entry price is not at or beyond the zone-break price (FC-07).
Binding (section 10): among the opportunities that pass, the OLDEST (earliest lineage), then FC-03 (strongest class,
then nearest to the rejection candle), so a newly published opportunity never displaces an existing binding.
Key (OD-32): "<lineage id>#t<n>", n the D-25 test that contains the rejection candle; the idea's existing signal key
(if any) is kept in front of it, joined by "|"; rule 11 refuses the idea if either part was already used.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from planner.keeper import BEFORE, OVERLAPPED, candle_timing
from planner.measure import cl, hi, lo, ppp, side_of
from planner.zones import CLASS_RANK, destination_touch, interacts, wholly_clear
from prices.model import parse_iso, plain, uk_short
from stp.gate import bypassed, gated  # noqa: F401  (re-exported)

AUTHORISING = ("WAITING", "ACTIVE")


@dataclass
class Verdict:
    allowed: bool
    reasons: list[str] = field(default_factory=list)
    opportunity: dict | None = None
    stp_key: str | None = None
    signal: str | None = None
    bypass: frozenset = frozenset()
    steps: list[str] = field(default_factory=list)


def _d(x: Any) -> Decimal:
    return Decimal(str(x))


def _five(store: Any, start: datetime) -> Any:
    got = [c for c in store.read_range("5m", start, start + timedelta(minutes=5)) if c.start == start]
    return got[0] if got else None


def macd_weakening_candles(settings: Any) -> int:
    """STP's momentum-weakening count (the EXHAUSTION recipe), for STP zone entry's Bollinger extreme exception
    (strategies/stp_structural/extremes.py): the trading side reads STP's settings through this package only."""
    return int(settings.planner.macd_weakening_candles)


def new_extreme(settings: Any, store: Any, buy: bool, price: Decimal, now: datetime) -> tuple[bool | None, str]:
    """STP's "new extreme" (the EXHAUSTION recipe, planner/assess.py condition: the impulse's extreme beyond the
    previous swing of its kind), for STP zone entry's Bollinger extreme exception, on the HOURLY swings with their
    existing rule ([levels] turning_candles_each_side, turning_min_move_pips, turning_move_within_candles, the hourly
    swings the planner already uses): the impulse starts at the last confirmed opposite swing (a swing low for a BUY's
    up move); its extreme is the highest high (BUY; SELL: lowest low) of the finished hourly candles after it, the
    finished 5-minute candles since the last finished hour and `price` (the tick); new when beyond the last confirmed
    swing of its kind before the impulse began. (None, why) when the swings needed are not there: no new extreme known.
    No number of its own; the look-back is [levels] turning_levels_lookback_weeks."""
    from planner.structure import swings
    side = side_of(settings)
    frm = now - timedelta(weeks=int(settings.levels.turning_levels_lookback_weeks))
    h1 = [c for c in store.read_range("1h", frm, now) if c.end <= now]
    sw = [x for x in swings(settings, h1, "1h") if x.known_utc <= now]
    start_kind, ext_kind = ("low", "high") if buy else ("high", "low")
    starts = [x for x in sw if x.kind == start_kind]
    if not starts:
        return None, f"no confirmed hourly swing {start_kind}: no impulse"
    start = starts[-1]
    prevs = [x for x in sw if x.kind == ext_kind and x.candle_utc < start.candle_utc]
    if not prevs:
        return None, f"no confirmed hourly swing {ext_kind} before the impulse from {start.describe()}"
    prev = prevs[-1]
    after = [c for c in h1 if c.start > start.candle_utc]
    last_h = after[-1].end if after else start.known_utc
    fives = [c for c in store.read_range("5m", last_h, now) if c.start >= last_h and c.end <= now]
    vals = [hi(c, side) if buy else lo(c, side) for c in after + fives] + [price]
    ext = max(vals) if buy else min(vals)
    new = ext > prev.price if buy else ext < prev.price
    word = "high" if buy else "low"
    return new, (f"impulse from the {start.describe()}: extreme {plain(ext)} "
                 f"{'beyond' if new else 'not beyond'} the previous {prev.describe()}: "
                 f"{'a new ' + word if new else 'no new ' + word}")


def which_test(settings: Any, store: Any, low: Decimal, high: Decimal, since: datetime | None,
                rejection_start: datetime, tests: dict | None = None, with_start: bool = False) -> Any:
    """The D-25 test (planner/zones.py count_tests: a finished hourly candle interacting with the zone starts a test;
    one wholly clear re-arms) that contains the rejection candle: the count over the finished hourly candles before
    the rejection candle's hour, plus one if the count is armed then. A function of the rejection candle only.
    `tests`: the opportunity's own record of the tests the tracker counted, each hourly candle against the zone in
    force at that hour (review, 25 November 2026); those hours are taken from it, and only the hours after it are
    counted here, against the current zone. Without it (a file written before it existed) every hour is counted
    against the current zone, as before. `with_start` (STP zone entry's visits): (n, the start of the hour that began
    test n)."""
    hour = rejection_start.replace(minute=0, second=0, microsecond=0)
    frm = since if since is not None else hour - timedelta(days=14)
    n, armed, began = 0, True, None
    if tests is not None:
        for at, kind in tests.get("events", []):
            if parse_iso(at) < hour:
                n, armed = (n + 1, False) if kind == "test" else (n, True)
                if kind == "test":
                    began = parse_iso(at)
        if tests.get("through_utc"):
            frm = max(frm, parse_iso(tests["through_utc"]))
            if since is None or frm > since:
                since = frm
    for c in store.read_range("1h", frm - timedelta(hours=1), hour):
        if c.end > hour or (since is not None and c.start < since):
            continue
        if armed and (interacts(settings, c, low, high, True) or interacts(settings, c, low, high, False)):
            n, armed, began = n + 1, False, c.start
        elif not armed and wholly_clear(settings, c, low, high):
            armed = True
    got = n + 1 if armed else max(n, 1)
    if with_start:
        return got, (hour if armed or began is None else began)
    return got


def _catch_up(settings: Any, store: Any, state: dict, o: dict, now: datetime, partial: Any, tick: Any) -> list[str]:
    """The tracker's own destination, zone-break and structure-break rules on what it has not yet seen."""
    side = side_of(settings)
    out: list[str] = []
    sell = o["trade"] == "SELL"
    dz = o["destinations"]["primary"]["zone"]
    dlow, dhigh = _d(dz["low"]), _d(dz["high"])
    applies = (o.get("invalidation") or {}).get("destination_first_applies", True) or o.get("ever_active")
    since = parse_iso(state["m5_checked_until"]) if state.get("m5_checked_until") else None
    seen: list = []
    if since is not None:
        seen = [c for c in store.read_range("5m", since, now) if c.start >= since and c.end <= now]
    if partial is not None and (since is None or partial.start >= since) and partial.start not in {c.start for c in seen}:
        seen.append(partial)
    if tick is not None:
        seen.append(SimpleNamespace(start=tick.time, end=tick.time + timedelta(microseconds=1), tick=True,
                                    **{f"{k}_{x}": getattr(tick, k) for k in ("buy", "sell")
                                       for x in ("open", "high", "low", "close")}))
    if applies:
        for c in seen:
            if candle_timing(c, o.get("created_utc")) in (BEFORE, OVERLAPPED):
                continue                                # the tracker's own rule: only evidence after creation
            if destination_touch(settings, c, dlow, dhigh, from_below=not sell):
                when = "the live price" if getattr(c, "tick", False) else (
                    "the forming 5-minute candle" if c is partial else f"the {uk_short(c.start)} 5-minute candle")
                out.append(f"the primary destination {o['destinations']['primary']['price']} was reached by {when}, "
                           f"after the tracker's last step: the opportunity has ended")
                break
    inv = o.get("invalidation") or {}
    zb = inv.get("zone_break_close")
    h1_since = parse_iso(state["validated_h1_end"]) if state.get("validated_h1_end") else None
    if zb is not None and h1_since is not None:
        for c in store.read_range("1h", h1_since, now):
            if c.start >= h1_since and c.end <= now and ((cl(c, side) >= _d(zb)) if sell else (cl(c, side) <= _d(zb))):
                out.append(f"the {uk_short(c.start)} hourly candle closed at {plain(cl(c, side))}, at or "
                           f"{'above' if sell else 'below'} the zone break {zb}, after the tracker's last re-plan")
                break
    sb = inv.get("structure_break_close")
    h4_since = parse_iso(state["h4_checked_until"]) if state.get("h4_checked_until") else None
    if sb is not None and h4_since is not None:
        for c in store.read_range("4h", h4_since, now):
            if c.start >= h4_since and c.end <= now and ((cl(c, side) >= _d(sb)) if sell else (cl(c, side) <= _d(sb))):
                out.append(f"the {uk_short(c.start)} 4-hour candle closed at {plain(cl(c, side))}, at or "
                           f"{'above' if sell else 'below'} the structure break {sb}, after the tracker's last check")
                break
    return out


def authorise(settings: Any, store: Any, idea: Any, now: datetime, source: Any, partial: Any = None,
              tick: Any = None) -> Verdict:
    sw = settings.switches
    refuse = lambda *why: Verdict(False, list(why))     # noqa: E731
    if not (getattr(sw, "stp_opportunities", False) and getattr(sw, "stp_bidirectional", False)):
        return refuse("STP authorisation needs STP_OPPORTUNITIES and STP_BIDIRECTIONAL on (OD-24, OD-29)")
    if not getattr(sw, "one_signal_one_trade", False):
        return refuse("STP authorisation needs ONE_SIGNAL_ONE_TRADE on: duplicates could not be refused (OD-32)")
    return opportunity_check(settings, store, idea, now, source, partial, tick)


def opportunity_check(settings: Any, store: Any, idea: Any, now: datetime, source: Any, partial: Any = None,
                      tick: Any = None) -> Verdict:
    """Checks 2 to 5 and the binding of the module text, without check 1's switches: Stage B's authorise() after its
    switches, and STP structural's own entry check (strategies/stp_structural; owner, 7 December 2026), for its own
    ideas only. Read only."""
    side = side_of(settings)
    sell = idea.direction == "sell"
    limit = timedelta(minutes=int(settings.analyser.out_of_date_after_minutes))
    refuse = lambda *why: Verdict(False, list(why))     # noqa: E731
    state = source.state_at(now) if source is not None else None
    if not state or not isinstance(state.get("opportunities"), list) or not state.get("written_utc"):
        return refuse("STP not current: its opportunities file is missing or unreadable")
    age = now - parse_iso(state["written_utc"])
    if age > limit:
        return refuse(f"STP not current: its tracker last ran {int(age.total_seconds() // 60)} minutes ago "
                      f"(more than {limit.seconds // 60})")
    if state.get("current") is not True:          # the tracker's own verdict on its last run (review, 25 Nov 2026):
        why = "; ".join(state.get("not_current_reasons") or []) or (    # stale candles, or no re-plan at the latest
            "its data is not fresh" if state.get("data_fresh") is False else "it is not marked current")  # hourly
        return refuse(f"STP not current: the tracker's last run says {why}")
    if tick is not None:
        if now - tick.time > limit:
            return refuse(f"stale price: the live price is from {tick.time:%H:%M:%S} UTC")
    else:
        from analyser.indicators import last_candles
        last = last_candles(store, "5m", now, 1)
        if not last or now - last[-1].end > limit:
            return refuse("stale price: no 5-minute candle within the freshness limit")
    rc_text = (getattr(idea, "context", None) or {}).get("rejection_candle")
    if not rc_text:
        return refuse("no rejection candle in the idea's context: cannot check it against the STP zones")
    rc_start = parse_iso(rc_text)
    rc = _five(store, rc_start)
    if rc is None and partial is not None and partial.start == rc_start:
        rc = partial
    if rc is None:
        return refuse(f"the rejection candle {rc_text} is not in the candle store")
    want = "SELL" if sell else "BUY"
    live = [o for o in state["opportunities"] if o.get("status") in AUTHORISING]
    near = [o for o in live if o["trade"] == want and
            interacts(settings, rc, _d(o["entry_zone"]["low"]), _d(o["entry_zone"]["high"]), from_below=sell)]
    if not near:
        shown = "; ".join(f"{o['trade']} {o['id']} {o['entry_zone']['low']}-{o['entry_zone']['high']}" for o in live) or "none"
        return refuse(f"no live STP {want} opportunity whose zone the rejection candle ({uk_short(rc.start)}) reached "
                      f"(live: {shown})")
    edge = (lambda o: _d(o["entry_zone"]["low"])) if sell else (lambda o: _d(o["entry_zone"]["high"]))
    ext = getattr(rc, f"{side}_high") if sell else getattr(rc, f"{side}_low")
    near.sort(key=lambda o: (o.get("lineage_created_utc") or o.get("created_utc") or "",
                             -CLASS_RANK.get(o["entry_zone"].get("class"), 0), abs(edge(o) - ext)))
    reasons: list[str] = []
    for o in near:
        why = _catch_up(settings, store, state, o, now, partial, tick)
        zb = (o.get("invalidation") or {}).get("zone_break_close")
        price = _d(idea.entry_price)
        if zb is not None and ((price >= _d(zb)) if sell else (price <= _d(zb))):
            why.append(f"the entry {plain(price)} is at or {'above' if sell else 'below'} the zone break {zb} (FC-07)")
        if why:
            reasons += [f"{o['id']}: {w}" for w in why]
            continue
        lineage = o.get("lineage") or o["id"]
        since = o.get("lineage_created_utc") or o.get("created_utc")
        n = which_test(settings, store, _d(o["entry_zone"]["low"]), _d(o["entry_zone"]["high"]),
                        parse_iso(since) if since else None, rc_start, tests=o.get("tests"))
        key = f"{lineage}#t{n}"
        existing = (getattr(idea, "context", None) or {}).get("signal")
        signal = f"{existing}|{key}" if existing else key
        steps = [f"STP authorised: the rejection candle {uk_short(rc.start)} reached the live {want} opportunity "
                 f"{o['id']} ({o.get('label') or o['status']}, zone {o['entry_zone']['low']}-{o['entry_zone']['high']}); "
                 f"test {n}; duplicate key {signal}; filters not applied for it: "
                 f"{', '.join(settings.stp_authorisation.bypass_filters)}"]
        return Verdict(True, [], o, key, signal, frozenset(settings.stp_authorisation.bypass_filters), steps)
    return Verdict(False, reasons)
