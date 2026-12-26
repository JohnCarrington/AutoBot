"""The planner says where, another strategy says when (owner, 23 December 2026). Read only: it reads the planner's
opportunities file (stp/source.py) and never writes it. Three switches, each off if left out:

STP_FIRST_DIRECTION_ONLY ("STP structural should work in the first direction and the reversal should require the
    Bollinger bounce strategy or level reversal strategy."): trading/stp_zone_entry.py never opens a plan the planner
    labels "countertrend reversal" now; the first-direction trade is not closed by price reaching that plan's zone, nor
    by a failed passage at it, but when a Bollinger bounce or a level reversal opens the other way there
    (reversal_zone); the movement ends when that trade closes.
BOLLINGER_BOUNCE_PLANNER_ZONES ("Hourly Bollinger should be on but limited to working with the planner."): the hourly
    Bollinger bounce opens only when its pierce candle's furthest point (its high for a sell, its low for a buy) is
    inside the zone, edges included and no tolerance, of a plan in its direction that was live (WAITING or ACTIVE) at
    the pierce, is still live at the opening and is labelled "countertrend reversal"; nothing when the planner's file
    is missing or out of date (bounce_zone).
LEVEL_REVERSAL_PLANNER_ZONES: each live plan's zone edges and the fixed levels inside it are extra levels for the level
    reversal (zone_levels), read by a rejection watcher of its own (strategies/replay.py), so its existing setups and
    every other strategy's are unchanged. The levels are stp/levels.py's, as Stage B's.

"At the pierce": the plan as it stood when the 5-minute pierce candle finished, from the plan's own dated history.
Out of date: the existing test of stp/authorise.py condition 2 (written no more than [analyser]
out_of_date_after_minutes ago, and marked current by the planner's own run)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from market_structure.dominant import FIRST, REVERSAL
from prices.model import parse_iso, plain
from stp.levels import live, with_stp

COUNTERTREND = "countertrend reversal"                  # the planner's own label (planner/assess.py)


def _on(settings: Any, name: str) -> bool:
    return bool(getattr(getattr(settings, "switches", None), name, False))


def first_direction_only(settings: Any) -> bool:
    return _on(settings, "stp_first_direction_only")


def bounce_on(settings: Any) -> bool:
    return _on(settings, "bollinger_bounce_planner_zones")


def level_reversal_on(settings: Any) -> bool:
    return _on(settings, "level_reversal_planner_zones")


def source_for(settings: Any) -> Any:
    """The planner's live file for the strategies' runner, or None while neither of its two switches is on."""
    if bounce_on(settings) or level_reversal_on(settings):
        from stp.source import FileSource
        return FileSource(settings)
    return None


def countertrend(o: dict | None) -> bool:
    """The plan is the reversal's: by the shared hierarchy (trading/authority.py Owned puts it on every live plan; owner,
    24 December 2026: "ownership must come from the shared assessment"), not by the planner's label. Without the shared
    hierarchy (a replay of candles) the planner's label is all there is."""
    o = o or {}
    return o["shared_role"] == REVERSAL if "shared_role" in o else o.get("opportunity") == COUNTERTREND


def first_direction(o: dict | None) -> bool:
    """The plan is STP structural's own. A plan nobody owns (no dominant direction) is not."""
    o = o or {}
    return o["shared_role"] == FIRST if "shared_role" in o else not countertrend(o)


def not_current(settings: Any, state: dict | None, now: datetime) -> str | None:
    if not state or not isinstance(state.get("opportunities"), list) or not state.get("written_utc"):
        return "the planner's file is missing or unreadable"
    limit = timedelta(minutes=int(settings.analyser.out_of_date_after_minutes))
    if now - parse_iso(state["written_utc"]) > limit:
        return f"the planner's file was last written {state['written_utc']}, more than {limit.seconds // 60} minutes ago"
    if state.get("current") is not True:
        return "the planner's last run is not marked current"
    return None


def zone(o: dict) -> tuple[Decimal, Decimal]:
    return Decimal(str(o["entry_zone"]["low"])), Decimal(str(o["entry_zone"]["high"]))


def as_it_stood(o: dict, before: datetime) -> tuple[str | None, tuple[Decimal, Decimal]]:
    """(status, zone) of a plan just before `before`, from its dated history; (None, ...) before it was created."""
    status, z = None, zone(o)
    created = parse_iso(o["created_utc"]) if o.get("created_utc") else None
    if created is None or created >= before:
        return None, z
    for h in o.get("history") or []:
        if not h.get("time_utc") or parse_iso(h["time_utc"]) >= before:
            continue
        status = h.get("status") or status
        got = (h.get("plan") or {}).get("zone") or {}
        if got.get("low") is not None and got.get("high") is not None:
            z = (Decimal(str(got["low"])), Decimal(str(got["high"])))
    return status, z


