"""EMA Pullback (design 3.2, approved intrabar implementation 17 December 2026).

The hourly qualification, optional hourly slope/gap and recheck-at-open rules,
and all strategy distances remain as approved. A tick expires setups after 20
minutes, cancels on adverse EMA21 crossing, triggers existing setups, then arms
on a first EMA8 touch in the forming candle. The entry is three pips beyond
the five completed candles before the touch (configurable distances unchanged).
Replay uses logged ticks or the existing conservative candle path. Live candle
closes advance the EMA lines and handle missing-tick gaps; they never send a
late entry. Sell prices are the chart side. Ideas only; execution and safeguards
are applied by the engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Sequence

from analyser.states import switch_on
from prices.indicators import ema
from prices.model import Candle, plain, uk_short
from strategies.common import BUY, EMA_PULLBACK, SELL, Candidate


@dataclass
class HourlyTrend:
    direction: str | None               # buy, sell or None
    qualified: bool
    why: str


class HourlyTrendReader:
    """Step 0 from the stored hourly candles: the trend as of the last hourly candle finished by a time."""

    def __init__(self, settings: Any, hourly: Sequence[Candle]):
        e = settings.ema_pullback
        self.s, self.e = settings, e
        side = settings.chart.price
        self.ppp = Decimal(settings.market.points_per_pip)
        self.candles = list(hourly)
        self.f = ema(self.candles, side, e.hourly_fast_ema_periods)
        self.m = ema(self.candles, side, e.hourly_mid_ema_periods)
        self.sl = ema(self.candles, side, e.hourly_slow_ema_periods)

    def at(self, t: datetime) -> HourlyTrend:
        done = [c for c in self.candles if c.end <= t]
        n = self.e.hourly_slope_candles
        if len(done) < n + 1:
            return HourlyTrend(None, False, "not enough hourly candles")
        now, prev, back = done[-1].start, done[-2].start, done[-1 - n].start
        try:
            f, m, s = self.f[now], self.m[now], self.sl[now]
            fp, mp, sp = self.f[prev], self.m[prev], self.sl[prev]
            fb, mb, sb = self.f[back], self.m[back], self.sl[back]
        except KeyError:
            return HourlyTrend(None, False, "hourly EMAs not ready")
        if f > m > s and f > fp and m > mp and s > sp:
            d = BUY
        elif f < m < s and f < fp and m < mp and s < sp:
            d = SELL
        else:
            return HourlyTrend(None, False, f"hourly EMAs not in order and all moving one way "
                                            f"(8 {plain(f.quantize(Decimal('0.1')))}, 13 {plain(m.quantize(Decimal('0.1')))}, "
                                            f"20 {plain(s.quantize(Decimal('0.1')))})")
        # each EMA's slope over the last n hourly candles, signed in the trend's direction: AutoBot 161's rule, "the
        # right sign and absolute magnitude >= 0.16 pips/hour" (owner, 13 November 2026; Step 3, restored 6 December
        # 2026: the 19 November rebuild had dropped the sign)
        sign = 1 if d == BUY else -1
        slopes = [sign * (x - y) / n / self.ppp for x, y in ((f, fb), (m, mb), (s, sb))]
        gaps = (abs(f - m) / self.ppp, abs(m - s) / self.ppp)
        no_gap_min = switch_on(self.s, "ema_pullback_no_hourly_gap_min")   # owner, 25 November 2026
        ok = (min(slopes) >= self.e.hourly_min_slope_pips_per_hour
              and (no_gap_min or (gaps[0] >= self.e.hourly_min_gap_fast_mid_pips
                                  and gaps[1] >= self.e.hourly_min_gap_mid_slow_pips)))
        why = (f"hourly 8/13/20 EMAs in order, {'rising' if d == BUY else 'falling'}; slopes "
               + ", ".join(plain(x.quantize(Decimal('0.01'))) for x in slopes) + " pips/hour (min "
               f"{self.e.hourly_min_slope_pips_per_hour}); gaps {plain(gaps[0].quantize(Decimal('0.01')))} and "
               f"{plain(gaps[1].quantize(Decimal('0.01')))} pips "
               + ("(not checked: EMA_PULLBACK_NO_HOURLY_GAP_MIN)" if no_gap_min else
                  f"(min {self.e.hourly_min_gap_fast_mid_pips} and {self.e.hourly_min_gap_mid_slow_pips})"))
        if switch_on(self.s, "ema_pullback_slope_direction"):
            # EMA_PULLBACK_SLOPE_DIRECTION (owner, 25 November 2026): each hourly EMA also higher than n hourly
            # candles before for a buy, lower for a sell; the size check above is unchanged
            wrong = [name for name, x, y in (("8", f, fb), ("13", m, mb), ("20", s, sb))
                     if not (x > y if d == BUY else x < y)]
            if wrong:
                ok = False
                why += (f"; EMA_PULLBACK_SLOPE_DIRECTION: the {', '.join(wrong)} EMA not "
                        f"{'higher' if d == BUY else 'lower'} than {n} hours before")
            else:
                why += f"; each {'higher' if d == BUY else 'lower'} than {n} hours before"
        return HourlyTrend(d, ok, why)


@dataclass
class _Setup:
    direction: str
    touch: Candle
    entry: Decimal
    steps: list = field(default_factory=list)
    armed_at: datetime | None = None   # EMA_PULLBACK_INTRABAR: the touch tick (the setup armed then)
    from_ticks: bool = True            # EMA_PULLBACK_INTRABAR: armed on a real tick (False: the candle path)


class EmaPullback:
    def __init__(self, settings: Any, hourly: HourlyTrendReader):
        self.s, self.e = settings, settings.ema_pullback
        self.side = settings.chart.price
        self.ppp = Decimal(settings.market.points_per_pip)
        self.hourly = hourly
        self.done: list[Candle] = []                    # finished 5-minute candles so far
        self.prev_fast: Decimal | None = None
        self.prev_slow: Decimal | None = None           # the last finished candle's 21 EMA
        # EMA_PULLBACK_INTRABAR (owner, 17 December 2026): live (every tick drives the strategy; the runner sets it
        # after start-up), the ticks of a stored candle for the replay (`ticks_for(candle)`: [(time, chart price)] or
        # None where the tick log does not cover it), the candle each direction last touched in, the live tick gaps
        self.live = False
        self.ticks_for: Any = None
        self.touched: dict[str, datetime] = {}
        self.last_tick: datetime | None = None
        self.gapped: set[datetime] = set()
        self.setups: list[_Setup] = []
        self.notes: list[tuple] = []              # (time, direction, what happened), for checking

    def _o(self, c): return getattr(c, f"{self.side}_open")
    def _h(self, c): return getattr(c, f"{self.side}_high")
    def _l(self, c): return getattr(c, f"{self.side}_low")
    def _c(self, c): return getattr(c, f"{self.side}_close")

    def _crossed(self, buy: bool, low: Decimal, high: Decimal) -> bool:
        """EMA_PULLBACK_CANCEL_ON_EMA21_CROSS: has a price from low to high been beyond the 21 EMA line (the last
        finished candle's 21 EMA) against a buy (below it) or a sell (above it)?"""
        if self.prev_slow is None:
            return False
        return low < self.prev_slow if buy else high > self.prev_slow



    # ---- EMA_PULLBACK_INTRABAR (owner, 17 December 2026: design 02f8fc9, "with both safeguards") ----------------------

    def _tag(self, st: _Setup) -> str:
        if st.armed_at is not None:
            return f"setup from {st.armed_at.strftime('%H:%M:%S')} UTC"
        return f"setup from {uk_short(st.touch.start)[-9:]}"

    def on_tick(self, t: datetime, price: Decimal, only: str | None = None, live: bool = True) -> list[Candidate]:
        """One price (the chart side) at time t, in time order, inside the forming 5-minute candle; the lines are the
        last finished candle's 8 and 21 EMAs (the live EMAs move with the price, so the price is at or beyond a live
        EMA exactly when it is at or beyond that value). In this order (design section 2):
          1. expire every waiting setup armed setup_expires_after_minutes (20) or more before t;
          2. cancel every waiting setup when the price is beyond the 21 EMA line against it
             (immediate cancellation);
          3. a waiting setup whose entry the price reaches is a candidate at once (the setup ends);
          4. touch: the first price in this candle at or beyond the 8 EMA line, for a direction step 0 qualifies, arms a
             setup now: its entry 3 pips beyond the 5 completed candles before this candle, frozen (unless the price
             is also beyond the 21 EMA line: cancelled at once). Once per candle and direction (161: "fires AT MOST
             ONCE per forming bar").
        `only`: one direction (the candle path of the replay walks each direction separately). `live`: a real tick."""
        out: list[Candidate] = []
        q = lambda x: plain(x.quantize(Decimal("0.1")))  # noqa: E731
        cs = t - timedelta(minutes=t.minute % 5, seconds=t.second, microseconds=t.microsecond)
        expire = timedelta(minutes=self.e.setup_expires_after_minutes)
        mine = lambda st: only is None or st.direction == only  # noqa: E731
        for st in [x for x in self.setups if mine(x) and x.armed_at is not None]:            # 1.
            if t >= st.armed_at + expire:
                self.setups.remove(st)
                self.notes.append((t, st.direction, f"{self._tag(st)}: expired, {plain(st.entry)} not reached within "
                                                    f"{self.e.setup_expires_after_minutes} minutes of the touch"))
        for st in [x for x in self.setups if mine(x)]:
            if self._crossed(st.direction == BUY, price, price):
                self.setups.remove(st)
                self.notes.append((t, st.direction, f"{self._tag(st)}: price {plain(price)} at "
                                   f"{t.strftime('%H:%M:%S')} UTC {'below' if st.direction == BUY else 'above'} the "
                                   f"{self.e.slow_ema_periods} EMA {q(self.prev_slow)}: cancelled at once "
                                   "(EMA_PULLBACK_CANCEL_ON_EMA21_CROSS)"))
        for st in [x for x in self.setups if mine(x)]:                                         # 3.
            d, buy = st.direction, st.direction == BUY
            if not (price >= st.entry if buy else price <= st.entry):
                continue
            recheck = None
            if switch_on(self.s, "ema_pullback_recheck_at_open"):
                recheck = self.hourly.at(t)
                if recheck.direction != d or not recheck.qualified:
                    self.setups.remove(st)
                    self.notes.append((t, d, f"{self._tag(st)}: reached the entry {plain(st.entry)}, but the hourly "
                                              f"check at the open failed ({recheck.why}): cancelled "
                                              "(EMA_PULLBACK_RECHECK_AT_OPEN)"))
                    continue
            self.setups.remove(st)
            self.notes.append((t, d, f"{self._tag(st)}: price {plain(price)} reached the entry {plain(st.entry)} at "
                                     f"{t.strftime('%H:%M:%S')} UTC"))
            out.append(Candidate(EMA_PULLBACK, d, t, st.entry, st.steps + [
                f"{t.strftime('%a %d %b %H:%M:%S')} UTC: the {'tick' if live else 'candle path'} reached the entry "
                f"{plain(st.entry)} (price {plain(price)}; EMA_PULLBACK_INTRABAR)"]
                + ([f"hourly check again at the open (EMA_PULLBACK_RECHECK_AT_OPEN): {recheck.why}"]
                   if recheck is not None else []),
                context={"intrabar": {"trigger_price": str(price), "trigger_utc": t.strftime("%Y-%m-%dT%H:%M:%S.")
                                      + f"{t.microsecond // 1000:03d}Z", "armed_utc": st.armed_at.strftime(
                                          "%Y-%m-%dT%H:%M:%SZ") if st.armed_at else None, "live": live}}))
        if self.prev_fast is None or self.prev_slow is None or len(self.done) < self.e.entry_lookback_candles:
            return out                                                                         # 4.
        for d in ((only,) if only else (BUY, SELL)):
            buy = d == BUY
            if self.touched.get(d) == cs or not (price <= self.prev_fast if buy else price >= self.prev_fast):
                continue
            self.touched[d] = cs
            trend = self.hourly.at(t)
            if trend.direction != d or not trend.qualified:
                if trend.direction == d:
                    self.notes.append((t, d, f"touched the 8 EMA {q(self.prev_fast)} at {t.strftime('%H:%M:%S')} UTC; "
                                             f"the hourly trend is not qualified ({trend.why})"))
                continue
            if self._crossed(buy, price, price):
                self.notes.append((t, d, f"touched the 8 EMA {q(self.prev_fast)} at {t.strftime('%H:%M:%S')} UTC at "
                                         f"{plain(price)}, {'below' if buy else 'above'} the {self.e.slow_ema_periods} "
                                         f"EMA {q(self.prev_slow)}: cancelled at once (EMA_PULLBACK_CANCEL_ON_EMA21_CROSS)"))
                continue
            before = self.done[-self.e.entry_lookback_candles:]
            beyond = Decimal(self.e.entry_beyond_pips) * self.ppp
            entry = (max(self._h(x) for x in before) + beyond) if buy else (min(self._l(x) for x in before) - beyond)
            self.setups.append(_Setup(d, before[-1], entry, [
                f"step 0, {trend.why}",
                f"{t.strftime('%a %d %b %H:%M:%S')} UTC: price {plain(price)} {'dropped' if buy else 'rose'} to the "
                f"5-minute {self.e.fast_ema_periods} EMA {q(self.prev_fast)} during the forming candle; armed at once "
                f"(EMA_PULLBACK_INTRABAR{'' if live else ', candle path'})",
                f"entry {plain(entry)}: {self.e.entry_beyond_pips} pips {'above the highest high' if buy else 'below the lowest low'} "
                f"of the {self.e.entry_lookback_candles} candles before the touch candle "
                f"({uk_short(before[0].start)[-9:]} to {uk_short(before[-1].start)[-9:]}); expires "
                f"{self.e.setup_expires_after_minutes} minutes after the touch"],
                armed_at=t, from_ticks=live))
            self.notes.append((t, d, f"setup: touched the 8 EMA {q(self.prev_fast)} at {t.strftime('%H:%M:%S')} UTC, "
                                     f"entry {plain(entry)}"))
        return out

    def on_live_tick(self, t: datetime, price: Decimal, max_gap_seconds: float) -> list[Candidate]:
        """A live tick (EMA_PULLBACK_INTRABAR): the four steps, and the gaps in the live prices noted per candle (a gap
        longer than max_gap_seconds marks every candle it touches)."""
        if self.last_tick is not None and (t - self.last_tick).total_seconds() > max_gap_seconds:
            k = self.last_tick - timedelta(minutes=self.last_tick.minute % 5, seconds=self.last_tick.second,
                                           microseconds=self.last_tick.microsecond)
            while k <= t:
                self.gapped.add(k)
                k += timedelta(minutes=5)
        if self.last_tick is None or t >= self.last_tick:
            self.last_tick = t
        return self.on_tick(t, price)

    def _path(self, c: Candle, d: str) -> list[tuple[datetime, Decimal]]:
        """The candle path where no ticks exist (design section 4; AutoBot 161's replay convention, "adverse-first
        synthetic path ... a scenario, not a historical fact"): a buy walks open, low, high, close; a sell open, high,
        low, close."""
        a, b = (self._l(c), self._h(c)) if d == BUY else (self._h(c), self._l(c))
        return [(c.start, self._o(c)), (c.start + timedelta(seconds=75), a), (c.start + timedelta(seconds=150), b),
                (c.start + timedelta(seconds=295), self._c(c))]

    def _intrabar_candle(self, c: Candle, fast: Decimal | None, slow: Decimal | None,
                         max_gap_seconds: float = 120) -> list[Candidate]:
        """EMA_PULLBACK_INTRABAR, a finished candle. Live: the ticks already did the four steps; nothing is armed or
        entered from the candle (nothing is sent late); when the live prices had a gap in this candle, a setup armed
        before it is cancelled if the candle traded beyond the 21 EMA line. Replay: the candle's logged ticks if the log
        covers it, else the candle path per direction. The lines then move to this candle."""
        out: list[Candidate] = []
        q = lambda x: plain(x.quantize(Decimal("0.1")))  # noqa: E731
        if self.live:
            silent_end = self.last_tick is None or (c.end - self.last_tick).total_seconds() > max_gap_seconds
            if c.start in self.gapped or silent_end:
                for st in list(self.setups):
                    if (st.armed_at is None or st.armed_at < c.start) and self._crossed(st.direction == BUY, self._l(c),
                                                                                        self._h(c)):
                        self.setups.remove(st)
                        self.notes.append((c.start, st.direction, f"{self._tag(st)}: the candle traded beyond the "
                                           f"{self.e.slow_ema_periods} EMA {q(self.prev_slow)} during a gap in the live "
                                           "prices: cancelled (EMA_PULLBACK_CANCEL_ON_EMA21_CROSS)"))
            self.gapped = {k for k in self.gapped if k > c.start}
        else:
            ticks = self.ticks_for(c) if self.ticks_for is not None else None
            if ticks:
                for t, price in ticks:
                    out += self.on_tick(t, price, live=True)
            else:
                for d in (BUY, SELL):
                    for t, price in self._path(c, d):
                        out += self.on_tick(t, price, only=d, live=False)
        self.done.append(c)
        self.prev_fast, self.prev_slow = fast, slow
        return out

    def drop_candle_path_setups(self, now: datetime) -> int:
        """At start-up (EMA_PULLBACK_INTRABAR, design section 3): waiting setups armed on the candle path, not on logged
        ticks, are dropped: nothing is armed until a fresh touch where the tick log does not cover it."""
        gone = [st for st in self.setups if st.armed_at is not None and not st.from_ticks]
        for st in gone:
            self.setups.remove(st)
            self.notes.append((now, st.direction, f"{self._tag(st)}: armed on the candle path (no logged ticks): "
                                                  "dropped at start-up"))
        return len(gone)

    def on_candle(self, c: Candle, fast: Decimal | None, slow: Decimal | None) -> list[Candidate]:
        return self._intrabar_candle(c, fast, slow, float(getattr(getattr(self.s, "tick_strategies", None),
                                                                  "max_gap_seconds", 120)))
