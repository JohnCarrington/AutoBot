"""Offline price-leg trading trial. No broker connection, order sending or journal writes.

Run against a real bid/ask candle store. All fills are the closing quote of the
completed decision bar; protective stops use the executable side's high/low.
No future high/low is used for entries. Historical economic events, when known,
may be supplied to the normal news calendar rules.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from analyser.price_legs import PriceLegTracker, LegSignal
from config.settings_loader import load_settings
from news.calendar import big_news_windows
from prices.model import Candle, UK
from prices.store import CandleStore


@dataclass
class Trade:
    direction: str
    opened: datetime
    fill: Decimal
    stop: Decimal
    watch_after: Decimal
    best: Decimal = Decimal(0)
    watch_started: datetime | None = None
    closed: datetime | None = None
    exit: Decimal | None = None
    reason: str = ""

    def pips(self, ppp):
        if self.exit is None:
            return None
        return (self.exit - self.fill if self.direction == "buy" else self.fill - self.exit) / ppp


class PriceLegReplay:
    def __init__(self, settings, calendar):
        self.s, self.calendar = settings, calendar
        # The calendar can log unmatched events. Never write the live log.
        self._scratch = TemporaryDirectory(prefix="price-leg-")
        self._calendar_settings = SimpleNamespace(
            news=SimpleNamespace(**(vars(settings.news) | {"folder": self._scratch.name}))
        )
        self.tracker = PriceLegTracker(settings.market.points_per_pip)
        self.ppp = Decimal(settings.market.points_per_pip)
        self.open: Trade | None = None
        self.trades: list[Trade] = []
        self.last_signal = None

    def _close(self, c, level, reason):
        self.open.closed, self.open.exit, self.open.reason = c.end, level, reason
        self.open = None

    def advance(self, c: Candle):
        signal = self.tracker.advance(c)
        local = c.end.astimezone(UK)
        start = self.s.switches.new_trades_from
        end = self.s.hours.close_all_trades_at
        entry_end = min(end, self.s.switches.new_trades_until)
        stopped = False
        windows = big_news_windows(self._calendar_settings, self.s.market.pair, c.end - timedelta(hours=1),
                                   c.end + timedelta(hours=1), self.calendar)
        # Existing scheduled news gates apply to the single new directional path.
        blocked = any(w.no_new_trades_from <= c.end < w.no_new_trades_until for w in windows)
        force_news = any(w.close_open_trades_at <= c.end < w.release_utc for w in windows)
        if self.open is not None:
            t = self.open
            sell = t.direction == "sell"
            close = c.buy_close if sell else c.sell_close
            if sell and c.buy_high >= t.stop:
                self._close(c, max(t.stop, c.buy_open), "broker stop")
                stopped = True
            elif not sell and c.sell_low <= t.stop:
                self._close(c, min(t.stop, c.sell_open), "broker stop")
                stopped = True
            if not stopped:
                best = (t.fill - c.buy_low if sell else c.sell_high - t.fill) / self.ppp
                t.best = max(t.best, best)
                if t.watch_started is None and t.best >= t.watch_after:
                    t.watch_started = c.end
            if not stopped and (local.time() >= end or force_news):
                self._close(c, close, "scheduled close" if not force_news else "news close")
            elif not stopped and self.tracker.reversal == ("buy" if sell else "sell"):
                # Structural invalidation is not a profit target; 20/30 pips
                # determines when the move enters reversal-watch mode.
                self._close(c, close, "protected pullback broke after watch" if t.best >= t.watch_after
                            else "price leg invalidated")
        # One position, one fresh directional signal. No same-direction
        # repeated entries merely because another strategy found a setup.
        if self.open is not None or blocked or force_news or not start <= local.time() < entry_end:
            return
        if signal is None and local.time() == start and self.tracker.trend_day:
            signal = LegSignal(c.end, self.tracker.trend_day, self.tracker.extreme,
                               "confirmed directional grind at the start of trading")
        if signal is None and not stopped:
            signal = self.tracker.continuation
        if signal is None or signal.at == self.last_signal:
            return
        self.last_signal = signal.at
        fill = c.buy_close if signal.direction == "buy" else c.sell_close
        distance = Decimal(self.s.slow_grind.stop_loss_pips) * self.ppp
        stop = fill - distance if signal.direction == "buy" else fill + distance
        t = Trade(signal.direction, c.end, fill, stop, Decimal(30 if local.hour >= 14 else 20))
        self.open = t
        self.trades.append(t)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("store", type=Path)
    p.add_argument("start")
    p.add_argument("end")
    p.add_argument("--calendar", type=Path, help="JSON historical economic events (optional)")
    args = p.parse_args()
    start, end = datetime.fromisoformat(args.start), datetime.fromisoformat(args.end)
    if start.tzinfo is None or end.tzinfo is None or end <= start:
        p.error("provide chronological timezone-aware timestamps")
    s = load_settings(switches_from=".env.example").for_pair("GBPUSD")
    store = CandleStore(args.store, 30)
    import json
    if args.calendar:
        calendar = json.loads(args.calendar.read_text())
        calendar = calendar["events"] if isinstance(calendar, dict) else calendar
    else:
        calendar = []
        print("WARNING: no historical economic calendar supplied; price-only replay.")
    replay = PriceLegReplay(s, calendar)
    for c in store.read_range("5m", start, end):
        replay.advance(c)
    days = defaultdict(list)
    for t in replay.trades:
        days[t.opened.astimezone(UK).date()].append(t)
    for day, ts in sorted(days.items()):
        print(day, len(ts), sum(t.pips(replay.ppp) for t in ts if t.exit is not None),
              "open", sum(t.exit is None for t in ts))
        for t in ts:
            print(" ", t.opened.astimezone(UK).strftime("%H:%M"), t.direction,
                  t.closed.astimezone(UK).strftime("%H:%M") if t.closed else "-", t.pips(replay.ppp), t.reason)
    print("TOTAL", len(replay.trades), sum(t.pips(replay.ppp) for t in replay.trades if t.exit is not None))


if __name__ == "__main__":
    main()
