"""STP structural: the Structural Trade Planner's own trades at its own zones (owner, 7 December 2026; design
stp_strategy_design_20261207, revision 3, in the reports repository). Switch STRATEGY_STP_STRUCTURAL, off if left out;
it reads STP's opportunities file (current.json, through stp.source) only, and needs STP_OPPORTUNITIES on.
STP gains no authority over any other strategy: nothing here reads, changes, admits or refuses another strategy's idea
or trade, and Stage B (STP_AUTHORISES_ENTRIES) and the alignment check are not used.

Entry (D-3 a, amended by the owner: the entry zone is a mandatory execution boundary):
  1. a confirmed rejection at a live STP zone in the opportunity's direction: the strategies' own rejection rule
     (rejection/watch.py, design_only, the bounce version, exactly as the Bollinger bounce 5m and the level reversal
     use it), run by this strategy's OWN watcher, whose only levels are the live STP zones' edges and the fixed levels
     STP lists inside them (stp/levels.py); a SELL from a sell setup at a SELL opportunity's zone, a BUY the mirror;
  2. at the trigger, Stage B's own read-only checks for this idea (stp/authorise.py opportunity_check): STP's file
     fresh and current, the rejection candle interacts with the zone, the catch-up shows no zone break, structure break
     or primary destination, the entry not at or beyond the zone-break price; the oldest lineage binds;
  3. the executable price inside the opportunity's entry zone, low to high, both edges included: the BID for a SELL,
     the ASK for a BUY. Checked here at the trigger (entry_check) and again by the order sender immediately before
     the order is sent (orders/sender.py). Outside it: no trade. The zone is never extended (no near-level, spread or
     buffer allowance) and price is never chased: a refused setup is over, and only a new complete confirmed
     rejection makes a new idea. A refusal does not use the key.
The plan is frozen at the trigger (frozen_plan) and travels with the order (the order record's "recovery"), so it
survives a restart:
  * stop (D-4 B): the broker stop at the zone-break price plus STP's stop buffer ([stp_technical]
    stop_buffer_range_share of the H1 average high-low range over [stp_technical] avg_range_candles finished hourly
    candles, at least STP's break-beyond distance; STP's own technical rule); the bot also closes the trade
    at an hourly close at or beyond the zone-break price, and at a 4-hour close at or beyond the structure break
    (structural_break, run by trading/engine.py after each finished candle);
  * take profit (D-5): the broker take profit at the extended destination when there is one, the half at the primary
    destination closed by the bot (trade_manager/manager.py); otherwise the whole at the primary destination;
  * break-even (D-6): the stop to the open price once the intermediate destination is reached; with the half close
    when the intermediate is not before the primary;
  * closed at 20:30 UK every day and 15 minutes before big news (strategies.common, as every other strategy);
  * one trade per key <lineage>#t<n> (D-8; the D-25 test containing the rejection candle), refused by the order
    sender once used; at most one open each way, not counted in the most at once (D-10; safety/rules.py).
Ideas and checks only: it never contacts IG and never places, changes or closes a trade.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from typing import Any

from levels.current import LevelList
from prices.model import plain, uk_short
from rejection.watch import RejectionWatcher
from strategies.common import BUY, SELL, STP_STRUCTURAL, Candidate

AUTHORISING = ("WAITING", "ACTIVE")


def _d(x: Any) -> Decimal:
    return Decimal(str(x))


def _iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def live(state: dict | None) -> list[dict]:
    """The live opportunities (WAITING or Watch & Wait) in STP's file."""
    return [o for o in ((state or {}).get("opportunities") or []) if o.get("status") in AUTHORISING]


def zone_levels(state: dict | None, t: datetime) -> LevelList:
    """The live STP zones as the only levels of this strategy's own watcher (stp/levels.py's own rule)."""
    from stp.levels import with_stp
    return with_stp(LevelList(t, t, None, None, [], []), state)


def source_for(settings: Any) -> Any:
    """STP's file, read only, while STRATEGY_STP_STRUCTURAL is on; None otherwise (nothing is read)."""
    if getattr(getattr(settings, "switches", None), "stp_structural", False):
        from stp.source import FileSource
        return FileSource(settings)
    return None


