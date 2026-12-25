"""Collection of the other major pairs' market data (multi-currency specification of 24 December 2026, section 3, and the
owner's additions of the same day): every finished 5-minute candle of every confirmed pair, for good, whatever trades.

It adds no second service and no second store: the same stream connection (ig/stream.py), the same PriceFeed, candle store,
bigger-candle builder and tick log as GBP/USD. What it adds is that this work is done on a thread of its own, behind a queue of
a fixed size, so that it can neither hold the trading pair up nor be stopped by anything that happens to trading.

  * Which pairs: those whose own switch is on ([collection.pair_enabled]; seven dollar pairs, version 1.3) and that the pair registry
    (ig/instruments.py) has, less the pairs [pairs.*] already names. A pair the broker did not confirm is not collected, and says why.
  * Candles: one subscription per pair, always.
  * Ticks: only while something needs them. want(pair, POSITION) and want(pair, SETUP): the ticks of open positions come
    before those of setups; a setup that finds no room is told so. The limit is the broker's ([collection] max_subscriptions
    less reserved_subscriptions).
  * Nothing is lost quietly: a full queue, a failed write, updates the broker's server dropped and a refused subscription each
    mark the pair not complete (complete()), are counted, and are told to the owner once.
Nothing here places, changes or closes a trade."""
from __future__ import annotations

import json
import logging
import queue
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from config.pairs import MAJOR_PAIRS, Pair
from ig.instruments import Instrument, load

log = logging.getLogger("autobot.prices.collector")
UTC = timezone.utc
POSITION, SETUP = "position", "setup"


def switched_on(settings: Any, pair: str) -> bool:
    """The pair's own switch ([collection.pair_enabled]). A pair without one is off."""
    return bool((getattr(settings.collection, "pair_enabled", None) or {}).get(pair, False))


def confirmed(settings: Any, holding: tuple = ()) -> tuple[list[Pair], dict[str, str]]:
    """(the pairs to collect, why each other one of the 28 is not). A registry that cannot be read collects nothing.
    `holding`: pairs with an open or unanswered order; one of them is quoted until it is flat, switched on or not."""
    c = getattr(settings, "collection", None)
    if c is None or not c.enabled:
        return [], {}
    try:
        reg: dict[str, Instrument] = load(Path(c.registry))
    except (OSError, ValueError, KeyError, TypeError) as e:
        log.error("The pair registry %s cannot be read (%s): no other pair is collected.", c.registry, e)
        return [], {"*": f"the registry cannot be read: {e}"}
    if not reg:
        return [], {}
    own = dict(getattr(settings, "pairs", {}))
    taken, out, why = {p.epic for p in own.values()}, [], {}
    for name in MAJOR_PAIRS:
        if name in own:
            continue
        i = reg.get(name)
        if not switched_on(settings, name) and name not in holding:
            why[name] = "switched off"
        elif i is None or not i.usable:
            why[name] = "not looked up yet" if i is None else "; ".join(i.problems)
        elif i.epic in taken:
            why[name] = f"its epic {i.epic} is another pair's"
        else:
            out.append(i.as_pair())
            taken.add(i.epic)
    return out, why


