"""The price stream as a service, running all the time.

Run by systemd (deploy/autobot-prices.service):
    /opt/autobot/.venv/bin/python -m prices.service

What it does:
  1. Start-up, for EACH pair switched on in .env (PAIRS_ON), exactly as the
     live run: checks that pair's candle store, reports the newest candle and
     its age, and RECORDS any gap since it. It never asks IG for history: this
     module does not use the history door at all (a test checks that). A pair
     switched on for the first time simply starts with an empty store; filling
     its history needs the owner's go-ahead (prices.history_fill --pair).
  2. Logs in ONCE (Stage 3 rules) and streams every switched-on pair's ticks
     and IG's 5-minute candles on one connection. Each update carries its
     epic and goes to that pair's feed and store only. Finished candles are
     stored and the bigger ones built, until it is told to stop. Drops are reconnected with increasing waits; IG refusing
     the stream gets one controlled re-login, then exit code 78.
  3. Every stream.status_log_minutes it logs a status line.
  3c. The economic calendar (news/): fetched from Finnhub a few times a day and
     kept on disk; a Telegram problem alert if it is missing or out of date.
  3b. After start-up and each new 5-minute candle, each pair's levels and its
     market states (analyser/market_state.py): at start-up the states replay
     the week from its open; every state change is recorded in
     data/analyser/<PAIR>/state_changes.jsonl.
  3a. Telegram (alerts/): the Sunday and daily "ready" messages (alerts/ready.py),
     and a problem alert for an IG login failure that stops it, the stream going
     quiet while the market is open, any candle store problem, and a crash.
  3e. Trading (trading/engine.py), on this service's IG login: after each new 5-minute candle the strategies,
     the safety rules, the order sender and the trade manager; every second the trade manager on the latest
     price. The master switch TRADING in .env: while off, paper trades only, nothing sent to IG.
  3d. The owner's one test order (orders/test_order.py): nothing unless its request file is there; then
     one order on the demo account, on this service's IG login, closed after its hold time. The owner's
     extra (a) asks for a restart: the service stops as on SIGTERM (stream stopped, logged out) and exits
     with code 75, so systemd starts it again after 30 seconds. The owner's check of IG's records
     (orders/ig_records.py): read-only, nothing unless its request file is there.
  3f. The other major pairs' market data (prices/collector.py; [collection]): every finished 5-minute candle of each pair in
     the pair registry, on a thread of its own, whatever trading does. No registry file: nothing more than before.
  4. On SIGTERM or SIGINT (systemctl stop): stops the stream, logs out of IG
     and exits with code 0.

Exit codes: 0 stopped normally; 1 settings problem or crash (systemd restarts
it after 30 seconds); 75 a restart asked for by the owner's test order extra (a)
(systemd restarts it after 30 seconds); 78 IG login failure (systemd does NOT restart it).
"""

from __future__ import annotations

import logging
import signal
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from alerts.telegram import Alerts
from config.settings_loader import load_or_exit
from housekeeping.disk import check_free_space
from housekeeping.logs import setup_logging
from ig.client import IGClient
from ig.errors import IGLoginFailure, stop_bot
from ig.secrets import ENV_PATH, load_credentials
from ig.stream import LightstreamerTransport, PriceStream
from analyser.market_state import StatesUpdater
from levels.current import LevelsUpdater
from prices.feed import PriceFeed
from prices.model import uk
from prices.store import CandleStore

log = logging.getLogger("autobot.prices.service")
UTC = timezone.utc


