"""The planner's assessment at one moment: direction, condition, opportunity, zone, destinations, invalidation
(Structural Trade Planner V1; approved 17 November 2026; OBSERVE ONLY: it decides nothing about any trade).

Written for a BEARISH market; BULLISH is the mirror image throughout.

DIRECTION (D-03, P-B10/B11): the 4-hour structure decides.
  BEARISH       lower highs and lower lows, and no confirmed 4-hour close above the last lower high since;
  BULLISH       the mirror image;
  TRANSITIONAL  the structure is still down (up) but a confirmed 4-hour close went beyond the last opposite swing;
  NEUTRAL       mixed swings, or too few.
  The structure used is planner/structure.py dominant_structure (candidate C, owner's approval of 19 November 2026):
  the observed swings, except that a wick-only sweep of an established trend is "unresolved" (NEUTRAL) until a
  confirmed 4-hour close beyond the last swing on the other side rejects it (the trend is restored); a confirmed
  close beyond the swept swing makes the higher high (lower low) real and the observed mixed sequence stands.
  Daily and weekly are context (shown, never deciding). The 4-hour EMA100 slope (P-D1) and EMA stack support.

CONDITION (D-10; FC-12; P-D6, P-D9), from the 4-hour RSI 3, MACD 35/45/30 and Bollinger (P-D7: the 4-hour decides).
The current impulse runs from the last confirmed 4-hour swing high to now (P-D8); its extreme includes the hourly
candles finished since the last 4-hour candle.
  REVERSAL_RISK      the 4-hour MACD line CROSSING above zero during the current 4-hour structure (it was below zero
                     at some 4-hour close since the structure's first swing and is above it now), or a confirmed
                     daily break upwards. A MACD line still above zero from before the downtrend (it has not yet
                     fallen below zero since the structure began) is recorded as momentum not yet confirming the
                     structure: supporting evidence only, never a veto (correction of 17 November 2026: the approved
                     D-10 wording is "crossing", and the 4-hour structure is the directional authority);
  CORRECTION_ACTIVE  after the impulse low: an hourly close above the hourly Bollinger middle, or an hourly swing low
                     above the impulse low (structure still bearish);
  CORRECTION_LIKELY  EXHAUSTION, and none of the last planner.no_new_extreme_hourly_candles (3) hourly candles made a
                     new low;
  EXHAUSTION         a new low in the impulse (below the swing low before it), and momentum not confirming it (the
                     4-hour histogram rising towards zero for planner.macd_weakening_candles (3) candles in a row while
                     below zero, or a higher MACD line at the new low than at the previous swing low), and at least one
                     of: RSI 3 back above its lower line after being below it in the impulse; a 4-hour close back inside
                     the lower band after a close below it in the impulse;
  CONTINUATION       a new low in the impulse, the histogram below zero and falling, the close below the middle band;
  INDETERMINATE      otherwise, or the 4-hour MACD, RSI or Bollinger not warmed up. "Otherwise" (data ready, no recipe
                     matched) is marked condition_unclassified: it stops a NEW recommendation, but a live one keeps
                     its structural basis and is kept (planner/keeper.py; owner's approval of 19 November 2026).
OPPORTUNITY TYPE (D-16, modified; FC-04 exactly, owner's R1 of 17 November 2026): a label only, by condition class:
"healthy-trend pullback" for CONTINUATION; "corrective reversal" for EXHAUSTION, CORRECTION_LIKELY or
CORRECTION_ACTIVE. Zone choice, invalidation and everything else are the same for both. No
opportunity in REVERSAL_RISK or INDETERMINATE, or when the direction is not BEARISH or BULLISH.

REACHABILITY (D-14 modified, D-15; FC-03): for each resistance zone above price (or containing it):
  UNLIKELY  wholly above the last 4-hour lower high (reaching it would break the structure);
  NEAR      price inside it, or no more than rejection.near_level_within_pips (3) below it;
  EXTENDED  a Major zone lies in between;
  PLAUSIBLE otherwise.
  Distance (pips and ADR) and today's remaining room are recorded as context only; ADR never rules a zone out.
ENTRY ZONE (D-16, FC-03): among NEAR or PLAUSIBLE zones of at least planner.min_entry_class: the strongest class;
if tied, the nearer. Reference entry: the zone's most significant level (D-17).
DESTINATIONS (D-18, D-19): the support zones below the entry zone, nearest first: intermediate = the first; primary =
the first Major; extended = the next Major. Each at the zone's near edge (its top, for a sell). No primary: no
recommendation. Since 9210ca5 (owner, 20 November 2026) zones are not clipped to the 150-pip round-number radius, so
no distance limit applies to destinations; the primary's distance (pips and ADR) is recorded as context only.
INVALIDATION (D-20, FC-02): an hourly close at least planner.break_beyond_pips (3) above the zone top; a 4-hour
close at least 3 pips above the last lower high; the 4-hour direction no longer BEARISH; price reaching the primary
destination before the zone.
Missing data or indicators: no recommendation, with the reason (D-27). Nothing is guessed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from planner.measure import Snapshot, cl, hi, lo, op, pips, ppp, side_of, snapshot
from planner.structure import DOWN, MIXED, UP, Structure, dominant_structure, structure, swings, threshold_misses
from planner.zones import CLASS_RANK, MAJOR, Zone, ahead, interacts, label, level_map, reached, zones
from planner.projection import stp as _projection
from prices.model import UK, plain, uk_short

BULLISH, BEARISH, NEUTRAL, TRANSITIONAL, INDETERMINATE_DIR = "BULLISH", "BEARISH", "NEUTRAL", "TRANSITIONAL", "INDETERMINATE"
CONTINUATION, EXHAUSTION, CORRECTION_LIKELY, CORRECTION_ACTIVE, REVERSAL_RISK, INDETERMINATE = (
    "CONTINUATION", "EXHAUSTION", "CORRECTION_LIKELY", "CORRECTION_ACTIVE", "REVERSAL_RISK", "INDETERMINATE")
NEAR, PLAUSIBLE, EXTENDED, UNLIKELY = "NEAR", "PLAUSIBLE", "EXTENDED", "UNLIKELY"
CORRECTIVE, PULLBACK = "corrective reversal", "healthy-trend pullback"
OPPORTUNITY_CLASSES = (CONTINUATION, EXHAUSTION, CORRECTION_LIKELY, CORRECTION_ACTIVE)


@dataclass
class Plan:
    """Everything the planner concluded at one moment (as_of), with the evidence."""
    pair: str
    as_of: datetime
    market_data_utc: datetime | None
    fresh: bool
    direction: str
    direction_evidence: list[str]
    condition: str
    condition_evidence: list[str]
    opportunity: str | None = None
    trade: str | None = None                    # "SELL" or "BUY"
    expected_movement: str | None = None
    zone: Zone | None = None
    reachability: str | None = None
    selection_reason: str = ""
    destinations: dict = field(default_factory=dict)        # intermediate / primary / extended
    invalidation: dict = field(default_factory=dict)
    observations: dict = field(default_factory=dict)
    candidates: list[dict] = field(default_factory=list)    # every zone looked at, and why it won or lost
    alternative: dict | None = None
    no_recommendation: str | None = None
    warming_up: list[str] = field(default_factory=list)
    threshold_misses: list[dict] = field(default_factory=list)
    h4_last_swing: dict | None = None
    destination_reached: dict | None = None     # D-1 correction: the primary destination was already reached
    condition_unclassified: bool = False        # INDETERMINATE only because no class recipe matched (data ready)
    structure: dict | None = None               # reporting only: every level, zone and swing the plan saw
    # STP_BIDIRECTIONAL (owner, 24 November 2026; OD-06, OD-16): a plan for one direction; the 4-hour direction is
    # context: "with" or "against" it, or "none (NEUTRAL)" etc. None: the plan in the 4-hour direction (as before).
    relation_to_h4: str | None = None
    # The STP projection uses (owner, 16 December 2026: 082760d; planner/projection/stp.py): the context, written as
    # "projection" (the F4 record block) only when a projection switch is on.
    projection_ctx: Any = None

    @property
    def recommends(self) -> bool:
        return self.no_recommendation is None and self.zone is not None

    def as_dict(self) -> dict:
        z = self.zone
        return {
            "pair": self.pair, "as_of_utc": _iso(self.as_of), "market_data_utc": _iso(self.market_data_utc),
            "fresh": self.fresh, "dominant_direction": self.direction, "direction_evidence": self.direction_evidence,
            "condition": self.condition, "condition_evidence": self.condition_evidence,
            "opportunity": self.opportunity, "trade": self.trade, "expected_movement": self.expected_movement,
            "entry_zone": None if z is None else z.as_dict(),
            "reference_entry": None if z is None or z.reference is None else
            {"price": plain(z.reference.price), "level": z.reference.name},
            "reachability": self.reachability, "selection_reason": self.selection_reason,
            "destinations": self.destinations, "invalidation": self.invalidation, "observations": self.observations,
            "candidates": self.candidates, "alternative": self.alternative,
            "no_recommendation": self.no_recommendation, "warming_up": self.warming_up,
            "threshold_misses": self.threshold_misses, "h4_last_swing": self.h4_last_swing,
            "destination_reached": self.destination_reached, "structure": self.structure,
            "condition_unclassified": self.condition_unclassified,
        } | ({"relation_to_h4": self.relation_to_h4} if self.relation_to_h4 is not None else {}) | (
            {} if self.projection_ctx is None else {"projection": _projection.block(self.projection_ctx)})


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.strftime("%Y-%m-%dT%H:%M:%SZ")


# ---- direction -----------------------------------------------------------------------------------------------------

def direction(settings: Any, st: Structure) -> tuple[str, list[str]]:
    ev = [f"4-hour structure: {st.why}"]
    if st.sequence == MIXED:
        return NEUTRAL, ev
    if st.broken is not None:
        way, c, sw = st.broken
        ev.append(f"confirmed 4-hour close {plain(cl(c, side_of(settings)))} ({uk_short(c.start)}) "
                  f"{'above' if way == UP else 'below'} the last swing {sw.kind} {plain(sw.price)}: structure broken")
        return TRANSITIONAL, ev
    return (BEARISH if st.sequence == DOWN else BULLISH), ev


# ---- helpers in the dominant direction -------------------------------------------------------------------------------
# For a BEARISH market "further" means lower; the code below works in that orientation via these helpers.

def _further(bear: bool, a: Decimal, b: Decimal) -> bool:
    """a is further in the dominant direction than b (lower for bearish, higher for bullish)."""
    return a < b if bear else a > b


def _extreme(bear: bool, c: Any, side: str) -> Decimal:
    return lo(c, side) if bear else hi(c, side)


def _counter_extreme(bear: bool, c: Any, side: str) -> Decimal:
    return hi(c, side) if bear else lo(c, side)


# ---- condition -----------------------------------------------------------------------------------------------------

def condition(settings: Any, snap: Snapshot, st: Structure, d1: Structure, h1_swings: list) -> tuple[str, list[str], dict]:
    side = side_of(settings)
    h4, h1 = snap.h4, snap.h1
    missing = [n for n in ("MACD", "RSI", "Bollinger") if not h4.ready(n)]
    if missing:
        return INDETERMINATE, [f"4-hour {', '.join(missing)} not warmed up"], {}
    bear = st.sequence == DOWN
    lower_line, upper_line = Decimal(settings.indicators.rsi_lower_line), Decimal(settings.indicators.rsi_upper_line)
    cs = h4.candles
    start = (st.highs if bear else st.lows)[-1]                 # the last confirmed opposite swing: impulse start
    impulse = cs[start.index + 1:]
    if not impulse:
        return INDETERMINATE, ["no 4-hour candle since the last confirmed opposite swing"], {}
    later_h1 = [c for c in h1.candles if c.start >= cs[-1].end]
    pool = list(impulse) + later_h1
    ext_c = min(pool, key=lambda c: lo(c, side)) if bear else max(pool, key=lambda c: hi(c, side))
    if ext_c.timeframe == "4h":                                 # the hourly candle inside it that made the extreme
        inner = [c for c in h1.candles if ext_c.start <= c.start < ext_c.end]
        if inner:
            ext_h1 = min(inner, key=lambda c: lo(c, side)) if bear else max(inner, key=lambda c: hi(c, side))
        else:
            ext_h1 = ext_c
    else:
        ext_h1 = ext_c
    ext = _extreme(bear, ext_c, side)
    before = [s for s in (st.lows if bear else st.highs) if s.candle_utc < start.candle_utc]
    prev = before[-1] if before else None
    new_extreme = prev is not None and _further(bear, ext, prev.price)
    hist = [h4.macd[c.start].histogram for c in cs if c.start in h4.macd]
    line_now = h4.macd[cs[-1].start].line
    n = settings.planner.macd_weakening_candles
    toward = len(hist) > n and all((hist[-k] > hist[-k - 1]) if bear else (hist[-k] < hist[-k - 1]) for k in range(1, n + 1))
    weakening = toward and (hist[-1] < 0 if bear else hist[-1] > 0)
    away = len(hist) >= 2 and ((hist[-1] < hist[-2] and hist[-1] < 0) if bear else (hist[-1] > hist[-2] and hist[-1] > 0))
    divergence = False
    if new_extreme and ext_c.start in h4.macd and prev is not None and prev.candle_utc in h4.macd:
        a, b = h4.macd[ext_c.start].line, h4.macd[prev.candle_utc].line
        divergence = (a > b) if bear else (a < b)
    rsi_imp = [h4.rsi[c.start] for c in impulse if c.start in h4.rsi]
    rsi_now = h4.rsi.get(cs[-1].start)
    rsi_back = bool(rsi_imp) and rsi_now is not None and (
        (any(r < lower_line for r in rsi_imp) and rsi_now >= lower_line) if bear else
        (any(r > upper_line for r in rsi_imp) and rsi_now <= upper_line))
    band_now = h4.band.get(cs[-1].start)
    outside = [c for c in impulse if c.start in h4.band and (
        cl(c, side) < h4.band[c.start].lower if bear else cl(c, side) > h4.band[c.start].upper)]
    band_back = bool(outside) and band_now is not None and (
        cl(cs[-1], side) >= band_now.lower if bear else cl(cs[-1], side) <= band_now.upper)
    beyond_mid = band_now is not None and (cl(cs[-1], side) < band_now.middle if bear else cl(cs[-1], side) > band_now.middle)
    k = settings.planner.no_new_extreme_hourly_candles
    lastk = h1.candles[-k:]
    no_new = len(lastk) == k and all(_further(bear, ext, _extreme(bear, c, side)) for c in lastk)
    after_ext = [c for c in h1.candles if c.start > ext_h1.start]
    h1_mid_cross = [c for c in after_ext if c.start in h1.band and (
        cl(c, side) > h1.band[c.start].middle if bear else cl(c, side) < h1.band[c.start].middle)]
    h1_turn = [s for s in h1_swings if s.kind == ("low" if bear else "high") and s.candle_utc >= (after_ext[0].start if after_ext else snap.as_of)
               and _further(bear, ext, s.price)]
    daily_against = d1.broken is not None and d1.broken[0] == (UP if bear else DOWN)
    word = "low" if bear else "high"
    facts = {"impulse_start": start.describe(), "impulse_extreme": plain(ext), "impulse_extreme_utc": _iso(ext_c.start),
             "new_extreme": new_extreme, "histogram_weakening": weakening, "histogram_moving_away": away,
             "divergence": divergence, "rsi_back_inside": rsi_back, "band_back_inside": band_back,
             "close_beyond_middle": beyond_mid, "no_new_extreme_hourly": no_new,
             "impulse_size_points": abs(start.price - ext)}
    ev = [f"impulse from the {start.describe()} to the {word} {plain(ext)} ({uk_short(ext_c.start)})",
          (f"new {word}: {plain(ext)} beyond the previous swing {word} {plain(prev.price)}" if new_extreme else
           f"no new {word} beyond the previous swing {word}" + (f" {plain(prev.price)}" if prev else " (none)")),
          f"4-hour MACD line {plain(line_now.quantize(Decimal('0.01')))}, histogram {plain(hist[-1].quantize(Decimal('0.01')))}"
          + (f", moving towards zero for {n} candles (momentum weakening)" if weakening else
             ", moving away from zero" if away else ""),
          f"4-hour RSI {plain(rsi_now.quantize(Decimal('0.1')))}" + (" (back inside its line after the impulse)" if rsi_back else "")]
    if divergence:
        ev.append(f"divergence: MACD line higher at the new {word} than at the previous swing {word}" if bear else
                  f"divergence: MACD line lower at the new {word} than at the previous swing {word}")
    if band_back:
        ev.append("4-hour close back inside the Bollinger band after closing outside it in the impulse")
    exhausted_momentum = new_extreme and (weakening or divergence)
    exhaustion = exhausted_momentum and (rsi_back or band_back)
    facts["momentum_not_confirming"] = exhausted_momentum
    crossed, not_yet = macd_against(h4, st, bear)
    facts["macd_crossed_against"], facts["macd_not_yet_confirming"] = crossed, not_yet
    if not_yet:
        ev.append(f"4-hour MACD line still {'above' if bear else 'below'} zero: momentum has not yet confirmed the new "
                  f"4-hour {'down' if bear else 'up'}trend (supporting evidence only, not a veto)")
    if crossed or daily_against:
        why = []
        if crossed:
            why.append(f"the 4-hour MACD line crossed {'above' if bear else 'below'} zero during this 4-hour "
                       f"{'down' if bear else 'up'}trend")
        if daily_against:
            why.append(f"a confirmed daily close {'above' if bear else 'below'} the last daily swing")
        return REVERSAL_RISK, ev + ["reversal risk: " + "; ".join(why)], facts
    if h1_mid_cross or h1_turn:
        what = (f"an hourly close {'above' if bear else 'below'} the hourly Bollinger middle "
                f"({uk_short(h1_mid_cross[0].start)})" if h1_mid_cross else f"an hourly swing {h1_turn[0].kind} {plain(h1_turn[0].price)}")
        return CORRECTION_ACTIVE, ev + [f"correction under way: {what} after the impulse {word}, 4-hour structure intact"], facts
    if exhaustion and no_new:
        return CORRECTION_LIKELY, ev + [f"exhaustion, and no new {word} in the last {k} hourly candles"], facts
    if exhaustion:
        return EXHAUSTION, ev + ["exhaustion: a new extreme that momentum does not confirm"], facts
    if new_extreme and away and beyond_mid:
        return CONTINUATION, ev + [f"continuation: new {word}s, momentum building, close {'below' if bear else 'above'} the middle band"], facts
    facts["unclassified"] = True     # data ready, no class recipe matched (not "data not ready"): 19 November 2026
    return INDETERMINATE, ev + ["the evidence does not fit one condition"], facts


def choose_zone(settings: Any, zs: list[Zone], price: Decimal, bear: bool, last_opp: Any, adr: Decimal) -> tuple[list, list]:
    """Reachability of every candidate entry zone and which qualify (D-14 modified, D-15, D-16; FC-03).
    Returns (looked, good): each (zone, reachability, distance in points, info), nearest first; `good` sorted best
    first: the strongest class, then the nearer. Distance and ADR are recorded only."""
    near = Decimal(settings.rejection.near_level_within_pips) * ppp(settings)
    cands = [z for z in zs if z.low >= price - near or z.low <= price <= z.high] if bear else \
        [z for z in zs if z.high <= price + near or z.low <= price <= z.high]
    cands = sorted(cands, key=lambda z: abs((z.low if bear else z.high) - price))
    min_rank = CLASS_RANK[settings.planner.min_entry_class]
    looked, good = [], []
    for z in cands:
        inside = z.low <= price <= z.high
        dist = Decimal(0) if inside else max(Decimal(0), (z.low - price) if bear else (price - z.high))
        if (bear and z.low > last_opp.price) or (not bear and z.high < last_opp.price):
            reach = UNLIKELY
        elif inside or dist <= near:
            reach = NEAR
        elif any(o.klass == MAJOR and o is not z and ((price < o.low and o.high < z.low) if bear else (z.high < o.low and o.high < price))
                 for o in zs):
            reach = EXTENDED
        else:
            reach = PLAUSIBLE
        why = []
        if CLASS_RANK[z.klass] < min_rank:
            why.append(f"{z.klass} is below the minimum class {settings.planner.min_entry_class}")
        if reach not in (NEAR, PLAUSIBLE):
            why.append({UNLIKELY: f"beyond {reference_words(last_opp)}",
                        EXTENDED: "a Major zone lies in between"}[reach])
        info = {"reachability": reach, "distance_pips": plain(pips(settings, dist)),
                "distance_adr": plain((dist / adr).quantize(Decimal("0.01"))), "tests": z.tests,
                "rejected_because": "; ".join(why) or None}
        looked.append((z, reach, dist, info))
        if not why:
            good.append((z, reach, dist, info))
    good.sort(key=lambda x: (-CLASS_RANK[x[0].klass], x[2]))
    return looked, good


@dataclass(frozen=True)
class ObservedExtreme:
    """STP_OBSERVED_EXTREME_REFERENCE: the furthest price observed beyond the last confirmed 4-hour swing on a plan's
    side, since that swing's candle. Used in place of the swing for reachability and the structure break only; it is
    never a confirmed swing (no direction, structure or condition reads it)."""
    kind: str                       # "high" or "low", as the swing it stands in for
    price: Decimal
    candle_utc: datetime            # the confirmed swing's candle (the start of the observation)
    confirmed_price: Decimal        # the confirmed swing it replaces
    observed: bool = True


def observed_extreme_on(settings: Any) -> bool:
    return bool(getattr(getattr(settings, "switches", None), "stp_observed_extreme_reference", False))


def reference_words(ref: Any) -> str:
    """The structural reference in words. A confirmed swing reads exactly as before the switch existed."""
    if getattr(ref, "observed", False):
        return (f"the observed {ref.kind} {plain(ref.price)} (price is beyond the last confirmed 4-hour swing "
                f"{ref.kind} {plain(ref.confirmed_price)}; not a confirmed swing)")
    return f"the last 4-hour swing {ref.kind} {plain(ref.price)}"


def structural_reference(settings: Any, snap: Snapshot, conf: Any, bear: bool) -> tuple[Any, dict]:
    """(reference, record) for a one-direction plan, with STP_OBSERVED_EXTREME_REFERENCE on (owner, 15 December 2026;
    Bi of autobot_reports 76f370f). `conf` is the last confirmed 4-hour swing on the plan's side (a SELL: the last
    swing high; a BUY: the last swing low). While the price is beyond it (a SELL: above; a BUY: below), the reference
    is the observed extreme: the highest high (SELL) or lowest low (BUY) of the finished 4-hour candles from the
    swing's own candle, the finished hourly candles after the last of them, and the price itself. Otherwise the
    confirmed swing, unchanged. Uses only candles finished at the plan's time. Swing confirmation is not touched."""
    side = side_of(settings)
    price = snap.price
    record = {"basis": "confirmed swing", "kind": conf.kind, "price": plain(conf.price),
              "confirmed_swing": plain(conf.price), "confirmed_swing_candle_utc": _iso(conf.candle_utc)}
    if not ((price > conf.price) if bear else (price < conf.price)):
        return conf, record
    h4 = [c for c in snap.h4.candles if c.start >= conf.candle_utc]
    after = h4[-1].end if h4 else conf.candle_utc
    cs = h4 + [c for c in snap.h1.candles if c.start >= after]
    ext = max([hi(c, side) for c in cs] + [price]) if bear else min([lo(c, side) for c in cs] + [price])
    ref = ObservedExtreme(conf.kind, ext, conf.candle_utc, conf.price)
    return ref, record | {"basis": "observed extreme", "price": plain(ext),
                          "why": f"price {plain(price)} is {'above' if bear else 'below'} the last confirmed 4-hour "
                                 f"swing {conf.kind} {plain(conf.price)}"}