class StpStructural:
    """This strategy's own rejection watcher at the live STP zones. Give it every finished candle (on_candle); a copy
    (fork) takes the forming one live."""

    def __init__(self, settings: Any, source: Any):
        self.s, self.source = settings, source
        self.watcher = RejectionWatcher(settings, design_only=True)

    def fork(self) -> "StpStructural":
        other = object.__new__(StpStructural)
        other.s, other.source, other.watcher = self.s, self.source, self.watcher.fork()
        return other

    def on_candle(self, c: Any, state: dict | None = None) -> list[Candidate]:
        if state is None and self.source is not None:
            state = self.source.state_at(c.start)
        events = self.watcher.on_candle(c, None, zone_levels(state, c.start))
        opps = live(state)
        out: list[Candidate] = []
        seen: set = set()
        for e in events:
            if e.version != "bounce" or e.kind != "trigger" or (e.time, e.direction) in seen:
                continue
            st = self.watcher.setups[e.setup - 1]
            zones = {tuple(p["zone"]) for p in st.pierced if "zone" in p}
            want = "SELL" if e.direction == SELL else "BUY"
            mine = [o for o in opps if o.get("trade") == want
                    and (_d(o["entry_zone"]["low"]), _d(o["entry_zone"]["high"])) in zones]
            if not mine:
                continue
            seen.add((e.time, e.direction))
            steps = [x.describe() for x in self.watcher.events if x.setup == e.setup and x.kind != "ignored"]
            steps.append("confirmed rejection at the live STP " + want + " zone(s) "
                         + "; ".join(f"{o['id']} {o['entry_zone']['low']}-{o['entry_zone']['high']}" for o in mine))
            out.append(Candidate(STP_STRUCTURAL, SELL if e.direction == SELL else BUY, e.time, e.price, steps,
                                 {"rejection_candle": _iso(st.pierce.start),
                                  "stp_candidates": [o["id"] for o in mine]}))
        return out


def stop_buffer(settings: Any, store: Any, now: datetime) -> Decimal | None:
    """STP's stop buffer (STP's own technical rule): [stp_technical] stop_buffer_range_share of the average high-low of
    the last [stp_technical] avg_range_candles finished hourly candles (chart price), at least STP's
    break-beyond distance (stp.source.break_beyond_pips), rounded up to a tenth of a pip (IG's price step). None
    without enough hourly candles."""
    from analyser.indicators import last_candles
    from stp.source import break_beyond_pips
    t = settings.stp_technical
    side = settings.chart.price
    ppp = Decimal(settings.market.points_per_pip)
    cs = last_candles(store, "1h", now, int(t.avg_range_candles))
    if len(cs) < int(t.avg_range_candles):
        return None
    avg = sum((getattr(c, f"{side}_high") - getattr(c, f"{side}_low") for c in cs), Decimal(0)) / len(cs)
    raw = max(break_beyond_pips(settings) * ppp, Decimal(str(t.stop_buffer_range_share)) * avg)
    return (raw / ppp).quantize(Decimal("0.1"), ROUND_CEILING) * ppp     # IG's tenth of a pip, never inside the line


def frozen_plan(settings: Any, opportunity: dict, key: str, buffer: Decimal, now: datetime) -> dict:
    """The trade's plan, frozen at the trigger: what the order sender, the trade manager and the records use."""
    o = opportunity
    sell = o["trade"] == "SELL"
    ppp = Decimal(settings.market.points_per_pip)
    inv = o.get("invalidation") or {}
    zb = _d(inv["zone_break_close"])
    stop = zb + buffer if sell else zb - buffer
    dest = o.get("destinations") or {}
    price = lambda k: (dest.get(k) or {}).get("price")          # noqa: E731
    lineage, test = key.rsplit("#t", 1)
    out = {"opportunity": o["id"], "lineage": lineage, "test": int(test), "key": key,
           "type": o.get("opportunity"), "trade": o["trade"],
           "zone": [plain(_d(o["entry_zone"]["low"])), plain(_d(o["entry_zone"]["high"]))],
           "zone_break": plain(zb), "structure_break": inv.get("structure_break_close"),
           "stop_buffer_pips": plain((buffer / ppp).quantize(Decimal("0.1"))), "stop_price": plain(stop),
           "intermediate": price("intermediate"), "primary": price("primary"), "extended": price("extended"),
           "planned_utc": _iso(now)}
    return out | projection_plan(settings, o, sell, zb, stop, buffer)


