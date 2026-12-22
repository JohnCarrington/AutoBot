"""The analyser's five market states (design section 2), one 5-minute candle
at a time, on the sell price. Rules in full: docs/ANALYSER.md.

States and the strategies they allow (section 2.2):
  ranging            range trade; level reversal
  emerging trend     EMA pullback, breakout, in the trend's direction only; level reversal
  trend              slow grind, EMA pullback, breakout, in the trend's direction only;
                     Bollinger bounce 5m against it; level reversal; with the type of trend: slow grind or strong push
  possible reversal  Bollinger bounce 5m; level reversal
  consolidation      none: watch and wait for a break
The hourly-pierce Bollinger bounce does not depend on the state: it opens in every state (owner, 15 November
2026). The first build's bounce (Bollinger bounce 5m) keeps its 9 November 2026 states above.

How it moves (sections 2.5 to 2.7). Changes caused by something price DID on
this candle happen at once (they are proof in the price itself):
  * a level rejection: the shared rejection part confirms a bounce rejection at
    a STRONG level (market_states.strong_level_types: pivot, R1-R3, S1-S3,
    round numbers, the previous day's high or low; or a turning level that lines
    up with one of those): from consolidation or ranging -> emerging trend in
    the rejection's direction;
  * a breakout: from consolidation, a close beyond a Bollinger band; from
    ranging, closes beyond the same band for persistence_candles in a row ->
    emerging trend that way;
  * the trend proof (section 2.5, "it becomes clear when..."): in an emerging
    trend, a bounce failed at or below the 21 EMA and middle band, then price
    makes a new extreme on the outer band, with the 7/13/21 EMAs stacked, price
    beyond them and beyond the 100 EMA, and the outer band sloping -> trend;
  * in an emerging trend, a confirmed rejection at a strong level the other way
    replaces it with an emerging trend that way (owner's rule);
  * a possible reversal needs BOTH a move of at least
    possible_reversal.min_trend_move_pips since the trend started AND a
    confirmed rejection at a level against it (the shared rejection part's
    confirmation; a single opposite candle is not enough);
  * in a possible reversal: the rejection's trigger -> emerging trend the new
    way; the old trend making a new extreme, or the setup cancelled or expired
    -> back to the old trend;
  * TREND_ENDS_IN_CONSOLIDATION (owner, 24 November 2026; on if left out): a
    trend (slow grind or strong push) never goes to a possible reversal, and
    every way out of it goes to consolidation: the consolidation reading, 2
    closes back past the 100 EMA, the 24-candle fade and the ranging reading
    (the owner's answers). Emerging trends are unchanged.
ANALYSER_CONSOLIDATION_FIRST (owner, 3 December 2026; off if left out): where the consolidation reading and the
ranging reading both pass (bands 6 to 14 pips wide fit both), consolidation wins: consolidation does not move to
ranging, and every "consolidation or ranging" answer (a fade, the 100 EMA exit with TREND_ENDS_IN_CONSOLIDATION off)
gives consolidation. Ranging still ends in consolidation as before.
ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT (owner, 3 December 2026; off if left out): from consolidation a level
rejection no longer starts an emerging trend; consolidation ends only by a breakout (a close beyond a band) or the
ranging reading. From ranging a level rejection still starts an emerging trend, and an emerging trend is still
replaced by an opposite one.
ANALYSER_SLOW_TREND (owner, 9 December 2026; off if left out; slow_trend_recognition_design_20261209.md):
  * ST-1: the trend proof's "outer band sloping" (speed: at least flat_max_pips_per_candle) may instead be
    persistence: each of the last ema100_flat_candles candles closed beyond the 100 EMA on the trend's side (so the
    100 EMA moved the trend's way on each of them). Every other proof condition is unchanged;
  * ST-2: in an emerging trend or a trend, the consolidation and the ranging readings do not end it while its last
    pullback holds: the close is still at or beyond the far end of the pullback (the failed bounce) before the latest
    new extreme (its low in an up trend, its high in a down trend). Once a close breaks it, both readings apply as
    before. Every other way out (the 100 EMA, fading, the cancel rules, a possible reversal, a replacing rejection) is
    unchanged.
ANALYSER_SLOW_TREND_FAILED_EXTENSION (owner, 15 December 2026, P-2; off if left out; needs ANALYSER_SLOW_TREND to
matter): ST-2 keeps only a proved trend through the consolidation and ranging readings. In an emerging trend the last
pullback is always followed by an extension that failed the trend proof (otherwise the state would be trend): a
failed extension, so the readings apply as without ST-2. ST-1, and ST-2 in a trend, unchanged.
ANALYSER_POST_EXHAUSTION_CONSOLIDATION (owner, 15 December 2026, PEC; off if left out;
exhaustion_post_exhaustion_consolidation_design_20261215.md): when an emerging trend settles into consolidation while
it carries a failed extension (a recorded pullback: a new extreme after a failed bounce that failed the trend proof),
the analyser keeps the exhausted direction and that extension's extreme for as long as it stays in consolidation or
ranging. Meanwhile a level rejection in the exhausted direction restarts an emerging trend only if its confirming close
is beyond the extreme (renewed progress); a breakout restarts as before, and the opposite direction keeps every
existing rule (exhaustion authorises no reversal). Ordinary consolidation (a proved trend's pause, a cancelled or faded
emerging trend, one that never extended, the week's start) is unchanged. It ends when the state leaves consolidation /
ranging, or at the weekly reset. No new number.
An emerging trend is cancelled only by persistence_candles closes in a row back
beyond the level it was rejected at (if it started from a level rejection), or
back inside the Bollinger bands (if it started from a breakout). While
ANALYSER_TREND_HOLDS_TO_100EMA is on (owner, 25 November 2026; off if left out),
one from a breakout is instead cancelled only by one close back past the
5-minute 100 EMA (above it for a down trend, below it for an up trend); the
level-rejection cancel is unchanged.
Changes that depend on a CONDITION (ranging, consolidation, a trend ending
beyond the 100 EMA) need it to hold for persistence_candles candles in a row.
Evidence fades: an emerging trend, trend or possible reversal with nothing new
(no new extreme, no new rejection) for evidence_fades_after_candles ends.
ANALYSER_PIVOT_TREND (Johnny, 11 December 2026: fix 5 with A, B, D and E; off if left out; pivot_trend_rule_prebuild
and morning_trend_up reports of 11 December 2026). The daily pivot (H+L+C)/3, as the levels have it (levels/rules.py,
sell price):
  * A/B: in an emerging trend down that is already active (not the candle that started it), a completed 5-minute close
    strictly below the daily pivot makes it a trend down; a close exactly at the pivot changes nothing. Mirror: an
    emerging trend up and a close strictly above the pivot. No other condition. The trend type is chosen as the proof's
    is (strong push or slow grind). It opens no trade itself;
  * D: a trend that a possible reversal interrupts (trend up -> possible reversal down -> its trigger -> emerging
    trend down) is retained while that emerging trend down is active; if the emerging trend down is cancelled by its
    cancel rule before a qualifying pivot close, the retained trend up is restored instead of the fall back to
    consolidation or ranging. Its fading, the consolidation reading and a replacing rejection are unchanged (they do
    not restore it). The restored trend keeps its start, direction and extreme; only the possible reversal's
    min_trend_move_pips is counted afresh (12 December 2026), from the restoring candle's close to the furthest price
    on the trend's side reached on later candles, so the move that qualified the failed reversal is not reused. Mirror
    for a trend down;
  * E: the pivot acts only through A: a close beyond the pivot in a trend, a possible reversal, consolidation or
    ranging changes nothing.
ANALYSER_TREND_PROOF_ONE_WAY (Johnny, 11 December 2026: fix 6; off if left out): the trend proof's failed bounce may
instead be a one-way move: every completed 5-minute candle from the one that started the emerging trend up to and
including the new-high candle is green (red for a trend down). Every other part of the proof is still needed. The run
must be at least market_states.one_way_min_candles candles long, the starting candle included (owner, 16 December
2026: 3; 1 = as first built).
ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL (owner, 16 December 2026, option B; off if left out; matters only with
ANALYSER_TREND_PROOF_ONE_WAY on): a trend proved by the one-way route is provisional: it stays subject to the emerging
trend's own cancel rule until a later new extreme passes the normal proof (or the state leaves trend), and a cancel
completing on the candle that would prove it by the one-way route wins. A trend proved the normal way is never
provisional.

The machine starts fresh at each weekly open, in consolidation ("watch and
wait") with no direction, so a replay of the week reaches exactly the state a
run that never stopped would have.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable

from analyser.features import ConsolidationFeatures, Features
from prices.model import plain, uk_short
from rejection.watch import BOUNCE, CANCELLED, CONFIRMATION, EXPIRED, SELL, TRIGGER, in_watch_window

RANGING, EMERGING, TREND, POSSIBLE_REVERSAL, CONSOLIDATION = (
    "ranging", "emerging trend", "trend", "possible reversal", "consolidation")
STATES = (RANGING, EMERGING, TREND, POSSIBLE_REVERSAL, CONSOLIDATION)
UP, DOWN, NONE = "up", "down", "none"
SLOW_GRIND, STRONG_PUSH = "slow grind", "strong push"
ALLOWED = {
    RANGING: ("range trade", "level reversal"),
    EMERGING: ("EMA pullback", "breakout", "level reversal"),
    TREND: ("slow grind", "EMA pullback", "breakout", "Bollinger bounce 5m (against the trend's direction only)",
            "level reversal"),
    POSSIBLE_REVERSAL: ("Bollinger bounce 5m", "level reversal"),
    CONSOLIDATION: (),
}
TRENDING = (EMERGING, TREND)


@dataclass(frozen=True)
class StateChange:
    time: datetime                      # start of the 5-minute candle it was decided on (UTC)
    state: str
    direction: str
    trend_type: str | None
    previous_state: str
    previous_direction: str
    reason: str                         # one line
    evidence: tuple[str, ...]

    def as_dict(self) -> dict:
        return {"time_utc": self.time.strftime("%Y-%m-%dT%H:%M:%SZ"), "state": self.state,
                "direction": self.direction, "trend_type": self.trend_type,
                "previous_state": self.previous_state, "previous_direction": self.previous_direction,
                "reason": self.reason, "evidence": list(self.evidence)}

    def line(self) -> str:
        kind = f", {self.trend_type}" if self.trend_type else ""
        return f"{uk_short(self.time)}  {self.state} ({self.direction}{kind}): {self.reason}"


@dataclass
class MarketState:
    state: str
    direction: str
    trend_type: str | None
    since: datetime
    evidence: list[str]

    @property
    def strategies_allowed(self) -> tuple[str, ...]:
        return ALLOWED[self.state]


def _move(direction: str) -> str:
    return DOWN if direction == SELL else UP


def _opposite(d: str) -> str:
    return UP if d == DOWN else DOWN if d == UP else NONE


class StateMachine:
    def __init__(self, settings: Any, week_open: datetime):
        self.s = settings
        self.m = settings.market_states
        self.ppp = Decimal(settings.market.points_per_pip)
        self.flat = self.m.flat_max_pips_per_candle
        self.now = MarketState(CONSOLIDATION, NONE, None, week_open, ["start of the trading week: watch and wait"])
        self.changes: list[StateChange] = []
        self.n = 0                       # candles seen
        self._pending: tuple[str, str, str] | None = None   # (state, direction, reason)
        self._pending_count = 0
        self._type_pending: str | None = None
        self._type_count = 0
        # the current (or watched) trend
        self.start_price: Decimal | None = None
        self.extreme: Decimal | None = None
        self.last_news = 0               # candle number of the last new evidence
        self.failed_bounce = False       # a bounce failed since the last new extreme
        self.breakout_run = (None, 0)    # ranging: (direction, closes beyond the band in a row)
        # a possible reversal remembers the trend it interrupts
        self.reversal_setup: int | None = None
        self.before: tuple[str, str, str | None] | None = None
        # how the emerging trend started: ("level", level type, price) or ("breakout", None, None)
        self.origin: tuple[str, str | None, Decimal | None] | None = None
        self.back_count = 0              # closes in a row back beyond the level / inside the bands
        # ANALYSER_SLOW_TREND, ST-2: the far end of the price move against the trend since the last new extreme, and
        # the last confirmed pullback's (the failed bounce before a new extreme); kept only in an emerging trend or trend
        self.pull: Decimal | None = None
        self.pullback: Decimal | None = None
        self._pullback_noted: Decimal | None = None
        # ANALYSER_POST_EXHAUSTION_CONSOLIDATION, PEC (owner, 15 December 2026): (exhausted direction, extreme of the
        # failed extension) while the consolidation that followed a failed extension lasts; None otherwise
        self.pec: tuple[str, Decimal] | None = None
        self._pec_noted: set[int] = set()
        # ANALYSER_TREND_PROOF_ONE_WAY: every candle since the emerging trend started was the trend's colour
        self.one_way = False
        self.one_way_n = 0               # its length in candles, the starting candle included (one_way_min_candles)
        # ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL: the trend was proved by the one-way route and not yet by the
        # normal proof, so the emerging trend's cancel rule still applies to it
        self.ow_prov = False
        # ANALYSER_PIVOT_TREND, D: the confirmed trend a possible reversal interrupted, kept while the emerging trend
        # the other way is active: (direction, trend type, start price, extreme)
        self.retained: tuple[str, str | None, Decimal | None, Decimal | None] | None = None
        self._before_trend: tuple[str, str | None, Decimal | None, Decimal | None] | None = None
        # ANALYSER_PIVOT_TREND, D (Johnny, 12 December 2026): a restored trend's reference for the possible reversal's
        # min_trend_move_pips only: the restoring candle's close, and the furthest price on the trend's side since then
        self.rev_ref: Decimal | None = None
        self.rev_ext: Decimal | None = None

    # ---- the answer -----------------------------------------------------------------------

    def _change(self, f: Features, state: str, direction: str, trend_type: str | None, reason: str,
                evidence: list[str]) -> StateChange:
        prev = self.now
        ch = StateChange(f.candle.start, state, direction, trend_type, prev.state, prev.direction, reason,
                         tuple(evidence))
        self.now = MarketState(state, direction, trend_type, f.candle.start, list(evidence))
        if state not in (CONSOLIDATION, RANGING):
            self.pec = None              # PEC ends when the analyser leaves consolidation / ranging by any route
        if state not in TRENDING:
            self.pull = self.pullback = self._pullback_noted = None
        self.changes.append(ch)
        if state != TREND:
            self.ow_prov = False         # ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL: ends with the trend
        self.retained = None             # ANALYSER_PIVOT_TREND, D: kept only by the trigger that starts it (step)
        if state not in (TREND, POSSIBLE_REVERSAL):
            self.rev_ref = self.rev_ext = None   # the restored trend is over
        self._pending, self._pending_count = None, 0
        self._type_pending, self._type_count = None, 0
        self.last_news = self.n
        return ch

    def _p(self, x: Decimal | None) -> str:
        return "-" if x is None else plain(x.quantize(Decimal("0.1")))

    def _pips(self, a: Decimal, b: Decimal) -> Decimal:
        return (abs(a - b) / self.ppp).quantize(Decimal("0.1"))

    # ---- conditions --------------------------------------------------------------------------

    def consolidation(self, f: Features | ConsolidationFeatures) -> tuple[bool, str]:
        m = self.m
        narrow = f.width is not None and (f.width <= m.narrow_band_max_pips or f.narrowing_for >= m.narrowing_candles)
        ok = (narrow and f.mid_slope is not None
              and abs(f.mid_slope) < self.flat and f.no_close_outside and f.avg_body is not None
              and f.avg_body <= m.consolidation_max_body_pips and f.colour_ratio is not None
              and f.colour_ratio <= m.consolidation_colour_max_ratio)
        why = (f"bands {self._p(f.width)} pips wide (narrow: <= {m.narrow_band_max_pips}, or narrowing for "
               f"{m.narrowing_candles} candles: {f.narrowing_for}), middle band {self._p(f.mid_slope)} pips/candle, "
               f"no close outside the bands for {m.consolidation_quiet_candles} candles, average body "
               f"{self._p(f.avg_body)} pips, green/red {self._p(f.colour_ratio)}")
        return ok, why

    def ranging(self, f: Features) -> tuple[bool, str]:
        """Design 2.2: "the Bollinger bands are flat and close together, and price bounces between the
        upper and lower band. The EMAs weave back and forth instead of staying stacked, and the 100 EMA
        is flat." Close together: the width from ranging_min_band_pips to ranging_max_band_pips. Flat:
        the upper and the lower band each move less than ranging_band_flat_max_pips_per_candle (over
        flat_slope_candles). Bounces between: both bands reached within ranging_both_bands_candles."""
        m = self.m
        flat = m.ranging_band_flat_max_pips_per_candle
        ok = (f.width is not None and m.ranging_min_band_pips <= f.width <= m.ranging_max_band_pips
              and f.upper_slope is not None and abs(f.upper_slope) < flat
              and f.lower_slope is not None and abs(f.lower_slope) < flat
              and f.both_bands_recently and f.weave
              and f.ema100_move is not None and f.ema100_move < m.ema100_flat_max_pips)
        why = (f"bands {self._p(f.width)} pips wide (close together: {m.ranging_min_band_pips} to "
               f"{m.ranging_max_band_pips}) and flat (upper {self._p(f.upper_slope)}, lower {self._p(f.lower_slope)} "
               f"pips/candle), both bands reached, EMAs weaving, 100 EMA moved {self._p(f.ema100_move)} pips")
        return ok, why

    def base(self, f: Features) -> tuple[str, str]:
        if self._on("analyser_consolidation_first"):
            # ANALYSER_CONSOLIDATION_FIRST (owner, 3 December 2026): where both readings pass, consolidation
            c, cwhy = self.consolidation(f)
            if c:
                return CONSOLIDATION, cwhy
            r, rwhy = self.ranging(f)
            return (RANGING, rwhy) if r else (CONSOLIDATION, "no direction any more: watch and wait")
        r, rwhy = self.ranging(f)
        if r:
            return RANGING, rwhy
        c, cwhy = self.consolidation(f)
        return CONSOLIDATION, (cwhy if c else "no direction any more: watch and wait")

    def _on(self, name: str) -> bool:
        return bool(getattr(getattr(self.s, "switches", None), name, False))

    def proof(self, f: Features, d: str, new_extreme: bool, bounce_failed_before: bool,
              one_way: bool = False) -> tuple[bool, str]:
        """`bounce_failed_before`: a bounce failed on an earlier candle, after the last new extreme. `one_way`: every
        candle since the emerging trend started, this one included, was the trend's colour (ANALYSER_TREND_PROOF_ONE_WAY
        lets it stand in for the failed bounce)."""
        m = self.m
        by_one_way = not bounce_failed_before and one_way and self._on("analyser_trend_proof_one_way")
        bounce_failed_before = bounce_failed_before or by_one_way
        beyond = (lambda a, b: a < b) if d == DOWN else (lambda a, b: a > b)
        band = f.lower if d == DOWN else f.upper
        band_slope = f.lower_slope if d == DOWN else f.upper_slope
        on_band = f.reached_lower if d == DOWN else f.reached_upper
        speed = band_slope is not None and (band_slope <= -self.flat if d == DOWN else band_slope >= self.flat)
        # ANALYSER_SLOW_TREND, ST-1 (owner, 9 December 2026): or persistence, each of the last ema100_flat_candles
        # candles closed beyond the 100 EMA on the trend's side
        held = (not speed and self._on("analyser_slow_trend") and f.ema100_side == d
                and f.ema100_side_for >= m.ema100_flat_candles)
        ok = (new_extreme and bounce_failed_before and on_band and f.stack == d
              and f.stacked_for >= m.ema_stacked_candles
              and None not in (f.ema7, f.ema13, f.ema21, f.ema100, band_slope)
              and all(beyond(f.c, e) for e in (f.ema7, f.ema13, f.ema21, f.ema100))
              and (speed or held))
        first = (f"every candle since the emerging trend started was {'red' if d == DOWN else 'green'} (no pullback; "
                 f"ANALYSER_TREND_PROOF_ONE_WAY)" if by_one_way
                 else "a bounce failed under the 21 EMA and middle band")
        why = (f"{first}, then a new {'low' if d == DOWN else 'high'} "
               f"{self._p(f.l if d == DOWN else f.h)} on the {'lower' if d == DOWN else 'upper'} band "
               f"{self._p(band)}; EMAs 7/13/21 stacked {d} for {f.stacked_for} candles, close {self._p(f.c)} "
               f"{'below' if d == DOWN else 'above'} them and the 100 EMA {self._p(f.ema100)}; band sloping "
               f"{self._p(band_slope)} pips/candle")
        if held:
            why += (f"; held {'below' if d == DOWN else 'above'} the 100 EMA for {f.ema100_side_for} candles "
                    "(ANALYSER_SLOW_TREND)")
        return ok, why

    def push(self, f: Features, d: str) -> bool:
        m = self.m
        share = f.red_share if d == DOWN else f.green_share
        riding = f.closes_on_lower if d == DOWN else f.closes_on_upper
        return (share * 100 >= m.push_colour_body_percent and f.widening is not None
                and f.widening * 100 >= m.push_band_widening_percent and f.fan is not None
                and f.fan >= m.push_ema_fan_pips and riding >= m.push_riding_band_closes)

    def reversal_signs(self, f: Features, d_old: str, setup: Any) -> list[str]:
        """Section 2.6: what points to a possible reversal (evidence only: none is waited for)."""
        signs = []
        if f.macd_hist is not None and ((d_old == DOWN and f.macd_hist < 0) or (d_old == UP and f.macd_hist > 0)):
            signs.append(f"MACD histogram {self._p(f.macd_hist)} still shows the {d_old} move")
        if f.rsi is not None and ((d_old == DOWN and f.rsi < self.s.indicators.rsi_lower_line + 10)
                                  or (d_old == UP and f.rsi > self.s.indicators.rsi_upper_line - 10)):
            signs.append(f"RSI {self._p(f.rsi)}")
        if in_watch_window(self.s, f.candle.start):
            signs.append("in a reversal watch window (time of day)")
        levels = [p["what"] for p in setup.pierced if p["what"] not in ("upper Bollinger band",
                                                                         "lower Bollinger band")]
        if levels:
            signs.append("at a level: " + ", ".join(levels))
        return signs

    # ---- one candle -------------------------------------------------------------------------

    def step(self, f: Features, events: list, setup_of: Callable[[int], Any],
             pivot: Decimal | None = None) -> StateChange | None:
        """`pivot`: the daily pivot as the levels have it at this candle (used only by ANALYSER_PIVOT_TREND)."""
        self.n += 1
        st, d = self.now.state, self.now.direction
        bounce = [e for e in events if e.version == BOUNCE]
        if st == EMERGING:
            # ANALYSER_TREND_PROOF_ONE_WAY: this candle keeps the one-way run only if it is the trend's colour
            self.one_way = self.one_way and (f.red if d == DOWN else f.green)
            self.one_way_n = self.one_way_n + 1 if self.one_way else 0

        # the trend's extreme (also kept while a possible reversal watches it)
        new_extreme = False
        # design 2.5: the bounce fails first, on an EARLIER candle, then a new extreme; a candle that is
        # both a failed bounce and the new extreme does not prove the trend (owner, 12 November 2026; Step 3,
        # restored 6 December 2026: the 19 November rebuild had dropped it)
        bounce_failed_before = self.failed_bounce
        watched = d if st in TRENDING else (self.before[1] if st == POSSIBLE_REVERSAL and self.before else NONE)
        # ANALYSER_PIVOT_TREND, D: the restored trend's fresh move, from earlier candles only (as `moved` below)
        rev_basis = self.rev_ext
        if self.rev_ref is not None and watched in (UP, DOWN):
            self.rev_ext = min(self.rev_ext, f.l) if watched == DOWN else max(self.rev_ext, f.h)
        if watched in (UP, DOWN) and self.extreme is not None:
            further = f.l < self.extreme if watched == DOWN else f.h > self.extreme
            if further:
                new_extreme = True
            if st in TRENDING:
                # ANALYSER_SLOW_TREND, ST-2: a new extreme after a failed bounce confirms that pullback's far end
                if further:
                    if bounce_failed_before and self.pull is not None:
                        self.pullback = self.pull
                    self.pull = None
                else:
                    against = f.h if watched == DOWN else f.l
                    self.pull = against if self.pull is None else (max(self.pull, against) if watched == DOWN
                                                                   else min(self.pull, against))
            # a counter-coloured candle that stays at or under the 21 EMA / middle band is a failed bounce
            cap = max(x for x in (f.ema21, f.middle) if x is not None) if (f.ema21 or f.middle) else None
            tol = Decimal(self.m.failed_bounce_within_pips) * self.ppp
            if cap is not None:
                if watched == DOWN and f.green and f.h <= cap + tol:
                    self.failed_bounce = True
                if watched == UP and f.red:
                    floor_ = min(x for x in (f.ema21, f.middle) if x is not None)
                    if f.l >= floor_ - tol:
                        self.failed_bounce = True

        def important_rejection(kind: str):
            for e in bounce:
                if e.kind != kind:
                    continue
                stp = setup_of(e.setup)
                if self.strong_levels(stp):        # only a strong level may start or replace an emerging trend
                    yield e, stp

        # ---- possible reversal -----------------------------------------------------------
        if st == POSSIBLE_REVERSAL and self.before is not None:
            old_state, old_dir, old_type = self.before
            for e in bounce:
                if e.setup == self.reversal_setup and e.kind == TRIGGER:
                    keep = (old_state == TREND and self._on("analyser_pivot_trend")
                            and self._before_trend is not None)
                    ch = self._start_emerging(f, _move(e.direction), f"the reversal triggered: {e.note}",
                                              setup_of(e.setup))
                    if keep:
                        # ANALYSER_PIVOT_TREND, D: the confirmed trend is kept while this emerging trend is active
                        self.retained = self._before_trend
                        self.now.evidence.append(
                            f"the confirmed {old_dir} trend is kept: restored if this emerging trend is cancelled "
                            f"before a close {'below' if _move(e.direction) == DOWN else 'above'} the daily pivot "
                            "(ANALYSER_PIVOT_TREND)")
                    return ch
            if new_extreme:
                ch = self._change(f, old_state, old_dir, old_type,
                                  f"the {old_dir} trend carried on: new {'low' if old_dir == DOWN else 'high'} "
                                  f"{self._p(f.l if old_dir == DOWN else f.h)}", [f"new extreme {self._p(f.l)}"])
                self._after_extreme(f, old_dir)
                return ch
            for e in bounce:
                if e.setup == self.reversal_setup and e.kind in (CANCELLED, EXPIRED):
                    return self._change(f, old_state, old_dir, old_type,
                                        f"the reversal setup was {e.kind}: back to the {old_dir} trend", [e.note])
            if self.n - self.last_news >= self.m.evidence_fades_after_candles:
                state, why = self.base(f)
                return self._change(f, state, NONE, None, f"the possible reversal faded with nothing new for "
                                    f"{self.m.evidence_fades_after_candles} candles; {why}", [why])
            return None

        # ---- emerging trend and trend ----------------------------------------------------
        if st in TRENDING:
            moved = self._pips(self.extreme, self.start_price) if self.extreme is not None else Decimal(0)
            since = ""
            if st == TREND and self.rev_ref is not None and rev_basis is not None:
                # ANALYSER_PIVOT_TREND, D (Johnny, 12 December 2026): after a restore, a possible reversal needs a
                # fresh move from the restoring close; the move that qualified the failed reversal is not reused
                fresh = rev_basis - self.rev_ref if d == UP else self.rev_ref - rev_basis
                moved = (max(fresh, Decimal(0)) / self.ppp).quantize(Decimal("0.1"))
                since = f" since the trend was restored at {self._p(self.rev_ref)} (ANALYSER_PIVOT_TREND)"
            # TREND_ENDS_IN_CONSOLIDATION (owner, 24 November 2026): once the analyser has called a trend it stays in
            # trend until it goes into consolidation: no possible reversal from a trend, and every way out of a trend
            # (the 100 EMA, fading, the ranging reading, the consolidation reading) goes to consolidation
            stay = st == TREND and getattr(getattr(self.s, "switches", None), "trend_ends_in_consolidation", False)
            if st == EMERGING and pivot is not None and self._on("analyser_pivot_trend") and (
                    f.c < pivot if d == DOWN else f.c > pivot):
                # ANALYSER_PIVOT_TREND, A/B (Johnny, 11 December 2026): an active emerging trend (this is a later
                # candle than the one that started it) and a completed close strictly beyond the daily pivot
                if new_extreme:
                    self._after_extreme(f, d)
                why = (f"closed {self._p(f.c)} {'below' if d == DOWN else 'above'} the daily pivot {self._p(pivot)} "
                       f"in an emerging {d} trend (ANALYSER_PIVOT_TREND)")
                return self._change(f, TREND, d, STRONG_PUSH if self.push(f, d) else SLOW_GRIND,
                                    f"the emerging {d} trend was confirmed by the pivot: {why}", [why])
            if st == EMERGING:
                for e, stp in important_rejection(CONFIRMATION):
                    if _move(e.direction) == _opposite(d):
                        return self._start_emerging(f, _move(e.direction),
                                                    f"rejected at a level against the emerging {d} trend: {e.note}",
                                                    stp)
            for e in bounce:
                if e.kind == CONFIRMATION and _move(e.direction) == _opposite(d) and not stay:
                    stp = setup_of(e.setup)
                    at = self._levels_of(stp)
                    if moved >= self.s.possible_reversal.min_trend_move_pips and at:
                        signs = self.reversal_signs(f, d, stp)
                        self.before = (st, d, self.now.trend_type)
                        self._before_trend = (d, self.now.trend_type, self.start_price, self.extreme)
                        self.reversal_setup = e.setup
                        return self._change(f, POSSIBLE_REVERSAL, _opposite(d), None,
                                            f"rejection at a level ({', '.join(at)}) confirmed after a {d} move of "
                                            f"{moved} pips{since}: {e.note}", [e.note, *signs])
            for e, stp in important_rejection(CONFIRMATION):
                if _move(e.direction) == d:
                    self.last_news = self.n
                    self.now.evidence.append(f"{uk_short(f.candle.start)} level rejection with the trend: {e.note}")
            if new_extreme:
                # the one-way run stands in for the failed bounce only once it is one_way_min_candles long (read only
                # while ANALYSER_TREND_PROOF_ONE_WAY is on; the proof ignores the run otherwise)
                one_way = (self.one_way and self._on("analyser_trend_proof_one_way")
                           and self.one_way_n >= self.m.one_way_min_candles)
                ok, why = (self.proof(f, d, True, bounce_failed_before, one_way) if st == EMERGING
                           else (False, ""))
                if st == TREND and self.ow_prov and self.proof(f, d, True, bounce_failed_before, False)[0]:
                    self.ow_prov = False         # ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL: now proved the normal way
                self._after_extreme(f, d)
                if ok:
                    by_one_way = "ANALYSER_TREND_PROOF_ONE_WAY" in why
                    provisional = by_one_way and self._on("analyser_trend_proof_one_way_provisional")
                    if provisional and self.origin is not None:
                        ch = self._cancel_check(f, d)   # option B: the cancel wins on its own candle
                        if ch is not None:
                            return ch
                    ch = self._change(f, TREND, d, STRONG_PUSH if self.push(f, d) else SLOW_GRIND,
                                      f"the rejection became a trend: {why}", [why])
                    self.ow_prov = provisional
                    return ch
            if st == TREND and self.ow_prov and self.origin is not None:
                # ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL: a one-way trend not yet proved the normal way is still
                # cancelled by the emerging trend's cancel rule
                ch = self._cancel_check(f, d)
                if ch is not None:
                    self.ow_prov = False
                    return ch
            if st == EMERGING and self.origin is not None:
                ch = self._cancel_check(f, d)
                if ch is not None:
                    return ch
            if self.n - self.last_news >= self.m.evidence_fades_after_candles:
                state, why = self.base(f)
                if stay:
                    state = CONSOLIDATION                # owner's answer: the fade always goes to consolidation
                return self._change(f, state, NONE, None,
                                    f"the {st} faded: no new {'low' if d == DOWN else 'high'} for "
                                    f"{self.m.evidence_fades_after_candles} candles; {why}", [why])
            if st == EMERGING:
                # besides its cancel rule, the proof, a replacing rejection or fading, an emerging trend
                # ends only in consolidation (owner's rule, 7 November 2026), held for persistence_candles
                c_ok, c_why = self.consolidation(f)
                c_ok = c_ok and not self._pullback_holds(f, d, "consolidation")
                # PEC: a recorded pullback in an emerging trend is a failed extension (a new extreme after it failed
                # the trend proof, or the state would be trend); kept before the change clears it
                failed = self.pullback is not None and self.extreme is not None
                ch = self._persist(f, (CONSOLIDATION, NONE, f"the emerging {d} trend settled into "
                                                            f"consolidation: {c_why}") if c_ok else None)
                if ch is not None and failed and self._on("analyser_post_exhaustion_consolidation"):
                    self.pec = (d, self.extreme)
                    self.now.evidence.append(
                        f"{uk_short(f.candle.start)} consolidation after a failed extension: an emerging {d} trend "
                        f"restarts from it only by a breakout or a level rejection that closes "
                        f"{'below' if d == DOWN else 'above'} the extreme {self._p(self.extreme)} "
                        f"(ANALYSER_POST_EXHAUSTION_CONSOLIDATION)")
                return ch
            # a trend's conditions (with persistence): price back past the 100 EMA, or ranging / consolidation
            wrong_side = f.ema100 is not None and ((d == DOWN and f.c > f.ema100) or (d == UP and f.c < f.ema100))
            r_ok, r_why = self.ranging(f)
            c_ok, c_why = self.consolidation(f)
            if wrong_side:
                # owner's answer (24 November 2026): with TREND_ENDS_IN_CONSOLIDATION always consolidation
                target = (RANGING if r_ok and not stay else CONSOLIDATION, NONE,
                          f"price closed back {'above' if d == DOWN else 'below'} the 100 EMA "
                          f"{self._p(f.ema100)} for {self.m.persistence_candles} candles: the {d} {st} is over")
            elif c_ok and not self._pullback_holds(f, d, "consolidation"):
                target = (CONSOLIDATION, NONE, f"the {d} {st} ran out of steam: {c_why}")
            elif r_ok and self._pullback_holds(f, d, "ranging"):
                target = None
            elif r_ok and stay:
                # owner's answer: the ranging reading counts as consolidation
                target = (CONSOLIDATION, NONE, f"the {d} {st} went flat (the ranging reading, counted as "
                                               f"consolidation): {r_why}")
            elif r_ok:
                target = (RANGING, NONE, f"the {d} {st} turned into a range: {r_why}")
            else:
                target = None
            ch = self._persist(f, target)
            if ch is not None:
                return ch
            if st == TREND:
                return self._trend_type(f, d)
            return None

        # ---- consolidation and ranging ----------------------------------------------------
        # ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT (owner, 3 December 2026): a level rejection no longer ends
        # consolidation (only a breakout does, or the ranging reading); from ranging it still starts an emerging trend
        if not (st == CONSOLIDATION and self._on("analyser_consolidation_ends_on_breakout")):
            for e, stp in important_rejection(CONFIRMATION):
                if self._pec_holds(f, e, stp):
                    continue
                return self._start_emerging(f, _move(e.direction), f"rejected at a level: {e.note}", stp)
        if st == CONSOLIDATION and f.upper is not None:
            if f.c > f.upper:
                return self._start_emerging(f, UP, f"broke out of the consolidation: close {self._p(f.c)} above the "
                                                   f"upper band {self._p(f.upper)}", None)
            if f.c < f.lower:
                return self._start_emerging(f, DOWN, f"broke out of the consolidation: close {self._p(f.c)} below "
                                                     f"the lower band {self._p(f.lower)}", None)
        if st == RANGING and f.upper is not None:
            way = UP if f.c > f.upper else DOWN if f.c < f.lower else None
            run_dir, run = self.breakout_run
            self.breakout_run = (way, run + 1 if way is not None and way == run_dir else (1 if way else 0))
            if way is not None and self.breakout_run[1] >= self.m.persistence_candles:
                band = f.upper if way == UP else f.lower
                return self._start_emerging(f, way, f"broke out of the range: {self.breakout_run[1]} closes "
                                                    f"{'above' if way == UP else 'below'} the band "
                                                    f"(last {self._p(f.c)}, band {self._p(band)})", None)
        r_ok, r_why = self.ranging(f)
        c_ok, c_why = self.consolidation(f)
        target = None
        if st == CONSOLIDATION and r_ok and not (c_ok and self._on("analyser_consolidation_first")):
            target = (RANGING, NONE, r_why)
        elif st == RANGING and c_ok:
            target = (CONSOLIDATION, NONE, c_why)
        return self._persist(f, target)

    # ---- helpers ------------------------------------------------------------------------------

    def _pullback_holds(self, f: Features, d: str, reading: str) -> bool:
        """ANALYSER_SLOW_TREND, ST-2 (owner, 9 December 2026): the trend's last pullback holds (the close at or beyond its
        far end), so the consolidation or ranging reading does not end it. Noted in the state's evidence once per
        pullback."""
        if not self._on("analyser_slow_trend") or self.pullback is None:
            return False
        holds = f.c >= self.pullback if d == UP else f.c <= self.pullback
        if holds and self.now.state == EMERGING and self._on("analyser_slow_trend_failed_extension"):
            # P-2 (owner, 15 December 2026): in an emerging trend the pullback is followed by an extension that did
            # not prove the trend (a new extreme after the failed bounce that failed the trend proof, or the state
            # would be trend): a failed extension, so the reading applies; a proved trend keeps ST-2
            if self._pullback_noted != self.pullback:
                self._pullback_noted = self.pullback
                self.now.evidence.append(
                    f"{uk_short(f.candle.start)} the {reading} reading applies although the last pullback's "
                    f"{'low' if d == UP else 'high'} {self._p(self.pullback)} holds: the extension after it did not "
                    f"prove the trend (ANALYSER_SLOW_TREND_FAILED_EXTENSION)")
            return False
        if holds and self._pullback_noted != self.pullback:
            self._pullback_noted = self.pullback
            self.now.evidence.append(f"{uk_short(f.candle.start)} the {reading} reading does not end the {d} "
                                     f"{self.now.state}: the last pullback's {'low' if d == UP else 'high'} "
                                     f"{self._p(self.pullback)} holds (ANALYSER_SLOW_TREND)")
        return holds

    def _pec_holds(self, f: Features, e: Any, setup: Any) -> bool:
        """ANALYSER_POST_EXHAUSTION_CONSOLIDATION, PEC (owner, 15 December 2026): in the consolidation (or ranging) that
        followed a failed extension, a level rejection in the exhausted direction restarts an emerging trend only if its
        confirming close is beyond the failed extension's extreme (renewed directional progress). A breakout restarts
        as before; a rejection the other way keeps the existing rules. True: this rejection does not restart (noted
        once per setup)."""
        if self.pec is None or not self._on("analyser_post_exhaustion_consolidation"):
            return False
        d, extreme = self.pec
        if _move(e.direction) != d or (f.c < extreme if d == DOWN else f.c > extreme):
            return False
        if e.setup not in self._pec_noted:
            self._pec_noted.add(e.setup)
            self.now.evidence.append(
                f"{uk_short(f.candle.start)} a level rejection {'down' if d == DOWN else 'up'} at "
                f"{', '.join(self._levels_of(setup)) or 'a level'} closed {self._p(f.c)}, not "
                f"{'below' if d == DOWN else 'above'} the failed extension's extreme {self._p(extreme)}: no renewed "
                f"progress, the consolidation holds (ANALYSER_POST_EXHAUSTION_CONSOLIDATION)")
        return True

    def _after_extreme(self, f: Features, d: str) -> None:
        self.extreme = f.l if d == DOWN else f.h
        self.failed_bounce = False
        self.last_news = self.n

    def _levels_of(self, setup: Any) -> list[str]:
        """The levels (not the bands) a rejection setup pierced."""
        return [f"{p['what']} {plain(p['price'])}" for p in setup.pierced
                if p["what"] not in ("upper Bollinger band", "lower Bollinger band")]

    def strong_levels(self, setup: Any) -> list[dict]:
        """The pierced levels that may START or REPLACE an emerging trend (owner's rule, 7 November
        2026): a type in market_states.strong_level_types (pivot, R1-R3, S1-S3, round numbers 00
        and 50, the previous day's high or low), or a turning level whose lined-up group holds one
        of those. A turning level on its own does not; it still counts everywhere else."""
        strong = set(self.m.strong_level_types)
        out = [p for p in setup.pierced if p["what"] in strong]
        for p in setup.pierced:
            if p["what"] in ("turning_high", "turning_low"):
                name = f"{p['what']} {plain(p['price'])}"
                for g in getattr(setup, "lined_up", []):
                    if name in g["levels"] and any(m.split(" ")[0] in strong for m in g["levels"]):
                        out.append(p)
                        break
        return out

    def _rejected_level(self, setup: Any, d: str) -> tuple[str, Decimal]:
        """The strong level a rejection was at: the one nearest the piercing candle's edge."""
        side = self.s.chart.price
        edge = getattr(setup.pierce, f"{side}_high" if d == DOWN else f"{side}_low")
        cands = self.strong_levels(setup) or \
                [p for p in setup.pierced if p["what"] not in ("upper Bollinger band", "lower Bollinger band")]
        best = min(cands, key=lambda p: abs(p["price"] - edge))
        return best["what"], best["price"]

    def _cancel_check(self, f: Features, d: str) -> StateChange | None:
        kind, what, level = self.origin
        if kind == "level":
            back = f.c > level if d == DOWN else f.c < level
            how = f"back {'above' if d == DOWN else 'below'} the {what} {self._p(level)} it was rejected at"
            need = self.m.persistence_candles
        elif switch_on(self.s, "analyser_trend_holds_to_100ema"):
            # ANALYSER_TREND_HOLDS_TO_100EMA (owner, 25 November 2026): from a breakout, cancelled only by one close
            # back past the 5-minute 100 EMA (above it for a down trend, below it for an up trend), not by closes
            # back inside the Bollinger bands
            back = f.ema100 is not None and (f.c > f.ema100 if d == DOWN else f.c < f.ema100)
            how = (f"back {'above' if d == DOWN else 'below'} the 100 EMA "
                   f"{'' if f.ema100 is None else self._p(f.ema100)} after the breakout")
            need = 1
        else:
            back = f.lower is not None and f.lower < f.c < f.upper
            how = "back inside the Bollinger bands after the breakout"
            need = self.m.persistence_candles
        self.back_count = self.back_count + 1 if back else 0
        if self.back_count < need:
            return None
        if self.retained is not None:
            # ANALYSER_PIVOT_TREND, D (Johnny, 11 December 2026): cancelled before a close beyond the pivot: the
            # confirmed trend it interrupted is restored, not the fall back to consolidation or ranging
            rd, rtype, rstart, rext = self.retained
            text = (f"the emerging {d} trend was cancelled: " + ("a close" if need == 1 else
                    f"{self.back_count} closes in a row") + f" {how} (last {self._p(f.c)}); the confirmed {rd} "
                    f"trend is restored (ANALYSER_PIVOT_TREND); a possible reversal now needs a fresh "
                    f"{self.s.possible_reversal.min_trend_move_pips}-pip {rd} move from this close")
            ch = self._change(f, TREND, rd, rtype, text, [text])
            self.start_price, self.extreme = rstart, rext
            if rext is not None and (f.h > rext if rd == UP else f.l < rext):
                self._after_extreme(f, rd)
            self.failed_bounce, self.origin, self.back_count = False, None, 0
            # (12 December 2026) the possible reversal's 30 pips count afresh from this close
            self.rev_ref = self.rev_ext = f.c
            return ch
        state, why = self.base(f)
        return self._change(f, state, NONE, None,
                            f"the emerging {d} trend was cancelled: "
                            + ("a close" if need == 1 else f"{self.back_count} closes in a row") + f" {how} "
                            f"(last {self._p(f.c)})", [why])

    def _start_emerging(self, f: Features, d: str, reason: str, setup: Any) -> StateChange:
        self.pull = self.pullback = self._pullback_noted = None
        self.rev_ref = self.rev_ext = None
        self.start_price = f.c
        self.extreme = f.l if d == DOWN else f.h
        self.failed_bounce = False
        self.before = None
        self.reversal_setup = None
        self.breakout_run = (None, 0)
        self.back_count = 0
        self.one_way = f.red if d == DOWN else f.green      # ANALYSER_TREND_PROOF_ONE_WAY: the starting candle counts
        self.one_way_n = 1 if self.one_way else 0
        ev = [reason, f"started at {self._p(f.c)}"]
        if setup is not None:
            what, level = self._rejected_level(setup, d)
            self.origin = ("level", what, level)
            ev.append(f"rejected at the {what} {self._p(level)}: cancelled only by {self.m.persistence_candles} "
                      f"closes in a row back {'above' if d == DOWN else 'below'} it")
        elif switch_on(self.s, "analyser_trend_holds_to_100ema"):
            self.origin = ("breakout", None, None)
            ev.append(f"a breakout: cancelled only by a close back {'above' if d == DOWN else 'below'} the 100 EMA "
                      "(ANALYSER_TREND_HOLDS_TO_100EMA)")
        else:
            self.origin = ("breakout", None, None)
            ev.append(f"a breakout: cancelled only by {self.m.persistence_candles} closes in a row back inside "
                      "the Bollinger bands")
        return self._change(f, EMERGING, d, None, reason, ev)

    def _persist(self, f: Features, target: tuple[str, str, str] | None) -> StateChange | None:
        if target is None:
            self._pending, self._pending_count = None, 0
            return None
        if self._pending is not None and self._pending[:2] == target[:2]:
            self._pending_count += 1
        else:
            self._pending, self._pending_count = target, 1
        if self._pending_count >= self.m.persistence_candles:
            state, direction, why = target
            return self._change(f, state, direction, None, why, [why])
        return None

    def _trend_type(self, f: Features, d: str) -> StateChange | None:
        want = STRONG_PUSH if self.push(f, d) else SLOW_GRIND
        if want == self.now.trend_type:
            self._type_pending, self._type_count = None, 0
            return None
        self._type_count = self._type_count + 1 if self._type_pending == want else 1
        self._type_pending = want
        if self._type_count < self.m.persistence_candles:
            return None
        why = (f"{'strong push' if want == STRONG_PUSH else 'slow grind'}: "
               f"{int((f.red_share if d == DOWN else f.green_share) * 100)}% of the body size "
               f"{'red' if d == DOWN else 'green'}, bands {self._p(f.widening)}x as wide as {self.m.band_widening_candles} candles ago, "
               f"7/21 EMAs {self._p(f.fan)} pips apart, {f.closes_on_lower if d == DOWN else f.closes_on_upper} "
               f"closes on the band")
        news = self.last_news             # a change of type is not new evidence of the trend
        ch = self._change(f, TREND, d, want, why, [why])
        self.last_news = news
        return ch


def switch_on(settings: Any, name: str) -> bool:
    """A switch from .env that is off if left out, read safely (settings loaded without the switches: off). From main
    (used by safety rules 9 and 11, brought into first-build-plus: owner, 19 November 2026)."""
    return bool(getattr(getattr(settings, "switches", None), name, False))