def serve(settings: Any = None, *, client: Any = None, transport_factory: Callable = LightstreamerTransport,
          stop: threading.Event | None = None, now: Callable[[], datetime] = lambda: datetime.now(UTC),
          logs: bool = True, signals: bool = True, alerts: Any = None) -> int:
    settings = settings or load_or_exit()
    if logs:
        setup_logging(settings.housekeeping, "prices")
    alerts = alerts if alerts is not None else Alerts.from_env(settings)
    stop = stop or threading.Event()
    feeds: dict[str, PriceFeed] = {}            # epic -> that pair's feed
    trading: dict = {"engine": None}            # the trading engine, once started (trading/engine.py)

    def trading_after_candle(now_: datetime) -> None:
        engine = trading["engine"]
        if engine is None:
            return
        try:
            engine.on_candle(now_)
        except Exception as e:                  # never stop the price service: trading stops, prices go on
            trading["engine"] = None
            log.exception("Trading stopped after a problem on a new candle.")
            alerts.problem("trading-stopped", f"Trading stopped after a problem on a new candle ({type(e).__name__}: {e}). "
                                              "The prices go on.")

    problem = lambda m: alerts.problem("store-problem", m)                    # noqa: E731
    for k, ps in enumerate(settings.pairs_on()):
        extra = (trading_after_candle,) if k == 0 else ()
        feeds[ps.market.epic] = _feed(ps, now, problem, extra)
    observed = _observed(settings)
    for ps in observed:
        feeds[ps.market.epic] = _observed_feed(ps, now, problem)
    any_feed = next(iter(feeds.values()))
    collector = _collector(settings, now, problem)
    stream: PriceStream | None = None

    def on_signal(signum, frame):
        log.info("Received %s: stopping.", signal.Signals(signum).name)
        stop.set()
        if stream is not None:
            stream.request_stop()

    if signals:
        signal.signal(signal.SIGTERM, on_signal)
        signal.signal(signal.SIGINT, on_signal)

    log.info("AutoBot price service starting for %s.",
             ", ".join(f"{f.pair} ({epic})" for epic, f in feeds.items()))
    for f in feeds.values():
        f.start_up()   # store check, newest candle, gap recorded; no history asked for

    client = client or IGClient(settings.ig, load_credentials(ENV_PATH))
    every = timedelta(minutes=settings.stream.status_log_minutes)
    next_status = [now() + every]
    ready = None
    if hasattr(settings, "alerts"):
        from alerts.ready import ReadyAlerts, ReadyContext
        from ig.allowance_status import HistoryStatus
        door = HistoryStatus(settings.history.folder, now)   # reads the door's files only; never sends
        ready = ReadyAlerts(settings, alerts, lambda: ReadyContext(
            settings, client, stream, {f.pair: f for f in feeds.values()}, door), now=now)

    test_order = None
    ig_check = None
    restart = {"why": None}                     # the owner's test order extra (a): exit 75, systemd restarts

    def request_restart(why: str) -> None:
        log.info("Restart asked for (%s): stopping, logging out, exit code 75.", why)
        restart["why"] = why
        stop.set()
    first = settings.pairs_on()[0]
    feed = feeds[first.market.epic]
    if hasattr(settings, "orders"):
        from orders.test_order import TestOrder

        def quote():
            t = feed.last_tick
            if t is None or now() - t.time > timedelta(seconds=60):
                return None
            return t.sell, t.buy
        test_order = TestOrder(first, client, alerts, quote, now=now,       # the owner's one test order
                               trading_on=bool(getattr(getattr(settings, "switches", None), "trading", False)),
                               request_restart=request_restart)
        from orders.ig_records import IGRecordsCheck
        ig_check = IGRecordsCheck(first, client, alerts, now=now)          # read-only check of IG's records

    keeper = None
    if hasattr(settings, "news"):
        from news.keeper import NewsKeeper
        keeper = NewsKeeper(settings, alerts, now=now)

    def every_second() -> None:
        if ready is not None and stream is not None:
            ready.tick()
        if keeper is not None:
            keeper.tick()            # the economic calendar: fetched a few times a day, never in a loop
        if test_order is not None and stream is not None and client.account_active and not stop.is_set():
            test_order.tick()        # nothing unless the owner's test order request file is there
        if ig_check is not None and stream is not None and client.account_active and not stop.is_set():
            ig_check.tick()          # nothing unless the owner's IG records check request file is there
        engine = trading["engine"]
        if engine is not None:
            try:
                engine.on_price(feed.last_tick)      # the trade manager on the latest price
            except Exception as e:                   # never stop the price service
                trading["engine"] = None
                log.exception("Trading stopped after a problem on the latest price.")
                alerts.problem("trading-stopped", f"Trading stopped after a problem on the latest price "
                                                  f"({type(e).__name__}: {e}). The prices go on.")
        if stop.is_set() and stream is not None:
            stream.request_stop()
        if now() >= next_status[0]:
            next_status[0] = now() + every
            for f in feeds.values():
                f.log.info("Status: %d ticks (%d with a price carried forward, %d skipped) and %d five-minute "
                           "candles stored since start; last tick %s.",
                           f.ticks, f.carried_forward, f.bad_ticks, len(f.stored), f.describe_last_tick())
            log.info("Stream connections %d, drops %d, re-logins %d.",
                     stream.stats.connects, stream.stats.drops, stream.stats.relogins)
            if collector is not None:
                log.info("Other pairs: %s", collector.status())
                collector.write_status(Path(settings.dashboard.status_folder) / "collection.json", now())

    def new_connection() -> None:
        for f in feeds.values():
            f.new_connection()
        if collector is not None:
            collector.new_connection()

    def on_tick(epic: str, fields: dict) -> None:
        (feeds[epic].on_tick(fields) if epic in feeds else collector.on_tick(epic, fields))

    def on_candle(epic: str, fields: dict) -> None:
        (feeds[epic].on_candle(fields) if epic in feeds else collector.on_candle(epic, fields))

    try:
        if stop.is_set():
            return 0
        client.connect()
        if collector is not None:
            collector.start()
        if hasattr(settings, "trade_manager") and hasattr(settings, "switches"):
            trading["engine"] = _start_trading(first, feed, client, alerts, now, settings.switches.trading)
            _tick_hook(trading, feed, alerts)
        stream = PriceStream(client, tuple(feeds), settings.stream, transport_factory,
                             on_tick=on_tick, on_candle=on_candle,
                             on_new_connection=new_connection,
                             market_open_since=any_feed.market_open_since, now=now, warn=any_feed.warn,
                             on_quiet=lambda m: alerts.problem("stream-quiet", m),
                             **({"observed": tuple(ps.market.epic for ps in observed)} if observed else {}),
                             **({"candles_only": collector.epics, "on_lost": collector.on_lost,
                                 "on_unavailable": collector.on_unavailable} if collector is not None else {}))
        if collector is not None:
            collector.stream = stream
        if stop.is_set():
            stream.request_stop()
        stream.start()
        stream.run_until(datetime.max.replace(tzinfo=UTC), every_second)
    except IGLoginFailure as failure:
        if stream:
            stream.stop()
        client.logout()
        log.error("Stopping: %s", failure)
        alerts.problem("login-failure", f"IG login failure: {failure}. The price service has STOPPED (exit code "
                                        "78) and will not restart by itself: check IG, then start it again.")
        stop_bot(failure)
    except Exception:
        log.exception("The price service crashed. Logging out; systemd restarts it after 30 seconds.")
        alerts.problem("service-crash", "The price service crashed; systemd restarts it after 30 seconds "
                                        "(at most 5 times an hour). The log has the details.")
        if stream:
            stream.stop()
        client.logout()
        raise
    finally:
        if stream:
            stream.stop()
        if collector is not None:
            collector.stop()                                # what has arrived is written first
        for f in feeds.values():
            if getattr(f, "tick_log", None) is not None:
                try:
                    f.tick_log.flush()                      # complete up to the stop
                except Exception:                           # noqa: BLE001  (never in the way of stopping)
                    log.exception("The tick log of %s could not be written at the stop.", f.pair)
        e = trading.get("engine")
        if e is not None and getattr(e, "ticks", None) is not None:
            try:
                e.ticks.flush()                             # the tick log complete up to the stop (restart warm-up)
            except Exception:                               # noqa: BLE001  (never in the way of stopping)
                log.exception("The tick log could not be written at the stop.")
    client.logout()
    log.info("AutoBot price service stopped at %s.", uk(now()))
    for f in feeds.values():
        f.log.info("%d ticks and %d five-minute candles stored since start.", f.ticks, len(f.stored))
    if restart["why"]:
        log.info("Exiting with code 75 so systemd restarts the service (%s).", restart["why"])
        return 75
    return 0