def opportunity_of(cond: str) -> str | None:
    """FC-04: the opportunity label from the condition class (owner's R1, 17 November 2026)."""
    if cond == CONTINUATION:
        return PULLBACK
    if cond in (EXHAUSTION, CORRECTION_LIKELY, CORRECTION_ACTIVE):
        return CORRECTIVE
    return None


def macd_against(h4: Any, st: Structure, bear: bool) -> tuple[bool, bool]:
    """(crossed, not_yet) for the 4-hour MACD line against the dominant direction (D-10, D-13):
    crossed  the line is on the opposite side of zero now, and was on the dominant side at some 4-hour close since
             the current structure's first swing (a cross during the structure: REVERSAL_RISK, as approved);
    not_yet  the line is on the opposite side now and has NOT been on the dominant side since the structure began
             (momentum lagging a structure that is already established: supporting evidence only)."""
    cs = h4.candles
    if not cs or cs[-1].start not in h4.macd:
        return False, False
    line_now = h4.macd[cs[-1].start].line
    against = line_now > 0 if bear else line_now < 0
    if not against:
        return False, False
    began = min(s.candle_utc for s in st.highs + st.lows)
    since = [h4.macd[c.start].line for c in cs if c.start >= began and c.start in h4.macd]
    confirmed = any((x < 0) if bear else (x > 0) for x in since)
    return confirmed, not confirmed


