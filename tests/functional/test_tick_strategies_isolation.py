"""Functional: switching LSR and Momentum on changes nothing for the existing strategies (owner, 11 December 2026:
"Existing strategies must remain unchanged").

The real engine as the price service runs it (live mode, paper orders, the broker never contacted), on the real
settings with the 24 November switches (every candle strategy on) and the real candle store, over Wednesday
9 December 2026 06:00-18:00 UTC: after each recorded 5-minute candle four ticks made from it (its open, high, low and
close, buy and sell as recorded) go to on_tick and on_price, then the candle to on_candle. Run three ways: both tick
switches off, LSR on, Momentum on. Every decision, idea, order and trade of every other strategy is the same in all
three, reference numbers aside (they are random), unless a tick-strategy trade held one of the shared places of the
"most at once" limit, the only intended cross-strategy effect (D-23), which is then shown.
"""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from prices.model import Tick
from strategies.common import TICK_STRATEGIES
from tests.functional.test_tick_strategies_live import settings
from tests.stp.harness import Alerts, PretendIG, live_store

UTC = timezone.utc
START, END = datetime(2026, 12, 9, 6, 0, tzinfo=UTC), datetime(2026, 12, 9, 18, 0, tzinfo=UTC)


def run(tmp, lsr, momentum):
    from trading.engine import Trading
    s = settings(tmp, lsr=lsr, momentum=momentum, candles=True)
    store = live_store(s)
    candles = store.read_range("5m", START, END)
    if len(candles) < 100:
        pytest.skip("the recorded candles of 9 December 2026 are not in this candle store")
    clock = {"t": START}
    cur = {"q": None}
    e = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"],
                quote=lambda: cur["q"], calendar=[])
    e.start(START)
    for c in candles:
        for k, f in enumerate(("open", "high", "low", "close")):
            t = c.start + timedelta(seconds=(0, 60, 120, 240)[k])
            tk = Tick(t, buy=getattr(c, f"buy_{f}"), sell=getattr(c, f"sell_{f}"))
            clock["t"], cur["q"] = t, (tk.sell, tk.buy)
            e.on_tick(tk)
            e.on_price(tk)
        clock["t"] = c.end + timedelta(seconds=2)
        e.on_candle(clock["t"])
    return e


def others(e):
    """Every record of every other strategy, with the random references replaced by their order of appearance."""
    tick_refs = {r for r, mt in e.manager.trades.items() if mt.strategy in TICK_STRATEGIES}
    names: dict = {}

    def norm(x):
        if isinstance(x, dict):
            return {k: norm(v) for k, v in x.items() if k not in ("deal_id",)}
        if isinstance(x, list):
            return [norm(v) for v in x]
        if isinstance(x, str) and x.startswith(("AB", "PAPER-AB")) and len(x) > 12:
            return names.setdefault(x.removeprefix("PAPER-"), f"ref{len(names)}")
        return x

    def keep(r):
        return (r.get("strategy") not in TICK_STRATEGIES and r.get("reference") not in tick_refs
                and not str(r.get("kind", "")).startswith("tick strateg"))
    out = {}
    for name, f in (("decisions", e.book.decisions_file), ("trades", e.book.trades_file), ("orders", e.sender.journal),
                    ("manager", e.manager.journal)):
        rows = [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []
        out[name] = [norm(r) for r in rows if keep(r) and r.get("event") != "ready"]
    return out, tick_refs


def test_existing_strategies_unchanged_with_lsr_or_momentum_on(tmp_path):
    base, none = others(run(tmp_path / "off", False, False))
    assert not none
    assert base["orders"], "the day must have orders of the existing strategies to compare"
    for label, kw in (("LSR", {"lsr": True, "momentum": False}), ("Momentum", {"lsr": False, "momentum": True})):
        e = run(tmp_path / label, **kw)
        got, tick_refs = others(e)
        if label == "LSR":
            assert tick_refs, "LSR signals 17 times that day: its trades must run alongside the others"
        if got != base:
            # the only allowed difference: a refusal by the shared "most at once" limit while a tick trade was open
            diff = [r for r in got["decisions"] if r not in base["decisions"]]
            assert diff and all("most at once" in json.dumps(r) for r in diff if r.get("kind") == "order"), \
                f"{label} on changed another strategy's records: {diff[:3]}"
        else:
            assert got == base