def _after_candle(*parts: Callable[[datetime], None]) -> Callable[[datetime], None]:
    """After start-up and each new 5-minute candle: the levels, then the market states."""
    def run(now: datetime) -> None:
        for part in parts:
            part(now)
    return run


def _tick_hook(trading: dict, feed: Any, alerts: Any) -> None:
    """The tick strategies LSR and Momentum (owner, 11 December 2026): every checked tick of the first pair, in arrival
    order, to the engine (Trading.on_tick), only while either is switched on. A problem the engine did not catch stops
    the tick strategies for this run (the hook is removed, with an alert): never the prices, and never the other
    strategies; an open tick-strategy trade keeps its stop at the broker and its scheduled close."""
    engine = trading["engine"]
    if engine is None:
        return
    if (getattr(engine, "ticks", None) is None and getattr(engine, "zone_entry", None) is None
            and getattr(engine, "direct_movement", None) is None
            and not getattr(getattr(engine, "prospective", None), "operational", False)
            and not getattr(getattr(getattr(engine, "s", None), "switches", None), "ema_pullback_intrabar", False)):
        return                                              # (STP zone entry too: owner, 14 December 2026)

    def on_each_tick(tick: Any) -> None:
        e = trading["engine"]
        if e is None:
            return
        try:
            e.on_tick(tick)
        except Exception as ex:                             # never stop the price service or the other strategies
            feed.on_each_tick = None
            log.exception("The tick strategies stopped after a problem on a tick.")
            alerts.problem("tick-strategies-stopped", f"The tick strategies (LSR, Momentum, STP zone entry) stopped after a problem on a "
                                                      f"tick ({type(ex).__name__}: {ex}). Every other strategy and the "
                                                      "prices go on; an open tick trade keeps its stop at the broker "
                                                      "and its scheduled close.")
    feed.on_each_tick = on_each_tick
    log.info("Every tick to the engine: %s.", ", ".join(
        (list(engine.ticks.names) if getattr(engine, "ticks", None) is not None else [])
        + (["STP zone entry"] if getattr(engine, "zone_entry", None) is not None else [])
        + (["direct price movement"] if getattr(engine, "direct_movement", None) is not None else [])))