# ---- the whole plan ------------------------------------------------------------------------------------------------

def _zone_dict(z: Zone, extra: dict) -> dict:
    return {"low": plain(z.low), "high": plain(z.high), "class": z.klass, "families": z.families,
            "levels": [label(m) for m in z.members]} | extra


def assess(settings: Any, snap: Snapshot, existing_levels: Any, calendar: list | None = None,
           five_minute_rule: dict | None = None, trade: str | None = None, projection: Any = None,
           analyser_state_at: Any = None) -> Plan:
    """The plan from a snapshot (planner/measure.py) and the existing levels list (levels/current.py) at its time.
    `trade` "SELL" or "BUY" (STP_BIDIRECTIONAL; owner, 24 November 2026; OD-06, OD-16, OD-17): the plan for that
    direction with every approved criterion unchanged (zone class, reachability before the last 4-hour swing in that
    direction, a Major zone for the primary destination, destination-first, invalidation), the 4-hour direction and
    the condition recorded as context instead of gating it. None: the plan in the 4-hour direction, exactly as before.
    `projection` (planner/projection engine state) and `analyser_state_at` (the analyser journal reader): the STP
    projection uses (owner, 16 December 2026: 082760d), each behind its own switch; with every switch off they are
    not read and the plan is exactly as before."""
    side = side_of(settings)
    pair = settings.market.pair
    near = Decimal(settings.rejection.near_level_within_pips) * ppp(settings)
    beyond = Decimal(settings.planner.break_beyond_pips) * ppp(settings)
    warming = [f"{f.timeframe} {w}" for f in (snap.h1, snap.h4, snap.d1, snap.w1) for w in f.warming]
    data_utc = snap.five.end if snap.five else None
    h4_found = swings(settings, snap.h4.candles, "4h")
    d1_found = swings(settings, snap.d1.candles, "1d")
    h1_found = swings(settings, snap.h1.candles[-400:], "1h")
    st = dominant_structure(settings, snap.h4.candles, "4h", h4_found)    # candidate C (19 November 2026)
    d1 = structure(settings, snap.d1.candles, "1d", d1_found)
    dirn, dir_ev = direction(settings, st)
    misses = threshold_misses(settings, snap.h4.candles, "4h", h4_found) + \
        threshold_misses(settings, snap.d1.candles, "1d", d1_found)
    plan = Plan(pair, snap.as_of, data_utc, snap.fresh, dirn, dir_ev, INDETERMINATE, [], warming_up=warming,
                threshold_misses=misses)
    plan.observations = observations(settings, snap, st, d1, existing_levels, calendar, five_minute_rule)
    if st.sweep is not None:
        plan.observations["h4_sweep"] = st.sweep
    dir_ev += plan.observations.get("supporting", [])
    if snap.price is None or snap.h4.last is None:
        plan.no_recommendation = "no finished candles to work from"
        return plan
    if trade is None and dirn not in (BEARISH, BULLISH):
        unresolved = st.sweep is not None and st.sweep["state"] == "unresolved"
        plan.no_recommendation = (f"the 4-hour direction is {dirn}"
                                  + (f" (the wick-only sweep of {st.sweep['beyond']} by {st.sweep['price']} is unresolved)"
                                     if unresolved else "")
                                  + ": no recommendation until it is BEARISH or BULLISH")
        return plan
    bear = dirn == BEARISH if trade is None else trade == "SELL"
    side_swings = st.highs if bear else st.lows
    if not side_swings:
        plan.trade = "SELL" if bear else "BUY"
        plan.no_recommendation = f"no 4-hour swing {'high' if bear else 'low'} to judge reachability against"
        return plan
    last_opp = side_swings[-1]
    plan.h4_last_swing = {"kind": last_opp.kind, "price": plain(last_opp.price), "candle_utc": _iso(last_opp.candle_utc)}
    # STP_OBSERVED_EXTREME_REFERENCE (owner, 15 December 2026, Bi; off if left out): while price is beyond the last
    # confirmed swing on this plan's side, the observed extreme since it is the reference for reachability (UNLIKELY)
    # and for the 4-hour structure break. The confirmed swing (h4_last_swing above) keeps every other role.
    reference_record = None
    if observed_extreme_on(settings):
        last_opp, reference_record = structural_reference(settings, snap, last_opp, bear)
        plan.observations["structural_reference"] = reference_record
    if trade is None:
        cond, cond_ev, facts = condition(settings, snap, st, d1, h1_found)
    else:
        try:                                            # context only for a one-direction plan
            cond, cond_ev, facts = condition(settings, snap, st, d1, h1_found)
        except Exception as e:                          # noqa: BLE001
            cond, cond_ev, facts = INDETERMINATE, [f"condition not worked out ({type(e).__name__})"], {}
    plan.condition, plan.condition_evidence = cond, cond_ev
    plan.condition_unclassified = trade is None and cond == INDETERMINATE and bool(facts.get("unclassified"))
    if facts.get("impulse_size_points") is not None and snap.adr:
        plan.observations["impulse_pips"] = plain(pips(settings, facts["impulse_size_points"]))
        plan.observations["impulse_adr"] = plain((facts["impulse_size_points"] / snap.adr).quantize(Decimal("0.01")))
    if trade is None:
        if cond not in OPPORTUNITY_CLASSES:
            plan.no_recommendation = f"condition {cond}: no opportunity"
            return plan
        plan.opportunity = opportunity_of(cond)
    else:
        with_h4 = (dirn == BEARISH and bear) or (dirn == BULLISH and not bear)
        plan.relation_to_h4 = ("with" if with_h4 else "against") if dirn in (BEARISH, BULLISH) else f"none ({dirn})"
        plan.opportunity = (opportunity_of(cond) if with_h4 and cond in OPPORTUNITY_CLASSES
                            else "countertrend reversal" if dirn in (BEARISH, BULLISH) else None)
    plan.trade = "SELL" if bear else "BUY"
    plan.expected_movement = "UP into resistance, then DOWN" if bear else "DOWN into support, then UP"
    if snap.adr is None:
        plan.no_recommendation = f"no ADR yet (fewer than {settings.planner.adr_weekdays} weekday daily candles)"
        return plan
    lmap = level_map(settings, snap, existing_levels, h4_found, d1_found)
    zs = zones(settings, lmap, snap.adr, snap.h1.candles, snap.price)
    plan.structure = structure_snapshot(lmap, zs, h4_found, d1_found, h1_found)
    price = snap.price
    pctx, pool = None, zs
    if _projection.any_on(settings):
        pctx = _projection.prepare(settings, projection, bear, plan.opportunity, analyser_state_at, snap.as_of,
                                   ppp(settings))
        plan.projection_ctx = pctx
        pctx.s2 = [{"kind": x.kind, "price": plain(x.price), "candle_utc": _iso(x.candle_utc), "known_utc": _iso(x.known_utc)}
                   for x in h1_found[-3:]]            # F2: STP's own hourly swings, recorded beside S1 for comparison
        _projection.mark_confluence(settings, pctx, zs, ppp(settings))
        if _projection.on(settings, "stp_projection_zones"):       # R5: one shared ranking (owner decisions E, F)
            pool = zs + _projection.projection_zones(settings, pctx, zs, snap.h1.candles, ppp(settings))
    # candidate entry zones: above price (or containing it) for a sell; below (or containing) for a buy
    looked, good = choose_zone(settings, pool, price, bear, last_opp, snap.adr)
    if not good:
        plan.candidates = [_zone_dict(z, i) for z, _, _, i in looked]
        plan.no_recommendation = ("no defensible entry zone: no " + ("resistance" if bear else "support")
                                  + f" zone of at least {settings.planner.min_entry_class} class that is NEAR or PLAUSIBLE"
                                  + f" before {reference_words(last_opp)}")
        return plan
    z, reach, dist, info = good[0]
    for zz, r, d, i in looked:
        if zz is z:
            i["chosen"] = True
        elif zz in [g[0] for g in good]:
            i["rejected_because"] = (f"{zz.klass} is weaker than the chosen {z.klass} zone" if CLASS_RANK[zz.klass] < CLASS_RANK[z.klass]
                                     else "same class as the chosen zone, but further away")
    plan.candidates = [_zone_dict(zz, i) for zz, _, _, i in looked]
    if len(good) > 1:
        a = good[1][0]
        plan.alternative = _zone_dict(a, {"reachability": good[1][1]})
    # destinations: zones beyond the entry zone in the trade's direction, nearest first
    dests = sorted([o for o in zs if (o.high < z.low) if bear], key=lambda o: -o.high) if bear else \
        sorted([o for o in zs if o.low > z.high], key=lambda o: o.low)
    edge = (lambda o: o.high) if bear else (lambda o: o.low)
    majors = [o for o in dests if o.klass == MAJOR]
    r6 = pctx is not None and _projection.on(settings, "stp_projected_destinations")
    if r6:                                               # R6 (owner, item 10; R4 folded in, decision G)
        p6, e6, ranked6 = _projection.destinations(settings, pctx, z, dests, ppp(settings))
        if p6 is None:
            plan.no_recommendation = (f"no Major or Major-equivalent {'support' if bear else 'resistance'} destination "
                                      f"(structural or projection) {'below' if bear else 'above'} the entry zone for "
                                      f"the primary destination (STP_PROJECTED_DESTINATIONS)")
            plan.candidates = [_zone_dict(zz, i) for zz, _, _, i in looked]
            return plan
        prim_low, prim_high, prim_edge = p6.low, p6.high, p6.edge(bear)
    elif majors:
        prim_low, prim_high, prim_edge = majors[0].low, majors[0].high, edge(majors[0])
    if not r6 and not majors:
        plan.no_recommendation = (f"no Major {'support' if bear else 'resistance'} zone "
                                  f"{'below' if bear else 'above'} the entry zone for the primary destination")
        plan.candidates = [_zone_dict(zz, i) for zz, _, _, i in looked]
        return plan
    # D-1 correction (owner's approval, 18 November 2026): admission uses the same price-reachability test as the
    # lifecycle's "destination reached" rule (planner/zones.py reached: a destination wholly beyond price that the
    # latest finished 5-minute candle already reached by the existing one-sided 3-pip touch rule). A recommendation
    # the next touch would end as "destination reached before entry" is not issued. (Before: admission compared the last close with the destination edge
    # by more than 3 pips, while the lifecycle used the candle's extreme, so a recommendation could be issued with its
    # destination already touched, and be invalidated by the next candle; 17 November 2026, 22:00.)
    hit = reached(settings, snap.five, price, prim_low, prim_high, toward_low=bear)
    if hit:
        plan.destination_reached = {"primary": plain(prim_edge), "zone": [plain(prim_low), plain(prim_high)],
                                    "zone_candidate": [plain(z.low), plain(z.high)], "how": hit,
                                    "candle_utc": _iso(snap.five.start) if snap.five else None}
        plan.no_recommendation = (f"the primary destination {plain(prim_edge)} is already reached ({hit}); no "
                                  f"recommendation is issued for a destination price has already reached (D-1 "
                                  f"correction), so the zone {plain(z.low)}-{plain(z.high)} is not recommended")
        plan.candidates = [_zone_dict(zz, i) for zz, _, _, i in looked]
        return plan
    plan.zone, plan.reachability = z, reach
    families = ", ".join(z.families)
    plan.selection_reason = (f"{z.klass} zone ({len(z.families)} families: {families}) "
                             f"{'containing price' if dist == 0 else plain(pips(settings, dist)) + ' pips away'}, {reach}; "
                             f"the strongest class among the reachable zones" + (", and the nearer of equals" if
                                                                                  sum(1 for g in good if g[0].klass == z.klass) > 1 else ""))
    if r6:
        def _r6(d):
            if d is None:
                return None
            return {"price": plain(d.edge(bear)),
                    "zone": _zone_dict(d.zone, {}) if d.zone is not None else d.candidate.as_dict(),
                    "source": d.source, "rank": _projection.RANK_WORDS[d.rank]}
        plan.destinations = {
            "intermediate": None if not dests else {"price": plain(edge(dests[0])), "zone": _zone_dict(dests[0], {})},
            "primary": _r6(p6), "extended": _r6(e6),
            # what D-18/D-19 alone would give (the counterfactual, design F4)
            "structural_primary": None if not majors else {"price": plain(edge(majors[0])), "zone": _zone_dict(majors[0], {})},
            "structural_extended": None if len(majors) < 2 else {"price": plain(edge(majors[1])), "zone": _zone_dict(majors[1], {})},
            "ranked": [d.as_dict(bear) for d in ranked6[:8]],
        }
        pctx.uses["R6"]["applied"] = (not majors) or p6.zone is not majors[0] or (
            (e6.zone if e6 else None) is not (majors[1] if len(majors) > 1 else None))
    else:
        plan.destinations = {
            "intermediate": {"price": plain(edge(dests[0])), "zone": _zone_dict(dests[0], {})},
            "primary": {"price": plain(edge(majors[0])), "zone": _zone_dict(majors[0], {})},
            "extended": None if len(majors) < 2 else {"price": plain(edge(majors[1])), "zone": _zone_dict(majors[1], {})},
        }
    zone_break = (z.high + beyond) if bear else (z.low - beyond)
    struct_break = (last_opp.price + beyond) if bear else (last_opp.price - beyond)
    plan.invalidation = {
        "zone_break_close": plain(zone_break), "zone_break_timeframe": "1h",
        "structure_break_close": plain(struct_break), "structure_break_timeframe": "4h",
        "destination_first": plain(prim_edge),
        # "destination reached before entry" applies to a destination wholly beyond price (D-1 correction: decided
        # with the same zone edges and touch rule as the lifecycle; one that is ahead and already touched was refused
        # above). One between price and the zone, or containing price, is simply on the way.
        "destination_first_applies": ahead(price, prim_low, prim_high, toward_low=bear),
        "conditions": [
            f"an hourly close at or {'above' if bear else 'below'} {plain(zone_break)} "
            f"({settings.planner.break_beyond_pips} pips beyond the zone {'top' if bear else 'bottom'})",
            f"a 4-hour close at or {'above' if bear else 'below'} {plain(struct_break)} "
            f"(beyond {reference_words(last_opp)})",
            (f"the 4-hour direction no longer {dirn}" if trade is None else
             f"(the 4-hour direction, {dirn}, is context only: OD-06)"),
            (f"price reaching the primary destination {plain(prim_edge)} before the zone" if
             ahead(price, prim_low, prim_high, toward_low=bear) else
             f"(the primary destination {plain(prim_edge)} lies between price and the zone: no 'reached first' check)")],
    }
    if reference_record is not None:
        plan.invalidation["structure_reference"] = reference_record
    executable_width(settings, plan, z, bear, zone_break, dests[0] if dests else None)
    ref = z.reference.price
    risk = abs(zone_break - ref)
    if risk > 0:
        plan.observations["reward_to_invalidation"] = plain((abs(ref - prim_edge) / risk).quantize(Decimal("0.1")))
    if pctx is not None:
        if _projection.on(settings, "stp_tdst_stop"):           # R2-b, C1-C3 (owner decision B)
            pctx.r2 = _projection.r2(settings, pctx, zone_break, struct_break, ref, prim_edge, beyond)
            pctx.uses["R2"]["applied"] = pctx.r2["applied"]
        if _projection.on(settings, "stp_projected_intermediate"):   # R1 (owner decision A)
            pctx.uses["R1"]["pi_candidates"] = _projection.pi_candidates(pctx, z, prim_edge)
        if pctx.marker is not None:
            pctx.uses["R3-1"]["applied"] = _projection.on(settings, "stp_demark_evidence")
        pctx.evidence = _projection.authorisation_evidence(settings, pctx, z, plan.relation_to_h4)
    # context only (no rule uses it): how far the primary destination is from price, in pips and ADR
    to_primary = abs(price - prim_edge)
    plan.observations["primary_distance_pips"] = plain(pips(settings, to_primary))
    plan.observations["primary_distance_adr"] = plain((to_primary / snap.adr).quantize(Decimal("0.01")))
    return plan


