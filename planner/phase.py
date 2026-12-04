"""STP's market assessment: one market phase for every strategy (STP_TREND_PHASE; owner, 4 December 2026;
docs/design/architecture_coherence_20261204: DESIGN.md rev 2 sections 2 and 5, DECISION_REGISTER.md D-1..D-5, CL-1,
CL-2). Written by the planner's tracker into its current.json ("market_assessment") on every run (after each finished
5-minute candle); the hourly parts are worked out when a new hourly candle has finished. Read by stp/alignment.py
(the per-trade admission) and the trading engine (the trend day). Nothing here opens, refuses or closes a trade.

THE PHASE IS GLOBAL (CL-2): it is worked out from market evidence only, never from an idea, a strategy or a stop, so
every strategy reads the same phase. Precedence, the first that holds:
  1 REVERSED                the 4-hour REVERSAL_RISK condition (MACD crossing, or a daily break), or the 4-hour
                            direction TRANSITIONAL (STP's confirmed 4-hour close beyond the last opposite swing);
  2 CORRECTING              the 4-hour CORRECTION_ACTIVE condition, or the analyser has ended the trend (below);
  3 EXHAUSTED               the EXHAUSTION or CORRECTION_LIKELY recipe on the 4-hour chart, or the exhaustion recipe
                            on the 1-hour chart;
  4 DESTINATION_REACHED     the held destination reached (planner/destination.py) and continuation not yet confirmed.
                            With-trend entries wait for the continuation assessment; it is NOT exhaustion (CL-1);
  5 APPROACHING_EXHAUSTION  the hourly tiring test (rule 3's definition, below) while the impulse is still making new
                            extremes (a new extreme within the last planner.no_new_extreme_hourly_candles hours);
  6 HEALTHY                 the 4-hour CONTINUATION recipe with the held destination pending;
  7 INDETERMINATE           none of these, or the direction NEUTRAL, or the data not ready.
THE 1-HOUR RECIPES are the planner's own 4-hour recipes (planner/assess.py condition()) run on finished hourly candles
with the hourly swings and the same settings (planner/assess.py condition_on): "exhaustion" is a new extreme that
momentum does not confirm with RSI 3 or the band back inside (the condition for both EXHAUSTION and CORRECTION_LIKELY);
"continuation" is a new extreme with the histogram moving away from zero and the close beyond the middle band.
TIRING (rule 3, strategies/entry_filters.py; owner's answers of 23 and 24 November 2026): the last finished hourly MACD
35/45/30 histogram, against the one before (1 bar), on the trend's side of zero and shrinking towards it; or past zero
after being on the trend's side at an hourly close since the impulse began.
THE ANALYSER HAS ENDED THE TREND: in the analyser's own journal (market_states.folder/<PAIR>/state_changes.jsonl, read
only; a change counts once its candle has finished), the last change out of "trend" in the 4-hour direction is not
followed by a return to "trend" or "emerging trend" in that direction. A missing or unreadable journal: that input is
not used, and the evidence says so.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from planner import destination as dest
from planner.measure import side_of
from prices.model import parse_iso, plain, uk_short

REVERSED, CORRECTING, EXHAUSTED = "REVERSED", "CORRECTING", "EXHAUSTED"
DESTINATION_REACHED, APPROACHING_EXHAUSTION, HEALTHY, INDETERMINATE = (
    "DESTINATION_REACHED", "APPROACHING_EXHAUSTION", "HEALTHY", "INDETERMINATE")
PHASES = (REVERSED, CORRECTING, EXHAUSTED, DESTINATION_REACHED, APPROACHING_EXHAUSTION, HEALTHY, INDETERMINATE)
# with-trend entries are suspended in these phases (DESIGN section 2; REVERSED: in the old direction)
SUSPENDING = (APPROACHING_EXHAUSTION, DESTINATION_REACHED, EXHAUSTED, REVERSED)
JOURNAL = "market.jsonl"


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.strftime("%Y-%m-%dT%H:%M:%SZ")


def market_phase(*, direction: str, trend: str | None, condition_4h: str, exhaustion_1h: bool, tiring: bool,
                 new_extremes: bool, destination_status: str | None, analyser_ended: bool | None) -> tuple[str, list[str]]:
    """The global phase by the precedence in the module text, with the evidence for it. Market inputs only (CL-2):
    no idea, strategy or stop is an input."""
    if trend is None:
        return INDETERMINATE, [f"the 4-hour direction is {direction}: no trend to assess"]
    if condition_4h == "REVERSAL_RISK" or direction == "TRANSITIONAL":
        why = "the 4-hour condition is REVERSAL_RISK" if condition_4h == "REVERSAL_RISK" else \
            "the 4-hour direction is TRANSITIONAL (a confirmed 4-hour close beyond the last opposite swing)"
        return REVERSED, [why]
    if condition_4h == "CORRECTION_ACTIVE" or analyser_ended:
        why = []
        if condition_4h == "CORRECTION_ACTIVE":
            why.append("the 4-hour condition is CORRECTION_ACTIVE")
        if analyser_ended:
            why.append("the analyser has ended the trend")
        return CORRECTING, why
    if condition_4h in ("EXHAUSTION", "CORRECTION_LIKELY") or exhaustion_1h:
        why = []
        if condition_4h in ("EXHAUSTION", "CORRECTION_LIKELY"):
            why.append(f"the 4-hour condition is {condition_4h}")
        if exhaustion_1h:
            why.append("the 1-hour exhaustion recipe")
        return EXHAUSTED, why
    if destination_status == dest.REACHED:
        return DESTINATION_REACHED, ["the held destination has been reached and continuation is not yet confirmed: "
                                     "with-trend entries wait for the continuation assessment (not exhaustion)"]
    if tiring and new_extremes:
        return APPROACHING_EXHAUSTION, ["the hourly tiring test while the impulse is still making new extremes"]
    if condition_4h == "CONTINUATION" and destination_status == dest.PENDING:
        return HEALTHY, ["the 4-hour CONTINUATION recipe with the held destination pending"]
    return INDETERMINATE, [f"none of the phases holds (4-hour condition {condition_4h}, destination "
                           f"{destination_status or 'none held'})"]


# ---- the inputs ----------------------------------------------------------------------------------------------------

def hourly_tiring(settings: Any, snap: Any, bear: bool, since: datetime | None) -> tuple[bool, str]:
    """Rule 3's tiring test on the planner's hourly frame (module text)."""
    h1 = snap.h1
    cs = [c for c in h1.candles if c.start in h1.macd]
    if len(cs) < 2:
        return False, "hourly MACD not worked out"
    last, before = h1.macd[cs[-1].start].histogram, h1.macd[cs[-2].start].histogram
    trend_side = last < 0 if bear else last > 0
    shrinking = (last > before) if bear else (last < before)
    line = (f"hourly MACD 35/45/30 histogram {last:.2f} at the {uk_short(cs[-1].start)} candle, "
            f"{before:.2f} at the one before")
    if trend_side and shrinking:
        return True, line + ": shrinking towards zero, tiring"
    if not trend_side:
        seen = any((h1.macd[c.start].histogram < 0) if bear else (h1.macd[c.start].histogram > 0)
                   for c in cs if since is None or c.start >= since)
        if seen:
            return True, line + ": past zero after being on the trend's side in this impulse, tiring"
        return False, line + ": not on the trend's side since the impulse began"
    return False, line + ": not shrinking"


def analyser_ended(settings: Any, now: datetime, trend_dir: str, since: datetime | None = None) -> tuple[bool | None, str]:
    """Has the analyser ended the trend in `trend_dir` ("down" or "up")? (module text). Only changes since `since`
    (the current impulse's start) count (review R4), and only lines already written at `now` ("recorded_utc", where
    the journal has it; review R5). None when its journal cannot be read: the input is then not used."""
    from analyser.states import EMERGING, TREND
    folder = getattr(getattr(settings, "market_states", None), "folder", None)
    if folder is None:
        return None, "the analyser's journal is not configured: not used"
    path = Path(folder) / settings.market.pair / "state_changes.jsonl"
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return None, "the analyser's journal cannot be read: not used"
    ended, why = False, f"the analyser has not ended a {trend_dir} trend"
    five = timedelta(minutes=5)
    for line in lines:
        try:
            c = json.loads(line)
            known = parse_iso(c["time_utc"]) + five
        except (ValueError, KeyError, TypeError):
            continue
        if known > now:
            break
        if since is not None and parse_iso(c["time_utc"]) < since:
            continue
        rec = c.get("recorded_utc")
        if rec:
            try:
                if parse_iso(rec) > now:
                    continue
            except (ValueError, TypeError):
                pass
        if c.get("previous_state") == TREND and c.get("previous_direction") == trend_dir and \
                not (c.get("state") == TREND and c.get("direction") == trend_dir):
            ended = True
            why = f"the analyser ended the {trend_dir} trend at {uk_short(parse_iso(c['time_utc']))}: {c.get('reason', '')}"
        elif c.get("state") in (TREND, EMERGING) and c.get("direction") == trend_dir:
            ended = False
            why = f"the analyser says {c.get('state')} {trend_dir} since {uk_short(parse_iso(c['time_utc']))}"
    return ended, why


def hourly_facts(settings: Any, store: Any, now: datetime) -> tuple[dict, list, Any]:
    """Everything the phase needs from finished hourly and 4-hour candles at `now`: the 4-hour direction and
    condition (the planner's own functions), the 1-hour recipes, the tiring test, the zones for the chain. Returns
    (facts, zones, snapshot)."""
    from levels.current import build
    from planner.assess import condition, condition_on, direction
    from planner.measure import snapshot
    from planner.structure import DOWN, UP, dominant_structure, structure, swings
    snap = snapshot(settings, store, now)
    out: dict = {"hourly_utc": _iso(snap.h1.last.end) if snap.h1.last else None, "fresh": snap.fresh,
                 "price": plain(snap.price) if snap.price is not None else None}
    if snap.price is None or snap.h4.last is None:
        out.update(direction="INDETERMINATE", trend=None, condition_4h="INDETERMINATE",
                   why="no finished candles to work from")
        return out, [], snap
    h4f = swings(settings, snap.h4.candles, "4h")
    d1f = swings(settings, snap.d1.candles, "1d")
    st = dominant_structure(settings, snap.h4.candles, "4h", h4f)
    d1 = structure(settings, snap.d1.candles, "1d", d1f)
    dirn, _ = direction(settings, st)
    trend = {DOWN: dest.BEARISH, UP: dest.BULLISH}.get(st.sequence)
    out.update(direction=dirn, trend=trend)
    if trend is None:
        out.update(condition_4h="INDETERMINATE")
        return out, [], snap
    bear = trend == dest.BEARISH
    h1_found = swings(settings, snap.h1.candles[-400:], "1h")
    try:
        cond, cev, facts = condition(settings, snap, st, d1, h1_found)
    except (IndexError, KeyError) as e:               # too few swings or indicators: not ready
        cond, cev, facts = "INDETERMINATE", [f"condition not worked out ({type(e).__name__})"], {}
    out.update(condition_4h=cond, condition_4h_evidence=cev[-1:] if cev else [],
               facts_4h={k: (plain(v) if isinstance(v, Decimal) else v) for k, v in facts.items()})
    h1_all = swings(settings, snap.h1.candles, "1h")
    c1, ev1, f1 = condition_on(settings, snap, snap.h1, h1_all, bear, d1)
    exh1 = bool(f1.get("momentum_not_confirming")) and bool(f1.get("rsi_back_inside") or f1.get("band_back_inside"))
    cont1 = bool(f1.get("new_extreme")) and bool(f1.get("histogram_moving_away")) and bool(f1.get("close_beyond_middle"))
    out["recipe_1h"] = {"condition": c1, "exhaustion": exh1, "continuation": cont1,
                        "impulse": f1.get("impulse_start"), "extreme": f1.get("impulse_extreme")}
    since = None
    if facts.get("impulse_start") is not None:
        starts = [s for s in (st.highs if bear else st.lows) if s.describe() == facts["impulse_start"]]
        since = starts[-1].candle_utc if starts else None
    tired, tline = hourly_tiring(settings, snap, bear, since)
    out["tiring"] = {"tiring": tired, "why": tline}
    out["impulse_start_utc"] = _iso(since)
    out["new_extremes"] = bool(facts) and not facts.get("no_new_extreme_hourly", True)
    zs = dest.map_zones(settings, snap, build(settings, store, now), h4f, d1f)
    return out, zs, snap


# ---- one run -------------------------------------------------------------------------------------------------------

def advance(settings: Any, store: Any, market: dict | None, now: datetime, journal: Path | None = None) -> dict:
    """The tracker's step for the market assessment at `now` (after a finished 5-minute candle): the 5-minute touch
    catch-up, the hourly break checks and re-assessment when a new hourly candle has finished, then the phase.
    Returns the new market state; its "assessment" is what is published."""
    from analyser.indicators import last_candles
    market = dict(market or {})
    held = market.get("held")
    events: list[dict] = []
    since = parse_iso(market["m5_checked_until"]) if market.get("m5_checked_until") else None
    fives = [c for c in store.read_range("5m", since or now - timedelta(minutes=15), now)
             if c.end <= now and (since is None or c.start >= since)]
    if since is None:
        fives = fives[-1:]                              # the first run: from the latest finished candle on
    for c in fives:
        before = (held or {}).get("status")
        held = dest.touch(settings, held, c)
        if held and held.get("status") != before:
            events.append({"event": dest.REACHED, "time_utc": held["reached_utc"], "zone": held["zone"],
                           "why": held["reached_how"]})
    if fives:
        market["m5_checked_until"] = _iso(fives[-1].end)
    h1 = last_candles(store, "1h", now, 1)
    h1_end = h1[-1].end if h1 else None
    seen = parse_iso(market["h1_end"]) if market.get("h1_end") else None
    if h1_end is not None and (seen is None or h1_end > seen):
        if seen is not None:
            for c in store.read_range("1h", seen, h1_end):
                if c.start >= seen and c.end <= h1_end:
                    was = (held or {}).get("broken_utc")
                    held = dest.zone_broken(settings, held, c)
                    if held and held.get("broken_utc") and not was:
                        events.append({"event": "zone broken", "time_utc": held["broken_utc"], "zone": held["zone"],
                                       "why": held["broken_how"]})
        facts, zs, snap = hourly_facts(settings, store, now)
        held, evs = dest.update(settings, held, now=now, direction=facts.get("direction", "INDETERMINATE"),
                                condition=facts.get("condition_4h", "INDETERMINATE"),
                                facts={k: v for k, v in (facts.get("facts_4h") or {}).items()},
                                continuation_1h=bool((facts.get("recipe_1h") or {}).get("continuation")),
                                zs=zs, price=snap.price)
        events += evs
        market["hourly"] = facts
        market["h1_end"] = _iso(h1_end)
    facts = market.get("hourly") or {}
    trend = facts.get("trend")
    ended, ended_why = (None, "no trend") if trend is None else \
        analyser_ended(settings, now, "down" if trend == dest.BEARISH else "up",
                       parse_iso(facts["impulse_start_utc"]) if facts.get("impulse_start_utc") else None)
    phase, why = market_phase(direction=facts.get("direction", "INDETERMINATE"), trend=trend,
                              condition_4h=facts.get("condition_4h", "INDETERMINATE"),
                              exhaustion_1h=bool((facts.get("recipe_1h") or {}).get("exhaustion")),
                              tiring=bool((facts.get("tiring") or {}).get("tiring")),
                              new_extremes=bool(facts.get("new_extremes")),
                              destination_status=(held or {}).get("status"), analyser_ended=ended)
    evidence = why + [f"4-hour direction {facts.get('direction')}, condition {facts.get('condition_4h')}",
                      f"1-hour recipe: {(facts.get('recipe_1h') or {}).get('condition')} (exhaustion "
                      f"{bool((facts.get('recipe_1h') or {}).get('exhaustion'))}, continuation "
                      f"{bool((facts.get('recipe_1h') or {}).get('continuation'))})",
                      (facts.get("tiring") or {}).get("why", "tiring not worked out"),
                      f"new extremes in the last {settings.planner.no_new_extreme_hourly_candles} hours: "
                      f"{bool(facts.get('new_extremes'))}", ended_why]
    if held:
        z = held["zone"]
        evidence.append(f"destination {z['low']}-{z['high']} ({z['class']}) {held['status']}"
                        + (f": {held['reached_how']}" if held.get("reached_how") else ""))
    previous = (market.get("assessment") or {}).get("phase")
    if previous != phase:
        events.append({"event": "phase", "time_utc": _iso(now), "phase": phase, "previous": previous, "why": why})
    market["held"] = held
    market["assessment"] = {
        "assessment_utc": _iso(now), "hourly_utc": facts.get("hourly_utc"), "m5_checked_until": market.get("m5_checked_until"),
        "direction": facts.get("direction"), "trend": trend, "phase": phase, "phase_evidence": evidence,
        "destination": None if not held else {k: held.get(k) for k in (
            "zone", "status", "projected_utc", "reached_utc", "reached_how", "broken_utc", "basis", "impulse")},
        "next_destination": (held or {}).get("next"), "termination_candidate": (held or {}).get("termination_candidate"),
        "room_reference": dest.room_reference(held), "turning_areas": (market.get("assessment") or {}).get("turning_areas", []),
        "observe": "market inputs only: no idea, strategy or stop is an input (CL-2)"}
    if journal is not None and events:
        journal.parent.mkdir(parents=True, exist_ok=True)
        with journal.open("a") as f:
            for e in events:
                f.write(json.dumps(e) + "\n")
    market["recent_events"] = (market.get("recent_events", []) + events)[-20:]
    return market


def caught_up(settings: Any, store: Any, assessment: dict, now: datetime) -> tuple[dict, str | None]:
    """For a reader between tracker runs (stp/alignment.py): the tracker's own touch rule over 5-minute candles finished
    since the assessment's last checked candle. A pending destination reached there makes the phase
    DESTINATION_REACHED where nothing of higher precedence holds, and the room reference the next destination. The
    assessment time is unchanged (the same assessment, caught up). Returns (assessment, note or None)."""
    d = assessment.get("destination")
    if not d or d.get("status") != dest.PENDING or not assessment.get("m5_checked_until"):
        return assessment, None
    since = parse_iso(assessment["m5_checked_until"])
    held = {"direction": assessment.get("trend"), "zone": d["zone"], "status": dest.PENDING}
    for c in store.read_range("5m", since, now):
        if c.start < since or c.end > now:
            continue
        held = dest.touch(settings, held, c)
        if held["status"] == dest.REACHED:
            out = dict(assessment, destination=dict(d, status=dest.REACHED, reached_utc=held["reached_utc"],
                                                    reached_how=held["reached_how"]),
                       room_reference=assessment.get("next_destination"))
            if assessment.get("phase") in PHASES and PHASES.index(assessment["phase"]) > PHASES.index(DESTINATION_REACHED):
                out["phase"] = DESTINATION_REACHED
            return out, f"caught up since the assessment: {held['reached_how']}"
    return assessment, None


def tracker_step(keeper: Any, now: datetime) -> None:
    """Called by the tracker (planner/keeper.py, planner/opportunities.py) on every run. While STP_TREND_PHASE is on:
    the market assessment. Off: any assessment left from an earlier run is removed, so nothing reads a frozen one.
    Never stops the tracker (review R1): on any error the assessment is withdrawn (readers then refuse nothing) and
    the tracker's own lifecycle runs as before."""
    import logging
    if not on(keeper.s):
        keeper.state.pop("market", None)
        keeper.state.pop("market_assessment", None)
        return
    try:
        keeper.state["market"] = advance(keeper.s, keeper.store, keeper.state.get("market"), now,
                                         journal=keeper.folder / JOURNAL)
        keeper.state["market_assessment"] = keeper.state["market"]["assessment"]
    except Exception:                                   # noqa: BLE001  logged; the tracker carries on
        logging.getLogger("autobot.planner").exception(
            "STP market assessment failed; withdrawn for this run (nothing is refused on it). The tracker carries on.")
        keeper.state.pop("market_assessment", None)


def usable(settings: Any, assessment: dict | None, now: datetime) -> bool:
    """A reader's freshness test (review R2): an assessment with a known phase, written within the existing
    analyser.out_of_date_after_minutes limit."""
    if not assessment or assessment.get("phase") not in PHASES or not assessment.get("assessment_utc"):
        return False
    try:
        age = now - parse_iso(assessment["assessment_utc"])
    except (ValueError, TypeError):
        return False
    return age <= timedelta(minutes=int(settings.analyser.out_of_date_after_minutes))


def on(settings: Any, name: str = "stp_trend_phase") -> bool:
    return bool(getattr(getattr(settings, "switches", None), name, False))