def _start_trading(ps: Any, feed: Any, client: Any, alerts: Any, now: Callable[[], datetime], trading_on: bool) -> Any:
    """The trading engine for the first pair switched on (trading/engine.py), on this service's IG login.
    None (with an alert) if it cannot start: the prices go on."""
    from trading.engine import Trading

    def quote():
        t = feed.last_tick
        if t is None or now() - t.time > timedelta(seconds=60):
            return None
        return t.sell, t.buy
    try:
        engine = Trading(ps, feed.store, client, alerts, trading_on=trading_on, now=now, quote=quote)
        engine.start(now())
        return engine
    except Exception as e:                      # never stop the price service
        log.exception("Trading not started.")
        alerts.problem("trading-not-started", f"Trading did not start ({type(e).__name__}: {e}). The prices go on.")
        return None


def _feed(ps: Any, now: Callable[[], datetime], on_store_problem: Callable[[str], None],
          extra: tuple = ()) -> PriceFeed:
    """One pair's store, feed and levels (ps: settings.for_pair(...)); `extra`: more parts after each new candle."""
    store = CandleStore(ps.candles.folder, ps.candles.compress_after_days)
    # The Structural Trade Planner (planner/; OBSERVE ONLY), only while PLANNER_OBSERVE is on: LAST, after the trading
    # engine, and it only starts the planner in its own low-priority process, so it never holds the prices or trading up.
    planner = ()
    if getattr(getattr(ps, "switches", None), "planner_observe", False):
        from planner.keeper import PlannerUpdater
        planner = (PlannerUpdater(ps),)
    # The structural classification recorder (structure_watch/; OBSERVE ONLY; owner, 6 December 2026), only while
    # STRUCTURE_OBSERVE is on: last of all, in its own low-priority process, as the planner.
    if getattr(getattr(ps, "switches", None), "structure_observe", False):
        from structure_watch.keeper import StructureUpdater
        planner = (*planner, StructureUpdater(ps))
    # The Market Context (analyser/context.py; owner, 8 December 2026), only while MARKET_CONTEXT is on: right after the
    # market states (it copies their state) and before the trading engine, so the engine can read it on the same candle.
    states = StatesUpdater(ps, store)
    context = ()
    if getattr(getattr(ps, "switches", None), "market_context", False):
        from analyser.context import ContextUpdater
        context = (ContextUpdater(ps, store, states),)
    feed: PriceFeed = PriceFeed(ps, store, now=now, disk_check=lambda: check_free_space(
        ps.candles.folder, ps.housekeeping.min_free_disk_mb, feed.warn),
        after_new_candle=_after_candle(LevelsUpdater(ps, store), states, *context, *extra, *planner),
        on_store_problem=on_store_problem)
    _tick_logged(ps, feed, on_store_problem)
    return feed