def executable_width(settings: Any, plan: Plan, z: Zone, bear: bool, zone_break: Decimal, nearest: Zone) -> None:
    """STP_MINIMUM_ZONE_WIDTH (owner, 14 December 2026, OD-Z3; off if left out): a chosen entry zone narrower than
    [planner] min_executable_zone_pips is published extended symmetrically about its centre to that width, so the
    executable price can land in it (a zero-width zone is passed with no tick inside about 3 times in 4: implementation
    report section 3). Its member levels, class, reference, destinations and invalidation (computed above from the
    structural edges) are unchanged; the structural edges are kept in the zone (structural_low/high). Not widened, and
    recorded, when the extension would reach the zone break (an hourly close there invalidates it) or the nearest
    destination zone (intermediate). Every outcome is recorded in observations["executable_width"]."""
    from dataclasses import replace
    if not bool(getattr(getattr(settings, "switches", None), "stp_minimum_zone_width", False)):
        return
    need = Decimal(settings.planner.min_executable_zone_pips) * ppp(settings)
    if z.high - z.low >= need:
        return
    half = need / 2
    centre = (z.low + z.high) / 2
    low, high = centre - half, centre + half
    conflicts = []
    if (high >= zone_break) if bear else (low <= zone_break):
        conflicts.append(f"the zone break {plain(zone_break)}")
    if nearest is not None and ((low <= nearest.high) if bear else (high >= nearest.low)):   # None: R6 with no zone beyond
        conflicts.append(f"the destination zone {plain(nearest.low)}-{plain(nearest.high)}")
    rec = {"structural": [plain(z.low), plain(z.high)], "minimum_pips": plain(Decimal(settings.planner.min_executable_zone_pips))}
    if conflicts:
        plan.observations["executable_width"] = rec | {
            "widened": False, "conflict": conflicts,
            "why": f"extending to {plain(low)}-{plain(high)} would reach " + " and ".join(conflicts) + ": kept as built"}
        return
    plan.zone = replace(z, low=low, high=high, structural=(z.low, z.high),
                        notes=list(z.notes) + [f"extended from {plain(z.low)}-{plain(z.high)} to the minimum executable "
                                               f"width {rec['minimum_pips']} pips (STP_MINIMUM_ZONE_WIDTH)"])
    plan.observations["executable_width"] = rec | {"widened": True, "published": [plain(low), plain(high)],
                                                   "room_to_zone_break_pips": plain(pips(settings, abs(zone_break - (high if bear else low)))),
                                                   "room_to_destination_pips": plain(pips(settings, (low - nearest.high) if bear else (nearest.low - high)))}