class Collector:
    def __init__(self, settings: Any, pairs: list[Pair], make_feed: Callable[[Any], Any], *,
                 problem: Callable[[str], None] = lambda m: None, now: Callable[[], datetime] = lambda: datetime.now(UTC)):
        from config.pairs import PairSettings
        self.problem, self.now = problem, now
        c = settings.collection
        self.limit = int(c.max_subscriptions) - int(c.reserved_subscriptions)
        self.feeds: dict[str, Any] = {}
        self.epic: dict[str, str] = {}
        for p in pairs:
            f = make_feed(PairSettings(settings, p))
            self.feeds[p.epic], self.epic[p.name] = f, p.epic
        self.queue: queue.Queue = queue.Queue(maxsize=int(c.queue_size))
        self.lost: dict[str, int] = {}              # epic -> updates that never reached its store
        self.incomplete: dict[str, str] = {}        # epic -> the first reason
        self.needs: dict[str, set] = {}             # epic -> why its ticks are wanted
        self.stream: Any = None
        self.done = 0
        self.most_waiting = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def epics(self) -> tuple[str, ...]:
        return tuple(self.feeds)

    # ---- from the stream (its thread): never waits -------------------------------------------------------------------

    def _put(self, epic: str | None, kind: str, x: Any = None) -> None:
        try:
            self.queue.put_nowait((epic, kind, x))
            self.most_waiting = max(self.most_waiting, self.queue.qsize())
        except queue.Full:
            for e in (self.feeds if epic is None else (epic,)):
                self.lost[e] = self.lost.get(e, 0) + 1
                self._broken(e, "its updates came faster than they could be written")

    def on_tick(self, epic: str, fields: dict) -> None:
        self._put(epic, "tick", fields)

    def on_candle(self, epic: str, fields: dict) -> None:
        self._put(epic, "candle", fields)

    def new_connection(self) -> None:
        self._put(None, "connection")

    def on_lost(self, epic: str, n: int) -> None:
        if epic in self.feeds:
            self.lost[epic] = self.lost.get(epic, 0) + n
            self._broken(epic, "the broker's server dropped updates")

    def on_unavailable(self, epic: str, why: str) -> None:
        if epic in self.feeds:
            self.needs.pop(epic, None) if ":TICK" in why else None
            self._broken(epic, f"the broker refused {why}")

    def _broken(self, epic: str, why: str) -> None:
        if epic not in self.incomplete:
            self.incomplete[epic] = why
            pair = self.feeds[epic].pair
            log.error("Market data of %s is not complete: %s.", pair, why)
            self.problem(f"{pair}: market data not complete: {why}")

    # ---- its own thread ----------------------------------------------------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="collector", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        for epic, f in self.feeds.items():
            self._do(epic, "start", None, f)
        while not (self._stop.is_set() and self.queue.empty()):
            try:
                epic, kind, x = self.queue.get(timeout=0.5)
            except queue.Empty:
                self._flush()
                continue
            for e in (self.feeds if epic is None else (epic,)):
                self._do(e, kind, x, self.feeds[e])
            self.done += 1
        self._flush()

    def _do(self, epic: str, kind: str, x: Any, f: Any) -> None:
        try:
            if kind == "tick":
                f.on_tick(x)
                if f.tick_log_problem is not None:
                    self._broken(epic, "its ticks could not be recorded")
            elif kind == "candle":
                f.on_candle(x)
            elif kind == "connection":
                f.new_connection()
            else:
                f.start_up()
        except Exception as e:                          # noqa: BLE001 - one pair's problem is that pair's only
            log.exception("[%s] an update (%s) could not be stored.", f.pair, kind)
            self.lost[epic] = self.lost.get(epic, 0) + (kind in ("tick", "candle"))
            self._broken(epic, f"{type(e).__name__}: {e}")

    def _flush(self) -> None:
        for f in self.feeds.values():
            t = getattr(f, "tick_log", None)
            if t is not None:
                try:
                    t.flush()
                except Exception:                       # noqa: BLE001
                    log.exception("[%s] the tick log could not be written.", f.pair)

    def stop(self, wait: float = 20.0) -> bool:
        """Write what is waiting, then stop. False: it did not finish in time (what was left is said)."""
        self._stop.set()
        if self._thread is None:
            return True
        self._thread.join(wait)
        if self._thread.is_alive():
            log.error("The collector had %d update(s) still to write at the stop.", self.queue.qsize())
            return False
        return True

    # ---- ticks on demand -----------------------------------------------------------------------------------------------------

    def want(self, pair: str, why: str) -> bool:
        """Something needs this pair's ticks (POSITION or SETUP). False: they cannot be had now, so it must not trade."""
        epic = self.epic.get(pair)
        if epic is None or self.stream is None or why not in (POSITION, SETUP):
            return False
        if epic not in self.stream.tick_epics:
            if self.stream.in_use >= self.limit and not (why == POSITION and self._make_room()):
                log.warning("No room for the ticks of %s (%s): %d subscriptions in use, %d allowed.", pair, why,
                            self.stream.in_use, self.limit)
                return False
            if not self.stream.want_ticks(epic):
                return False
        self.needs.setdefault(epic, set()).add(why)
        return True

    def _make_room(self) -> bool:
        """An open position's ticks take the place of a setup's."""
        for epic, why in list(self.needs.items()):
            if why == {SETUP}:
                self.needs.pop(epic)
                self.stream.drop_ticks(epic)
                return True
        return False

    def release(self, pair: str, why: str) -> None:
        epic = self.epic.get(pair)
        got = self.needs.get(epic)
        if got is None:
            return
        got.discard(why)
        if not got:
            self.needs.pop(epic)
            if self.stream is not None:
                self.stream.drop_ticks(epic)

    # ---- what others may ask ----------------------------------------------------------------------------------------------------

    def complete(self, pair: str) -> tuple[bool, str]:
        """Whether every update of this pair received since the start has been stored."""
        epic = self.epic.get(pair)
        if epic is None:
            return False, "it is not collected"
        why = self.incomplete.get(epic)
        return why is None, why or ""

    def write_status(self, path: Path, now: datetime) -> None:
        """For the dashboard. A disk that cannot take it never stops the collecting."""
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".new")
            tmp.write_text(json.dumps({"schema": 1, "written_utc": now.isoformat()} | self.status()))
            tmp.replace(path)
        except OSError as e:
            log.warning("The collection's status was not written (%s).", type(e).__name__)

    def status(self) -> dict:
        t = lambda f: None if not f.stored else f.stored[-1].end.isoformat()                    # noqa: E731
        return {"pairs": {f.pair: {"candles": len(f.stored), "ticks": f.ticks, "last_candle": t(f), "lost": self.lost.get(e, 0),
                                   "incomplete": self.incomplete.get(e), "ticks_for": sorted(self.needs.get(e, ()))}
                          for e, f in self.feeds.items()},
                "waiting": self.queue.qsize(), "most_waiting": self.most_waiting,
                "subscriptions": None if self.stream is None else self.stream.in_use, "limit": self.limit}