def projection_plan(settings: Any, o: dict, sell: bool, zb: Decimal, stop: Decimal, buffer: Decimal) -> dict:
    """The STP projection uses frozen with the trade (owner, 16 December 2026: design 082760d).
    Nothing when every switch is off (the plan is then exactly as before). From the opportunity's own projection
    record (STP decided; the strategy only copies):
      R2 (STP_TDST_STOP, R2-b): the trade's zone break (its hourly-close test, structural_break) is STP's
         trade_zone_break_close beyond the TDST and the broker stop that plus STP's stop buffer; the published zone
         break and the switch-off stop are kept in "r2" (C4-b: the order sender scales the stake by the two stop
         distances so the money at risk is unchanged);
      R1 (STP_PROJECTED_INTERMEDIATE): the projected-intermediate candidates and the shares (trade_exits picks the PI
         from the fill);
      R3-4 (STP_DEMARK_RISK_EXIT): the DeMark marker's risk level (an hourly close beyond it closes the trade)."""
    sw = getattr(settings, "switches", None)
    on = lambda name: bool(getattr(sw, name, False))                                            # noqa: E731
    proj = o.get("projection") or {}
    out: dict = {}
    r2 = proj.get("r2") or {}
    if on("stp_tdst_stop") and r2.get("applied") and r2.get("trade_zone_break_close") is not None:
        tzb = _d(r2["trade_zone_break_close"])
        out["zone_break"] = plain(tzb)
        out["stop_price"] = plain(tzb + buffer if sell else tzb - buffer)
        out["r2"] = {"tdst": r2.get("tdst"), "timeframe": r2.get("timeframe"), "published_zone_break": plain(zb),
                     "stop_price_switch_off": plain(stop), "reward_to_risk": r2.get("reward_to_risk")}
    if on("stp_projected_intermediate"):
        cfg = settings.stp_projection
        out["r1"] = {"candidates": ((proj.get("uses") or {}).get("R1") or {}).get("pi_candidates") or [],
                     "pi_share": str(cfg.projected_intermediate_close_share),
                     "primary_share": str(cfg.primary_close_share), "stop_buffer": plain(buffer)}
    m = proj.get("demark_marker")
    if on("stp_demark_risk_exit") and m and m.get("risk") is not None and m.get("risk_intact"):
        out["demark_risk"] = {"price": m["risk"], "timeframe": m["timeframe"], "completed_utc": m.get("completed_utc")}
    return out


def _spread(tick: Any, partial: Any, q: Any) -> Decimal:
    """The spread at the trigger: the tick's, else the forming candle's close, else the quote's."""
    if tick is not None and getattr(tick, "buy", None) is not None and getattr(tick, "sell", None) is not None:
        return Decimal(str(tick.buy)) - Decimal(str(tick.sell))
    if partial is not None:
        return Decimal(str(partial.buy_close)) - Decimal(str(partial.sell_close))
    return Decimal(str(q[1])) - Decimal(str(q[0]))


def take_profit_level(plan: dict) -> Decimal:
    """The broker take profit: the extended destination when there is one (the half closes at the primary), else the
    primary destination (D-5)."""
    return _d(plan["extended"]) if plan.get("extended") else _d(plan["primary"])


def executable(direction: str, bid: Decimal, offer: Decimal) -> tuple[str, Decimal]:
    """The price an order opens at: the bid for a sell, the ask (offer) for a buy."""
    return ("bid", Decimal(str(bid))) if direction == SELL else ("ask", Decimal(str(offer)))


def outside_zone(plan: dict, direction: str, bid: Decimal, offer: Decimal) -> str | None:
    """Why the executable price is outside the entry zone (both edges inside), or None when it is inside. The zone is
    the plan's, exactly as STP published it: never extended."""
    low, high = _d(plan["zone"][0]), _d(plan["zone"][1])
    name, price = executable(direction, bid, offer)
    if low <= price <= high:
        return None
    return (f"the {name} {plain(price)} is outside the entry zone {plain(low)}-{plain(high)}: not opened (the entry "
            f"zone is a mandatory execution boundary; it is not extended and price is not chased)")


@dataclass
class Entry:
    ok: bool
    reasons: list[str] = field(default_factory=list)
    plan: dict | None = None
    steps: list[str] = field(default_factory=list)