def structure_snapshot(lmap: list, zs: list, h4: list, d1: list, h1: list) -> dict | None:
    """Reporting only (owner's brief, 18 November 2026): every level of the level map, every zone and the swings the
    plan was built from, exactly as they stood at its time, so that a recommendation can be replayed later without
    recalculating anything from later data. Decides nothing; a problem here leaves the plan as it is."""
    try:
        sw = lambda s: {"kind": s.kind, "price": plain(s.price), "timeframe": s.timeframe,      # noqa: E731
                        "candle_utc": _iso(s.candle_utc), "known_utc": _iso(s.known_utc)}
        lv = lambda m: {k: v for k, v in (m.as_dict() | {"kind": m.kind}).items() if k != "note" and v != ""}  # noqa: E731
        return {"levels": [lv(m) for m in lmap],
                "zones": [{"low": plain(z.low), "high": plain(z.high), "class": z.klass, "families": z.families,
                           "tests": z.tests, "levels": [label(m) for m in z.members]} for z in zs],
                "swings": {"4h": [sw(s) for s in h4[-24:]], "1d": [sw(s) for s in d1[-12:]], "1h": [sw(s) for s in h1[-24:]]}}
    except Exception:                                    # noqa: BLE001  (reporting only)
        return None


# ---- observations ----------------------------------------------------------------------------------------------------

