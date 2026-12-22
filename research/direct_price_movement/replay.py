"""Actual broker tick replay. No live services or writes to candle stores.
Fill on the next recorded executable quote. Mandatory news windows must be
supplied from point-in-time calendar records, not today's calendar.
"""
from __future__ import annotations

import argparse
import json
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path

from analyser.indicators import last_candles
from config.settings_loader import load_settings
from market_structure.htf import Live, ReadOnlyStore, StatMemoStore
from prices.calendar import MarketHours, floor_5m
from prices.model import parse_iso
from prices.tick_log import TickLog
from research.direct_price_movement.strategy import HourlyReading, Strategy, UP, sign


def run(settings, store, ticks, start, end, windows, *, stop_pips):
    """Windows: (mandatory close time, entry block start, release, block end).
    Original candles and ticks must be time-aligned and complete.
    """
    if floor_5m(start) != start or end <= start or floor_5m(end) != end:
        raise ValueError("replay endpoints must be five-minute boundaries")
    ind = settings.indicators
    hourly = HourlyReading(settings, last_candles(store, "1h", start, ind.history_candles))
    if hourly.seed is None:
        raise ValueError("not enough completed hourly indicator history")
    live = Live.warmed(start, settings=settings, store=store, evidence=False)
    strat = Strategy(settings, hourly, stop_pips=stop_pips,
                     entry_from=settings.switches.new_trades_from, entry_until=settings.switches.new_trades_until)
    strat.warm(last_candles(store, "5m", start, ind.history_candles))
    if len(strat.pace.bodies) < strat.pace.n:
        raise ValueError("not enough completed M5 history")
    m5 = {c.start: c for c in store.read_range("5m", start, end) if c.end <= end}
    h1 = {c.end: c for c in store.read_range("1h", start - timedelta(hours=1), end) if start < c.end <= end}
    hours = MarketHours(settings.market_hours)
    required = set(hours.open_slots(start, end))
    if required - m5.keys():
        raise ValueError(f"missing M5 candle at {min(required - m5.keys()).isoformat()}")
    seen = set()
    closes = iter(sorted(m5.values(), key=lambda c: c.end))
    following = next(closes, None)
    pending = None
    trades, opened, last = [], None, None
    count = 0
    snapshot = live.assessment()
    for tick in ticks:
        if not start <= tick.time < end:
            raise ValueError("tick outside requested replay")
        if last is not None and tick.time < last.time:
            raise ValueError("nonmonotonic broker ticks")
        if not (tick.sell.is_finite() and tick.buy.is_finite() and D(0) < tick.sell <= tick.buy):
            raise ValueError("invalid quote")
        while following is not None and following.end <= tick.time:
            if following.start in required and following.start not in seen:
                raise ValueError(f"missing ticks in {following.start.isoformat()}")
            live.close(following, quoted=following.start in seen)
            strat.close_m5(following)
            if following.end in h1:
                strat.close_h1(h1[following.end])
            snapshot = live.assessment()
            following = next(closes, None)
        seen.add(floor_5m(tick.time))
        if floor_5m(tick.time) not in m5 and hours.is_open(tick.time):
            raise ValueError("tick without original completed candle")
        count += 1
        last = tick
        force = any(cl <= tick.time < release for cl, _, release, _ in windows)
        allowed = not any(lo <= tick.time < hi for _, lo, _, hi in windows)
        clock = tick.time.astimezone(settings.hours.timezone).time()
        # Do not open if an intervening tick changed a mandatory safety gate.
        if pending is not None:
            at, action = pending
            pending = None
            if action.kind == "enter" and allowed and not force and hours.is_open(tick.time) and strat.entry_from <= clock < strat.entry_until and strat.signals.slow is not None and sign(action.direction) * (tick.sell - strat.signals.slow) > 0:
                px = tick.buy if action.direction == UP else tick.sell
                strat.pace.tick(tick)
                current = strat._entry(tick, action.direction, action.reason.split(";")[0], lambda: snapshot, allowed)
                if current is not None:
                    action = current
                    strat.filled(action, px)
                    opened = dict(direction=action.direction, signal_time=at.isoformat(),
                                  entry_time=tick.time.isoformat(), entry=str(px),
                                  reason=action.reason, opposing_frames=action.opposing_frames,
                                  stop=str(strat.position.stop),
                                  destination=None if action.destination is None else str(action.destination))
            elif action.kind == "close":
                px = tick.sell if action.direction == UP else tick.buy
                trades.append(opened | dict(exit_time=tick.time.isoformat(), exit=str(px),
                                            exit_reason=action.reason,
                                            net_pips=str(sign(action.direction) * (px - strat.position.entry) / strat.ppp)))
                strat.closed()
                opened = None
                if action.follow_up is not None:
                    pending = (tick.time, action.follow_up)
        # Share the existing observer. Cache completed structural readings
        # at M5 closes; check live quote against the known protection.
        live.tick(tick.time, tick.sell, tick.buy)
        action = strat.on_tick(tick, lambda: snapshot, entry_allowed=allowed and not force, force_close=force)
        if action is not None and pending is None:
            pending = (tick.time, action)
    if required - seen:
        raise ValueError(f"missing ticks in {min(required - seen).isoformat()}")
    return dict(ticks=count, trades=trades, net_pips=str(sum((D(t["net_pips"]) for t in trades), D(0))),
                open_position=opened, pending_at_end=None if pending is None else pending[1].kind)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--settings", type=Path, required=True)
    p.add_argument("--env", type=Path, required=True)
    p.add_argument("--store", type=Path, required=True, help="read-only original GBPUSD candle store")
    p.add_argument("--tick-folder", type=Path, required=True, help="parent of GBPUSD broker tick-log folder")
    p.add_argument("--start", type=parse_iso, required=True)
    p.add_argument("--end", type=parse_iso, required=True)
    p.add_argument("--news-windows", type=Path, required=True)
    p.add_argument("--stop-pips", type=D, required=True)
    a = p.parse_args()
    s = load_settings(a.settings, switches_from=a.env).for_pair("GBPUSD")
    windows = []
    for w in json.loads(a.news_windows.read_text()):
        windows.append(tuple(parse_iso(w[k]) for k in ("close_open_trades_at", "no_new_trades_from",
                                                        "release_utc", "no_new_trades_until")))
    class MemoReadOnly(StatMemoStore, ReadOnlyStore):
        pass
    st = MemoReadOnly(ReadOnlyStore(a.store, s.candles.compress_after_days))
    log = TickLog(a.tick_folder, s.market.pair, s.tick_strategies.log_keep_days)
    result = run(s, st, log.read(a.start, a.end), a.start, a.end, windows,
                 stop_pips=a.stop_pips)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
