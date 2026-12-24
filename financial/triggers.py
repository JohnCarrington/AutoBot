"""The native EMA pullback and slow grind triggers of the archive, each on the real tick that reached it.

    python -m financial.triggers OUT START WEEKS

The strategies are the bot's own (strategies/ema_pullback, strategies/slow_grind) under the v1.15 switches, driven as the live
runner drives them: a new pair of readers each trading week, warmed on the candles before it. No check of the bot is applied:
what is done with a trigger is the profile's decision."""
from __future__ import annotations

import json
import sys
from bisect import bisect_left
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np

UTC = timezone.utc


def worth(pb, bids, moved, start):
    """The prices that can change anything: all of them while a setup waits; otherwise only the next one at or beyond the 8 EMA
    for a side that has not touched it in this candle."""
    k, line = 0, pb.prev_fast
    while k < len(moved):
        if not pb.setups:
            if line is None:
                return
            rest, edge = bids[moved[k:]], float(line) * 10
            can = np.zeros(len(rest), bool)
            if pb.touched.get("buy") != start:
                can |= rest <= edge
            if pb.touched.get("sell") != start:
                can |= rest >= edge
            hit = np.flatnonzero(can)
            if not len(hit):
                return
            k += int(hit[0])
        yield moved[k]
        k += 1


def main(argv: list[str]) -> int:
    from analyser.trend_day import check
    from config.settings_loader import load_settings
    from financial.market import STORE, Ticks, big_news
    from market_structure.htf import ReadOnlyStore
    from prices.calendar import MarketHours
    from prices.indicators import ema
    from strategies.common import EMA_PULLBACK, SLOW_GRIND, profit_lock, stop_loss_pips, take_profit_pips
    from strategies.ema_pullback.strategy import EmaPullback, HourlyTrendReader
    from strategies.slow_grind.strategy import SlowGrind
    plain = "--plain" in argv
    out, first, weeks = Path(argv[0]), date.fromisoformat(argv[1]), int(argv[2])
    if (out / f"{first}.jsonl").exists():
        return 0
    s = load_settings(switches_from=Path(__file__).parents[1] / "deploy/rebuild_v115.env.example").for_pair("GBPUSD")
    st, side, hours, ticks = ReadOnlyStore(STORE, 10**6), s.chart.price, MarketHours(s.market_hours), Ticks()
    a = datetime.combine(first, datetime.min.time(), UTC)
    b = a + timedelta(weeks=weeks)
    cs = sorted(st.read_range("5m", a - timedelta(weeks=3), b), key=lambda c: c.start)
    hourly = sorted(st.read_range("1h", a - timedelta(weeks=30), b), key=lambda c: c.start)
    ends = [c.end for c in hourly]
    fast, slow = (ema(cs, side, n) for n in (s.ema_pullback.fast_ema_periods, s.slow_grind.ema_periods))
    slow_p = ema(cs, side, s.ema_pullback.slow_ema_periods)
    _, calendar = big_news(s, a, a)
    trend_days: dict = {}
    keep, rows, week, k_hour = s.ema_pullback.hourly_history_candles, [], None, -1
    pb = sg = None
    used: dict = {}
    targets: dict = {}
    for c in cs:
        if c.start < a:
            continue
        w = hours.session(c.start)
        if w[0] != week:
            week = w[0]
            pb, sg, k_hour = EmaPullback(s, None), SlowGrind(s), -1
            pb.live = True
            ticks.week(w[0], w[1])
        k = bisect_left(ends, c.start + timedelta(microseconds=1))
        if k != k_hour:
            pb.hourly, k_hour = HourlyTrendReader(s, hourly[max(0, k - keep):k]), k
        i, j = np.searchsorted(ticks.t, [int(c.start.timestamp()) * 10**9, int(c.end.timestamp()) * 10**9])
        bids = ticks.bid[i:j]
        found = []
        if len(bids):
            for watch in sg.watch.values():                 # step 3: the first tick past the pause's edge
                if watch.ref is not None and len(watch.row) >= sg.need and used.get(watch.direction) != watch.row[0].start:
                    sell = watch.direction == "sell"
                    edge = min(sg._l(r) for r in watch.row) if sell else max(sg._h(r) for r in watch.row)
                    hit = np.flatnonzero(bids < int(edge * 10) if sell else bids > int(edge * 10))
                    if len(hit):                            # one trigger a pause, also where the candle itself just missed the edge
                        used[watch.direction] = watch.row[0].start
                        found.append((i + hit[0], SLOW_GRIND, watch.direction, edge))
            moved = np.flatnonzero(np.diff(bids, prepend=bids[0] - 1))      # a price that did not change says nothing new
            for x in (moved if plain else worth(pb, bids, moved, c.start)):
                t = ticks.t[i + x]
                at = datetime.fromtimestamp(int(t) // 10**9, UTC) + timedelta(microseconds=int(t) % 10**9 // 1000)
                for cand in pb.on_tick(at, Decimal(int(bids[x])) / 10):
                    found.append((i + x, EMA_PULLBACK, cand.direction, cand.entry_price))
        for x, name, d, price in sorted(found, key=lambda z: z[0]):
            t = int(ticks.t[x])
            at = datetime.fromtimestamp(t // 10**9, UTC) + timedelta(microseconds=t % 10**9 // 1000)
            day = at.astimezone(s.hours.timezone).date()
            if day not in trend_days:
                trend_days[day] = check(s, st, day).direction
            tp = targets.get((day, name, d))                # the news and the trend day are the UK day's
            if tp is None:
                tp = targets[day, name, d] = take_profit_pips(s, name, at, "GBPUSD", calendar, direction=d, trend_day=trend_days[day])
            rows.append({"t": at.isoformat(), "strategy": name, "direction": "up" if d == "buy" else "down", "trigger": str(price),
                         "stop": str(stop_loss_pips(s, name)), "target": str(tp), "lock": profit_lock(s, name, tp)})
        sg.on_candle(c, slow.get(c.start))
        pb.on_candle(c, fast.get(c.start), slow_p.get(c.start))
    tmp = out / f"{first}.part"
    tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
    tmp.rename(out / f"{first}.jsonl")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