def observations(settings: Any, snap: Snapshot, st: Structure, d1: Structure, existing: Any, calendar: list | None,
                 five_minute_rule: dict | None) -> dict:
    """What the market is doing now (observed, not forecast). Context only: none of it decides anything here."""
    side = side_of(settings)
    o: dict = {"supporting": []}
    h4 = snap.h4
    if h4.last is not None:
        e7, e13, e21 = (h4.ema_now(p) for p in (7, 13, 21))
        if None not in (e7, e13, e21):
            order = ("7 < 13 < 21 (down)" if e7 < e13 < e21 else "7 > 13 > 21 (up)" if e7 > e13 > e21 else "mixed")
            o["h4_ema_stack"] = order
            o["supporting"].append(f"4-hour EMA 7/13/21 stack: {order}")
        c = cl(h4.last, side)
        for p in (100, 200):
            v = h4.ema_now(p)
            if v is None:
                o[f"h4_ema{p}"] = "warming up"
                o["supporting"].append(f"4-hour EMA{p}: warming up (not used)")
            else:
                o[f"h4_ema{p}"] = plain(v.quantize(Decimal("0.1")))
                o["supporting"].append(f"4-hour close {plain(c)} {'above' if c > v else 'below'} the EMA{p} {plain(v.quantize(Decimal('0.1')))}")
        n = settings.planner.ema_slope_candles
        s100 = h4.ema.get(100)
        if s100 and len(h4.candles) > n and h4.candles[-1 - n].start in s100:
            slope = s100[h4.last.start] - s100[h4.candles[-1 - n].start]
            o["h4_ema100_slope_pips"] = plain(pips(settings, slope))
            o["supporting"].append(f"4-hour EMA100 {'rising' if slope > 0 else 'falling' if slope < 0 else 'unchanged'} "
                                   f"{plain(pips(settings, abs(slope)))} pips over {n} candles")
        m = h4.macd.get(h4.last.start)
        if m:
            o["h4_macd"] = {"line": plain(m.line.quantize(Decimal("0.01"))), "signal": plain(m.signal.quantize(Decimal("0.01"))),
                            "histogram": plain(m.histogram.quantize(Decimal("0.01")))}
        r = h4.rsi.get(h4.last.start)
        if r is not None:
            o["h4_rsi"] = plain(r.quantize(Decimal("0.1")))
        b = h4.band.get(h4.last.start)
        if b:
            o["h4_band"] = {"upper": plain(b.upper.quantize(Decimal("0.1"))), "middle": plain(b.middle.quantize(Decimal("0.1"))),
                            "lower": plain(b.lower.quantize(Decimal("0.1"))),
                            "width_pips": plain(pips(settings, b.upper - b.lower)),
                            "close": "above the upper band" if c > b.upper else "below the lower band" if c < b.lower else "inside the bands"}
        run, sign = 0, None
        for x in reversed(h4.candles):
            s = (cl(x, side) > op(x, side)) - (cl(x, side) < op(x, side))
            if s == 0 or (sign is not None and s != sign):
                break
            sign, run = s, run + 1
        o["h4_same_colour_candles"] = f"{run} {'up' if sign == 1 else 'down' if sign == -1 else ''}".strip()
        if snap.adr:
            for p in (21, 100):
                v = h4.ema_now(p)
                if v is not None:
                    o[f"distance_from_h4_ema{p}_adr"] = plain(((c - v) / snap.adr).quantize(Decimal("0.01")))
    o["daily_structure"] = d1.why + (f"; broken {d1.broken[0]}" if d1.broken else "")
    if d1.sequence != MIXED and st.sequence != MIXED and d1.sequence != st.sequence:
        o["supporting"].append(f"warning: the daily structure ({d1.sequence}) is against the 4-hour structure ({st.sequence})")
    if snap.adr is not None:
        o["adr_pips"] = plain(pips(settings, snap.adr))
        rng = None
        today = [c for c in snap.fives if c.start >= snap.day_start]
        if today:
            rng = max(hi(c, side) for c in today) - min(lo(c, side) for c in today)
            o["today_range_pips"] = plain(pips(settings, rng))
            o["today_range_adr"] = plain((rng / snap.adr).quantize(Decimal("0.01")))
            o["remaining_room_pips"] = plain(pips(settings, snap.adr - rng))
    if snap.price is not None and existing is not None:
        piv = [lv.price for lv in existing.levels if lv.type == "pivot"]
        if piv:
            o["vs_daily_pivot"] = f"{'above' if snap.price > piv[0] else 'below' if snap.price < piv[0] else 'on'} the daily pivot {plain(piv[0])}"
        wk = snap.w1.last
        if wk is not None:
            from levels.rules import daily_pivots
            wp = [lv for lv in daily_pivots(wk, side, settings.levels.level_decimals, "") if lv.type == "pivot"][0].price
            o["vs_weekly_pivot"] = f"{'above' if snap.price > wp else 'below' if snap.price < wp else 'on'} the weekly pivot {plain(wp)}"
    if five_minute_rule:
        o["direction_rule_5m"] = five_minute_rule
    lt = snap.as_of.astimezone(UK)
    o["uk_time"] = lt.strftime("%H:%M")
    o["minutes_from"] = {f"{x:%H:%M}": int((lt.replace(tzinfo=None) - datetime.combine(lt.date(), x)).total_seconds() // 60)
                         for x in settings.bounce.near_times}
    try:
        from news.calendar import big_news_windows
        until = datetime.combine(lt.date(), settings.hours.close_all_trades_at, tzinfo=UK)
        if until > lt:
            ws = big_news_windows(settings, settings.market.pair, snap.as_of, until, calendar)
            o["big_news_today"] = sorted({f"{w.release_utc.astimezone(UK):%H:%M} UK {w.event}" for w in ws if w.release_utc >= snap.as_of})
    except Exception:                                    # noqa: BLE001  (context only; never stops the plan)
        o["big_news_today"] = "calendar not available"
    return o


def plan_at(settings: Any, store: Any, as_of: datetime, calendar: list | None = None, trade: str | None = None) -> Plan:
    """The plan at `as_of`, from the candle store and the existing levels as they stood then."""
    from analyser.direction import decide
    from analyser.indicators import last_candles
    from levels.current import build
    from prices.indicators import ema
    snap = snapshot(settings, store, as_of)
    existing = build(settings, store, as_of)
    rule = None
    try:
        fives = last_candles(store, "5m", as_of, settings.indicators.history_candles)
        e = ema(fives, side_of(settings), settings.analyser.direction_ema_periods) if fives else {}
        piv = [lv.price for lv in existing.levels if lv.type == "pivot"]
        d = decide(snap.price, "the latest 5-minute close", piv[0] if piv else None,
                   e.get(fives[-1].start) if fives else None, "5m 100 EMA", bool(e))
        rule = {"side": d.side, "reason": d.reason}
    except Exception:                                    # noqa: BLE001  (context only)
        rule = None
    projection = reader = None
    if _projection.any_on(settings):                   # 082760d: computed once per analysis time, shared by both directions
        projection = _projection_state(settings, store, as_of)
        from planner.projection.analyser_state import reader_for
        reader = reader_for(settings)
    return assess(settings, snap, existing, calendar, rule, trade=trade, projection=projection, analyser_state_at=reader)


_PROJECTION_CACHE: dict = {}


def _projection_state(settings: Any, store: Any, as_of: datetime) -> Any:
    """The projection engine's state at `as_of` (planner/projection/engine.py), cached for the two directions of one
    analysis. A failure is logged in the plan as no projection (every use then applies nothing), never stops the plan."""
    key = (id(store), as_of)
    if key not in _PROJECTION_CACHE:
        try:
            from planner.projection.engine import compute
            _PROJECTION_CACHE.clear()
            _PROJECTION_CACHE[key] = compute(settings, store, as_of)
        except Exception as e:                           # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("STP projection not computed at %s (%s: %s)", as_of, type(e).__name__, e)
            _PROJECTION_CACHE[key] = None
    return _PROJECTION_CACHE[key]
