"""The tick strategies in the live engine (owner, 11 December 2026: LSR and Momentum; integration review autobot_reports
2f1680c, corrected-clock reproduction 417f1e4).

Every tick the price stream delivers (prices/feed.py, after the tick is checked, in arrival order, never sampled) comes
here through the engine (Trading.on_tick), inside the price service's one thread:
  1. it is written to the tick log (prices/tick_log.py: the rolling tick history);
  2. each strategy switched on recognises on it (strategies/tick; its own hours, no candles). A signal is recorded
     ("tick strategy signal"), then:
       - not taken while the strategy warms up after a restart with a gap in the tick log ("warming up"), or while it
         has a trade open or an order not yet settled (as researched: a signal while busy is dropped, "busy");
       - otherwise one market order through the existing order sender (Trading._tick_trade): the safety rules, the
         order journal, the broker's confirmation, never sent twice; no take profit; the stop at the broker (LSR its
         18-pip initial stop; Momentum the first level of its 30-pip trail from the signal's bid);
  3. each open trade of the strategy runs its own researched exits on the tick (strategies/tick lsr.LSRExit,
     momentum.MomentumExit). When one fires the bot closes at market through the trade manager's close (close_now:
     counted only once the broker confirms; otherwise tried again by the trade manager). The broker's stop follows as a
     backstop (LSR's protection at once; the trail only after backstop_min_improvement_pips and backstop_min_seconds),
     so a crash never leaves a trade without its protection. The Momentum stop held at the broker is the 30-pip trail's
     level only: the 10-pip one does not latch, so it is never held there.
The scheduled close (LSR 18:55 BST / 19:55 GMT, Momentum 18:00 UK) and the 20:30 UK close are the
trade manager's, on every price, as for every strategy.

A strategy whose code raises is switched off for the rest of the run, with a Telegram alert; the engine and every
other strategy carry on, and its open trade keeps its stop at the broker and its scheduled close.

After a restart (start()): the strategies are warmed up from the tick log (their windows and cooldowns), and each open
trade's exits are worked out again from the logged ticks since it opened. If the log stops more than
tick_strategies.max_gap_seconds before the first live tick, each strategy waits until its own window is filled with
live ticks before it signals again (never warmed from candles).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from prices.tick_log import tick_log_for
from strategies.tick import LSR, MOMENTUM, NS, TICK_STRATEGIES
from strategies.tick import lsr as lsr_mod, momentum as momentum_mod
from strategies.tick.lsr import LSRDetector, LSRExit, LSRParams
from strategies.tick.momentum import MomentumDetector, MomentumExit, MomentumParams
from strategies.tick.session import ns_of

log = logging.getLogger("autobot.trading.tick")
UTC = timezone.utc
SIGNAL, NOT_TAKEN, EXIT, BACKSTOP, DISABLED = ("tick strategy signal", "tick strategy signal not taken",
                                               "tick strategy exit", "tick strategy backstop", "tick strategy disabled")


def switched_on(settings: Any) -> list[str]:
    from strategies.common import SWITCH
    sw = getattr(settings, "switches", None)
    return [n for n in TICK_STRATEGIES if bool(getattr(sw, SWITCH[n], False))]


def _iso_ms(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


class TickStrategies:
    def __init__(self, engine: Any):
        self.e = engine
        s = engine.s
        self.s = s
        self.pip = Decimal(str(s.market.points_per_pip))
        self.names = switched_on(s)
        self.params = {LSR: LSRParams.from_settings(s), MOMENTUM: MomentumParams.from_settings(s)}
        self.det = {n: (LSRDetector if n == LSR else MomentumDetector)(self.params[n], self.pip) for n in self.names}
        self.window_ns = {LSR: int(self.params[LSR].compress_min * 60 * NS),
                          MOMENTUM: int(self.params[MOMENTUM].K_min * 60 * NS)}
        self.exits: dict[str, Any] = {}               # reference -> its exit rules
        self.triggered: dict[str, str] = {}           # reference -> the exit asked for (the manager retries the close)
        self.backstop_at: dict[str, int] = {}         # reference -> when the broker's stop was last moved (ns)
        self.backstop_refused: dict[str, int] = {}    # reference -> when the broker last refused a move (ns)
        self.disabled: dict[str, str] = {}            # strategy -> why it was switched off for this run
        self.warm_from: dict[str, int] = {}           # strategy -> no signal before this (a gap in the log)
        self.last_signal: dict[str, dict] = {}
        self.counts: dict[str, dict] = {n: {"day": None, "signals": 0, "taken": 0} for n in self.names}
        self.log = tick_log_for(s) if self.names else None
        self.log_broken: str | None = None            # the tick log could not be written: trading goes on without it
        self._last_logged: int | None = None          # the last tick in the log at start-up (ns)
        self._first_live = True
        self._now_ts: int | None = None

    # ---- start-up --------------------------------------------------------------------------------------------

    def start(self, now: datetime) -> None:
        """Warm up from the tick log; rebuild each open trade's exits from the ticks since it opened."""
        if not self.names:
            return
        since = now - timedelta(hours=self.s.tick_strategies.warm_up_hours)
        opens = self._open_trades()
        for ref, mt in opens.items():
            self._new_exit(ref, mt)
            since = min(since, mt.opened_at)
        n = 0
        last = None
        for tick in self.log.read(since, now):
            ts = ns_of(tick.time)
            last = ts
            n += 1
            for name in self.names:
                self.det[name].on_tick(ts, tick.sell)            # windows and cooldowns; nothing is sent for the past
            for ref, ex in self.exits.items():
                mt = opens.get(ref)
                if mt is not None and tick.time > mt.opened_at and ref not in self.triggered:
                    r = ex.on_tick(tick.sell, tick.buy)
                    if r is not None:
                        self.triggered[ref] = r                  # closed on the first live tick
        self._last_logged = last
        log.info("Tick strategies %s: warmed up from %d logged tick(s) since %s; %d open trade(s) taken over.",
                 ", ".join(self.names), n, since.strftime("%Y-%m-%d %H:%M UTC"), len(opens))
        self.e.book.decision("tick strategies started", now, strategies=list(self.names), logged_ticks=n,
                             since=since, open_trades=sorted(opens))

    def _open_trades(self) -> dict:
        return {ref: mt for ref, mt in self.e.manager.trades.items() if mt.open and mt.strategy in self.names}

    def _new_exit(self, ref: str, mt: Any) -> Any:
        side = +1 if mt.direction == "buy" else -1
        t = self.e.sender.trades.get(ref)
        tick = ((getattr(t, "recovery", None) or {}).get("tick") or {})
        # the research's trail starts at the entry tick's bid: the signal tick's, recorded with the order (the fill
        # itself when it is not known: an order the broker accounted for only later without it)
        entry_bid = Decimal(str(tick["bid"])) if tick.get("bid") else mt.fill
        p = self.params[mt.strategy]
        ex = (LSRExit if mt.strategy == LSR else MomentumExit)(p, self.pip, side, mt.fill, entry_bid)
        self.exits[ref] = ex
        return ex

    # ---- every tick ------------------------------------------------------------------------------------------

    def on_tick(self, tick: Any) -> None:
        if not self.names:
            return
        ts = ns_of(tick.time)
        self._now_ts = ts
        if not self.log.fed:                            # in the price service the feed has written it already
            self._log(lambda: self.log.append(tick), tick.time)
        if self._first_live:
            self._first_live = False
            gap = None if self._last_logged is None else (ts - self._last_logged) / NS
            if gap is None or gap > self.s.tick_strategies.max_gap_seconds:
                for name in self.names:
                    self.warm_from[name] = ts + self.window_ns[name]
                why = ("no tick in the log" if gap is None else f"the tick log stops {gap:.0f} seconds before the first live tick")
                self.e.book.decision("tick strategies warming up", tick.time, why=why,
                                     until={n: _iso_ms(datetime.fromtimestamp(self.warm_from[n] / NS, UTC))
                                            for n in self.names})
        opened_now: set[str] = set()
        for name in self.names:
            if name in self.disabled:
                continue
            try:
                ref = self._signal(name, tick, ts)
                if ref:
                    opened_now.add(ref)
            except Exception as e:                      # noqa: BLE001  (only this strategy stops)
                self._disable(name, "recognising a tick", e, tick.time)
        for ref, mt in self._open_trades().items():
            if mt.strategy in self.disabled or ref in opened_now:
                continue
            try:
                self._exit(ref, mt, tick, ts)
            except Exception as e:                      # noqa: BLE001
                self._disable(mt.strategy, "running its trade's exits", e, tick.time)
        for ref in [r for r in self.exits if r not in self.e.manager.trades or not self.e.manager.trades[r].open]:
            self.exits.pop(ref, None)
            self.triggered.pop(ref, None)
            self.backstop_at.pop(ref, None)
            self.backstop_refused.pop(ref, None)

    def _signal(self, name: str, tick: Any, ts: int) -> str | None:
        sig = self.det[name].on_tick(ts, tick.sell)
        if sig is None:
            return None
        direction = "buy" if sig.side > 0 else "sell"
        day = tick.time.date()
        c = self.counts[name]
        if c["day"] != day:
            c.update(day=day, signals=0, taken=0)
        c["signals"] += 1
        self.last_signal[name] = {"time_utc": _iso_ms(tick.time), "direction": direction, "bid": str(tick.sell),
                                  "offer": str(tick.buy), "why": sig.why, "taken": False}
        self.e.book.decision(SIGNAL, tick.time, strategy=name, direction=direction, bid=tick.sell, offer=tick.buy,
                             why=sig.why, ambiguous=sig.ambiguous)
        not_taken = None
        if ts < self.warm_from.get(name, -1):
            not_taken = (f"warming up after a restart: its window fills with live ticks at "
                         f"{datetime.fromtimestamp(self.warm_from[name] / NS, UTC):%H:%M:%S} UTC")
        elif any(mt.strategy == name for mt in self._open_trades().values()):
            not_taken = "busy: its trade is still open (a signal while busy is dropped, as researched)"
        elif any(u.get("strategy") == name for u in self.e.sender.unresolved.values()):
            not_taken = "busy: its order is sent and not yet settled"
        else:
            not_taken = self._structural(name, direction, tick)
        if not_taken:
            self.last_signal[name]["not_taken"] = not_taken
            self.e.book.decision(NOT_TAKEN, tick.time, strategy=name, direction=direction, why=not_taken)
            if hasattr(self.e, "_prospective_later"):
                self.e._prospective_later("idea", tick.time, name, direction, tick.buy if direction == "buy" else tick.sell)
            return None
        r = self.e._tick_trade(name, direction, sig, tick)
        if r is not None and r.ok:
            c["taken"] += 1
            self.last_signal[name]["taken"] = True
            mt = self.e.manager.trades.get(r.reference)
            if mt is not None:
                self._new_exit(r.reference, mt)
                self.backstop_at[r.reference] = ts
            return r.reference
        self.last_signal[name]["not_taken"] = "; ".join(getattr(r, "reasons", None) or [getattr(r, "what", "")])
        return None

    def _structural(self, name: str, direction: str, tick: Any) -> str | None:
        """Decision G (owner, 22 December 2026: "Momentum and LSR must be assessed in the context of the movement's
        progression and remaining opportunity"): the same structural check as every other strategy's validation step
        (trading/prospective_recording.py _structural_refusal: the movement's destination already reached; the reward
        the structure leaves against its initial stop below the 0.5 reference). Its own signal and exits unchanged;
        no PMA directional verdict here (its own signal is its movement). None: taken as before."""
        pr = getattr(self.e, "prospective", None)
        if pr is None or not getattr(pr, "directional", False):
            return None
        try:
            from strategies.common import MOMENTUM, stop_loss_pips
            entry = tick.buy if direction == "buy" else tick.sell
            pips = stop_loss_pips(self.s, name)
            sign = 1 if direction == "buy" else -1
            # Momentum's actual starting stop is bid based (Trading._tick_trade).
            basis = tick.sell if name == MOMENTUM else entry
            stop = None if pips is None else basis - sign * Decimal(pips) * Decimal(self.s.market.points_per_pip)
            why = pr._structural_refusal(name, direction, entry, {"stop": stop, "target": None})
            return None if why is None else f"structure: {why}"
        except Exception:                               # noqa: BLE001 - never stops the strategy
            return None

    def _exit(self, ref: str, mt: Any, tick: Any, ts: int) -> None:
        ex = self.exits.get(ref) or self._new_exit(ref, mt)
        if ref in self.triggered:
            if not self.triggered[ref].startswith("asked:"):    # fired while the bot was away: close now
                self._close(ref, mt, ex, self.triggered[ref], tick)
            return
        r = ex.on_tick(tick.sell, tick.buy)
        if r is not None:
            self._close(ref, mt, ex, r, tick)
            return
        self._backstop(ref, mt, ex, ts)

    def _close(self, ref: str, mt: Any, ex: Any, reason: str, tick: Any) -> None:
        p = ex.p
        texts = lsr_mod.REASONS if mt.strategy == LSR else momentum_mod.REASONS
        why = texts.get(reason, reason).format(**{k: getattr(p, k, "") for k in ("init_sl", "protect_lock", "protect_at",
                                                                                     "trail_pip")}, R=getattr(ex, "R", ""))
        price = tick.sell if mt.direction == "buy" else tick.buy
        self.triggered[ref] = "asked:" + reason
        self.e.book.decision(EXIT, tick.time, reference=ref, strategy=mt.strategy, rule=reason, why=why, price=price,
                             bid=tick.sell, offer=tick.buy, state=ex.state())
        self.e.manager.close_now(ref, price, why, tick.time)
        self.e._after_bars()

    def _backstop(self, ref: str, mt: Any, ex: Any, ts: int) -> None:
        """The broker's stop follows the rules' level (only ever tighter): LSR's protection at once; otherwise after
        backstop_min_improvement_pips and backstop_min_seconds."""
        want = ex.stop_level()
        buy = mt.direction == "buy"
        held = mt.stop_level if mt.stop_level is not None else (mt.fill - mt.stop_pips * self.pip if buy
                                                                 else mt.fill + mt.stop_pips * self.pip)
        better = (want - held) if buy else (held - want)
        if better <= 0:
            return
        protect = isinstance(ex, LSRExit) and ex.protected and not mt.stop_moves
        ts_cfg = self.s.tick_strategies
        if ts - self.backstop_refused.get(ref, -10**30) < ts_cfg.backstop_min_seconds * NS:
            return                                       # refused lately: never asked again on every tick
        if not protect:
            if better < Decimal(str(ts_cfg.backstop_min_improvement_pips)) * self.pip:
                return
            if ts - self.backstop_at.get(ref, 0) < ts_cfg.backstop_min_seconds * NS:
                return
        self.backstop_at[ref] = ts
        level = want.quantize(Decimal("0.1"))
        why = ("LSR protection: the broker's stop to +" + str(ex.p.protect_lock) if protect
               else f"{mt.strategy} trail: the broker's stop follows the bot's tick exit (a backstop)")
        sent = self.e.sender.move_stop(ref, level, why=why)
        from trade_manager.manager import STOP_MOVED, STOP_NOT_MOVED, Decision
        if getattr(sent, "ok", False):
            got = getattr(sent, "level", None) or level
            mt.stop_level = got
            pips = ((got - mt.fill) if buy else (mt.fill - got)) / self.pip
            mt.stop_moves.append({"time_utc": self.e.now().strftime("%Y-%m-%dT%H:%M:%SZ"), "level": str(got),
                                  "pips": str(pips), "by": "tick exit", "why": why})
            self.e.manager._record(mt, Decision(STOP_MOVED, got, pips, why), sent)
            self.e.manager.save_state()
        else:
            self.backstop_refused[ref] = ts
            reason = "; ".join(getattr(sent, "reasons", None) or [getattr(sent, "what", "no answer")])
            self.e.manager._record(mt, Decision(STOP_NOT_MOVED, level, None, f"{why}: not moved ({reason}); the bot's "
                                                f"own tick exit is unchanged; tried again later"), sent)
        self.e.book.decision(BACKSTOP, self.e.now(), reference=ref, strategy=mt.strategy, level=level,
                             moved=bool(getattr(sent, "ok", False)), why=why)

    def _disable(self, name: str, doing: str, e: Exception, at: datetime) -> None:
        why = f"{type(e).__name__}: {e}"
        self.disabled[name] = f"{doing}: {why}"
        log.exception("Tick strategy %s switched off for this run after a problem %s.", name, doing)
        self.e.book.decision(DISABLED, at, strategy=name, why=self.disabled[name])
        self.e.alerts.problem(f"tick-strategy-{name}", f"{name} stopped after a problem {doing} ({why}). No new {name} "
                              "trade until the bot restarts; an open one keeps its stop at the broker and its scheduled "
                              "close. Every other strategy carries on.")

    # ---- the dashboard -----------------------------------------------------------------------------------------

    def status(self, now: datetime) -> list[dict]:
        from zoneinfo import ZoneInfo
        uk = ZoneInfo("Europe/London")
        out = []
        for name in TICK_STRATEGIES:
            on = name in self.names
            row: dict = {"name": name, "switched_on": on}
            if on:
                det = self.det[name]
                ts = self._now_ts if self._now_ts is not None else ns_of(now)
                w = det.windows(det.clock.uk_date(ts))
                hm = lambda k: datetime.fromtimestamp(w[k] / NS, uk).strftime("%H:%M")      # noqa: E731
                if name == LSR:
                    row["hours"] = f"entries {hm('entries_from')} to {hm('entries_until')} UK, closed {hm('close_at')} UK"
                else:
                    start = datetime.fromtimestamp((w["session_start"] + det.lock_ns) / NS, uk).strftime("%H:%M")
                    row["hours"] = (f"session {hm('session_start')} UK, entries {start} to {hm('entries_until')}, "
                                    f"closed {hm('close_at')} UK")
                cd = det.cooldown_until()
                trade = next(({"reference": r, **self.exits[r].state()} for r, mt in self._open_trades().items()
                              if mt.strategy == name and r in self.exits), None)
                c = self.counts[name]
                row |= {"running": name not in self.disabled, "stopped_why": self.disabled.get(name),
                        "tick_log_problem": self.log_broken,
                        "in_entry_window": det.in_window(ts), "warm": ts >= self.warm_from.get(name, -1),
                        "last_signal": self.last_signal.get(name),
                        "cooldown_until_utc": None if cd is None or cd <= ts else
                        _iso_ms(datetime.fromtimestamp(cd / NS, UTC)),
                        "open_trade": trade,
                        "today": {"signals": c["signals"], "taken": c["taken"]} if c["day"] == now.date() else
                        {"signals": 0, "taken": 0}}
            out.append(row)
        return out

    def flush(self) -> None:
        if self.log is not None:
            self._log(self.log.flush, None)

    def _log(self, write: Any, at: datetime | None) -> None:
        """The tick log is for restarts only: a problem writing it (a full disk) never stops trading. Alerted once;
        nothing more is logged this run, so a restart then warms up from live ticks (max_gap_seconds)."""
        if self.log_broken is not None:
            return
        try:
            write()
        except Exception as e:                          # noqa: BLE001
            self.log_broken = f"{type(e).__name__}: {e}"
            log.exception("The tick log could not be written; the tick strategies go on without it.")
            try:
                self.log.close()
            except Exception:                           # noqa: BLE001
                pass
            self.e.book.decision("tick log stopped", at or self.e.now(), why=self.log_broken)
            self.e.alerts.problem("tick-log", f"The tick log could not be written ({self.log_broken}). LSR and "
                                  "Momentum go on; after a restart they wait for their windows to fill with live "
                                  "ticks instead of warming up from the log.")