def entry_check(settings: Any, store: Any, idea: Any, now: datetime, source: Any, quote: Any,
                partial: Any = None, tick: Any = None) -> Entry:
    """The strategy's own check at the trigger: STP's opportunity (Stage B's read-only checks), the frozen plan, and
    the executable price inside the entry zone. `quote`: the current (bid, offer), or None."""
    from stp.authorise import opportunity_check
    if not getattr(settings.switches, "stp_opportunities", False):
        return Entry(False, ["STP structural needs STP_OPPORTUNITIES on (STP's opportunities are not tracked)"])
    v = opportunity_check(settings, store, idea, now, source, partial, tick)
    if not v.allowed:
        return Entry(False, list(v.reasons))
    o = v.opportunity
    buffer = stop_buffer(settings, store, now)
    if buffer is None:
        return Entry(False, [f"not enough finished hourly candles for STP's stop buffer "
                             f"({settings.stp_technical.avg_range_candles} needed)"])
    plan = frozen_plan(settings, o, v.stp_key, buffer, now)
    q = quote() if callable(quote) else quote
    if not q:
        return Entry(False, ["no current price: the entry zone cannot be checked"], plan)
    # design 10.2 row 1: the trigger price itself inside the zone on the executable side (the trigger is the chart's
    # sell price: the bid; a BUY's ask is the trigger plus the spread at the trigger), so a confirmation late at its
    # trigger is not taken when price comes back later (a finished candle after a gap in the price stream)
    spread = _spread(tick, partial, q)
    trig = Decimal(str(idea.entry_price))
    late = outside_zone(plan, idea.direction, trig, trig + spread)
    if late:
        return Entry(False, [f"at the trigger: {late}"], plan)
    why = outside_zone(plan, idea.direction, q[0], q[1])
    if why:
        return Entry(False, [why], plan)
    name, price = executable(idea.direction, q[0], q[1])
    steps = [f"STP structural: {o['trade']} opportunity {o['id']} ({o.get('opportunity') or 'unlabelled'}, "
             f"{o.get('label') or o.get('status')}), zone {plan['zone'][0]}-{plan['zone'][1]}, key {plan['key']}; "
             f"the {name} {plain(price)} is inside the zone; stop {plan['stop_price']} (zone break "
             f"{plan['zone_break']} + {plan['stop_buffer_pips']} pips), take profit {plain(take_profit_level(plan))}"
             + (f", half at the primary {plan['primary']}" if plan.get("extended") else "")
             + (f", break-even from the intermediate {plan['intermediate']}" if plan.get("intermediate") else "")]
    return Entry(True, [], plan, steps)


def structural_break(settings: Any, store: Any, plan: dict, opened_at: datetime, now: datetime) -> str | None:
    """After entry (design 2.3, 2.6): the first hourly candle finished after the trade opened (the hour it opened in
    included) that closed at or beyond the plan's zone-break price, or 4-hour candle at or beyond its structure break
    (chart price, as STP). None while neither has happened."""
    side = settings.chart.price
    sell = plan["trade"] == "SELL"
    checks = [("1h", "hourly", plan.get("zone_break")), ("4h", "4-hour", plan.get("structure_break"))]
    if plan.get("demark_risk"):                      # R3-4 (STP_DEMARK_RISK_EXIT; frozen only with it on): 082760d
        checks.append(("1h", "hourly", plan["demark_risk"]["price"]))
    for k, (tf, name, level) in enumerate(checks):
        if level is None:
            continue
        lv = _d(level)
        span = timedelta(hours=1 if tf == "1h" else 4)
        for c in store.read_range(tf, opened_at - span, now):
            if c.end <= opened_at or c.end > now:
                continue
            close = getattr(c, f"{side}_close")
            if (close >= lv) if sell else (close <= lv):
                what = ("zone break" if tf == "1h" else "structure break") if k < 2 else \
                    f"DeMark risk level ({plan['demark_risk']['timeframe']} setup 9: the turn thesis failed)"
                return (f"STP's {what}: the {uk_short(c.start)} {name} candle closed at {plain(close)}, at or "
                        f"{'above' if sell else 'below'} {plain(lv)} (opportunity {plan['opportunity']})")
    return None