def _tick_logged(ps: Any, feed: PriceFeed, on_problem: Callable[[str], None]) -> None:
    """Every tick of every subscribed pair is kept (specification v1.15 section 8), whichever strategies are on."""
    if hasattr(ps, "tick_strategies"):
        from prices.tick_log import feed_log_for
        feed.tick_log, feed.on_tick_log_problem = feed_log_for(ps), on_problem


def _collector(settings: Any, now: Callable[[], datetime], problem: Callable[[str], None]) -> Any:
    """The other major pairs (prices/collector.py), or None. A problem here never stops the price service."""
    from prices.collector import Collector, confirmed
    try:
        pairs, why = confirmed(settings)
        for name, w in why.items():
            (log.info if w == "switched off" else log.warning)("%s is not collected: %s.", name, w)
        if not pairs:
            return None
        room = int(settings.collection.max_subscriptions) - int(settings.collection.reserved_subscriptions) \
            - 2 * (len(settings.pairs_on()) + len(_observed(settings)))
        if len(pairs) > room:
            problem(f"only {max(room, 0)} of {len(pairs)} other pairs fit in the broker's subscription limit; not collected: "
                    f"{', '.join(p.name for p in pairs[max(room, 0):])}")
            pairs = pairs[:max(room, 0)]
        log.info("Collecting %d other pair(s): %s.", len(pairs), ", ".join(p.name for p in pairs))
        return Collector(settings, pairs, lambda ps: _observed_feed(ps, now, problem), problem=problem, now=now) if pairs else None
    except Exception as e:                      # noqa: BLE001
        log.exception("The other pairs are not collected.")
        problem(f"the other pairs are not collected ({type(e).__name__}: {e})")
        return None


def _observed(settings: Any) -> list:
    """The pairs that are only watched: [pairs.*] with observe_only = true (EUR/USD and USD/JPY: the direction of the US
    dollar, market_structure/cross.py). They get candles and ticks: no levels, no states, no strategies, no engine.
    One whose own switch is off ([collection.pair_enabled]) is not watched: whatever reads it says it is not known."""
    on = getattr(getattr(settings, "collection", None), "pair_enabled", None) or {}
    return [settings.for_pair(n) for n, p in getattr(settings, "pairs", {}).items() if getattr(p, "observe_only", False) and on.get(n, True)]


def _observed_feed(ps: Any, now: Callable[[], datetime], on_store_problem: Callable[[str], None]) -> PriceFeed:
    feed: PriceFeed = PriceFeed(ps, CandleStore(ps.candles.folder, ps.candles.compress_after_days), now=now,
                                disk_check=lambda: check_free_space(ps.candles.folder, ps.housekeeping.min_free_disk_mb,
                                                                    feed.warn), on_store_problem=on_store_problem)
    _tick_logged(ps, feed, on_store_problem)
    return feed


def main() -> int:
    return serve()


if __name__ == "__main__":
    sys.exit(main())