def _names(state: dict) -> str:
    return "; ".join(f"{o['trade']} {o['id']} {o['entry_zone']['low']}-{o['entry_zone']['high']} "
                     f"({o.get('opportunity') or 'no label'})" for o in live(state)) or "none"


def bounce_zone(settings: Any, state: dict | None, direction: str, furthest: Decimal, pierce_start: datetime,
                now: datetime) -> tuple[dict | None, str]:
    """BOLLINGER_BOUNCE_PLANNER_ZONES: (the plan, what was read), or (None, why the bounce may not open)."""
    from stp.levels import AUTHORISING
    why = not_current(settings, state, now)
    if why:
        return None, f"{why}: no planner zone for the bounce"
    want = "SELL" if direction == "sell" else "BUY"
    end = pierce_start + timedelta(minutes=5)
    furthest = Decimal(str(furthest))
    point = f"the pierce candle's {'high' if direction == 'sell' else 'low'} {plain(furthest)}"
    for o in live(state):
        if o.get("trade") != want:
            continue
        local = (bool(getattr(getattr(settings, "switches", None), "v115_entry_policy", False))
                 and o.get("shared_hourly_correction_reversal") is True)
        if not countertrend(o) and not local:
            continue
        status, (low, high) = as_it_stood(o, end)
        if status in AUTHORISING and low <= furthest <= high:
            label = COUNTERTREND if countertrend(o) else "hourly correction reversal towards parent"
            return o, f"{point} is inside the live {want} plan {o['id']}'s zone {plain(low)}-{plain(high)} ({label})"
        # A completed pierce can itself cause the next planner run to
        # recognise the reversal. Admit this only when the *same zone* was
        # already live on an opposing plan at that completed pierce, and
        # the later same-direction recommendation is live at entry.
        # Never use a future plan or a newly invented price level.
        created = parse_iso(o["created_utc"]) if o.get("created_utc") else None
        if local and created is not None and end <= created <= now:
            lo, hi = zone(o)
            if lo <= furthest <= hi:
                for previous in state["opportunities"]:
                    if previous.get("trade") == want:
                        continue
                    before, prior_zone = as_it_stood(previous, end)
                    if before in AUTHORISING and prior_zone == (lo, hi):
                        return o, (f"{point} is at the previously live opposite zone {plain(lo)}-{plain(hi)}; "
                                   f"planner recognised the correction reversal {o['id']} after the pierce and before entry")
    return None, (f"{point} is not inside the zone of a {want} plan labelled \"{COUNTERTREND}\" live at the pierce and "
                  f"now (live now: {_names(state)})")


def zone_levels(settings: Any, base: Any, state: dict | None, t: datetime) -> Any:
    """LEVEL_REVERSAL_PLANNER_ZONES: a level list of the live planner zones only, for the 5-minute candle starting at t
    (`base`: the bot's level list, for its other fields). None: no live zone, or the planner's file out of date."""
    if not_current(settings, state, t):
        return None
    end = t + timedelta(minutes=5)
    opps = [o for o in live(state) if o.get("created_utc") and parse_iso(o["created_utc"]) < end]
    if not opps:
        return None
    return with_stp(replace(base, levels=[], groups=[]), state | {"opportunities": opps})


def setup_point(idea: Any) -> Decimal | None:
    """Where a reversal's setup turned: the hourly bounce's pierce candle's furthest point, the 5-minute bounce's setup
    extreme, the level reversal's own level. None for any other strategy."""
    from strategies.common import BOLLINGER_BOUNCE, BOLLINGER_BOUNCE_5M, LEVEL_REVERSAL
    ctx, sell = getattr(idea, "context", None) or {}, idea.direction == "sell"
    got = {BOLLINGER_BOUNCE: ctx.get("pierce_extreme"),
           BOLLINGER_BOUNCE_5M: ctx.get("setup_high" if sell else "setup_low"),
           LEVEL_REVERSAL: ctx.get("level")}.get(idea.strategy)
    return None if got is None else Decimal(str(got))


def reversal_zone(settings: Any, idea: Any, state: dict | None, now: datetime) -> dict | None:
    """STP_FIRST_DIRECTION_ONLY: the live plan in the direction of a bounce or level reversal that has just opened, at
    whose zone its setup turned (edges included); None: it did not open the reversal at a planner zone."""
    p = setup_point(idea)
    if p is None or not_current(settings, state, now):
        return None
    want = "SELL" if idea.direction == "sell" else "BUY"
    for o in live(state):
        low, high = zone(o)
        if o.get("trade") == want and low <= p <= high:
            return o
    return None
