"""The native entries of one pair on the real tick that reached each: python -m financial.seven.triggers OUT PAIR START WEEKS

Three sources, each the bot's own class, watched on the recorded quotes and never on a candle's drawn path:
  slow grind    strategies/slow_grind (E4): the pause is frozen from finished candles; the first bid strictly past its edge fires, once;
  EMA pullback A  the D1S1 research source (a81e9ce): a finished touch candle sets it up; the trigger is watched from the next candle on;
  EMA pullback B  v1.15's (efc7754): the touch and the trigger are both ticks inside the forming candle.
A new pair of readers each trading week, warmed on the candles before it, as the live runner starts. No check of any profile is applied."""
from __future__ import annotations

import json
import os
import sys
from bisect import bisect_left
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np

from financial.triggers import worth

UTC = timezone.utc
SG, A, B = "slow grind", "ema pullback A", "ema pullback B"
RESEARCH = {"ema_pullback_intrabar": False, "ema_pullback_cancel_on_ema21_cross": False, "ema_pullback_no_hourly_gap_min": False,
            "ema_pullback_entry_pullback_candle": False, "ema_pullback_slope_direction": False, "ema_pullback_recheck_at_open": False}


def when(n: int) -> datetime:
    return datetime.fromtimestamp(n // 10**9, UTC) + timedelta(microseconds=n % 10**9 // 1000)


def research_hits(ema, c, t, bids) -> list:
    """Version A during the candle after its touch candle(s): each waiting setup, the first real price at or past its frozen trigger
    while it is alive. The class then drops a reached setup itself when it is given the finished candle (its own `reached`, which
    is the same prices)."""
    out = []
    life = timedelta(minutes=ema.e.setup_expires_after_minutes)
    for st in ema.setups:
        if c.start >= st.touch.start + life:
            continue
        x, buy = float(st.entry) * 10, st.direction == "buy"
        hit = bids >= x - 1e-6 if buy else bids <= x + 1e-6
        k = int(np.argmax(hit)) if len(hit) else 0
        if len(hit) and hit[k]:
            out.append((k, st.direction, st.entry))
    return out


def near(calendar: list, day: date) -> list:
    """The calendar's events of three days either side: what a question about one UK day can ever need."""
    a, b = str(day - timedelta(days=3)), str(day + timedelta(days=4))
    return [x for x in calendar if a <= x["time_utc"][:10] < b]


def rows(pair: str, first: datetime, last: datetime, plain: bool = False, store: Path | None = None, ticks=None):
    from analyser.trend_day import check
    from financial.seven.market import NEWS, STORE, Ticks, hours, settings
    from market_structure.htf import ReadOnlyStore
    from prices.indicators import ema
    from strategies.common import EMA_PULLBACK, SLOW_GRIND, profit_lock, stop_loss_pips, take_profit_pips
    from strategies.ema_pullback.strategy import EmaPullback, HourlyTrendReader
    from strategies.slow_grind.strategy import SlowGrind
    s, r = settings(pair), settings(pair, **RESEARCH)
    st, side, week_of, ticks = ReadOnlyStore(store or STORE / pair, 10**6), s.chart.price, hours(s), ticks or Ticks(pair)
    cs = sorted(st.read_range("5m", first - timedelta(weeks=3), last), key=lambda c: c.start)
    hourly = sorted(st.read_range("1h", first - timedelta(weeks=30), last), key=lambda c: c.start)
    ends = [c.end for c in hourly]
    fast, slow = (ema(cs, side, n) for n in (s.ema_pullback.fast_ema_periods, s.slow_grind.ema_periods))
    slow_p = ema(cs, side, s.ema_pullback.slow_ema_periods)
    calendar = json.loads(NEWS.read_text())["events"]
    keep, week, k_hour, used, days, targets = s.ema_pullback.hourly_history_candles, None, -1, {}, {}, {}
    one = pbs = sg = None
    for c in cs:
        if c.start < first:
            continue
        w = week_of.session(c.start)
        if w[0] != week:
            week, k_hour = w[0], -1
            one, pbs, sg = EmaPullback(r, None), EmaPullback(s, None), SlowGrind(s)
            pbs.live = True
            ticks.week(*w)
        k = bisect_left(ends, c.start + timedelta(microseconds=1))
        if k != k_hour:
            one.hourly = pbs.hourly = HourlyTrendReader(s, hourly[max(0, k - keep):k])
            k_hour = k
        i, j = np.searchsorted(ticks.t, [int(c.start.timestamp()) * 10**9, int(c.end.timestamp()) * 10**9])
        bids, found = ticks.bid[i:j], []
        if len(bids):
            for watch in sg.watch.values():                 # the first tick past the pause's edge, once a pause
                if watch.ref is not None and len(watch.row) >= sg.need and used.get(watch.direction) != watch.row[0].start:
                    sell = watch.direction == "sell"
                    edge = min(sg._l(x) for x in watch.row) if sell else max(sg._h(x) for x in watch.row)
                    hit = np.flatnonzero(bids < int(edge * 10) if sell else bids > int(edge * 10))
                    if len(hit):
                        used[watch.direction] = watch.row[0].start
                        found.append((i + int(hit[0]), SG, watch.direction, edge))
            found += [(i + x, A, d, price) for x, d, price in research_hits(one, c, ticks.t[i:j], bids)]
            moved = np.flatnonzero(np.diff(bids, prepend=bids[0] - 1))
            for x in (moved if plain else worth(pbs, bids, moved, c.start)):
                for cand in pbs.on_tick(when(int(ticks.t[i + x])), Decimal(int(bids[x])) / 10):
                    found.append((i + int(x), B, cand.direction, cand.entry_price))
        for x, name, d, price in sorted(found, key=lambda z: (z[0], z[1])):
            at = when(int(ticks.t[x]))
            day = at.astimezone(s.hours.timezone).date()
            if day not in days:
                days[day] = check(s, st, day).direction
            own = SLOW_GRIND if name == SG else EMA_PULLBACK
            tp = targets.get((day, own, d))
            if tp is None:
                tp = targets[day, own, d] = take_profit_pips(s, own, at, pair, near(calendar, day), direction=d, trend_day=days[day])
            yield {"t": int(ticks.t[x]), "source": name, "direction": "up" if d == "buy" else "down", "trigger": str(price),
                   "stop": str(stop_loss_pips(s, own)), "target": str(tp), "lock": profit_lock(s, own, tp), "tick": [int(ticks.bid[x]), int(ticks.offer[x])]}
        sg.on_candle(c, slow.get(c.start))
        one.on_candle(c, fast.get(c.start), slow_p.get(c.start))
        pbs.on_candle(c, fast.get(c.start), slow_p.get(c.start))


def main(argv: list[str]) -> int:
    out, pair, start, weeks = Path(argv[0]) / argv[1], argv[1], date.fromisoformat(argv[2]), int(argv[3])
    out.mkdir(parents=True, exist_ok=True)
    done = out / f"{start}.jsonl"
    if done.exists():
        return 0
    a = datetime.combine(start, datetime.min.time(), UTC)
    tmp = out / f"{start}.part{os.getpid()}"
    with tmp.open("w") as f:
        for r in rows(pair, a, a + timedelta(weeks=weeks), "--plain" in argv):
            f.write(json.dumps(r) + "\n")
    tmp.rename(done)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