def trade_exits(settings: Any, direction: str, fill: Decimal, plan: dict) -> dict:
    """The trade manager's targets for an STP structural trade (trade_manager/manager.py plan(), `exits`), in pips from
    its fill on the price it closes on: the take profit at the extended destination with the half close at the
    primary, or the take profit at the primary without an extended destination (D-5); break-even from the
    intermediate destination when it lies ahead of the fill and before the primary, otherwise with the half close
    (D-6). Nothing else moves its stop: the emerging-trend ladder is left out (D-5, D-6; review of cb29b47).

    The exit corrections (owner, 9 December 2026: D-1 to D-8; stp_structural_exit_corrections_design_20261209), each
    behind its own switch, off if left out (all three off: exactly the above):
      * STP_SPREAD_AWARE_EXITS (D-1, D-2): a SELL's destinations count as reached when the BID reaches them, the price
        STP draws them on ("targets_on_chart"); the trade manager then closes at market, at the ask quoted then. A buy
        already closes on the bid: unchanged, its final target left to IG's take profit;
      * STP_SINGLE_TARGET_PROTECTION (D-3, D-4): only when the plan gives no break-even (no extended destination, the
        intermediate not before the primary), break-even once half way from the fill to the primary, on the bid
        ("break_even_on_chart");
      * STP_BREAK_EVEN_STEPPING (D-5, D-6, D-7): its stop moves wait for room inside IG's minimum stop distance
        instead of failing ("room_wait")."""
    ppp = Decimal(settings.market.points_per_pip)
    fill = Decimal(str(fill))
    away = lambda price: ((fill - _d(price)) if direction == SELL else (_d(price) - fill)) / ppp   # noqa: E731
    primary = away(plan["primary"])
    tp, half = (away(plan["extended"]), primary) if plan.get("extended") else (primary, None)
    inter = away(plan["intermediate"]) if plan.get("intermediate") else None
    if inter is not None and Decimal(0) < inter < primary:
        be = inter
    elif half is not None and half > 0:
        be = half
    else:
        be = None
    out = {"take_profit_pips": tp, "half_at_pips": half, "break_even_after": be, "ladder": False}
    sw = getattr(settings, "switches", None)
    on = lambda name: bool(getattr(sw, name, False))                                                # noqa: E731
    if direction == SELL and on("stp_spread_aware_exits"):
        out["targets_on_chart"] = True
    if be is None and not plan.get("extended") and primary > 0 and on("stp_single_target_protection"):
        out["break_even_after"] = primary / 2
        out["break_even_on_chart"] = True
    if on("stp_break_even_stepping"):
        out["room_wait"] = True
    r1 = plan.get("r1")
    if r1 is not None and on("stp_projected_intermediate"):
        out |= projected_intermediate_exits(settings, direction, fill, plan, r1, primary, tp)
    return out


def projected_intermediate_exits(settings: Any, direction: str, fill: Decimal, plan: dict, r1: dict,
                                 primary: Decimal, tp: Decimal) -> dict:
    """R1 (owner, 16 December 2026: 082760d decision A, thirds and structural protection). The projected
    intermediate (PI): the nearest of the plan's candidates at least STP's stop buffer beyond the fill and at least the
    stop buffer short of the primary (both in pips from the fill). With a PI:
      1. at the PI: close [stp_projection] projected_intermediate_close_share of the original stake; break-even;
      2. after an hourly close at least break_beyond_pips beyond the PI: the stop to the PI less the stop buffer
         (the trade manager's hourly step; never backwards);
      3. at the primary: close [stp_projection] primary_close_share of the original stake when there is an extended
         destination (the rest to the take profit at the extended); without one, the rest at the primary (the take
         profit, as D-5);
    replacing D-5's half at the primary and D-6's break-even for this trade. No PI: nothing changes (recorded)."""
    from stp.source import break_beyond_pips
    ppp = Decimal(settings.market.points_per_pip)
    buf = _d(r1["stop_buffer"]) / ppp
    away = lambda price: ((fill - _d(price)) if direction == SELL else (_d(price) - fill)) / ppp   # noqa: E731
    chosen = None
    for c in r1.get("candidates") or []:
        d = away(c["price"])
        if d >= buf and d <= primary - buf:
            chosen = (c, d)
            break
    if chosen is None:
        return {"projected_intermediate": None,
                "projected_intermediate_note": "no projected intermediate at least the stop buffer beyond the fill and "
                                               "short of the primary: D-5/D-6 unchanged"}
    c, d = chosen
    parts = [{"step": "projected intermediate", "at_pips": d, "share": _d(r1["pi_share"]), "break_even": True,
              "protect": {"level": c["price"], "beyond_pips": _d(break_beyond_pips(settings)),
                          "buffer_pips": buf}}]
    if plan.get("extended"):
        parts.append({"step": "primary", "at_pips": primary, "share": _d(r1["primary_share"]), "break_even": False})
    return {"projected_intermediate": c, "partials": parts, "half_at_pips": None, "break_even_after": d,
            "take_profit_pips": tp}
